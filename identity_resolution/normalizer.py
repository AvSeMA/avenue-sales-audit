from dataclasses import dataclass
from datetime import datetime, timezone
from collections.abc import Mapping
from zoneinfo import ZoneInfo
import re
from uuid import UUID

SAMARA = ZoneInfo('Europe/Samara')
UUID_PATTERN = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)


def uuid_value(value):
    if not isinstance(value, str) or not UUID_PATTERN.fullmatch(value.strip()):
        return None
    u = UUID(value.strip())
    return str(u) if u.int else None


def phone(value):
    if not isinstance(value, str) or not re.fullmatch(r'[+0-9 ()-]+', value):
        return None
    digits = re.sub(r'\D', '', value)
    if len(digits) == 11 and digits.startswith('8'):
        digits = '7' + digits[1:]
    if len(digits) == 10 and not value.startswith('+'):
        digits = '7' + digits
    return digits if 11 <= len(digits) <= 15 else None


def instant(value):
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)) or isinstance(value, str) and value.isdigit():
            value = datetime.fromtimestamp(float(value), timezone.utc)
        elif isinstance(value, str):
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(SAMARA)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def direction(value):
    if not isinstance(value, str):
        return None
    return {'call_in':'incoming','incoming':'incoming','inbound':'incoming','in':'incoming',
            'call_out':'outgoing','outgoing':'outgoing','outbound':'outgoing','out':'outgoing',
            'входящий':'incoming','исходящий':'outgoing'}.get(value.strip().lower())


def object_value(value):
    return value if isinstance(value, Mapping) else {}


def values(*items):
    return [v for v in items if v is not None and v != '']


def agreed(fn, *items):
    raw = values(*items)
    result = {fn(v) for v in raw}
    return (next(iter(result)), False) if len(result) == 1 and None not in result else (None, bool(raw))


@dataclass(frozen=True)
class Call:
    record_id: int
    uuid: str | None
    at: datetime | None
    direction: str | None
    customer: str | None
    gateway: str | None
    conflict: bool = False
    uuid_sources: tuple[str, ...] = ()
    uuid_claims: tuple[str, ...] = ()


def crm(row):
    raw = object_value(row.get('raw_payload'))
    note = object_value(row.get('note_raw_payload'))
    p, np = object_value(raw.get('params')), object_value(note.get('params'))
    typed = row.get('f_148_uuid_zvonka_telefonii')
    items = {'src_07.raw.params.uniq':p.get('uniq'), 'src_06.raw.params.uniq':np.get('uniq'),
             'src_07.raw.params.uuid':p.get('uuid'), 'src_06.raw.params.uuid':np.get('uuid'), 'src_07.f_148':typed}
    u, uc = agreed(uuid_value, *items.values())
    t, tc = agreed(instant, row.get('f_150_data_i_vremya_zvonka_at'), p.get('call_at'),p.get('started_at'),np.get('call_at'),np.get('started_at'))
    d, dc = agreed(direction, row.get('f_149_napravlenie_zvonka'), raw.get('note_type') if raw.get('note_type') != 'call' else None, note.get('note_type') if note.get('note_type') != 'call' else None)
    customer, pc = agreed(phone, row.get('f_151_nomer_telefona_klienta_normalized'),row.get('f_151_nomer_telefona_klienta_original'),p.get('phone'),p.get('client_phone'),np.get('phone'),np.get('client_phone'))
    gateway, gc = agreed(phone, p.get('gateway'), np.get('gateway'), raw.get('gateway'),note.get('gateway'))
    return Call(row['record_id'],u,t,d,customer,gateway,uc or tc or dc or gc or bool(row.get('note_conflict')),tuple(k for k,v in items.items() if uuid_value(v)),tuple(sorted({x for v in items.values() if (x:=uuid_value(v))})))


def pbx(row):
    raw = object_value(row.get('raw_payload'))
    u, uc = agreed(uuid_value,row.get('f_001_unikalnyy_identifikator_zvonka'),raw.get('uuid'))
    t, tc = agreed(instant,row.get('f_002_data_i_vremya_nachala_zvonka_at'),raw.get('start_stamp'))
    d, dc = agreed(direction,row.get('f_004_napravlenie_zvonka'),raw.get('accountcode'))
    customer, _ = agreed(phone, *(values(row.get('f_005_nomer_zvonyashchego'),raw.get('caller_id_number')) if d=='incoming' else values(row.get('f_007_nomer_poluchatelya'),raw.get('destination_number')) if d=='outgoing' else []))
    gateway, gc = agreed(phone,row.get('f_008_telefonnaya_liniya_normalized'),row.get('f_008_telefonnaya_liniya_original'),raw.get('gateway'))
    return Call(row['record_id'],u,t,d,customer,gateway,uc or tc or dc or gc,('src_33.uuid',) if u else (),tuple(sorted({x for v in (row.get('f_001_unikalnyy_identifikator_zvonka'),raw.get('uuid')) if (x:=uuid_value(v))})))
