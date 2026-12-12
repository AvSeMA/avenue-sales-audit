"""Pure response SLA candidate; no external I/O or publication."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

SAMARA = ZoneInfo('Europe/Samara')
UTC = timezone.utc
LIMIT = Decimal(300)


def utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('timezone-aware datetime required')
    return value.astimezone(UTC)


@dataclass(frozen=True)
class Calendar:
    weekly: dict
    overrides: dict = field(default_factory=dict)
    approved: bool = False
    valid_from: date | None = None
    valid_to: date | None = None  # inclusive

    def windows(self, day):
        windows = sorted(self.overrides.get(day, self.weekly.get(day.weekday(), ())))
        previous = time.min
        for opening, closing in windows:
            if opening.tzinfo or closing.tzinfo or not previous <= opening < closing:
                raise ValueError('invalid or overlapping daily windows')
            previous = closing
            yield utc(datetime.combine(day, opening, SAMARA)), utc(datetime.combine(day, closing, SAMARA))

    def covers(self, start, end):
        return bool(self.approved and self.valid_from and self.valid_to and
                    self.valid_from <= utc(start).astimezone(SAMARA).date() <=
                    utc(end).astimezone(SAMARA).date() <= self.valid_to)


def working_seconds(start_at, end_at, calendar):
    start, end = utc(start_at), utc(end_at)
    if end < start:
        raise ValueError('reversed interval')
    day = start.astimezone(SAMARA).date()
    last = end.astimezone(SAMARA).date()
    total = timedelta()
    while day <= last:
        for left, right in calendar.windows(day):
            total += max(timedelta(), min(end, right) - max(start, left))
        day += timedelta(days=1)
    return Decimal(total.days * 86400 + total.seconds) + Decimal(total.microseconds) / 1000000


# Owner decision P1-08, 2026-12-12: weekdays 09:00–21:00; both weekend
# days are working. Exact weekend hours and the internal holiday calendar
# were not supplied. The preview assumes the same hours, but cannot classify SLA.
WEEKDAY_WINDOWS = ((time(9), time(21)),)
PROVISIONAL_WEEKEND_WINDOWS = WEEKDAY_WINDOWS
DEFAULT_CALENDAR = Calendar({d: WEEKDAY_WINDOWS if d < 5 else PROVISIONAL_WEEKEND_WINDOWS
                             for d in range(7)})


def company_calendar(*, valid_from=None, valid_to=None, overrides=None,
                     weekend_windows=None, internal_calendar_confirmed=False):
    """Activate only a bounded, explicitly attested company calendar.

    weekend_windows: {5: ((opening, closing), ...), 6: (...)}; explicit hours.
    overrides: {date: windows}; empty windows close a day, replacement windows
    model shortened days. An empty dict is valid only if explicitly attested.
    No statutory-holiday substitution or inferred historical effective date.
    """
    weekly = {d: WEEKDAY_WINDOWS for d in range(5)}
    if weekend_windows is not None:
        if set(weekend_windows) != {5, 6} or not all(weekend_windows[d] for d in (5, 6)):
            raise ValueError('explicit working windows required for both weekend days')
        weekly.update({d: tuple(weekend_windows[d]) for d in (5, 6)})
    else:
        weekly.update({d: PROVISIONAL_WEEKEND_WINDOWS for d in (5, 6)})
    if (valid_from is None) != (valid_to is None) or (valid_from is not None and valid_from > valid_to):
        raise ValueError('invalid calendar validity interval')
    if overrides is not None and (valid_from is None or any(not valid_from <= d <= valid_to for d in overrides)):
        raise ValueError('overrides require dates inside the validity interval')
    approved = bool(weekend_windows is not None and internal_calendar_confirmed is True
                    and overrides is not None and valid_from is not None)
    calendar = Calendar(weekly, {d: tuple(w) for d, w in (overrides or {}).items()},
                        approved, valid_from, valid_to)
    # Validate all window definitions even if their dates are not in a query.
    for d in range(7):
        list(Calendar(weekly).windows(date(2026, 12, 7) + timedelta(days=d)))
    for d in calendar.overrides:
        list(calendar.windows(d))
    return calendar


def attempt_sla_flag(coverage_status, attempt_status):
    """Registry f_125: only a confirmed first attempt, never live connection.

    An unobserved attempt has no confirmed performer; keep NULL and preserve
    no_response separately rather than assign a personal violation.
    """
    if coverage_status != 'complete':
        return None
    return {'met': True, 'breached': False}.get(attempt_status)


@dataclass(frozen=True)
class Event:
    record_id: int
    at: datetime
    channel_id: str
    stream: str
    kind: str  # inbound, attempt, response, ignored, uncertain
    manager_id: str | None = None  # verified actual performer, never CRM current owner
    deal_id: str | None = None
    contact_id: str | None = None


@dataclass(frozen=True)
class Link:
    left: int
    right: int
    status: str
    # True only after validating relation_type as episode-specific evidence.
    episode_relation_verified: bool = False


def message_kind(row, confirmed_manager_id, direction):
    """Direction and manager must come from verified source mapping, not guesses."""
    auto = row.get('f_026_priznak_avtomaticheskogo_soobshche')
    bulk = row.get('f_027_priznak_massovoy_rassylki')
    if direction not in ('inbound', 'outbound'):
        return 'uncertain'
    if auto is True or bulk is True:
        return 'ignored'
    if direction == 'inbound':
        return 'inbound' if auto is False and bulk is False else 'uncertain'
    if auto is not False or bulk is not False or not confirmed_manager_id:
        return 'uncertain'
    if row.get('f_025_oshibka_otpravki_soobshcheniya'):
        return 'uncertain'
    return 'response'


def build_episodes(events, links, *, calendar, as_of, data_version, coverage_status='incomplete'):
    """Complete coverage is an explicit upstream attestation for the whole interval."""
    if coverage_status not in ('complete', 'incomplete', 'no_data', 'unavailable') or not data_version:
        raise ValueError('invalid coverage or version')
    cutoff = utc(as_of)
    by_id = {}
    for event in events:
        if event.kind not in ('inbound', 'attempt', 'response', 'ignored', 'uncertain'):
            raise ValueError('unknown event kind')
        if utc(event.at) >= cutoff:
            continue
        key = (event.record_id, event.kind)
        if key in by_id and by_id[key] != event:
            raise ValueError('conflicting source record')
        by_id[key] = event
    confirmed, questionable = set(), set()
    for link in links:
        pair = frozenset((link.left, link.right))
        if link.status == 'confirmed' and link.episode_relation_verified:
            confirmed.add(pair)
        elif link.status != 'rejected':
            questionable.add(pair)
    confirmed -= questionable
    episodes = []
    def same(a, b):
        return bool(a.stream and a.channel_id not in ('', 'unknown') and
                    (a.channel_id, a.stream) == (b.channel_id, b.stream))
    for event in sorted(by_id.values(), key=lambda e: (utc(e.at), {'inbound': 0, 'attempt': 1, 'uncertain': 2, 'response': 3, 'ignored': 4}[e.kind], e.record_id)):
        if event.kind == 'ignored':
            continue
        matches = []
        for ep in episodes:
            if ep['response'] is not None:
                continue
            pairs = {frozenset((e.record_id, event.record_id)) for e in ep['incoming']}
            if pairs & questionable:
                ep['ambiguous'] = True
            if any(same(e, event) for e in ep['incoming']) or pairs & confirmed:
                matches.append(ep)
        if len(matches) > 1:
            for ep in matches:
                ep['ambiguous'] = True
            if event.kind != 'inbound':
                continue
            matches = []
        if event.kind == 'inbound':
            if matches:
                matches[0]['incoming'].append(event)
            else:
                episodes.append(dict(incoming=[event], attempt=None, response=None,
                                     ambiguous=any(event.record_id in p for p in questionable), uncertain=False))
        elif matches:
            ep = matches[0]
            if event.kind == 'uncertain' or not event.manager_id:
                ep['uncertain'] = True
                continue
            if ep['attempt'] is None:
                ep['attempt'] = event
            if event.kind == 'response':
                ep['response'] = event
    result = []
    for ep in episodes:
        first = ep['incoming'][0]
        attempt, response = ep['attempt'], ep['response']
        end = response.at if response else cutoff
        complete = (coverage_status == 'complete' and calendar.covers(first.at, end) and
                    all(e.stream and e.channel_id not in ('', 'unknown') for e in ep['incoming']) and
                    not ep['ambiguous'] and not ep['uncertain'])
        elapsed = working_seconds(first.at, end, calendar) if complete else None
        attempt_seconds = working_seconds(first.at, attempt.at, calendar) if complete and attempt else None
        status = ('ambiguous_excluded' if ep['ambiguous'] else 'unknown') if not complete else (
            ('met' if elapsed <= LIMIT else 'breached') if response else
            ('no_response' if elapsed > LIMIT else 'unknown'))
        attempt_status = ('met' if attempt_seconds <= LIMIT else 'breached') if attempt_seconds is not None else (
            'no_response' if complete and elapsed > LIMIT else 'unknown')
        effective_coverage = 'complete' if complete else (coverage_status if coverage_status in ('no_data','unavailable') else 'incomplete')
        result.append(dict(episode_id=sha256(str(first.record_id).encode()).hexdigest(),
            deal_id=first.deal_id, contact_id=first.contact_id, started_at=first.at,
            first_attempt_at=attempt.at if attempt else None,
            first_human_response_at=response.at if response else None,
            working_seconds=elapsed if response else None, attempt_working_seconds=attempt_seconds,
            manager_id=response.manager_id if response else None,
            attempt_manager_id=attempt.manager_id if attempt else None,
            channel_id=first.channel_id or 'unknown', sla_status=status, attempt_status=attempt_status,
            coverage_status=effective_coverage, attempt_sla_met=attempt_sla_flag(effective_coverage, attempt_status),
            data_version=data_version, source_record_ids=[e.record_id for e in ep['incoming']]))
    return result


def call_kinds(*, direction, manager_id, contacted, human_connection_verified):
    """Return normalized event types; response requires independently verified human connection.

    Caller must attach initiation and connection timestamps separately.
    """
    if direction == 'inbound':
        if contacted is False:
            return ('inbound',)
        if contacted is True and human_connection_verified is True and manager_id:
            return ('inbound', 'response')
        return ('inbound', 'uncertain')
    if direction == 'outbound' and manager_id:
        if contacted is False:
            return ('attempt',)
        if contacted is True and human_connection_verified is True:
            return ('attempt', 'response')
        return ('attempt', 'uncertain')
    return ('uncertain',)
