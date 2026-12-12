"""Deterministic calculations for the 37 indicators in the Sales dashboard.

The module consumes normalized amoCRM facts. It does not call APIs, infer
service labels with AI, or invent missing amounts. CRM stage IDs must be mapped
to the event types below by the source adapter before calling this module.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

from .calculations import CalculationResult, Period, SAMARA


SALES_COVERAGE_START = datetime(2026, 1, 1, 0, 0, tzinfo=SAMARA)
EVENT_TYPES = ("created", "booked", "completed", "won", "lost", "cancelled")
PROGRESSION_TYPES = ("booked", "completed", "won")
METRIC_NAMES = {
    1: "Количество новых сделок",
    2: "Сумма бюджетов новых сделок",
    3: "Количество записанных уборок",
    4: "Сумма бюджетов записанных уборок",
    5: "Средний чек записанных уборок",
    6: "Количество состоявшихся уборок",
    7: "Сумма бюджетов состоявшихся уборок",
    8: "Средний чек состоявшихся уборок",
    9: "Количество успешно реализованных сделок",
    10: "Сумма бюджетов успешно реализованных сделок",
    11: "Средний чек успешно реализованных сделок",
    12: "Количество проигранных сделок",
    13: "Сумма бюджетов проигранных сделок",
    14: "Количество отменённых уборок",
    15: "Сумма бюджетов отменённых уборок",
    16: "Количество продаж основной услуги по видам",
    17: "Сумма продаж основной услуги по видам",
    18: "Средний чек основной услуги по видам",
    19: "Доля услуги в количестве продаж",
    20: "Доля услуги в сумме продаж",
    21: "Общая площадь проданных уборок",
    22: "Средняя площадь проданной уборки",
    23: "Средняя стоимость квадратного метра",
    24: "Количество сделок с дополнительными услугами",
    25: "Количество проданных дополнительных услуг",
    26: "Количество продаж каждой дополнительной услуги",
    27: "Сумма продаж дополнительных услуг",
    28: "Доля сделок с дополнительными услугами",
    29: "Средний чек сделок с дополнительными услугами",
    30: "Средний чек сделок без дополнительных услуг",
    31: "Разница средних чеков с допуслугами и без них",
    32: "Доля дополнительных услуг в сумме продаж",
    33: "Изменение суммы продаж к предыдущему периоду",
    34: "Изменение суммы продаж к предыдущему периоду, %",
    35: "Изменение среднего чека, %",
    36: "Изменение количества продаж, %",
    37: "Среднедневной объём продаж",
}


@dataclass(frozen=True)
class SalesStageEvent:
    """One normalized CRM stage attainment, with owner at that moment."""

    event_type: str
    at: datetime
    responsible_id: str | None
    source_event_id: str | None = None

    def __post_init__(self) -> None:
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported sales event type: {self.event_type!r}")
        _aware(self.at, "sales event timestamp")


@dataclass(frozen=True)
class SalesService:
    """A service captured as valid at the first successful-sale event.

    ``amount`` is the verified monetary amount for this service line, not a
    value inferred by subtracting other CRM fields from the deal budget.
    """

    service_id: str | None
    role: str  # "primary" or "additional"
    amount: Decimal | int | float | str | None = None
    line_id: str | None = None

    def __post_init__(self) -> None:
        if self.role not in {"primary", "additional"}:
            raise ValueError("service role must be 'primary' or 'additional'")


@dataclass(frozen=True)
class SalesDeal:
    deal_id: str
    pipeline_id: str
    created_at: datetime
    created_responsible_id: str | None
    current_budget: Decimal | int | float | str | None
    events: Sequence[SalesStageEvent] = ()
    history_complete: bool = True
    is_deleted: bool | None = False
    services_at_first_won: Sequence[SalesService] | None = None
    service_snapshot_complete: bool = False
    area_m2_at_first_won: Decimal | int | float | str | None = None

    def __post_init__(self) -> None:
        if not str(self.deal_id):
            raise ValueError("deal_id is required")
        _aware(self.created_at, "deal creation timestamp")


@dataclass(frozen=True)
class SalesEventFact:
    deal_id: str
    event_type: str
    at: datetime
    responsible_id: str | None
    is_inferred: bool
    source_event_id: str | None
    current_budget: Decimal | int | float | str | None


@dataclass(frozen=True)
class SalesDashboardResult:
    metrics: Mapping[int, CalculationResult]
    event_facts: tuple[SalesEventFact, ...]
    primary_service_breakdown: Mapping[str, Mapping[str, Any]]
    additional_service_breakdown: Mapping[str, Mapping[str, Any]]
    trend: tuple[Mapping[str, Any], ...]
    trend_grain: str
    coverage_start: datetime


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


def _money(value: Decimal | int | float | str | None) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid monetary/decimal value: {value!r}") from exc
    if not result.is_finite():
        raise ValueError("monetary/decimal values must be finite")
    return result


def _first_event(deal: SalesDeal, event_type: str) -> SalesStageEvent | None:
    candidates = (event for event in deal.events if event.event_type == event_type)
    return min(candidates, key=lambda event: (event.at, event.source_event_id or ""), default=None)


def _approved_cancellation(deal: SalesDeal) -> SalesStageEvent | None:
    """First loss after actual booking, before actual completion or success.

    Rescheduling is not a loss. Inferred stages cannot prove a cancellation.
    Same-second conflicting transitions are unresolved, not ordered by IDs.
    """
    if not deal.history_complete:
        return None
    relevant = [e for e in deal.events if e.event_type in {"booked","completed","won","lost"}]
    by_time = defaultdict(list)
    for event in relevant:
        by_time[event.at].append(event)
    booked = finished = False
    for at, events in sorted(by_time.items()):
        kinds = {e.event_type for e in events}
        if "lost" in kinds:
            if not finished and (("booked" in kinds and not booked) or
                    (booked and kinds & {"completed","won"})):
                raise ValueError("ambiguous cancellation stage order")
            if booked and not finished:
                losses = [e for e in events if e.event_type=="lost"]
                if len({(e.responsible_id,e.source_event_id) for e in losses})!=1:
                    raise ValueError("ambiguous cancellation loss")
                loss = losses[0]
                return SalesStageEvent("cancelled",at,loss.responsible_id,loss.source_event_id)
        booked = booked or "booked" in kinds
        finished = finished or bool(kinds & {"completed","won"})
    return None


def _raw_event_facts(deal: SalesDeal, *, cancellation_approved: bool = False) -> dict[str, SalesEventFact]:
    """Pick the first-ever event of each type, then derive prior sale stages.

    If ``completed`` or ``won`` is reached without an earlier ``booked`` or
    ``completed`` event, required preceding sales stages are calculated on the
    same timestamp and owner as the event proving the later attainment.
    Lost/cancelled outcomes do not imply that a cleaning was booked/completed.
    """
    first: dict[str, SalesEventFact] = {
        "created": SalesEventFact(
            str(deal.deal_id), "created", deal.created_at,
            _id(deal.created_responsible_id), False, None, deal.current_budget,
        )
    }
    for kind in EVENT_TYPES[1:]:
        event = (_approved_cancellation(deal) if cancellation_approved else None) if kind == "cancelled" else _first_event(deal, kind)
        if event is not None:
            first[kind] = SalesEventFact(
                str(deal.deal_id), kind, event.at, _id(event.responsible_id),
                False, event.source_event_id, deal.current_budget,
            )
    for later_index, later_kind in enumerate(PROGRESSION_TYPES):
        later = first.get(later_kind)
        if later is None:
            continue
        for earlier_kind in PROGRESSION_TYPES[:later_index]:
            earlier = first.get(earlier_kind)
            if earlier is None:
                first[earlier_kind] = SalesEventFact(
                    str(deal.deal_id), earlier_kind, later.at,
                    later.responsible_id, True, later.source_event_id,
                    deal.current_budget,
                )
    return first


def _id(value: str | None) -> str | None:
    return str(value) if value not in (None, "") else None


def _period_days(period: Period) -> int:
    start = period.start.astimezone(SAMARA).date()
    # Period.end is exclusive; subtract a microsecond to get its final local date.
    end_date = (period.end.astimezone(SAMARA) - timedelta(microseconds=1)).date()
    return (end_date - start).days + 1


def _clip_period(period: Period) -> Period | None:
    start = max(period.start.astimezone(timezone.utc), SALES_COVERAGE_START.astimezone(timezone.utc))
    end = period.end.astimezone(timezone.utc)
    if start >= end:
        return None
    return Period(start, end)


def _result(value: Any, status: str, *, numerator: Any = None, denominator: Any = None,
            details: Mapping[str, Any] | None = None) -> CalculationResult:
    return CalculationResult(value, status, numerator, denominator, details or {})


def _select_events(
    deals: Sequence[SalesDeal], period: Period, pipeline_id: str,
    cancelled_mapping_confirmed: bool,
) -> tuple[dict[str, list[SalesEventFact]], set[str]]:
    clipped = _clip_period(period)
    selected: dict[str, list[SalesEventFact]] = {kind: [] for kind in EVENT_TYPES}
    incomplete_history: set[str] = set()
    if clipped is None:
        return selected, incomplete_history
    for deal in deals:
        if str(deal.pipeline_id) != str(pipeline_id) or deal.is_deleted is True:
            continue
        if deal.is_deleted is None:
            incomplete_history.add(str(deal.deal_id))
        first = _raw_event_facts(deal, cancellation_approved=cancelled_mapping_confirmed)
        # A partial history can hide a first attainment in the selected window.
        # A deal created after the period cannot affect its stage metrics.
        if not deal.history_complete and deal.created_at < clipped.end:
            incomplete_history.add(str(deal.deal_id))
        for kind, fact in first.items():
            if kind == "cancelled" and not cancelled_mapping_confirmed:
                continue
            if clipped.contains(fact.at):
                selected[kind].append(fact)
    return selected, incomplete_history


def _event_count_and_budget(
    facts: Sequence[SalesEventFact], incomplete_deals: set[str], *,
    history_sensitive: bool = True,
) -> tuple[CalculationResult, CalculationResult, CalculationResult]:
    ids = {fact.deal_id for fact in facts}
    budgets = {fact.deal_id: _money(fact.current_budget) for fact in facts}
    missing = {deal_id for deal_id, amount in budgets.items() if amount is None}
    known_sum = sum((amount for amount in budgets.values() if amount is not None), Decimal("0"))
    history_incomplete = bool(incomplete_deals) if history_sensitive else False
    budget_incomplete = bool(missing)
    count_status = "incomplete" if history_incomplete else ("complete" if ids else "no_data")
    amount_status = "incomplete" if history_incomplete or budget_incomplete else ("complete" if ids else "no_data")
    count = _result(None if history_incomplete else len(ids), count_status, numerator=len(ids), denominator=None,
                    details={"incomplete_history_deals": len(incomplete_deals)})
    budget = _result(None if history_incomplete else known_sum, amount_status,
                     numerator=known_sum, denominator=len(budgets) - len(missing),
                     details={"known_budget_sum": known_sum, "known_budget_count": len(budgets)-len(missing),
                              "missing_budget_count": len(missing)})
    average_denominator = len(budgets) - len(missing)
    average = _result(
        known_sum / Decimal(average_denominator) if average_denominator and not history_incomplete else None,
        "incomplete" if history_incomplete or budget_incomplete else ("complete" if average_denominator else "no_data"),
        numerator=known_sum, denominator=average_denominator,
        details={"missing_budget_count": len(missing)},
    )
    return count, budget, average


def _service_snapshot(deal: SalesDeal) -> tuple[SalesService, ...] | None:
    if not deal.service_snapshot_complete or deal.services_at_first_won is None:
        return None
    # Deduplicate exact source rows. Distinct additional service types are the
    # approved unit for count metrics; unverified physical quantities are not inferred.
    unique: dict[tuple[str, str, str], SalesService] = {}
    for index, service in enumerate(deal.services_at_first_won):
        sid = _id(service.service_id) or "__unknown__"
        line_id = str(service.line_id) if service.line_id not in (None, "") else f"{service.role}:{sid}"
        key = (service.role, sid, line_id)
        existing = unique.get(key)
        if existing is not None and existing != service:
            raise ValueError(f"conflicting duplicate service line for deal {deal.deal_id}")
        unique[key] = service
    return tuple(unique.values())


def _service_key(services: Sequence[SalesService]) -> str:
    primaries = sorted({_id(service.service_id) for service in services if service.role == "primary" and _id(service.service_id)})
    return primaries[0] if len(primaries) == 1 else "Услуга не указана"


def _percentage(numerator: Decimal | int, denominator: Decimal | int) -> Decimal | None:
    if denominator == 0:
        return None
    return Decimal(numerator) / Decimal(denominator) * Decimal("100")


def _change(current: Decimal | int | None, previous: Decimal | int | None, percent: bool) -> CalculationResult:
    if current is None or previous is None:
        return _result(None, "incomplete", details={"reason": "period result unavailable"})
    delta = Decimal(current) - Decimal(previous)
    if not percent:
        return _result(delta, "complete", numerator=delta)
    if previous == 0:
        return _result(None, "no_data", details={"reason": "previous period is zero"})
    return _result(delta / Decimal(previous) * Decimal("100"), "complete", numerator=delta, denominator=previous)


def _bucket_start(value: datetime, grain: str) -> date:
    local = value.astimezone(SAMARA).date()
    if grain == "day":
        return local
    if grain == "week":
        return local - timedelta(days=local.weekday())
    return date(local.year, local.month, 1)


def _grain(period: Period) -> str:
    effective_period = _clip_period(period)
    days = _period_days(effective_period) if effective_period is not None else 0
    if days <= 31:
        return "day"
    if days <= 180:
        return "week"
    return "month"


def compute_sales_dashboard(
    deals: Iterable[SalesDeal],
    period: Period,
    *,
    pipeline_id: str = "379278",
    cancelled_mapping_confirmed: bool = False,
) -> SalesDashboardResult:
    """Compute all 37 dashboard metrics from normalized deal/event facts.

    Data before 2026-01-01 Samara time is excluded. Metrics with incomplete
    history or missing budgets return NULL with an ``incomplete`` status.
    Cancellation metrics remain ``unavailable`` until their CRM source is
    explicitly verified. The immediately preceding equal-duration period is
    used for comparisons; comparisons crossing the coverage boundary are NULL.
    """
    if period.end.astimezone(timezone.utc) <= SALES_COVERAGE_START.astimezone(timezone.utc):
        unavailable = {
            metric_id: _result(None, "unavailable", details={"reason": "requested period is before 2026-01-01 Europe/Samara"})
            for metric_id in range(1, 38)
        }
        unavailable[14] = _result(None, "unavailable", details={"reason": "cancellation source is unverified"})
        unavailable[15] = _result(None, "unavailable", details={"reason": "cancellation source is unverified"})
        return SalesDashboardResult(unavailable, (), {}, {}, (), _grain(period), SALES_COVERAGE_START)
    unique_deals: dict[str, SalesDeal] = {}
    for deal in deals:
        deal_id = str(deal.deal_id)
        if str(deal.pipeline_id) != str(pipeline_id) or deal.is_deleted is True:
            continue
        existing = unique_deals.get(deal_id)
        if existing is not None and existing != deal:
            raise ValueError(f"conflicting normalized deal rows for deal {deal_id}")
        unique_deals[deal_id] = deal
    source_deals = list(unique_deals.values())
    selected, incomplete_deals = _select_events(source_deals, period, pipeline_id, cancelled_mapping_confirmed)
    metrics: dict[int, CalculationResult] = {}
    metric_ids = {"created": (1, 2, None), "booked": (3, 4, 5), "completed": (6, 7, 8),
                  "won": (9, 10, 11), "lost": (12, 13, None), "cancelled": (14, 15, None)}
    for kind, (count_id, budget_id, average_id) in metric_ids.items():
        if kind == "cancelled" and not cancelled_mapping_confirmed:
            metrics[count_id] = _result(None, "unavailable", details={"reason": "CRM cancellation mapping is unverified"})
            metrics[budget_id] = _result(None, "unavailable", details={"reason": "CRM cancellation mapping is unverified"})
            continue
        count, budget, average = _event_count_and_budget(
            selected[kind], incomplete_deals, history_sensitive=kind != "created"
        )
        metrics[count_id] = count
        metrics[budget_id] = budget
        if average_id is not None:
            metrics[average_id] = average

    won_ids = {fact.deal_id for fact in selected["won"]}
    deal_by_id = {str(deal.deal_id): deal for deal in source_deals}
    won_budget_by_id = {fact.deal_id: _money(fact.current_budget) for fact in selected["won"]}
    won_facts_by_id = {fact.deal_id: fact for fact in selected["won"]}

    primary_counts: dict[str, int] = defaultdict(int)
    primary_budgets: dict[str, Decimal] = defaultdict(Decimal)
    primary_known_budget_counts: dict[str, int] = defaultdict(int)
    service_unknown_deals: set[str] = set()
    area_sum = Decimal("0")
    area_known = 0
    comparable_area = Decimal("0")
    comparable_budget = Decimal("0")
    comparable_missing_budget = False
    extra_pairs: set[tuple[str, str]] = set()
    extra_counts: dict[str, int] = defaultdict(int)
    extra_amounts: dict[str, Decimal] = defaultdict(Decimal)
    extra_amount_incomplete = False
    extra_composition_unknown: set[str] = set()
    known_service_composition_deals: set[str] = set()
    extra_deal_ids: set[str] = set()
    extra_budget_sum = Decimal("0")
    extra_budget_known = 0
    no_extra_budget_sum = Decimal("0")
    no_extra_budget_known = 0

    for deal_id in won_ids:
        deal = deal_by_id[deal_id]
        services = _service_snapshot(deal)
        category = _service_key(services or ())
        primary_counts[category] += 1
        amount = won_budget_by_id[deal_id]
        if amount is not None:
            primary_budgets[category] += amount
            primary_known_budget_counts[category] += 1
        area = _money(deal.area_m2_at_first_won)
        if area is not None:
            area_sum += area
            area_known += 1
            if area > 0:
                if amount is not None:
                    comparable_area += area
                    comparable_budget += amount
                else:
                    comparable_missing_budget = True
        if services is None:
            service_unknown_deals.add(deal_id)
            extra_composition_unknown.add(deal_id)
        else:
            known_service_composition_deals.add(deal_id)
            primary_lines = [service for service in services if service.role == "primary"]
            if not any(_id(line.service_id) for line in primary_lines):
                service_unknown_deals.add(deal_id)
            add_lines = [line for line in services if line.role == "additional"]
            # Unknown service IDs or missing service role cannot be hidden as no add-on.
            if any(not _id(line.service_id) for line in add_lines):
                extra_composition_unknown.add(deal_id)
            distinct_adds = {_id(line.service_id) for line in add_lines if _id(line.service_id)}
            for service_id in distinct_adds:
                extra_pairs.add((deal_id, service_id))
                extra_counts[service_id] += 1
            if distinct_adds:
                extra_deal_ids.add(deal_id)
                if amount is not None:
                    extra_budget_sum += amount
                    extra_budget_known += 1
            elif deal_id not in extra_composition_unknown and amount is not None:
                no_extra_budget_sum += amount
                no_extra_budget_known += 1
            for service_id in distinct_adds:
                rows = [line for line in add_lines if _id(line.service_id) == service_id]
                row_amounts = [_money(row.amount) for row in rows]
                if not rows or any(value is None for value in row_amounts):
                    extra_amount_incomplete = True
                else:
                    extra_amounts[service_id] += sum((value for value in row_amounts if value is not None), Decimal("0"))

    all_won_budget = sum((value for value in won_budget_by_id.values() if value is not None), Decimal("0"))
    service_data_incomplete = bool(extra_composition_unknown)
    budget_data_incomplete = any(value is None for value in won_budget_by_id.values())
    history_data_incomplete = bool(incomplete_deals)
    primary_total = sum(primary_counts.values())
    primary_budget_total = all_won_budget

    for category in set(primary_counts) | {"Услуга не указана"}:
        count = primary_counts.get(category, 0)
        sum_budget = primary_budgets.get(category, Decimal("0"))
        known_n = primary_known_budget_counts.get(category, 0)
        metrics.setdefault(16, _result({}, "complete"))
        metrics.setdefault(17, _result({}, "complete"))
        metrics.setdefault(18, _result({}, "complete"))
        metrics.setdefault(19, _result({}, "complete"))
        metrics.setdefault(20, _result({}, "complete"))
        metrics[16].value[category] = _result(
            count, "incomplete" if history_data_incomplete else "complete", numerator=count,
            details={"partial_history_deals": len(incomplete_deals)},
        )
        metrics[17].value[category] = _result(None if history_data_incomplete else sum_budget,
                                               "incomplete" if history_data_incomplete or budget_data_incomplete else "complete",
                                               numerator=sum_budget, denominator=known_n)
        metrics[18].value[category] = _result(
            sum_budget / Decimal(known_n) if known_n and not history_data_incomplete else None,
            "incomplete" if history_data_incomplete or (budget_data_incomplete and known_n) else ("complete" if known_n else "no_data"),
            numerator=sum_budget, denominator=known_n,
        )
        metrics[19].value[category] = _result(
            _percentage(count, primary_total) if primary_total else None,
            "complete" if primary_total else "no_data", numerator=count, denominator=primary_total,
        )
        metrics[20].value[category] = _result(
            _percentage(sum_budget, primary_budget_total) if primary_budget_total else None,
            "incomplete" if budget_data_incomplete or history_data_incomplete else ("complete" if primary_budget_total else "no_data"),
            numerator=sum_budget, denominator=primary_budget_total,
        )
    for metric_id, status in (
        (16, "incomplete" if history_data_incomplete else ("complete" if won_ids else "no_data")),
        (17, "incomplete" if history_data_incomplete or budget_data_incomplete else ("complete" if won_ids else "no_data")),
        (18, "incomplete" if history_data_incomplete or budget_data_incomplete else ("complete" if won_ids else "no_data")),
        (19, "incomplete" if history_data_incomplete else ("complete" if won_ids else "no_data")),
        (20, "incomplete" if history_data_incomplete or budget_data_incomplete else ("complete" if won_ids else "no_data")),
    ):
        current = metrics[metric_id]
        metrics[metric_id] = _result(current.value, status, numerator=current.numerator,
                                     denominator=current.denominator, details=current.details)
    metrics[16].details.update({"unit": "unique deals", "unknown_service_deals": len(service_unknown_deals)})
    metrics[17].details.update({"basis": "current amoCRM budget", "unknown_service_included": True})
    metrics[18].details.update({"basis": "current budget / deals with known budget"})
    metrics[19].details.update({"denominator": "all successful deals in the period"})
    metrics[20].details.update({"denominator": "all successful-deal current budgets"})
    metrics[21] = _result(area_sum,
                           "incomplete" if history_data_incomplete or area_known < len(won_ids) else ("complete" if area_known else "no_data"),
                           numerator=area_sum, denominator=area_known,
                           details={"known_area_deals": area_known, "unknown_service_deals": len(service_unknown_deals)})
    metrics[22] = _result(area_sum / Decimal(area_known) if area_known else None,
                           "incomplete" if history_data_incomplete or area_known < len(won_ids) else ("complete" if area_known else "no_data"),
                           numerator=area_sum, denominator=area_known)
    metrics[23] = _result(
        comparable_budget / comparable_area if comparable_area > 0 and not history_data_incomplete else None,
        "incomplete" if history_data_incomplete or comparable_missing_budget or area_known < len(won_ids) else ("complete" if comparable_area > 0 else "no_data"),
        numerator=comparable_budget, denominator=comparable_area,
        details={"only_positive_area_and_known_budget": True},
    )

    service_base_complete = not extra_composition_unknown and not history_data_incomplete
    all_won_count = len(won_ids)
    classified_service_deals = known_service_composition_deals - extra_composition_unknown
    classified_service_count = len(classified_service_deals)
    metrics[24] = _result(None if not service_base_complete else len(extra_deal_ids),
                           "incomplete" if not service_base_complete else ("complete" if all_won_count else "no_data"),
                           numerator=len(extra_deal_ids), denominator=all_won_count,
                           details={"unknown_composition_deals": len(extra_composition_unknown)})
    metrics[25] = _result(len(extra_pairs),
                           "incomplete" if not service_base_complete else ("complete" if extra_pairs else "no_data"),
                           numerator=len(extra_pairs), details={"unit": "distinct deal-service pairs; not physical units"})
    metrics[26] = _result({service_id: _result(count, "incomplete" if not service_base_complete else "complete", numerator=count)
                           for service_id, count in sorted(extra_counts.items())},
                          "incomplete" if not service_base_complete else ("complete" if extra_pairs else "no_data"),
                          details={"unknown_composition_deals": len(extra_composition_unknown)})
    addon_amount_known = not extra_amount_incomplete and service_base_complete
    addon_amount_total = sum(extra_amounts.values(), Decimal("0"))
    metrics[27] = _result(addon_amount_total if addon_amount_known else None,
                           "complete" if addon_amount_known else "unavailable",
                           numerator=addon_amount_total if addon_amount_known else None,
                           details={"reason": None if addon_amount_known else "verified add-on amounts are incomplete"})
    known_addon_deals = extra_deal_ids & classified_service_deals
    addon_share = _percentage(len(known_addon_deals), classified_service_count) if classified_service_count else None
    metrics[28] = _result(addon_share,
                           "incomplete" if not service_base_complete else ("complete" if classified_service_count else "no_data"),
                           numerator=len(known_addon_deals), denominator=classified_service_count)
    metrics[29] = _result(extra_budget_sum / Decimal(extra_budget_known) if extra_budget_known else None,
                           "incomplete" if not service_base_complete or budget_data_incomplete else ("complete" if extra_budget_known else "no_data"),
                           numerator=extra_budget_sum, denominator=extra_budget_known)
    metrics[30] = _result(no_extra_budget_sum / Decimal(no_extra_budget_known) if no_extra_budget_known else None,
                           "incomplete" if not service_base_complete or budget_data_incomplete else ("complete" if no_extra_budget_known else "no_data"),
                           numerator=no_extra_budget_sum, denominator=no_extra_budget_known)
    avg_with = metrics[29].value
    avg_without = metrics[30].value
    metrics[31] = _result(Decimal(avg_with) - Decimal(avg_without) if avg_with is not None and avg_without is not None else None,
                           "incomplete" if avg_with is not None and avg_without is not None and (metrics[29].status == "incomplete" or metrics[30].status == "incomplete") else ("complete" if avg_with is not None and avg_without is not None else "incomplete"),
                           details={"formula": "average with extras minus average without extras"})
    addon_share_amount = _percentage(addon_amount_total, all_won_budget) if all_won_budget else None
    metrics[32] = _result(addon_share_amount if addon_amount_known and not history_data_incomplete and all_won_budget else None,
                           "incomplete" if addon_amount_known and (budget_data_incomplete or history_data_incomplete) else ("complete" if addon_amount_known and all_won_budget else "unavailable"),
                           numerator=addon_amount_total if addon_amount_known else None,
                           denominator=all_won_budget if not budget_data_incomplete else None)

    # Period comparisons use the immediately preceding equal-duration period.
    duration = period.end.astimezone(timezone.utc) - period.start.astimezone(timezone.utc)
    previous_period = Period(period.start - duration, period.start)
    current_won = _event_count_and_budget(selected["won"], incomplete_deals)
    prev_selected, prev_incomplete = _select_events(source_deals, previous_period, pipeline_id, cancelled_mapping_confirmed)
    if previous_period.start < SALES_COVERAGE_START:
        prev_budget = prev_average = prev_count = None
        previous_status = "unavailable"
    else:
        prev_count_result, prev_budget_result, prev_average_result = _event_count_and_budget(prev_selected["won"], prev_incomplete)
        previous_status = prev_count_result.status
        prev_count, prev_budget, prev_average = prev_count_result.value, prev_budget_result.value, prev_average_result.value
    current_count, current_budget, current_average = current_won[0].value, current_won[1].value, current_won[2].value
    if previous_status == "unavailable":
        metrics[33] = _result(None, "unavailable", details={"reason": "previous period crosses data coverage start"})
        metrics[34] = _result(None, "unavailable", details={"reason": "previous period crosses data coverage start"})
        metrics[35] = _result(None, "unavailable", details={"reason": "previous period crosses data coverage start"})
        metrics[36] = _result(None, "unavailable", details={"reason": "previous period crosses data coverage start"})
    else:
        comparison_pairs = (
            (33, current_budget, prev_budget, False, current_won[1].status, prev_budget_result.status),
            (34, current_budget, prev_budget, True, current_won[1].status, prev_budget_result.status),
            (35, current_average, prev_average, True, current_won[2].status, prev_average_result.status),
            (36, current_count, prev_count, True, current_won[0].status, prev_count_result.status),
        )
        for metric_id, current_value, previous_value, percent, current_status, prior_status in comparison_pairs:
            calculated = _change(current_value, previous_value, percent)
            if calculated.value is not None and (current_status == "incomplete" or prior_status == "incomplete"):
                calculated = _result(calculated.value, "incomplete", numerator=calculated.numerator,
                                     denominator=calculated.denominator,
                                     details={**calculated.details, "reason": "one or both periods have incomplete inputs"})
            metrics[metric_id] = calculated
    effective_period = _clip_period(period)
    days = _period_days(effective_period) if effective_period is not None else 0
    metrics[37] = _result(current_budget / Decimal(days) if current_budget is not None and days else None,
                           current_won[1].status if current_budget is not None else "incomplete",
                           numerator=current_budget, denominator=days,
                           details={"calendar_days_samara": days})

    primary_rows = {}
    for service_id in sorted(set(primary_counts) | {"Услуга не указана"}):
        count = primary_counts.get(service_id, 0)
        known_amount_count = primary_known_budget_counts.get(service_id, 0)
        amount = primary_budgets.get(service_id, Decimal("0"))
        primary_rows[service_id] = {
            "deal_count": count,
            "budget_sum": amount if not history_data_incomplete else None,
            "average_budget": amount / Decimal(known_amount_count) if known_amount_count and not history_data_incomplete else None,
            "count_share_pct": _percentage(count, primary_total) if primary_total else None,
            "budget_share_pct": _percentage(amount, primary_budget_total) if primary_budget_total else None,
            "budget_status": "incomplete" if budget_data_incomplete or history_data_incomplete else "complete",
        }
    additional_rows = {
        service_id: {
            "deal_count": count,
            "amount_sum": extra_amounts[service_id] if addon_amount_known else None,
        }
        for service_id, count in sorted(extra_counts.items())
    }

    grain = _grain(period)
    trend_buckets: dict[tuple[str, date], dict[str, Any]] = {}
    trend_sources: list[tuple[str, Sequence[SalesEventFact], bool]] = [
        ("current", selected["won"], True),
        ("previous", prev_selected["won"], previous_status != "unavailable"),
    ]
    for series_name, facts, series_available in trend_sources:
        if not series_available:
            continue
        for fact in facts:
            bucket_date = _bucket_start(fact.at, grain)
            key = (series_name, bucket_date)
            bucket = trend_buckets.setdefault(
                key,
                {"series": series_name, "date": bucket_date, "deal_count": 0,
                 "budget_sum": Decimal("0"), "known_budget_count": 0, "status": "complete"},
            )
            bucket["deal_count"] += 1
            amount = _money(fact.current_budget)
            if amount is not None:
                bucket["budget_sum"] += amount
                bucket["known_budget_count"] += 1
            else:
                bucket["status"] = "incomplete"
    trend = tuple(trend_buckets[key] for key in sorted(trend_buckets))
    all_facts = tuple(sorted((fact for group in selected.values() for fact in group), key=lambda fact: (fact.at, fact.deal_id, fact.event_type)))
    if period.start.astimezone(timezone.utc) < SALES_COVERAGE_START.astimezone(timezone.utc):
        # The requested period partly precedes the source-history boundary.
        # Keep the covered portion visible, but never label it fully complete.
        for metric_id, current in tuple(metrics.items()):
            if isinstance(current.value, dict):
                nested = {
                    key: (_result(value.value, "incomplete", numerator=value.numerator,
                                  denominator=value.denominator,
                                  details={**value.details, "coverage_start": SALES_COVERAGE_START.isoformat()})
                          if isinstance(value, CalculationResult) and value.status in {"complete", "no_data"} else value)
                    for key, value in current.value.items()
                }
                value = nested
            else:
                value = current.value
            status = "incomplete" if current.status in {"complete", "no_data"} else current.status
            metrics[metric_id] = _result(
                value, status, numerator=current.numerator,
                denominator=current.denominator,
                details={**current.details, "coverage_start": SALES_COVERAGE_START.isoformat()},
            )
    return SalesDashboardResult(metrics, all_facts, primary_rows, additional_rows, trend, grain, SALES_COVERAGE_START)


def compute_sales_dashboard_from_supabase(period: Period, **adapter_options: Any) -> SalesDashboardResult:
    """Load approved amoCRM sources from Supabase, then run the pure calculator.

    The adapter is imported lazily so ``compute_sales_dashboard`` remains a
    dependency-free, deterministic function for offline calculations.
    """
    from .sales_data_adapter import compute_sales_dashboard_from_supabase as load_and_compute

    return load_and_compute(period, **adapter_options)

