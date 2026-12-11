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
      FOREACH privilege_name IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'] LOOP
        IF has_table_privilege(role_name, tbl.oid, privilege_name) THEN
          RAISE EXCEPTION 'Unexpected % privilege for % on %.%', privilege_name, role_name, tbl.schema_name, tbl.table_name;
        END IF;
      END LOOP;
    END LOOP;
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

-- Separately test client HTTP 401/403 and server RPC success in staging.
-- SQL alone cannot establish that actual deployed Data API schema exposure and
-- end-user authentication are correct.
