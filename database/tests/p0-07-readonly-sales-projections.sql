\set ON_ERROR_STOP on
DO $$ BEGIN IF current_database()<>'p007_projection_fixture' THEN RAISE EXCEPTION 'fixture only'; END IF; END $$;
CREATE ROLE avenue_math_reader NOLOGIN NOBYPASSRLS;
CREATE ROLE avenue_math_login NOLOGIN INHERIT NOBYPASSRLS;
GRANT avenue_math_reader TO avenue_math_login WITH INHERIT TRUE,SET FALSE;
CREATE ROLE avenue_amocrm NOLOGIN;
CREATE ROLE avenue_radist NOLOGIN;
CREATE ROLE avenue_onlinepbx NOLOGIN;
CREATE ROLE avenue_summari NOLOGIN;
CREATE ROLE avenue_dashboard NOLOGIN;
ALTER TABLE public.source_records ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA public TO avenue_math_reader;
GRANT SELECT(record_id,section_id,record_kind,record_key,external_record_id,is_deleted) ON public.source_records TO avenue_math_reader;
CREATE POLICY math_fixture_read ON public.source_records FOR SELECT TO avenue_math_reader USING(section_id IN (2,3) AND record_kind='leads');
INSERT INTO public.source_records(record_id,section_id,record_kind,record_key,identity_origin,external_record_id,update_policy,raw_payload) VALUES
 (101,2,'leads','7','source','7','A1','{"id":7,"pipeline_id":379278,"status_id":142,"price":0,"responsible_user_id":9,"created_at":1793476800,"is_deleted":false,"private":"not projected"}'),
 (102,3,'leads','leads:7','derived',NULL,'A1','{"id":7,"custom_fields_values":[{"field_id":2302383,"values":[{"value":"Cleaning","enum_id":101}]},{"field_id":2302385,"values":[{"value":"Extra","enum_id":201}]},{"field_id":1596476,"values":[{"value":"125.5"}]},{"field_id":99999,"values":[{"value":"never projected"}]}]}'),
 (103,4,'events','e1','source','e1','A2','{"id":"e1","entity_type":"lead","entity_id":7,"type":"lead_status_changed","created_at":1793476801,"created_by":9,"value_before":[{"lead_status":{"id":10,"pipeline_id":379278}}],"value_after":[{"lead_status":{"id":142,"pipeline_id":379278}}]}'),
 (104,4,'events','e2','source','e2','A2','{"id":"e2","entity_type":"lead","entity_id":7,"type":"sale_field_changed","created_at":1793476802,"value_before":[{"sale_field_value":{"sale":0}}],"value_after":[{"sale_field_value":{"sale":125.25}}]}'),
 (105,4,'events','e3','source','e3','A2','{"id":"e3","entity_type":"lead","entity_id":7,"type":"entity_responsible_changed","created_at":1793476803,"value_before":[{"responsible_user":{"id":9}}],"value_after":[{"responsible_user":{"id":8}}]}'),
 (106,4,'events','e4','source','e4','A2','{"id":"e4","entity_type":"lead","entity_id":7,"type":"custom_field_2302383_value_changed","created_at":1793476804,"value_before":[{"custom_field_value":{"field_id":2302383,"enum_id":100}}],"value_after":[{"custom_field_value":{"field_id":2302383,"enum_id":101}}]}'),
 (107,4,'events','e5','source','e5','A2','{"id":"e5","entity_type":"lead","entity_id":7,"type":"custom_field_2302385_value_changed","created_at":1793476805,"value_after":[{"custom_field_value":{"field_id":2302385,"enum_id":201}},{"custom_field_value":{"field_id":2302385,"enum_id":202}}]}'),
 (108,12,'pipeline_statuses','pipeline_statuses:142','derived',NULL,'A3','{"id":142,"pipeline_id":379278,"name":"Won"}'),
 (109,1,'contacts','8','source','8','A1','{"id":8,"private":"never projected"}'),
 (110,4,'events','wrong','source','wrong','A2','{"id":"different","entity_type":"lead","entity_id":7,"created_at":"invalid"}'),
 (111,4,'events','e6','source','e6','A2','{"id":"e6","entity_type":"lead","entity_id":7,"type":"custom_field_2302381_value_changed","created_at":1793476806,"value_before":[{"custom_field_value":{"field_id":2302381,"enum_id":101}}],"value_after":[{"custom_field_value":{"field_id":2302381,"enum_id":101}},{"custom_field_value":{"field_id":2302381,"enum_id":102}}]}'),
 (112,4,'events','e7','source','e7','A2','{"id":"e7","entity_type":"lead","entity_id":7,"type":"custom_field_2302385_value_changed","created_at":1793476807,"value_after":[{"custom_field_value":{"field_id":2302385,"text":"fixture extra","enum_id":null}}]}');
CREATE TEMP TABLE fixture_before AS SELECT record_id,md5(to_jsonb(s)::text) digest FROM public.source_records s;
BEGIN;
\ir ../drafts/p0_07_readonly_sales_projections.sql
COMMIT;
SET ROLE avenue_math_login;
DO $$
BEGIN
 IF (SELECT count(*) FROM avenue_sales_projection.deals)<>1 OR NOT EXISTS(SELECT 1 FROM avenue_sales_projection.deals WHERE f_022_id_sdelki='7' AND f_024_byudzhet_sdelki=0 AND f_025_id_voronki='379278' AND f_027_id_otvetstvennogo_menedzhera='9' AND f_030_data_i_vremya_sozdaniya_sdelki_at=to_timestamp(1793476800) AND f_040_priznak_udaleniya_sdelki=false) THEN RAISE EXCEPTION 'deal projection failed'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.custom_fields WHERE f_044_osnovnaya_usluga_id::jsonb='["101"]' AND f_045_dopolnitelnye_uslugi_id::jsonb='["201"]' AND f_047_ploshchad_pomeshcheniya='125.5') THEN RAISE EXCEPTION 'custom fields failed'; END IF;
 IF (SELECT count(*) FROM avenue_sales_projection.history)<>8 THEN RAISE EXCEPTION 'event rows missing'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e1' AND f_084_id_sdelki='7' AND f_087_predydushchiy_etap_id='10' AND f_088_novyy_etap_id='142' AND f_085_data_i_vremya_izmeneniya_at=to_timestamp(1793476801) AND NOT projection_ambiguous) THEN RAISE EXCEPTION 'stage event failed'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e2' AND f_091_predydushchiy_byudzhet=0 AND f_092_novyy_byudzhet=125.25) THEN RAISE EXCEPTION 'budget event failed'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e3' AND f_089_predydushchiy_otvetstvennyy_id='9' AND f_090_novyy_otvetstvennyy_id='8') THEN RAISE EXCEPTION 'manager event failed'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e4' AND f_095_id_izmenennogo_polzovatelskogo_pol='2302383' AND f_096_predydushchee_znachenie_polya_id='100' AND f_097_novoe_znachenie_polya_id='101') THEN RAISE EXCEPTION 'custom event failed'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e5' AND projection_ambiguous) THEN RAISE EXCEPTION 'ambiguity silently dropped'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e6' AND f_095_id_izmenennogo_polzovatelskogo_pol='2302381' AND f_096_predydushchee_znachenie_polya_id='101' AND f_097_novoe_znachenie_polya_id::jsonb='["101","102"]' AND NOT projection_ambiguous) THEN RAISE EXCEPTION 'multi-select direction lost'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE f_083_id_sobytiya_izmeneniya_sdelki='e7' AND f_097_novoe_znachenie_polya='fixture extra' AND f_097_novoe_znachenie_polya_id IS NULL) THEN RAISE EXCEPTION 'additional service text fabricated as id'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.history WHERE record_id=110 AND f_083_id_sobytiya_izmeneniya_sdelki IS NULL AND f_085_data_i_vremya_izmeneniya_at IS NULL) THEN RAISE EXCEPTION 'invalid event silently accepted'; END IF;
 IF NOT EXISTS(SELECT 1 FROM avenue_sales_projection.stage_dictionary WHERE f_230_id_voronki_fiz_otdel='379278' AND f_232_id_etapa='142') THEN RAISE EXCEPTION 'dictionary failed'; END IF;
 BEGIN PERFORM raw_payload FROM public.source_records LIMIT 1; RAISE EXCEPTION 'raw payload exposed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND has_table_privilege(current_user,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE')) THEN RAISE EXCEPTION 'projection write ACL exposed'; END IF;
 BEGIN DELETE FROM avenue_sales_projection.deals WHERE false; RAISE EXCEPTION 'projection write exposed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SET ROLE avenue_sales_projector;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM public.source_records WHERE section_id=1) THEN RAISE EXCEPTION 'contact leak to projector'; END IF;
END $$;
RESET ROLE;
SET ROLE authenticated;
DO $$ BEGIN
 BEGIN PERFORM 1 FROM avenue_sales_projection.history LIMIT 1; RAISE EXCEPTION 'client history exposed'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM fixture_before b FULL JOIN (SELECT record_id,md5(to_jsonb(s)::text) digest FROM public.source_records s) a USING(record_id) WHERE a.digest IS DISTINCT FROM b.digest) THEN RAISE EXCEPTION 'source rows changed'; END IF;
END $$;
SELECT 'PASS: four read-only projections, actual event shapes, invalid/ambiguous flags, role isolation and unchanged A2' AS result;
