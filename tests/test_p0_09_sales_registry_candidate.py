import json
import unittest
from pathlib import Path
from math_layer.sales_dashboard import METRIC_NAMES

class SalesRegistryCandidateTests(unittest.TestCase):
    def test_exact_inventory_and_nonapproved_status(self):
        registry=json.loads((Path(__file__).parents[1]/"docs/metrics/sales-registry-candidate.json").read_text())
        self.assertEqual(registry["namespace"],"sales")
        self.assertEqual(registry["approval_status"],"pending")
        self.assertIsNone(registry["approved_at"])
        entries=registry["metrics"]
        self.assertEqual(len(entries),37)
        self.assertEqual({e["id"]:e["name"] for e in entries},METRIC_NAMES)
        self.assertTrue(all(e["formula"].strip() and e["unit"].strip() for e in entries))
        self.assertEqual({e["id"] for e in entries if e["grouped"]},{16,17,18,19,20,26})
        self.assertEqual({e["id"] for e in entries if e["status"]=="blocked_cancellation_mapping"},{14,15})
        self.assertEqual({e["id"] for e in entries if e["status"]=="blocked_additional_service_mapping"},set(range(24,33)))
        self.assertEqual(registry["rules"]["timezone"],"Europe/Samara")
        self.assertEqual(registry["rules"]["pipeline_id"],"379278")
