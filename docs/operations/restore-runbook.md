# P0-11 — Backup and restore runbook

Status: BLOCKED — actual backup restore not performed. Production ref yhiigmcaejbkeqprzyvi, eu-west-1, PostgreSQL 17.12. Organization Avenue, Free. Only main database branch exists. Backup inventory, PITR and retention unavailable through current connector. Owner must verify in dashboard Database > Backups and record UTC recovery point, retention and backup type. Never use restore against production.

## Owners and targets
Owner approves isolated environment, costs, PII handling and targets. DBA executes backup/restore; security reviewer validates Auth/RLS; application owner validates collectors and dashboard. Proposed (not approved) RPO 24h, RTO 4h. Record incident/drill start, selected recovery point, restore start/end, verification completion in UTC. RPO = simulated incident time minus recovered point; RTO = verification completion minus incident/drill start.

## Procedure
1. Confirm P0-04 baseline, source commit, PostgreSQL version, extensions, migration history, schema and roles. Record exact counts and catalog manifest from same consistent snapshot as logical backup (or recovery-point evidence for managed backup).
2. Owner approves a separate restricted project or private local PostgreSQL/Supabase environment. Confirm distinct host/ref, no production credentials in target, no outbound network to collectors, webhooks, AI, SMTP, cron or other integrations. No public preview. Encrypt backup and restrict access; never put data or credentials in Git, logs or CI artifacts.
3. For managed backup use provider-supported restore-to-new-project only, if available. Otherwise use supported Supabase CLI logical export of roles, schema and data; check installed CLI help first and verify snapshot consistency. Include Auth data and custom roles/policies, separately inventory Storage objects and configuration, extensions, secrets and integration settings. Do not assume database dump contains Storage bytes. If consistency or completeness cannot be proven, stop.
4. Restore only to approved isolated target, using fail-on-error tools; capture sanitized command names, exit codes, durations. Restore roles/schema/data in supported order, reconcile sequences, extensions and constraints. Keep all external jobs disabled.
5. Compare exact counts for every public/analytics table, auth.users and storage.objects against recovery-point manifest; compare registry, typed/raw identities, constraints, indexes, triggers, sequences, grants, RLS policies and publication state. Run role-specific positive/negative SQL and HTTP tests with synthetic test identities, no service-role bypass. Verify application read paths and drill-down; empty/incomplete publication must not imply zero sales. Verify Storage object content if present and Auth configuration without sending messages.
6. Record RPO/RTO, discrepancies, tests and exit codes. Any mismatch or missing evidence blocks acceptance. Obtain DBA/security/application owner sign-off.
7. Keep production unchanged. Rehearse routing only with isolated clients. On failure disconnect target and preserve encrypted evidence; do not overwrite production. Actual incident cutover requires separate owner approval, write freeze, delta reconciliation and rollback routing plan. Dispose of drill data under approved retention policy.

## Observed production baseline (2026-12-11, not a backup manifest)
Exact counts: field_registry 821; field_sections 36; source_records 24408; source_record_versions 32466; fact_sales_events 0; fact_sale_services 0; mart_sales_daily 0; auth.users 1; storage.objects 0. No PII exported. Counts are not proof of backup contents.

## Release gate
BLOCKED: backup date/retention/PITR, isolated restore, measured RPO/RTO, recovery-point counts, role tests, P0-04 completion. No production migration or deployment authorized by this document. No schema changes required for this documentation PR.
