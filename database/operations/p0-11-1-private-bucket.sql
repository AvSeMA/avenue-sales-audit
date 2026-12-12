-- Supabase's documented SQL bucket creation; no object metadata manipulation.
-- Private, deny-by-default. Do not assign access until archive custodian is approved.
INSERT INTO storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
VALUES ('avenue-history-private','avenue-history-private',false,49000000,ARRAY['application/octet-stream'])
ON CONFLICT(id) DO NOTHING;
DO $verify$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM storage.buckets WHERE id='avenue-history-private' AND public IS FALSE AND file_size_limit=49000000 AND allowed_mime_types=ARRAY['application/octet-stream']) THEN
   RAISE EXCEPTION 'archive bucket configuration mismatch';
 END IF;
 IF EXISTS(SELECT 1 FROM pg_policies WHERE schemaname='storage' AND tablename IN('buckets','objects')) THEN
   RAISE EXCEPTION 'storage policies require review before using bucket';
 END IF;
END $verify$;
