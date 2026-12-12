import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from math_layer.calculations import Period
from math_layer.sales_dashboard import SalesDeal, SalesStageEvent, SalesService, compute_sales_dashboard, METRIC_NAMES

class SalesReferenceTest(unittest.TestCase):
    def test_reference(self):
        fixture = json.loads((Path(__file__).parent / "fixtures/sales/p0_09_reference.json").read_text())
        deals = []
        for row in fixture["deals"]:
            at = Period.for_samara_dates(date.fromisoformat(row["date"]), date.fromisoformat(row["date"])).start
            deals.append(SalesDeal(row["id"], "379278", at, "historical", row["budget"],
                events=(SalesStageEvent("won", at, "historical"),),
                services_at_first_won=tuple(SalesService(*s) for s in row["services"]),
                service_snapshot_complete=True, area_m2_at_first_won=row["area"]))
        for row in fixture["cancellation_deals"]:
            def at(day):
                return Period.for_samara_dates(date.fromisoformat(day),date.fromisoformat(day)).start
            deals.append(SalesDeal(row["id"],"379278",at(row["created"]),"historical",row["budget"],
                events=tuple(SalesStageEvent(kind,at(day),"historical",str(i)) for i,(kind,day) in enumerate(row["events"]))))
        period = Period.for_samara_dates(*(date.fromisoformat(d) for d in fixture["period"]))
        actual = compute_sales_dashboard(deals, period, cancelled_mapping_confirmed=True).metrics
        self.assertEqual(set(actual), set(METRIC_NAMES))
        for key, expected in fixture["expected"].items():
            with self.subTest(metric=key):
                result = actual[int(key)]
                if isinstance(expected, dict):
                    for category, value in expected.items():
                        self.assertAlmostEqual(Decimal(result.value[category].value), Decimal(value), places=20)
                elif expected is None:
                    self.assertIsNone(result.value)
                    self.assertEqual(result.status, "unavailable")
                else:
                    self.assertAlmostEqual(Decimal(result.value), Decimal(expected), places=20)
        self.assertEqual(actual[10].value, Decimal("300.30"))
        self.assertTrue(all(f.responsible_id == "historical" for f in compute_sales_dashboard(deals, period).event_facts))

    def test_boundaries_and_first_attainment(self):
        from datetime import timedelta
        period = Period.for_samara_dates(date(2026, 3, 2), date(2026, 3, 2))
        start, end = period.start, period.end
        def deal(id, events, pipeline="379278"):
            return SalesDeal(id, pipeline, start, "creator", "0.10", events=tuple(events),
                services_at_first_won=(SalesService("chemical", "primary"),),
                service_snapshot_complete=True, area_m2_at_first_won="0")
        a = deal("a", [SalesStageEvent("won", start, "first"), SalesStageEvent("won", start+timedelta(hours=1), "later")])
        b = deal("b", [SalesStageEvent("won", start-timedelta(seconds=1), "prior"), SalesStageEvent("won", start, "later")])
        c = deal("c", [SalesStageEvent("won", end, "outside")])
        d = deal("d", [SalesStageEvent("won", start, "wrong_pipeline")], "other")
        result = compute_sales_dashboard([a,a,b,c,d], period)
        self.assertEqual(result.metrics[9].value, 1)
        self.assertEqual(result.metrics[10].value, Decimal("0.10"))
        self.assertIsNone(result.metrics[23].value)
        self.assertEqual([f.responsible_id for f in result.event_facts if f.event_type=="won"], ["first"])

    def test_missing_budget_and_duplicate_services(self):
        period = Period.for_samara_dates(date(2026, 3, 2), date(2026, 3, 2))
        at = period.start
        extra = SalesService("extra", "additional", "0.10", "line1")
        deal = SalesDeal("a", "379278", at, "creator", None,
            events=(SalesStageEvent("won", at, "historical"),),
            services_at_first_won=(SalesService("clean","primary"),extra,extra),
            service_snapshot_complete=True, area_m2_at_first_won=None)
        result = compute_sales_dashboard([deal], period).metrics
        self.assertEqual(result[10].status, "incomplete")
        self.assertIsNone(result[11].value)
        self.assertEqual(result[24].value, 1)
        self.assertEqual(result[25].value, 1)
        self.assertEqual(result[27].value, Decimal("0.10"))
        self.assertIsNone(result[34].value)
        self.assertIsNone(result[14].value)
        self.assertEqual(result[14].status, "unavailable")

    def test_incomplete_history_and_coverage(self):
        period = Period.for_samara_dates(date(2026, 3, 2), date(2026, 3, 2))
        deal = SalesDeal("a","379278",period.start,"creator","0",
            events=(SalesStageEvent("won",period.start,"historical"),),history_complete=False)
        result = compute_sales_dashboard([deal],period).metrics
        self.assertEqual(result[9].status,"incomplete")
        self.assertIsNone(result[9].value)
        before = Period.for_samara_dates(date(2025,12,30),date(2025,12,31))
        self.assertTrue(all(m.status=="unavailable" for m in compute_sales_dashboard([],before).metrics.values()))
