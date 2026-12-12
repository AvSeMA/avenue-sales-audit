from datetime import date
from decimal import Decimal
from dataclasses import replace
import unittest
from math_layer.incremental import Claim, DealFacts, Snapshot, full_rebuild, run_batch

A, B, C = date(2026,1,1), date(2026,1,2), date(2026,1,3)


def fact(amount, days=(A,B), addons=()):
    return DealFacts(tuple((d, Decimal(amount)) for d in days), tuple(map(Decimal, addons)))


def aggregate(day, rows):
    return (sum((v for _, f in rows for d, v in f.events if d == day), Decimal(0)),
            sum((sum(f.services, Decimal(0)) for _, f in rows), Decimal(0)), len(rows))


class MemoryStore:
    def __init__(self, source):
        self.source = dict(source)
        self.state = full_rebuild(1, tuple(source), source.get, aggregate)
        self.queue = {}
        self.owners = {}
        self.before_publish = lambda: None
        self.fail = False
        self.calls = 0

    def enqueue(self, key):
        self.queue[key] = self.queue.get(key, 0) + 1

    def claim(self, limit, owner):
        keys = [k for k in self.queue if k not in self.owners][:limit]
        for k in keys:
            self.owners[k] = owner
        return tuple(Claim(k,self.queue[k],owner) for k in keys)

    def read(self, claims):
        source = dict(self.source)
        def build(key):
            self.calls += 1
            return source.get(key)
        return self.state, build

    def publish(self, expected, plan, claims):
        self.before_publish()
        if self.state.version != expected or any(self.owners.get(c.deal_id) != c.owner for c in claims):
            raise RuntimeError('CAS or lease fence')
        # Stage facts, then simulate failure before committing daily/state/ack.
        candidate = replace(plan.snapshot, facts=dict(plan.snapshot.facts))
        if self.fail:
            raise RuntimeError('injected before publication')
        queue, owners = dict(self.queue), dict(self.owners)
        for c in claims:
            if queue[c.deal_id] == c.revision:
                del queue[c.deal_id]
            del owners[c.deal_id]
        self.state, self.queue, self.owners = candidate, queue, owners

    def retry(self, claims):
        for c in claims:
            if self.owners.get(c.deal_id) == c.owner:
                del self.owners[c.deal_id]


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore({'x':fact('10.01',addons=('1.25',)), 'y':fact('2.34',(A,))})

    def run_one(self, owner='lease-1'):
        return run_batch(self.s, 1, owner, aggregate)

    def assert_full(self):
        self.assertEqual(self.s.state, full_rebuild(self.s.state.version, tuple(self.s.source), self.s.source.get, aggregate))

    def test_budget_and_services_recalculate_history(self):
        self.s.source['x'] = fact('20.02',addons=('2.50',))
        self.s.enqueue('x')
        p = self.run_one()
        self.assertEqual(p.affected_dates, {A,B})
        self.assertEqual(self.s.state.daily[A], (Decimal('22.36'),Decimal('2.50'),2))
        self.assertEqual(self.s.state.daily[B][0], Decimal('20.02'))
        self.assert_full()

    def test_revision_changed_during_work(self):
        self.s.source['x'] = fact('11.11')
        self.s.enqueue('x')
        def update():
            self.s.source['x'] = fact('12.12')
            self.s.enqueue('x')
        self.s.before_publish = update
        self.run_one()
        self.assertEqual(self.s.queue, {'x':2})
        self.s.before_publish = lambda: None
        self.run_one('lease-2')
        self.assert_full()
        self.assertFalse(self.s.queue)

    def test_delete_rollback_retry(self):
        old = self.s.state
        del self.s.source['x']
        self.s.enqueue('x')
        self.s.fail = True
        with self.assertRaises(RuntimeError): self.run_one()
        self.assertEqual(self.s.state, old)
        self.assertEqual(self.s.queue, {'x':1})
        self.s.fail = False
        self.run_one('lease-2')
        self.assertNotIn(B,self.s.state.daily)
        self.assert_full()
        self.assertIsNone(self.run_one('lease-3'))

    def test_move_date_and_fenced_worker(self):
        self.s.source['x'] = fact('3.21',(C,))
        self.s.enqueue('x')
        self.s.before_publish = lambda: self.s.owners.update(x='new-owner')
        with self.assertRaises(RuntimeError): self.run_one()
        self.assertEqual(self.s.owners['x'],'new-owner')
        self.s.owners.clear()
        self.s.before_publish = lambda: None
        self.run_one('lease-3')
        self.assertNotIn(B,self.s.state.daily)
        self.assertIn(C,self.s.state.daily)
        self.assert_full()

    def test_service_only_and_cas(self):
        self.s.source['x'] = fact('10.01',addons=('4.00',))
        self.s.enqueue('x')
        self.s.before_publish = lambda: setattr(self.s, 'state', replace(self.s.state, version=2))
        with self.assertRaises(RuntimeError): self.run_one()
        self.assertEqual(self.s.queue, {'x':1})
        self.assertEqual(self.s.state.daily[B][1], Decimal('1.25'))
        self.s.before_publish = lambda: None
        self.run_one('lease-2')
        self.assertEqual(self.s.state.daily[B][1], Decimal('4.00'))
        self.assert_full()

    def test_small_batch_work(self):
        self.s = MemoryStore({str(i):fact('1.01',(A,)) for i in range(1000)})
        self.s.source['4'] = fact('2.02',(B,))
        self.s.enqueue('4')
        p = self.run_one()
        self.assertEqual(self.s.calls,1)
        self.assertEqual(p.recalculated_deals,1)
        self.assert_full()
        print('synthetic deal-builder calls: full=1000 incremental=1; date aggregation still scans facts')
