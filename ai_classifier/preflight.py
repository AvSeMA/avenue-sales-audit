"""Read-only aggregate readiness check for the production call-classifier feed."""

from __future__ import annotations

import json
import os
import sys
from datetime import date


QUERY = """
WITH selected AS (
    SELECT sr26.record_id, s26.f_001_call_id AS call_id,
           s26.f_002_note_id AS note_id, s26.f_005_call_at_at AS call_at
    FROM public.source_records sr26
    JOIN public.src_26_summari_1_poluchaem_neposredstvenno_iz_sum s26
      ON s26.record_id = sr26.record_id AND s26.section_id = 26
    WHERE sr26.section_id = 26
      AND sr26.record_kind = 'summari_processed_call'
      AND sr26.is_deleted IS NOT TRUE
      AND (%s::date IS NULL OR (s26.f_005_call_at_at AT TIME ZONE 'Europe/Samara')::date >= %s::date)
      AND (%s::date IS NULL OR (s26.f_005_call_at_at AT TIME ZONE 'Europe/Samara')::date <= %s::date)
), linked AS (
    SELECT x.record_id, x.note_id, x.call_id,
           sr27.record_id AS crm_record_id,
           sr28.record_id AS pbx_record_id,
           sr29.record_id AS rules_record_id
    FROM selected x
    LEFT JOIN public.source_records sr27
      ON sr27.section_id = 27 AND sr27.external_record_id = x.note_id
     AND sr27.is_deleted IS NOT TRUE
    LEFT JOIN public.src_27_summari_2_poluchaem_iz_amocrm s27
      ON s27.record_id = sr27.record_id AND s27.section_id = 27
    LEFT JOIN public.source_records sr28
      ON sr28.section_id = 28 AND sr28.external_record_id = s27.f_016_pbx_uuid
     AND sr28.is_deleted IS NOT TRUE
    LEFT JOIN public.src_28_summari_3_poluchaem_iz_onlinepbx s28
      ON s28.record_id = sr28.record_id AND s28.section_id = 28
    LEFT JOIN public.source_records sr29
      ON sr29.section_id = 29 AND sr29.external_record_id = x.call_id
     AND sr29.is_deleted IS NOT TRUE
    LEFT JOIN public.src_29_summari_4_rasschityvaem_avtomaticheski_bez s29
      ON s29.record_id = sr29.record_id AND s29.section_id = 29
), registry AS (
    SELECT count(*) AS result_fields,
           count(*) FILTER (WHERE verification_status = 'verified'
                              AND implementation_status = 'implemented') AS ready_fields
    FROM public.field_registry
    WHERE section_id = 30
)
SELECT (SELECT count(*) FROM selected) AS summari_calls,
       (SELECT count(*) FROM selected WHERE note_id IS NOT NULL) AS calls_with_note_id,
       (SELECT count(DISTINCT record_id) FROM linked WHERE crm_record_id IS NOT NULL) AS calls_with_crm_map,
       (SELECT count(DISTINCT record_id) FROM linked WHERE pbx_record_id IS NOT NULL) AS calls_with_pbx_map,
       (SELECT count(DISTINCT record_id) FROM linked WHERE rules_record_id IS NOT NULL) AS calls_with_rules_map,
       (SELECT count(DISTINCT record_id) FROM linked
          WHERE crm_record_id IS NOT NULL AND pbx_record_id IS NOT NULL
            AND rules_record_id IS NOT NULL) AS calls_with_complete_maps,
       registry.result_fields AS section30_fields,
       registry.ready_fields AS section30_ready_fields
FROM registry
"""


def run() -> int:
    from .source_adapter import SupabaseSourceAdapter

    start = date.fromisoformat(os.environ["PREFLIGHT_FROM_DATE"]) if os.getenv("PREFLIGHT_FROM_DATE") else None
    end = date.fromisoformat(os.environ["PREFLIGHT_TO_DATE"]) if os.getenv("PREFLIGHT_TO_DATE") else None
    if start and end and end < start:
        raise ValueError("PREFLIGHT_TO_DATE must not precede PREFLIGHT_FROM_DATE")
    adapter = SupabaseSourceAdapter(os.getenv("DATABASE_URL", ""))
    try:
        cursor = adapter.conn.execute(QUERY, (start, start, end, end))
        row = cursor.fetchone()
        names = [column.name for column in cursor.description]
        report = dict(zip(names, row))
    finally:
        adapter.close()

    print(json.dumps({"period_from": start.isoformat() if start else None,
                      "period_to": end.isoformat() if end else None,
                      "timezone": "Europe/Samara", "read_only": True,
                      "metrics": report}, ensure_ascii=False))
    complete = (
        report["summari_calls"] > 0
        and report["calls_with_complete_maps"] == report["summari_calls"]
        and report["section30_fields"] > 0
        and report["section30_fields"] == report["section30_ready_fields"]
    )
    return 0 if complete else 2


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except Exception as error:
        # Do not emit connection strings or query parameters into CI logs.
        print(f"Preflight failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(2)
