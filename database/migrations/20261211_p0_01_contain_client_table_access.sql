-- P0-01 containment; DO NOT apply to production until role/staging review and owner approval.
-- Snapshot 2026-12-11: 54 tables in public/analytics; 53 missing RLS.
-- PostgreSQL TRUNCATE bypasses RLS; column ACLs survive table-level REVOKE.
BEGIN;
DO $$
DECLARE
  actual_count integer;
  disabled_count integer;
  item record;
  col record;
BEGIN
  SELECT count(*), count(*) FILTER (WHERE NOT c.relrowsecurity)
    INTO actual_count, disabled_count
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics');
  IF actual_count <> 54 OR disabled_count <> 53 THEN
    RAISE EXCEPTION 'P0-01 drift: found % tables, % missing RLS; expected 54/53',
      actual_count, disabled_count;
  END IF;

  FOR item IN
    SELECT n.nspname AS schema_name, c.relname AS table_name,
           c.oid AS table_oid, c.relrowsecurity
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE c.relkind IN ('r','p') AND n.nspname IN ('public','analytics')
    ORDER BY n.nspname, c.relname
  LOOP
    EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE %I.%I FROM anon, authenticated, PUBLIC',
      item.schema_name, item.table_name);

    -- PostgreSQL treats table-level and column-level ACLs separately.
    -- In production 1,434 REFERENCES column grants per client role were found.
    FOR col IN
      SELECT attname
      FROM pg_attribute
      WHERE attrelid=item.table_oid AND attnum > 0 AND NOT attisdropped
    LOOP
      EXECUTE format(
        'REVOKE SELECT (%1$I), INSERT (%1$I), UPDATE (%1$I), REFERENCES (%1$I) ON TABLE %2$I.%3$I FROM anon, authenticated, PUBLIC',
        col.attname, item.schema_name, item.table_name
      );
    END LOOP;

    IF NOT item.relrowsecurity THEN
      EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',
        item.schema_name, item.table_name);
    END IF;
  END LOOP;
END $$;
COMMIT;
