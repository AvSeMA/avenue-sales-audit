-- Draft: owner-only legacy rekey; routine ETL cannot bypass snapshots.
BEGIN;
CREATE OR REPLACE FUNCTION public.preserve_source_record_history()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
DECLARE history_table text; snapshot jsonb; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Source records are retained'; END IF;
 IF OLD.update_policy='A2' THEN RAISE EXCEPTION 'A2 event records are append-only'; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id OR OLD.section_id IS DISTINCT FROM NEW.section_id OR OLD.update_policy IS DISTINCT FROM NEW.update_policy OR OLD.record_key IS DISTINCT FROM NEW.record_key OR OLD.record_kind IS DISTINCT FROM NEW.record_kind THEN
   RAISE EXCEPTION 'Source identity and update policy are immutable';
 END IF;
 SELECT storage_table INTO history_table FROM public.field_registry WHERE section_id=OLD.section_id ORDER BY registry_id LIMIT 1;
 IF history_table IS NOT NULL THEN
   EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE record_id=$1',history_table) INTO snapshot USING OLD.record_id;
 END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,OLD.source_updated_at,md5(OLD.raw_payload::text || COALESCE(snapshot::text,'')),OLD.raw_payload,COALESCE(snapshot,'{}'::jsonb));
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION public.snapshot_source_section_row()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
DECLARE source_policy text; old_payload jsonb; source_updated timestamptz; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Section rows are retained'; END IF;
 IF to_jsonb(OLD)=to_jsonb(NEW) THEN RETURN NEW; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id THEN
   RAISE EXCEPTION 'Legacy rekey requires separate owner maintenance';
 END IF;
 SELECT update_policy,raw_payload,source_updated_at INTO STRICT source_policy,old_payload,source_updated
 FROM public.source_records WHERE record_id=OLD.record_id FOR UPDATE;
 IF source_policy='A2' THEN RAISE EXCEPTION 'A2 event rows are append-only'; END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,source_updated,md5(COALESCE(old_payload::text,'') || to_jsonb(OLD)::text),COALESCE(old_payload,'{}'::jsonb),to_jsonb(OLD));
 -- No caller-controlled GUC, no recursive parent update.
 RETURN NEW;
END $$;
-- Dedicated non-login trigger writer, not a superuser or BYPASSRLS role.
-- Its access is limited to trigger dependencies, not granted to ETL.
CREATE ROLE avenue_history_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA public TO avenue_history_writer;
GRANT SELECT, UPDATE (ingested_at) ON public.source_records TO avenue_history_writer;
GRANT SELECT ON public.field_registry TO avenue_history_writer;
GRANT SELECT, INSERT ON public.source_record_versions TO avenue_history_writer;
GRANT USAGE ON SEQUENCE public.source_record_versions_version_id_seq TO avenue_history_writer;
CREATE POLICY history_read ON public.source_records FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_lock ON public.source_records FOR UPDATE TO avenue_history_writer USING (true) WITH CHECK (true);
CREATE POLICY history_read ON public.field_registry FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_read ON public.source_record_versions FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_append ON public.source_record_versions FOR INSERT TO avenue_history_writer WITH CHECK (true);
DO $history_grants$
DECLARE t text;
BEGIN
 FOR t IN SELECT DISTINCT storage_table FROM public.field_registry WHERE storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1
 LOOP
   EXECUTE format('GRANT SELECT ON public.%I TO avenue_history_writer',t);
   EXECUTE format('CREATE POLICY history_read ON public.%I FOR SELECT TO avenue_history_writer USING (true)',t);
 END LOOP;
END $history_grants$;
-- These trigger-only functions need privileged history writes; fixed search_path,
-- no public execution, no caller-supplied SQL. No login/membership for writer.
ALTER FUNCTION public.preserve_source_record_history() OWNER TO avenue_history_writer;
ALTER FUNCTION public.snapshot_source_section_row() OWNER TO avenue_history_writer;
ALTER FUNCTION public.preserve_source_record_history() SECURITY DEFINER;
ALTER FUNCTION public.snapshot_source_section_row() SECURITY DEFINER;
REVOKE EXECUTE ON FUNCTION public.preserve_source_record_history(), public.snapshot_source_section_row() FROM PUBLIC, anon, authenticated, service_role, avenue_etl;
REVOKE INSERT ON public.source_record_versions FROM avenue_etl;
REVOKE USAGE ON SEQUENCE public.source_record_versions_version_id_seq FROM avenue_etl;
DROP POLICY avenue_etl_insert ON public.source_record_versions;
COMMIT;

 LOOP
   EXECUTE format('GRANT SELECT ON public.%I TO avenue_history_writer',t);
   EXECUTE format('CREATE POLICY history_read ON public.%I FOR SELECT TO avenue_history_writer USING (true)',t);
 END LOOP;
END $;
-- These trigger-only functions need privileged history writes; fixed search_path,
-- no public execution, no caller-supplied SQL. No login/membership for writer.
ALTER FUNCTION public.preserve_source_record_history() OWNER TO avenue_history_writer;
ALTER FUNCTION public.snapshot_source_section_row() OWNER TO avenue_history_writer;
ALTER FUNCTION public.preserve_source_record_history() SECURITY DEFINER;
ALTER FUNCTION public.snapshot_source_section_row() SECURITY DEFINER;
REVOKE EXECUTE ON FUNCTION public.preserve_source_record_history(), public.snapshot_source_section_row() FROM PUBLIC, anon, authenticated, service_role, avenue_etl;
REVOKE INSERT ON public.source_record_versions FROM avenue_etl;
REVOKE USAGE ON SEQUENCE public.source_record_versions_version_id_seq FROM avenue_etl;
DROP POLICY avenue_etl_insert ON public.source_record_versions;
COMMIT;
