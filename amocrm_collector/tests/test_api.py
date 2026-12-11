import asyncio
import unittest

import httpx

from datetime import datetime, timezone

from amocrm_collector.api import AmoCRMClient, RateGate, parse_retry_after
from amocrm_collector.app import collect_resource, resources
from amocrm_collector.date_scope import created_on_or_after, start_timestamp


class FakeStore:
    def __init__(self):
        self.rows = []
        self.state = None
        self.complete = []

    def get_state(self, _name):
        return self.state

    def upsert_page(self, name, rows):
        self.rows.extend((name, row) for row in rows)
        return len(rows)

    def mark_complete(self, name):
        self.complete.append(name)

    def mark_started(self, _name):
        pass


class APITests(unittest.TestCase):
    def test_retry_after_accepts_delay_and_http_date(self):
        now = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
        self.assertEqual(parse_retry_after("3", now=now), 3.0)
        self.assertEqual(
            parse_retry_after("Thu, 10 Dec 2026 12:00:05 GMT", now=now),
            5.0,
        )
        self.assertIsNone(parse_retry_after("not a date", now=now))

    def test_rate_gate_rejects_nonpositive_or_nonfinite_rate(self):
        for rate in (0, -1, float("inf"), float("nan")):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                RateGate(rate)

    def test_client_rejects_non_https(self):
        with self.assertRaises(ValueError):
            AmoCRMClient("http://example.amocrm.ru", "token")

    def test_base_resource_page_size_respects_endpoint_maximums(self):
        items = {name: size for name, _, _, size in resources(250)}
        self.assertNotIn("events", items)
        self.assertEqual(items["contacts"], 250)
        self.assertTrue(all(size <= 250 for size in items.values()))

    def test_follows_hal_pagination_and_keeps_full_records(self):
        calls = []

        def handler(request):
            calls.append(request.url.params.get("page"))
            page = request.url.params.get("page")
            if page == "1":
                body = {"_links": {"next": {"href": "page2"}}, "_embedded": {"contacts": [{"id": 1, "name": "A", "custom_fields_values": [{"field_id": 9}]}]}}
            else:
                body = {"_links": {"self": {"href": "page2"}}, "_embedded": {"contacts": [{"id": 2, "name": "B"}]}}
            return httpx.Response(200, json=body)

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000, transport=httpx.MockTransport(handler))
            pages = []
            async for page in api.pages("api/v4/contacts", "contacts", page_size=250):
                pages.extend(page)
            await api.close()
            return pages

        rows = asyncio.run(run_case())
        self.assertEqual(calls, ["1", "2"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["custom_fields_values"][0]["field_id"], 9)

    def test_incremental_events_use_created_at_cursor_with_overlap(self):
        requested = []

        def handler(request):
            requested.append(dict(request.url.params))
            return httpx.Response(200, json={"_embedded": {"events": []}})

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000, transport=httpx.MockTransport(handler))
            store = FakeStore()
            store.state = (1000, True)
            count = await collect_resource(api, store, "events", "api/v4/events", "events", 100, mode="incremental")
            await api.close()
            return count, store

        count, store = asyncio.run(run_case())
        self.assertEqual(count, 0)
        self.assertEqual(requested[0]["filter[created_at][from]"], "700")
        self.assertIn("events", store.complete)

    def test_start_date_uses_samara_local_midnight_and_excludes_older_records(self):
        cutoff = start_timestamp("2026-11-01")
        self.assertEqual(cutoff, 1793476800)
        self.assertTrue(created_on_or_after({"created_at": cutoff}, cutoff))
        self.assertFalse(created_on_or_after({"created_at": cutoff - 1}, cutoff))
        self.assertFalse(created_on_or_after({"id": 1}, cutoff))

    def test_contacts_api_filter_and_local_date_guard(self):
        requested = []

        def handler(request):
            requested.append(dict(request.url.params))
            return httpx.Response(200, json={"_embedded": {"contacts": [
                {"id": 0, "created_at": 1669838399},
                {"id": 1, "created_at": 1793476799,"email":"not-collected@example.test"},
                {"id": 2, "created_at": 1793476800},
            ]}})

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000,
                               transport=httpx.MockTransport(handler))
            store = FakeStore()
            count = await collect_resource(api, store, "contacts", "api/v4/contacts", "contacts", 250,
                                           mode="full", cutoff=1793476800)
            await api.close()
            return count, store

        count, store = asyncio.run(run_case())
        self.assertEqual(requested[0]["filter[created_at][from]"], str(start_timestamp("2022-12-01")-1))
        self.assertEqual(count, 2)
        self.assertEqual([(name,row["id"]) for name,row in store.rows], [("contacts_minimal",1),("contacts",2)])
        self.assertNotIn("email",store.rows[0][1])

    def test_retry_after_429(self):
        attempts = []

        def handler(_request):
            attempts.append(1)
            if len(attempts) == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="rate limited")
            return httpx.Response(200, json={"_embedded": {"contacts": []}})

        async def run_case():
            api = AmoCRMClient("https://example.amocrm.ru", "token", requests_per_second=1000, transport=httpx.MockTransport(handler))
            result = await api.get("api/v4/contacts")
            await api.close()
            return result

        result = asyncio.run(run_case())
        self.assertEqual(len(attempts), 2)
        self.assertIn("contacts", result["_embedded"])


    def test_retries_transient_server_disconnect(self):
        attempts = []

        def handler(request):
            attempts.append(1)
            if len(attempts) == 1:
                raise httpx.RemoteProtocolError("server disconnected", request=request)
            return httpx.Response(200, json={"_embedded": {"contacts": []}})

        async def run_case():
            api = AmoCRMClient(
                "https://example.amocrm.ru",
                "token",
                requests_per_second=1000,
                transport=httpx.MockTransport(handler),
            )
            result = await api.get("api/v4/contacts")
            await api.close()
            return result

        result = asyncio.run(run_case())
        self.assertEqual(len(attempts), 2)
        self.assertIn("contacts", result["_embedded"])


if __name__ == "__main__":
    unittest.main()
