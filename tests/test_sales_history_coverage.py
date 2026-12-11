import unittest
from datetime import datetime, timezone
from math_layer.sales_history_coverage import reconcile_history

class CoverageTests(unittest.TestCase):
    def test_exact_manifest(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        end=datetime(2026,2,1,tzinfo=timezone.utc)
        row={"f_083_id_sobytiya_izmeneniya_sdelki":"a",
             "f_085_data_i_vremya_izmeneniya_at":start}
        args=dict(start=start,end=end,manifest_complete=True,expected_ids=["a"])
        self.assertTrue(reconcile_history([row],**args).complete)
        self.assertFalse(reconcile_history([],**args).complete)
        self.assertFalse(reconcile_history([row,row],**args).complete)
        self.assertFalse(reconcile_history([row],**{**args,"manifest_complete":False}).complete)
        self.assertFalse(reconcile_history([row],**{**args,"expected_ids":["b"]}).complete)
        self.assertFalse(reconcile_history([],**{**args,"expected_ids":[]}).complete)
