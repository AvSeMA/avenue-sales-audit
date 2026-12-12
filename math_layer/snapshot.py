"""Deterministic metadata for recalculable math-layer runs (spec rule A4)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping

from .calculations import CALCULATION_VERSION, CalculationResult, Period


def _json_value(value: Any) -> Any:
    if is_dataclass(value):
        return _json_value(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): _json_value(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        normalized = [_json_value(item) for item in value]
        return sorted(normalized, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("snapshot timestamps must be timezone-aware")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unsupported snapshot input type: {type(value).__name__}")


def input_fingerprint(input_facts: Any) -> str:
    """SHA-256 of canonical JSON; callers must supply stable record ordering."""
    canonical = json.dumps(
        _json_value(input_facts),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class MathSnapshot:
    period_start: datetime
    period_end: datetime
    as_of: datetime
    algorithm_version: str
    input_fingerprint: str
    metrics: Mapping[str, CalculationResult]

    def to_payload(self) -> dict[str, Any]:
        return _json_value(self)


def build_snapshot(
    *,
    period: Period,
    as_of: datetime,
    input_facts: Any,
    metrics: Mapping[str, CalculationResult],
) -> MathSnapshot:
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    return MathSnapshot(
        period_start=period.start,
        period_end=period.end,
        as_of=as_of,
        algorithm_version=CALCULATION_VERSION,
        input_fingerprint=input_fingerprint(input_facts),
        metrics=dict(metrics),
    )


# Independent full rebuild for P1-02 comparison; existing metadata API unchanged.
from .incremental import full_rebuild as full_sales_rebuild
