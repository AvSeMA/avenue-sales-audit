"""P1-02 candidate: pure incremental planning, independent of publication storage.

The caller must load an authoritative, consistent source snapshot. Missing source
coverage must raise, not be interpreted as a deleted deal. Publication storage
must implement P0-08 CAS and lease fencing in one transaction.
"""
from dataclasses import dataclass
from datetime import date
from typing import Callable, Mapping, Protocol


@dataclass(frozen=True)
class DealFacts:
    # Event dates are already normalized to Europe/Samara by the fact builder.
    events: tuple[tuple[date, object], ...]
    services: tuple[object, ...] = ()


@dataclass(frozen=True)
class Claim:
    deal_id: str
    revision: int
    owner: str


@dataclass(frozen=True)
class Snapshot:
    version: int
    facts: Mapping[str, DealFacts]
    daily: Mapping[date, object]


@dataclass(frozen=True)
class Plan:
    snapshot: Snapshot
    affected_dates: frozenset[date]
    recalculated_deals: int


Build = Callable[[str], DealFacts | None]
Aggregate = Callable[[date, tuple[tuple[str, DealFacts], ...]], object]


def plan_incremental(base: Snapshot, ids: tuple[str, ...], build: Build,
                     aggregate: Aggregate) -> Plan:
    """Rebuild each dirty deal, then every old OR new event date in full."""
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate dirty deal')
    facts = dict(base.facts)
    affected: set[date] = set()
    for deal_id in ids:
        old = facts.pop(deal_id, None)
        if old is not None:
            affected.update(day for day, _ in old.events)
        new = build(deal_id)
        if new is not None:
            facts[deal_id] = new
            affected.update(day for day, _ in new.events)
    # Index affected dates in one pass; aggregate sees ALL deals on each date.
    buckets = {day: [] for day in affected}
    for deal_id, fact in sorted(facts.items()):
        for day in {d for d, _ in fact.events} & affected:
            buckets[day].append((deal_id, fact))
    daily = dict(base.daily)
    for day, rows in buckets.items():
        daily.pop(day, None)
        if rows:
            daily[day] = aggregate(day, tuple(rows))
    return Plan(Snapshot(base.version + 1, facts, daily), frozenset(affected), len(ids))


def full_rebuild(version: int, ids: tuple[str, ...], build: Build,
                 aggregate: Aggregate) -> Snapshot:
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate deal')
    facts = {}
    for key in sorted(ids):
        fact = build(key)
        if fact is not None:
            facts[key] = fact
    dates = {day for fact in facts.values() for day, _ in fact.events}
    daily = {day: aggregate(day, tuple((key, fact) for key, fact in facts.items()
                                     if any(d == day for d, _ in fact.events)))
             for day in dates}
    return Snapshot(version, facts, daily)


class Store(Protocol):
    def claim(self, limit: int, owner: str) -> tuple[Claim, ...]: ...
    def read(self, claims: tuple[Claim, ...]) -> tuple[Snapshot, Build]: ...
    def publish(self, expected: int, plan: Plan, claims: tuple[Claim, ...]) -> None:
        """Atomically fence leases, CAS version, publish facts+mart, and ack revisions."""
        ...
    def retry(self, claims: tuple[Claim, ...]) -> None: ...


def run_batch(store: Store, limit: int, owner: str, aggregate: Aggregate) -> Plan | None:
    if not 1 <= limit <= 1000 or not owner:
        raise ValueError('invalid batch or owner')
    claims = store.claim(limit, owner)
    if not claims:
        return None
    try:
        base, build = store.read(claims)
        plan = plan_incremental(base, tuple(c.deal_id for c in claims), build, aggregate)
        store.publish(base.version, plan, claims)
        return plan
    except Exception:
        store.retry(claims)
        raise
