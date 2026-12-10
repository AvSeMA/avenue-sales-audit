from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

SAMARA = ZoneInfo("Europe/Samara")

# Summari v22 fields collected directly from Summari. The keys are the
# source_field_number values in field_registry; the values are its logical
# physical-column slots. storage.py resolves those slots to actual column
# names, so database column naming remains registry-driven.
_SECTION_26_FIELD_MAP: dict[str, dict[str, str]] = {
    "1": {"value": "call_id"},
    "2": {"value": "note_id"},
    "3": {"value": "entity_id"},
    "4": {"display_name": "entity_type", "reference_id": "entity_type_code"},
    "5": {"date": "call_at_date", "timestamp": "call_at"},
    "6": {"value": "duration_sec"},
    "7": {"display_name": "audio_url"},
    "8": {"display_name": "call_summary"},
    "9": {"display_name": "transcript_text"},
    "10": {"display_name": "source_url"},
    "11": {"value": "raw_payload"},
}


def map_summari_call_to_fields(call: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Map one normalized Summari call to section 26 logical field slots.

    Nullable source attributes are retained as ``None`` for the storage layer
    to handle according to the registry. The unique Summari call ID and the
    captured source payload are required for a usable source record.
    """
    call_id = call.get("call_id")
    if call_id is None or not str(call_id).strip():
        raise ValueError("Summari call_id is required for mapping")
    if not isinstance(call.get("raw_payload"), Mapping):
        raise ValueError("Summari raw_payload must be a mapping of captured source fields")

    call_at = call.get("call_at")
    if isinstance(call_at, datetime):
        call_at = call_at.replace(tzinfo=SAMARA) if call_at.tzinfo is None else call_at.astimezone(SAMARA)
        call_at_date = None
    elif isinstance(call_at, date):
        call_at_date = call_at
        call_at = None
    else:
        call_at_date = None
    normalized_call = {**call, "call_at": call_at, "call_at_date": call_at_date}

    return {
        field_number: {
            slot: normalized_call.get(source_key)
            for slot, source_key in slot_map.items()
        }
        for field_number, slot_map in _SECTION_26_FIELD_MAP.items()
    }
