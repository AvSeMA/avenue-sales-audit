-- Owner-only, offline deployment step. Stop ALL writers before execution.
-- Do not run during routine ingestion. No data copied.
BEGIN;
LOCK TABLE public.source_records IN ACCESS EXCLUSIVE MODE;
DO $$
DECLARE t text; v bigint; floor_id bigint; seq_value bigint;
BEGIN
  SELECT coalesce(max(record_id),0) INTO floor_id FROM public.source_records;
  FOR t IN SELECT DISTINCT storage_table FROM public.field_registry WHERE storage_table ~ '^src_[0-9]{2}_[a-z0-9_]+$' ORDER BY 1 LOOP
    EXECUTE format('LOCK TABLE public.%I IN ACCESS EXCLUSIVE MODE',t);
    EXECUTE format('SELECT coalesce(max(record_id),0) FROM public.%I',t) INTO v;
    floor_id := greatest(floor_id,v);
  END LOOP;
  SELECT last_value INTO seq_value FROM public.source_records_record_id_seq;
  -- ALTER SEQUENCE RESTART is transactional; never move below current sequence.
  EXECUTE format('ALTER SEQUENCE public.source_records_record_id_seq RESTART WITH %s',greatest(floor_id,seq_value)+1);
END $$;
COMMIT;
