-- P0-04 candidate; maintenance window only, not an automatically applied migration.
-- Repair identity linkage from proven typed IDs. Never synthesize source payloads,
-- source timestamps, deletion state or history. Section 13 stays unresolved.
BEGIN;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='120s';
DO $gate$
BEGIN
 IF NOT pg_try_advisory_xact_lock(704202605,1) THEN
   RAISE EXCEPTION 'amoCRM collector active';
 END IF;
 IF EXISTS(SELECT 1 FROM public.ingestion_runs WHERE status='running') THEN
   RAISE EXCEPTION 'collector active';
 END IF;
END $gate$;
LOCK TABLE public.source_records,public.ingestion_runs IN SHARE ROW EXCLUSIVE MODE;
DO $lock$
DECLARE t text;
BEGIN
 IF EXISTS(SELECT 1 FROM public.ingestion_runs WHERE status='running') THEN RAISE EXCEPTION 'collector active'; END IF;
 FOR t IN SELECT DISTINCT storage_table FROM public.field_registry WHERE storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1
 LOOP EXECUTE format('LOCK TABLE public.%I IN SHARE ROW EXCLUSIVE MODE',t); END LOOP;
END $lock$;
CREATE TEMP TABLE p004_all_typed_ids(section_id int,record_id bigint) ON COMMIT DROP;
DO $ids$
DECLARE t record;
BEGIN
 FOR t IN SELECT DISTINCT section_id,storage_table FROM public.field_registry WHERE storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1,2
 LOOP EXECUTE format('INSERT INTO pg_temp.p004_all_typed_ids SELECT %s,record_id FROM public.%I',t.section_id,t.storage_table); END LOOP;
 IF EXISTS(SELECT 1 FROM pg_temp.p004_all_typed_ids GROUP BY record_id HAVING count(*)>1) THEN
   RAISE EXCEPTION 'duplicate typed record ID';
 END IF;
 IF EXISTS(SELECT 1 FROM pg_temp.p004_all_typed_ids ids JOIN public.source_records s USING(record_id) WHERE ids.section_id<>s.section_id) THEN
   RAISE EXCEPTION 'existing parent section mismatch';
 END IF;
END $ids$;
CREATE TEMP TABLE p004_parent_candidates ON COMMIT DROP AS
WITH identities AS (
 SELECT 1 section_id,'contacts'::text record_kind,record_id,f_001_id_kontakta_amocrm::text record_key FROM public.src_01_amocrm_1_kontakty_vsya_klientskaya_baza
 UNION ALL SELECT 2,'leads',record_id,f_022_id_sdelki::text FROM public.src_02_amocrm_2_sdelki
 UNION ALL SELECT 17,'radist_message',record_id,f_001_id_soobshcheniya_radist::text FROM public.src_17_radist_1_dannye_soobshcheniya_radist
 UNION ALL SELECT 19,'radist_author',record_id,f_047_id_avtora_soobshcheniya_radist::text FROM public.src_19_radist_3_dannye_menedzhera
), checked AS (
 SELECT i.*,count(*) OVER(PARTITION BY section_id,record_kind,record_key) key_count FROM identities i
)
SELECT c.section_id,c.record_kind,c.record_id,c.record_key,r.registry_id,c.key_count
FROM checked c LEFT JOIN public.record_identity_fields r ON r.section_id=c.section_id
WHERE NOT EXISTS(SELECT 1 FROM public.source_records p WHERE p.record_id=c.record_id);
DO $repair$
DECLARE n bigint; inserted bigint; audit_id bigint;
BEGIN
 IF EXISTS(SELECT 1 FROM pg_temp.p004_parent_candidates GROUP BY record_id HAVING count(*)<>1) THEN RAISE EXCEPTION 'ambiguous registry identity'; END IF;
 IF EXISTS(SELECT 1 FROM pg_temp.p004_parent_candidates c WHERE c.record_key IS NULL OR btrim(c.record_key)='' OR c.key_count<>1 OR c.registry_id IS NULL OR c.record_id<=0 OR c.record_id>=(SELECT last_value FROM public.source_records_record_id_seq)
 OR EXISTS(SELECT 1 FROM public.source_records p WHERE p.section_id=c.section_id AND p.record_kind=c.record_kind AND p.record_key=c.record_key AND p.analysis_run_id IS NULL)) THEN
   RAISE EXCEPTION 'unsafe identity candidate';
 END IF;
 SELECT count(*) INTO n FROM pg_temp.p004_parent_candidates;
 IF n=0 THEN RAISE NOTICE 'No eligible orphans'; RETURN; END IF;
 INSERT INTO public.ingestion_runs(source_name,status,details) VALUES('legacy_parent_reconciliation','running',
 jsonb_build_object('repair','identity_only','raw_payload_available',false,'source_timestamps_available',false,'section_13','unresolved')) RETURNING run_id INTO audit_id;
 INSERT INTO public.source_records(record_id,section_id,record_kind,record_key,identity_origin,external_record_id,key_registry_id,update_policy,raw_payload,ingestion_run_id,timezone_resolution)
 SELECT record_id,section_id,record_kind,record_key,'source',record_key,registry_id,'A1','{}'::jsonb,audit_id,'unknown'
 FROM pg_temp.p004_parent_candidates ORDER BY record_id;
 GET DIAGNOSTICS inserted=ROW_COUNT;
 IF inserted<>n OR EXISTS(SELECT 1 FROM pg_temp.p004_parent_candidates c LEFT JOIN public.source_records p USING(record_id) WHERE p.record_id IS NULL OR p.section_id<>c.section_id OR p.record_key<>c.record_key OR p.raw_payload<>'{}'::jsonb OR p.source_created_at IS NOT NULL OR p.source_updated_at IS NOT NULL) THEN
   RAISE EXCEPTION 'parent reconciliation failed';
 END IF;
 UPDATE public.ingestion_runs SET status='succeeded',records_seen=n,records_saved=n,finished_at=now() WHERE run_id=audit_id;
 RAISE NOTICE 'Metadata-only parents restored: %; source payload completeness is NOT established',n;
END $repair$;
COMMIT;
