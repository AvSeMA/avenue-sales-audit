\set ON_ERROR_STOP on
DO $$ BEGIN IF current_database() <> 'p002_fixture' THEN RAISE EXCEPTION 'fixture only'; END IF; END $$;
CREATE SCHEMA auth;
CREATE TABLE auth.users(id uuid PRIMARY KEY);
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE
AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
GRANT USAGE ON SCHEMA auth TO authenticated;
GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated;
\ir ../p0-02/rls_candidate.sql

INSERT INTO auth.users(id) SELECT ('00000000-0000-4000-8000-00000000000'||i)::uuid FROM generate_series(1,6) i;
INSERT INTO public.app_user_access(user_id,crm_manager_id,app_role,is_active) VALUES
 ('00000000-0000-4000-8000-000000000001',NULL,'owner',true),
 ('00000000-0000-4000-8000-000000000002',NULL,'sales_head',true),
 ('00000000-0000-4000-8000-000000000003','A','manager',true),
 ('00000000-0000-4000-8000-000000000004','A','manager',false),
 ('00000000-0000-4000-8000-000000000005',NULL,'auditor',true);
UPDATE analytics.sales_publication_state SET status='ready',published_version=1,history_start='2026-10-01',history_end='2026-12-31',source_event_count=2 WHERE state_id=1;
INSERT INTO analytics.fact_sales_events(deal_id,event_type,event_date,event_at,manager_id,manager_name,current_budget,data_quality_status,data_version)
 VALUES ('A-1','won','2026-11-01','2026-11-01T10:00:00Z','A','Manager A',100,'verified',1),
        ('B-1','won','2026-11-01','2026-11-01T10:00:00Z','B','Manager B',200,'verified',1);
INSERT INTO analytics.fact_sale_services(sales_event_id,deal_id,service_id,service_name,service_role,quantity)
 SELECT sales_event_id,deal_id,manager_id||'-service',manager_id||' service','primary',1 FROM analytics.fact_sales_events;
DO $$
BEGIN
 IF pg_has_role('authenticated','avenue_dashboard','MEMBER') OR pg_has_role('anon','avenue_dashboard','MEMBER') THEN
   RAISE EXCEPTION 'client role escalation';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p')
 AND (NOT c.relrowsecurity OR has_table_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
 OR has_table_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
 OR has_any_column_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
 OR has_any_column_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN
   RAISE EXCEPTION 'client table ACL/RLS regression';
 END IF;
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_dashboard' AND (rolcanlogin OR rolbypassrls OR rolsuper)) THEN
   RAISE EXCEPTION 'unsafe dashboard role';
 END IF;
END $$;

SET ROLE anon;
DO $$ BEGIN
 BEGIN PERFORM public.get_sales_dashboard_scoped_v1('{"date_from":"2026-11-01","date_to":"2026-11-02"}'); RAISE EXCEPTION 'anon RPC allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;

SET ROLE authenticated;
SET request.jwt.claim.sub='00000000-0000-4000-8000-000000000003';
DO $$
DECLARE f jsonb:='{"date_from":"2026-11-01","date_to":"2026-11-02"}'; d jsonb; detail jsonb;
BEGIN
 d=public.get_sales_dashboard_scoped_v1(f);
 IF (d#>>'{metrics,deals_count}')::int IS DISTINCT FROM 1 OR (d#>>'{metrics,budget_sum}')::numeric IS DISTINCT FROM 100::numeric
    OR d->'source_event_count' IS DISTINCT FROM 'null'::jsonb
    OR jsonb_array_length(d#>'{filter_options,managers}') IS DISTINCT FROM 1
    OR d#>>'{filter_options,managers,0,id}' IS DISTINCT FROM 'A' THEN RAISE EXCEPTION 'manager dashboard scope failed'; END IF;
 detail=public.get_sales_deals_scoped_v1(f,50,0);
 IF detail->>'available' IS DISTINCT FROM 'true' OR (detail->>'total_count')::int IS DISTINCT FROM 1
    OR detail#>>'{rows,0,manager_id}' IS DISTINCT FROM 'A' THEN RAISE EXCEPTION 'manager details scope failed'; END IF;
 BEGIN PERFORM public.get_sales_dashboard_scoped_v1(f||'{"manager_id":"B"}'); RAISE EXCEPTION 'foreign manager filter accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.get_sales_deals_scoped_v1(f||'{"manager_id":"B"}',50,0); RAISE EXCEPTION 'foreign manager drill-down accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.get_sales_dashboard_scoped_v1(f||'{"date_from":"2026-11-31"}'); RAISE EXCEPTION 'invalid date accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 BEGIN PERFORM public.get_sales_deals_scoped_v1(f,-1,0); RAISE EXCEPTION 'invalid limit accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 BEGIN PERFORM public.get_sales_dashboard_scoped_v1(f||'{"unknown":"x"}'); RAISE EXCEPTION 'unknown filter accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 BEGIN PERFORM 1 FROM public.app_user_access; RAISE EXCEPTION 'mapping table directly exposed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM 1 FROM analytics.fact_sales_events; RAISE EXCEPTION 'fact table directly exposed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM avenue_private.authorized_sales_filters(f); RAISE EXCEPTION 'private helper directly executable';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SET ROLE avenue_dashboard;
DO $$
BEGIN
 IF (SELECT count(*) FROM analytics.fact_sales_events)<>1 OR (SELECT count(*) FROM analytics.fact_sale_services)<>1 OR
    EXISTS(SELECT 1 FROM analytics.fact_sales_events WHERE manager_id<>'A') THEN RAISE EXCEPTION 'database RLS scope failed'; END IF;
 BEGIN UPDATE analytics.fact_sales_events SET current_budget=999; RAISE EXCEPTION 'dashboard write allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SET ROLE authenticated;
DO $$
DECLARE f jsonb:='{"date_from":"2026-11-01","date_to":"2026-11-02"}'; i int; d jsonb;
BEGIN
 FOR i IN 1..2 LOOP
   PERFORM set_config('request.jwt.claim.sub','00000000-0000-4000-8000-00000000000'||i,true);
   d=public.get_sales_dashboard_scoped_v1(f);
   IF (d#>>'{metrics,deals_count}')::int IS DISTINCT FROM 2 OR (d#>>'{metrics,budget_sum}')::numeric IS DISTINCT FROM 300::numeric THEN
     RAISE EXCEPTION 'owner/head scope failed'; END IF;
 END LOOP;
 FOR i IN 4..6 LOOP
   PERFORM set_config('request.jwt.claim.sub','00000000-0000-4000-8000-00000000000'||i,true);
   BEGIN PERFORM public.get_sales_dashboard_scoped_v1(f); RAISE EXCEPTION 'unentitled user allowed';
   EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 END LOOP;
END $$;
RESET ROLE;
UPDATE analytics.sales_publication_state SET status='blocked_missing_history',published_version=0 WHERE state_id=1;
SET ROLE authenticated;
SET request.jwt.claim.sub='00000000-0000-4000-8000-000000000003';
DO $$
DECLARE d jsonb;
BEGIN
 d=public.get_sales_deals_scoped_v1('{"date_from":"2026-11-01","date_to":"2026-11-02"}',50,0);
 IF d->>'available' IS DISTINCT FROM 'false' OR d->'total_count' IS DISTINCT FROM 'null'::jsonb OR d->'rows' IS DISTINCT FROM '[]'::jsonb
 THEN RAISE EXCEPTION 'unpublished detail leakage'; END IF;
END $$;
RESET ROLE;
SELECT 'P0-02 scoped RPC + direct ACL + RLS checks PASS' AS result;
