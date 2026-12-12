# P0-11.1 — two-tier immutable history storage

Status: OPEN. Mandatory subtask of P0-11; overall P0 acceptance stays 12/12.
Scope authorized by operator 2026-12-12: add two-tier history storage to P0.
This is NOT authorization to remove production records, weaken A2, disclose
customer data, choose a paid service, or publish backup artifacts.

## Conservative initial archive candidate
- Hot: all current source_records and typed source rows; all A2 history;
  all Sales/amoCRM contacts, deals, custom fields and dictionary versions;
  at least the highest version_no for every source record, regardless of section.
- Cold candidate: only older-than-highest versions with A1 policy in sections
  8 (tasks), 17/18/19 (Radist), 26 (Summari).
- Treat this allowlist as a proposed first tranche, not permanent business
  retention policy. No other section or update policy is eligible by default.
- All source payloads, normalized snapshots, identity, version_no, content_hash,
  captured_at and source_updated_at must survive losslessly. No deduplication
  based only on equal content hashes. Preserve parent identity evidence.
- Keep an append-only archive catalog of batch ID, format/version, immutable
  object locator, key reference (never key), source snapshot time, schema and
  code version, exact count, ordered SHA-256 digest and verification evidence.
  Archive retrieval must reconstruct hot+cold history without duplicate IDs.
- The highest version_no stays hot, because both existing history triggers use
  MAX(version_no)+1. Future numbering, concurrency, retries and audit reads
  require testing, including gaps and restoration. Never reset sequences.

## Mandatory gates
1. Read-only dependency audit (FKs, triggers, code, RLS, readers, role grants)
   and candidate sizing; identify dynamic SQL/external readers separately.
2. Select a private durable destination and separate key custody with explicit
   operator approval. Encrypt before transfer; no repository, public CI
   artifact, plaintext logs or credentials in Git.
3. Export exact selected rows from a consistent read-only snapshot. Verify
   encrypted upload, authenticated decryption, and independent restore on
   network-isolated PostgreSQL; match every identity and full row SHA-256.
4. Test no missing or duplicated versions, unchanged A2/current records,
   newest version retained, next-version allocation, unauthorized access
   denied, retries idempotent and failed transfer/restore blocks cutover.
5. Freeze collectors only during an explicitly approved maintenance window,
   revalidate the manifest and active consumers, and take a verified backup.
   A separate reviewed migration/cutover is required. Do not disable the
   existing append-only trigger to perform ad hoc DELETE.
6. Measure physical space after safe cutover; ordinary DELETE/VACUUM does not
   guarantee filesystem space reclamation. Any rewrite/compaction requires
   its own disk headroom, lock, rollback and downtime analysis. No VACUUM FULL
   during active collection.
7. Demonstrate combined hot+cold recovery RPO <=24h and RTO <=4h; validate
   durable retention, key recovery, authorized restore and rollback. Recheck
   metric parity, source history hashes, permissions and sequence continuity.
8. Add regular monitoring of total database capacity, archive size,
   integrity, restore age and storage errors. Document operational ownership.

## Acceptance
No production history is moved or purged until all preconditions pass and
the operator approves the destination and maintenance cutover. The existing
backup drill is temporary, not a retained archive. P0-11 remains incomplete
until both recovery and the approved two-tier design are verified end to end.

See database/audit/p0_11_history_archive_preflight.sql for the read-only
candidate inventory. The initial sizing is not a guaranteed disk saving.

## Initial production preflight

At 2026-12-12: 37,609 versions, 116,547,584 bytes total relation size. 7,973 conservative cold candidates, 32,960,572 logical row bytes; hot 29,636 versions. Cold includes zero latest versions, zero A2 versions and zero Sales-related versions under the proposed allowlist. No incoming FK or catalog-dependent view was identified; trigger functions preserve history using MAX(version_no)+1. External and dynamic reader review remains pending.

Archive roundtrip CI: commit 116510351a6871251e2f7b4c6da933d5305aa788, run 48951853916 started; verify its conclusion before acceptance. The drill does not retain encrypted artifacts or alter production.

Collect at 2026-12-12 08:23:14.263866+00: running; 163/256 event batches; seen 16638, saved 16803, database 339318451 bytes. Historical baseline 32466 rows, digest 833e17e3ec96e914d3e470aec90cba3d. No production cutover.

## Verified roundtrip and capacity control — 2026-12-12 08:44 UTC

- Run 48951853916 SUCCESS: 7,973 cold candidate versions encrypted into 11,832,100 bytes, then decrypted and imported into isolated PostgreSQL. Reconstructed hot+cold history matched all 37,609 original rows (EXCEPT ALL in both directions), no missing/extra records, latest-version mismatches, A2 in cold, unexpected sections or client ACL. Original source and history digests unchanged. Full restored database 97/97 table checks. Drill RPO 0.032 h, RTO 1.93 min. No archive retained and no physical storage saving certified.
- Capacity guard candidate commits 94ccf5d00875455a2edaee51c4b7456ef02a1a63, 9b8c81ad356295eb8ed0a5dfd71330ba5d354801, e3bfb12ab2c93687fc1ab7c679cda9f33e6e52eb. Warn at 385,000,000 bytes; stop new writes at 430,000,000 bytes or unreadable capacity; mark partial and preserve checkpoints. Conservative main-DB threshold, not a provider quota guarantee. Tests run 48953663643 70/70 pass. Restricted-role integration run 48953807569 capacity-readonly PASS after explicit read-only transaction fix; no writes. Guard is not loaded by currently running Collect 24; not a hard cap on concurrent sources or a very large write.
- Collect 24 at 08:44:15 UTC: RUNNING, 205/256 current event batches, 19,750 seen, 19,915 saved, main DB 342,865,587 bytes; baseline 32,466 versions digest 833e17e3ec96e914d3e470aec90cba3d unchanged.
- Outstanding: durable private archive and independent key custody approval; complete reader/dependency review; archive catalog and cutover/rollback verification, actual space reclamation, retained backup restore and full operational acceptance. No production deletion, trigger weakening or collector interruption.

## 2026-12-12 12:00 UTC — private Storage and compaction checkpoint

- Production: 38,628 versions, 7,973 conservative A1 cold candidates (32,960,572 logical bytes); 30,655 hot. No latest, A2 or Sales versions eligible. Collect cancelled; 309 complete batch keys, no active collector transactions, 32,466 protected old versions and digest 833e17e3ec96e914d3e470aec90cba3d unchanged.
- Private Storage bucket `avenue-history-private` created using documented SQL creation, public=false, 49,000,000-byte max, application/octet-stream only, no object or bucket RLS policies and zero objects. No Storage object metadata was manually modified. Free quota: 1 GB Storage separate from database 500 MB; same-project Storage is not an independent disaster recovery backup.
- Migration 20261212115941_p0_11_1_private_archive_catalog applied after rollback ACL test. `avenue_private.history_archive_batches` has RLS, no client grants, immutable row trigger. Zero receipts. Only owner may register independently verified durable evidence. No archive or history rows deleted.
- Archive implementation scripts/p0_11_archive_storage.py: repeatable-read read-only export, binary COPY and parent evidence, SHA256 ordered full-row and file hashes, AES256 GPG authenticated decryption, content-addressed object key, immutable upload, download verification and independent network-isolated PG17 SQL restore. Manual-only workflow p0-11-durable-archive.yml. No plaintext, credentials, or archives in Git or public CI artifacts. Synthetic format test 48971481432 SUCCESS (correct restore, wrong-key rejection, damaged archive rejection). Actual Storage HTTP upload and retry not tested without credentials.
- Isolated full snapshot and physical compaction drill 48971224194 SUCCESS: 97/97 table and catalog checks; 7,973 cold, 30,655 hot, missing/extra/latest/A2/ACL mismatches zero; encrypted test archive 11,832,100 bytes; isolated owner-only exact-row cutover under table locks, temporary narrow guard inside transaction and original guard restored before commit, append-only rejection and next-version allocation verified. VACUUM FULL reduced restored history relation from 125,100,032 to 85,909,504 bytes (39,190,528 bytes reclaimed). RPO 0.045 h, RTO 2.7 min. This is measured in clone, not a production savings guarantee. Test-only procedure is hard-pinned to p011_restore; do not copy it directly to production.
- Production database at 12:00:47 UTC: 371,160,755 bytes; zero archived objects, zero receipts; no source/history deletion, no compaction, no Collect restart. Repo default-branch search returned no matches but branch-wide/dynamic/external consumers still require review.

### Operator provisioning (no secrets in chat or Git)
1. Create a separate Auth user in Supabase Dashboard Authentication > Users, not the existing application user; approve its UUID. Do not assign Sales role. Apply database/operations/p0-11-1-archive-custodian.sql with the approved UUID (separate RLS policy, insert/read only under one bucket/prefix, no overwrite/delete). Verify actual JWT positive and unrelated/anonymous negative access, including delete/overwrite denial.
2. Provision repository Actions secrets ARCHIVE_STORAGE_JWT (fresh short-lived access token of that user, not service_role), ARCHIVE_STORAGE_PUBLISHABLE_KEY, ARCHIVE_ENCRYPTION_PASSPHRASE (random >=40 chars, generated locally e.g. openssl rand -hex 48). Keep passphrase in independent company-controlled password vault/offline recovery copy, separate from object storage. Do not paste it in chat. Existing DATABASE_URL remains read-only in the archive job.
3. Run manual p0-11-durable-archive.yml on approved revision. Verify returned content-addressed object, SHA256 and independent SQL restore. If manual dispatch is not available until workflow exists on default branch, use an explicitly authorized release trigger; do not restart Collect. Store a second encrypted copy outside the Supabase project in approved company storage, verify same ciphertext SHA256 and key recovery; register owner-only catalog receipt only after both copies are verified. Preserve full backup separately. No fake verification receipts.
4. Review all hot+cold history consumers, prepare separately reviewed production cutover and rollback using exact verified archive rows, confirm disk headroom and maintenance window. Recheck all current data, A2, max version, ACL and checkpoint hashes, then perform physical rewrite only after explicit release gate. Ordinary VACUUM may reuse pages without reducing physical allocation. No ad hoc deletion or disabling history trigger.

P0-11.1 remains partial until the real archive is persisted, independently backed up, cataloged and verified through production cutover. P0-05 PR 38 and the cancelled Collect remain unchanged.
