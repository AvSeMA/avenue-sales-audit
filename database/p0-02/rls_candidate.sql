-- P0-02 candidate; staging only until P0-04/P0-11 and P0-08 are verified.
BEGIN;
DO $$
DECLARE r record;
BEGIN
 FOR r IN SELECT n.nspname AS schema_name,c.relname AS table_name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p')
 LOOP
  EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',r.schema_name,r.table_name);
 END LOOP;
END $$;
CREATE TABLE public.app_user_access (
 user_id uuid PRIMARY KEY REFERENCES auth.users(id),
 crm_manager_id text,
 app_role text NOT NULL CHECK (app_role IN ('owner','sales_head','manager','auditor')),
 is_active boolean NOT NULL DEFAULT false,
 CHECK (app_role <> 'manager' OR nullif(btrim(crm_manager_id),'') IS NOT NULL)
);
ALTER TABLE public.app_user_access ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.app_user_access FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.app_user_access TO authenticated;
CREATE POLICY own_mapping ON public.app_user_access FOR SELECT TO authenticated USING (user_id=(SELECT auth.uid()));
-- Administrative writes remain restricted to database administrator; no browser DML grant.
CREATE POLICY sales_scope ON analytics.fact_sales_events FOR SELECT TO authenticated USING (
 EXISTS (SELECT 1 FROM public.app_user_access a WHERE a.user_id=(SELECT auth.uid()) AND a.is_active AND
 (a.app_role IN ('owner','sales_head') OR (a.app_role='manager' AND a.crm_manager_id=manager_id)))
);
CREATE POLICY mart_scope ON analytics.mart_sales_daily FOR SELECT TO authenticated USING (
 EXISTS (SELECT 1 FROM public.app_user_access a WHERE a.user_id=(SELECT auth.uid()) AND a.is_active AND
 (a.app_role IN ('owner','sales_head') OR (a.app_role='manager' AND a.crm_manager_id=manager_id)))
);
-- Services intentionally remain inaccessible: production has no service data_version.
-- Do not grant analytics access until version-aware publication and server routes are verified.
COMMIT;
