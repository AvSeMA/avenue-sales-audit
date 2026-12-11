\set ON_ERROR_STOP on
DO $$
BEGIN
 IF current_database() <> 'p004_fixture' THEN RAISE EXCEPTION 'fixture only'; END IF;
 IF has_sequence_privilege('avenue_etl','public.source_records_record_id_seq','UPDATE') THEN RAISE EXCEPTION 'ETL can reset sequence'; END IF;
 IF has_table_privilege('avenue_etl','public.source_record_versions','INSERT') THEN RAISE EXCEPTION 'ETL can forge history'; END IF;
 IF has_table_privilege('avenue_math_reader','public.source_records','SELECT') THEN RAISE EXCEPTION 'math can read raw payload'; END IF;
 IF has_column_privilege('avenue_math_reader','public.source_records','raw_payload','SELECT') THEN RAISE EXCEPTION 'math raw column'; END IF;
 IF has_table_privilege('avenue_dashboard','analytics.fact_sales_events','UPDATE') THEN RAISE EXCEPTION 'dashboard write'; END IF;
 IF has_table_privilege('avenue_etl','public.source_records','DELETE') THEN RAISE EXCEPTION 'ETL delete'; END IF;
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname LIKE 'avenue_%' AND (rolbypassrls OR rolsuper OR rolcanlogin)) THEN RAISE EXCEPTION 'privileged group role'; END IF;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','analytics','radist_raw') AND c.relkind='r' AND NOT c.relrowsecurity) THEN RAISE EXCEPTION 'missing RLS'; END IF;
END $$;
SET ROLE avenue_etl;
INSERT INTO radist_raw.records(entity_type,external_id,raw) VALUES ('messages','fixture','{}');
UPDATE radist_raw.records SET mapped='{}' WHERE external_id='fixture';
INSERT INTO radist_raw.quarantine(entity_type,reason,raw) VALUES ('messages','fixture','{}');
DO $$ BEGIN
 BEGIN PERFORM setval('public.source_records_record_id_seq',1); RAISE EXCEPTION 'setval unexpectedly allowed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN DELETE FROM radist_raw.records; RAISE EXCEPTION 'delete unexpectedly allowed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN INSERT INTO public.source_record_versions(record_id,version_no,content_hash,raw_payload) VALUES(1,1,'x','{}'); RAISE EXCEPTION 'history insert unexpectedly allowed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SET ROLE avenue_publisher;
SELECT analytics.refresh_sales_daily('2026-12-01','2026-12-10');
RESET ROLE;
SET ROLE avenue_math_reader;
SELECT record_id,section_id,record_kind,external_record_id,is_deleted FROM public.source_records;
RESET ROLE;
