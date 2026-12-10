-- Allow only an explicitly flagged record_id-only relocation to skip a false legacy snapshot.
CREATE OR REPLACE FUNCTION public.snapshot_source_section_row()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
DECLARE
    source_policy text;
    old_payload jsonb;
    source_updated timestamptz;
    next_version integer;
BEGIN
    IF TG_OP='UPDATE'
       AND OLD.record_id IS DISTINCT FROM NEW.record_id
       AND current_setting('avenue.record_id_rekey', true)='on' THEN
        RETURN NEW;
    END IF;

    IF TG_OP='DELETE' THEN
        RAISE EXCEPTION 'Section rows are retained; mark the source record deleted instead';
    END IF;
    IF to_jsonb(OLD)=to_jsonb(NEW) THEN
        RETURN NEW;
    END IF;

    SELECT update_policy,raw_payload,source_updated_at
      INTO source_policy,old_payload,source_updated
      FROM source_records
     WHERE record_id=OLD.record_id
     FOR UPDATE;
    IF source_policy='A2' THEN
        RAISE EXCEPTION 'A2 event rows are append-only';
    END IF;

    SELECT COALESCE(MAX(version_no),0)+1
      INTO next_version
      FROM source_record_versions
     WHERE record_id=OLD.record_id;
    INSERT INTO source_record_versions
        (record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
    VALUES
        (OLD.record_id,next_version,source_updated,
         md5(COALESCE(old_payload::text,'') || to_jsonb(OLD)::text),
         COALESCE(old_payload,'{}'::jsonb),to_jsonb(OLD));

    PERFORM set_config('avenue.skip_record_snapshot','on',true);
    UPDATE source_records SET ingested_at=now() WHERE record_id=OLD.record_id;
    PERFORM set_config('avenue.skip_record_snapshot','off',true);
    RETURN NEW;
END;
$function$;
