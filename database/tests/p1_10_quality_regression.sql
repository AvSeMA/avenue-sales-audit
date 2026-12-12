\set ON_ERROR_STOP on
DO $$
BEGIN
  IF has_function_privilege('anon','analytics.get_data_quality_summary_v1(uuid,boolean)','EXECUTE') OR
     has_function_privilege('authenticated','analytics.get_quarantine_errors_v1(uuid,integer,integer)','EXECUTE') OR
     has_schema_privilege('authenticated','avenue_quality_private_v1','USAGE') OR
     has_table_privilege('service_role','public.ingestion_quarantine','SELECT') THEN
    RAISE EXCEPTION 'unsafe ACL';
  END IF;
  IF avenue_quality_private_v1.freshness('2026-12-12 09:00Z',3600,'2026-12-12 10:00Z') <> 'fresh' OR
     avenue_quality_private_v1.freshness('2026-12-12 08:59:59Z',3600,'2026-12-12 10:00Z') <> 'stale' OR
     avenue_quality_private_v1.freshness(NULL,NULL,'2026-12-12 10:00Z') <> 'manual_only' OR
     avenue_quality_private_v1.freshness(NULL,3600,'2026-12-12 10:00Z') <> 'stale' THEN
    RAISE EXCEPTION 'freshness wrong';
  END IF;
END $$;
SET ROLE service_role;
DO $$
DECLARE
  s jsonb;
  q1 jsonb;
  q2 jsonb;
  r jsonb;
  actor uuid := '00000000-0000-0000-0000-000000000001';
BEGIN
  s := analytics.get_data_quality_summary_v1(actor,false);
  IF s#>>'{publication_state,status}' IS DISTINCT FROM 'blocked_missing_history'
    OR s#>>'{publication_state,published_version}' IS DISTINCT FROM '0' THEN RAISE EXCEPTION 'publication'; END IF;
  SELECT item INTO r FROM jsonb_array_elements(s->'collectors') item WHERE item->>'source_name'='amocrm';
  IF r->>'status' IS DISTINCT FROM 'failed' OR r->>'freshness' IS DISTINCT FROM 'manual_only'
     OR r->>'skipped' IS NOT NULL OR r->>'quarantined' IS DISTINCT FROM '2'
     OR r#>>'{checkpoint,value_status}' IS DISTINCT FROM 'redacted'
     OR r#>>'{checkpoint,checkpoint_value}' IS NOT NULL THEN RAISE EXCEPTION 'collector'; END IF;
  SELECT item INTO r FROM jsonb_array_elements(s->'collectors') item WHERE item->>'source_name'='onlinepbx';
  IF r->>'status' IS DISTINCT FROM 'in_progress' OR r->>'skipped' IS DISTINCT FROM '2' THEN RAISE EXCEPTION 'numeric skipped'; END IF;
  SELECT item INTO r FROM jsonb_array_elements(s->'reconciliation') item WHERE item->>'section_id'='1';
  IF r->>'raw_count' IS DISTINCT FROM '1' OR r->>'typed_count_kind' IS DISTINCT FROM 'unknown'
     OR r->>'typed_count' IS NOT NULL THEN RAISE EXCEPTION 'unknown estimate'; END IF;
  SELECT item INTO r FROM jsonb_array_elements(analytics.get_data_quality_summary_v1(actor,true)->'reconciliation') item WHERE item->>'section_id'='1';
  IF r->>'typed_count_kind' IS DISTINCT FROM 'exact' OR r->>'typed_count' IS DISTINCT FROM '1' THEN RAISE EXCEPTION 'exact typed'; END IF;
  IF (s#>>'{record_links,ambiguity_rate}')::numeric IS DISTINCT FROM 0.5 THEN RAISE EXCEPTION 'ambiguity'; END IF;
  q1 := analytics.get_quarantine_errors_v1(actor,1,0);
  q2 := analytics.get_quarantine_errors_v1(actor,1,1);
  IF q1->>'total_count' IS DISTINCT FROM '2' OR q1#>>'{rows,0,quarantine_id}' IS DISTINCT FROM '2'
     OR q2#>>'{rows,0,quarantine_id}' IS DISTINCT FROM '1' OR q1#>>'{rows,0,reason}' IS DISTINCT FROM 'unclassified'
     OR q2#>>'{rows,0,reason}' IS DISTINCT FROM 'validation_error' THEN RAISE EXCEPTION 'pagination'; END IF;
  IF (s::text||q1::text||q2::text) ~ '(synthetic-private|raw_payload|external_record_id|resolution_note)' THEN RAISE EXCEPTION 'private data exposed'; END IF;
  BEGIN PERFORM analytics.get_data_quality_summary_v1('00000000-0000-0000-0000-000000000002',false);
    RAISE EXCEPTION 'forbidden actor accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM analytics.get_quarantine_errors_v1('00000000-0000-0000-0000-000000000003',1,0);
    RAISE EXCEPTION 'anonymous actor accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM analytics.get_quarantine_errors_v1(actor,101,0);
    RAISE EXCEPTION 'invalid page accepted';
  EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
END $$;
RESET ROLE;
SELECT 'P1-10 SQL regression passed' AS result;
