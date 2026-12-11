-- P0-01 negative privilege regression checks. Execute ONLY after migration in isolated DB/staging.
-- Fail closed on unexpected object count / grants.
DO $$
DECLARE
  tbl record;
  role_name text;
  privilege_name text;
  cnt integer := 0;
  col record;
BEGIN
  FOR tbl IN
    SELECT n.nspname AS schema_name, c.relname AS table_name, c.oid, c.relrowsecurity
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p')
  LOOP
    cnt := cnt + 1;
    IF NOT tbl.relrowsecurity THEN
      RAISE EXCEPTION 'RLS missing for %.%', tbl.schema_name, tbl.table_name;
    END IF;
    FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
      FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'] LOOP
        IF has_table_privilege(role_name, tbl.oid, privilege_name) THEN
          RAISE EXCEPTION 'Unexpected % privilege for % on %.%', privilege_name, role_name, tbl.schema_name, tbl.table_name;
        END IF;
      END LOOP;
    END LOOP;
    IF tbl.schema_name='public' THEN
      FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'] LOOP
        IF has_table_privilege('service_role', tbl.oid, privilege_name) THEN
          RAISE EXCEPTION 'Unexpected public table % privilege for service_role on %', privilege_name, tbl.table_name;
        END IF;
      END LOOP;
    END IF;
    FOR col IN
      SELECT attname FROM pg_attribute
      WHERE attrelid=tbl.oid AND attnum > 0 AND NOT attisdropped
    LOOP
      FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
        FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','REFERENCES'] LOOP
          IF has_column_privilege(role_name, tbl.oid, col.attname, privilege_name) THEN
            RAISE EXCEPTION 'Unexpected column % for % on %.%.%',
              privilege_name, role_name, tbl.schema_name, tbl.table_name, col.attname;
          END IF;
        END LOOP;
      END LOOP;
      IF tbl.schema_name='public' THEN
        FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','REFERENCES'] LOOP
          IF has_column_privilege('service_role', tbl.oid, col.attname, privilege_name) THEN
            RAISE EXCEPTION 'Unexpected public column % privilege for service_role on %.%',
              privilege_name, tbl.table_name, col.attname;
          END IF;
        END LOOP;
      END IF;
    END LOOP;
  END LOOP;
  IF cnt <> 54 THEN
    RAISE EXCEPTION 'Inventory drift: expected 54 tables, got %', cnt;
  END IF;
END $$;

-- Existing service_role analytics access must remain; never grant it to browsers.
DO $$
DECLARE tbl record;
BEGIN
  FOR tbl IN SELECT c.oid,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='analytics' AND c.relkind IN ('r','p') LOOP
    IF NOT has_table_privilege('service_role',tbl.oid,'SELECT')
       OR NOT has_table_privilege('service_role',tbl.oid,'INSERT')
       OR NOT has_table_privilege('service_role',tbl.oid,'UPDATE')
       OR NOT has_table_privilege('service_role',tbl.oid,'DELETE') THEN
      RAISE EXCEPTION 'service_role analytics access changed: %',tbl.relname;
    END IF;
  END LOOP;
END $$;

-- Existing public sequences must not be usable by API roles or service_role.
DO $$
DECLARE seq record; role_name text; privilege_name text;
BEGIN
  FOR seq IN SELECT c.oid,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind='S' LOOP
    FOREACH role_name IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
      FOREACH privilege_name IN ARRAY ARRAY['USAGE','SELECT','UPDATE'] LOOP
        IF has_sequence_privilege(role_name,seq.oid,privilege_name) THEN
          RAISE EXCEPTION 'Unexpected % privilege for % on public sequence %',
            privilege_name,role_name,seq.relname;
        END IF;
      END LOOP;
    END LOOP;
  END LOOP;
END $$;

-- Create new public objects under both production creator roles to prove default ACLs stay closed.
CREATE TABLE public.p0_01_default_probe_postgres (id bigint);
CREATE SEQUENCE public.p0_01_default_probe_postgres_seq;
CREATE FUNCTION public.p0_01_default_probe_postgres_fn() RETURNS integer
  LANGUAGE sql AS 'SELECT 1';

SET ROLE supabase_admin;
CREATE TABLE public.p0_01_default_probe_admin (id bigint);
CREATE SEQUENCE public.p0_01_default_probe_admin_seq;
CREATE FUNCTION public.p0_01_default_probe_admin_fn() RETURNS integer
  LANGUAGE sql AS 'SELECT 1';
RESET ROLE;

DO $$
DECLARE obj record; role_name text; privilege_name text; fn regprocedure;
BEGIN
  FOR obj IN SELECT c.oid,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname IN ('p0_01_default_probe_postgres','p0_01_default_probe_admin')
      AND c.relkind='r' LOOP
    FOREACH role_name IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
      FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'] LOOP
        IF has_table_privilege(role_name,obj.oid,privilege_name) THEN
          RAISE EXCEPTION 'Future table default leaked % to % on %',privilege_name,role_name,obj.relname;
        END IF;
      END LOOP;
    END LOOP;
  END LOOP;

  FOR obj IN SELECT c.oid,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname IN ('p0_01_default_probe_postgres_seq','p0_01_default_probe_admin_seq')
      AND c.relkind='S' LOOP
    FOREACH role_name IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
      FOREACH privilege_name IN ARRAY ARRAY['USAGE','SELECT','UPDATE'] LOOP
        IF has_sequence_privilege(role_name,obj.oid,privilege_name) THEN
          RAISE EXCEPTION 'Future sequence default leaked % to % on %',privilege_name,role_name,obj.relname;
        END IF;
      END LOOP;
    END LOOP;
  END LOOP;

  FOREACH fn IN ARRAY ARRAY[
    'public.p0_01_default_probe_postgres_fn()'::regprocedure,
    'public.p0_01_default_probe_admin_fn()'::regprocedure
  ] LOOP
    IF has_function_privilege('anon',fn,'EXECUTE')
       OR has_function_privilege('authenticated',fn,'EXECUTE')
       OR has_function_privilege('service_role',fn,'EXECUTE')
       OR has_function_privilege('public',fn,'EXECUTE') THEN
      RAISE EXCEPTION 'Future public function default EXECUTE grant remains: %',fn;
    END IF;
  END LOOP;
END $$;

-- SQL tests do not establish Data API exposed-schema configuration or deployed HTTP auth.
-- Verify those separately before production rollout.
