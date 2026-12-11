-- P0-02 candidate: deploy only after P0-04/P0-11 and publication compatibility tests.
-- User-facing RPCs are scoped by an administrator-managed mapping. No client table grants.
BEGIN;
DO $role$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='avenue_dashboard') THEN
   CREATE ROLE avenue_dashboard NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='avenue_dashboard' AND (rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)) THEN
   RAISE EXCEPTION 'unsafe dashboard role';
 END IF;
END $role$;
-- Managed auth schema permissions cannot be granted by postgres directly.
-- This is one-way inheritance: authenticated cannot SET ROLE avenue_dashboard.
GRANT authenticated TO avenue_dashboard WITH INHERIT TRUE, SET FALSE;
GRANT avenue_dashboard TO postgres WITH SET TRUE;
CREATE SCHEMA avenue_private AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA avenue_private FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA avenue_private TO authenticated, avenue_dashboard;
GRANT CREATE ON SCHEMA avenue_private TO avenue_dashboard;
GRANT USAGE ON SCHEMA public, analytics TO avenue_dashboard;
CREATE TABLE public.app_user_access (
 user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
 crm_manager_id text,
 app_role text NOT NULL CHECK (app_role IN ('owner','sales_head','manager','auditor')),
 is_active boolean NOT NULL DEFAULT false,
 CHECK (app_role <> 'manager' OR (nullif(btrim(crm_manager_id),'') IS NOT NULL AND length(crm_manager_id)<=128))
);
ALTER TABLE public.app_user_access ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.app_user_access FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON public.app_user_access TO avenue_dashboard;
CREATE POLICY dashboard_mapping ON public.app_user_access FOR SELECT TO avenue_dashboard
USING (user_id=(SELECT auth.uid()) AND is_active);
GRANT SELECT ON analytics.fact_sales_events,analytics.fact_sale_services,analytics.sales_publication_state TO avenue_dashboard;
GRANT EXECUTE ON FUNCTION analytics.get_sales_dashboard_v1(jsonb),analytics.get_sales_deals_v1(jsonb,integer,integer) TO avenue_dashboard;
ALTER TABLE analytics.fact_sales_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.fact_sale_services ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.sales_publication_state ENABLE ROW LEVEL SECURITY;
-- Retain compatibility with P0-04 grants; restrictive policies cannot be bypassed
-- by a pre-existing permissive avenue_dashboard_select policy.
CREATE POLICY dashboard_events_allow ON analytics.fact_sales_events FOR SELECT TO avenue_dashboard USING (true);
CREATE POLICY dashboard_events_scope ON analytics.fact_sales_events AS RESTRICTIVE FOR SELECT TO avenue_dashboard USING (
 EXISTS (SELECT 1 FROM public.app_user_access a WHERE a.user_id=(SELECT auth.uid()) AND a.is_active
   AND (a.app_role IN ('owner','sales_head') OR (a.app_role='manager' AND a.crm_manager_id=manager_id)))
);
CREATE POLICY dashboard_services_allow ON analytics.fact_sale_services FOR SELECT TO avenue_dashboard USING (true);
CREATE POLICY dashboard_services_scope ON analytics.fact_sale_services AS RESTRICTIVE FOR SELECT TO avenue_dashboard USING (
 EXISTS (SELECT 1 FROM analytics.fact_sales_events e WHERE e.sales_event_id=fact_sale_services.sales_event_id)
);
CREATE POLICY dashboard_state_allow ON analytics.sales_publication_state FOR SELECT TO avenue_dashboard USING (true);
CREATE POLICY dashboard_state_scope ON analytics.sales_publication_state AS RESTRICTIVE FOR SELECT TO avenue_dashboard USING (
 state_id=1 AND EXISTS (SELECT 1 FROM public.app_user_access a WHERE a.user_id=(SELECT auth.uid()) AND a.is_active
 AND a.app_role IN ('owner','sales_head','manager'))
);
-- These two SQL wrappers are the only client entrypoints. Private functions are
-- owned by a non-login, NOBYPASSRLS role, not by postgres or service_role.
SET LOCAL ROLE avenue_dashboard;
CREATE FUNCTION avenue_private.authorized_sales_filters(p_filters jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog AS $fn$
DECLARE mapping record; k text; v jsonb; date_from date; date_to date;
BEGIN
 IF auth.uid() IS NULL THEN RAISE EXCEPTION 'authentication required' USING ERRCODE='42501'; END IF;
 SELECT a.app_role,a.crm_manager_id INTO mapping FROM public.app_user_access a
 WHERE a.user_id=auth.uid() AND a.is_active;
 IF NOT FOUND OR mapping.app_role NOT IN ('owner','sales_head','manager') THEN
   RAISE EXCEPTION 'sales access denied' USING ERRCODE='42501';
 END IF;
 IF jsonb_typeof(p_filters) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'invalid filters' USING ERRCODE='22023'; END IF;
 FOR k,v IN SELECT key,value FROM jsonb_each(p_filters) LOOP
   IF k NOT IN ('date_from','date_to','event_type','manager_id','primary_service_id','additional_service_id','service_direction_id','premises_type_id','source_id','sales_direction')
      OR jsonb_typeof(v) IS DISTINCT FROM 'string' OR length(v#>>'{}')>128 OR (v#>>'{}')~'[[:cntrl:]]' THEN
      RAISE EXCEPTION 'invalid filters' USING ERRCODE='22023';
   END IF;
 END LOOP;
 IF coalesce(p_filters->>'date_from','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' OR coalesce(p_filters->>'date_to','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END IF;
 BEGIN
   date_from=(p_filters->>'date_from')::date; date_to=(p_filters->>'date_to')::date;
 EXCEPTION WHEN datetime_field_overflow OR invalid_datetime_format THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END;
 IF date_from>date_to OR to_char(date_from,'YYYY-MM-DD')<>p_filters->>'date_from' OR to_char(date_to,'YYYY-MM-DD')<>p_filters->>'date_to' THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END IF;
 IF coalesce(p_filters->>'event_type','won') NOT IN ('created','booked','completed','won','lost','cancelled') THEN
   RAISE EXCEPTION 'invalid event type' USING ERRCODE='22023';
 END IF;
 IF mapping.app_role='manager' THEN
   IF nullif(p_filters->>'manager_id','') IS NOT NULL AND p_filters->>'manager_id'<>mapping.crm_manager_id THEN
     RAISE EXCEPTION 'manager scope denied' USING ERRCODE='42501';
   END IF;
   p_filters=jsonb_set(p_filters,'{manager_id}',to_jsonb(mapping.crm_manager_id),true);
 END IF;
 RETURN p_filters;
END $fn$;
CREATE FUNCTION avenue_private.sales_dashboard(p_filters jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fn$
DECLARE checked jsonb; result jsonb; scoped_role text;
BEGIN
 checked=avenue_private.authorized_sales_filters(p_filters);
 SELECT app_role INTO scoped_role FROM public.app_user_access WHERE user_id=auth.uid();
 result=analytics.get_sales_dashboard_v1(checked);
 IF scoped_role='manager' AND result IS NOT NULL THEN
   result=jsonb_set(result,'{source_event_count}','null'::jsonb,true);
 END IF;
 RETURN result;
END $fn$;
CREATE FUNCTION avenue_private.sales_deals(p_filters jsonb,p_limit integer,p_offset integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fn$
DECLARE checked jsonb; result jsonb; total bigint; publication record;
BEGIN
 checked=avenue_private.authorized_sales_filters(p_filters);
 IF p_limit IS NULL OR p_limit<1 OR p_limit>100 OR p_offset IS NULL OR p_offset<0 THEN
   RAISE EXCEPTION 'invalid pagination' USING ERRCODE='22023';
 END IF;
 SELECT status,published_version,history_start,history_end INTO publication FROM analytics.sales_publication_state WHERE state_id=1;
 IF NOT FOUND OR publication.status NOT IN ('ready','published_with_gaps') OR coalesce(publication.published_version,0)<1
   OR publication.history_start IS NULL OR publication.history_end IS NULL
   OR publication.history_start>(checked->>'date_from')::date OR publication.history_end<(checked->>'date_to')::date THEN
   RETURN jsonb_build_object('rows','[]'::jsonb,'total_count',NULL,'available',false,'status',coalesce(publication.status,'unavailable'));
 END IF;
 SELECT coalesce(jsonb_agg(to_jsonb(d)),'[]'::jsonb),coalesce(max(d.total_count),0)
 INTO result,total FROM analytics.get_sales_deals_v1(checked,p_limit,p_offset) d;
 RETURN jsonb_build_object('rows',result,'total_count',total,'available',true,'status',publication.status,'data_version',publication.published_version);
END $fn$;
REVOKE ALL ON FUNCTION avenue_private.authorized_sales_filters(jsonb),avenue_private.sales_dashboard(jsonb),avenue_private.sales_deals(jsonb,integer,integer) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION avenue_private.sales_dashboard(jsonb),avenue_private.sales_deals(jsonb,integer,integer) TO authenticated;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_private FROM avenue_dashboard;
CREATE FUNCTION public.get_sales_dashboard_scoped_v1(p_filters jsonb)
RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path=pg_catalog AS $fn$
 SELECT avenue_private.sales_dashboard(p_filters)
$fn$;
CREATE FUNCTION public.get_sales_deals_scoped_v1(p_filters jsonb,p_limit integer DEFAULT 50,p_offset integer DEFAULT 0)
RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path=pg_catalog AS $fn$
 SELECT avenue_private.sales_deals(p_filters,p_limit,p_offset)
$fn$;
REVOKE ALL ON FUNCTION public.get_sales_dashboard_scoped_v1(jsonb),public.get_sales_deals_scoped_v1(jsonb,integer,integer) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.get_sales_dashboard_scoped_v1(jsonb),public.get_sales_deals_scoped_v1(jsonb,integer,integer) TO authenticated;
-- Auditor has no sales entitlement until the auditor's business scope is approved.
-- No actual user is assigned an owner/manager role by this migration.
COMMIT;
