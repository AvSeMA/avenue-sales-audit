\set ON_ERROR_STOP on
-- Supply every variable via psql -v with synthetic staging values; no production.
BEGIN READ ONLY;
SET LOCAL statement_timeout='60s';
SET LOCAL lock_timeout='2s';
\echo p1_sr_section_updated_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT record_id FROM public.source_records WHERE section_id = :section AND source_updated_at >= :'from_ts'::timestamptz AND source_updated_at < :'to_ts'::timestamptz;
\echo p1_sr_section_external_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT record_id FROM public.source_records WHERE section_id = :section AND external_record_id = :'external_id';
\echo p1_versions_record_captured_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT version_id FROM public.source_record_versions WHERE record_id = :record_id ORDER BY captured_at DESC LIMIT 50;
\echo p1_links_from_relation_status_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT link_id FROM public.record_links WHERE from_record_id = :record_id AND relation_type = :'relation' AND link_status = :'status';
\echo p1_events_version_date_type_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT sales_event_id FROM analytics.fact_sales_events WHERE data_version = :version AND event_date >= :'from_date'::date AND event_date < :'to_date'::date AND event_type = :'event_type';
\echo p1_events_version_manager_date_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT sales_event_id FROM analytics.fact_sales_events WHERE data_version = :version AND manager_id = :'manager' AND event_date >= :'from_date'::date AND event_date < :'to_date'::date;
\echo p1_events_version_deal_type_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT sales_event_id FROM analytics.fact_sales_events WHERE data_version = :version AND deal_id = :'deal' AND event_type = :'event_type';
\echo p1_mart_version_date_idx
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT report_date FROM analytics.mart_sales_daily WHERE data_version = :version AND report_date >= :'from_date'::date AND report_date < :'to_date'::date;
\echo services_pk
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT service_id FROM analytics.fact_sale_services WHERE sales_event_id=:sales_event_id;
\echo reverse_links
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT link_id FROM public.record_links WHERE to_record_id=:record_id;
ROLLBACK;
