"""Pure, deterministic KPI calculations for the Avenue sales audit.

Inputs are normalized facts. This module deliberately does not infer missing
history, service classifications, employee membership, or CRM event semantics.
It returns NULL-like ``None`` results when the facts cannot support a complete
calculation.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo


SAMARA = ZoneInfo("Europe/Samara")
CALCULATION_VERSION = "math-layer/0.1.0"


@dataclass(frozen=True)
class Period:
    """Half-open period [start, end), with timezone-aware instants."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.start.utcoffset() is None:
            raise ValueError("period start must be timezone-aware")
        if self.end.tzinfo is None or self.end.utcoffset() is None:
            raise ValueError("period end must be timezone-aware")
        if self.start >= self.end:
            raise ValueError("period start must be earlier than period end")

    @classmethod
    def for_samara_dates(cls, start: date, end_inclusive: date) -> "Period":
        """Build a local-calendar period whose end date is included."""
        if end_inclusive < start:
            raise ValueError("end date must not precede start date")
        start_at = datetime.combine(start, time.min, tzinfo=SAMARA)
        end_at = datetime.combine(end_inclusive + timedelta(days=1), time.min, tzinfo=SAMARA)
        return cls(start_at, end_at)

    def contains(self, value: datetime | None) -> bool:
        if value is None:
            return False
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("event timestamp must be timezone-aware")
        instant = value.astimezone(timezone.utc)
        return self.start.astimezone(timezone.utc) <= instant < self.end.astimezone(timezone.utc)


@dataclass(frozen=True)
class CalculationResult:
    value: Any
    status: str = "complete"
    numerator: int | Decimal | None = None
    denominator: int | Decimal | None = None
    details: Mapping[str, Any] = field(default_factory=dict)
    algorithm_version: str = CALCULATION_VERSION


@dataclass(frozen=True)
class StageTransition:
    event_id: str | None
    at: datetime
    to_lost: bool


@dataclass(frozen=True)
class DealLoss:
    deal_id: str
    current_status_lost: bool | None
    current_responsible_id: str | None
    current_reason_id: str | None
    current_reason_name: str | None
    current_budget: Decimal | int | float | str | None
    transitions: Sequence[StageTransition]
    status_history_complete: bool = True


@dataclass(frozen=True)
class LossReasonBucket:
    reason_id: str | None
    reason_name: str
    responsible_id: str | None
    deal_count: int
    deal_share: Decimal
    budget_sum: Decimal
    budget_share: Decimal


@dataclass(frozen=True)
class DealCycle:
    deal_id: str
    created_at: datetime | None
    successful_at: Sequence[datetime]
    history_complete: bool = True


@dataclass(frozen=True)
class CustomerHistory:
    client_id: str
    open_deal_count: int | None
    successful_at: Sequence[datetime]
    history_complete: bool


@dataclass(frozen=True)
class CallFacts:
    open_deal_count: int | None
    successful_at: Sequence[datetime]
    history_complete: bool


@dataclass(frozen=True)
class TaskFact:
    task_id: str
    due_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class ServiceSale:
    deal_id: str
    first_success_at: datetime | None
    history_complete: bool
    # service_id -> (is_additional, is_chemical_cleaning). None means unresolved.
    services: Sequence[tuple[str | None, bool | None, bool | None]]


@dataclass(frozen=True)
class TransferEvent:
    event_id: str | None
    deal_id: str
    at: datetime
    previous_user_id: str | None
    new_user_id: str | None
    system_generated: bool = False


@dataclass(frozen=True)
class MembershipInterval:
    user_id: str
    start: datetime
    end: datetime | None

    def contains(self, at: datetime) -> bool:
        return self.start <= at and (self.end is None or at < self.end)


def _decimal(value: Decimal | int | float | str | None) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid monetary value: {value!r}") from exc
    if not result.is_finite():
        raise ValueError("monetary value must be finite")
    return result


def _first_success(times: Iterable[datetime]) -> datetime | None:
    values = tuple(times)
    for value in values:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("successful-sale timestamps must be timezone-aware")
    return min(values) if values else None


def loss_reason_distribution(
    deals: Iterable[DealLoss], period: Period
) -> CalculationResult:
    """#347: current lost deals, cohorted by latest loss transition in period.

    Groups by the current amoCRM refusal reason and current deal owner. A blank
    reason is reported as ``Причина не указана``; a blank budget is 0 RUB.
    Budget share is 0 when total budget is 0, as explicitly approved.
    """
    unique: dict[str, DealLoss] = {}
    for deal in deals:
        deal_id = str(deal.deal_id)
        existing = unique.get(deal_id)
        if existing is not None and existing != deal:
            raise ValueError(f"conflicting current-state rows for deal {deal_id}")
        unique[deal_id] = deal

    grouped: dict[tuple[str | None, str, str | None], list[Decimal]] = defaultdict(list)
    labels: dict[tuple[str | None, str, str | None], str] = {}
    included = 0
    incomplete_history = 0
    unknown_current_status = 0
    for deal in unique.values():
        if deal.current_status_lost is None:
            unknown_current_status += 1
            continue
        if not deal.current_status_lost:
            continue
        if not deal.status_history_complete:
            incomplete_history += 1
            continue
        latest_loss = max((event.at for event in deal.transitions if event.to_lost), default=None)
        if not period.contains(latest_loss):
            continue
        reason_id = str(deal.current_reason_id) if deal.current_reason_id not in (None, "") else None
        reason_name = (deal.current_reason_name or "").strip() or "Причина не указана"
        responsible_id = str(deal.current_responsible_id) if deal.current_responsible_id not in (None, "") else None
        # CRM's current reason ID is the category key. If the ID is absent,
        # keep separate nonblank current labels instead of merging them.
        label_key = "" if reason_id is not None else reason_name.casefold()
        group_key = (reason_id, label_key, responsible_id)
        grouped[group_key].append(_decimal(deal.current_budget))
        labels.setdefault(group_key, reason_name)
        included += 1

    total_budget = sum((sum(values, Decimal("0")) for values in grouped.values()), Decimal("0"))
    buckets = []
    for (reason_id, label_key, responsible_id), budgets in sorted(
        grouped.items(),
        key=lambda item: (item[0][1] or item[0][0] or "", item[0][0] or "", item[0][2] or ""),
    ):
        reason_name = labels[(reason_id, label_key, responsible_id)]
        budget_sum = sum(budgets, Decimal("0"))
        count = len(budgets)
        buckets.append(
            LossReasonBucket(
                reason_id=reason_id,
                reason_name=reason_name,
                responsible_id=responsible_id,
                deal_count=count,
                deal_share=Decimal(count) / Decimal(included) if included else Decimal("0"),
                budget_sum=budget_sum,
                budget_share=budget_sum / total_budget if total_budget != 0 else Decimal("0"),
            )
        )
    return CalculationResult(
        value=None if incomplete_history or unknown_current_status else tuple(buckets),
        status="incomplete" if incomplete_history or unknown_current_status else ("complete" if included else "no_data"),
        numerator=included,
        denominator=included,
        details={
            "total_budget": total_budget,
            "cohort_deals": included,
            "incomplete_status_histories": incomplete_history,
            "unknown_current_status": unknown_current_status,
        },
    )


def sales_cycle_average(deals: Iterable[DealCycle], period: Period) -> CalculationResult:
    """#325: mean seconds from deal creation to its first success transition."""
    durations: list[Decimal] = []
    incomplete = 0
    seen: set[str] = set()
    for deal in deals:
        if deal.deal_id in seen:
            continue
        seen.add(deal.deal_id)
        if not deal.history_complete:
            incomplete += 1
            continue
        first = _first_success(deal.successful_at)
        if first is None or deal.created_at is None or not period.contains(first):
            continue
        if deal.created_at.tzinfo is None or deal.created_at.utcoffset() is None:
            raise ValueError("deal creation timestamp must be timezone-aware")
        delta = first - deal.created_at
        if delta < timedelta(0):
            raise ValueError(f"success precedes creation for deal {deal.deal_id}")
        durations.append(Decimal(delta.days * 86400 + delta.seconds) + Decimal(delta.microseconds) / Decimal(1_000_000))
    if incomplete:
        return CalculationResult(
            value=None,
            status="incomplete",
            numerator=len(durations),
            denominator=None,
            details={"included_deals": len(durations), "incomplete_histories": incomplete},
        )
    value = sum(durations, Decimal("0")) / Decimal(len(durations)) if durations else None
    return CalculationResult(
        value=value,
        status="complete" if durations else "no_data",
        numerator=len(durations),
        denominator=len(durations),
        details={"included_deals": len(durations), "unit": "seconds"},
    )


def count_first_successes(deals: Iterable[DealCycle], period: Period) -> CalculationResult:
    """#310: count distinct deals by their first transition to success."""
    deal_ids: set[str] = set()
    incomplete = 0
    for deal in deals:
        if not deal.history_complete:
            incomplete += 1
            continue
        first = _first_success(deal.successful_at)
        if first is not None and period.contains(first):
            deal_ids.add(str(deal.deal_id))
    return CalculationResult(
        value=None if incomplete else len(deal_ids),
        status="incomplete" if incomplete else ("complete" if deal_ids else "no_data"),
        numerator=len(deal_ids),
        denominator=None,
        details={"distinct_deals": len(deal_ids), "incomplete_histories": incomplete},
    )


def classify_customer(
    history: CustomerHistory, as_of: datetime, *, inactivity_days: int = 350
) -> str:
    """Return sales-stage, active, churn, or unknown from complete as-of facts."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    if history.open_deal_count is None:
        return "не определено"
    if history.open_deal_count > 0:
        return "этап продажи"
    if not history.history_complete:
        return "не определено"
    cutoff = as_of - timedelta(days=inactivity_days)
    for success in history.successful_at:
        if success.tzinfo is None or success.utcoffset() is None:
            raise ValueError("successful-sale timestamps must be timezone-aware")
    last_success = max((value for value in history.successful_at if value <= as_of), default=None)
    if last_success is not None and last_success >= cutoff:
        return "активный"
    return "отток"


def classify_call(facts: CallFacts, call_at: datetime, *, lookback_days: int = 350) -> str:
    """Classify client state at call time without looking at future outcomes."""
    if call_at.tzinfo is None or call_at.utcoffset() is None:
        raise ValueError("call_at must be timezone-aware")
    if facts.open_deal_count is None:
        return "Не определено"
    if facts.open_deal_count > 0:
        return "Этап продажи"
    if not facts.history_complete:
        return "Не определено"
    lower_bound = call_at - timedelta(days=lookback_days)
    for success in facts.successful_at:
        if success.tzinfo is None or success.utcoffset() is None:
            raise ValueError("successful-sale timestamps must be timezone-aware")
        if lower_bound <= success <= call_at:
            return "Возврат клиента"
    return "Холодный звонок"


def customer_state_counts(
    histories: Iterable[CustomerHistory], as_of: datetime, *, inactivity_days: int = 350
) -> CalculationResult:
    """Count unique clients by agreed as-of state; unknown data blocks totals."""
    states: dict[str, str] = {}
    for history in histories:
        states.setdefault(
            history.client_id,
            classify_customer(history, as_of, inactivity_days=inactivity_days),
        )
    counts = {
        "этап продажи": sum(state == "этап продажи" for state in states.values()),
        "активный": sum(state == "активный" for state in states.values()),
        "отток": sum(state == "отток" for state in states.values()),
        "не определено": sum(state == "не определено" for state in states.values()),
    }
    return CalculationResult(
        value=None if counts["не определено"] else counts,
        status="incomplete" if counts["не определено"] else "complete",
        details={"known_state_counts": counts, "unknown_clients": counts["не определено"]},
    )


def count_returned_clients(
    histories: Iterable[CustomerHistory], period: Period, *, gap_days: int = 350
) -> CalculationResult:
    """#329: unique clients whose first success after a >350-day gap is in period."""
    returned: set[str] = set()
    incomplete: set[str] = set()
    for history in histories:
        if not history.history_complete:
            incomplete.add(history.client_id)
            continue
        dates = sorted(set(history.successful_at))
        if any(value.tzinfo is None or value.utcoffset() is None for value in dates):
            raise ValueError("successful-sale timestamps must be timezone-aware")
        for previous, current in zip(dates, dates[1:]):
            if current - previous > timedelta(days=gap_days) and period.contains(current):
                returned.add(history.client_id)
                break
    if incomplete:
        return CalculationResult(
            value=None,
            status="incomplete",
            details={"known_returned_clients": len(returned), "incomplete_clients": len(incomplete)},
        )
    return CalculationResult(
        value=len(returned),
        numerator=len(returned),
        denominator=None,
        details={"unique_clients": True, "gap_days": gap_days},
    )


def on_time_task_rate(tasks: Iterable[TaskFact], period: Period) -> CalculationResult:
    """#337: on-time completions / all due tasks whose deadlines fall in period."""
    unique: dict[str, TaskFact] = {}
    for task in tasks:
        if task.completed_at is not None and (
            task.completed_at.tzinfo is None or task.completed_at.utcoffset() is None
        ):
            raise ValueError("task completion timestamp must be timezone-aware")
        unique.setdefault(str(task.task_id), task)
    in_scope = [task for task in unique.values() if task.due_at is not None and period.contains(task.due_at)]
    on_time = sum(
        1
        for task in in_scope
        if task.completed_at is not None and task.completed_at <= task.due_at
    )
    denominator = len(in_scope)
    return CalculationResult(
        value=Decimal(on_time) / Decimal(denominator) if denominator else None,
        status="complete" if denominator else "no_data",
        numerator=on_time,
        denominator=denominator,
        details={"excluded_missing_deadline": sum(task.due_at is None for task in unique.values())},
    )


def count_service_sales(
    sales: Iterable[ServiceSale], period: Period
) -> tuple[CalculationResult, CalculationResult]:
    """Return (#348 additional-service deal/type units, #349 chemical-clean deals).

    A service type contributes once per successful deal. Repeated units of the
    same type do not add to #348. A deal contributes once to #349 if any mapped
    service type is explicitly marked as chemical cleaning.
    """
    extra_pairs: set[tuple[str, str]] = set()
    chemical_deals: set[str] = set()
    unresolved_extra: set[str] = set()
    unresolved_chemical: set[str] = set()
    seen_deals: set[str] = set()
    seen_sale_rows: dict[str, ServiceSale] = {}
    for sale in sales:
        if sale.deal_id in seen_deals:
            if seen_sale_rows[sale.deal_id] != sale:
                raise ValueError(f"conflicting successful-sale rows for deal {sale.deal_id}")
            continue
        seen_deals.add(sale.deal_id)
        seen_sale_rows[sale.deal_id] = sale
        if not sale.history_complete:
            unresolved_extra.add(sale.deal_id)
            unresolved_chemical.add(sale.deal_id)
            continue
        if not period.contains(sale.first_success_at):
            continue
        for service_id, is_additional, is_chemical in sale.services:
            if service_id in (None, "") or is_additional is None or is_chemical is None:
                if service_id in (None, ""):
                    unresolved_extra.add(sale.deal_id)
                    unresolved_chemical.add(sale.deal_id)
                    continue
            if is_additional:
                extra_pairs.add((sale.deal_id, service_id))
            if is_additional is None:
                unresolved_extra.add(sale.deal_id)
            if is_chemical:
                chemical_deals.add(sale.deal_id)
            if is_chemical is None:
                unresolved_chemical.add(sale.deal_id)
    extra = CalculationResult(
        value=None if unresolved_extra else len(extra_pairs),
        status="incomplete" if unresolved_extra else ("complete" if extra_pairs else "no_data"),
        numerator=len(extra_pairs),
        denominator=None,
        details={"distinct_deal_service_pairs": len(extra_pairs), "unresolved_deals": len(unresolved_extra)},
    )
    chemical = CalculationResult(
        value=None if unresolved_chemical else len(chemical_deals),
        status="incomplete" if unresolved_chemical else ("complete" if chemical_deals else "no_data"),
        numerator=len(chemical_deals),
        denominator=None,
        details={"distinct_deals": len(chemical_deals), "unresolved_deals": len(unresolved_chemical)},
    )
    return extra, chemical


def _membership_at(user_id: str, at: datetime, membership: Mapping[str, Sequence[MembershipInterval]]) -> bool | None:
    intervals = membership.get(user_id)
    if intervals is None:
        return None
    return any(interval.contains(at) for interval in intervals)


def count_transfers(
    events: Iterable[TransferEvent],
    membership: Mapping[str, Sequence[MembershipInterval]],
    period: Period,
) -> CalculationResult:
    """#350: distinct owner-change events with both users in sales at event time."""
    unique: dict[str, TransferEvent] = {}
    invalid = 0
    for event in events:
        if not period.contains(event.at) or event.system_generated:
            continue
        if event.event_id in (None, ""):
            invalid += 1
            continue
        event_id = str(event.event_id)
        existing = unique.get(event_id)
        if existing is not None and existing != event:
            raise ValueError(f"conflicting owner-change events for event {event_id}")
        unique[event_id] = event
    counted: set[str] = set()
    unresolved = invalid
    for event_id, event in unique.items():
        if event.previous_user_id in (None, "") or event.new_user_id in (None, ""):
            unresolved += 1
            continue
        previous = str(event.previous_user_id)
        new = str(event.new_user_id)
        if previous == new:
            continue
        old_member = _membership_at(previous, event.at, membership)
        new_member = _membership_at(new, event.at, membership)
        if old_member is None or new_member is None:
            unresolved += 1
            continue
        if old_member and new_member:
            counted.add(event_id)
    return CalculationResult(
        value=None if unresolved else len(counted),
        status="incomplete" if unresolved else ("complete" if counted else "no_data"),
        numerator=len(counted),
        denominator=None,
        details={"distinct_events": len(unique), "unresolved_events": unresolved},
    )
