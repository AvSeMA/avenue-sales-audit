\set ON_ERROR_STOP on
-- Run only against confirmed isolated staging or disposable local PostgreSQL.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '60s';
SET LOCAL lock_timeout = '2s';
SELECT current_setting('server_version') AS postgres_version, now() AS captured_at;
SELECT n.nspname,c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,c.reltuples AS estimated_rows,pg_table_size(c.oid) AS table_bytes,pg_indexes_size(c.oid) AS index_bytes FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE (n.nspname,c.relname) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2;
SELECT schemaname,tablename,indexname,indexdef FROM pg_indexes WHERE (schemaname,tablename) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2,3;
SELECT n.nspname,c.relname,a.attname,format_type(a.atttypid,a.atttypmod) AS type,a.attnotnull FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE (n.nspname,c.relname) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2,a.attnum;
SELECT n.nspname,c.relname,k.conname,k.contype,k.convalidated,pg_get_constraintdef(k.oid) AS definition FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE (n.nspname,c.relname) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2,3;
SELECT s.schemaname,s.relname,s.indexrelname,s.idx_scan,s.idx_tup_read,s.idx_tup_fetch,pg_relation_size(s.indexrelid) AS bytes,i.indisvalid,i.indisready,i.indislive FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid=s.indexrelid JOIN pg_class c ON c.oid=s.relid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE (n.nspname,c.relname) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2,3;
SELECT s.schemaname,s.relname,s.n_tup_ins,s.n_tup_upd,s.n_tup_del,s.n_tup_hot_upd,s.n_live_tup,s.last_analyze,s.last_autoanalyze FROM pg_stat_user_tables s JOIN pg_class c ON c.oid=s.relid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE (n.nspname,c.relname) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2;
SELECT stats_reset FROM pg_stat_database WHERE datname=current_database();
SELECT schemaname,tablename,policyname,roles,cmd,permissive FROM pg_policies WHERE (schemaname,tablename) IN (('public','source_records'),('public','source_record_versions'),('public','record_links'),('analytics','fact_sales_events'),('analytics','fact_sale_services'),('analytics','mart_sales_daily')) ORDER BY 1,2,3;
-- Count duplicate groups only: no identifiers or raw payloads.
SELECT 'source_global_candidate' AS grain,count(*) AS duplicate_groups FROM (SELECT 1 FROM public.source_records GROUP BY section_id,record_key HAVING count(*)>1) d
UNION ALL SELECT 'source_actual',count(*) FROM (SELECT 1 FROM public.source_records WHERE analysis_run_id IS NULL GROUP BY section_id,record_kind,record_key HAVING count(*)>1) d
UNION ALL SELECT 'analysis_actual',count(*) FROM (SELECT 1 FROM public.source_records WHERE analysis_run_id IS NOT NULL GROUP BY section_id,record_kind,record_key,analysis_run_id HAVING count(*)>1) d
UNION ALL SELECT 'versions',count(*) FROM (SELECT 1 FROM public.source_record_versions GROUP BY record_id,version_no HAVING count(*)>1) d
UNION ALL SELECT 'facts_version_grain',count(*) FROM (SELECT 1 FROM analytics.fact_sales_events GROUP BY data_version,deal_id,event_type HAVING count(*)>1) d
UNION ALL SELECT 'services_grain',count(*) FROM (SELECT 1 FROM analytics.fact_sale_services GROUP BY sales_event_id,service_id,service_role HAVING count(*)>1) d
UNION ALL SELECT 'mart_version_grain',count(*) FROM (SELECT 1 FROM analytics.mart_sales_daily GROUP BY data_version,report_date,manager_id,event_type,primary_service_id,source_id,sales_direction HAVING count(*)>1) d;
SELECT 'source_external_null' AS check_name,count(*) FILTER (WHERE external_record_id IS NULL) AS null_rows,count(*) AS total FROM public.source_records
UNION ALL SELECT 'source_updated_null',count(*) FILTER (WHERE source_updated_at IS NULL),count(*) FROM public.source_records
UNION ALL SELECT 'fact_manager_null',count(*) FILTER (WHERE manager_id IS NULL),count(*) FROM analytics.fact_sales_events;
SELECT n.nspname,p.proname,pg_get_function_identity_arguments(p.oid) AS arguments,p.provolatile,p.prosecdef FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.proname IN ('get_sales_dashboard_v1','get_sales_deals_v1') ORDER BY 1,2,3;
ROLLBACK;
