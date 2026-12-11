-- P0-01: prepared containment; DO NOT apply to production without owner approval.
-- Inventory verified 2026-12-11: 54 tables in public/analytics, 53 RLS disabled.
-- 49 public tables grant TRUNCATE/REFERENCES to anon/authenticated.
-- PostgreSQL TRUNCATE is NOT protected by row-level security.
BEGIN;
DO $$
DECLARE
  actual_count integer;
  disabled_count integer;
  item record;
BEGIN
  SELECT count(*), count(*) FILTER (WHERE NOT c.relrowsecurity)
  INTO actual_count, disabled_count
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics');
  IF actual_count <> 54 OR disabled_count <> 53 THEN
    RAISE EXCEPTION 'P0-01 inventory drift: found % tables and % without RLS; expected 54/53', actual_count, disabled_count;
  END IF;

  -- Exclude the already-RLS-enabled OnlinePBX table; retain its existing ACLs.
  FOR item IN
    SELECT n.nspname AS schema_name, c.relname AS table_name, c.relrowsecurity
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics')
    ORDER BY n.nspname, c.relname
  LOOP
    EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE %I.%I FROM anon, authenticated, PUBLIC',
      item.schema_name, item.table_name);
    IF NOT item.relrowsecurity THEN
      EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',
        item.schema_name, item.table_name);
    END IF;
  END LOOP;
END $$;
COMMIT;
