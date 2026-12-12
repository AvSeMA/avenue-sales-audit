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
