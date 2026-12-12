# P0-09 — Sales validation

Status: PARTIAL / release BLOCKED. Base f677415ea808062a017a390def3da21a308e92a6.

Read-only production checks: fact_sales_events=0, fact_sale_services=0, mart_sales_daily=0. public.metric_definitions: 38 rows, 0 non-null formula, 0 approved_at. Registry mapping and owner approval remain unverified. Python METRIC_NAMES contains IDs 1–37; these are dashboard IDs, not proven registry IDs.

Synthetic reference: tests/fixtures/sales/p0_09_reference.json; run `python -m unittest discover -s tests -p test_p0_09_sales_reference.py`. Execution not yet verified. No personal data.

Candidate formulas from Python (not owner approval): 1–15 stage first attainment distinct deals, current budget sum and average over known budgets; 14–15 unavailable pending cancellation mapping. 16–20 primary service grouped count, sum, mean, count share, budget share. 21–23 area sum, mean, comparable budget / positive area. 24–28 add-on deals, distinct deal/service pairs, count by service, verified add-on amount sum, share of classified deals. 29–32 mean budgets with/without add-ons, difference, add-on amount / total budget. 33–36 current minus prior budget, relative budget change, relative mean change, relative count change; 37 budget / covered calendar days. Percentage ratios multiply by 100. All IDs BLOCKED for full acceptance until independent SQL, registry approval and same-version RPC/UI/drill-down parity are established.

Risks: partial budget sums can be exposed with incomplete status; inferred stage timing requires methodology verification. Missing manager attribution and all filters require separate tests. P0-07/P0-08 not demonstrated by current production counts. No production changes or migration. Do not merge for release until dependencies, owner sign-off, local/staging SQL/RLS and Python/Next.js tests pass. Rollback: discard this additive test/documentation branch or revert its commits; no database rollback needed.
