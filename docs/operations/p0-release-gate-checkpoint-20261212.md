# P0 release gate checkpoint — 2026-12-12 07:24 UTC

Evidence from production aggregate SQL and CI, not a release approval.

- Production Collect run 24 / Actions 48941134706 remains running. At 07:24 UTC: 102/256 current event batches, 8715 seen, 8830 saved, 11642 stored deal A2 events. Existing 32466 history versions retain the baseline digest.
- P0-05 chained recovery: commit ca193f1766b2d7a718db5a913dd02f434cac5d9a, test commit 52f134dcfa2273edc88d59f365b97abdbce64c92; run 48946726121 passed 65 tests. This is branch code, not the code running in run 24.
- P0-09 separate candidate registry: commit 01348cb85089f717bd60e3536124b0dfb169faf7. Run 48946487746: 5 Python reference/registry tests, 37/37 SQL reference comparisons (including 2 intentionally unavailable cancellation metrics), 4 HTTP E2E tests, all successful. The registry is pending approval; the existing 38 unrelated metric_definitions rows were not changed.
- Executable necessary production gates: database/audit/p0_release_necessary_gates.sql, commit 060ad455c83e1e0b0e617c6f4a0c0cb5f16a7dde. Actual query returned 2/7 pass (table RLS/ACL and five non-elevated roles). Remaining five necessary checks are blocked (active collection, no successful full/backfill modes, no deployed protected projection views, no atomic publication manifest, no confirmed active owner).
- No production migration, main merge, entitlement grant or publication performed in this pass.

Release remains blocked: wait for current external collection run to end before another write workflow or projection migration; reconcile full historical scope against independent CRM evidence (current pipeline reconciliation alone does not establish January coverage or deleted/moved-out deals); verify Backfill; resolve legacy parent links and chat channel; confirm metric methodology including cancellations, text extras and inferred stages; obtain explicit owner assignment and protected retained backup destination/key; then run the remaining publication and authenticated production acceptance tests.

No acceptance item is marked complete solely on the basis of synthetic tests or a partial collection.
