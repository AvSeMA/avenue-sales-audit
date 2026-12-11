import asyncio
import unittest

import httpx

from amocrm_collector.api import AmoCRMClient
from amocrm_collector.app import collect_filtered, collect_physical_leads
from amocrm_collector.date_scope import start_timestamp


class FakeStore:
    def __init__(self):
        self.saved = []
        self.complete = []

    def mark_started(self, name):
        pass

    def mark_complete(self, name):
        self.complete.append(name)

    def upsert_page(self, name, rows):
        self.saved.extend((name, row) for row in rows)
        return len(rows)


class StartDateTests(unittest.TestCase):
    def test_inclusive_cutoff_is_samara_midnight(self):
        cutoff = start_timestamp("2026-11-01")
        self.assertEqual(cutoff, 1793476800)

    def test_physical_deals_are_filtered_before_relations_are_built(self):
        seen = []
        cutoff = 1793476800

        def handler(request):
            seen.append(dict(request.url.params))
            return httpx.Response(200, json={"_embedded": {"leads": [
                {"id": 1, "created_at": cutoff - 1, "_embedded": {"contacts": [{"id": 11}]}},
                {"id": 2, "created_at": cutoff, "_embedded": {"contacts": [{"id": 22}]}},
            ]}})

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000,
                               transport=httpx.MockTransport(handler))
            store = FakeStore()
            leads = await collect_physical_leads(api, store, cutoff)
            await api.close()
            return leads, store

        leads, store = asyncio.run(run_case())
        self.assertEqual(seen[0]["filter[pipeline_id]"], "379278")
        # Older target-pipeline deals remain relationship anchors, but only
        # records on or after the cutoff are persisted.
        self.assertNotIn("filter[created_at][from]", seen[0])
        self.assertEqual([x["id"] for x in leads], [1, 2])
        self.assertEqual([row["id"] for name, row in store.saved if name == "leads"], [2])

    def test_related_items_before_cutoff_are_neither_saved_nor_used(self):
        cutoff = 1793476800
        calls = []

        def handler(request):
            calls.append(dict(request.url.params))
            return httpx.Response(200, json={"_embedded": {"events": [
                {"id": "old", "created_at": cutoff - 1,"entity_type":"lead","entity_id":2},
                {"id": "new", "created_at": cutoff,"entity_type":"lead","entity_id":2},
                {"id": "foreign", "created_at": cutoff,"entity_type":"lead","entity_id":3},
                {"id": "task", "created_at": cutoff,"entity_type":"task","entity_id":2},
            ]}})

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000,
                               transport=httpx.MockTransport(handler), max_concurrency=1)
            store = FakeStore()
            count, rows = await collect_filtered(
                api, store, "events",
                [("api/v4/events", "events", {"_ids": ["2"]}, 10)], cutoff,
            )
            await api.close()
            return count, rows, store

        count, rows, store = asyncio.run(run_case())
        self.assertEqual(calls[0]["filter[created_at][from]"], str(cutoff - 1))
        self.assertEqual(count, 1)
        self.assertEqual([x["id"] for x in rows], ["new"])
        self.assertEqual([row["id"] for _, row in store.saved], ["new"])


if __name__ == "__main__":
    unittest.main()
