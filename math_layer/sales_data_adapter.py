"""Read amoCRM source tables from Supabase and feed the Sales math layer.

This module is deliberately fail-closed. It never writes to the database and
will not calculate a dashboard from missing deal keys or an incomplete stage
history. Use a dedicated restricted PostgreSQL login.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from .sales_history_coverage import reconcile_history
from typing import Any, Mapping, Sequence

from .calculations import Period
from .sales_dashboard import (
    SALES_COVERAGE_START,
    SalesDeal,
    SalesService,
    SalesStageEvent,
    SalesDashboardResult,
    compute_sales_dashboard,
)


PIPELINE_ID = "379278"
TABLES = {
    "deals": "src_02_amocrm_2_sdelki",
    "custom_fields": "src_03_amocrm_3_polzovatelskie_polya_kartochki_sd",
    "history": "src_04_amocrm_4_istoriya_izmeneniy_sdelok",
    "stage_dictionary": "src_12_amocrm_12_spravochnik_voronki_i_etapov",
}
class SalesDataUnavailable(RuntimeError):
    """The source snapshot cannot safely support the requested calculation."""


@dataclass(frozen=True)
class SalesSourceSnapshot:
    deals: tuple[Mapping[str, Any], ...]
    custom_fields: tuple[Mapping[str, Any], ...]
    history: tuple[Mapping[str, Any], ...]
    stage_dictionary: tuple[Mapping[str, Any], ...]
    source_identities: tuple[Mapping[str, Any], ...]
    publication_state: Mapping[str, Any]


class RestrictedPostgresReader:
    """Read approved sources in one read-only repeatable-read transaction."""

    def __init__(self, database_url: str):
        if not database_url:
            raise SalesDataUnavailable("MATH_DATABASE_URL is required")
        import psycopg
        from psycopg.rows import dict_row
        from urllib.parse import urlsplit, unquote
        u = urlsplit(database_url)
        host, user = u.hostname or "", unquote(u.username or "")
        ref = "yhiigmcaejbkeqprzyvi"
        if u.path != "/postgres" or u.port != 5432 or not ((host.endswith(".pooler.supabase.com") and user == "avenue_math_login."+ref) or (host == "db."+ref+".supabase.co" and user == "avenue_math_login")):
            raise SalesDataUnavailable("unexpected math database target")
        self.conn = psycopg.connect(host=host,port=5432,user=user,password=unquote(u.password or ""),dbname="postgres",sslmode="require",connect_timeout=12,row_factory=dict_row)
        try:
            self.conn.read_only = True
            self.conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            role = self.conn.execute("SELECT current_user AS role, rolbypassrls, rolsuper, rolcreatedb, rolcreaterole FROM pg_catalog.pg_roles WHERE rolname=current_user").fetchone()
            if role["role"] != "avenue_math_login" or any(role[k] for k in ("rolbypassrls","rolsuper","rolcreatedb","rolcreaterole")):
                raise SalesDataUnavailable("Unexpected math reader role")
        except Exception:
            self.conn.close()
            raise

    def close(self):
        self.conn.close()

    def select(self, table, *, schema="public", params=None):
        import psycopg
        from psycopg import sql
        params = dict(params or {})
        if schema == "public" and table in TABLES.values():
            if params != {"order": "record_id.asc"}:
                raise SalesDataUnavailable("Unsupported source query")
            query = sql.SQL("SELECT * FROM public.{} ORDER BY record_id").format(sql.Identifier(table))
        elif schema == "public" and table == "source_records":
            query = sql.SQL("SELECT record_id,section_id,record_kind,external_record_id,is_deleted,record_key FROM public.source_records WHERE section_id IN (2,3) AND record_kind='leads' ORDER BY record_id")
        elif schema == "analytics" and table == "sales_publication_state":
            query = sql.SQL("SELECT * FROM analytics.sales_publication_state WHERE state_id=1")
        else:
            raise SalesDataUnavailable("Source is not approved for math reader")
        try:
            return self.conn.execute(query).fetchall()
        except psycopg.Error as exc:
            raise SalesDataUnavailable(f"read failed: {schema}.{table} ({exc.sqlstate})") from exc


class ReadOnlyProjectionReader(RestrictedPostgresReader):
    """Use only the explicit protected SQL projections; never fall back to broken typed rows."""

    def select(self, table, *, schema="public", params=None):
        if schema=="public" and table in TABLES.values():
            if dict(params or {})!={"order":"record_id.asc"}:
                raise SalesDataUnavailable("Unsupported projection query")
            from psycopg import sql, Error
            view=next(key for key,name in TABLES.items() if name==table)
            try:
                return self.conn.execute(sql.SQL("SELECT * FROM avenue_sales_projection.{} ORDER BY record_id").format(sql.Identifier(view))).fetchall()
            except Error as exc:
                raise SalesDataUnavailable(f"approved projection unavailable: {view} ({exc.sqlstate})") from exc
        return super().select(table,schema=schema,params=params)


def load_sales_source_snapshot(reader: RestrictedPostgresReader) -> SalesSourceSnapshot:
    """Load only the approved amoCRM sources and current publication marker."""
    deals = reader.select(TABLES["deals"], params={"order": "record_id.asc"})
    custom_fields = reader.select(TABLES["custom_fields"], params={"order": "record_id.asc"})
    history = reader.select(TABLES["history"], params={"order": "record_id.asc"})
    stage_dictionary = reader.select(TABLES["stage_dictionary"], params={"order": "record_id.asc"})
    source_identities = reader.select(
        "source_records",
        params={
            "select": "record_id,section_id,record_kind,external_record_id,is_deleted",
            "record_kind": "eq.leads",
            "section_id": "in.(2,3)",
            "order": "record_id.asc",
        },
    )
    states = reader.select("sales_publication_state", schema="analytics", params={"state_id": "eq.1"})
    if not states:
        raise SalesDataUnavailable("analytics.sales_publication_state has no state_id=1 row")
    return SalesSourceSnapshot(
        tuple(deals), tuple(custom_fields), tuple(history), tuple(stage_dictionary),
        tuple(source_identities), states[0],
    )


def _dt(value: Any, field: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise SalesDataUnavailable(f"required timestamp {field} is absent or invalid")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SalesDataUnavailable(f"timestamp {field} has no timezone")
    return parsed


def _coverage_start(value: Any) -> datetime | None:
    """Parse either a DB date or timestamp as midnight Samara when date-only."""
    if value in (None, ""):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime(value.year, value.month, value.day, tzinfo=SALES_COVERAGE_START.tzinfo)
    if isinstance(value, str) and len(value) == 10:
        try:
            year, month, day = (int(part) for part in value.split("-"))
            return datetime(year, month, day, tzinfo=SALES_COVERAGE_START.tzinfo)
        except (TypeError, ValueError):
            return None
    try:
        return _dt(value, "history_start")
    except SalesDataUnavailable:
        return None


def _json_values(value: Any, fallback_id: Any = None) -> list[str]:
    """Read normalized multi-select values without guessing labels or IDs."""
    if value in (None, "") and fallback_id in (None, ""):
        return []
    candidate = value if value not in (None, "") else fallback_id
    if isinstance(candidate, list):
        items = candidate
    elif isinstance(candidate, str):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            return [candidate]
        items = parsed if isinstance(parsed, list) else [parsed]
    else:
        items = [candidate]
    result: list[str] = []
    for item in items:
        if isinstance(item, dict):
            item = item.get("id", item.get("value"))
        if item not in (None, ""):
            result.append(str(item))
    return result


def _identity_maps(rows: Sequence[Mapping[str, Any]]) -> tuple[dict[str, str], dict[str, str]]:
    internal_to_external: dict[str, str] = {}
    external_to_internal: dict[str, str] = {}
    for row in rows:
        internal = row.get("record_id")
        external = row.get("external_record_id")
        if row.get("section_id") == 3 and external in (None, ""):
            match = re.fullmatch(r"leads:([0-9]+)", str(row.get("record_key") or ""))
            external = match.group(1) if match else None
        if internal is None or external in (None, ""):
            continue
        key = str(external)
        internal_to_external[str(internal)] = key
        if row.get("section_id") == 2:
            external_to_internal[key] = str(internal)
    return internal_to_external, external_to_internal


def _values_at(
    current: Any,
    current_id: Any,
    *,
    deal_history: Sequence[Mapping[str, Any]],
    field_id: str,
    at: datetime,
) -> list[str]:
    """Reverse later CRM field edits to recover a multi-select at event time."""
    state = _json_values(current_id if current_id not in (None, "") else current)
    later_changes = []
    for row in deal_history:
        if str(row.get("f_095_id_izmenennogo_polzovatelskogo_pol") or "") != field_id:
            continue
        changed_at = row.get("f_085_data_i_vremya_izmeneniya_at")
        if changed_at and _dt(changed_at, "custom-field change timestamp") > at:
            later_changes.append(row)
    for row in sorted(later_changes, key=lambda item: _dt(item.get("f_085_data_i_vremya_izmeneniya_at"), "history timestamp"), reverse=True):
        before_id = row.get("f_096_predydushchee_znachenie_polya_id")
        before_value = row.get("f_096_predydushchee_znachenie_polya")
        state = _json_values(before_id if before_id not in (None, "") else before_value)
    return state


def _area_at(
    current: Any,
    *,
    deal_history: Sequence[Mapping[str, Any]],
    field_id: str,
    at: datetime,
) -> Any:
    """Reverse later area edits to recover the value at the sale event."""
    value = current
    later_changes = []
    for row in deal_history:
        if str(row.get("f_095_id_izmenennogo_polzovatelskogo_pol") or "") != field_id:
            continue
        changed_at = row.get("f_085_data_i_vremya_izmeneniya_at")
        if changed_at and _dt(changed_at, "area change timestamp") > at:
            later_changes.append(row)
    for row in sorted(later_changes, key=lambda item: _dt(item.get("f_085_data_i_vremya_izmeneniya_at"), "history timestamp"), reverse=True):
        value = row.get("f_096_predydushchee_znachenie_polya")
    return value


def _owner_at(deal_row: Mapping[str, Any], deal_history: Sequence[Mapping[str, Any]], at: datetime) -> str | None:
    """Rewind later owner transfers from the current deal owner to event time."""
    owner = deal_row.get("f_027_id_otvetstvennogo_menedzhera")
    owner = str(owner) if owner not in (None, "") else None
    later_changes = []
    times = set()
    for row in deal_history:
        old_owner = row.get("f_089_predydushchiy_otvetstvennyy_id")
        new_owner = row.get("f_090_novyy_otvetstvennyy_id")
        if old_owner in (None, "") and new_owner in (None, ""):
            if row.get("f_089_predydushchiy_otvetstvennyy") or row.get("f_090_novyy_otvetstvennyy"):
                return None
            continue
        changed_at = _dt(row.get("f_085_data_i_vremya_izmeneniya_at"), "owner change timestamp")
        if changed_at < at:
            continue
        # Same-second transfers cannot be ordered against a stage event
        # without an independently proven sequence.
        if changed_at == at or changed_at in times or old_owner in (None, "") or new_owner in (None, ""):
            return None
        times.add(changed_at)
        later_changes.append((changed_at, str(old_owner), str(new_owner)))
    for _, old_owner, new_owner in sorted(later_changes, reverse=True):
        if owner != new_owner:
            return None
        owner = old_owner
    return owner



def _projected_service_ids_at(row, column, present_key, *, deal_history, field_id, at):
    """Resolve only documented IDs. Unclassified free text and uncertain rewinds are not zero."""
    ids = _json_values(row.get(column+"_id"))
    if row.get(present_key) and not ids:
        return None
    if any(not ident.isdigit() for ident in ids):
        return None
    changes=[]
    for event in deal_history:
        if str(event.get("f_095_id_izmenennogo_polzovatelskogo_pol") or "")!=field_id:
            continue
        changed=_dt(event.get("f_085_data_i_vremya_izmeneniya_at"),"custom-field change timestamp")
        if changed==at:
            return None
        if changed>at:
            changes.append((changed,event))
    if len({t for t,_ in changes})!=len(changes):
        return None
    for _,event in sorted(changes,key=lambda pair:pair[0],reverse=True):
        before=_json_values(event.get("f_096_predydushchee_znachenie_polya_id"))
        after=_json_values(event.get("f_097_novoe_znachenie_polya_id"))
        if event.get("projection_ambiguous") or not event.get("projection_old_custom_present") or not event.get("projection_new_custom_present") or not before or not after or any(not v.isdigit() for v in before+after) or set(ids)!=set(after):
            return None
        ids=before
    return ids


def _projected_additional_text_at(row, *, deal_history, at, aliases):
    from .sales_methodology import classify_additional_services, normalize_label
    current = _json_values(row.get("f_045_dopolnitelnye_uslugi"))
    if row.get("projection_additional_present") and not current:
        return None
    changes = []
    for event in deal_history:
        if str(event.get("f_095_id_izmenennogo_polzovatelskogo_pol") or "") != "2302385":
            continue
        changed = _dt(event.get("f_085_data_i_vremya_izmeneniya_at"), "additional service timestamp")
        if changed == at:
            return None
        if changed > at:
            changes.append((changed,event))
    if len({t for t,_ in changes}) != len(changes):
        return None
    def normalized(values):
        return sorted(normalize_label(v) for v in values if normalize_label(v))
    for _,event in sorted(changes,key=lambda pair:pair[0],reverse=True):
        if event.get("projection_ambiguous"):
            return None
        old_text=event.get("f_096_predydushchee_znachenie_polya")
        new_text=event.get("f_097_novoe_znachenie_polya")
        # A present but unprojectable text value is unknown, not cleared.
        if (event.get("projection_old_custom_present") and old_text is None or
            event.get("projection_new_custom_present") and new_text is None):
            return None
        old=[] if old_text is None else [str(old_text)]
        new=[] if new_text is None else [str(new_text)]
        if normalized(current) != normalized(new):
            return None
        current=old
    return classify_additional_services(current, aliases)


def _validate_projected_history(history):
    for row in history:
        if "source_event_type" not in row:
            continue
        if row.get("projection_ambiguous"):
            raise SalesDataUnavailable("ambiguous event projection requires reconciliation")
        if not row.get("f_083_id_sobytiya_izmeneniya_sdelki") or not row.get("f_084_id_sdelki"):
            raise SalesDataUnavailable("invalid projected event identity")
        _dt(row.get("f_085_data_i_vremya_izmeneniya_at"),"projected event timestamp")
        if row.get("source_event_type")=="lead_status_changed" and (not row.get("f_088_novyy_etap_id") or not row.get("f_099_novaya_voronka_id")):
            raise SalesDataUnavailable("incomplete projected stage event")


def normalize_sales_deals(
    snapshot: SalesSourceSnapshot,
    *,
    stage_event_map: Mapping[str, str],
    history_complete: bool,
    _staging_coverage=None,
    additional_service_aliases: Mapping[str,str] | None = None,
) -> tuple[SalesDeal, ...]:
    """Map approved physical amoCRM tables to the math-layer input contract.

    Stage IDs must be supplied explicitly from the approved pipeline mapping;
    this function intentionally does not infer a business stage from a name.
    """
    if not stage_event_map:
        raise SalesDataUnavailable("stage_event_map is empty; map actual stage IDs to event types first")
    invalid_kinds = set(stage_event_map.values()) - {"booked", "completed", "won", "lost", "cancelled"}
    if invalid_kinds:
        raise ValueError(f"unsupported stage event types: {sorted(invalid_kinds)}")
    if not snapshot.history:
        raise SalesDataUnavailable("amoCRM deal history table is empty; first stage attainment cannot be proven")
    _validate_projected_history(snapshot.history)
    state = snapshot.publication_state
    history_start = _coverage_start(state.get("history_start"))
    if _staging_coverage is not None:
        history_start = _staging_coverage.start
        if not _staging_coverage.complete:
            raise SalesDataUnavailable("independent history reconciliation failed")
    if not history_complete or (_staging_coverage is None and state.get("status") not in {"ready", "published", "complete"}):
        raise SalesDataUnavailable(
            "sales publication is not marked complete; refusing to turn missing history into zero metrics "
            f"(status={state.get('status')!r})"
        )
    if history_start is None or history_start > SALES_COVERAGE_START:
        raise SalesDataUnavailable("published history does not cover the agreed start 2026-01-01 Europe/Samara")

    stages = {
        str(row.get("f_232_id_etapa"))
        for row in snapshot.stage_dictionary
        if str(row.get("f_230_id_voronki_fiz_otdel") or "") == PIPELINE_ID
        and row.get("f_232_id_etapa") not in (None, "")
    }
    unknown_stages = set(map(str, stage_event_map)) - stages
    if unknown_stages:
        raise SalesDataUnavailable(f"stage mapping contains IDs absent from pipeline {PIPELINE_ID}: {sorted(unknown_stages)}")

    internal_to_external, _ = _identity_maps(snapshot.source_identities)
    custom_by_deal: dict[str, Mapping[str, Any]] = {}
    for row in snapshot.custom_fields:
        internal = str(row.get("record_id", ""))
        external = internal_to_external.get(internal)
        if external:
            custom_by_deal[external] = row

    history_by_deal: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in snapshot.history:
        deal_id = row.get("f_084_id_sdelki")
        if deal_id not in (None, ""):
            history_by_deal[str(deal_id)].append(row)

    result: list[SalesDeal] = []
    blockers: list[str] = []
    candidate_rows = [
        row for row in snapshot.deals
        if row.get("f_022_id_sdelki") not in (None, "")
        and row.get("f_040_priznak_udaleniya_sdelki") is not True
    ]
    missing_pipeline = sum(1 for row in candidate_rows if row.get("f_025_id_voronki") in (None, ""))
    if candidate_rows and missing_pipeline == len(candidate_rows):
        raise SalesDataUnavailable(
            f"all {len(candidate_rows)} deal rows have an empty pipeline ID (field f_025); "
            "the adapter cannot select the approved Physical Department pipeline"
        )
    for row in snapshot.deals:
        if str(row.get("f_025_id_voronki") or "") != PIPELINE_ID or row.get("f_040_priznak_udaleniya_sdelki") is True:
            continue
        deal_id = row.get("f_022_id_sdelki")
        if deal_id in (None, ""):
            blockers.append("deal id")
            continue
        deal_id = str(deal_id)
        try:
            created_at = _dt(row.get("f_030_data_i_vremya_sozdaniya_sdelki_at"), "deal.created_at")
        except SalesDataUnavailable:
            blockers.append(f"created_at for deal {deal_id}")
            continue

        events: list[SalesStageEvent] = []
        raw_events = sorted(
            history_by_deal.get(deal_id, []),
            key=lambda item: (_dt(item.get("f_085_data_i_vremya_izmeneniya_at"), "history timestamp"), str(item.get("f_083_id_sobytiya_izmeneniya_sdelki") or "")),
        )
        for item in raw_events:
            if "source_event_type" in item and item.get("source_event_type")!="lead_status_changed":
                continue
            if item.get("f_099_novaya_voronka_id") not in (None,"",PIPELINE_ID):
                continue
            stage_id = item.get("f_088_novyy_etap_id")
            kind = stage_event_map.get(str(stage_id))
            at = item.get("f_085_data_i_vremya_izmeneniya_at")
            if not kind or not at:
                continue
            event_at = _dt(at, "stage event timestamp")
            events.append(SalesStageEvent(
                event_type=kind,
                at=event_at,
                responsible_id=_owner_at(row, raw_events, event_at),
                source_event_id=(str(item["f_083_id_sobytiya_izmeneniya_sdelki"])
                                 if item.get("f_083_id_sobytiya_izmeneniya_sdelki") not in (None, "") else None),
            ))

        field_row = custom_by_deal.get(deal_id)
        won_event = next((event for event in events if event.event_type == "won"), None)
        service_snapshot = None
        area_snapshot = None
        if field_row is not None and won_event is not None and history_complete:
            history_for_deal = history_by_deal.get(deal_id, [])
            if field_row.get("projection_v1"):
                primary_ids = _projected_service_ids_at(field_row,"f_044_osnovnaya_usluga","projection_primary_present",
                    deal_history=history_for_deal,field_id="2302383",at=won_event.at)
                additional_ids = _projected_additional_text_at(field_row,deal_history=history_for_deal,at=won_event.at,aliases=additional_service_aliases or {})
            else:
                primary_ids = _values_at(
                    field_row.get("f_044_osnovnaya_usluga"), field_row.get("f_044_osnovnaya_usluga_id"),
                    deal_history=history_for_deal, field_id="2302383", at=won_event.at,
                )
                additional_ids = _values_at(
                    field_row.get("f_045_dopolnitelnye_uslugi"), field_row.get("f_045_dopolnitelnye_uslugi_id"),
                    deal_history=history_for_deal, field_id="2302385", at=won_event.at,
                )
            if primary_ids is not None and additional_ids is not None:
                service_snapshot = tuple(
                    [SalesService(service_id=value, role="primary") for value in primary_ids]
                    + [SalesService(service_id=value, role="additional") for value in additional_ids]
                )
            area_snapshot = _area_at(
                field_row.get("f_047_ploshchad_pomeshcheniya"),
                deal_history=history_for_deal, field_id="1596476", at=won_event.at,
            )

        # Current src_03 values are used only after reversing all subsequent
        # edits against complete amoCRM event history.
        result.append(SalesDeal(
            deal_id=deal_id,
            pipeline_id=PIPELINE_ID,
            created_at=created_at,
            created_responsible_id=_owner_at(row, raw_events, created_at),
            current_budget=row.get("f_024_byudzhet_sdelki"),
            events=tuple(events),
            history_complete=history_complete,
            is_deleted=row.get("f_040_priznak_udaleniya_sdelki"),
            services_at_first_won=service_snapshot,
            service_snapshot_complete=service_snapshot is not None,
            area_m2_at_first_won=area_snapshot,
        ))
    if blockers:
        preview = ", ".join(blockers[:8])
        suffix = " …" if len(blockers) > 8 else ""
        raise SalesDataUnavailable(f"cannot build deal inputs: missing required source values: {preview}{suffix}")
    if not result:
        raise SalesDataUnavailable(f"no non-deleted deal rows found for pipeline {PIPELINE_ID}")
    if not any(deal.events for deal in result):
        raise SalesDataUnavailable("no mapped stage events were found for the selected pipeline")
    return tuple(result)


def compute_sales_dashboard_from_supabase(
    period: Period,
    *,
    stage_event_map: Mapping[str, str],
    history_complete: bool,
    reader: RestrictedPostgresReader | None = None,
    cancelled_mapping_confirmed: bool = True,
    additional_service_aliases: Mapping[str,str] | None = None,
) -> SalesDashboardResult:
    """Load the current source snapshot and invoke the existing math layer."""
    db = reader or ReadOnlyProjectionReader(os.environ.get("MATH_DATABASE_URL", ""))
    try:
        snapshot = load_sales_source_snapshot(db)
    finally:
        if reader is None:
            db.close()
    normalized = normalize_sales_deals(
        snapshot, stage_event_map=stage_event_map, history_complete=history_complete,
        additional_service_aliases=additional_service_aliases,
    )
    return compute_sales_dashboard(
        normalized,
        period,
        pipeline_id=PIPELINE_ID,
        cancelled_mapping_confirmed=cancelled_mapping_confirmed,
    )


def normalize_sales_deals_for_staging(snapshot: SalesSourceSnapshot, *,
        stage_event_map: Mapping[str, str], expected_event_ids: Sequence[str],
        history_start: datetime, history_end: datetime, manifest_complete: bool,
        additional_service_aliases: Mapping[str,str] | None = None):
    """Prepare unpublished facts only after independent exact-ID reconciliation.

    The manifest must cover all history needed to rewind the source snapshot,
    including events before the first reporting date where applicable.
    """
    coverage = reconcile_history(snapshot.history, expected_ids=expected_event_ids,
        start=history_start, end=history_end, manifest_complete=manifest_complete)
    if not coverage.complete:
        raise SalesDataUnavailable("independent CRM manifest does not match typed history")
    if any(_dt(row.get("f_085_data_i_vremya_izmeneniya_at"), "history timestamp") >= history_end
           for row in snapshot.history):
        raise SalesDataUnavailable("source history extends beyond verified snapshot cutoff")
    return normalize_sales_deals(snapshot, stage_event_map=stage_event_map,
        history_complete=True, _staging_coverage=coverage,
        additional_service_aliases=additional_service_aliases), coverage
