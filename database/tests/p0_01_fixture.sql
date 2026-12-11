-- Synthetic PostgreSQL 17 ACL fixture: no production data, no production connectivity.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE supabase_admin NOLOGIN;
CREATE SCHEMA analytics;
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT USAGE, CREATE ON SCHEMA public TO supabase_admin;
GRANT USAGE ON SCHEMA analytics TO service_role;

-- Model the current Supabase default ACLs for public objects.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  GRANT TRUNCATE, REFERENCES, TRIGGER, MAINTAIN ON TABLES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  GRANT ALL ON SEQUENCES TO anon, authenticated, service_role, PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  GRANT EXECUTE ON FUNCTIONS TO anon, authenticated, service_role, PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public
  GRANT ALL ON TABLES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public
  GRANT ALL ON SEQUENCES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public
  GRANT EXECUTE ON FUNCTIONS TO anon, authenticated, service_role, PUBLIC;

DO $$
DECLARE i integer; item text;
BEGIN
  FOR i IN 1..49 LOOP
    item := format('fixture_%s', lpad(i::text,2,'0'));
    EXECUTE format('CREATE TABLE public.%I (id bigint PRIMARY KEY, payload text)', item);
    EXECUTE format('GRANT ALL ON public.%I TO anon,authenticated', item);
    EXECUTE format('GRANT REFERENCES(payload) ON public.%I TO anon,authenticated',item);
  END LOOP;
END $$;
CREATE TABLE public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po (id bigint);
ALTER TABLE public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po ENABLE ROW LEVEL SECURITY;
CREATE TABLE analytics.fact_sale_services (id bigint);
CREATE TABLE analytics.fact_sales_events (id bigint);
CREATE TABLE analytics.mart_sales_daily (id bigint);
CREATE TABLE analytics.sales_publication_state (id bigint);
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA analytics TO service_role;
