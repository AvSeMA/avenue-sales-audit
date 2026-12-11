# P0-04 access audit (2026-12-11)
Reviewed sales-dashboard/app/api/auth/login/route.ts, dashboard/route.ts, details/route.ts and lib/supabase-server.ts.
Login validates input and uses signInWithPassword. Both GET routes call getAuthenticatedUser before RPC; server module imports server-only and verifies auth.getUser. No explicit business-role or manager-level authorization is present; manager_id is a caller filter, not an access boundary. Successful responses use private,no-store. Details date validation checks format only. No runtime HTTP tests performed.
First identity diagnostic run 48845310414 failed with generic connection/query error; switched to collector psycopg 3.2.12 and target guard.
SQL draft creates non-login group roles; dashboard SELECT policies cover three tables referenced by dashboard RPC, subject to complete details RPC dependency verification. ETL/publisher intentionally receive no grants pending query inventory. No production changes, paid staging or deployment approved.
Before rollout: confirm identity, complete ETL and publisher query inventory, confirm business authorization scope with owner, verify both RPCs under SET ROLE on isolated synthetic database, test denied writes and anon/authenticated access; provision dedicated login separately, switch server connection and validate; only then revoke obsolete privileges. Rollback before switch: discard draft; after switch: revert application configuration only to approved previous credentials, then separately review role removal.


## ETL/publisher follow-up

Identity run 48845438908 succeeded: current_user=postgres, session_user=postgres. All four collector workflows use the repository DATABASE_URL. No credential switch yet.

### Source-backed operation matrix
S=SELECT, I=INSERT, U=UPDATE, D=DELETE. Permissions are a union for a shared worker role; not a per-source security boundary.

| Consumer | Objects | Operations |
|---|---|---|
| amoCRM (storage.py, mapper_storage.py, app.py) | public.src_01 through src_14; source_records | S/I/U |
| amoCRM | field_sections, field_registry, record_identity_fields | S |
| Radist (storage.py, mapper.py, app.py) | radist_raw.records, checkpoints, sync_runs; public.src_17 through src_19; source_records | S/I/U |
| Radist | radist_raw.quarantine | I |
| Radist | all 36 registry typed targets, for MAX(record_id) | S(record_id) |
| Radist | field_registry | S |
| Summari (storage.py, mapper.py) | public.src_26, source_records, ingestion_runs | S/I/U |
| Summari | field_registry | S |
| OnlinePBX (app.py, mapper.py) | public.src_33, source_records, ingestion_runs | S/I/U |
| OnlinePBX | field_registry | S |
| Trigger dependencies | source_record_versions | S/I |
| Publisher refresh_sales_daily | fact_sales_events, sales_publication_state | S |
| Publisher refresh_sales_daily | mart_sales_daily | S/I/D |
| Publisher publish_sales_v1 | fact_sales_events | S |
| Publisher publish_sales_v1 | sales_publication_state | S/U |

No amoCRM run ledger DML: facade methods are no-ops. No routine ETL DELETE/TRUNCATE. Radist LOCK TABLE uses existing UPDATE privileges; test with SET ROLE. Radist runtime schema install requires owner DDL and must be split out before switch. FK checks do not automatically justify grants on all referenced tables.

### Sequences and triggers
Explicit sequence grants for source_records_record_id_seq (USAGE/SELECT/UPDATE because nextval, last_value and setval), source_record_versions_version_id_seq and ingestion_runs_run_id_seq (USAGE). Radist quarantine/sync_runs use GENERATED ALWAYS AS IDENTITY; no explicit access expected, test it. No fact sequence grant until writer identified. Trigger definitions: preserve_source_record_history reads registry and typed rows and inserts snapshots; snapshot_source_section_row locks/updates source_records and appends versions; prevent_version_mutation rejects history UPDATE/DELETE. validate_identity_* reads parent source_records and field_registry. All are invoker functions. 13 foreign keys observed. Existing rekey protection is unchanged.

### Scope drift and rollout blockers
radist_raw adds four tables (records/checkpoints/quarantine/sync_runs), all currently RLS disabled and no policies. anon/authenticated/service_role lack schema USAGE and table S/I/U there; platform ETL/read-only have S on all four. Baseline now needs 58 application tables across three schemas and 11 sequences. Draft enables RLS for radist_raw; platform BYPASSRLS grants remain unchanged.
Shared ETL role requires broad source_records read for collision checks. History inserts and custom session GUCs (avenue.skip_record_snapshot, avenue.record_id_rekey) are a trust boundary: harden before production. Existing sequence repair can race/reset; move repair out of ordinary jobs. Do not grant DDL, ownership, or BYPASSRLS as workaround.
Math layer sales_data_adapter uses service_role REST GET for src_02/03/04/12, source_records (restricted columns/rows) and sales_publication_state; service_role currently lacks public table grants. Separate adapter migration/access design required, not assumed to be the publisher fact writer. Publisher RPC draft does not grant fact writes or raw access. Dashboard role authorization and complete details RPC dependency checks remain outstanding.
SQL draft now has 104 CREATE POLICY statements, including three existing dashboard policies, explicit 36-table allowlist and 4 raw tables. Not a versioned production migration; no credentials, role membership, existing grants revocation, schema deployment, or merge. No isolated DB test yet. Require synthetic fixture tests for all four collectors, history/rekey, sequence concurrency, publication/refresh, denied writes, client denial, and schema reset before release.
