import unittest
from datetime import date
from math_layer.sales_data_adapter import _identity_maps, _coverage_start, SALES_COVERAGE_START

class RestrictedReaderIdentityTests(unittest.TestCase):
    def test_derived_deal_key_is_resolved_without_raw_payload(self):
        forward, reverse = _identity_maps([
            {"record_id":1,"section_id":2,"external_record_id":"500"},
            {"record_id":2,"section_id":3,"external_record_id":None,"record_key":"leads:500"},
            {"record_id":3,"section_id":3,"external_record_id":None,"record_key":"leads:bad"},
            {"record_id":4,"section_id":2,"external_record_id":None,"record_key":"leads:501"},
        ])
        self.assertEqual(forward,{"1":"500","2":"500"})
        self.assertEqual(reverse,{"500":"1"})

    def test_postgres_date_uses_reporting_timezone(self):
        self.assertEqual(_coverage_start(date(2026,1,1)), SALES_COVERAGE_START)
