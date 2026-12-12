"""P1-05 isolated matcher. No network, audio, transcript or DB writes."""
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import json
import re

ZONE = ZoneInfo('Europe/Samara')
TIME_TOLERANCE = 60
DURATION_TOLERANCE = 5
METHOD = 'summari_pbx_v1'


def ident(value):
    return str(value).strip() if value is not None and not isinstance(value, (bool, dict, list)) else ''


def phone(value):
    s = re.sub(r'[\s()+-]', '', ident(value))
    if not s.isascii() or not s.isdigit():
        return ''
    if len(s) == 11 and s.startswith('8'):
        s = '7' + s[1:]
    return s if len(s) == 11 and s.startswith('7') else ''


def direction(value):
    return {'in': 'in', 'incoming': 'in', 'call_in': 'in', 'входящий': 'in',
            'out': 'out', 'outgoing': 'out', 'call_out': 'out', 'исходящий': 'out'}.get(ident(value).lower(), '')


def moment(value):
    try:
        if isinstance(value, str) and ('T' in value or ' ' in value):
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if not isinstance(value, datetime):
            return None
        return (value if value.tzinfo else value.replace(tzinfo=ZONE)).astimezone(ZONE)
    except (ValueError, OverflowError):
        return None


def seconds(value):
    return value if type(value) is int and value >= 0 else None


def crm_bridge(row):
    raw = row.get('raw_payload') or {}
    params = raw.get('params') or {}
    return ident(raw.get('id')), ident(params.get('uniq'))


def match(summari, crm, pbx):
    """Full snapshot required for reciprocal uniqueness. Rows are canonical source rows.
    Summari optional phone/direction must come from verified metadata, not transcript.
    CRM rows contain raw_payload from sections 6/7; PBX rows use src_33 columns.
    """
    for rows in (summari, crm, pbx):
        ids = [r['record_id'] for r in rows]
        if len(set(ids)) != len(ids):
            raise ValueError('duplicate input record_id')
    notes, uuids, phones = defaultdict(list), defaultdict(list), defaultdict(list)
    for c in crm:
        note, uuid = crm_bridge(c)
        if note and uuid:
            notes[note].append(c)
    for p in pbx:
        uuid = ident(p.get('f_001_unikalnyy_identifikator_zvonka'))
        if uuid:
            uuids[uuid].append(p)
        d = direction(p.get('f_004_napravlenie_zvonka'))
        number = phone(p.get('f_005_nomer_zvonyashchego' if d == 'in' else 'f_007_nomer_poluchatelya'))
        if d and number:
            phones[(d, number)].append(p)
    results = []
    for s in summari:
        raw = s.get('f_011_raw_payload') or {}
        fields = raw.get('fields') or {}
        note_ids = {ident(v) for v in (s.get('f_002_note_id'), raw.get('note_id'), fields.get('ID заметки')) if ident(v)}
        bridges = [c for n in note_ids for c in notes[n]]
        candidates = {}
        if bridges or len(note_ids) > 1:
            bridge_uuids = {crm_bridge(c)[1] for c in bridges}
            for u in bridge_uuids:
                for p in uuids[u]:
                    candidates[p['record_id']] = {'pbx_record_id': p['record_id'], 'crm_record_ids': sorted(c['record_id'] for c in bridges if crm_bridge(c)[1] == u)}
            # src_06 and src_07 may be two projections of the same note, never two notes.
            counts = Counter(c['section_id'] for c in bridges)
            entity = ident(s.get('f_003_entity_id'))
            conflict = any(entity and ident(c['raw_payload'].get('entity_id')) != entity for c in bridges)
            unique = len(note_ids) == len(bridge_uuids) == len(candidates) == 1 and max(counts.values(), default=0) == 1 and not conflict
            status = 'confirmed' if unique else 'ambiguous' if candidates or conflict or len(note_ids)>1 or len(bridge_uuids)>1 else 'unresolved'
            method = 'direct_note_uniq'
        else:
            d = direction(s.get('direction'))
            number = phone(s.get('phone'))
            start = moment(s.get('f_005_call_at_at'))
            duration = seconds(s.get('f_006_duration_sec'))
            if d and number and start is not None and duration is not None:
                for p in phones[(d, number)]:
                    t = moment(p.get('f_002_data_i_vremya_nachala_zvonka_at'))
                    length = seconds(p.get('f_010_prodolzhitelnost_razgovora'))
                    if t is None or length is None:
                        continue
                    dt, dd = abs((t-start).total_seconds()), abs(length-duration)
                    if dt <= TIME_TOLERANCE and dd <= DURATION_TOLERANCE:
                        candidates[p['record_id']] = {'pbx_record_id': p['record_id'], 'time_delta_sec': dt, 'duration_delta_sec': dd}
            status = 'ambiguous' if len(candidates)>1 else 'candidate' if candidates else 'unresolved'
            method = 'heuristic'
        results.append({'summari_record_id': s['record_id'], 'status': status, 'method': method,
                        'evidence': {'candidates': [candidates[k] for k in sorted(candidates)], 'timezone': str(ZONE), 'time_tolerance_sec': TIME_TOLERANCE, 'duration_tolerance_sec': DURATION_TOLERANCE}})
    reverse = Counter(c['pbx_record_id'] for r in results if r['method']=='direct_note_uniq' for c in r['evidence']['candidates'])
    for r in results:
        if r['status']=='confirmed' and reverse[r['evidence']['candidates'][0]['pbx_record_id']]>1:
            r['status']='ambiguous'
            r['evidence']['reverse_collision']=True
    return results


def report(results):
    counts = Counter(r['status'] for r in results)
    total = len(results)
    direct = sum(r['method']=='direct_note_uniq' for r in results)
    return {**{k: counts[k] for k in ('confirmed','candidate','ambiguous','unresolved')}, 'total': total,
            'direct_share': direct/total if total else None, 'heuristic_share': (total-direct)/total if total else None}


def project_confirmed(r, crm, pbx):
    """Project only proven fields; missing historical context is not fabricated."""
    if r['status'] != 'confirmed':
        raise ValueError('only confirmed links can be enriched')
    c = r['evidence']['candidates'][0]
    rows = [crm[i] for i in c['crm_record_ids']]
    u = {crm_bridge(row)[1] for row in rows}
    p = pbx[c['pbx_record_id']]
    if len(u) != 1 or next(iter(u)) != ident(p.get('f_001_unikalnyy_identifikator_zvonka')):
        raise ValueError('bridge no longer valid')
    a = {'f_016_pbx_uuid': next(iter(u))}
    numbers = {ident(row['raw_payload']['params'].get('phone') or row['raw_payload']['params'].get('client_phone')) for row in rows}
    numbers.discard('')
    if len(numbers) == 1:
        n = next(iter(numbers))
        a.update(f_012_client_phone_original=n, f_012_client_phone_normalized=phone(n) or None, f_013_normalized_phone_original=n, f_013_normalized_phone_normalized=phone(n) or None)
    mapping = {
        'f_034_direction': 'f_004_napravlenie_zvonka',
        'f_034_direction_id': 'f_004_napravlenie_zvonka_id',
        'f_035_caller': 'f_005_nomer_zvonyashchego',
        'f_035_caller_id': 'f_005_nomer_zvonyashchego_id',
        'f_036_callee': 'f_007_nomer_poluchatelya',
        'f_036_callee_id': 'f_007_nomer_poluchatelya_id',
        'f_039_start_at_at': 'f_002_data_i_vremya_nachala_zvonka_at',
        'f_039_start_at_date': 'f_002_data_i_vremya_nachala_zvonka_date',
        'f_040_end_at_at': 'f_003_data_i_vremya_okonchaniya_zvonka_at',
        'f_040_end_at_date': 'f_003_data_i_vremya_okonchaniya_zvonka_date',
        'f_041_talk_time': 'f_010_prodolzhitelnost_razgovora',
        'f_042_answered_at_at': 'f_022_vremya_otveta_sotrudnika_at',
        'f_042_answered_at_date': 'f_022_vremya_otveta_sotrudnika_date',
        'f_043_hangup_cause': 'f_011_prichina_zaversheniya_zvonka',
        'f_043_hangup_cause_id': 'f_011_prichina_zaversheniya_zvonka_id',
        'f_047_pbx_events': 'f_017_vse_vnutrennie_sobytiya_zvonka',
    }
    b = {dest: p.get(src) for dest, src in mapping.items()}
    # contacted is not a documented synonym for NOT is_missed. Do not infer.
    return a, b


def mock_upsert(results, links, derived, crm=(), pbx=()):
    """Replace this resolver's complete mock snapshot; no live writer is enabled."""
    crm = {r['record_id']: r for r in crm}
    pbx = {r['record_id']: r for r in pbx}
    next_links, next_derived = {}, {}
    for r in results:
        sid = r['summari_record_id']
        for c in r['evidence']['candidates']:
            pid = c['pbx_record_id']
            next_links[(sid,pid,METHOD)] = r
            if r['status']=='confirmed':
                a,b = project_confirmed(r, crm, pbx)
                next_derived[(27,sid)] = a
                next_derived[(28,sid)] = b
    links.clear(); links.update(next_links)
    derived.clear(); derived.update(next_derived)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', required=True)
    parser.add_argument('--fixture', required=True)
    args = parser.parse_args()
    try:
        with open(args.fixture, encoding='utf-8') as f:
            data = json.load(f)
        print(json.dumps(report(match(data['summari'],data['crm'],data['pbx'])),sort_keys=True))
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        raise SystemExit('invalid input snapshot') from None


if __name__ == '__main__':
    main()
