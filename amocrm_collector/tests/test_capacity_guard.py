import unittest
from unittest.mock import Mock, patch
from amocrm_collector.storage import CapacityGuard, CapacityStop, PostgresStore

class CapacityGuardTests(unittest.TestCase):
    def setUp(self):
        self.conn=Mock()
        self.guard=CapacityGuard(self.conn)

    def test_warning_and_stop_thresholds(self):
        self.conn.execute.return_value.fetchone.return_value=(385_000_000,)
        with patch("builtins.print") as log:
            self.guard.check(force=True)
            self.guard.check(force=True)
            self.assertEqual(log.call_count,1)
        self.conn.execute.return_value.fetchone.return_value=(430_000_000,)
        with self.assertRaisesRegex(CapacityStop,"database_capacity_threshold"):
            self.guard.check(force=True)

    def test_capacity_unavailable_stops_safely(self):
        for value in (None,(None,),(-1,),(True,)):
            self.conn.execute.return_value.fetchone.return_value=value
            with self.assertRaisesRegex(CapacityStop,"database_capacity_unverified"):
                self.guard.check(force=True)
        self.conn.execute.side_effect=RuntimeError("private diagnostic")
        with self.assertRaisesRegex(CapacityStop,"^database_capacity_unverified$"):
            self.guard.check(force=True)

    def test_no_write_or_checkpoint_when_threshold_reached(self):
        store=object.__new__(PostgresStore)
        store.capacity=self.guard
        store.store=Mock()
        store.lock_conn=Mock()
        store.run_id=1
        store.records_seen=store.records_saved=0
        self.conn.execute.return_value.fetchone.return_value=(430_000_000,)
        with self.assertRaises(CapacityStop):
            store.upsert_page("events",[{"id":"fixture"}])
        store.store.upsert_page.assert_not_called()
        store.lock_conn.execute.assert_not_called()
        self.assertEqual(store.records_seen,0)

    def test_checks_again_after_cache_window(self):
        self.conn.execute.return_value.fetchone.return_value=(320_000_000,)
        with patch("amocrm_collector.storage.time.monotonic",side_effect=[0,5,11]):
            self.guard.check()
            self.guard.check()
            self.guard.check()
        self.assertEqual(self.conn.execute.call_count,2)

    def test_heartbeat_forces_capacity_check(self):
        store=object.__new__(PostgresStore)
        store.capacity=Mock()
        store.lock_conn=Mock()
        store.heartbeat()
        store.capacity.check.assert_called_once_with(force=True)
