-- P1-01 v20261212. REVIEW TEMPLATE, NOT an executable release migration.
-- NO index is approved without staging evidence. Generate a separate CLI migration
-- for each selected statement using supabase migration new p1_01_<name>.
-- One statement per file, run outside a transaction on populated staging.
-- Do not use IF NOT EXISTS: it hides wrong/invalid definitions.
-- Existing source partial uniqueness, versions uniqueness, reverse links and
-- service PK are intentionally retained. No changes to RLS/constraints.
-- CREATE INDEX CONCURRENTLY p1_sr_section_updated_idx ON public.source_records (section_id, source_updated_at);
-- DROP INDEX CONCURRENTLY public.p1_sr_section_updated_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_sr_section_external_idx ON public.source_records (section_id, external_record_id);
-- DROP INDEX CONCURRENTLY public.p1_sr_section_external_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_versions_record_captured_idx ON public.source_record_versions (record_id, captured_at DESC);
-- DROP INDEX CONCURRENTLY public.p1_versions_record_captured_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_links_from_relation_status_idx ON public.record_links (from_record_id, relation_type, link_status);
-- DROP INDEX CONCURRENTLY public.p1_links_from_relation_status_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_events_version_date_type_idx ON analytics.fact_sales_events (data_version, event_date, event_type);
-- DROP INDEX CONCURRENTLY analytics.p1_events_version_date_type_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_events_version_manager_date_idx ON analytics.fact_sales_events (data_version, manager_id, event_date);
-- DROP INDEX CONCURRENTLY analytics.p1_events_version_manager_date_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_events_version_deal_type_idx ON analytics.fact_sales_events (data_version, deal_id, event_type);
-- DROP INDEX CONCURRENTLY analytics.p1_events_version_deal_type_idx; -- rollback ONLY if created by this release

-- CREATE INDEX CONCURRENTLY p1_mart_version_date_idx ON analytics.mart_sales_daily (data_version, report_date);
-- DROP INDEX CONCURRENTLY analytics.p1_mart_version_date_idx; -- rollback ONLY if created by this release
