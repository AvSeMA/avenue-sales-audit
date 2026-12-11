"""Read-only adapter from the approved mapped source sections to AI inputs.

Joins are exact on the Summari external_record_id across sections 26–29. The
adapter deliberately refuses fan-out and leaves missing mapped stages visible
as blocked rows; it never falls back to phone/time/name matching.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Mapping


QUERY = """
SELECT
    sr26.record_id AS source_record_id,
    s26.f_001_call_id AS call_id,
    s26.f_005_call_at_at AS summari_call_at,
    s26.f_008_call_summary AS call_summary,
    s26.f_009_transcript_text AS transcript_text,
    s26.f_002_note_id AS note_id,
    sr27.record_id IS NOT NULL AS has_crm_map,
    s27.f_016_pbx_uuid AS mapped_pbx_uuid,
    s27.f_014_contact_id AS contact_id,
    s27.f_017_deal_id AS deal_id,
    s27.f_024_stage_id_at_call AS stage_id_at_call,
    s27.f_025_stage_name_at_call AS stage_name_at_call,
    s27.f_026_cleaning_date_at_call_date AS cleaning_date_at_call,
    sr28.record_id IS NOT NULL AS has_pbx_map,
    s28.f_034_direction AS direction_raw,
    s28.f_037_is_missed AS is_missed,
    s28.f_039_start_at_at AS pbx_call_at,
    s28.f_041_talk_time AS talk_time,
    s28.f_045_manager_id AS manager_id,
    sr29.record_id IS NOT NULL AS has_rule_map,
    s29.f_053_is_live_dialogue AS preliminary_live,
    s29.f_055_has_open_deal AS has_open_deal,
    s29.f_056_open_deals_count AS open_deals_count,
    s29.f_057_has_successful_deal_350d AS has_successful_deal_350d,
    s29.f_059_days_since_last_success AS days_since_last_success,
    s29.f_061_client_history_complete AS client_history_complete_raw,
    s29.f_060_days_until_cleaning AS days_until_cleaning,
    s29.f_062_call_type AS preliminary_type,
    s29.f_065_classification_confidence AS preliminary_confidence,
    s29.f_066_needs_ai_classification AS needs_ai_raw,
    s29.f_067_audit_eligible AS preliminary_audit_eligible
FROM public.source_records sr26
JOIN public.src_26_summari_1_poluchaem_neposredstvenno_iz_sum s26
  ON s26.record_id = sr26.record_id AND s26.section_id = 26
LEFT JOIN public.source_records sr27
  ON sr27.section_id = 27 AND sr27.external_record_id = s26.f_002_note_id
 AND sr27.is_deleted IS NOT TRUE
LEFT JOIN public.src_27_summari_2_poluchaem_iz_amocrm s27
  ON s27.record_id = sr27.record_id AND s27.section_id = 27
LEFT JOIN public.source_records sr28
  ON sr28.section_id = 28 AND sr28.external_record_id = s27.f_016_pbx_uuid
 AND sr28.is_deleted IS NOT TRUE
LEFT JOIN public.src_28_summari_3_poluchaem_iz_onlinepbx s28
  ON s28.record_id = sr28.record_id AND s28.section_id = 28
LEFT JOIN public.source_records sr29
  ON sr29.section_id = 29 AND sr29.external_record_id = s26.f_001_call_id
 AND sr29.is_deleted IS NOT TRUE
LEFT JOIN public.src_29_summari_4_rasschityvaem_avtomaticheski_bez s29
  ON s29.record_id = sr29.record_id AND s29.section_id = 29
WHERE sr26.section_id = 26
  AND sr26.record_kind = 'summari_processed_call'
  AND sr26.is_deleted IS NOT TRUE
  AND (%s::date IS NULL OR (COALESCE(s28.f_039_start_at_at, s26.f_005_call_at_at) AT TIME ZONE 'Europe/Samara')::date >= %s::date)
  AND (%s::date IS NULL OR (COALESCE(s28.f_039_start_at_at, s26.f_005_call_at_at) AT TIME ZONE 'Europe/Samara')::date <= %s::date)
ORDER BY COALESCE(s28.f_039_start_at_at, s26.f_005_call_at_at) NULLS LAST, sr26.external_record_id
"""


def _nullable_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    normalized = str(value).strip().casefold()
    if normalized in {"true", "1", "yes", "да", "истина"}:
        return True
    if normalized in {"false", "0", "no", "нет", "ложь"}:
        return False
    return None


def _direction(value: Any) -> str | None:
    normalized = str(value or "").strip().casefold()
    if normalized in {"inbound", "incoming", "входящий", "входящее", "вход"}:
        return "inbound"
    if normalized in {"outbound", "outgoing", "исходящий", "исходящее", "исходящий звонок", "исходящий вызов"}:
        return "outbound"
    return None


def row_to_call(row: Mapping[str, Any]) -> dict[str, Any]:
    """Convert one exact multi-source join row to the classifier input contract."""
    call_id = row.get("call_id")
    if call_id is None or row.get("source_record_id") is None:
        raise ValueError("mapped call row is missing its Summari source identity")
    call_at = row.get("pbx_call_at")
    return {
        "source_record_id": int(row["source_record_id"]),
        "call_id": str(call_id),
        "is_missed": row.get("is_missed"),
        "call_summary": row.get("call_summary"),
        "transcript_text": row.get("transcript_text"),
        "direction": _direction(row.get("direction_raw")),
        "manager_id": str(row["manager_id"]) if row.get("manager_id") is not None else None,
        "call_at": call_at,
        # A Summari timestamp only keeps an incomplete call visible in a
        # requested date window; it is never substituted for PBX call time.
        "filter_at": call_at or row.get("summari_call_at"),
        "talk_time": row.get("talk_time"),
        "has_open_deal": row.get("has_open_deal"),
        "open_deals_count": row.get("open_deals_count"),
        "has_successful_deal_350d": row.get("has_successful_deal_350d"),
        "days_since_last_success": row.get("days_since_last_success"),
        "client_history_complete": _nullable_bool(row.get("client_history_complete_raw")) is True,
        "cleaning_date_at_call": row.get("cleaning_date_at_call"),
        "days_until_cleaning": row.get("days_until_cleaning"),
        "preliminary_type": row.get("preliminary_type"),
        "preliminary_live": row.get("preliminary_live"),
        "preliminary_confidence": row.get("preliminary_confidence"),
        "needs_ai_classification": _nullable_bool(row.get("needs_ai_raw")),
        "preliminary_audit_eligible": row.get("preliminary_audit_eligible"),
        "source_map_complete": all(row.get(key) is True for key in ("has_crm_map", "has_pbx_map", "has_rule_map")),
    }


def rows_to_calls(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Fail closed if a derived source section fans out for a Summari call."""
    calls = [row_to_call(row) for row in rows]
    ids = [call["call_id"] for call in calls]
    if len(ids) != len(set(ids)):
        raise ValueError("mapped source sections are not one-to-one by Summari external_record_id")
    return calls


class SupabaseSourceAdapter:
    """Fetch only mapped section rows using a PostgreSQL connection."""

    def __init__(self, database_url: str):
        if not database_url.strip():
            raise ValueError("DATABASE_URL is required for the Supabase source adapter")
        import psycopg

        normalized = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
        # Source mapping is inspection-only; enforce that at the session level
        # so an accidental future statement cannot mutate the production DB.
        self.conn = psycopg.connect(
            normalized,
            autocommit=True,
            options="-c default_transaction_read_only=on",
        )

    def close(self) -> None:
        self.conn.close()

    def load(self, *, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
        if date_from and date_to and date_to < date_from:
            raise ValueError("to_date must not precede from_date")
        cursor = self.conn.execute(QUERY, (date_from, date_from, date_to, date_to))
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]
        return rows_to_calls([dict(zip(columns, row)) for row in rows])
