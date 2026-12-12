-- P1-10 candidate: DO NOT apply to production until dependencies and owner approvals.
-- Private aggregate-only boundary; no grants on existing raw tables, no RLS changes.
BEGIN;
CREATE SCHEMA avenue_quality_private_v1;
REVOKE ALL ON SCHEMA avenue_quality_private_v1 FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA avenue_quality_private_v1 TO service_role;

CREATE FUNCTION avenue_quality_private_v1.assert_actor(p_actor_id uuid)
RETURNS void LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path = '' AS $$
BEGIN
  -- Server verifies the session via Auth.getUser(); independently check current
  -- trusted app_metadata (never user_metadata), including revoked/banned actors.
  -- A service-role JWT has no end-user uid; never infer an actor from a request parameter.
  IF p_actor_id IS NULL OR (auth.uid() IS NOT NULL AND auth.uid() IS DISTINCT FROM p_actor_id)
     OR NOT EXISTS (
       SELECT 1 FROM auth.users u WHERE u.id = p_actor_id
         AND u.raw_app_meta_data -> 'data_quality_access' = 'true'::jsonb
         AND u.is_anonymous IS NOT TRUE AND u.deleted_at IS NULL
         AND (u.banned_until IS NULL OR u.banned_until <= statement_timestamp())
     ) THEN
    RAISE EXCEPTION 'forbidden' USING ERRCODE = '42501';
  END IF;
END $$;

CREATE FUNCTION avenue_quality_private_v1.source_name(v text)
RETURNS text LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT CASE WHEN lower(v) IN ('amocrm','radist','onlinepbx','summari') THEN lower(v) ELSE 'other' END
$$;

CREATE FUNCTION avenue_quality_private_v1.stream_name(v text)
RETURNS text LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT CASE WHEN s IN ('contacts','leads','events','leads_notes','contacts_notes','customers_notes',
                         'talks','calls','messages','authors','customers','notes') THEN s ELSE 'other' END
  FROM (SELECT CASE
    WHEN v ~ '^full:[0-9]{4}-[0-9]{2}-[0-9]{2}:batch:[0-9]+:[a-z_]+:[0-9a-f]{64}$' THEN split_part(v,':',5)
    WHEN v ~ '^full:[0-9]{4}-[0-9]{2}-[0-9]{2}:[a-z_]+$' THEN split_part(v,':',3)
    ELSE v END AS s) q
$$;

CREATE FUNCTION avenue_quality_private_v1.safe_reason(v text)
RETURNS text LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT CASE WHEN v IN ('missing_required_field','invalid_payload','duplicate_record','mapping_error',
                         'invalid_timestamp','missing_identity','validation_error')
    THEN v ELSE 'unclassified' END
$$;

CREATE FUNCTION avenue_quality_private_v1.run_status(v text)
RETURNS text LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT CASE WHEN v IN ('succeeded','success') THEN 'success'
              WHEN v IN ('running','in_progress') THEN 'in_progress'
              WHEN v = 'failed' THEN 'failed'
              WHEN v IN ('cancelled','canceled') THEN 'cancelled'
              WHEN v IS NULL THEN 'not_started' ELSE 'unknown' END
$$;

CREATE FUNCTION avenue_quality_private_v1.freshness(last_success timestamptz, max_age_seconds integer, as_of timestamptz)
RETURNS text LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT CASE WHEN max_age_seconds IS NULL THEN 'manual_only'
              WHEN max_age_seconds <= 0 OR as_of IS NULL OR last_success > as_of THEN 'unknown'
              WHEN last_success IS NULL OR extract(epoch FROM as_of-last_success) > max_age_seconds THEN 'stale'
              ELSE 'fresh' END
$$;

CREATE FUNCTION avenue_quality_private_v1.reconciliation(p_exact_typed boolean)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path = '' AS $$
DECLARE
  r record;
  result jsonb := '[]'::jsonb;
  typed_count bigint;
  typed_kind text;
BEGIN
  FOR r IN
    WITH raw_counts AS (
      SELECT section_id, count(*) AS raw_count, min(source_created_at) AS observed_start,
             max(source_created_at) AS observed_end
      FROM public.source_records GROUP BY section_id
    ), mapping AS (
      SELECT DISTINCT section_id, storage_table FROM public.field_registry
      WHERE section_id BETWEEN 1 AND 36
    )
    SELECT m.section_id, m.storage_table, COALESCE(raw.raw_count,0) AS raw_count,
      raw.observed_start, raw.observed_end, c.oid, c.reltuples
    FROM mapping m
    LEFT JOIN raw_counts raw ON raw.section_id=m.section_id
    LEFT JOIN pg_catalog.pg_namespace n ON n.nspname='public'
    LEFT JOIN pg_catalog.pg_class c ON c.relnamespace=n.oid AND c.relname=m.storage_table
      AND c.relkind IN ('r','p')
      AND m.storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$'
      AND left(m.storage_table,7) = 'src_' || lpad(m.section_id::text,2,'0') || '_'
    ORDER BY m.section_id, m.storage_table
  LOOP
    typed_count := NULL; typed_kind := 'unknown';
    IF r.oid IS NOT NULL THEN
      IF p_exact_typed IS TRUE THEN
        EXECUTE format('SELECT count(*) FROM public.%I',r.storage_table) INTO typed_count;
        typed_kind := 'exact';
      ELSIF r.reltuples >= 0 THEN
        typed_count := round(r.reltuples)::bigint; typed_kind := 'estimated';
      END IF;
    END IF;
    result := result || jsonb_build_array(jsonb_build_object(
      'section_id',r.section_id,
      'source_name',CASE WHEN r.section_id BETWEEN 1 AND 16 THEN 'amocrm'
        WHEN r.section_id BETWEEN 17 AND 25 THEN 'radist'
        WHEN r.section_id BETWEEN 26 AND 32 THEN 'summari'
        WHEN r.section_id=33 THEN 'onlinepbx' ELSE 'other' END,
      'storage_table',CASE WHEN r.oid IS NOT NULL THEN r.storage_table ELSE NULL END,
      'raw_count',r.raw_count,'raw_count_kind','exact',
      'typed_count',typed_count,'typed_count_kind',typed_kind,
      'observed_start',r.observed_start,'observed_end',r.observed_end));
  END LOOP;
  RETURN result;
END $$;

-- Existing P0-01 containment revoked service_role SELECT on public tables.
-- A narrowly scoped private definer, guarded by current actor authorization,
-- returns metadata only. It must not be added to PostgREST exposed schemas.
-- No raw_payload, arbitrary errors, evidence, external IDs or cursor text are selected.
CREATE FUNCTION avenue_quality_private_v1.summary(p_actor_id uuid,p_exact_typed boolean)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $$
DECLARE result jsonb;
BEGIN
  PERFORM avenue_quality_private_v1.assert_actor(p_actor_id);
  WITH
  -- Verified main f677415e: collect-amocrm/backfill-amocrm/resume-amocrm,
  -- collect-radist/collect-onlinepbx/collect-summari: workflow_dispatch only.
  -- NULL means manual-only, not zero seconds. A new cron requires updating this
  -- contract and reviewing permitted scheduling delay, enforced by the JS drift test.
  schedules(source_name,max_age_seconds) AS (VALUES
    ('amocrm',NULL::integer),('radist',NULL::integer),('onlinepbx',NULL::integer),('summari',NULL::integer)
  ),
  collectors AS (
    SELECT s.source_name, s.max_age_seconds, avenue_quality_private_v1.run_status(r.status) AS status,
      r.started_at,r.finished_at,r.records_seen,r.records_saved,
      CASE WHEN jsonb_typeof(r.details->'skipped')='number' THEN
        CASE WHEN (r.details->>'skipped')::numeric BETWEEN 0 AND 9007199254740991
          AND trunc((r.details->>'skipped')::numeric)=(r.details->>'skipped')::numeric
          THEN (r.details->>'skipped')::numeric::bigint ELSE NULL END ELSE NULL END AS skipped,
      ls.last_success_at,avenue_quality_private_v1.freshness(ls.last_success_at,s.max_age_seconds,statement_timestamp()) AS freshness,
      CASE WHEN r.run_id IS NULL THEN NULL ELSE (SELECT count(*) FROM public.ingestion_quarantine q WHERE q.ingestion_run_id=r.run_id) END AS quarantined,
      (SELECT count(*) FROM public.ingestion_quarantine q WHERE lower(q.source_name)=s.source_name AND q.resolved_at IS NULL) AS open_quarantined,
      (SELECT count(*) FROM public.ingestion_checkpoints cp WHERE lower(cp.source_name)=s.source_name) AS checkpoint_count,
      CASE WHEN cp.updated_at IS NULL THEN NULL ELSE jsonb_build_object(
        'stream_name',avenue_quality_private_v1.stream_name(cp.stream_name),
        'updated_at',cp.updated_at,
        'checkpoint_value',CASE WHEN cp.checkpoint_value IN ('done','completed','success','pending','in_progress','failed','started') THEN cp.checkpoint_value ELSE NULL END,
        'value_status',CASE WHEN cp.checkpoint_value IS NULL THEN 'missing'
          WHEN cp.checkpoint_value IN ('done','completed','success','pending','in_progress','failed','started') THEN 'safe' ELSE 'redacted' END
      ) END AS checkpoint
    FROM schedules s
    LEFT JOIN LATERAL (
      SELECT run_id,status,started_at,finished_at,records_seen,records_saved,details
      FROM public.ingestion_runs r WHERE lower(r.source_name)=s.source_name
      ORDER BY started_at DESC,run_id DESC LIMIT 1
    ) r ON true
    LEFT JOIN LATERAL (
      SELECT max(finished_at) AS last_success_at FROM public.ingestion_runs r
      WHERE lower(r.source_name)=s.source_name AND r.status IN ('succeeded','success')
    ) ls ON true
    LEFT JOIN LATERAL (
      SELECT stream_name,checkpoint_value,updated_at FROM public.ingestion_checkpoints cp
      WHERE lower(cp.source_name)=s.source_name ORDER BY updated_at DESC,source_name,stream_name LIMIT 1
    ) cp ON true
  ),
  fields AS (
    SELECT CASE WHEN implementation_status IN ('not_started','in_progress','implemented','partial','blocked','verified','done','planned','not_applicable','unsupported')
       THEN implementation_status ELSE 'other' END AS implementation_status,count(*) AS count
    FROM public.field_registry GROUP BY 1
  ),
  link_group AS (
    SELECT CASE WHEN link_status IN ('confirmed','candidate','ambiguous','rejected','unresolved') THEN link_status ELSE 'other' END AS link_status,count(*) AS count
    FROM public.record_links GROUP BY 1
  ),
  links AS (
    SELECT s.link_status,COALESCE(g.count,0) AS count FROM
      (VALUES ('confirmed'),('candidate'),('ambiguous'),('rejected'),('unresolved'),('other')) s(link_status)
      LEFT JOIN link_group g USING(link_status)
  ),
  reasons AS (
    SELECT avenue_quality_private_v1.safe_reason(reason) AS reason,count(*) AS count
      FROM public.ingestion_quarantine GROUP BY 1
  )
  SELECT jsonb_build_object(
    'contract_version',1,'as_of',statement_timestamp(),
    'publication_state',(SELECT jsonb_build_object(
      'published_version',published_version,
      'status',CASE WHEN status IN ('ready','published_with_gaps','blocked_missing_history','not_started','failed','in_progress') THEN status ELSE 'unknown' END,
      'history_start',history_start,'history_end',history_end,
      'source_event_count',source_event_count,'last_successful_refresh_at',last_successful_refresh_at
    ) FROM analytics.sales_publication_state WHERE state_id=1),
    'collectors',(SELECT jsonb_agg(to_jsonb(c) ORDER BY c.source_name) FROM collectors c),
    'reconciliation',avenue_quality_private_v1.reconciliation(p_exact_typed),
    'field_registry',COALESCE((SELECT jsonb_agg(to_jsonb(f) ORDER BY f.implementation_status) FROM fields f),'[]'::jsonb),
    'record_links',jsonb_build_object('total',(SELECT sum(count)::bigint FROM links),
      'ambiguity_rate',(SELECT count::numeric / NULLIF((SELECT sum(count) FROM links),0) FROM links WHERE link_status='ambiguous'),
      'counts',(SELECT jsonb_agg(to_jsonb(l) ORDER BY l.link_status) FROM links l)),
    'quarantine_reasons',COALESCE((SELECT jsonb_agg(to_jsonb(q) ORDER BY q.reason) FROM reasons q),'[]'::jsonb)
  ) INTO result;
  RETURN result;
END $$;

CREATE FUNCTION avenue_quality_private_v1.quarantine(p_actor_id uuid,p_limit integer,p_offset integer)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $$
DECLARE result jsonb;
BEGIN
  PERFORM avenue_quality_private_v1.assert_actor(p_actor_id);
  IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 100 OR p_offset IS NULL OR p_offset NOT BETWEEN 0 AND 1000000 THEN
    RAISE EXCEPTION 'invalid pagination' USING ERRCODE='22023';
  END IF;
  SELECT jsonb_build_object('contract_version',1,'total_count',(SELECT count(*) FROM public.ingestion_quarantine),
    'rows',COALESCE((SELECT jsonb_agg(jsonb_build_object(
      'quarantine_id',q.quarantine_id::text,'source_name',avenue_quality_private_v1.source_name(q.source_name),
      'stream_name',avenue_quality_private_v1.stream_name(q.stream_name),
      'reason',avenue_quality_private_v1.safe_reason(q.reason),'error_code',avenue_quality_private_v1.safe_reason(q.reason),
      'detected_at',q.detected_at,'resolved_at',q.resolved_at
    ) ORDER BY q.detected_at DESC,q.quarantine_id DESC)
    FROM (SELECT quarantine_id,source_name,stream_name,reason,detected_at,resolved_at
      FROM public.ingestion_quarantine ORDER BY detected_at DESC,quarantine_id DESC
      LIMIT p_limit OFFSET p_offset) q),'[]'::jsonb)) INTO result;
  RETURN result;
END $$;

CREATE FUNCTION analytics.get_data_quality_summary_v1(p_actor_id uuid,p_exact_typed boolean DEFAULT false)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT avenue_quality_private_v1.summary(p_actor_id,p_exact_typed)
$$;

CREATE FUNCTION analytics.get_quarantine_errors_v1(p_actor_id uuid,p_limit integer DEFAULT 25,p_offset integer DEFAULT 0)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
  SELECT avenue_quality_private_v1.quarantine(p_actor_id,p_limit,p_offset)
$$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA avenue_quality_private_v1 FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION analytics.get_data_quality_summary_v1(uuid,boolean) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION analytics.get_quarantine_errors_v1(uuid,integer,integer) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION avenue_quality_private_v1.summary(uuid,boolean) TO service_role;
GRANT EXECUTE ON FUNCTION avenue_quality_private_v1.quarantine(uuid,integer,integer) TO service_role;
GRANT EXECUTE ON FUNCTION analytics.get_data_quality_summary_v1(uuid,boolean) TO service_role;
GRANT EXECUTE ON FUNCTION analytics.get_quarantine_errors_v1(uuid,integer,integer) TO service_role;
-- Fail closed if unexpected default ACLs or inherited client permissions exist.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_catalog.pg_proc p
    JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
    CROSS JOIN LATERAL pg_catalog.aclexplode(COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))) acl
    WHERE (n.nspname='avenue_quality_private_v1' OR
      (n.nspname='analytics' AND p.proname IN ('get_data_quality_summary_v1','get_quarantine_errors_v1')))
      AND acl.privilege_type='EXECUTE'
      AND acl.grantee NOT IN (p.proowner,'service_role'::regrole)
  ) OR has_function_privilege('anon','analytics.get_data_quality_summary_v1(uuid,boolean)','EXECUTE')
    OR has_function_privilege('anon','analytics.get_quarantine_errors_v1(uuid,integer,integer)','EXECUTE')
    OR has_function_privilege('authenticated','analytics.get_data_quality_summary_v1(uuid,boolean)','EXECUTE')
    OR has_function_privilege('authenticated','analytics.get_quarantine_errors_v1(uuid,integer,integer)','EXECUTE')
    OR has_schema_privilege('anon','avenue_quality_private_v1','USAGE')
    OR has_schema_privilege('authenticated','avenue_quality_private_v1','USAGE') THEN
    RAISE EXCEPTION 'P1-10 unexpected ACL; review role grants before rollout';
  END IF;
END $$;
COMMIT;
