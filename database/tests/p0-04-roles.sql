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

-- Execute the actual candidate trigger functions on synthetic A1/A2 rows.
-- Everything below is confined to the fixture database and rolled back.
BEGIN;
CREATE TRIGGER fixture_preserve_history BEFORE UPDATE OR DELETE ON public.source_records
FOR EACH ROW EXECUTE FUNCTION public.preserve_source_record_history();
CREATE TRIGGER fixture_snapshot_deal BEFORE UPDATE OR DELETE ON public.src_02_amocrm_2_sdelki
FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER fixture_snapshot_event BEFORE UPDATE OR DELETE ON public.src_04_amocrm_4_istoriya_izmeneniy_sdelok
FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
SET LOCAL ROLE avenue_etl;
INSERT INTO public.source_records(section_id,record_kind,record_key,identity_origin,external_record_id,update_policy,raw_payload)
VALUES (2,'leads','fixture-a1','external','fixture-a1','A1','{"budget":100}'),
       (4,'events','fixture-a2','external','fixture-a2','A2','{"budget":200}');
INSERT INTO public.src_02_amocrm_2_sdelki(record_id,section_id,f_022_id_sdelki,f_024_byudzhet_sdelki)
SELECT record_id,2,'fixture-a1',100 FROM public.source_records WHERE record_key='fixture-a1';
INSERT INTO public.src_04_amocrm_4_istoriya_izmeneniy_sdelok(record_id,section_id,f_083_id_sobytiya_izmeneniya_sdelki,f_092_novyy_byudzhet)
SELECT record_id,4,'fixture-a2',200 FROM public.source_records WHERE record_key='fixture-a2';
-- Caller-set GUCs must no longer bypass either history mechanism.
SET LOCAL avenue.skip_record_snapshot='on';
SET LOCAL avenue.record_id_rekey='on';
UPDATE public.source_records SET raw_payload='{"budget":110}' WHERE record_key='fixture-a1';
UPDATE public.src_02_amocrm_2_sdelki SET f_024_byudzhet_sdelki=110 WHERE f_022_id_sdelki='fixture-a1';
DO $p0$
DECLARE aid bigint; eid bigint;
BEGIN
 SELECT record_id INTO STRICT aid FROM public.source_records WHERE record_key='fixture-a1';
 SELECT record_id INTO STRICT eid FROM public.source_records WHERE record_key='fixture-a2';
 IF (SELECT count(*) FROM public.source_record_versions WHERE record_id=aid) <> 2 THEN
   RAISE EXCEPTION 'A1 history snapshots missing';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM public.source_record_versions WHERE record_id=aid AND version_no=1 AND raw_payload='{"budget":100}'::jsonb) THEN
   RAISE EXCEPTION 'A1 old raw payload missing';
 END IF;
 BEGIN
   UPDATE public.source_records SET raw_payload='{"budget":999}' WHERE record_id=eid;
   RAISE EXCEPTION 'unexpected A2 raw update success';
 EXCEPTION WHEN raise_exception THEN
   IF SQLERRM <> 'A2 event records are append-only' THEN RAISE; END IF;
 END;
 BEGIN
   UPDATE public.src_04_amocrm_4_istoriya_izmeneniy_sdelok SET f_092_novyy_byudzhet=999 WHERE record_id=eid;
   RAISE EXCEPTION 'unexpected A2 typed update success';
 EXCEPTION WHEN raise_exception THEN
   IF SQLERRM <> 'A2 event rows are append-only' THEN RAISE; END IF;
 END;
 BEGIN
   UPDATE public.src_04_amocrm_4_istoriya_izmeneniy_sdelok SET record_id=aid, f_092_novyy_byudzhet=999 WHERE record_id=eid;
   RAISE EXCEPTION 'unexpected A2 rekey success';
 EXCEPTION WHEN raise_exception THEN
   IF SQLERRM <> 'Legacy rekey requires separate owner maintenance' THEN RAISE; END IF;
 END;
 IF (SELECT raw_payload FROM public.source_records WHERE record_id=eid) <> '{"budget":200}'::jsonb OR
    (SELECT f_092_novyy_byudzhet FROM public.src_04_amocrm_4_istoriya_izmeneniy_sdelok WHERE record_id=eid) <> 200 OR
    EXISTS (SELECT 1 FROM public.source_record_versions WHERE record_id=eid) THEN
   RAISE EXCEPTION 'A2 fixture was changed';
 END IF;
END $p0$;
RESET ROLE;
SET LOCAL ROLE avenue_dashboard;
SELECT analytics.get_sales_dashboard_v1('{"date_from":"2026-12-01","date_to":"2026-12-10"}'::jsonb)->>'status';
DO $p0$
BEGIN
 BEGIN
   PERFORM analytics.refresh_sales_daily('2026-12-01','2026-12-10');
   RAISE EXCEPTION 'dashboard publish unexpectedly allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
   PERFORM 1 FROM public.source_records;
   RAISE EXCEPTION 'dashboard raw access unexpectedly allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $p0$;
RESET ROLE;
ROLLBACK;
