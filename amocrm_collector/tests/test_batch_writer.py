import unittest
from unittest.mock import Mock, patch
from amocrm_collector.batch_writer import deduplicate
from amocrm_collector.storage import PostgresStore

class BatchWriterTests(unittest.TestCase):
    def row(self, key="1", value="a"):
        return {"section":6,"kind":"notes","key":key,"payload":{"text":value},"raw":{"text":value}}
    def test_exact_duplicate_collapses(self):
        self.assertEqual(len(deduplicate([self.row(),self.row()])),1)
    def test_conflicting_duplicate_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError,"conflicting duplicate"):
            deduplicate([self.row(),self.row(value="b")])
    def test_database_transactions_bounded_and_counters_increment(self):
        store=object.__new__(PostgresStore)
        store.capacity=Mock()
        store.store=Mock()
        store.store.upsert_page.side_effect=lambda typ,rows: len(rows)
        store.lock_conn=Mock()
        store.run_id=24
        store.records_seen=store.records_saved=0
        rows=[{"id":i} for i in range(251)]
        self.assertEqual(store.upsert_page("notes",rows),251)
        self.assertEqual([len(c.args[1]) for c in store.store.upsert_page.call_args_list],[100,100,51])
        self.assertEqual(store.capacity.check.call_count,3)
        self.assertEqual(store.records_seen,251)
        self.assertEqual(store.records_saved,251)
    def test_failure_does_not_count_uncommitted_chunk(self):
        store=object.__new__(PostgresStore)
        store.capacity=Mock()
        store.store=Mock()
        store.store.upsert_page.side_effect=[100,RuntimeError("transaction failed")]
        store.lock_conn=Mock()
        store.run_id=24
        store.records_seen=store.records_saved=0
        with self.assertRaises(RuntimeError):
            store.upsert_page("notes",[{"id":i} for i in range(200)])
        self.assertEqual(store.records_seen,100)
        self.assertEqual(store.records_saved,100)
