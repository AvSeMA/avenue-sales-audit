-- Owner-only psql setup. Run after creating and approving a dedicated Auth user.
-- psql ... -v archive_user_id=<UUID> -f this-file.sql
\set ON_ERROR_STOP on
BEGIN;
SELECT set_config('avenue.archive_custodian', :'archive_user_id', true);
DO $setup$
DECLARE custodian uuid := current_setting('avenue.archive_custodian')::uuid;
BEGIN
  IF NOT EXISTS(SELECT 1 FROM auth.users WHERE id=custodian)
    OR EXISTS(SELECT 1 FROM public.app_user_access WHERE user_id=custodian)
    THEN RAISE EXCEPTION 'a separate existing archive-only user is required'; END IF;
  IF NOT EXISTS(SELECT 1 FROM storage.buckets WHERE id='avenue-history-private' AND public IS FALSE)
    THEN RAISE EXCEPTION 'private archive bucket missing'; END IF;
  IF EXISTS(SELECT 1 FROM pg_policies WHERE schemaname='storage' AND tablename='objects')
    THEN RAISE EXCEPTION 'existing Storage policies require review; no broad grants'; END IF;
  EXECUTE format('CREATE POLICY p011_archive_insert ON storage.objects FOR INSERT TO authenticated WITH CHECK (bucket_id=%L AND auth.uid()=%L::uuid AND name ~ %L)',
    'avenue-history-private',custodian,'^v1/[0-9a-f]{64}-[0-9a-f]{64}[.]gpg$');
  EXECUTE format('CREATE POLICY p011_archive_select ON storage.objects FOR SELECT TO authenticated USING (bucket_id=%L AND auth.uid()=%L::uuid AND name ~ %L)',
    'avenue-history-private',custodian,'^v1/[0-9a-f]{64}-[0-9a-f]{64}[.]gpg$');
END $setup$;
COMMIT;
-- No UPDATE/DELETE policy, no service_role key, no access to the Sales app.
