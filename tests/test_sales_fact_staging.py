import unittest
from datetime import datetime
from decimal import Decimal
from math_layer.calculations import SAMARA
from math_layer.sales_dashboard import SalesDeal, SalesStageEvent, SalesService
from math_layer.sales_fact_staging import prepare_facts

class FactStagingTests(unittest.TestCase):
    def test_first_event_and_addons(self):
        start = datetime(2026,1,1,tzinfo=SAMARA)
        first = datetime(2026,2,1,tzinfo=SAMARA)
        later = datetime(2026,3,1,tzinfo=SAMARA)
        end = datetime(2026,4,1,tzinfo=SAMARA)
        deal = SalesDeal("test","379278",start,"initial","123.45",
            events=(SalesStageEvent("won",later,"later","e2"),
                    SalesStageEvent("won",first,"historical","e1")),
            services_at_first_won=(SalesService("p","primary"),
                *[SalesService(str(i),"additional") for i in range(3)]),
            service_snapshot_complete=True)
        args = dict(version=1,history_start=start,history_end=end,history_verified=True)
        batch = prepare_facts([deal],**args)
        won = [e for e in batch.events if e["event_type"]=="won"]
        self.assertEqual(len(won),1)
        self.assertEqual(won[0]["manager_id"],"historical")
        self.assertEqual(won[0]["current_budget"],Decimal("123.45"))
        self.assertEqual(won[0]["additional_services_count"],3)
        self.assertIsNone(won[0]["additional_services_amount"])
        self.assertEqual(len(batch.services),4)
        self.assertEqual(batch,prepare_facts([deal],**args))
        self.assertFalse(batch.coverage["published"])
        with self.assertRaises(ValueError):
            prepare_facts([deal],**{**args,"history_verified":False})

if __name__ == "__main__":
    unittest.main()
