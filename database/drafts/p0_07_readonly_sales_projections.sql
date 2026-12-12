-- Read-only analytical projections. Never UPDATE or recreate A2 source rows.
-- Not a coverage assertion: independent amoCRM manifest is still mandatory.
SET LOCAL lock_timeout='3s';
CREATE ROLE avenue_sales_projector NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT avenue_sales_projector TO postgres WITH SET TRUE, INHERIT FALSE;
CREATE SCHEMA avenue_sales_projection;
REVOKE ALL ON SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role;
GRANT USAGE ON SCHEMA public TO avenue_sales_projector;
GRANT USAGE,CREATE ON SCHEMA avenue_sales_projection TO avenue_sales_projector;
GRANT SELECT(record_id,section_id,record_kind,record_key,identity_origin,external_record_id,analysis_run_id,update_policy,raw_payload,is_deleted) ON public.source_records TO avenue_sales_projector;
CREATE POLICY sales_projection_read ON public.source_records FOR SELECT TO avenue_sales_projector
 USING (analysis_run_id IS NULL AND ((section_id IN (2,3) AND record_kind='leads' AND update_policy='A1') OR
 (section_id=4 AND record_kind='events' AND update_policy='A2') OR
 (section_id=12 AND record_kind='pipeline_statuses' AND update_policy='A3')));
SET LOCAL ROLE avenue_sales_projector;
-- Pure, bounded conversion; malformed values stay NULL rather than becoming zero.
CREATE FUNCTION avenue_sales_projection.epoch(v text) RETURNS timestamptz LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog AS $$
 SELECT CASE WHEN v ~ '^[0-9]{1,10}$' THEN to_timestamp(v::double precision) END
$$;
CREATE FUNCTION avenue_sales_projection.amount(v text) RETURNS numeric LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog AS $$
 SELECT CASE WHEN v ~ '^-?[0-9]{1,18}([.][0-9]{1,8})?$' THEN v::numeric END
$$;
CREATE FUNCTION avenue_sales_projection.enum_ids(items jsonb) RETURNS text LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog AS $$
 SELECT CASE WHEN jsonb_array_length(items)=0 THEN NULL
 WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(items) i WHERE coalesce(i->>'enum_id','') !~ '^[0-9]+$') THEN NULL
 WHEN jsonb_array_length(items)=1 THEN items->0->>'enum_id'
 ELSE (SELECT jsonb_agg(i->>'enum_id' ORDER BY ord)::text FROM jsonb_array_elements(items) WITH ORDINALITY AS x(i,ord)) END
$$;
CREATE VIEW avenue_sales_projection.deals WITH (security_barrier=true) AS
 SELECT record_id,
 CASE WHEN raw_payload->>'id'=external_record_id THEN external_record_id END AS f_022_id_sdelki,
 avenue_sales_projection.amount(raw_payload->>'price') AS f_024_byudzhet_sdelki,
 raw_payload->>'pipeline_id' AS f_025_id_voronki,
 raw_payload->>'status_id' AS f_026_id_tekushchego_etapa,
 raw_payload->>'responsible_user_id' AS f_027_id_otvetstvennogo_menedzhera,
 avenue_sales_projection.epoch(raw_payload->>'created_at') AS f_030_data_i_vremya_sozdaniya_sdelki_at,
 CASE WHEN jsonb_typeof(raw_payload->'is_deleted')='boolean' THEN (raw_payload->>'is_deleted')::boolean ELSE is_deleted END AS f_040_priznak_udaleniya_sdelki
 FROM public.source_records WHERE section_id=2 AND record_kind='leads' AND analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.custom_fields WITH (security_barrier=true) AS
 SELECT s.record_id,
 true AS projection_v1,
 (jsonb_array_length(p.values)>0) AS projection_primary_present,
 (jsonb_array_length(a.values)>0) AS projection_additional_present,
 CASE WHEN jsonb_array_length(p.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga,
 CASE WHEN jsonb_array_length(p.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga_id,
 CASE WHEN jsonb_array_length(a.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi,
 CASE WHEN jsonb_array_length(a.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi_id,
 CASE WHEN jsonb_array_length(m.values)=1 THEN m.values->0->>'value' END AS f_047_ploshchad_pomeshcheniya,
 avenue_sales_projection.enum_ids(jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302381).values[*]')) AS f_043_napravlenie_uslug_id,
 avenue_sales_projection.enum_ids(jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2301517).values[*]')) AS f_046_tip_pomeshcheniya_id,
 avenue_sales_projection.enum_ids(jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2304729).values[*]')) AS f_065_otkuda_klient_id
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302383).values[*]') AS values) p
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302385).values[*]') AS values) a
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 1596476).values[*]') AS values) m
 WHERE s.section_id=3 AND s.record_kind='leads' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.history WITH (security_barrier=true) AS
 SELECT s.record_id,
 CASE WHEN s.raw_payload->>'id'=s.external_record_id THEN s.external_record_id END AS f_083_id_sobytiya_izmeneniya_sdelki,
 CASE WHEN s.raw_payload->>'entity_type'='lead' THEN s.raw_payload->>'entity_id' END AS f_084_id_sdelki,
 avenue_sales_projection.epoch(s.raw_payload->>'created_at') AS f_085_data_i_vremya_izmeneniya_at,
 s.raw_payload->>'created_by' AS f_086_id_sotrudnika_sovershivshego_izmen,
 NULL::text AS f_087_predydushchiy_etap,
 b.status->>'id' AS f_087_predydushchiy_etap_id,
 NULL::text AS f_088_novyy_etap,
 a.status->>'id' AS f_088_novyy_etap_id,
 NULL::text AS f_089_predydushchiy_otvetstvennyy,
 b.manager->>'id' AS f_089_predydushchiy_otvetstvennyy_id,
 NULL::text AS f_090_novyy_otvetstvennyy,
 a.manager->>'id' AS f_090_novyy_otvetstvennyy_id,
 avenue_sales_projection.amount(b.sale->>'sale') AS f_091_predydushchiy_byudzhet,
 avenue_sales_projection.amount(a.sale->>'sale') AS f_092_novyy_byudzhet,
 CASE WHEN f.field_id IN ('2302381','2302383','2302385','2301517','1596476','2304729') THEN f.field_id END AS f_095_id_izmenennogo_polzovatelskogo_pol,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN b.custom->>'text' END AS f_096_predydushchee_znachenie_polya,
 CASE WHEN f.field_id IN ('2302381','2302383','2302385','2301517','2304729') THEN avenue_sales_projection.enum_ids(b.custom_items) END AS f_096_predydushchee_znachenie_polya_id,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN a.custom->>'text' END AS f_097_novoe_znachenie_polya,
 CASE WHEN f.field_id IN ('2302381','2302383','2302385','2301517','2304729') THEN avenue_sales_projection.enum_ids(a.custom_items) END AS f_097_novoe_znachenie_polya_id,
 b.status->>'pipeline_id' AS f_098_predydushchaya_voronka_id,
 a.status->>'pipeline_id' AS f_099_novaya_voronka_id,
 s.raw_payload->>'type' AS source_event_type,
 (b.custom IS NOT NULL) AS projection_old_custom_present,
 (a.custom IS NOT NULL) AS projection_new_custom_present,
 (((jsonb_array_length(b.custom_items)>1 OR jsonb_array_length(a.custom_items)>1)
   AND NOT (coalesce(f.field_id,'')='2302381' AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(b.custom_items||a.custom_items) i WHERE i->>'field_id' IS DISTINCT FROM '2302381' OR coalesce(i->>'enum_id','') !~ '^[0-9]+$')))
  OR (b.custom IS NOT NULL AND a.custom IS NOT NULL AND b.custom->>'field_id' IS DISTINCT FROM a.custom->>'field_id')
  OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].lead_status'))>1
  OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].lead_status'))>1
  OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].responsible_user'))>1
  OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].responsible_user'))>1) AS projection_ambiguous
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].custom_field_value') custom,
  jsonb_path_query_array(s.raw_payload,'$.value_before[*].custom_field_value') custom_items) b
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].custom_field_value') custom,
  jsonb_path_query_array(s.raw_payload,'$.value_after[*].custom_field_value') custom_items) a
 CROSS JOIN LATERAL (SELECT coalesce(a.custom->>'field_id',b.custom->>'field_id') field_id) f
 WHERE s.section_id=4 AND s.record_kind='events' AND s.update_policy='A2' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.stage_dictionary WITH (security_barrier=true) AS
 SELECT record_id,raw_payload->>'pipeline_id' AS f_230_id_voronki_fiz_otdel,
 raw_payload->>'id' AS f_232_id_etapa,raw_payload->>'name' AS f_233_nazvanie_etapa
 FROM public.source_records WHERE section_id=12 AND record_kind='pipeline_statuses' AND analysis_run_id IS NULL;
REVOKE ALL ON ALL TABLES IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA avenue_sales_projection TO avenue_math_reader;
-- View functions are SECURITY INVOKER and do not read data; grant only these pure converters.
GRANT EXECUTE ON FUNCTION avenue_sales_projection.epoch(text),avenue_sales_projection.amount(text),avenue_sales_projection.enum_ids(jsonb) TO avenue_math_reader;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_sales_projection FROM avenue_sales_projector;
GRANT USAGE ON SCHEMA avenue_sales_projection TO avenue_math_reader;
DO $check$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_sales_projector' AND (rolcanlogin OR rolbypassrls OR rolsuper OR rolcreaterole OR rolcreatedb)) THEN RAISE EXCEPTION 'unsafe projection owner'; END IF;
 IF has_column_privilege('avenue_math_login','public.source_records','raw_payload','SELECT') OR has_schema_privilege('avenue_math_login','avenue_sales_projection','CREATE') OR pg_has_role('avenue_math_login','avenue_sales_projector','MEMBER') THEN RAISE EXCEPTION 'raw or DDL access granted'; END IF;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND (has_table_privilege('anon',c.oid,'SELECT') OR has_table_privilege('authenticated',c.oid,'SELECT') OR has_table_privilege('service_role',c.oid,'SELECT') OR NOT has_table_privilege('avenue_math_login',c.oid,'SELECT'))) THEN RAISE EXCEPTION 'projection ACL regression'; END IF;
END $check$;
) THEN NULL
 WHEN jsonb_array_length(items)=1 THEN items->0->>'enum_id'
 ELSE (SELECT jsonb_agg(i->>'enum_id' ORDER BY ord)::text FROM jsonb_array_elements(items) WITH ORDINALITY AS x(i,ord)) END
$;
CREATE VIEW avenue_sales_projection.deals WITH (security_barrier=true) AS
 SELECT record_id,
 CASE WHEN raw_payload->>'id'=external_record_id THEN external_record_id END AS f_022_id_sdelki,
 avenue_sales_projection.amount(raw_payload->>'price') AS f_024_byudzhet_sdelki,
 raw_payload->>'pipeline_id' AS f_025_id_voronki,
 raw_payload->>'status_id' AS f_026_id_tekushchego_etapa,
 raw_payload->>'responsible_user_id' AS f_027_id_otvetstvennogo_menedzhera,
 avenue_sales_projection.epoch(raw_payload->>'created_at') AS f_030_data_i_vremya_sozdaniya_sdelki_at,
 CASE WHEN jsonb_typeof(raw_payload->'is_deleted')='boolean' THEN (raw_payload->>'is_deleted')::boolean ELSE is_deleted END AS f_040_priznak_udaleniya_sdelki
 FROM public.source_records WHERE section_id=2 AND record_kind='leads' AND analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.custom_fields WITH (security_barrier=true) AS
 SELECT s.record_id,
 true AS projection_v1,
 (jsonb_array_length(p.values)>0) AS projection_primary_present,
 (jsonb_array_length(a.values)>0) AS projection_additional_present,
 CASE WHEN jsonb_array_length(p.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga,
 CASE WHEN jsonb_array_length(p.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga_id,
 CASE WHEN jsonb_array_length(a.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi,
 CASE WHEN jsonb_array_length(a.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi_id,
 CASE WHEN jsonb_array_length(m.values)=1 THEN m.values->0->>'value' END AS f_047_ploshchad_pomeshcheniya
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302383).values[*]') AS values) p
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302385).values[*]') AS values) a
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 1596476).values[*]') AS values) m
 WHERE s.section_id=3 AND s.record_kind='leads' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.history WITH (security_barrier=true) AS
 SELECT s.record_id,
 CASE WHEN s.raw_payload->>'id'=s.external_record_id THEN s.external_record_id END AS f_083_id_sobytiya_izmeneniya_sdelki,
 CASE WHEN s.raw_payload->>'entity_type'='lead' THEN s.raw_payload->>'entity_id' END AS f_084_id_sdelki,
 avenue_sales_projection.epoch(s.raw_payload->>'created_at') AS f_085_data_i_vremya_izmeneniya_at,
 s.raw_payload->>'created_by' AS f_086_id_sotrudnika_sovershivshego_izmen,
 NULL::text AS f_087_predydushchiy_etap,
 b.status->>'id' AS f_087_predydushchiy_etap_id,
 NULL::text AS f_088_novyy_etap,
 a.status->>'id' AS f_088_novyy_etap_id,
 NULL::text AS f_089_predydushchiy_otvetstvennyy,
 b.manager->>'id' AS f_089_predydushchiy_otvetstvennyy_id,
 NULL::text AS f_090_novyy_otvetstvennyy,
 a.manager->>'id' AS f_090_novyy_otvetstvennyy_id,
 avenue_sales_projection.amount(b.sale->>'sale') AS f_091_predydushchiy_byudzhet,
 avenue_sales_projection.amount(a.sale->>'sale') AS f_092_novyy_byudzhet,
 CASE WHEN f.field_id IN ('2302383','2302385','1596476') THEN f.field_id END AS f_095_id_izmenennogo_polzovatelskogo_pol,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN b.custom->>'text' END AS f_096_predydushchee_znachenie_polya,
 CASE WHEN f.field_id IN ('2302383','2302385') THEN b.custom->>'enum_id' END AS f_096_predydushchee_znachenie_polya_id,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN a.custom->>'text' END AS f_097_novoe_znachenie_polya,
 CASE WHEN f.field_id IN ('2302383','2302385') THEN a.custom->>'enum_id' END AS f_097_novoe_znachenie_polya_id,
 b.status->>'pipeline_id' AS f_098_predydushchaya_voronka_id,
 a.status->>'pipeline_id' AS f_099_novaya_voronka_id,
 s.raw_payload->>'type' AS source_event_type,
 (b.custom IS NOT NULL) AS projection_old_custom_present,
 (a.custom IS NOT NULL) AS projection_new_custom_present,
 (jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].custom_field_value'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].custom_field_value'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].responsible_user'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].responsible_user'))>1) AS projection_ambiguous
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].custom_field_value') custom) b
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].custom_field_value') custom) a
 CROSS JOIN LATERAL (SELECT coalesce(a.custom->>'field_id',b.custom->>'field_id') field_id) f
 WHERE s.section_id=4 AND s.record_kind='events' AND s.update_policy='A2' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.stage_dictionary WITH (security_barrier=true) AS
 SELECT record_id,raw_payload->>'pipeline_id' AS f_230_id_voronki_fiz_otdel,
 raw_payload->>'id' AS f_232_id_etapa,raw_payload->>'name' AS f_233_nazvanie_etapa
 FROM public.source_records WHERE section_id=12 AND record_kind='pipeline_statuses' AND analysis_run_id IS NULL;
REVOKE ALL ON ALL TABLES IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA avenue_sales_projection TO avenue_math_reader;
-- View functions are SECURITY INVOKER and do not read data; grant only these pure converters.
GRANT EXECUTE ON FUNCTION avenue_sales_projection.epoch(text),avenue_sales_projection.amount(text) TO avenue_math_reader;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_sales_projection FROM avenue_sales_projector;
GRANT USAGE ON SCHEMA avenue_sales_projection TO avenue_math_reader;
DO $check$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_sales_projector' AND (rolcanlogin OR rolbypassrls OR rolsuper OR rolcreaterole OR rolcreatedb)) THEN RAISE EXCEPTION 'unsafe projection owner'; END IF;
 IF has_column_privilege('avenue_math_login','public.source_records','raw_payload','SELECT') OR has_schema_privilege('avenue_math_login','avenue_sales_projection','CREATE') OR pg_has_role('avenue_math_login','avenue_sales_projector','MEMBER') THEN RAISE EXCEPTION 'raw or DDL access granted'; END IF;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND (has_table_privilege('anon',c.oid,'SELECT') OR has_table_privilege('authenticated',c.oid,'SELECT') OR has_table_privilege('service_role',c.oid,'SELECT') OR NOT has_table_privilege('avenue_math_login',c.oid,'SELECT'))) THEN RAISE EXCEPTION 'projection ACL regression'; END IF;
END $check$;
)))
  OR (b.custom IS NOT NULL AND a.custom IS NOT NULL AND b.custom->>'field_id' IS DISTINCT FROM a.custom->>'field_id') OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].responsible_user'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].responsible_user'))>1) AS projection_ambiguous
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].custom_field_value') custom) b
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].custom_field_value') custom) a
 CROSS JOIN LATERAL (SELECT coalesce(a.custom->>'field_id',b.custom->>'field_id') field_id) f
 WHERE s.section_id=4 AND s.record_kind='events' AND s.update_policy='A2' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.stage_dictionary WITH (security_barrier=true) AS
 SELECT record_id,raw_payload->>'pipeline_id' AS f_230_id_voronki_fiz_otdel,
 raw_payload->>'id' AS f_232_id_etapa,raw_payload->>'name' AS f_233_nazvanie_etapa
 FROM public.source_records WHERE section_id=12 AND record_kind='pipeline_statuses' AND analysis_run_id IS NULL;
REVOKE ALL ON ALL TABLES IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA avenue_sales_projection TO avenue_math_reader;
-- View functions are SECURITY INVOKER and do not read data; grant only these pure converters.
GRANT EXECUTE ON FUNCTION avenue_sales_projection.epoch(text),avenue_sales_projection.amount(text) TO avenue_math_reader;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_sales_projection FROM avenue_sales_projector;
GRANT USAGE ON SCHEMA avenue_sales_projection TO avenue_math_reader;
DO $check$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_sales_projector' AND (rolcanlogin OR rolbypassrls OR rolsuper OR rolcreaterole OR rolcreatedb)) THEN RAISE EXCEPTION 'unsafe projection owner'; END IF;
 IF has_column_privilege('avenue_math_login','public.source_records','raw_payload','SELECT') OR has_schema_privilege('avenue_math_login','avenue_sales_projection','CREATE') OR pg_has_role('avenue_math_login','avenue_sales_projector','MEMBER') THEN RAISE EXCEPTION 'raw or DDL access granted'; END IF;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND (has_table_privilege('anon',c.oid,'SELECT') OR has_table_privilege('authenticated',c.oid,'SELECT') OR has_table_privilege('service_role',c.oid,'SELECT') OR NOT has_table_privilege('avenue_math_login',c.oid,'SELECT'))) THEN RAISE EXCEPTION 'projection ACL regression'; END IF;
END $check$;
) THEN NULL
 WHEN jsonb_array_length(items)=1 THEN items->0->>'enum_id'
 ELSE (SELECT jsonb_agg(i->>'enum_id' ORDER BY ord)::text FROM jsonb_array_elements(items) WITH ORDINALITY AS x(i,ord)) END
$;
CREATE VIEW avenue_sales_projection.deals WITH (security_barrier=true) AS
 SELECT record_id,
 CASE WHEN raw_payload->>'id'=external_record_id THEN external_record_id END AS f_022_id_sdelki,
 avenue_sales_projection.amount(raw_payload->>'price') AS f_024_byudzhet_sdelki,
 raw_payload->>'pipeline_id' AS f_025_id_voronki,
 raw_payload->>'status_id' AS f_026_id_tekushchego_etapa,
 raw_payload->>'responsible_user_id' AS f_027_id_otvetstvennogo_menedzhera,
 avenue_sales_projection.epoch(raw_payload->>'created_at') AS f_030_data_i_vremya_sozdaniya_sdelki_at,
 CASE WHEN jsonb_typeof(raw_payload->'is_deleted')='boolean' THEN (raw_payload->>'is_deleted')::boolean ELSE is_deleted END AS f_040_priznak_udaleniya_sdelki
 FROM public.source_records WHERE section_id=2 AND record_kind='leads' AND analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.custom_fields WITH (security_barrier=true) AS
 SELECT s.record_id,
 true AS projection_v1,
 (jsonb_array_length(p.values)>0) AS projection_primary_present,
 (jsonb_array_length(a.values)>0) AS projection_additional_present,
 CASE WHEN jsonb_array_length(p.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga,
 CASE WHEN jsonb_array_length(p.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(p.values) v)::text END AS f_044_osnovnaya_usluga_id,
 CASE WHEN jsonb_array_length(a.values)>0 THEN (SELECT jsonb_agg(v->'value') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi,
 CASE WHEN jsonb_array_length(a.values)>0 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a.values) v WHERE coalesce(v->>'enum_id','') !~ '^[0-9]+$') THEN (SELECT jsonb_agg(v->>'enum_id') FROM jsonb_array_elements(a.values) v)::text END AS f_045_dopolnitelnye_uslugi_id,
 CASE WHEN jsonb_array_length(m.values)=1 THEN m.values->0->>'value' END AS f_047_ploshchad_pomeshcheniya
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302383).values[*]') AS values) p
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302385).values[*]') AS values) a
 CROSS JOIN LATERAL (SELECT jsonb_path_query_array(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 1596476).values[*]') AS values) m
 WHERE s.section_id=3 AND s.record_kind='leads' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.history WITH (security_barrier=true) AS
 SELECT s.record_id,
 CASE WHEN s.raw_payload->>'id'=s.external_record_id THEN s.external_record_id END AS f_083_id_sobytiya_izmeneniya_sdelki,
 CASE WHEN s.raw_payload->>'entity_type'='lead' THEN s.raw_payload->>'entity_id' END AS f_084_id_sdelki,
 avenue_sales_projection.epoch(s.raw_payload->>'created_at') AS f_085_data_i_vremya_izmeneniya_at,
 s.raw_payload->>'created_by' AS f_086_id_sotrudnika_sovershivshego_izmen,
 NULL::text AS f_087_predydushchiy_etap,
 b.status->>'id' AS f_087_predydushchiy_etap_id,
 NULL::text AS f_088_novyy_etap,
 a.status->>'id' AS f_088_novyy_etap_id,
 NULL::text AS f_089_predydushchiy_otvetstvennyy,
 b.manager->>'id' AS f_089_predydushchiy_otvetstvennyy_id,
 NULL::text AS f_090_novyy_otvetstvennyy,
 a.manager->>'id' AS f_090_novyy_otvetstvennyy_id,
 avenue_sales_projection.amount(b.sale->>'sale') AS f_091_predydushchiy_byudzhet,
 avenue_sales_projection.amount(a.sale->>'sale') AS f_092_novyy_byudzhet,
 CASE WHEN f.field_id IN ('2302383','2302385','1596476') THEN f.field_id END AS f_095_id_izmenennogo_polzovatelskogo_pol,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN b.custom->>'text' END AS f_096_predydushchee_znachenie_polya,
 CASE WHEN f.field_id IN ('2302383','2302385') THEN b.custom->>'enum_id' END AS f_096_predydushchee_znachenie_polya_id,
 CASE WHEN f.field_id IN ('1596476','2302385') THEN a.custom->>'text' END AS f_097_novoe_znachenie_polya,
 CASE WHEN f.field_id IN ('2302383','2302385') THEN a.custom->>'enum_id' END AS f_097_novoe_znachenie_polya_id,
 b.status->>'pipeline_id' AS f_098_predydushchaya_voronka_id,
 a.status->>'pipeline_id' AS f_099_novaya_voronka_id,
 s.raw_payload->>'type' AS source_event_type,
 (b.custom IS NOT NULL) AS projection_old_custom_present,
 (a.custom IS NOT NULL) AS projection_new_custom_present,
 (jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].custom_field_value'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].custom_field_value'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].lead_status'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_before[*].responsible_user'))>1 OR jsonb_array_length(jsonb_path_query_array(s.raw_payload,'$.value_after[*].responsible_user'))>1) AS projection_ambiguous
 FROM public.source_records s
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_before[*].custom_field_value') custom) b
 CROSS JOIN LATERAL (SELECT
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].lead_status') status,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].responsible_user') manager,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].sale_field_value') sale,
  jsonb_path_query_first(s.raw_payload,'$.value_after[*].custom_field_value') custom) a
 CROSS JOIN LATERAL (SELECT coalesce(a.custom->>'field_id',b.custom->>'field_id') field_id) f
 WHERE s.section_id=4 AND s.record_kind='events' AND s.update_policy='A2' AND s.analysis_run_id IS NULL;
CREATE VIEW avenue_sales_projection.stage_dictionary WITH (security_barrier=true) AS
 SELECT record_id,raw_payload->>'pipeline_id' AS f_230_id_voronki_fiz_otdel,
 raw_payload->>'id' AS f_232_id_etapa,raw_payload->>'name' AS f_233_nazvanie_etapa
 FROM public.source_records WHERE section_id=12 AND record_kind='pipeline_statuses' AND analysis_run_id IS NULL;
REVOKE ALL ON ALL TABLES IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA avenue_sales_projection FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_onlinepbx,avenue_summari,avenue_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA avenue_sales_projection TO avenue_math_reader;
-- View functions are SECURITY INVOKER and do not read data; grant only these pure converters.
GRANT EXECUTE ON FUNCTION avenue_sales_projection.epoch(text),avenue_sales_projection.amount(text) TO avenue_math_reader;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_sales_projection FROM avenue_sales_projector;
GRANT USAGE ON SCHEMA avenue_sales_projection TO avenue_math_reader;
DO $check$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_sales_projector' AND (rolcanlogin OR rolbypassrls OR rolsuper OR rolcreaterole OR rolcreatedb)) THEN RAISE EXCEPTION 'unsafe projection owner'; END IF;
 IF has_column_privilege('avenue_math_login','public.source_records','raw_payload','SELECT') OR has_schema_privilege('avenue_math_login','avenue_sales_projection','CREATE') OR pg_has_role('avenue_math_login','avenue_sales_projector','MEMBER') THEN RAISE EXCEPTION 'raw or DDL access granted'; END IF;
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND (has_table_privilege('anon',c.oid,'SELECT') OR has_table_privilege('authenticated',c.oid,'SELECT') OR has_table_privilege('service_role',c.oid,'SELECT') OR NOT has_table_privilege('avenue_math_login',c.oid,'SELECT'))) THEN RAISE EXCEPTION 'projection ACL regression'; END IF;
END $check$;
