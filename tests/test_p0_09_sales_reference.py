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
        period = Period.for_samara_dates(*(date.fromisoformat(d) for d in fixture["period"]))
        actual = compute_sales_dashboard(deals, period).metrics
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
