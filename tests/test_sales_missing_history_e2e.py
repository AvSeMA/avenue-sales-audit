import unittest
from datetime import datetime
from math_layer.calculations import SAMARA, Period
from math_layer.sales_data_adapter import (
    compute_sales_dashboard_from_supabase, SalesDataUnavailable,
    SalesSourceSnapshot, normalize_sales_deals_for_staging,
)

class EmptyReader:
    def select(self, table, **kwargs):
        if table=="sales_publication_state":
            return [{"state_id":1,"status":"blocked_missing_history","published_version":0}]
        return []

class MissingHistoryTests(unittest.TestCase):
    def test_dashboard_entrypoint_fails_closed(self):
        start=datetime(2026,1,1,tzinfo=SAMARA)
        end=datetime(2026,2,1,tzinfo=SAMARA)
        with self.assertRaises(SalesDataUnavailable):
            compute_sales_dashboard_from_supabase(Period(start,end),
                stage_event_map={"synthetic":"won"},history_complete=True,reader=EmptyReader())
        snapshot=SalesSourceSnapshot((),(),(),(),(),{"status":"blocked_missing_history"})
        with self.assertRaises(SalesDataUnavailable):
            normalize_sales_deals_for_staging(snapshot,stage_event_map={"synthetic":"won"},
                expected_event_ids=["missing"],history_start=start,history_end=end,manifest_complete=True)
