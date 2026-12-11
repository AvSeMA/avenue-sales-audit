from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SAMARA = ZoneInfo("Europe/Samara")


def days_until_cleaning(call_at: datetime, cleaning_date: date) -> int:
    call_local_date = call_at.astimezone(SAMARA).date() if call_at.tzinfo else call_at.replace(tzinfo=SAMARA).date()
    return (cleaning_date - call_local_date).days


def history_has_success_in_window(call_at: datetime, success_times: list[datetime]) -> bool:
    """Exact 350*24h interval [t-350d, t); future successes never count."""
    if call_at.tzinfo is None:
        call_at = call_at.replace(tzinfo=SAMARA)
    start = call_at - timedelta(days=350)
    return any(start <= (x if x.tzinfo else x.replace(tzinfo=SAMARA)) < call_at for x in success_times)


def resolve_final_type(primary_purpose: str, direction: str, has_open_deal: bool | None,
                       has_successful_deal_350d: bool | None, history_complete: bool) -> str:
    if primary_purpose != "SALE":
        return primary_purpose
    if direction == "inbound":
        return "SALE"
    if direction != "outbound":
        return "UNKNOWN"
    if has_open_deal is True:
        return "SALE"
    if has_open_deal is False and has_successful_deal_350d is True:
        return "RETURN"
    if history_complete and has_open_deal is False and has_successful_deal_350d is False:
        return "COLD"
    return "UNKNOWN"


def enforce_confirmation_date(call_type: str, days_until_cleaning: int | None, *, organizational_goal_proven: bool = False) -> str:
    """Prevent a model label from overriding the historical CRM date rule."""
    if call_type == "CONFIRM_D2" and days_until_cleaning != 2:
        return "LOGISTICS" if organizational_goal_proven else "UNKNOWN"
    if call_type == "CONFIRM_D1" and days_until_cleaning != 1:
        return "LOGISTICS" if organizational_goal_proven else "UNKNOWN"
    return call_type
