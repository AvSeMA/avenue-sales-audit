import unittest
from datetime import date, datetime, timezone
from math_layer.publication_validation import validate_candidate

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.args = dict(expected_version=0, history_start=date(2026,1,1),
                         history_end=date(2026,1,2), watermark=datetime(2026,1,3,tzinfo=timezone.utc),
                         source_event_count=2, history_complete=True, services=[],
                         events=[dict(sales_event_id=1, deal_id="synthetic", event_type="won",
                                      data_version=1, data_quality_status="verified", event_date="2026-01-01")])
    def test_valid(self):
        self.assertEqual(validate_candidate(**self.args).event_count, 1)
    def test_history(self):
        self.args["history_complete"] = False
        with self.assertRaisesRegex(ValueError, "blocked_missing_history"):
            validate_candidate(**self.args)
    def test_duplicate(self):
        self.args["events"] *= 2
        with self.assertRaisesRegex(ValueError, "duplicate event"):
            validate_candidate(**self.args)
    def test_version(self):
        self.args["expected_version"] = 1
        with self.assertRaisesRegex(ValueError, "version mismatch"):
            validate_candidate(**self.args)
    def test_orphan(self):
        self.args["services"] = [dict(sales_event_id=99, deal_id="synthetic", service_id="s", service_role="primary")]
        with self.assertRaisesRegex(ValueError, "orphan"):
            validate_candidate(**self.args)

if __name__ == "__main__":
    unittest.main()
