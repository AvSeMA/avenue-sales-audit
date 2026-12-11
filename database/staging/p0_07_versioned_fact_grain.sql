-- Staging candidate only. Do not apply to production until all P0-08 readers
-- pin the published version and all writers use the shared publication lock.
BEGIN;
ALTER TABLE analytics.fact_sales_events
  DROP CONSTRAINT fact_sales_events_deal_id_event_type_key,
  ADD CONSTRAINT fact_sales_events_version_deal_event_key
    UNIQUE (data_version, deal_id, event_type);
-- Existing globally unique sales_event_id and composite FK preserve child grain.
COMMIT;
