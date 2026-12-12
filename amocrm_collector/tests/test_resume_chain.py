import json
import unittest
from unittest.mock import Mock
from amocrm_collector.resume_related import recover_scope, expected_batch_keys, BASE_STAGES
from amocrm_collector.storage import PostgresStore

class ResumeChainTests(unittest.TestCase):
    def store(self):
        store=Mock()
        store.start_date="2026-11-01"
        store.mode="full"
        store.cycle_id=23
        store.batch_key=lambda name,query: PostgresStore.batch_key(store,name,query)
        return store

    def test_follow_partial_run_to_original_base(self):
        store=self.store()
        prior=( "partial", {"mode":"full","start_date":store.start_date,"cycle_id":23,"resumed_from":23})
        base=("partial", {"mode":"full","start_date":store.start_date,"cycle_id":23})
        calls=[prior,base]+[(json.dumps({"run_id":23,"status":"complete"}),)]*len(BASE_STAGES)
        store.lock_conn.execute.side_effect=[Mock(fetchone=Mock(return_value=x)) for x in calls]
        store.conn.execute.side_effect=[Mock(fetchall=Mock(return_value=[({"id":7,"contact_id":8},)])),
                                       Mock(fetchall=Mock(return_value=[("9",)]))]
        cycle,current,historical=recover_scope(store,24,1793476800)
        self.assertEqual(cycle,23)
        self.assertEqual(current["contacts"],{"8","9"})
        self.assertEqual(historical["contacts"],{"8"})

    def test_reject_non_decreasing_ancestry(self):
        store=self.store()
        store.lock_conn.execute.return_value.fetchone.return_value=("partial",{"mode":"full","start_date":store.start_date,"cycle_id":23,"resumed_from":24})
        with self.assertRaisesRegex(RuntimeError,"invalid recovery ancestry"):
            recover_scope(store,24,1793476800)

    def test_keys_cover_both_event_scopes_and_chat(self):
        store=self.store()
        historical={"leads":{"7"},"contacts":{"8"},"companies":set(),"customers":set()}
        current={**historical,"contacts":{"8","9"}}
        keys=expected_batch_keys(store,current,historical,1793476800)
        self.assertEqual(sum(":events:" in key for key in keys),4)
        self.assertEqual(sum(":contact_chats:" in key for key in keys),1)
        self.assertEqual(sum(":leads_notes:" in key for key in keys),2)
        query={"path":"api/v4/events","collection":"events","params":{"filter[entity]":"lead"},"id_filter":"filter[entity_id][]","ids":["7"],"cutoff":None}
        self.assertIn(store.batch_key("events",query),keys)
        self.assertNotIn(store.batch_key("events",{**query,"ids":["99"]}),keys)
