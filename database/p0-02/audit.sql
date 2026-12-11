SELECT n.nspname,c.relname,c.relrowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p') AND NOT c.relrowsecurity;
SELECT n.nspname,c.relname,r.rolname
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
CROSS JOIN pg_roles r
WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p','v','m')
AND r.rolname IN ('anon','authenticated')
AND has_table_privilege(r.oid,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE');
SELECT n.nspname,p.oid::regprocedure,r.rolname
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace CROSS JOIN pg_roles r
WHERE n.nspname IN ('public','analytics') AND p.prosecdef
AND r.rolname IN ('anon','authenticated') AND has_function_privilege(r.oid,p.oid,'EXECUTE');
SELECT * FROM pg_policies WHERE schemaname IN ('public','analytics');
