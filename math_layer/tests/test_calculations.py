from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from math_layer import (
    CallFacts,
    CustomerHistory,
    DealCycle,
    DealLoss,
    MembershipInterval,
    Period,
    ServiceSale,
    StageTransition,
    TaskFact,
    TransferEvent,
    classify_customer,
    count_returned_clients,
    classify_call,
    count_service_sales,
    count_transfers,
    loss_reason_distribution,
    on_time_task_rate,
    sales_cycle_average,
    build_snapshot,
    input_fingerprint,
)


UTC = timezone.utc


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class PeriodTests(unittest.TestCase):
    def test_samara_date_period_is_local_and_end_date_inclusive(self) -> None:
        period = Period.for_samara_dates(date(2026, 11, 1), date(2026, 11, 1))
        self.assertTrue(period.contains(dt("2026-10-31T20:00:00Z")))
        self.assertFalse(period.contains(dt("2026-11-01T20:00:00Z")))

    def test_period_rejects_naive_timestamps(self) -> None:
        with self.assertRaises(ValueError):
            Period(datetime(2026, 1, 1), datetime(2026, 1, 2))

    def test_snapshot_is_versioned_and_fingerprints_canonical_mapping(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        facts_a = {"deal": {"budget": Decimal("1.20"), "id": "d1"}}
        facts_b = {"deal": {"id": "d1", "budget": Decimal("1.20")}}
        self.assertEqual(input_fingerprint(facts_a), input_fingerprint(facts_b))
        snapshot = build_snapshot(period=period, as_of=dt("2026-12-01T00:00:00Z"), input_facts=facts_a, metrics={})
        self.assertEqual(len(snapshot.input_fingerprint), 64)
        self.assertIn("algorithm_version", snapshot.to_payload())


class LossReasonTests(unittest.TestCase):
    def test_currently_lost_latest_loss_current_reason_and_budget_are_used(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        deal = DealLoss(
            deal_id="1",
            current_status_lost=True,
            current_responsible_id="manager-current",
            current_reason_id="reason-current",
            current_reason_name="Текущая причина",
            current_budget="250.00",
            transitions=(
                # First lost transition is outside the period.
                StageTransition("e1", dt("2026-10-20T00:00:00Z"), True),
                StageTransition("e2", dt("2026-11-20T00:00:00Z"), True),
            ),
        )
        not_currently_lost = DealLoss("2", False, None, None, None, 100, (deal.transitions[1],))
        result = loss_reason_distribution([deal, deal, not_currently_lost], period)
        self.assertEqual(len(result.value), 1)
        bucket = result.value[0]
        self.assertEqual(bucket.reason_name, "Текущая причина")
        self.assertEqual(bucket.responsible_id, "manager-current")
        self.assertEqual(bucket.deal_count, 1)
        self.assertEqual(bucket.budget_sum, Decimal("250.00"))
        self.assertEqual(bucket.deal_share, Decimal("1"))
        self.assertEqual(bucket.budget_share, Decimal("1"))

    def test_blank_reason_and_budget_zero_sum_budget_share(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        deal = DealLoss("1", True, None, None, " ", None, (StageTransition("e", dt("2026-11-10T00:00:00Z"), True),))
        bucket = loss_reason_distribution([deal], period).value[0]
        self.assertEqual(bucket.reason_name, "Причина не указана")
        self.assertEqual(bucket.budget_sum, Decimal("0"))
        self.assertEqual(bucket.budget_share, Decimal("0"))

    def test_incomplete_status_history_blocks_a_false_zero_cohort(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        deal = DealLoss("1", True, None, None, None, 10, (), status_history_complete=False)
        result = loss_reason_distribution([deal], period)
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "incomplete")


class DealAndCustomerTests(unittest.TestCase):
    def test_call_classification_is_as_of_call_and_needs_complete_history(self) -> None:
        call_at = dt("2026-11-27T10:00:00Z")
        self.assertEqual(
            classify_call(CallFacts(1, [], True), call_at),
            "Этап продажи",
        )
        self.assertEqual(
            classify_call(CallFacts(0, [call_at - timedelta(days=350)], True), call_at),
            "Возврат клиента",
        )
        self.assertEqual(
            classify_call(CallFacts(0, [call_at + timedelta(seconds=1)], True), call_at),
            "Холодный звонок",
        )
        self.assertEqual(
            classify_call(CallFacts(0, [], False), call_at),
            "Не определено",
        )

    def test_sales_cycle_uses_first_success_and_period_of_first_success(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = sales_cycle_average(
            [DealCycle("d1", dt("2026-11-01T00:00:00Z"), [dt("2026-11-02T00:00:00Z"), dt("2026-11-10T00:00:00Z")])],
            period,
        )
        self.assertEqual(result.value, Decimal("86400"))

    def test_sales_cycle_with_incomplete_history_is_null(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = sales_cycle_average([DealCycle("d1", dt("2026-11-01T00:00:00Z"), [dt("2026-11-02T00:00:00Z")], False)], period)
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "incomplete")

    def test_customer_status_open_deal_precedes_success_recency(self) -> None:
        history = CustomerHistory("c1", 1, [dt("2026-01-01T00:00:00Z")], True)
        self.assertEqual(classify_customer(history, dt("2026-11-01T00:00:00Z")), "этап продажи")

    def test_customer_status_350_day_cutoff_is_inclusive(self) -> None:
        as_of = dt("2026-12-10T00:00:00Z")
        exactly_350 = CustomerHistory("c1", 0, [as_of - timedelta(days=350)], True)
        older = CustomerHistory("c2", 0, [as_of - timedelta(days=351)], True)
        self.assertEqual(classify_customer(exactly_350, as_of), "активный")
        self.assertEqual(classify_customer(older, as_of), "отток")

    def test_returned_client_requires_previous_success_and_gap_over_350_days(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = count_returned_clients(
            [
                CustomerHistory("returned", 0, [dt("2025-11-01T00:00:00Z"), dt("2026-11-27T00:00:00Z")], True),
                CustomerHistory("new", 0, [dt("2026-11-20T00:00:00Z")], True),
                CustomerHistory("350-days", 0, [dt("2025-11-16T00:00:00Z"), dt("2026-11-01T00:00:00Z")], True),
            ],
            period,
        )
        self.assertEqual(result.value, 1)


class TaskTests(unittest.TestCase):
    def test_due_period_denominator_includes_overdue_unfinished_and_excludes_no_due(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = on_time_task_rate(
            [
                TaskFact("on-time", dt("2026-11-05T00:00:00Z"), dt("2026-11-05T00:00:00Z")),
                TaskFact("late", dt("2026-11-06T00:00:00Z"), dt("2026-11-06T00:00:01Z")),
                TaskFact("unfinished", dt("2026-11-07T00:00:00Z"), None),
                TaskFact("no-due", None, None),
                TaskFact("on-time", dt("2026-11-05T00:00:00Z"), dt("2026-11-05T00:00:00Z")),
            ],
            period,
        )
        self.assertEqual(result.numerator, 1)
        self.assertEqual(result.denominator, 3)
        self.assertEqual(result.value, Decimal(1) / Decimal(3))
        self.assertEqual(result.details["excluded_missing_deadline"], 1)

    def test_zero_denominator_is_null(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = on_time_task_rate([TaskFact("no-due", None, None)], period)
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "no_data")


class ServiceTests(unittest.TestCase):
    def test_additional_service_is_once_per_deal_and_service_type(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        extra, chemical = count_service_sales(
            [
                ServiceSale("d1", dt("2026-11-02T00:00:00Z"), True, [("extra-a", True, False), ("extra-a", True, False), ("chem", False, True)]),
                ServiceSale("d2", dt("2026-11-03T00:00:00Z"), True, [("chem", False, True)]),
            ],
            period,
        )
        self.assertEqual(extra.value, 1)
        self.assertEqual(chemical.value, 2)

    def test_unmapped_service_classification_does_not_become_a_zero_or_false(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        extra, chemical = count_service_sales(
            [ServiceSale("d1", dt("2026-11-02T00:00:00Z"), True, [("unknown", None, None)])],
            period,
        )
        self.assertIsNone(extra.value)
        self.assertIsNone(chemical.value)
        self.assertEqual(extra.status, "incomplete")

    def test_unknown_additional_flag_does_not_block_known_chemical_metric(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        extra, chemical = count_service_sales(
            [ServiceSale("d1", dt("2026-11-02T00:00:00Z"), True, [("chem", None, True)])],
            period,
        )
        self.assertIsNone(extra.value)
        self.assertEqual(chemical.value, 1)


class TransferTests(unittest.TestCase):
    def test_count_only_distinct_in_department_changes_at_event_time(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        membership = {
            "a": [MembershipInterval("a", dt("2026-01-01T00:00:00Z"), None)],
            "b": [MembershipInterval("b", dt("2026-01-01T00:00:00Z"), None)],
            "c": [MembershipInterval("c", dt("2026-01-01T00:00:00Z"), dt("2026-11-05T00:00:00Z"))],
        }
        events = [
            TransferEvent("e1", "d1", dt("2026-11-05T00:00:00Z"), "a", "b"),
            TransferEvent("e1", "d1", dt("2026-11-05T00:00:00Z"), "a", "b"),
            TransferEvent("e2", "d2", dt("2026-11-06T00:00:00Z"), "a", "c"),
            TransferEvent("e3", "d3", dt("2026-11-07T00:00:00Z"), "a", "a"),
            TransferEvent("sys", "d4", dt("2026-11-08T00:00:00Z"), "a", "b", True),
        ]
        result = count_transfers(events, membership, period)
        self.assertEqual(result.value, 1)

    def test_unknown_department_membership_blocks_exact_count(self) -> None:
        period = Period(dt("2026-11-01T00:00:00Z"), dt("2026-12-01T00:00:00Z"))
        result = count_transfers(
            [TransferEvent("e1", "d1", dt("2026-11-05T00:00:00Z"), "missing", "b")],
            {"b": [MembershipInterval("b", dt("2026-01-01T00:00:00Z"), None)]},
            period,
        )
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "incomplete")


if __name__ == "__main__":
    unittest.main()
