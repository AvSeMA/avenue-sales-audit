# P0-05 pre-collection production baseline

Aggregate-only snapshot; no customer rows or credentials.

```json
{
  "captured_at": "2026-12-11 21:06:07.638351+00",
  "source_records": 24408,
  "a2_parents": 0,
  "deal_events": 0,
  "contact_events": 0,
  "tasks": 2070,
  "tasks_hash": "4a7146cfe0a81b66b90a500017d4e4a1",
  "task_events": 0,
  "versions": 32466,
  "max_version_id": 32636,
  "versions_hash": "833e17e3ec96e914d3e470aec90cba3d",
  "sequence_value": 184662
}
```

Compare existing history through max_version_id and all task rows after collection. A2 starts empty; no previous event row may be overwritten. Test-only writes were rolled back.
