-- Necessary database release gates, read-only aggregate output.
-- A passing query is NOT full acceptance: independent source reconciliation,
-- approved methodology, retained backup, and same-version production E2E
-- require independent evidence. Never publish from this script.
WITH r AS (
 SELECT run_id,status,details->>'mode' AS mode
 FROM public.ingestion_runs WHERE lower(source_name)='amocrm'
), latest AS (
 SELECT DISTINCT ON (mode) mode,status FROM r
 WHERE mode IN ('full','backfill') ORDER BY mode,run_id DESC
), access_check AS (
 SELECT count(*) FILTER(WHERE NOT c.relrowsecurity) missing_rls,
 count(*) FILTER(WHERE has_table_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
 OR has_table_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
 OR has_any_column_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
 OR has_any_column_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,REFERENCES')) exposed
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname IN ('public','analytics','radist_raw') AND c.relkind IN ('r','p')
), roles AS (
 SELECT count(*) total,count(*) FILTER(WHERE rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)) safe
 FROM pg_roles WHERE rolname IN ('avenue_amocrm','avenue_radist','avenue_summari','avenue_onlinepbx','avenue_math_login')
), projection AS (
 SELECT count(*) total,count(*) FILTER(WHERE has_table_privilege('avenue_math_login',c.oid,'SELECT')
 AND NOT has_table_privilege('anon',c.oid,'SELECT')
 AND NOT has_table_privilege('authenticated',c.oid,'SELECT')
 AND NOT has_table_privilege('avenue_math_login',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE')) safe
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='avenue_sales_projection' AND c.relkind='v' AND c.relname IN ('deals','custom_fields','history','stage_dictionary')
), gates AS (
 SELECT 'P0-01: no exposed application tables or missing RLS' gate, missing_rls=0 AND exposed=0 pass,
 jsonb_build_object('missing_rls',missing_rls,'exposed',exposed) evidence FROM access_check
 UNION ALL SELECT 'P0-04: five non-elevated collector and math logins',total=5 AND safe=5,jsonb_build_object('roles',total,'safe',safe) FROM roles
 UNION ALL SELECT 'P0-05: no active amoCRM collection',NOT EXISTS(SELECT 1 FROM r WHERE status='running'),jsonb_build_object('running',count(*) FILTER(WHERE status='running')) FROM r
 UNION ALL SELECT 'P0-05: latest full and backfill succeeded',count(*) FILTER(WHERE status='succeeded')=2,jsonb_build_object('successful_modes',count(*) FILTER(WHERE status='succeeded')) FROM latest
 UNION ALL SELECT 'P0-07: four protected analytical projections',total=4 AND safe=4,jsonb_build_object('views',total,'safe',safe) FROM projection
 UNION ALL SELECT 'P0-08: atomic publication schema present',to_regclass('analytics.publication_runs') IS NOT NULL,jsonb_build_object('publication_runs_present',to_regclass('analytics.publication_runs') IS NOT NULL)
 UNION ALL SELECT 'P0-10: active confirmed owner entitlement',count(*)>0,jsonb_build_object('confirmed_active_owners',count(*)) FROM public.app_user_access a JOIN auth.users u ON u.id=a.user_id WHERE a.is_active AND a.app_role='owner' AND u.email_confirmed_at IS NOT NULL
)
SELECT gate,pass,evidence FROM gates ORDER BY gate;
