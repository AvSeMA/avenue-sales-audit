-- Synthetic PostgreSQL 17 ACL fixture: no production data, no production connectivity.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN;
CREATE SCHEMA analytics;
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT USAGE ON SCHEMA analytics TO service_role;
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
