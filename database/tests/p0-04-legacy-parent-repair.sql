\set ON_ERROR_STOP on
DO $$ BEGIN IF current_database()<>'p004_fixture' THEN RAISE EXCEPTION 'fixture only'; END IF; END $$;
INSERT INTO public.field_registry(registry_id,section_id,source_field_number,field_name,retrieval_method,storage_format,requiredness,update_policy,source_status,storage_table,physical_columns)
VALUES
 (1001,1,'1','fixture','fixture','text','required','A1','fixture','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{}'),
 (1002,2,'22','fixture','fixture','text','required','A1','fixture','src_02_amocrm_2_sdelki','{}'),
 (1004,4,'83','fixture','fixture','text','required','A2','fixture','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{}'),
 (1013,13,'241','fixture','fixture','text','required','A3','fixture','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{}'),
 (1017,17,'1','fixture','fixture','text','required','A1','fixture','src_17_radist_1_dannye_soobshcheniya_radist','{}'),
 (1019,19,'47','fixture','fixture','text','required','A1','fixture','src_19_radist_3_dannye_menedzhera','{}');
INSERT INTO public.record_identity_fields VALUES(1,1001),(2,1002),(4,1004),(13,1013),(17,1017),(19,1019);
INSERT INTO public.src_01_amocrm_1_kontakty_vsya_klientskaya_baza(record_id,f_001_id_kontakta_amocrm) VALUES(11,'contact-1');
INSERT INTO public.src_02_amocrm_2_sdelki(record_id,f_022_id_sdelki) VALUES(12,'deal-1');
INSERT INTO public.src_13_amocrm_13_spravochnik_polzovatelskih_poley(record_id,f_241_id_polya) VALUES(13,'field-unknown');
INSERT INTO public.src_17_radist_1_dannye_soobshcheniya_radist(record_id,f_001_id_soobshcheniya_radist) VALUES(17,'message-1');
INSERT INTO public.src_19_radist_3_dannye_menedzhera(record_id,f_047_id_avtora_soobshcheniya_radist) VALUES(19,'author-1');
INSERT INTO public.source_records(record_id,section_id,record_kind,record_key,identity_origin,external_record_id,key_registry_id,update_policy,raw_payload)
VALUES(20,4,'events','event-1','source','event-1',1004,'A2','{"fixture":true}');
INSERT INTO public.src_04_amocrm_4_istoriya_izmeneniy_sdelok(record_id,f_083_id_sobytiya_izmeneniya_sdelki) VALUES(20,'event-1');
SELECT setval('public.source_records_record_id_seq',1000,true);
\ir ../drafts/p0_04_legacy_parent_repair.sql
\ir ../drafts/p0_04_legacy_parent_repair.sql
DO $test$
BEGIN
 IF (SELECT count(*) FROM public.source_records)<>5 THEN RAISE EXCEPTION 'incorrect parent count'; END IF;
 IF (SELECT count(*) FROM public.source_records WHERE record_id IN (11,12,17,19) AND raw_payload='{}' AND source_created_at IS NULL AND source_updated_at IS NULL AND is_deleted IS NULL AND timezone_resolution='unknown' AND identity_origin='source' AND record_key=external_record_id)<>4 THEN RAISE EXCEPTION 'metadata provenance failed'; END IF;
 IF EXISTS(SELECT 1 FROM public.source_records WHERE record_id=13) THEN RAISE EXCEPTION 'unresolved dictionary fabricated'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.source_records WHERE record_id=20 AND update_policy='A2' AND raw_payload='{"fixture":true}') THEN RAISE EXCEPTION 'A2 changed'; END IF;
 IF (SELECT last_value FROM public.source_records_record_id_seq)<>1000 THEN RAISE EXCEPTION 'sequence changed'; END IF;
 IF (SELECT count(*) FROM public.ingestion_runs WHERE source_name='legacy_parent_reconciliation' AND status='succeeded' AND records_saved=4)<>1 THEN RAISE EXCEPTION 'audit or idempotency failed'; END IF;
END $test$;
SELECT 'PASS: four metadata parents, unresolved dictionary preserved, A2 unchanged, sequence unchanged, idempotent' AS result;
