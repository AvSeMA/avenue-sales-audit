-- Candidate only; generate versioned migration with Supabase CLI after review.
BEGIN;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE TABLE analytics.sales_fact_staging_batches (
 data_version bigint PRIMARY KEY CHECK (data_version > 0),
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'
   AND payload ? 'events' AND payload ? 'services' AND payload ? 'coverage'
   AND jsonb_typeof(payload->'events') = 'array'
   AND jsonb_typeof(payload->'services') = 'array'
   AND payload->'coverage'->'published' IS NOT DISTINCT FROM 'false'::jsonb),
 created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE analytics.sales_fact_staging_batches ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON analytics.sales_fact_staging_batches FROM PUBLIC, anon, authenticated, service_role;
-- No policy or grant until the restricted staging writer role is approved.
COMMIT;
