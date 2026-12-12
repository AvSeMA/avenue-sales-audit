# P1-02 — PARTIAL, release BLOCKED

Base main: f677415ea808062a017a390def3da21a308e92a6. P0-08 PR #19 and P1-01 PR #30 are open, not merged. Production read-only metadata: analytics facts/mart/state tables exist and have RLS; dirty_deals absent; published_version=0 and blocked_missing_history. No isolated staging project visible. No production writes, deployments or new credentials.

## Candidate only

- SQL queue: revision increment, bounded SKIP LOCKED lease, owner fencing, conditional acknowledgement, retry, source identity capture function. No active triggers or role grants until ETL policy and source ordering are verified.
- Python: pure incremental planner; independent full rebuild; injected storage/build/aggregation. Rebuild union of old and new dates, retaining unchanged facts. No changes to existing 37-metric rules.
- The concrete P0-08 transactional store, versioned services, normalized source reader and actual mart aggregation are NOT implemented. Do not enable a worker on the current publication schema. Source dictionary changes require explicit invalidation/full rebuild; role and cascade semantics remain unverified.

## Evidence

Local isolated candidate Python 3.13: python -m compileall -q math_layer (0); python -m unittest discover -s math_layer/tests -v (0, six synthetic tests); git diff --cached --check (0). Synthetic one-deal change: 1 vs 1,000 builder calls, not elapsed time or database performance; planner still scans existing facts. No full repository clone (DNS failure, git ls-remote exit 128); no psql, postgres, Supabase CLI. Existing repository test suite not locally run; CI not assumed green. Next.js untouched.

## Release gate and rollback

After P0-08, P1-01 and P0-04/P0-11 acceptance: rebase; implement transaction-backed store with consistent read snapshot, facts/services and affected mart dates written under a new candidate version, CAS from the expected published version, lease checks and revision-conditional ack in the same commit; retain old version; verify all 37 metrics and coverage. Verify identity joins, source changes and trigger installation in isolated staging with explicit least-privilege ETL/worker roles; run real two-session concurrency, failure, migration-from-baseline, RLS tests and EXPLAIN. Seed from a full rebuild without missing writes; measure batch performance. Obtain owner approval before any production change. Rollback: stop worker and disable capture only under controlled cutover; retain dirty queue, revert published pointer through accepted P0-08 mechanism and replay or full rebuild before resuming; never delete source/history. No merge or deploy authorized.
