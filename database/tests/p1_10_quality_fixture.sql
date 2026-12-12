-- Synthetic isolated PostgreSQL fixture; NEVER run against any shared/prod DB.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN;
CREATE SCHEMA auth;
CREATE SCHEMA analytics;
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$SELECT NULL::uuid$$;
CREATE TABLE auth.users(id uuid PRIMARY KEY,raw_app_meta_data jsonb,is_anonymous boolean,deleted_at timestamptz,banned_until timestamptz);
INSERT INTO auth.users VALUES
 ('00000000-0000-0000-0000-000000000001','{"data_quality_access":true}',false,NULL,NULL),
 ('00000000-0000-0000-0000-000000000002','{}',false,NULL,NULL),
 ('00000000-0000-0000-0000-000000000003','{"data_quality_access":true}',true,NULL,NULL);
CREATE TABLE analytics.sales_publication_state(state_id smallint PRIMARY KEY,published_version bigint,status text,history_start date,history_end date,source_event_count bigint,last_successful_refresh_at timestamptz);
INSERT INTO analytics.sales_publication_state VALUES(1,0,'blocked_missing_history',NULL,NULL,0,NULL);
CREATE TABLE public.ingestion_runs(run_id bigint PRIMARY KEY,source_name text,started_at timestamptz,finished_at timestamptz,status text,records_seen bigint,records_saved bigint,details jsonb);
INSERT INTO public.ingestion_runs VALUES
 (1,'amoCRM','2026-12-11 08:00Z','2026-12-11 08:01Z','succeeded',20,18,'{"skipped":2}'),
 (2,'amocrm','2026-12-12 08:00Z','2026-12-12 08:01Z','failed',3,1,'{}'),
 (3,'onlinePBX','2026-12-12 08:00Z',NULL,'running',2,1,'{"skipped":2.0}');
CREATE TABLE public.ingestion_checkpoints(source_name text,stream_name text,checkpoint_value text,updated_at timestamptz);
INSERT INTO public.ingestion_checkpoints VALUES('amoCRM','full:2026-11-01:events','synthetic-private-cursor','2026-12-12 09:00Z');
CREATE TABLE public.ingestion_quarantine(quarantine_id bigint PRIMARY KEY,source_name text,stream_name text,reason text,raw_payload jsonb,external_record_id text,detected_at timestamptz,resolved_at timestamptz,resolution_note text,ingestion_run_id bigint);
INSERT INTO public.ingestion_quarantine VALUES
 (1,'amoCRM','events','validation_error','{"private":"synthetic-private-payload"}','synthetic-private-id','2026-12-12 09:00Z',NULL,NULL,2),
 (2,'amocrm','synthetic-private-stream','synthetic-private-reason','{"private":"synthetic-private-payload"}','synthetic-private-id','2026-12-12 09:00Z',NULL,'synthetic-private-note',2);
CREATE TABLE public.source_records(section_id integer,source_created_at timestamptz,raw_payload jsonb);
INSERT INTO public.source_records VALUES(1,'2026-11-01 00:00Z','{}');
CREATE TABLE public.field_registry(section_id integer,storage_table text,implementation_status text);
INSERT INTO public.field_registry VALUES (1,'src_01_test','not_started'),(1,'src_01_test','implemented'),(2,'src_02_missing','not_started');
CREATE TABLE public.src_01_test(record_id bigint);
INSERT INTO public.src_01_test VALUES(1);
CREATE TABLE public.record_links(link_status text,evidence jsonb);
INSERT INTO public.record_links VALUES('confirmed','{}'),('ambiguous','{}');
ALTER TABLE public.ingestion_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ingestion_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ingestion_quarantine ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.field_registry ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.src_01_test ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.record_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.sales_publication_state ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA analytics TO service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA public,analytics,auth FROM PUBLIC,anon,authenticated,service_role;
