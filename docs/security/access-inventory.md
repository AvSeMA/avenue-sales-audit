# P0-01: production table access inventory (2026-12-11)

**Status: PARTIAL / BLOCKED for rollout.** Read-only production catalog examined; a non-production migration and SQL regression test prepared in PR. No production DDL was executed.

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
- `.github/workflows/collect-amocrm.yml` uses `DATABASE_URL` or `DATABASE_SESSION_POOLER` and `DB_SCHEMA=public`. `radist_collector/storage.py` and `summari_collector/storage.py` use `psycopg` connections. Verify the actual database roles behind these connection strings without exposing values. Other collectors and server routes need end-to-end staging verification.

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
- NOT RUN: local migration replay (no Supabase CLI/local PostgreSQL available here, production DDL prohibited).
- NOT RUN: staging negative SQL/HTTP tests or collector/dashboards smoke tests (no confirmed compatible staging database).
- NOT VERIFIED: current Data API exposed-schemas setting and DB role identities behind workflow secrets.
- Blocker: no complete reproducible production DDL in git, so testing from a clean database is not currently possible without schema restoration/export; must not pretend otherwise.

**Definition of Done remains BLOCKED** until migration tested with staging workloads, all client operations denied, consumers preserved, and owner signs off on rollout.
