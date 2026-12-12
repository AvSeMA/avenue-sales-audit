# P0-07 projection acceptance checkpoint

- Current production Collect run 24 / Actions 48941134706 is running. Latest observed: 5970 seen, 6048 saved.
- SQL audit: 8897/8897 stored A2 deal events have exact source identity and numeric source time in raw JSON. This is not a completeness proof against amoCRM.
- The production projection trial returned 55P03; rollback verified: neither projection role nor projection schema exists. Do not retry while active collection holds conflicting locks.
- Old history digest and task digest unchanged (32466 previous versions).
- Four least-privilege read-only projections are staged in database/drafts/p0_07_readonly_sales_projections.sql; A2 is not updated.
- Initial SQL test passed run 48944444132. Latest expanded multiselect/text-service SQL test is run 48945106518; do not mark it passed until its conclusion is verified.
- Python staging regression run 48944931722 passed, including four projection safety tests. Actual-reader job tests the pre-existing restricted typed reader, not the new projection views.
- Additional-service field 2302385 is text, not an enum. Preserve evidence and report unclassified service metrics as incomplete until an approved mapping exists. Direction field 2302381 has multiple enum values; preserve all IDs and reject ambiguous event shapes.
- Remaining release gates: completed Collect/Backfill and independent event reconciliation; isolated and actual projection verification; legacy source identities; approved cancellation and text-service mapping; owner entitlement; protected retained backups; same-version 37 metric comparisons; authenticated production E2E and deployment.

No production publication or main merge was performed.
