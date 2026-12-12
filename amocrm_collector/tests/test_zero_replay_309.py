"""Exercise the actual collector loops with the approved 309/590 batch shape."""
import unittest
from amocrm_collector.app import collect_filtered,collect_contact_chats,related_queries
from amocrm_collector.date_scope import HISTORICAL_BUSINESS_RESOURCES,start_timestamp
from amocrm_collector.resume_related import expected_batch_keys
from amocrm_collector.storage import PostgresStore

CURRENT=("events","leads_notes","contacts_notes","companies_notes","customers_notes","talks")

class FakeStore:
    mode="full"
    start_date="2026-11-01"
    cycle_id=23
    batch_key=PostgresStore.batch_key
    def __init__(self):
        self.completed=set()
        self.marked=[]
    def batch_complete(self,name,query):
        return self.batch_key(name,query) in self.completed
    def mark_batch_complete(self,name,query):
        key=self.batch_key(name,query)
        self.completed.add(key)
        self.marked.append(key)
    def mark_started(self,name): pass
    def mark_complete(self,name): pass
    def heartbeat(self): pass
    def upsert_page(self,*args):
        raise AssertionError("no synthetic rows expected")

class FakeAPI:
    max_concurrency=6
    def __init__(self):
        self.calls=[]
    async def pages(self,path,collection,**kwargs):
        self.calls.append((path,collection,kwargs))
        if False:
            yield []

class ZeroReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_loops_skip_all_309_legacy_keys(self):
        store=FakeStore()
        api=FakeAPI()
        cutoff=start_timestamp(store.start_date)
        historical={"leads":{str(i) for i in range(1,1270)},
                    "contacts":{str(i) for i in range(2001,2951)},
                    "companies":{"4001"},"customers":set()}
        current={**historical,"contacts":{str(i) for i in range(2001,3284)}}
        for resource in CURRENT:
            await collect_filtered(api,store,resource,related_queries(resource,current),cutoff)
        self.assertEqual(len(store.completed),309)
        self.assertEqual(len(api.calls),309)
        baseline=set(store.completed)
        store.marked.clear()
        api.calls.clear()
        for resource in CURRENT:
            await collect_filtered(api,store,resource,related_queries(resource,current),cutoff)
        self.assertEqual(api.calls,[])
        self.assertEqual(store.marked,[])
        await collect_contact_chats(api,store,current["contacts"])
        for resource in sorted(HISTORICAL_BUSINESS_RESOURCES-{"contact_chats"}):
            await collect_filtered(api,store,resource,related_queries(resource,historical),None)
        expected=expected_batch_keys(store,current,historical,cutoff)
        self.assertEqual(len(expected),590)
        self.assertEqual(store.completed,expected)
        self.assertTrue(baseline.isdisjoint(store.marked))
        self.assertEqual(len(api.calls),281)
        self.assertEqual(len(store.marked),281)
