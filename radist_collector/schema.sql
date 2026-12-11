CREATE SCHEMA IF NOT EXISTS radist_raw;

CREATE TABLE IF NOT EXISTS radist_raw.records (
  entity_type text NOT NULL,
  external_id text NOT NULL,
  raw jsonb NOT NULL,
  mapped jsonb,
  ingested_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(entity_type, external_id)
);
CREATE INDEX IF NOT EXISTS records_type_ingested_idx
  ON radist_raw.records(entity_type, ingested_at);

CREATE TABLE IF NOT EXISTS radist_raw.checkpoints (
  entity_type text NOT NULL,
  external_id text NOT NULL,
  cursor text,
  cursor_time timestamptz,
  latest_time timestamptz,
  lower_bound timestamptz,
  baseline_time timestamptz,
  complete boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(entity_type, external_id)
);

CREATE TABLE IF NOT EXISTS radist_raw.quarantine (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  entity_type text NOT NULL,
  reason text NOT NULL,
  raw jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS radist_raw.sync_runs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  mode text NOT NULL,
  status text NOT NULL,
  records_seen bigint NOT NULL DEFAULT 0,
  details jsonb NOT NULL DEFAULT '{}'::jsonb
);

-- Owner-only upgrade for legacy installations; never run from a collector.
ALTER TABLE radist_raw.checkpoints ADD COLUMN IF NOT EXISTS latest_time timestamptz;
ALTER TABLE radist_raw.checkpoints ADD COLUMN IF NOT EXISTS lower_bound timestamptz;
ALTER TABLE radist_raw.checkpoints ADD COLUMN IF NOT EXISTS baseline_time timestamptz;
