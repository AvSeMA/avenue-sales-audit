"""Inclusive start-date handling for amoCRM source records."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
from typing import Any


def start_timestamp(value: str, *, tz_name: str = "Europe/Samara") -> int:
    """Return local midnight on an ISO date as a Unix timestamp."""
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Дата начала должна быть в формате YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise ValueError("Дата начала должна быть в формате YYYY-MM-DD")
    return int(datetime.combine(parsed, time.min, ZoneInfo(tz_name)).timestamp())


def created_timestamp(raw: dict[str, Any]) -> int | None:
    value = raw.get("created_at")
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            return int(text)
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    return None


def created_on_or_after(raw: dict[str, Any], cutoff: int) -> bool:
    """Fail closed when a date-scoped source record has no valid created_at."""
    timestamp = created_timestamp(raw)
    return timestamp is not None and timestamp >= cutoff


# P0-06: approved independent business scopes.
CONTACT_BASE_START = "2022-12-01"
ANALYTICS_START = "2026-11-01"
CONTACT_BASE_FIELDS = frozenset({1, 2, 5, 8, 14})
HISTORICAL_BUSINESS_RESOURCES = frozenset({
    "events", "leads_notes", "contacts_notes", "talks", "contact_chats",
})
HISTORICAL_EVENT_ENTITIES = frozenset({"lead", "contact"})


def in_reporting_period(raw: dict[str, Any], start: int, end: int) -> bool:
    """Only reporting events inside the half-open interval count."""
    if end <= start:
        raise ValueError("Invalid reporting interval")
    timestamp = created_timestamp(raw)
    return timestamp is not None and start <= timestamp < end


def minimal_contact(raw: dict[str, Any]) -> dict[str, Any]:
    """Project the five approved logical fields; do not retain other raw PII."""
    result = {key: raw[key] for key in ("id", "name", "first_name",
              "responsible_user_id", "lead_ids", "leads") if key in raw}
    embedded = raw.get("_embedded")
    if isinstance(embedded, dict) and "leads" in embedded:
        result["_embedded"] = {"leads": embedded["leads"]}
    result["custom_fields_values"] = [
        {"field_code": "PHONE", "values": [
            {"value": value["value"]} for value in (field.get("values") or [])
            if isinstance(value, dict) and "value" in value
        ]}
        for field in (raw.get("custom_fields_values") or [])
        if isinstance(field, dict) and str(field.get("field_code", "")).upper() == "PHONE"
    ]
    return result
