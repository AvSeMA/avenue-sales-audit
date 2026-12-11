-- P0-04: independently scoped collectors; no runtime DDL or sequence resets.
-- The approved business scope excludes amoCRM tasks (sections 8/9).
SET LOCAL lock_timeout='5s';
CREATE ROLE avenue_history_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT avenue_history_writer TO postgres WITH SET TRUE, INHERIT FALSE;
GRANT USAGE, CREATE ON SCHEMA public TO avenue_history_writer;
GRANT SELECT, UPDATE (ingested_at) ON public.source_records TO avenue_history_writer;
GRANT SELECT ON public.field_registry TO avenue_history_writer;
GRANT SELECT, INSERT ON public.source_record_versions TO avenue_history_writer;
GRANT USAGE ON SEQUENCE public.source_record_versions_version_id_seq TO avenue_history_writer;
CREATE POLICY history_read ON public.source_records FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_lock ON public.source_records FOR UPDATE TO avenue_history_writer USING (true) WITH CHECK (true);
CREATE POLICY history_read ON public.field_registry FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_read ON public.source_record_versions FOR SELECT TO avenue_history_writer USING (true);
CREATE POLICY history_append ON public.source_record_versions FOR INSERT TO avenue_history_writer WITH CHECK (true);
DO $writer$
DECLARE t text;
BEGIN
 FOR t IN SELECT DISTINCT storage_table FROM public.field_registry WHERE storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1
 LOOP
   EXECUTE format('GRANT SELECT ON public.%I TO avenue_history_writer',t);
   EXECUTE format('CREATE POLICY history_read ON public.%I FOR SELECT TO avenue_history_writer USING (true)',t);
 END LOOP;
END $writer$;
CREATE OR REPLACE FUNCTION public.preserve_source_record_history()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $guard$
DECLARE history_table text; snapshot jsonb; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Source records are retained'; END IF;
 IF OLD.update_policy='A2' THEN RAISE EXCEPTION 'A2 event records are append-only'; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id OR OLD.section_id IS DISTINCT FROM NEW.section_id OR OLD.update_policy IS DISTINCT FROM NEW.update_policy OR OLD.record_key IS DISTINCT FROM NEW.record_key OR OLD.record_kind IS DISTINCT FROM NEW.record_kind THEN
   RAISE EXCEPTION 'Source identity and update policy are immutable';
 END IF;
 SELECT storage_table INTO history_table FROM public.field_registry WHERE section_id=OLD.section_id ORDER BY registry_id LIMIT 1;
 IF history_table IS NOT NULL THEN
   IF history_table !~ '^src_[0-9]{2}_[a-z0-9_]+$' THEN RAISE EXCEPTION 'Unapproved history table'; END IF;
   EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE record_id=$1',history_table) INTO snapshot USING OLD.record_id;
 END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,OLD.source_updated_at,md5(OLD.raw_payload::text || COALESCE(snapshot::text,'')),OLD.raw_payload,COALESCE(snapshot,'{}'::jsonb));
 RETURN NEW;
END $guard$;
CREATE OR REPLACE FUNCTION public.snapshot_source_section_row()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $guard$
DECLARE source_policy text; old_payload jsonb; source_updated timestamptz; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Section rows are retained'; END IF;
 IF to_jsonb(OLD)=to_jsonb(NEW) THEN RETURN NEW; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id OR OLD.section_id IS DISTINCT FROM NEW.section_id THEN
   RAISE EXCEPTION 'Legacy rekey requires separate owner maintenance';
 END IF;
 SELECT update_policy,raw_payload,source_updated_at INTO STRICT source_policy,old_payload,source_updated
 FROM public.source_records WHERE record_id=OLD.record_id AND section_id=OLD.section_id FOR UPDATE;
 IF source_policy='A2' THEN RAISE EXCEPTION 'A2 event rows are append-only'; END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,source_updated,md5(COALESCE(old_payload::text,'') || to_jsonb(OLD)::text),COALESCE(old_payload,'{}'::jsonb),to_jsonb(OLD));
 RETURN NEW;
END $guard$;
-- OnlinePBX lacked both triggers; install the existing identity function and snapshot.
CREATE TRIGGER p0_04_snapshot_onlinepbx BEFORE UPDATE OR DELETE ON public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po
FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER p0_04_validate_onlinepbx BEFORE INSERT OR UPDATE ON public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po
FOR EACH ROW EXECUTE FUNCTION public.validate_identity_33();
DO $paths$
DECLARE f record;
BEGIN
 FOR f IN SELECT p.oid::regprocedure sig FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname ~ '^validate_identity_[0-9]+$'
 LOOP EXECUTE format('ALTER FUNCTION %s SET search_path TO pg_catalog, public, pg_temp',f.sig); END LOOP;
END $paths$;
REVOKE ALL ON FUNCTION public.preserve_source_record_history(),public.snapshot_source_section_row() FROM PUBLIC,anon,authenticated,service_role,avenue_amocrm,avenue_radist,avenue_summari,avenue_onlinepbx,avenue_math_login,avenue_math_reader;
ALTER FUNCTION public.preserve_source_record_history() OWNER TO avenue_history_writer;
ALTER FUNCTION public.snapshot_source_section_row() OWNER TO avenue_history_writer;
REVOKE CREATE ON SCHEMA public FROM avenue_history_writer;

-- Source-specific policy expressions are generated from a fixed approved list.
DO $collectors$
DECLARE a record; t record; m text; own text; checkrow text; sourcecheck text; tablecheck text; policycode text;
BEGIN
 FOR a IN SELECT * FROM (VALUES
 ('avenue_amocrm','amocrm',ARRAY[1,2,3,4,5,6,7,10,11,12,13,14]),
 ('avenue_radist','radist',ARRAY[17,18,19]),
 ('avenue_summari','summari',ARRAY[26]),
 ('avenue_onlinepbx','onlinepbx',ARRAY[33])
 ) v(role_name,source_name,sections)
 LOOP
   EXECUTE format('GRANT USAGE ON SCHEMA public TO %I',a.role_name);
   FOREACH m IN ARRAY ARRAY['field_sections','field_registry','record_identity_fields'] LOOP
     EXECUTE format('GRANT SELECT ON public.%I TO %I',m,a.role_name);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR SELECT TO %I USING (true)',a.role_name||'_read',m,a.role_name);
   END LOOP;
   own := format('section_id = ANY (%L::integer[]) AND analysis_run_id IS NULL',a.sections::text);
   checkrow := own || ' AND update_policy = CASE WHEN section_id IN (4,5) THEN ''A2'' WHEN section_id IN (11,12,13,14) THEN ''A3'' ELSE ''A1'' END';
   sourcecheck := format('lower(source_name) = %L',a.source_name);
   EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.source_records TO %I',a.role_name);
   EXECUTE format('CREATE POLICY %I ON public.source_records FOR SELECT TO %I USING (%s)',a.role_name||'_read',a.role_name,own);
   EXECUTE format('CREATE POLICY %I ON public.source_records FOR INSERT TO %I WITH CHECK (%s)',a.role_name||'_insert',a.role_name,checkrow);
   EXECUTE format('CREATE POLICY %I ON public.source_records FOR UPDATE TO %I USING (%s) WITH CHECK (%s)',a.role_name||'_update',a.role_name,own,checkrow);
   EXECUTE format('GRANT SELECT ON public.source_record_versions TO %I',a.role_name);
   EXECUTE format('CREATE POLICY %I ON public.source_record_versions FOR SELECT TO %I USING (EXISTS (SELECT 1 FROM public.source_records s WHERE s.record_id=source_record_versions.record_id))',a.role_name||'_read',a.role_name);
   EXECUTE format('GRANT USAGE ON SEQUENCE public.source_records_record_id_seq, public.ingestion_runs_run_id_seq, public.ingestion_quarantine_quarantine_id_seq TO %I',a.role_name);
   FOREACH m IN ARRAY ARRAY['ingestion_runs','ingestion_checkpoints'] LOOP
     EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.%I TO %I',m,a.role_name);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR SELECT TO %I USING (%s)',a.role_name||'_read',m,a.role_name,sourcecheck);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR INSERT TO %I WITH CHECK (%s)',a.role_name||'_insert',m,a.role_name,sourcecheck);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR UPDATE TO %I USING (%s) WITH CHECK (%s)',a.role_name||'_update',m,a.role_name,sourcecheck,sourcecheck);
   END LOOP;
   EXECUTE format('GRANT INSERT ON public.ingestion_quarantine TO %I',a.role_name);
   EXECUTE format('CREATE POLICY %I ON public.ingestion_quarantine FOR INSERT TO %I WITH CHECK (%s)',a.role_name||'_insert',a.role_name,sourcecheck);
   IF (SELECT count(DISTINCT section_id) FROM public.field_registry WHERE section_id=ANY(a.sections) AND storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$')<>cardinality(a.sections) THEN RAISE EXCEPTION 'Missing approved mapping'; END IF;
   FOR t IN SELECT DISTINCT section_id,storage_table FROM public.field_registry WHERE section_id=ANY(a.sections) AND storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1,2 LOOP
     policycode := CASE WHEN t.section_id IN (4,5) THEN 'A2' WHEN t.section_id IN (11,12,13,14) THEN 'A3' ELSE 'A1' END;
     tablecheck := format('section_id=%s AND EXISTS (SELECT 1 FROM public.source_records s WHERE s.record_id=%I.record_id AND s.section_id=%s AND s.update_policy=%L AND s.analysis_run_id IS NULL)',t.section_id,t.storage_table,t.section_id,policycode);
     EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.%I TO %I',t.storage_table,a.role_name);
     -- Legacy rows without a canonical parent are readable for reconciliation,
     -- but cannot be changed until the correctly scoped parent exists.
     EXECUTE format('CREATE POLICY %I ON public.%I FOR SELECT TO %I USING (section_id=%s)',a.role_name||'_read',t.storage_table,a.role_name,t.section_id);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR INSERT TO %I WITH CHECK (%s)',a.role_name||'_insert',t.storage_table,a.role_name,tablecheck);
     EXECUTE format('CREATE POLICY %I ON public.%I FOR UPDATE TO %I USING (section_id=%s) WITH CHECK (%s)',a.role_name||'_update',t.storage_table,a.role_name,t.section_id,tablecheck);
   END LOOP;
 END LOOP;
END $collectors$;
GRANT SELECT ON SEQUENCE public.source_records_record_id_seq TO avenue_radist;
GRANT USAGE ON SCHEMA radist_raw TO avenue_radist;
DO $radist$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['records','checkpoints','sync_runs'] LOOP
   EXECUTE format('ALTER TABLE radist_raw.%I ENABLE ROW LEVEL SECURITY',t);
   EXECUTE format('GRANT SELECT, INSERT, UPDATE ON radist_raw.%I TO avenue_radist',t);
   EXECUTE format('CREATE POLICY radist_read ON radist_raw.%I FOR SELECT TO avenue_radist USING (true)',t);
   EXECUTE format('CREATE POLICY radist_insert ON radist_raw.%I FOR INSERT TO avenue_radist WITH CHECK (true)',t);
   EXECUTE format('CREATE POLICY radist_update ON radist_raw.%I FOR UPDATE TO avenue_radist USING (true) WITH CHECK (true)',t);
 END LOOP;
END $radist$;
ALTER TABLE radist_raw.quarantine ENABLE ROW LEVEL SECURITY;
GRANT INSERT ON radist_raw.quarantine TO avenue_radist;
CREATE POLICY radist_insert ON radist_raw.quarantine FOR INSERT TO avenue_radist WITH CHECK (true);
GRANT USAGE ON SEQUENCE radist_raw.quarantine_id_seq,radist_raw.sync_runs_id_seq TO avenue_radist;
-- New workers cannot write history, reset IDs, create DDL, or collect task sections.
DO $assert$
DECLARE r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['avenue_amocrm','avenue_radist','avenue_summari','avenue_onlinepbx'] LOOP
  IF has_table_privilege(r,'public.source_record_versions','INSERT,UPDATE,DELETE,TRUNCATE') OR has_sequence_privilege(r,'public.source_records_record_id_seq','UPDATE') OR has_schema_privilege(r,'public','CREATE') OR has_schema_privilege(r,'radist_raw','CREATE') OR pg_has_role(r,'avenue_history_writer','MEMBER') THEN RAISE EXCEPTION 'Unsafe collector grants'; END IF;
 END LOOP;
 IF has_table_privilege('avenue_amocrm','public.src_08_amocrm_8_zadachi','SELECT,INSERT,UPDATE') OR has_table_privilege('avenue_amocrm','public.src_09_amocrm_9_istoriya_deystviy_s_zadachami','SELECT,INSERT,UPDATE') THEN RAISE EXCEPTION 'Task scope granted'; END IF;
END $assert$;
