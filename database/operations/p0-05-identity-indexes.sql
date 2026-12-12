-- Run via psql in autocommit, NOT via a transactional migration runner.
-- Production execution is a separately approved release step.
\set ON_ERROR_STOP on
SET statement_timeout = '10min';
SET lock_timeout = '5s';
DO $preflight$
BEGIN
 IF NOT pg_try_advisory_lock(704202605,1) THEN RAISE EXCEPTION 'collector advisory lock is held'; END IF;
 IF EXISTS (SELECT 1 FROM pg_stat_activity WHERE usename='avenue_amocrm' AND xact_start IS NOT NULL AND pid<>pg_backend_pid()) OR
 EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' AND classid=704202605 AND objid=1 AND granted AND pid<>pg_backend_pid()) THEN
  RAISE EXCEPTION 'collector transaction or advisory lock is active';
 END IF;
 IF EXISTS (SELECT f_130_id_primechaniya FROM public.src_06_amocrm_6_primechaniya WHERE f_130_id_primechaniya IS NOT NULL GROUP BY 1 HAVING count(*)>1) OR
 EXISTS (SELECT f_147_id_primechaniya_zvonka FROM public.src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr WHERE f_147_id_primechaniya_zvonka IS NOT NULL GROUP BY 1 HAVING count(*)>1) THEN
  RAISE EXCEPTION 'duplicate typed note/call identity; no index build';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relname IN ('ix_p0_05_notes_external_id','ix_p0_05_calls_external_id') AND NOT i.indisvalid) THEN
  RAISE EXCEPTION 'invalid existing index requires owner review';
 END IF;
END $preflight$;
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_p0_05_notes_external_id ON public.src_06_amocrm_6_primechaniya(f_130_id_primechaniya);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_p0_05_calls_external_id ON public.src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr(f_147_id_primechaniya_zvonka);
DO $postflight$
BEGIN
 IF (SELECT count(*) FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relnamespace='public'::regnamespace AND c.relname IN ('ix_p0_05_notes_external_id','ix_p0_05_calls_external_id') AND i.indisvalid AND i.indisready AND i.indisunique=false AND i.indpred IS NULL AND i.indnatts=1 AND ( (c.relname='ix_p0_05_notes_external_id' AND i.indrelid='public.src_06_amocrm_6_primechaniya'::regclass AND pg_get_indexdef(i.indexrelid,1,true)='f_130_id_primechaniya') OR (c.relname='ix_p0_05_calls_external_id' AND i.indrelid='public.src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr'::regclass AND pg_get_indexdef(i.indexrelid,1,true)='f_147_id_primechaniya_zvonka')))<>2 THEN
  RAISE EXCEPTION 'index validation failed';
 END IF;
END $postflight$;
SELECT pg_advisory_unlock(704202605,1);
