# P0-01: production table access inventory (2026-12-11)

**Status: APPLIED / POST-VERIFIED (2026-12-11).** Production migration `p0_01_contain_client_table_access` applied and live catalog checks passed. Residual limitations are listed in the final rollout section.

## Scope and evidence

- Project: `yhiigmcaejbkeqprzyvi`; repo `AvSeMA/avenue-sales-audit`; baseline `main` at `57af44fd3c009ee23a046e347cbfcbab3b8dacaf`.
- `pg_class` / `pg_namespace`, `has_table_privilege`, `pg_policies`, `pg_proc`, `pg_default_acl`, `information_schema.column_privileges`, and `pg_namespace.nspacl` read through Supabase read-only SQL queries.
- **54** ordinary/partitioned tables: **50 public**, **4 analytics**. **53** without RLS. `public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po` has RLS.
- `public` has **49** tables with effective `TRUNCATE` and `REFERENCES` for both `anon` and `authenticated`; its OnlinePBX table does not. These roles lack effective table-level SELECT/INSERT/UPDATE/DELETE on the 54 inventoried tables. This is a more precise finding than the broad Supabase Advisor warning. Column-level ACL audit showed 1,434 REFERENCES grants to each of anon/authenticated across 49 tables and no SELECT/INSERT/UPDATE grants to these two roles.
- `analytics` has no effective table-level privileges for anon/authenticated; `service_role` retains SELECT/INSERT/UPDATE/DELETE on all four analytics tables. `analytics` schema USAGE limited to service_role/postgres; `public` schema USAGE allowed for anon/authenticated/PUBLIC.
- `pg_policies` query reported no policies in public/analytics on the checked snapshot. Four `analytics` functions (`get_sales_dashboard_v1`, `get_sales_deals_v1`, `publish_sales_v1`, `refresh_sales_daily`) are SECURITY INVOKER, with explicit EXECUTE for postgres/service_role only. Public functions examined are also not SECURITY DEFINER; many trigger functions have default ACL `NULL` and require separate execution-path review.
- No user-defined views/materialized views or entries in `pg_default_acl` were returned by the snapshot query. Review exposed Data API schemas in Supabase Dashboard separately; database catalog access alone does **not** prove API configuration.

**Risk:** PostgreSQL RLS does not protect `TRUNCATE`. Revoke improper table privileges and enable RLS, but do not assume there was verified row exfiltration. Investigate logs and decide key rotation with the owner, not in this PR. Existing column-level REFERENCES privileges must also be verified removed.

## Table classification and intended consumer

| Tables | Count | RLS before | Client roles | Intended access |
|---|---:|---|---|---|
| `public.src_01_*` through `src_32_*`, `src_34_*` through `src_36_*` | 35 | disabled | deny all | server collectors / ingestion |
| `public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po` | 1 | enabled | deny all | server collector |
| `public.source_records`, `source_record_versions` | 2 | disabled | deny all | collector SQL role |
| Remaining `public` registry, checkpoints, ingestion, analysis, metadata tables | 12 | disabled | deny all | authorized server SQL roles |
| `analytics.fact_sales_events`, `fact_sale_services`, `mart_sales_daily`, `sales_publication_state` | 4 | disabled | deny all | server-only analytics client |
| **Total** | **54** | **53 disabled** | **deny** | server only |

The 12 metadata tables are `schema_migrations`, `field_sections`, `field_registry`, `record_identity_fields`, `ingestion_runs`, `ingestion_checkpoints`, `analysis_runs`, `ingestion_quarantine`, `record_links`, `analysis_inputs`, `analysis_outputs`, `metric_definitions`.

## Effective privilege matrix (before → planned after)

| Schema and role | SELECT/INSERT/UPDATE/DELETE | TRUNCATE/REFERENCES | After migration |
|---|---|---|---|
| public, anon | none | 49 tables each | no table privileges |
| public, authenticated | none | 49 tables each | no table privileges |
| analytics, anon/authenticated | none | none | no table privileges |
| analytics, service_role | all four analytics tables | not necessary | unchanged |
| public, collector DB connection | **role not identified from credentials** | **requires role check** | unchanged unless its role inherits from PUBLIC/anon/authenticated; confirm before rollout |

`PUBLIC` is a PostgreSQL pseudorole applying to all roles; removing `PUBLIC` table privileges can disrupt users relying on them. Check role inheritance and grant sources for each collector before rollout. Do not copy secrets into reports.

## Verified application dependencies

- `sales-dashboard/lib/supabase-server.ts`: `getAuthenticatedUser` uses `SUPABASE_URL` and `SUPABASE_ANON_KEY` for Supabase auth; `getAnalyticsClient` uses **server-only** `SUPABASE_SERVICE_ROLE_KEY` with `analytics` schema. No browser service-role key observed in this file.
- `sales-dashboard/app/api/dashboard/route.ts` executes the `get_sales_dashboard_v1` RPC using the server analytics client after auth check; the RPC's explicit service_role EXECUTE grant should remain intact.
- `.github/workflows/collect-amocrm.yml` uses `DATABASE_URL` and `DB_SCHEMA=public`. `radist_collector/storage.py` and `summari_collector/storage.py` use `psycopg` connections. Verify the actual database roles behind these connection strings without exposing values. Other collectors and server routes need end-to-end staging verification.

## Change and safety gates

Proposed `database/migrations/20261211_p0_01_contain_client_table_access.sql`:
1. asserts precisely 54 tables and 53 currently missing RLS (fails safely if schema drifts);
2. revokes ALL table privileges from `anon`, `authenticated`, `PUBLIC` across the inventoried tables;
3. enables RLS on the 53 tables previously lacking it, leaving the existing OnlinePBX policy state enabled;
4. commits atomically. No production execution in this PR.

`database/tests/p0_01_table_access.sql` checks all 54, both client roles, RLS, and retained analytics service access.

**Before any production migration:** identify collector/login roles and inherited rights, check all external applications, examine Data API exposed schemas, check SECURITY DEFINER RPC/view paths, verify staging data collection, execute the SQL regression script and HTTP negative access tests, prepare incident response and key-rotation decision, obtain explicit owner approval. Do not apply a blanket `ENABLE RLS` alone.

**Rollback/forward-fix:** no automatic blanket GRANT rollback (would re-expose data). Capture catalog ACL and RLS snapshots immediately before rollout and retain securely; restore only previously approved role-specific grants and policies through reviewed migrations if a consumer breaks. Prefer correcting collector connection roles or explicit server-only grants, not reopening client access.

## Tests and blockers

- PASS (read-only): catalog tables/RLS inventory, effective permissions, source inspection of dashboard and collector paths.
- NOT RUN: local migration replay (no locally installed Supabase CLI/PostgreSQL here, production DDL prohibited).
- NOT RUN: staging negative SQL/HTTP tests or collector/dashboards smoke tests (no confirmed compatible staging database).
- NOT VERIFIED: current Data API exposed-schemas setting and DB role identities behind workflow secrets.
- Blocker: no complete reproducible production DDL in git, so testing from a clean database is not currently possible without schema restoration/export; must not pretend otherwise.

**Definition of Done remains BLOCKED** until migration tested with staging workloads, all client operations denied, consumers preserved, and owner signs off on rollout.


## Follow-up verification (2026-12-11)

### Collector identity resolution

| Collector | Workflow variable | Database path | Verified actual PostgreSQL login |
|---|---|---|---|
| amoCRM full/backfill/resume | `DATABASE_URL` | PostgreSQL, `DB_SCHEMA=public` | BLOCKED: GitHub Secret not available for introspection |
| Radist collect/map | `DATABASE_URL` | `psycopg`; raw schema `radist_raw`, mapper uses public | BLOCKED: no collector connection active in sampled `pg_stat_activity` |
| OnlinePBX collect/map | `DATABASE_URL` | PostgreSQL | BLOCKED: no collector connection active in sampled `pg_stat_activity` |
| Summari collect | `DATABASE_URL` | `psycopg`; public source tables | BLOCKED: no collector connection active in sampled `pg_stat_activity` |

All four collector workflows reference the same GitHub secret key `DATABASE_URL`; this strongly suggests a shared login **if the same repository secret applies at runtime**, but it is not proof of the actual login identity or of separate environment overrides. The removed fallback credential is no longer referenced by the four collector/probe workflows. A read-only probe script `database/scripts/probe_collector_db_role.py` and opt-in `.github/workflows/p0-01-db-role-audit.yml` were added. It reports only PostgreSQL role names, role membership, read-only status and BYPASSRLS bit; it never prints credentials. A maintainer can run it on the branch after reviewing credentials/environment scope.

A read-only `pg_stat_activity` sample showed `authenticator`, `pgbouncer`, `postgres`, and `supabase_admin` platform sessions, but no identifiable active collector session. `current_user` from the Supabase SQL management connection is `postgres` and **does not establish the collector login**.

### Staging availability and test limitations

Supabase `list_branches` returned only the default branch `main`. Owner requested zero-cost validation: no Supabase branch will be created. A GitHub Actions PostgreSQL 17 service-container test now recreates a **synthetic** 54-table schema; it is not production/staging schema parity. No production data is used. The current execution environment has no `supabase` CLI, `psql`, Postgres server, or Docker; execution is delegated to the new opt-in/PR GitHub Actions PostgreSQL 17 regression. Actual results must be read from its run logs; until a successful run is observed, mark NOT VERIFIED.

The SQL migration was strengthened to **revoke column-level ACLs**, not only table-level grants. Existing production snapshot reports 1,434 column-level REFERENCES grants per client role across 49 tables; these are not reliably cleared by only a table-level REVOKE. The regression test now checks column-level SELECT/INSERT/UPDATE/REFERENCES as well.

### Live RPC evidence and limitations

Four analytics functions were checked via `has_function_privilege`: `get_sales_dashboard_v1`, `get_sales_deals_v1`, `publish_sales_v1`, and `refresh_sales_daily`. All are SECURITY INVOKER, callable by `service_role` and not by `anon` or `authenticated`. The current `postgres` management session successfully called `get_sales_dashboard_v1` with a read-only date filter; status was `blocked_missing_history`. `get_sales_deals_v1` was also callable, returning zero records for that filter. This confirms callable SQL signatures and current database behaviour, **not post-migration staging behaviour** or an authenticated end-user HTTP path.

### Owner approval gate

No approval for production DDL has been recorded. PR #13 remains a **draft**. Required separate review:
1. Confirm real collector login with opt-in read-only workflow; verify membership and grants, including `PUBLIC`, without exposing passwords.
2. Establish staging and obtain any required spend approval first. Apply migration there; run SQL negative test plus end-to-end no-real-customer-data ingestion/RPC tests.
3. Check exposed schemas and ACL/RPC default privileges in staging.
4. Obtain explicit owner approval for the precise production migration, rollback/forward-fix, and maintenance window. The instruction to execute diagnostic tasks is **not** interpreted as permission to alter production.


### Zero-cost isolated SQL regression

A workflow `.github/workflows/p0-01-postgres-regression.yml` uses a GitHub-hosted PostgreSQL 17 service container to construct `database/tests/p0_01_fixture.sql`, apply the proposed migration, and run negative permission checks. Its fixture reproduces counts (49 public tables missing RLS, one public OnlinePBX table with RLS, four analytics tables), representative table/column grants, and analytics service role rights. **It does not reproduce actual constraints, triggers, production RPC bodies or collector connectivity.** This is a synthetic regression, not compatible staging in the full sense. Avoid spending money on Supabase branch resources. The repository is public; confirm any organizational GitHub Actions quota restrictions before workflow execution.

The repository workflows for full/backfill/resume amoCRM and P0-01 role audit now use only `DATABASE_URL`. Deleting an actual stored secret is a separate GitHub repository configuration action, not achieved by editing tracked YAML. Do not print secret values.


### Actual isolated CI result

- GitHub Actions run [48792439429](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48792439429) completed **SUCCESS** at 2026-12-11 13:29 UTC (commit `54d8248e4acd9ecde6b59ac9b116000fb8468d71`).
- Passed: PostgreSQL 17 container setup, creation of a synthetic 54-table schema, migration execution, table and column effective privilege negative tests, analytics `service_role` checks.
- These are valid fixture-level checks. Real collector login roles, complete production DDL, production-specific RPC after migration and end-to-end staging workload behaviour remain **BLOCKED / NOT VERIFIED**. Production remains unchanged.

### Verified collector database login (read-only GitHub Actions)

- [GitHub Actions run 48793189455](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48793189455), branch `security/p0-01-contain-table-acl`, commit `5bdac03c8c4f2ea743fae862a4ca9de01dac4df7`.
- Actual DB connection using repository `DATABASE_URL` succeeded. PostgreSQL returned `current_user=postgres`, `session_user=postgres`, `transaction_read_only=on`, `rolbypassrls=true`. Role membership checks for `anon`, `authenticated`, `service_role` were true.
- Three amoCRM workflows and the Radist, OnlinePBX and Summari collection workflows consume the same repository secret name `DATABASE_URL`; therefore under their checked-in current configuration they all target this role. This does **not** prove that no alternate runtime overrides exist or that the collectors work after the migration.
- First successful identity probe [run 48793095536](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48793095536) returned `transaction_read_only=off`. The probe was hardened to explicitly set transaction read-only and rerun successfully as above. Treat only the hardened run as the read-only verification.
- No credentials were printed, no data tables were queried, and no production DDL was executed.

### Production-metadata-shaped compatibility test: actual result

GitHub Actions [run 48794132533](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48794132533): **SUCCESS** (2026-12-11 UTC), isolated PostgreSQL 17 service container; no production DB connection, no real customer data, no billable Supabase staging branch.

Artifacts:
- `database/tests/p0_01_metadata_schema.sql`: read-only catalog-derived definitions of 54 tables and all 1,547 columns (types, defaults, nullability, identity), **not** a complete pg_dump.
- `database/tests/p0_01_metadata_registry.sql`: 295 schema/field mapping entries for amoCRM, Summari, and OnlinePBX; no customer values.
- `database/tests/p0_01_metadata_analytics_rpc.sql`: actual definitions of all four analytics functions.
- `database/tests/p0_01_metadata_environment.sql`: generated synthetic roles, representative unique indexes, minimal ACL state, and `sales_publication_state` marked `blocked_missing_history`.
- `database/tests/p0_01_metadata_smoke.py`: actual Python writer/mapper codepaths with manufactured rows only, localhost DB guard.
- `.github/workflows/p0-01-metadata-e2e.yml`: repeatable test applying the proposed RLS/ACL migration before collector and RPC smoke checks.

Checked-in CI log records:
- PASS amoCRM registry + source/typed upsert.
- PASS Radist raw writer + checkpoint.
- PASS Summari source + typed call upsert/idempotency.
- PASS OnlinePBX actual typed mapper.
- PASS real analytics dashboard/deals RPC under service_role.
- PASS denied RPC execution for anon/authenticated.
- PostgreSQL SQL permission test and migration both completed successfully.

**Scope warning:** This test is *metadata-shaped integration smoke*, not a full production-compatible staging clone: constraint set, snapshot triggers, all indexes, extensions, Data API, external source APIs, full historical refresh and deployed Next.js end-to-end sessions have not been restored/verified. CI runs under synthetic local postgres and a locally created service_role. Do not claim all deployment consumers are validated. Production remains unchanged.

Initial attempts exposed only fixture gaps: empty-table `setval(0)` in amoCRM and absent field 5 in a stub registry; both fixed in test data by adding a synthetic existing parent and importing only registry **metadata**. The production collector code was not modified.

### Residual blocker / next action

BLOCKED for strict "full production parity" and production rollout: restore missing constraints/triggers/indexes and Supabase-managed API context to a disposable environment without customer rows; test source import and complete flows with mocked external services and authenticated dashboard HTTP routes. Approve rollout separately after that evidence. No external paid calls or production migration have been run.

### Extended coverage of all four analytics RPC

[GitHub Actions run 48794419724](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48794419724) completed **SUCCESS** using the same isolated PostgreSQL 17 metadata-shaped fixture with manufactured data only. It exercised:
- `get_sales_dashboard_v1(jsonb)`: initial `blocked_missing_history` result, later `ready` after publication;
- `get_sales_deals_v1(jsonb, integer, integer)`: callable, no historical rows;
- `refresh_sales_daily(date, date)`: generated exactly one daily aggregate from a fake verified sales event;
- `publish_sales_v1(date, date, bigint, boolean)`: published version 1 for the fake event.
- Verified `anon` and `authenticated` cannot execute any of these four functions.

Log: `PASS all four real analytics RPC (read, refresh, publish) under service_role`. This expands SQL function coverage but does not cover Next.js user authentication over HTTP or production triggers/constraints. No production changes were made.


---

## Live production catalog correction and rollout update (2026-12-11)

This section supersedes earlier statements in this document where the first inventory snapshot described collector roles as unknown, reported no default ACL rows, or described the 1,434 REFERENCES rows as explicit column ACLs.

### Current read-only catalog findings

- The current catalog still contains **54 tables** (50 in `public`, 4 in `analytics`), with **53 RLS-disabled** and the OnlinePBX table RLS-enabled. No production DDL has been executed.
- `anon` and `authenticated` have no effective SELECT/INSERT/UPDATE/DELETE on the 54 tables, but each has TRUNCATE, REFERENCES, TRIGGER and MAINTAIN on 49 public tables. `service_role` also has TRUNCATE, REFERENCES, TRIGGER and MAINTAIN on all 50 public tables. The current migration now removes those public-table privileges from `anon`, `authenticated`, `PUBLIC`, and `service_role`.
- `analytics` retains SELECT/INSERT/UPDATE/DELETE for `service_role` on all four analytics tables. The migration deliberately preserves those grants and the analytics sequence grant.
- `information_schema.column_privileges` reports 1,434 REFERENCES rows per client role because table-level REFERENCES is expanded across columns in that view. `pg_attribute.attacl` reports **zero explicit column ACLs** in the current production catalog. The migration still revokes per-column ACLs defensively in case any are introduced before rollout.
- `pg_default_acl` contains **26 rows**, not zero. In `public`, defaults owned by `postgres` grant TRUNCATE/REFERENCES/TRIGGER/MAINTAIN to API roles and `service_role`; defaults owned by `supabase_admin` grant table CRUD, sequence privileges and function EXECUTE to `anon`, `authenticated` and `service_role`. All 54 current application tables are owned by `postgres`. The migration hardens future `postgres`-owned public objects. `supabase_admin` is a separate superuser; the migration connection `postgres` is not a member of that role and cannot alter its default ACLs. No current application table is owned by `supabase_admin`; its defaults are platform-managed and remain an explicit residual limitation. New server access must be granted explicitly.
- The current public-schema catalog has **zero views/materialized views**, **zero RLS policies**, and **zero SECURITY DEFINER routines** among the 29 routines inspected. Four analytics RPCs are SECURITY INVOKER and explicitly executable by `service_role`, not `anon` or `authenticated`. The 25 public routines are trigger-returning functions, not application RPC endpoints.
- The live SQL management connection reports `current_user=postgres`; this alone is not used as evidence for collector identity. The separate hardened read-only GitHub Actions probe below is the collector-role evidence.
- The Data API exposed-schema configuration is still not readable from the available database catalog query (`pgrst.db_schemas` is unset in that session); confirm it in Supabase Dashboard before closing the API-configuration check.

### Collector identity and consumer impact

- Hardened read-only probe [run 48793189455](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48793189455) connected through repository `DATABASE_URL` and reported `current_user=postgres`, `session_user=postgres`, `transaction_read_only=on`, `rolbypassrls=true`. No credentials or data rows were printed/read.
- amoCRM, Radist, OnlinePBX and Summari checked-in workflows all use the same `DATABASE_URL` secret. Under the checked-in repository configuration, their database connection therefore uses the verified `postgres` login. `DATABASE_SESSION_POOLER` is not a fallback or candidate.
- `sales-dashboard/lib/supabase-server.ts` is server-only: the anon key is used for Auth `getUser()`; the service-role key is used by the server analytics client with schema `analytics`. `sales-dashboard/app/api/dashboard/route.ts` authenticates first and calls `get_sales_dashboard_v1`. No browser service-role key is present in the inspected server client.
- This supports the expected consumer model: collectors use the `postgres` DB login; the dashboard uses `service_role` only for `analytics`; browser roles receive no table access.

### Revised migration and tests

The migration now:
1. asserts the 54-table / 53-RLS-disabled production shape before changing anything;
2. removes all table and per-column privileges for `anon`, `authenticated`, and `PUBLIC` from all 54 tables;
3. additionally removes all table/per-column privileges from `service_role` on the 50 public tables, while preserving analytics service-role grants;
4. removes existing public-sequence privileges for API roles and `service_role`;
5. revokes future public-schema table, sequence and function defaults from `anon`, `authenticated`, `service_role`, and `PUBLIC` for the actual application object owner `postgres` (the separate `supabase_admin` superuser defaults cannot be changed by this migration role);
6. enables RLS on the 53 tables where it is disabled.

The updated PostgreSQL 17 fixtures reproduce the observed public default grants and service-role public grants. The SQL regression now checks current table/column/sequence privileges, retained analytics access, and creates new public tables, sequences and functions under `postgres` to prove the application owner's future defaults remain closed.

**Owner approval:** explicit permission for the P0-01 production rollout was received in the project conversation on 2026-12-11. The revised migration has not yet been applied. Await the new isolated CI runs and final preflight; do not describe the production rollout as complete before live post-migration checks pass.

**Remaining limitation:** the zero-cost PostgreSQL 17 CI fixture is metadata-shaped and synthetic, not a full clone of every production trigger, constraint, extension, external API or deployed HTTP session. No paid Supabase branch or production customer data is used.


### Privilege boundary clarification — `supabase_admin`

A further live role check established `supabase_admin.rolsuper=true`, while `postgres.rolsuper=false`, `postgres` is not a member of `supabase_admin`, and the reverse membership is true. Therefore the production migration runner cannot legally alter `supabase_admin`'s default ACLs. The migration now fails closed if any of the 54 application tables are not owned by `postgres`, and only changes defaults for `postgres`. This is not a claim that `supabase_admin` defaults were removed: its platform-managed defaults remain unchanged. Current app tables are all `postgres`-owned; a future table created by `supabase_admin` in `public` would need a separate platform-admin change or an explicit post-create ACL correction.


---

## Production rollout result (2026-12-11) — FINAL

This section supersedes earlier pre-rollout statements in this document that the migration was not applied or that owner approval was outstanding.

### Deployment
- PR [#13](https://github.com/AvSeMA/avenue-sales-audit/pull/13) merged into `main`; merge commit `71d546917dc2c5a85f24c68ce8eb5a34266fc730`.
- Supabase migration applied successfully: version `20261211163243`, name `p0_01_contain_client_table_access`.
- No paid Supabase branch was created. No customer data was copied or changed by the migration.
- Before the actual apply, the exact revised migration plus `database/tests/p0_01_table_access.sql` passed in a rollback-only transaction against the live production catalog. The transaction used `lock_timeout=2s` and `statement_timeout=60s`; all assertions passed and the transaction was rolled back. Follow-up read-only checks confirmed original ACL/RLS state remained unchanged before the actual apply.

### Post-apply live catalog verification

| Check | Result |
|---|---:|
| Application tables in public/analytics | 54 |
| RLS enabled | 54 |
| RLS disabled | 0 |
| Non-postgres table owners | 0 |
| anon effective table privileges (all 8 checked) | 0 |
| authenticated effective table privileges (all 8 checked) | 0 |
| service_role public table privileges (all 8 checked) | 0 |
| service_role CRUD on analytics tables | 4/4 |
| anon/authenticated public sequence USAGE/SELECT/UPDATE | 0 |
| service_role public sequence USAGE/SELECT/UPDATE | 0 |
| service_role analytics sequence USAGE/SELECT | preserved |

The eight checked table privileges were SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER and MAINTAIN. All four analytics RPCs remain SECURITY INVOKER, executable by `service_role`, and not executable by `anon` or `authenticated`.

A read-only dashboard RPC call under `SET ROLE service_role` succeeded and returned `blocked_missing_history` for a future-only date filter. The sales-deals RPC returned no matching records for that filter. No refresh/publish/write RPC was run in production.

The business publication state remains unchanged: `status=blocked_missing_history`, `published_version=0`, `source_event_count=0`. The rollback-only probe objects were absent after rollback.

### RLS and managed roles

Supabase's post-migration security advisor reports 54 `rls_enabled_no_policy` informational findings. This is intentional for the current server-only design: browser roles have no table privileges; `postgres` and `service_role` bypass RLS for their authorized server paths. No permissive client policies were added.

Two Supabase-managed roles, `supabase_read_only_user` and `supabase_etl_admin`, retain SELECT on the 54 tables and have `BYPASSRLS=true`. They were not changed because they are separate platform-managed roles, not the application collector or browser roles. Their credential/configuration lifecycle is outside this migration and should be treated as a separate platform-security review.

### Default-privilege boundary

- New public objects created by `postgres` are hardened: table/sequence grants to `anon`, `authenticated`, `service_role`, and `PUBLIC` are revoked; PostgreSQL's global default function EXECUTE grant to `PUBLIC` is revoked, and public-schema function grants to the API/server roles are revoked.
- `supabase_admin` default ACLs remain platform-managed and unchanged. The production migration runner `postgres` is not a member of that superuser role and cannot alter those defaults. No current application table or sequence is owned by `supabase_admin`; all 54 tables and all 9 sequences are owned by `postgres`.

### Remaining follow-ups (not blockers for the applied table ACL migration)

1. Confirm the Data API exposed-schema list in Supabase Dashboard; it was not available from the current SQL management connection. The audited application tables are now protected by ACLs and RLS.
2. Run an authenticated end-to-end HTTP smoke of the deployed Next.js dashboard route; source inspection and direct service_role RPC verification passed, but the deployed browser session path was not exercised.
3. Separately review the 25 pre-existing mutable-search_path function warnings and the Auth leaked-password-protection warning. They were not introduced or changed by P0-01.
4. Keep `supabase_admin` platform defaults and the managed ETL/read-only roles under separate review; do not grant them to client applications.

**Final P0-01 status:** APPLIED and POST-VERIFIED for the 54 application tables, public sequences, analytics service-role grants and postgres-owned future defaults. Remaining follow-ups are explicitly scoped above; no claim is made that every Supabase platform setting or deployed HTTP session has been independently tested.


---

## Strict P0-01 acceptance follow-up (2026-12-11)

**Overall Definition of Done: PARTIAL / BLOCKED.** The applied production migration remains verified. This section supersedes any wording suggesting complete task acceptance. No new production DDL, credential changes, paid resources, or external collector calls were performed in this follow-up.

| Item | Status | Evidence / next action |
|---|---|---|
| 1. Data API exposed schemas | BLOCKED | Read-only catalog query against pg_db_role_setting, filtering pgrst.db_schemas, returned zero rows. The management session setting was previously unset. Neither establishes the actual exposed schema list. Confirm in Supabase Dashboard > Integrations > Data API > Settings, or via authorized Management API. Direct HTTP from this execution environment failed DNS resolution (curl exit 6). |
| 2. Authenticated deployed HTTP smoke | BLOCKED | No connected Vercel integration or authorized test session available. Existing direct SQL RPC smoke and source inspection are not equivalent to deployed HTTP. Verify unauthenticated rejection and authenticated dashboard/deals responses with an authorized account and a future-only filter, without logging cookies, tokens or customer rows. |
| 3. Four production collectors after migration | BLOCKED | SELECT grouped by source_name/status from public.ingestion_runs with started_at >= 2026-12-11 16:32:43 UTC returned zero rows. Last recorded starts: amoCRM Dec 10 12:33 UTC; Radist Dec 10 13:35 UTC; onlinepbx Dec 11 07:52 UTC; Summari Dec 11 08:21 UTC. Wait for normal runs or obtain approval for bounded external calls, then verify run status and aggregate saved counts. Prior isolated CI and DATABASE_URL role probe remain PASS. |
| 4. supabase_admin defaults | BLOCKED (platform boundary) | Live pg_roles confirms supabase_admin is superuser and postgres is not a member; postgres is not superuser. Do not attempt escalation. All existing application objects are postgres-owned. Request platform-supported remediation or documented exception from owner. |
| 5. Managed ETL/read-only roles | BLOCKED for necessity determination | Live effective privilege query: each role can SELECT 54/54 tables; neither has INSERT/UPDATE/DELETE/TRUNCATE on these tables; both have BYPASSRLS and LOGIN. pg_stat_activity returned zero current connections for either role, which is not evidence of historical non-use. Confirm configured ETL/replication/read-only integrations and platform requirements before changing anything. |
| 6. P0-04 and P0-11 prerequisites | BLOCKED | GitHub PR search P0-04 returned zero matches; P0-11 returned PR #13 only, not independent completion evidence. Exact task documents and pre-rollout acceptance evidence not available in this follow-up. Obtain both original task specs and verify their acceptance separately. Do not retrospectively claim prerequisites were met. |
| 7. CLI/staging deviation | DOCUMENTED | No Supabase CLI or Docker executable in current execution environment. Original migration was versioned and applied via Supabase connector, not generated through CLI. Free PostgreSQL 17 synthetic fixture and rollback-only live catalog test passed, but not a full Supabase staging clone. No paid branch authorized. Owner must explicitly accept alternative or provide a zero-cost full-parity environment; documentation alone does not satisfy strict staging requirement. |

### Reproducible read-only checks

```sql
SELECT coalesce(r.rolname,'ALL') AS role, coalesce(d.datname,'ALL') AS db, s AS setting
FROM pg_db_role_setting x LEFT JOIN pg_roles r ON r.oid=x.setrole
LEFT JOIN pg_database d ON d.oid=x.setdatabase
CROSS JOIN LATERAL unnest(x.setconfig) s WHERE s LIKE 'pgrst.db_schemas=%';

SELECT source_name,status,count(*) AS runs,min(started_at),max(finished_at),sum(records_saved)
FROM public.ingestion_runs WHERE started_at >= timestamptz '2026-12-11 16:32:43+00'
GROUP BY source_name,status;

SELECT rolname,rolsuper,rolbypassrls,rolcanlogin,pg_has_role(current_user,oid,'MEMBER') AS member
FROM pg_roles WHERE rolname IN ('postgres','supabase_admin','supabase_read_only_user','supabase_etl_admin','authenticator');

SELECT r.rolname,
 count(*) FILTER (WHERE has_table_privilege(r.oid,c.oid,'SELECT')) AS readable,
 count(*) FILTER (WHERE has_table_privilege(r.oid,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE')) AS writable
FROM pg_roles r CROSS JOIN pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE r.rolname IN ('supabase_read_only_user','supabase_etl_admin','anon','authenticated')
AND n.nspname IN ('public','analytics') AND c.relkind IN ('r','p')
GROUP BY r.rolname ORDER BY r.rolname;

SELECT usename,count(*) AS connections FROM pg_stat_activity
WHERE usename IN ('supabase_read_only_user','supabase_etl_admin') GROUP BY usename;
```

All five SQL checks returned successfully. The client roles each had zero readable and writable tables in the effective privilege check. Existing regression evidence remains in the previous sections. No new production changes were made. Full task acceptance remains blocked until the above checks are resolved or the owner explicitly accepts documented deviations.


### Vercel connector follow-up (2026-12-11 17:13 UTC)

The Vercel account connection became available after the preceding assessment. Actual project **avenue-sales-dashboard** (id prj_YiBfyXMCSF5v8Ytz3cJte3uvKkcY), team Hobby, Git-linked to AvSeMA/avenue-sales-audit, was discovered. The last production deployment built from main commit f677415ea808062a017a390def3da21a308e92a6 was READY. Project production domain: https://avenue-sales-dashboard.vercel.app. Environment variable *names* SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY are present for production and preview (encrypted/sensitive; values not read or modified). Presence alone does not establish that the values are nonempty or valid.

Production HTTP requests via the connected Vercel fetch action (no user session, future-only filters):
- GET / => HTTP 200, Supabase Auth login form rendered.
- GET /api/dashboard?date_from=2099-01-01&date_to=2099-01-02 => **HTTP 401**, JSON `{"error":"unauthorized"}`, so unauthenticated route rejection **PASS**.
- GET /api/deals?date_from=2099-01-01&date_to=2099-01-02 => HTTP 404. This URL is not the confirmed deals route: source file at sales-dashboard/app/api/deals/route.ts does not exist on main; do not treat this as proof of a defect in the actual deals endpoint.

Vercel runtime error clusters for the last 24h exposed an **earlier** issue: 11 `Missing server-side Supabase service key` errors on /api/dashboard, first 2026-12-10 12:47:31Z, last 2026-12-11 11:00:55Z (before the P0-01 migration), 6 users; these do not prove a current failure. The last-hour error query returned no runtime errors; the last-20-minute filtered log query returned no matching logs. The latter is not evidence that an authorized post-migration dashboard request succeeded.

**Item #2 updated: unauthenticated HTTP negative smoke PASS; authorized HTTP positive smoke still BLOCKED** pending a permitted Supabase Auth test account/session, which must not be logged or included in this report. Vercel project/deployment discovery and metadata review are now done. No configuration or deployment change occurred.

### Data API schema inventory follow-up (2026-12-11)

Official Management API endpoint: GET /v1/projects/{ref}/postgrest. Connected Supabase tools do not expose this endpoint. PostgREST logs contained no matching PGRST106/schema-list message in the queried window. Direct HTTPS from the execution container failed DNS resolution. GitHub Actions read-only probe [run 48834302500](https://github.com/AvSeMA/avenue-sales-audit/actions/runs/48834302500) completed with failure: no usable existing Management or publishable/anon key; no config established. No credential values were printed. Fresh SQL check confirms public 50/50 and analytics 4/4 RLS-enabled, zero client-accessible tables for SELECT/INSERT/UPDATE/DELETE/TRUNCATE. This is not a substitute for exposed schema configuration. Item 1 remains BLOCKED until owner supplies the Data API settings screen or runs the authorized Management API read. No production configuration changes.


### Authenticated production smoke failure (2026-12-11 17:18 UTC)
Owner reported browser failure during the future-period dashboard smoke. Vercel production logs confirm five GET /api/dashboard exceptions between 17:17:20 and 17:17:44 UTC on deployment dpl_GUyc87XXvhXoS8BAdz6bWgn3vPXK: `Missing server-side Supabase service key`. Source checks show this exception is thrown only after getAuthenticatedUser succeeds, when SUPABASE_SERVICE_ROLE_KEY is falsy. Positive smoke therefore FAIL, not merely untested. Project metadata lists the sensitive variable for production and preview, created 2026-12-10 12:32 UTC; failing deployment created 2026-12-11 16:34 UTC. Metadata does not establish a nonempty runtime value; simple deployment predating variable creation is ruled out. No secret values requested or read. Owner must verify/re-enter the existing correct server-only key in Vercel, authorize redeployment, then repeat authenticated future-period HTTP smoke and verify 200/private no-store plus expected publication state. No changes to production configuration or credentials made.

### Deferred work register — P0-01 / item 1 (2026-12-11 17:26 UTC)

| Field | Value |
| --- | --- |
| Work item | P0-01 / 1 — verify Supabase Data API Exposed schemas |
| Status | BLOCKED — awaiting owner evidence |
| Next action | Owner opens [Data API settings](https://supabase.com/dashboard/project/yhiigmcaejbkeqprzyvi/integrations/data_api/settings) and supplies a screenshot of Exposed schemas only (no keys or credentials). Auditor records the exact list, checks it against server-only architecture, and identifies any necessary changes without applying them automatically. |
| Acceptance | Exact exposed schema list recorded and reviewed; any discrepancy resolved or explicitly accepted; item 1 status updated with evidence. |
| Connectivity | At 2026-12-11 17:26:38 UTC, project ACTIVE_HEALTHY and read-only SELECT returned connectivity_ok=1. GitHub probe failure is specific to missing usable API credentials in that workflow, not a database outage. |

No production changes. This work item is deferred, not completed.

### Collector production follow-up — P0-01 item 3 (2026-12-11)

Read-only ingestion_runs query after migration cutoff 2026-12-11 16:32:43 UTC returned zero rows. Latest per case-insensitive source: amoCRM 2026-12-10 12:33 UTC failed/cancelled, 0 saved; Radist 2026-12-10 13:35 UTC failed/cancelled, 0 saved; OnlinePBX 2026-12-11 07:52 UTC succeeded, 12 saved; Summari 2026-12-11 08:21 UTC succeeded, 5792 saved. All precede migration. Current main collect-amocrm.yml, collect-radist.yml, collect-onlinepbx.yml and collect-summari.yml use workflow_dispatch only, not cron. amoCRM full from selected date, Radist initial from 2026-11-01 (map_only skips API), OnlinePBX initial or explicit resume point, Summari incremental/full. No workflow dispatch action is available in the GitHub connector. Do not rerun historical full jobs automatically; owner must authorize actual external collection and select bounded inputs, or launch via Actions UI. Verify successful new ingestion_runs entries and workflow logs for all four. Item 3 remains PARTIAL/BLOCKED; synthetic tests do not establish production collector success. No production writes or external collector calls initiated.

Owner agreed to proceed with controlled collector verification and a separate scheduling task. Tracked in [issue #15](https://github.com/AvSeMA/avenue-sales-audit/issues/15). Source review: amoCRM auto can fall back to full and install_schema is called; Radist incremental requires completed initial checkpoints; OnlinePBX accepts explicit UTC resume point; Summari supports incremental. No production dispatch performed; connector lacks dispatch. Schedule frequency and timezone require owner agreement; no cron enabled. Item 3 remains open.


### Managed supabase_admin defaults: platform limitation verified (2026-12-11)
Live SQL confirms current/session user postgres, not superuser, not a member of supabase_admin; supabase_admin is superuser. Its public default ACL grants anon/authenticated/service_role table privileges (8 each), sequence privileges (3 each), function EXECUTE; implicit global PUBLIC function EXECUTE also remains. Supabase explicitly documents that customers cannot change these defaults or assume this reserved role: https://supabase.com/kb/troubleshooting/cant-change-the-default-privileges-of-supabase_admin-in-the-public-schema-448af9 (updated 2026-11-04). Supported mitigation: harden postgres defaults and keep extensions out of public. Live verification: all 54 tables, 9 sequences and 29 functions in public/analytics owned by postgres; no extensions in public or analytics (pg_stat_statements, pgcrypto, uuid-ossp in extensions; plpgsql in pg_catalog; supabase_vault in vault). postgres default ACL contains no anon/authenticated/PUBLIC grants in global/public/analytics; global function EXECUTE restricted to postgres; analytics service_role table CRUD and sequence SELECT/USAGE preserved. No DDL necessary. Status: supported mitigation PASS; literal modification of managed defaults BLOCKED by platform, residual risk if future extensions are installed in public. Require future extensions outside public and repeat owner/default ACL checks after schema changes; owner acceptance required for closing literal criterion as not applicable. No production changes.

### Deferred work register — collector acceptance and scheduling (owner request)

| ID | Deferred work | Status | Acceptance evidence |
| --- | --- | --- | --- |
| P0-01/3.5 | Controlled production runs of all four collectors | OPEN / BLOCKED | Four new successful workflow runs and corresponding ingestion_runs after migration; bounded inputs agreed. |
| P0-01/3.6 | Verify Supabase access during actual collection | OPEN | No database ACL, RLS or permission errors in the four real runs. |
| P0-01/3.7 | Confirm data persistence | OPEN | Reconcile records_seen, records_saved and persisted source rows for each run; explain any zero result. |
| P0-01/3.8 | Implement automatic collector scheduling | OPEN | Separate issue #15 and reviewed PR; safe incremental checkpoints, concurrency protection, approved cadence and resource limits; successful scheduled smoke. |

Tracking: https://github.com/AvSeMA/avenue-sales-audit/issues/15. IDs above are local register references, not new roadmap priorities. Production dispatch remains unavailable through the connected GitHub interface; schedule not approved or enabled. No production changes.


### Owner acceptance — P0-01 follow-up item 4 (2026-12-11)
The project owner explicitly approved replacing the literal modification of platform-managed supabase_admin default privileges with the verified supported compensating controls described above. Item 4 acceptance status: DONE (approved alternative / residual risk accepted); literal ALTER DEFAULT PRIVILEGES for supabase_admin remains BLOCKED by platform and was not performed. Keep future extensions outside public and repeat owner/default ACL checks after schema changes. This acceptance does not close other P0-01 follow-up items or authorize production changes or PR merge.


### Follow-up item 5: ETL and read-only role necessity review (2026-12-11)
Live metadata audit: both roles LOGIN/BYPASSRLS, inherit pg_read_all_data and pg_monitor, ETL additionally REPLICATION and supabase_privileged_role. Each has effective SELECT on all 50 public and 4 analytics tables; no INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER/MAINTAIN; EXECUTE on 25/29 application functions, none SECURITY DEFINER. No anon/authenticated/service_role membership in either role or pg_read_all_data. No active sessions for either, no replication slots, only empty supabase_realtime publication. pg_stat_statements reset 2026-12-10 00:12:50 UTC: ETL zero tracked calls; read-only 9 statements/100 calls, heuristic classification 59 catalog/monitoring, 40 session/transaction, 1 unclassified, no application table name matches. Statistics are bounded and cannot prove non-use. No raw SQL text or customer data exported. Supabase documents ETL role as platform replication role with read-all and BYPASSRLS: https://supabase.com/docs/guides/database/postgres/roles. postgres has ADMIN OPTION on pg_read_all_data and pg_monitor, but no membership in the two platform roles; actual ability to revoke platform-managed membership not tested. Prior collector role probe and dashboard code review establish no direct application dependency. Recommendation: preserve platform roles pending provider confirmation of supported restriction, do not revoke inherited memberships or disable login blindly. Read-only has observed activity; ETL has no observed active replication. Residual risk: both can read all application tables bypassing RLS; function execution may have effects beyond direct table ACL. Review completed, disposition requires owner acceptance or provider-supported restriction and compatibility testing. No production changes.


### Owner acceptance — P0-01 follow-up item 5 (2026-12-11)
The project owner explicitly approved retaining supabase_etl_admin and supabase_read_only_user with their existing platform privileges and accepted the documented residual risk (read-all access and BYPASSRLS). Item 5 status: DONE (necessity review and approved disposition, not privilege reduction). Do not use these roles for application integrations, disclose their credentials, or enable external ETL without separate approval. Review role activity and replication slots periodically and after integration changes; seek provider confirmation before modifying managed privileges. Limited statistics cannot establish absence of all dependencies. No production changes, no PR merge authorized by this acceptance. Other P0-01 items remain open.


### Follow-up item 6 — dependency recheck (2026-12-11)
P0-01 source requires P0-04 and P0-11 preparation before production migrations; P0-01 was applied earlier, so chronological compliance cannot be restored retroactively. P0-04 now has draft PR #17 (p0-04-access-diagnostics), identity diagnostic 48845438908 PASS, P0-01 ACL and math tests PASS at 92c0d965a37f13dde55d0218c7bf00a0644620dc, isolated P0-04 run 48852055072 FAIL at schema/grants load (incorrect src_12 table name); SQL role and Python steps skipped. Corrected both references to src_12_amocrm_12_spravochnik_voronki_i_etapov in P0-04 draft commit d31cb731106f6d7591e6a837b2c077c7d2f907c0; new run 48859006815 queued at check. P0-04 remains partial; full baseline and compatibility tests required. P0-11 exact specification and evidence not available in accessible project/library files or identified PRs. Do not invent criteria. Item 6 remains BLOCKED pending P0-04/P0-11 acceptance and explicit disposition of rollout sequence deviation. No production changes or merges.
