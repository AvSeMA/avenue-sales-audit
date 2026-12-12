# P0 acceptance checkpoint — 2026-12-12

Not a production release. No unchecked gate is marked complete.

- P0-05 initial run 48875782183 / database run 23: partial, 23601 seen, 25163 saved. Controlled timeout. Chat endpoint unavailable because integration channel is not linked.
- P0-05 recovery run 48941134706 / database run 24: running at checkpoint. 42/42 prior event checkpoint hashes matched the recovered scope. Exact original upstream scope still requires independent reconciliation. At SQL observation: 797 seen / 808 saved, 3724 deal history events, 0 contact history events. Preexisting 32466 history versions and task digest unchanged.
- P0-07 migration 20261212062552: additional column-level read of record_key for scoped derived deal identities. Actual restricted snapshot and isolated writer tests passed run 48941721249. No published facts written.
- P0-08 isolated SQL test run 48941985279: two versions, CAS, rollback, event/service binding, retained versions and manager-scoped drilldown passed. Candidate SQL not applied to production. 
- P0-09 reference job in run 48942155188: 37/37 contract comparisons, 35 computed and 2 explicitly unavailable (cancellation mapping unapproved). Frontend job running at this checkpoint. Not production metric parity.

Remaining gates: complete and reconcile full/Backfill source collection; link amoCRM channel for business chats; resolve legacy rows without canonical parents without inventing source data; approve cancellation mapping and metric registry; assign approved production owner entitlement; durable protected backup storage and fresh restore acceptance; merged main deployment and authenticated production E2E. Do not publish incomplete history as zero or ready. No main merge or production analytics publication in this checkpoint.
