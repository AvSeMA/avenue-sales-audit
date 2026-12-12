import unittest
from amocrm_collector.reconcile_readonly import (ReconciliationError, compare, event_manifest, lead_scope, strict_pages, event_tuple)

def event(eid="fixture-event",lead=7,at=10,**kw):
    return {"id":eid,"entity_id":lead,"entity_type":"lead","created_at":at,
            "type":"sale_field_changed","created_by":9,
            "value_before":[{"sale_field_value":{"sale":0}}],
            "value_after":[{"sale_field_value":{"sale":100}}],**kw}

class FakeAPI:
    def __init__(self,responses):
        self.responses=list(responses)
        self.calls=[]
    async def get(self,path,params):
        self.calls.append((path,params))
        if not self.responses: raise AssertionError("unexpected page")
        return self.responses.pop(0)

def page(collection,rows,next_page=False):
    return {"_embedded":{collection:rows},"_links":{"next":{}} if next_page else {}}

class IndependentReconciliationTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_scope_and_all_events(self):
        api=FakeAPI([page("leads",[{"id":7,"pipeline_id":379278}]),page("events",[event()],True),page("events",[event("second",at=11)])])
        scope=await lead_scope(api)
        manifest=await event_manifest(api,scope,20)
        self.assertEqual(scope,{"7"})
        self.assertEqual(set(manifest),{"fixture-event","second"})
        self.assertEqual(api.calls[1][1]["filter[created_at][to]"],19)
        self.assertEqual(api.calls[2][1]["page"],2)
        self.assertEqual(compare(scope,scope,manifest,manifest)["changed_events"],0)

    async def test_duplicate_and_foreign_events_fail(self):
        for rows,reason in (([event(),event()],"duplicate_api_event"),([event(lead=8)],"foreign_entity_id"),([event(at=20)],"cutoff_filter_ignored")):
            with self.assertRaisesRegex(ReconciliationError,reason):
                await event_manifest(FakeAPI([page("events",rows)]),{"7"},20)

    async def test_pagination_malformed_and_full_terminal_page(self):
        with self.assertRaisesRegex(ReconciliationError,"empty_page_with_next"):
            async for _ in strict_pages(FakeAPI([page("events",[],True)]),"events","events",{},100): pass
        api=FakeAPI([page("events",[event()]),{"_embedded":{}}])
        self.assertEqual([rows async for rows in strict_pages(api,"events","events",{},1)],[ [event()], [] ])

    async def test_batch_limit_and_pipeline_scope(self):
        api=FakeAPI([page("events",[event(lead=0)]),page("events",[event("other",lead=9)])])
        ids={str(i) for i in range(11)}
        await event_manifest(api,ids,20)
        self.assertEqual([len(c[1]["filter[entity_id][]"]) for c in api.calls],[10,1])
        with self.assertRaisesRegex(ReconciliationError,"foreign_pipeline"):
            await lead_scope(FakeAPI([page("leads",[{"id":7,"pipeline_id":1}])]))

    def test_compare_detects_changed_values_and_missing_ids(self):
        original=dict([event_tuple(event(),{"7"},20)])
        changed=dict([event_tuple(event(value_after=[]),{"7"},20)])
        report=compare({"7"},{"8"},original,changed)
        self.assertEqual((report["missing_leads"],report["unexpected_leads"],report["changed_events"]),(1,1,1))
        self.assertEqual(compare({"7"},{"7"},original,{})["missing_events"],1)

    def test_hal_links_not_part_of_event_identity(self):
        self.assertEqual(event_tuple(event(),{"7"},20),event_tuple(event(_links={"self":{"href":"synthetic"}}),{"7"},20))
