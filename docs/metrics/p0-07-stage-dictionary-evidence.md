# P0-07 — stage dictionary evidence (2026-12-12)

Source: read-only aggregate of public.source_records, section 12, record_kind
pipeline_statuses, raw_payload.pipeline_id = 379278. Ten distinct stages, one
row per stage. No source customer identifiers included.

Candidate mapping for the already specified business stages:

| Event | CRM stage ID | Exact CRM name |
|---|---|---|
| booked | 13028574 | Назначена Уборка |
| completed | 68906790 | Уборка состоялась |
| won | 142 | Успешно реализовано |
| lost | 143 | Закрыто и не реализовано |

The booking correspondence is a proposed interpretation of "Записаны на
уборку", not new business approval. Confirm this exact correspondence against
the accepted metric registry before publication. Do not equate loss with
cancellation. No cancellation stage is present in the dictionary; the two
cancellation metrics remain unavailable.

Other stage IDs (not Sales attainment events): 24767275, 78368174, 13002513,
73213398, 84721466, 13028685. Creation is derived from the source created_at,
not from any guessed status.

Actual source field audit: 1269/1269 current pipeline source deal JSON rows
contain an explicit boolean deletion state, numeric budget, numeric creation
time and numeric manager identifier. This is field-presence evidence, not
proof of historical completeness or event-time attribution.

No production metric mapping or publication was modified.
