from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

SAMARA = ZoneInfo("Europe/Samara")

# Summari v22, section 26: only the 11 fields collected from Summari.
# Each slot is the logical key from field_registry.physical_columns.
# storage.py resolves logical slots to actual database column names.
_FIELD_SLOTS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("1", (("value", "call_id"),)),
    ("2", (("value", "note_id"),)),
    ("3", (("value", "entity_id"),)),
    ("4", (("display_name", "entity_type"), ("reference_id", "entity_type_code"))),
    ("5", (("date", "call_at_date"), ("timestamp", "call_at"))),
    ("6", (("value", "duration_sec"),)),
    ("7", (("display_name", "audio_url"),)),
    ("8", (("display_name", "call_summary"),)),
    ("9", (("display_name", "transcript_text"),)),
    ("10", (("display_name", "source_url"),)),
    ("11", (("value", "raw_payload"),)),
)


def _normalize_call_at(value: Any) -> tuple[date | None, datetime | None]:
    """Return mutually exclusive date/timestamp slots in the reporting zone."""
    if value is None:
        return None, None
    if isinstance(value, datetime):
        localized = value.replace(tzinfo=SAMARA) if value.tzinfo is None else value.astimezone(SAMARA)
        return None, localized
    if type(value) is date:
        return value, None
    raise TypeError("Summari call_at must be datetime, date, or None")


def _normalize_duration(value: Any) -> int | None:
    if value is None:
        return None
    # bool is an int subclass, but is not a valid duration.
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("Summari duration_sec must be an integer or None")
    if value < 0:
        raise ValueError("Summari duration_sec cannot be negative")
    return value


def map_summari_call_to_fields(call: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Project one parsed Summari call into registry slots for fields 1–11.

    This is a source mapper only: it does not enrich from amoCRM or onlinePBX
    and does not calculate analytical or AI-audit fields. Nullable source
    values remain None; storage resolves the slots using field_registry.
    """
    if not isinstance(call, Mapping):
        raise TypeError("Summari call must be a mapping")

    call_id = call.get("call_id")
    if call_id is None or not str(call_id).strip():
        raise ValueError("Summari call_id is required for mapping")

    raw_payload = call.get("raw_payload")
    if not isinstance(raw_payload, Mapping):
        raise ValueError("Summari raw_payload must be a mapping of captured source fields")

    call_at_date, call_at_timestamp = _normalize_call_at(call.get("call_at"))
    values = {
        **call,
        "call_id": str(call_id).strip(),
        "call_at_date": call_at_date,
        "call_at": call_at_timestamp,
        "duration_sec": _normalize_duration(call.get("duration_sec")),
        # Return a plain JSON-compatible top-level object to storage.
        "raw_payload": dict(raw_payload),
    }

    return {
        field_number: {slot: values.get(source_key) for slot, source_key in slots}
        for field_number, slots in _FIELD_SLOTS
    }
