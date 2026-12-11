"""Pure candidate validation; persistence must use an atomic database transaction."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Mapping, Sequence, Any
from .snapshot import input_fingerprint

@dataclass(frozen=True)
class CandidateManifest:
    expected_version: int
    history_start: date
    history_end: date
    watermark: datetime
    source_event_count: int
    fingerprint: str
    event_count: int
    service_count: int

def validate_candidate(*, expected_version: int, history_start: date,
                       history_end: date, watermark: datetime,
                       source_event_count: int, history_complete: bool,
                       events: Sequence[Mapping[str, Any]],
                       services: Sequence[Mapping[str, Any]]) -> CandidateManifest:
    if expected_version < 0 or history_start > history_end:
        raise ValueError("invalid version or coverage")
    if watermark.tzinfo is None or watermark.utcoffset() is None:
        raise ValueError("watermark must be timezone aware")
    if history_complete is not True or source_event_count <= 0:
        raise ValueError("blocked_missing_history")
    ids = set()
    keys = set()
    owners = {}
    for row in events:
        event_id = row["sales_event_id"]
        key = (row["deal_id"], row["event_type"])
        if event_id in ids or key in keys:
            raise ValueError("duplicate event")
        if row["data_version"] != expected_version + 1:
            raise ValueError("candidate version mismatch")
        if row["data_quality_status"] != "verified":
            raise ValueError("unverified candidate")
        if not history_start <= date.fromisoformat(str(row["event_date"])) <= history_end:
            raise ValueError("event outside coverage")
        ids.add(event_id)
        keys.add(key)
        owners[event_id] = row["deal_id"]
    service_keys = set()
    for row in services:
        key = (row["sales_event_id"], row["service_id"], row["service_role"])
        if key in service_keys or row["sales_event_id"] not in owners or owners[row["sales_event_id"]] != row["deal_id"]:
            raise ValueError("duplicate or orphan service")
        service_keys.add(key)
    fingerprint = input_fingerprint({
        "events": sorted(events, key=lambda row: row["sales_event_id"]),
        "services": sorted(services, key=lambda row: (row["sales_event_id"], row["service_id"], row["service_role"])),
    })
    return CandidateManifest(expected_version, history_start, history_end, watermark,
                             source_event_count, fingerprint, len(events), len(services))
