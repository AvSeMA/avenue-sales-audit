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
