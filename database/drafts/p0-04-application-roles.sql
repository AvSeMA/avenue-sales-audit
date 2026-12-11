-- DRAFT ONLY: not a production migration. No login, passwords or role membership.
-- Requires P0-04 baseline, P0-11 and isolated tests before promotion.
BEGIN;
CREATE ROLE avenue_dashboard NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_etl NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE avenue_publisher NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT USAGE ON SCHEMA analytics TO avenue_dashboard;
GRANT SELECT ON analytics.fact_sales_events, analytics.fact_sale_services, analytics.sales_publication_state TO avenue_dashboard;
CREATE POLICY avenue_dashboard_select ON analytics.fact_sales_events FOR SELECT TO avenue_dashboard USING (true);
CREATE POLICY avenue_dashboard_select ON analytics.fact_sale_services FOR SELECT TO avenue_dashboard USING (true);
CREATE POLICY avenue_dashboard_select ON analytics.sales_publication_state FOR SELECT TO avenue_dashboard USING (true);
GRANT EXECUTE ON FUNCTION analytics.get_sales_dashboard_v1(jsonb), analytics.get_sales_deals_v1(jsonb, integer, integer) TO avenue_dashboard;
-- ETL/publisher intentionally remain without grants until SQL access inventory
-- and regression tests confirm table, sequence, trigger and function dependencies.
-- Do not grant roles to authenticator or authenticated.
-- Existing consumers are unchanged; switch credentials only after approval.
COMMIT;
