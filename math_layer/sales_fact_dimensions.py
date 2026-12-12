"""Enrich candidate facts using explicit CRM field and enum identities.

Historical custom dimensions are resolved at each event timestamp. Current
manager dictionary labels describe the historical manager ID, not current owner.
Unmapped fields, ambiguous changes and unknown labels remain null.
"""
from collections import defaultdict
from .sales_data_adapter import _dt, _json_values
from .sales_fact_staging import FactBatch

FIELDS = {
    "service_direction": "f_043_napravlenie_uslug",
    "premises_type": "f_046_tip_pomeshcheniya",
    "source": "f_065_otkuda_klient",
    "primary_service": "f_044_osnovnaya_usluga",
    "additional_service": "f_045_dopolnitelnye_uslugi",
}


def _id(value):
    return str(value) if value not in (None, "") else None


def _unique_labels(rows, key, label):
    values = defaultdict(set)
    for row in rows:
        k, v = key(row), label(row)
        if k and v:
            values[k].add(v)
    return {k: next(iter(v)) for k, v in values.items() if len(v) == 1}


def _at(row, column, field_id, history, at):
    if not field_id or row is None:
        return None
    ids = _json_values(row.get(column + "_id"))
    changes = []
    for change in history:
        if _id(change.get("f_095_id_izmenennogo_polzovatelskogo_pol")) != field_id:
            continue
        changed = _dt(change.get("f_085_data_i_vremya_izmeneniya_at"), "dimension change")
        if changed == at:
            return None
        if changed > at:
            changes.append((changed, change))
    if len({t for t, _ in changes}) != len(changes):
        return None
    for _, change in sorted(changes, key=lambda x: x[0], reverse=True):
        before = change.get("f_096_predydushchee_znachenie_polya_id")
        after = change.get("f_097_novoe_znachenie_polya_id")
        if before is None or after is None or set(ids) != set(_json_values(after)):
            return None
        ids = _json_values(before)
    return ids


def enrich_dimensions(batch, *, custom_by_deal, history_by_deal, employees,
                      field_dictionary, field_ids):
    """field_ids must be independently approved CRM field IDs, not registry numbers."""
    names = _unique_labels(employees,
        lambda r: _id(r.get("f_223_id_polzovatelya")),
        lambda r: r.get("f_224_imya_i_familiya_polzovatelya"))
    labels = _unique_labels(field_dictionary,
        lambda r: (_id(r.get("f_241_id_polya")), _id(r.get("f_249_id_dopustimogo_znacheniya_polya")))
            if r.get("f_241_id_polya") and r.get("f_249_id_dopustimogo_znacheniya_polya") else None,
        lambda r: r.get("f_250_nazvanie_dopustimogo_znacheniya_polya"))
    known_fields = {str(r["f_241_id_polya"]) for r in field_dictionary if r.get("f_241_id_polya")}
    approved = {k: str(v) for k,v in field_ids.items() if str(v) in known_fields}
    events, services = [], []
    for source in batch.events:
        row = dict(source)
        deal = row["deal_id"]
        row["manager_name"] = names.get(_id(row.get("manager_id")))
        for dim in ("service_direction", "premises_type", "source"):
            field = approved.get(dim)
            ids = _at(custom_by_deal.get(deal), FIELDS[dim], field,
                      history_by_deal.get(deal, ()), row["event_at"])
            ident = ids[0] if ids is not None and len(ids) == 1 else None
            row[dim+"_id"] = ident
            row[dim+"_name"] = labels.get((field, ident)) if ident else None
        row["primary_service_name"] = labels.get((approved.get("primary_service"), _id(row.get("primary_service_id"))))
        events.append(row)
    for source in batch.services:
        row = dict(source)
        field = approved.get("primary_service" if row["service_role"] == "primary" else "additional_service")
        row["service_name"] = labels.get((field, _id(row.get("service_id"))))
        services.append(row)
    coverage = dict(batch.coverage)
    coverage["dimension_nonnull_counts"] = {
        key: sum(row.get(key) is not None for row in events)
        for key in ("manager_name","primary_service_name","service_direction_id",
                    "service_direction_name","premises_type_id","premises_type_name",
                    "source_id","source_name","area_m2")
    }
    return FactBatch(batch.version, tuple(events), tuple(services), coverage)
