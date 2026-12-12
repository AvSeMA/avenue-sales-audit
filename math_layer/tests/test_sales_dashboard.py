from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from math_layer import Period
from math_layer.sales_dashboard import (
    SALES_COVERAGE_START,
    SalesDeal,
    SalesService,
    SalesStageEvent,
    compute_sales_dashboard,
)


UTC = timezone.utc


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def period(start: str, end: str) -> Period:
    return Period.for_samara_dates(date.fromisoformat(start), date.fromisoformat(end))


def deal(
    deal_id: str,
    *,
    created: str = "2026-01-02T10:00:00Z",
    budget: str | None = "1000",
    events: tuple[SalesStageEvent, ...] = (),
    services: tuple[SalesService, ...] | None = None,
    services_complete: bool = True,
    area: str | None = "50",
    history_complete: bool = True,
) -> SalesDeal:
    return SalesDeal(
        deal_id=deal_id,
        pipeline_id="379278",
        created_at=dt(created),
        created_responsible_id="mgr-at-created",
        current_budget=budget,
        events=events,
        history_complete=history_complete,
        services_at_first_won=services,
        service_snapshot_complete=services_complete,
        area_m2_at_first_won=area,
    )


class SalesDashboardTests(unittest.TestCase):
    def test_all_37_metric_ids_are_returned_and_events_before_cutoff_are_excluded(self) -> None:
        d = deal(
            "d1",
            created="2025-12-31T20:00:00Z",  # 2026-01-01 in Samara
            events=(SalesStageEvent("won", dt("2025-12-31T20:30:00Z"), "owner-1"),),
            services=(SalesService("main", "primary"),),
        )
        result = compute_sales_dashboard([d], period("2026-01-01", "2026-01-31"))
        self.assertEqual(set(result.metrics), set(range(1, 38)))
        self.assertEqual(result.metrics[9].value, 1)
        self.assertEqual(result.metrics[3].value, 1)  # inferred booked
        self.assertEqual(result.metrics[6].value, 1)  # inferred completed
        self.assertTrue(all(fact.is_inferred for fact in result.event_facts if fact.event_type in {"booked", "completed"}))
        self.assertEqual(result.metrics[14].status, "unavailable")
        self.assertEqual(result.coverage_start, SALES_COVERAGE_START)

    def test_first_success_only_even_if_a_later_reopen_success_is_in_period(self) -> None:
        d = deal("d1", created="2025-01-01T10:00:00Z", events=(
            SalesStageEvent("won", dt("2025-12-01T10:00:00Z"), "old-owner"),
            SalesStageEvent("won", dt("2026-02-01T10:00:00Z"), "new-owner"),
        ))
        result = compute_sales_dashboard([d], period("2026-02-01", "2026-02-28"))
        self.assertEqual(result.metrics[9].value, 0)

    def test_budget_is_current_and_missing_budget_is_not_zero(self) -> None:
        deals = [
            deal("known", budget="2700", events=(SalesStageEvent("won", dt("2026-02-02T10:00:00Z"), "m1"),), services=(SalesService("main", "primary"),)),
            deal("missing", budget=None, events=(SalesStageEvent("won", dt("2026-02-03T10:00:00Z"), "m2"),), services=(SalesService("main", "primary"),)),
        ]
        result = compute_sales_dashboard(deals, period("2026-02-01", "2026-02-28"))
        self.assertEqual(result.metrics[10].value, Decimal("2700"))
        self.assertEqual(result.metrics[10].status, "incomplete")
        self.assertEqual(result.metrics[11].value, Decimal("2700"))
        self.assertEqual(result.metrics[11].denominator, 1)
        self.assertEqual(result.metrics[11].status, "incomplete")

    def test_unknown_manager_is_preserved_and_service_unknown_is_a_bucket(self) -> None:
        d = deal("d1", events=(SalesStageEvent("won", dt("2026-02-02T10:00:00Z"), None),), services=())
        result = compute_sales_dashboard([d], period("2026-02-01", "2026-02-28"))
        won = next(f for f in result.event_facts if f.event_type == "won")
        self.assertIsNone(won.responsible_id)
        self.assertEqual(result.primary_service_breakdown["Услуга не указана"]["deal_count"], 1)

    def test_cancellation_requires_confirmed_source_mapping(self) -> None:
        d = deal("d1", events=(SalesStageEvent("booked", dt("2026-02-01T10:00:00Z"), "m0"), SalesStageEvent("lost", dt("2026-02-02T10:00:00Z"), "m1")))
        selected_period = period("2026-02-01", "2026-02-28")
        hidden = compute_sales_dashboard([d], selected_period)
        confirmed = compute_sales_dashboard([d], selected_period, cancelled_mapping_confirmed=True)
        self.assertEqual(hidden.metrics[14].status, "unavailable")
        self.assertEqual(confirmed.metrics[14].value, 1)

    def test_addon_amount_is_unavailable_without_verified_line_amount(self) -> None:
        d = deal(
            "d1",
            events=(SalesStageEvent("won", dt("2026-02-02T10:00:00Z"), "m1"),),
            services=(SalesService("main", "primary"), SalesService("extra", "additional")),
        )
        result = compute_sales_dashboard([d], period("2026-02-01", "2026-02-28"))
        self.assertEqual(result.metrics[25].value, 1)
        self.assertEqual(result.metrics[27].status, "unavailable")
        self.assertEqual(result.metrics[32].status, "unavailable")

    def test_sales_service_and_area_metrics_use_event_time_snapshot(self) -> None:
        deals = [
            deal("a", budget="2000", events=(SalesStageEvent("won", dt("2026-02-02T10:00:00Z"), "m1"),), services=(SalesService("deep", "primary"),), area="100"),
            deal("b", budget="1000", events=(SalesStageEvent("won", dt("2026-02-03T10:00:00Z"), "m2"),), services=(SalesService("regular", "primary"),), area="50"),
        ]
        result = compute_sales_dashboard(deals, period("2026-02-01", "2026-02-28"))
        self.assertEqual(result.metrics[21].value, Decimal("150"))
        self.assertEqual(result.metrics[22].value, Decimal("75"))
        self.assertEqual(result.metrics[23].value, Decimal("20"))
        self.assertEqual(result.metrics[16].value["deep"].value, 1)
        self.assertEqual(result.metrics[19].value["deep"].value, Decimal("50"))

    def test_previous_period_and_auto_trend_grain(self) -> None:
        d1 = deal("d1", events=(SalesStageEvent("won", dt("2026-06-02T10:00:00Z"), "m1"),), services=(SalesService("main", "primary"),))
        d2 = deal("d2", events=(SalesStageEvent("won", dt("2026-05-10T10:00:00Z"), "m2"),), services=(SalesService("main", "primary"),))
        result = compute_sales_dashboard([d1, d2], period("2026-06-01", "2026-06-30"))
        self.assertEqual(result.trend_grain, "day")
        self.assertEqual(result.metrics[37].value, Decimal("1000") / Decimal("30"))
        self.assertEqual(result.metrics[33].value, Decimal("0"))
        self.assertEqual({row["series"] for row in result.trend}, {"current", "previous"})

    def test_pre_cutoff_comparison_is_not_fabricated(self) -> None:
        d = deal("d1", events=(SalesStageEvent("won", dt("2026-01-02T10:00:00Z"), "m1"),), services=(SalesService("main", "primary"),))
        result = compute_sales_dashboard([d], period("2026-01-01", "2026-01-10"))
        self.assertEqual(result.metrics[33].status, "unavailable")

    def test_pre_coverage_period_is_unavailable_not_a_zero_sales_result(self) -> None:
        result = compute_sales_dashboard([], period("2025-12-01", "2025-12-31"))
        self.assertEqual(result.metrics[9].status, "unavailable")
        self.assertIsNone(result.metrics[9].value)

    def test_period_crossing_coverage_uses_only_covered_days_and_marks_partial(self) -> None:
        d = deal("d1", events=(SalesStageEvent("won", dt("2026-01-02T10:00:00Z"), "m1"),), services=(SalesService("main", "primary"),))
        result = compute_sales_dashboard([d], period("2025-12-30", "2026-01-10"))
        self.assertEqual(result.metrics[9].status, "incomplete")
        self.assertEqual(result.metrics[37].denominator, 10)

    def test_chart_grain_switches_to_week_and_month(self) -> None:
        self.assertEqual(compute_sales_dashboard([], period("2026-01-01", "2026-02-01")).trend_grain, "week")
        self.assertEqual(compute_sales_dashboard([], period("2026-01-01", "2026-07-01")).trend_grain, "month")


if __name__ == "__main__":
    unittest.main()
