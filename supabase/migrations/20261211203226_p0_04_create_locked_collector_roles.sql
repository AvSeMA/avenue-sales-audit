CREATE ROLE avenue_amocrm NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_radist NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_onlinepbx NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_summari NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_math_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_math_login NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT;
GRANT avenue_math_reader TO avenue_math_login WITH INHERIT TRUE, SET FALSE;
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('avenue_amocrm','avenue_radist','avenue_onlinepbx','avenue_summari','avenue_math_login') AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication OR rolcanlogin)) THEN RAISE EXCEPTION 'role attributes unsafe'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles r CROSS JOIN pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE r.rolname IN ('avenue_amocrm','avenue_radist','avenue_onlinepbx','avenue_summari','avenue_math_login') AND n.nspname IN ('public','analytics','radist_raw') AND c.relkind IN ('r','p') AND (has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN') OR has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'unexpected inherited table privilege'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles r CROSS JOIN pg_namespace n WHERE r.rolname IN ('avenue_amocrm','avenue_radist','avenue_onlinepbx','avenue_summari','avenue_math_login') AND n.nspname IN ('public','analytics','radist_raw') AND has_schema_privilege(r.oid,n.oid,'CREATE')) THEN RAISE EXCEPTION 'unexpected inherited DDL privilege'; END IF;
END $$;