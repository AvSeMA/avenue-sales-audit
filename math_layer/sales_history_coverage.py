"""Compare typed history with an independently collected CRM event manifest."""
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Mapping, Any

@dataclass(frozen=True)
class Coverage:
    start: datetime
    end: datetime
    expected_count: int
    actual_count: int
    missing_count: int
    unexpected_count: int
    duplicate_count: int
    complete: bool

def reconcile_history(rows: Iterable[Mapping[str, Any]], *,
                      expected_ids: Iterable[str], start: datetime, end: datetime,
                      manifest_complete: bool) -> Coverage:
    """Manifest must come from completed CRM pagination, not the typed table."""
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("invalid coverage interval")
    expected = list(expected_ids)
    if any(not isinstance(i,str) or not i.strip() for i in expected):
        raise ValueError("invalid manifest event ID")
    actual = []
    for row in rows:
        at = row.get("f_085_data_i_vremya_izmeneniya_at")
        eid = row.get("f_083_id_sobytiya_izmeneniya_sdelki")
        if isinstance(at,str):
            at = datetime.fromisoformat(at.replace("Z","+00:00"))
        if not isinstance(at,datetime) or at.utcoffset() is None or not eid:
            raise ValueError("invalid history event")
        if start <= at < end:
            actual.append(str(eid))
    e,a = set(expected),set(actual)
    duplicates = len(actual)-len(a)+len(expected)-len(e)
    missing,unexpected = len(e-a),len(a-e)
    return Coverage(start,end,len(e),len(a),missing,unexpected,duplicates,
                    bool(manifest_complete and e and not (missing or unexpected or duplicates)))
