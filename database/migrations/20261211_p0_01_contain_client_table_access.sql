-- P0-01 containment. APPLIED to production on 2026-12-11 as migration 20261211163243; do not re-run manually.
-- Production snapshot 2026-12-11: 54 tables in public/analytics; 53 missing RLS.
-- Public tables carry client TRUNCATE/REFERENCES/TRIGGER/MAINTAIN grants; RLS does not protect TRUNCATE.
-- User tables are postgres-owned; Supabase's separate supabase_admin defaults are platform-managed.
BEGIN;
DO $$
DECLARE
  actual_count integer;
  disabled_count integer;
  unexpected_owner_count integer;
  item record;
  col record;
  seq record;
BEGIN
  SELECT count(*), count(*) FILTER (WHERE NOT c.relrowsecurity),
         count(*) FILTER (WHERE pg_get_userbyid(c.relowner) <> 'postgres')
    INTO actual_count, disabled_count, unexpected_owner_count
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics');
  IF actual_count <> 54 OR disabled_count <> 53 OR unexpected_owner_count <> 0 THEN
    RAISE EXCEPTION
      'P0-01 drift: found % tables, % missing RLS, % non-postgres owners; expected 54/53/0',
      actual_count, disabled_count, unexpected_owner_count;
  END IF;

  FOR item IN
    SELECT n.nspname AS schema_name, c.relname AS table_name,
           c.oid AS table_oid, c.relrowsecurity
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics')
    ORDER BY n.nspname, c.relname
  LOOP
    EXECUTE format(
      'REVOKE ALL PRIVILEGES ON TABLE %I.%I FROM anon, authenticated, PUBLIC',
      item.schema_name, item.table_name
    );

    -- The application uses service_role only for the analytics schema.
    -- Collectors connect as postgres; remove unnecessary service_role access to public tables.
    IF item.schema_name = 'public' THEN
      EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE %I.%I FROM service_role',
        item.schema_name, item.table_name);
    END IF;

    -- Revoke any explicit column ACLs as well; table-level REVOKE alone does not clear them.
    FOR col IN
      SELECT attname
      FROM pg_attribute
      WHERE attrelid=item.table_oid AND attnum > 0 AND NOT attisdropped
    LOOP
      EXECUTE format(
        'REVOKE SELECT (%1$I), INSERT (%1$I), UPDATE (%1$I), REFERENCES (%1$I) ON TABLE %2$I.%3$I FROM anon, authenticated, PUBLIC',
        col.attname, item.schema_name, item.table_name
      );
      IF item.schema_name = 'public' THEN
        EXECUTE format(
          'REVOKE SELECT (%1$I), INSERT (%1$I), UPDATE (%1$I), REFERENCES (%1$I) ON TABLE %2$I.%3$I FROM service_role',
          col.attname, item.schema_name, item.table_name
        );
      END IF;
    END LOOP;

    IF NOT item.relrowsecurity THEN
      EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',
        item.schema_name, item.table_name);
    END IF;
  END LOOP;

  -- Existing public sequences are server-internal. Keep analytics sequence grants unchanged.
  FOR seq IN
    SELECT n.nspname AS schema_name, c.relname AS sequence_name
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE c.relkind='S' AND n.nspname='public'
  LOOP
    EXECUTE format('REVOKE ALL PRIVILEGES ON SEQUENCE %I.%I FROM anon, authenticated, service_role, PUBLIC',
      seq.schema_name, seq.sequence_name);
  END LOOP;

  -- Harden future public objects created by postgres (the owner of all 54 current application tables).
  -- supabase_admin is a separate platform superuser and postgres cannot alter its default ACLs.
  EXECUTE
    'ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL PRIVILEGES ON TABLES FROM anon, authenticated, service_role, PUBLIC';
  EXECUTE
    'ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL PRIVILEGES ON SEQUENCES FROM anon, authenticated, service_role, PUBLIC';
  -- PUBLIC EXECUTE is a PostgreSQL global default; a schema-scoped REVOKE cannot cancel it.
  EXECUTE
    'ALTER DEFAULT PRIVILEGES FOR ROLE postgres REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC';
  EXECUTE
    'ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated, service_role';
END $$;
COMMIT;
