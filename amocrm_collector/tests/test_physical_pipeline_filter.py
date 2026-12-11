import asyncio
import io
import unittest
from contextlib import redirect_stderr

from amocrm_collector.api import AmoCRMError

from amocrm_collector.app import CollectionIncomplete, collect_contact_chats, collect_filtered, collect_physical_leads, collect_resource, related_queries, resources, resume_talks


class FakeAPI:
    def __init__(self, max_concurrency=1):
        self.calls = []
        self.max_concurrency = max_concurrency
        self.active = 0
        self.max_active = 0

    async def pages(self, path, collection, *, page_size, params=None):
        self.calls.append((path, collection, page_size, dict(params or {})))
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0)
        self.active -= 1
        yield [{"id": 101, "name": "Physical lead"}] if collection == "leads" else []


class FakeStore:
    def __init__(self):
        self.rows = []
        self.started = []
        self.completed = []
        self.heartbeats = 0

    def mark_started(self, name):
        self.started.append(name)

    def upsert_page(self, name, rows):
        self.rows.extend((name, row) for row in rows)
        return len(rows)

    def mark_complete(self, name):
        self.completed.append(name)

    def heartbeat(self):
        self.heartbeats += 1


class UnlinkedTalkAPI(FakeAPI):
    async def pages(self, path, collection, *, page_size, params=None):
        self.calls.append((path, collection, page_size, dict(params or {})))
        if path == "api/v4/talks":
            raise AmoCRMError(
                'amoCRM HTTP 400: {"detail":"Channel must be linked to your client"}'
            )
        yield []


class PhysicalPipelineFilterTests(unittest.TestCase):
    def test_full_lead_collection_uses_physical_pipeline_filter(self):
        api, store = FakeAPI(), FakeStore()
        leads = asyncio.run(collect_physical_leads(api, store))

        self.assertEqual(api.calls, [(
            "api/v4/leads",
            "leads",
            250,
            {"filter[pipeline_id]": 379278, "with": "contacts,loss_reason,source_id"},
        )])
        self.assertEqual([row["id"] for row in leads], [101])
        self.assertEqual([row["id"] for name, row in store.rows if name == "leads"], [101])
        self.assertEqual(store.completed, ["leads"])

    def test_events_are_batched_by_ten_ids_and_use_endpoint_page_limit(self):
        api, store = FakeAPI(), FakeStore()
        relations = {
            "leads": {str(i) for i in range(11)},
            "contacts": set(),
            "companies": set(),
            "customers": set(),
        }
        queries = related_queries("events", relations)
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0][3], 10)

        asyncio.run(collect_filtered(api, store, "events", queries))
        self.assertEqual([call[2] for call in api.calls], [100, 100])
        self.assertEqual([len(call[3]["filter[entity_id][]"]) for call in api.calls], [10, 1])
        self.assertEqual(store.heartbeats, 2)

    def test_contact_directory_remains_unfiltered(self):
        contact_resources = [r for r in resources(250) if r[0] == "contacts"]
        self.assertEqual(
            contact_resources,
            [("contacts", "api/v4/contacts", "contacts", 250)],
        )

    def test_contact_collection_requests_associated_lead_ids_without_pipeline_filter(self):
        api, store = FakeAPI(), FakeStore()
        asyncio.run(collect_resource(api, store, "contacts", "api/v4/contacts", "contacts", 250, mode="full"))
        self.assertEqual(api.calls, [("api/v4/contacts", "contacts", 250, {"with": "leads"})])

    def test_contact_chat_links_are_requested_only_for_target_contacts(self):
        api, store = FakeAPI(), FakeStore()
        count = asyncio.run(collect_contact_chats(api, store, {"7", "8"}))
        self.assertEqual(count, 0)
        self.assertEqual(api.calls, [(
            "api/v4/contacts/chats", "chats", 250, {"contact_id": ["7", "8"]}
        )])

    def test_talk_contact_filter_is_kept_for_every_batch(self):
        api, store = FakeAPI(), FakeStore()
        relations = {
            "leads": set(),
            "contacts": {str(i) for i in range(101)},
            "companies": set(),
            "customers": set(),
        }
        queries = related_queries("talks", relations)

        asyncio.run(collect_filtered(api, store, "talks", queries))

        self.assertEqual(len(api.calls), 2)
        self.assertEqual(
            [len(call[3]["filter[contact_id][]"]) for call in api.calls],
            [100, 1],
        )
        self.assertTrue(all("filter[entity_id][]" not in call[3] for call in api.calls))

    def test_unlinked_talk_channel_warns_and_never_marks_complete(self):
        api, store = UnlinkedTalkAPI(), FakeStore()
        relations = {
            "leads": {"1"},
            "contacts": {"7"},
            "companies": set(),
            "customers": set(),
        }
        warning = io.StringIO()

        with redirect_stderr(warning), self.assertRaises(CollectionIncomplete):
            asyncio.run(collect_filtered(
                api, store, "talks", related_queries("talks", relations)
            ))

        self.assertNotIn("talks", store.completed)
        self.assertIn("канал не подключён", warning.getvalue())

    def test_resume_talks_refreshes_only_deal_scope_before_talks_api(self):
        class ResumeAPI(FakeAPI):
            async def pages(self, path, collection, *, page_size, params=None):
                self.calls.append((path, collection, page_size, dict(params or {})))
                if path == "api/v4/leads":
                    yield [{"id": 88, "pipeline_id": 379278,
                            "_embedded": {"contacts": [{"id": 9001}]}}]
                else:
                    yield []

        api, store = ResumeAPI(), FakeStore()

        result = asyncio.run(resume_talks(api, store))

        self.assertEqual(result, {"talks": 0})
        self.assertEqual([call[0] for call in api.calls], [
            "api/v4/leads", "api/v4/talks", "api/v4/talks"
        ])
        self.assertEqual(api.calls[2][3]["filter[contact_id][]"], ["9001"])

    def test_other_talk_http_400_still_fails_the_collection(self):
        class BadRequestAPI(FakeAPI):
            async def pages(self, path, collection, *, page_size, params=None):
                raise AmoCRMError("amoCRM HTTP 400: invalid query")
                yield []

        relations = {
            "leads": {"1"},
            "contacts": set(),
            "companies": set(),
            "customers": set(),
        }
        with self.assertRaisesRegex(AmoCRMError, "invalid query"):
            asyncio.run(collect_filtered(
                BadRequestAPI(), FakeStore(), "talks", related_queries("talks", relations)
            ))

    def test_unlinked_talk_error_does_not_hide_another_batch_failure(self):
        class MixedFailureAPI(FakeAPI):
            def __init__(self):
                super().__init__(max_concurrency=2)

            async def pages(self, path, collection, *, page_size, params=None):
                ids = (params or {}).get("filter[contact_id][]", [])
                if ids and ids[0] == "0":
                    raise AmoCRMError(
                        'amoCRM HTTP 400: {"detail":"Channel must be linked to your client"}'
                    )
                raise AmoCRMError("amoCRM HTTP 429: rate limit")
                yield []

        relations = {
            "leads": set(),
            "contacts": {str(i) for i in range(101)},
            "companies": set(),
            "customers": set(),
        }
        with self.assertRaisesRegex(AmoCRMError, "429: rate limit"):
            asyncio.run(collect_filtered(
                MixedFailureAPI(), FakeStore(), "talks", related_queries("talks", relations)
            ))

    def test_related_id_batches_are_parallel_but_bounded(self):
        api, store = FakeAPI(max_concurrency=3), FakeStore()
        relations = {
            "leads": {str(i) for i in range(500)},
            "contacts": set(),
            "companies": set(),
            "customers": set(),
        }

        self.assertEqual(related_queries("tasks", relations), [])
        self.assertEqual(related_queries("tasks_notes", relations), [])
        asyncio.run(collect_filtered(api, store, "leads_notes", related_queries("leads_notes", relations)))

        self.assertEqual(len(api.calls), 5)
        self.assertEqual(api.max_active, 3)

    def test_completed_batches_are_skipped_on_resume(self):
        class CheckpointStore(FakeStore):
            def batch_complete(self, name, query):
                return query["ids"] == ["1"]
            def mark_batch_complete(self, name, query):
                self.completed.append(tuple(query["ids"]))
        api, store = FakeAPI(), CheckpointStore()
        asyncio.run(collect_filtered(api, store, "events", [("api/v4/events", "events", {"filter[entity]":"lead","_ids":["1","2"]},1)]))
        self.assertEqual(len(api.calls),1)
        self.assertEqual(api.calls[0][3]["filter[entity_id][]"],["2"])
        self.assertIn(("2",),store.completed)


if __name__ == "__main__":
    unittest.main()
