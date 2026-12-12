-- Candidate only. Do not apply until P0-08/P1-01 and role mapping are accepted.
BEGIN;
CREATE TABLE analytics.dirty_deals (
    deal_id text PRIMARY KEY CHECK (deal_id <> ''),
    dirty_since timestamptz NOT NULL DEFAULT clock_timestamp(),
    reason text NOT NULL,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
    lease_owner uuid,
    locked_until timestamptz,
    CHECK ((lease_owner IS NULL) = (locked_until IS NULL))
);
ALTER TABLE analytics.dirty_deals ENABLE ROW LEVEL SECURITY;
CREATE INDEX dirty_deals_order_idx ON analytics.dirty_deals(dirty_since, deal_id);
REVOKE ALL ON analytics.dirty_deals FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION analytics.enqueue_dirty_deal(p_id text, p_reason text)
RETURNS void LANGUAGE sql SECURITY INVOKER SET search_path = pg_catalog AS $$
    INSERT INTO analytics.dirty_deals(deal_id, reason) VALUES (p_id, p_reason)
    ON CONFLICT (deal_id) DO UPDATE SET
        revision = dirty_deals.revision + 1, reason = EXCLUDED.reason;
$$;

-- A fresh UUID must be generated for EVERY claim, including retries.
CREATE FUNCTION analytics.claim_dirty_deals(p_limit integer, p_owner uuid, p_seconds integer)
RETURNS TABLE(deal_id text, revision bigint) LANGUAGE plpgsql SECURITY INVOKER
SET search_path = pg_catalog AS $$
BEGIN
    IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 1000 OR p_owner IS NULL
       OR p_seconds IS NULL OR p_seconds NOT BETWEEN 1 AND 3600 THEN
        RAISE EXCEPTION 'invalid claim arguments';
    END IF;
    RETURN QUERY WITH picked AS (
        SELECT q.deal_id FROM analytics.dirty_deals q
        WHERE q.locked_until IS NULL OR q.locked_until <= clock_timestamp()
        ORDER BY q.dirty_since, q.deal_id LIMIT p_limit FOR UPDATE SKIP LOCKED
    ) UPDATE analytics.dirty_deals q SET lease_owner=p_owner,
        locked_until=clock_timestamp()+make_interval(secs=>p_seconds), attempts=q.attempts+1
    FROM picked WHERE q.deal_id=picked.deal_id RETURNING q.deal_id,q.revision;
END;
$$;

-- Call inside the same transaction as P0-08 publication, never before CAS.
-- Row lock fences another worker; newer revision is kept and made claimable.
CREATE FUNCTION analytics.finish_dirty_deal(p_id text, p_revision bigint, p_owner uuid)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
BEGIN
    PERFORM 1 FROM analytics.dirty_deals q WHERE q.deal_id=p_id
      AND q.lease_owner=p_owner AND q.locked_until>clock_timestamp() FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'claim expired or replaced'; END IF;
    DELETE FROM analytics.dirty_deals q WHERE q.deal_id=p_id
      AND q.revision=p_revision AND q.lease_owner=p_owner;
    IF FOUND THEN RETURN true; END IF;
    UPDATE analytics.dirty_deals q SET lease_owner=NULL,locked_until=NULL
      WHERE q.deal_id=p_id AND q.lease_owner=p_owner;
    RETURN false;
END;
$$;

CREATE FUNCTION analytics.retry_dirty_deal(p_id text, p_owner uuid)
RETURNS void LANGUAGE sql SECURITY INVOKER SET search_path = pg_catalog AS $$
    UPDATE analytics.dirty_deals SET lease_owner=NULL,locked_until=NULL
    WHERE deal_id=p_id AND lease_owner=p_owner;
$$;

-- Identity mappings are taken from the current sales_data_adapter.py. For
-- source rows, track both OLD and NEW identity, including soft deletion.
CREATE FUNCTION analytics.capture_dirty_sales_row() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
DECLARE r jsonb; id text; old_row jsonb; new_row jsonb; ids text[] := ARRAY[]::text[];
BEGIN
    IF TG_OP <> 'INSERT' THEN old_row := to_jsonb(OLD); END IF;
    IF TG_OP <> 'DELETE' THEN new_row := to_jsonb(NEW); END IF;
    IF old_row IS NOT DISTINCT FROM new_row THEN RETURN NULL; END IF;
    FOREACH r IN ARRAY ARRAY[old_row,new_row] LOOP
        IF r IS NULL THEN CONTINUE; END IF;
        CASE TG_TABLE_NAME
        WHEN 'source_records' THEN
            IF r->>'section_id' NOT IN ('2','3') OR r->>'record_kind' IS DISTINCT FROM 'leads' THEN CONTINUE; END IF;
            id := r->>'external_record_id';
        WHEN 'src_02_amocrm_2_sdelki' THEN id := r->>'f_022_id_sdelki';
        WHEN 'src_04_amocrm_4_istoriya_izmeneniy_sdelok' THEN id := r->>'f_084_id_sdelki';
        WHEN 'src_03_amocrm_3_polzovatelskie_polya_kartochki_sd' THEN
            SELECT s.external_record_id INTO id FROM public.source_records s
            WHERE s.record_id=(r->>'record_id')::bigint AND s.section_id=3 AND s.record_kind='leads';
        ELSE RAISE EXCEPTION 'unsupported source table';
        END CASE;
        IF id IS NULL OR id='' THEN RAISE EXCEPTION 'unresolved dirty deal identity'; END IF;
        IF NOT id=ANY(ids) THEN ids:=array_append(ids,id); END IF;
    END LOOP;
    FOREACH id IN ARRAY ids LOOP
        PERFORM analytics.enqueue_dirty_deal(id,TG_TABLE_NAME || ':' || TG_OP);
    END LOOP;
    RETURN NULL;
END;
$$;
-- Trigger activation is intentionally deferred to a separate rollout migration:
-- verify ETL role/RLS grants, source-record ordering and cascade behavior first.
REVOKE ALL ON FUNCTION analytics.enqueue_dirty_deal(text,text) FROM PUBLIC,anon,authenticated,service_role;
REVOKE ALL ON FUNCTION analytics.claim_dirty_deals(integer,uuid,integer) FROM PUBLIC,anon,authenticated,service_role;
REVOKE ALL ON FUNCTION analytics.finish_dirty_deal(text,bigint,uuid) FROM PUBLIC,anon,authenticated,service_role;
REVOKE ALL ON FUNCTION analytics.retry_dirty_deal(text,uuid) FROM PUBLIC,anon,authenticated,service_role;
REVOKE ALL ON FUNCTION analytics.capture_dirty_sales_row() FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
