"""Prepare unpublished sales facts from normalized, coverage-verified deals."""
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Sequence

from .sales_dashboard import SalesDeal, SALES_COVERAGE_START, _raw_event_facts, _money
from .calculations import SAMARA


@dataclass(frozen=True)
class FactBatch:
    version: int
    events: tuple[dict[str, Any], ...]
    services: tuple[dict[str, Any], ...]
    coverage: dict[str, Any]


def prepare_facts(deals: Sequence[SalesDeal], *, version: int,
                  history_start: datetime, history_end: datetime,
                  history_verified: bool) -> FactBatch:
    """Pure staging preparation; never writes or publishes production data.

    Service rows use the natural parent key until the database assigns IDs.
    Unknown dimensions and amounts remain null. Cancellation uses
    the approved chronological rule. Coverage evidence must be verified by the caller.
    """
    if (not history_verified or not deals or version <= 0
            or history_start.tzinfo is None or history_end.tzinfo is None
            or history_start > SALES_COVERAGE_START or history_end <= SALES_COVERAGE_START
            or not any(d.events for d in deals)):
        raise ValueError("verified nonempty history and positive staging version required")
    events, services = [], []
    seen = set()
    for deal in sorted(deals, key=lambda d: d.deal_id):
        if deal.pipeline_id != "379278" or deal.is_deleted is True:
            continue
        if not deal.history_complete or deal.is_deleted is None or deal.deal_id in seen:
            raise ValueError("incomplete or duplicate deal input")
        seen.add(deal.deal_id)
        for kind, fact in sorted(_raw_event_facts(deal, cancellation_approved=True).items()):
            if not SALES_COVERAGE_START <= fact.at < history_end:
                continue
            key = dict(data_version=version, deal_id=deal.deal_id, event_type=kind)
            row = dict(key, event_at=fact.at, event_date=fact.at.astimezone(SAMARA).date(),
                       manager_id=fact.responsible_id, current_budget=_money(fact.current_budget),
                       is_inferred_event=fact.is_inferred, source_event_id=fact.source_event_id,
                       data_quality_status="unverified" if fact.responsible_id else "unresolved_manager")
            if kind == "won":
                row["area_m2"] = _money(deal.area_m2_at_first_won)
                lines = deal.services_at_first_won
                if deal.service_snapshot_complete and lines is not None and all(s.service_id for s in lines):
                    unique = {}
                    for line in lines:
                        k = (line.service_id, line.role)
                        amount = _money(line.amount)
                        if k in unique and unique[k] != amount:
                            raise ValueError("ambiguous duplicate service amount")
                        unique[k] = amount
                    primary = [sid for sid, role in unique if role == "primary"]
                    extras = [amount for (sid, role), amount in unique.items() if role == "additional"]
                    row.update(primary_service_id=primary[0] if len(primary)==1 else None,
                               has_additional_services=bool(extras), additional_services_count=len(extras),
                               additional_services_amount=sum(extras) if extras and all(x is not None for x in extras) else None)
                    for (sid, role), amount in sorted(unique.items()):
                        services.append(dict(key, service_id=sid, service_role=role,
                                             quantity=None, service_amount=amount, amount_is_known=amount is not None))
                    if len(primary) != 1:
                        row["data_quality_status"] = "unresolved_services"
                else:
                    row["data_quality_status"] = "unresolved_services"
            events.append(row)
    if not events:
        raise ValueError("no eligible facts")
    return FactBatch(version, tuple(events), tuple(services), {
        "history_start": history_start, "history_end": history_end,
        "event_count": len(events), "service_count": len(services),
        "unresolved_event_count": sum(e["data_quality_status"] != "unverified" for e in events),
        "cancelled_status": "methodology_approved", "published": False,
    })
