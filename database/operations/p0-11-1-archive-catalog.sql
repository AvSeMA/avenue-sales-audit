-- Owner-only, append-only metadata for verified encrypted archive batches.
CREATE TABLE avenue_private.history_archive_batches (
  batch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  format_version text NOT NULL CHECK(format_version='avenue-cold-pg17-v1'),
  bucket_id text NOT NULL CHECK(bucket_id='avenue-history-private'),
  object_path text NOT NULL CHECK(object_path ~ '^v1/[0-9a-f]{64}-[0-9a-f]{64}[.]gpg$'),
  cipher_sha256 text NOT NULL CHECK(cipher_sha256 ~ '^[0-9a-f]{64}$'),
  ordered_row_sha256 text NOT NULL CHECK(ordered_row_sha256 ~ '^[0-9a-f]{64}$'),
  parent_sha256 text NOT NULL CHECK(parent_sha256 ~ '^[0-9a-f]{64}$'),
  history_copy_sha256 text NOT NULL CHECK(history_copy_sha256 ~ '^[0-9a-f]{64}$'),
  row_count bigint NOT NULL CHECK(row_count>0),
  byte_count bigint NOT NULL CHECK(byte_count>0 AND byte_count<=49000000),
  snapshot_at timestamptz NOT NULL,
  verified_at timestamptz NOT NULL CHECK(verified_at>=snapshot_at),
  key_reference text NOT NULL CHECK(length(key_reference) BETWEEN 1 AND 120),
  code_revision text NOT NULL CHECK(code_revision ~ '^[0-9a-f]{40}$'),
  verified_restore boolean NOT NULL CHECK(verified_restore),
  independent_backup_verified boolean NOT NULL CHECK(independent_backup_verified),
  UNIQUE(bucket_id,object_path),
  CHECK(object_path='v1/'||ordered_row_sha256||'-'||parent_sha256||'.gpg')
);
ALTER TABLE avenue_private.history_archive_batches ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON avenue_private.history_archive_batches FROM PUBLIC,anon,authenticated,service_role,avenue_dashboard,avenue_math_login,avenue_amocrm,avenue_radist,avenue_summari,avenue_onlinepbx,avenue_history_writer;
CREATE TRIGGER history_archive_batches_immutable BEFORE UPDATE OR DELETE ON avenue_private.history_archive_batches
FOR EACH ROW EXECUTE FUNCTION public.prevent_version_mutation();
-- No policies granting client access. Only the owner can register verified evidence.
