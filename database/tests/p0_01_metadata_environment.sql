-- Synthetic local-only PostgreSQL 17 environment, no customer rows and no Supabase credentials.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE supabase_admin NOLOGIN;
GRANT USAGE ON SCHEMA public TO anon,authenticated,service_role;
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

CREATE UNIQUE INDEX fixture_source_records_pkey ON public.source_records(record_id);
CREATE UNIQUE INDEX fixture_source_key ON public.source_records(section_id,record_kind,record_key) WHERE analysis_run_id IS NULL;
CREATE UNIQUE INDEX fixture_ingestion_runs_pkey ON public.ingestion_runs(run_id);
CREATE UNIQUE INDEX fixture_field_registry_pkey ON public.field_registry(registry_id);
CREATE UNIQUE INDEX fixture_field_registry_section_id_num ON public.field_registry(section_id,source_field_number);
CREATE UNIQUE INDEX fixture_src01_pk ON public.src_01_amocrm_1_kontakty_vsya_klientskaya_baza(record_id);
CREATE UNIQUE INDEX fixture_src26_pk ON public.src_26_summari_1_poluchaem_neposredstvenno_iz_sum(record_id);
CREATE UNIQUE INDEX fixture_src33_pk ON public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po(record_id);
ALTER TABLE public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po ENABLE ROW LEVEL SECURITY;
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p')
      AND c.relname <> 'src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po'
  LOOP
    EXECUTE format('GRANT TRUNCATE, REFERENCES, TRIGGER, MAINTAIN ON %I.%I TO anon,authenticated',t.nspname,t.relname);
  END LOOP;
  FOR t IN SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p')
  LOOP
    EXECUTE format('GRANT TRUNCATE, REFERENCES, TRIGGER, MAINTAIN ON %I.%I TO service_role',t.nspname,t.relname);
  END LOOP;
END $$;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA analytics TO service_role;
INSERT INTO analytics.sales_publication_state(state_id,status) VALUES (1,'blocked_missing_history');
