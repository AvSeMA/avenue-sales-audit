from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from dotenv import load_dotenv

from .api import AmoCRMClient
from .date_scope import (created_on_or_after, created_timestamp, start_timestamp,
                         CONTACT_BASE_START, ANALYTICS_START, minimal_contact,
                         HISTORICAL_BUSINESS_RESOURCES)
from .storage import PostgresStore, CapacityStop

OVERLAP_SECONDS = 300
DEFAULT_START_DATE = ANALYTICS_START
PHYSICAL_PIPELINE_ID = 379278
RELATED_BATCH_SIZE = 100
EVENTS_BATCH_SIZE = 10
CONTACT_CHATS_BATCH_SIZE = 100


class CollectionIncomplete(RuntimeError):
    """An upstream resource was unavailable; never report complete coverage."""



def entity_id(row: dict[str, Any]) -> str | None:
    value = row.get("id", row.get("talk_id", row.get("key")))
    return str(value) if value is not None else None


def _embedded_ids(lead: dict[str, Any], *names: str) -> set[str]:
    embedded = lead.get("_embedded") or {}
    result: set[str] = set()
    for name in names:
        values = embedded.get(name, []) or []
        if isinstance(values, dict):
            values = [values]
        for item in values:
            value = item.get("id") if isinstance(item, dict) else item
            if value is not None:
                result.add(str(value))
    return result


def lead_relations(leads: Iterable[dict[str, Any]]) -> dict[str, set[str]]:
    """IDs of the target deals and entities directly associated with them."""
    result = {"leads": set(), "contacts": set(), "companies": set(), "customers": set()}
    for lead in leads:
        lead_id = entity_id(lead)
        if lead_id:
            result["leads"].add(lead_id)
        result["contacts"].update(_embedded_ids(lead, "contacts"))
        result["companies"].update(_embedded_ids(lead, "companies", "company"))
        result["customers"].update(_embedded_ids(lead, "customers"))
        for field, target in (
            ("contact_id", "contacts"),
            ("company_id", "companies"),
            ("customer_id", "customers"),
        ):
            value = lead.get(field)
            if value is not None:
                result[target].add(str(value))
    return result


def resources(page_size: int) -> list[tuple[str, str, str, int]]:
    """Reference data plus all contacts created inside the requested date window."""
    return [
        ("contacts", "api/v4/contacts", "contacts", min(page_size, 250)),
        ("users", "api/v4/users", "users", min(page_size, 250)),
        ("lead_custom_fields", "api/v4/leads/custom_fields", "custom_fields", min(page_size, 250)),
        ("contact_custom_fields", "api/v4/contacts/custom_fields", "custom_fields", min(page_size, 250)),
    ]


async def collect_resource(
    api: AmoCRMClient,
    store: PostgresStore,
    name: str,
    path: str,
    collection: str,
    page_size: int,
    *,
    mode: str,
    cutoff: int | None = None,
    collected_rows: list[dict[str, Any]] | None = None,
) -> int:
    state = store.get_state(name) if mode == "incremental" and name != "talks" else None
    store.mark_started(name)
    params: dict[str, Any] = {}
    if mode == "incremental" and name != "talks":
        if state and state[1] and state[0] is not None:
            key = "created_at" if name == "events" else "updated_at"
            params[f"filter[{key}][from]"] = max(0, state[0] - OVERLAP_SECONDS)
    if cutoff is not None and name in {"contacts", "events"}:
        # Ask from one second before the inclusive boundary; the local check
        # below guarantees that records before the requested midnight are not saved.
        params["filter[created_at][from]"] = max(0, cutoff - 1)
    if name == "users":
        params["with"] = "role,group"
    elif name == "contacts":
        # No pipeline filter.  Ask the API for linked deal IDs so fields 14/35
        # can be populated without collecting those other deals into src_02.
        params["with"] = "leads"
    count = 0
    if name == "contacts" and cutoff is not None:
        params["filter[created_at][from]"] = start_timestamp(CONTACT_BASE_START) - 1
    async for rows in api.pages(path, collection, page_size=page_size, params=params):
        if name == "contacts" and cutoff is not None:
            older = [minimal_contact(row) for row in rows
                     if created_on_or_after(row, start_timestamp(CONTACT_BASE_START))
                     and not created_on_or_after(row, cutoff)]
            count += store.upsert_page("contacts_minimal", older)
        if cutoff is not None and name in {"contacts", "events"}:
            rows = [row for row in rows if created_on_or_after(row, cutoff)]
        if collected_rows is not None:
            collected_rows.extend(rows)
        count += store.upsert_page(name, rows)
    store.mark_complete(name)
    return count


async def collect_physical_leads(
    api: AmoCRMClient, store: PostgresStore, cutoff: int | None = None,
    *, saved_rows_out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Read target-pipeline IDs for history scope; persist only in-window deal cards."""
    store.mark_started("leads")
    leads: list[dict[str, Any]] = []
    params = {
        "filter[pipeline_id]": PHYSICAL_PIPELINE_ID,
        "with": "contacts,loss_reason,source_id",
    }
    async for rows in api.pages("api/v4/leads", "leads", page_size=250, params=params):
        eligible = [row for row in rows if cutoff is None or created_on_or_after(row, cutoff)]
        if eligible:
            store.upsert_page("leads", eligible)
            if saved_rows_out is not None:
                saved_rows_out.extend(eligible)
        leads.extend(rows)
    store.mark_complete("leads")
    return leads


async def collect_filtered(
    api: AmoCRMClient,
    store: PostgresStore,
    name: str,
    queries: list[tuple[str, str, dict[str, Any], int]],
    cutoff: int | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Collect related rows with bounded parallel ID batches and deduplicate them."""
    store.mark_started(name)
    seen: dict[str, dict[str, Any]] = {}
    count = 0
    incomplete = False
    parallelism = max(1, int(getattr(api, "max_concurrency", 1)))
    for path, collection, params, chunk_size in queries:
        # _ids and _contact_ids are local controls, never API query parameters.
        # Keep the original query intact: mutating _contact_ids inside the loop
        # used to make every batch after the first use the wrong filter.
        ids = list(params.get("_ids", []))
        base_params = {
            key: value for key, value in params.items()
            if key not in {"_ids", "_contact_ids"}
        }
        id_filter = "filter[contact_id][]" if params.get("_contact_ids") else "filter[entity_id][]"
        batches = [ids[offset : offset + chunk_size] for offset in range(0, len(ids), chunk_size)]
        for offset in range(0, len(batches), parallelism):
            window = batches[offset : offset + parallelism]
            def checkpoint(batch):
                return {"path":path,"collection":collection,"params":base_params,
                        "id_filter":id_filter,"ids":batch,"cutoff":cutoff}
            batch_complete = getattr(store,"batch_complete",None)
            if callable(batch_complete):
                window = [batch for batch in window if not batch_complete(name,checkpoint(batch))]
            if not window:
                continue

            async def fetch_batch(batch: list[str]) -> dict[str, dict[str, Any]]:
                batch_rows: dict[str, dict[str, Any]] = {}
                query_params = dict(base_params)
                query_params[id_filter] = batch
                if cutoff is not None and collection == "events":
                    query_params["filter[created_at][from]"] = max(0, cutoff - 1)
                page_size = 100 if collection == "events" else 250
                async for rows in api.pages(path, collection, page_size=page_size, params=query_params):
                    if cutoff is not None:
                        rows = [row for row in rows if created_on_or_after(row, cutoff)]
                    for row in rows:
                        if collection == "events" and (str(row.get("entity_type") or row.get("entity") or "").lower() not in {"lead", "contact"} or str(row.get("entity_id")) not in batch):
                            continue
                        key = entity_id(row)
                        if key is not None:
                            batch_rows[key] = row
                return batch_rows

            batch_results = await asyncio.gather(
                *(fetch_batch(batch) for batch in window), return_exceptions=True
            )
            window_rows = {}
            for result in batch_results:
                if isinstance(result, dict):
                    window_rows.update(result)
            if window_rows:
                count += store.upsert_page(name, list(window_rows.values()))
                seen.update(window_rows)
            mark_batch = getattr(store,"mark_batch_complete",None)
            if callable(mark_batch):
                for batch,result in zip(window,batch_results):
                    if isinstance(result,dict):
                        mark_batch(name,checkpoint(batch))
            errors = [result for result in batch_results if isinstance(result, BaseException)]
            if errors:
                unavailable_talk_errors = [
                    error for error in errors
                    if name == "talks"
                    and "amoCRM HTTP 400:" in str(error)
                    and "Channel must be linked to your client" in str(error)
                ]
                other_errors = [error for error in errors if error not in unavailable_talk_errors]
                if other_errors:
                    raise other_errors[0]
                if unavailable_talk_errors:
                    incomplete = True
                    print(
                        "ПРЕДУПРЕЖДЕНИЕ: amoCRM /api/v4/talks пропущен: канал не подключён "
                        "к клиенту; сведения о сообщениях берутся только из других доступных API.",
                        file=sys.stderr,
                    )
            heartbeat = getattr(store, "heartbeat", None)
            if callable(heartbeat):
                heartbeat()
    rows = list(seen.values())
    if not incomplete:
        store.mark_complete(name)
    else:
        raise CollectionIncomplete('talks channel unavailable; collection incomplete')
    return count, rows


def related_queries(
    resource: str,
    relations: dict[str, set[str]],
    task_ids: set[str] | None = None,
) -> list[tuple[str, str, dict[str, Any], int]]:
    queries: list[tuple[str, str, dict[str, Any], int]] = []
    if resource in {"tasks", "tasks_notes", "task_types"}:
        return []
    elif resource == "events":
        for entity_type, ids in (
            ("lead", relations["leads"]),
            ("contact", relations["contacts"]),
        ):
            ordered = sorted(ids)
            if ordered:
                queries.append((
                    "api/v4/events", "events",
                    {"filter[entity]": entity_type, "_ids": ordered},
                    EVENTS_BATCH_SIZE,
                ))
    elif resource.endswith("_notes"):
        entity_type = resource.removesuffix("_notes")
        ids = relations[entity_type]
        ordered = sorted(ids)
        if ordered:
            queries.append((
                f"api/v4/{entity_type}/notes", "notes",
                {"_ids": ordered},
                RELATED_BATCH_SIZE,
            ))
    elif resource == "talks":
        leads = sorted(relations["leads"])
        contacts = sorted(relations["contacts"])
        for ids, params in (
            (leads, {"filter[entity_type]": "lead"}),
            (contacts, {"_contact_ids": True}),
        ):
            if ids:
                queries.append(("api/v4/talks", "talks", {**params, "_ids": ids}, RELATED_BATCH_SIZE))
    return queries


async def collect_pipeline_statuses(api: AmoCRMClient, store: PostgresStore) -> int:
    count = 0
    store.mark_started("pipelines")
    store.mark_started("pipeline_statuses")
    async for rows in api.pages("api/v4/leads/pipelines", "pipelines", page_size=250):
        selected = [row for row in rows if str(row.get("id")) == str(PHYSICAL_PIPELINE_ID)]
        count += store.upsert_page("pipelines", selected)
        statuses = []
        for pipeline in selected:
            for status in (pipeline.get("_embedded", {}).get("statuses") or []):
                status = dict(status)
                status["pipeline_id"] = pipeline.get("id")
                statuses.append(status)
        count += store.upsert_page("pipeline_statuses", statuses)
    store.mark_complete("pipeline_statuses")
    store.mark_complete("pipelines")
    return count


async def collect_contact_chats(
    api: AmoCRMClient, store: PostgresStore, contact_ids: set[str]
) -> int:
    """Collect exact chat-contact links only for contacts tied to target deals."""
    saved = 0
    store.mark_started('contact_chats')
    ordered = sorted(contact_ids)
    for offset in range(0, len(ordered), CONTACT_CHATS_BATCH_SIZE):
        batch = ordered[offset : offset + CONTACT_CHATS_BATCH_SIZE]
        checkpoint = {'path':'api/v4/contacts/chats','ids':batch}
        complete = getattr(store,'batch_complete',None)
        if callable(complete) and complete('contact_chats',checkpoint):
            continue
        try:
            async for rows in api.pages(
                "api/v4/contacts/chats", "chats", page_size=250,
                params={"contact_id": batch},
            ):
                saved += store.upsert_page("contact_chats", rows)
        except Exception as exc:
            if "amoCRM HTTP 400:" in str(exc) and "Channel must be linked to your client" in str(exc):
                print(
                    "ПРЕДУПРЕЖДЕНИЕ: amoCRM /api/v4/contacts/chats недоступен: "
                    "канал не подключён к клиенту; остальные разделы продолжают собираться.",
                    file=sys.stderr,
                )
                raise CollectionIncomplete("contact chats channel unavailable") from None
            raise
        mark_batch = getattr(store,"mark_batch_complete",None)
        if callable(mark_batch):
            mark_batch("contact_chats",checkpoint)
        heartbeat = getattr(store, "heartbeat", None)
        if callable(heartbeat):
            heartbeat()
    store.mark_complete('contact_chats')
    return saved


async def collect_all(
    api: AmoCRMClient, store: PostgresStore, mode: str, cutoff: int | None = None
) -> dict[str, int]:
    # Pipeline-specific leads are fetched first to establish the exact ID scope.
    saved_leads: list[dict[str, Any]] = []
    leads = await collect_physical_leads(api, store, cutoff, saved_rows_out=saved_leads)
    # Discover older leads with events in the analytics period; do not retain
    # every old pipeline card merely because it was returned by the API.
    if cutoff is not None:
        old = {entity_id(row): row for row in leads
               if not created_on_or_after(row, cutoff) and entity_id(row)}
        qualifying = set()
        for ids in [list(old)[i:i + EVENTS_BATCH_SIZE]
                    for i in range(0, len(old), EVENTS_BATCH_SIZE)]:
            async for events in api.pages("api/v4/events", "events", page_size=100,
                    params={"filter[entity]": "lead", "filter[entity_id][]": ids,
                            "filter[created_at][from]": cutoff - 1}):
                for event in events:
                    if (created_on_or_after(event, cutoff)
                            and event.get("type") == "lead_status_changed"
                            and str(event.get("entity_id")) in ids):
                        qualifying.add(str(event["entity_id"]))
        selected = [old[key] for key in sorted(qualifying)]
        store.upsert_page("leads", selected)
        saved_leads.extend(selected)
    historical = lead_relations(saved_leads)
    relations = lead_relations(saved_leads)
    contact_rows: list[dict[str, Any]] = []

    base_jobs = []
    for name, path, collection, page_size in resources(250):
        base_jobs.append((name, collect_resource(
            api, store, name, path, collection, page_size,
            mode=mode, cutoff=cutoff,
            collected_rows=contact_rows if name == "contacts" else None,
        )))
    base_results = await asyncio.gather(*(job for _, job in base_jobs), return_exceptions=True)
    failures = [
        (name, result) for (name, _), result in zip(base_jobs, base_results)
        if isinstance(result, BaseException)
    ]
    if failures:
        raise RuntimeError("Сбор справочников завершился с ошибками: " + ", ".join(
            f"{name}: {error}" for name, error in failures
        ))
    # Business histories, notes, chat links and talks cover every contact in the
    # requested date window, including clients without a target-pipeline deal.
    relations["contacts"].update(
        value for row in contact_rows if (value := entity_id(row)) is not None
    )
    results: dict[str, int] = {"leads": len(saved_leads)}
    results.update({name: int(result) for (name, _), result in zip(base_jobs, base_results)})

    # Load small lookup tables before histories so dual-column references can
    # receive an exact display label from the approved typed source tables.
    results["pipelines_and_statuses"] = await collect_pipeline_statuses(api, store)
    event_types = await api.small_result("api/v4/events/types", "events_types")
    event_types = [row for row in event_types if "task" not in str(row.get("key") or row.get("type") or "").lower()]
    results["event_types"] = store.upsert_page("event_types", event_types)
    store.mark_complete("event_types")
    incomplete = []
    try:
        results["contact_chats"] = await collect_contact_chats(api, store, relations["contacts"])
    except CollectionIncomplete:
        incomplete.append("contact_chats")
    for resource in ("events", "leads_notes", "contacts_notes", "companies_notes",
                     "customers_notes", "talks"):
        try:
            count, _ = await collect_filtered(
                api, store, resource, related_queries(resource, relations), cutoff
            )
            results[resource] = count
        except CollectionIncomplete:
            incomplete.append(resource)

    # All available historical business information is collected even when one
    # upstream chat endpoint is unavailable; incomplete coverage is reported.
    for resource in sorted(HISTORICAL_BUSINESS_RESOURCES - {"contact_chats"}):
        try:
            count, _ = await collect_filtered(
                api, store, resource, related_queries(resource, historical), None
            )
            results["historical_" + resource] = count
        except CollectionIncomplete:
            incomplete.append("historical_" + resource)
    if incomplete:
        raise CollectionIncomplete("Incomplete upstream resources: " + ",".join(incomplete))
    return results


async def resume_talks(
    api: AmoCRMClient, store: PostgresStore, cutoff: int | None = None
) -> dict[str, int]:
    """Resume talks only; refresh the small deal scope to rebuild contact relations."""
    # Some pre-existing source_records have an empty raw_payload and no typed
    # contact links. Re-read only the target pipeline deal list to reconstruct
    # its exact relationships; contacts, tasks, lookups, events and notes are
    # not re-collected.
    saved_leads: list[dict[str, Any]] = []
    await collect_physical_leads(api, store, cutoff, saved_rows_out=saved_leads)
    leads = saved_leads
    if not leads:
        raise RuntimeError("Не найдено сохранённых в API сделок воронки «Физ. отдел» для продолжения")
    relations = lead_relations(leads)
    talks_count, _ = await collect_filtered(
        api, store, "talks", related_queries("talks", relations), cutoff
    )
    return {"talks": talks_count}


async def run(mode: str, env: dict[str, str] | None = None,
              resume_from: str | None = None) -> dict[str, int]:
    env = env or os.environ
    base_url = env.get("AMOCRM_BASE_URL", "").strip()
    token = env.get("AMOCRM_ACCESS_TOKEN", "").strip()
    db_url = env.get("DATABASE_URL", "").strip()
    if not base_url or not token or not db_url:
        raise ValueError("Заполните AMOCRM_BASE_URL, AMOCRM_ACCESS_TOKEN и DATABASE_URL в .env")
    start_date = env.get("AMOCRM_START_DATE", DEFAULT_START_DATE).strip() or DEFAULT_START_DATE
    if start_date < DEFAULT_START_DATE:
        raise ValueError(
            f"Граница загрузки не может быть раньше {DEFAULT_START_DATE} (Europe/Samara)"
        )
    cutoff = start_timestamp(start_date)
    schema = env.get("DB_SCHEMA", "public").strip()
    if schema != "public":
        raise ValueError("DB_SCHEMA должен быть public: сборщик не создаёт пользовательские схемы")
    if mode == "incremental":
        raise ValueError("Для incremental-сборки нужен утверждённый checkpoint; сейчас разрешён полный сбор")
    if mode not in {"auto", "full", "backfill"}:
        raise ValueError(f"Режим {mode!r} не поддерживается; разрешены auto, full, backfill")
    store = PostgresStore(db_url, schema, fill_missing=(mode == "backfill"))
    api = AmoCRMClient(
        base_url,
        token,
        requests_per_second=float(env.get("AMOCRM_REQUESTS_PER_SECOND", "6")),
        max_concurrency=int(env.get("AMOCRM_MAX_CONCURRENCY", "6")),
        timeout=float(env.get("HTTP_TIMEOUT_SECONDS", "60")),
    )
    try:
        store.install_schema()
        run_id = store.start_run(mode)
        effective_mode = mode
        if mode == "auto":
            probe = store.get_state("contacts")
            effective_mode = "incremental" if probe and probe[1] else "full"
        try:
            async with asyncio.timeout(float(env.get("AMOCRM_SOFT_TIMEOUT_SECONDS", "9600"))):
                if resume_from == "talks":
                    results = await resume_talks(api, store, cutoff)
                elif resume_from is not None:
                    raise ValueError("Unsupported resume stage")
                else:
                    results = await collect_all(api, store, effective_mode, cutoff)
        except CapacityStop as exc:
            store.finish_run(run_id, "partial", 0, {"reason": str(exc)})
            raise
        except CollectionIncomplete as exc:
            store.finish_run(run_id, "partial", 0, {"reason": str(exc)})
            raise
        except (TimeoutError, asyncio.CancelledError):
            store.finish_run(run_id, "partial", 0, {"reason": "interrupted"})
            raise
        except Exception:
            store.finish_run(run_id, "failed", 0, {"reason": "collector_error"})
            raise
        total = sum(results.values())
        store.finish_run(run_id, "succeeded", total, {
            "resources": results,
            "effective_mode": effective_mode,
            "start_date": start_date or None,
            "cutoff_timestamp": cutoff,
            "timezone": "Europe/Samara" if cutoff is not None else None,
        })
        return results
    finally:
        await api.close()
        store.close()


def main() -> None:
    load_dotenv(Path(__file__).parent / ".env")
    parser = argparse.ArgumentParser(description="Сбор исходных данных amoCRM API v4 в PostgreSQL")
    parser.add_argument("--mode", choices=("auto", "full", "backfill"), default="full")
    parser.add_argument("--start-date", default=DEFAULT_START_DATE,
                        help="Загружать только записи created_at с даты YYYY-MM-DD (Europe/Samara); default 2026-11-01")
    parser.add_argument("--resume-from", choices=("talks",), help="Продолжить сбор с указанного ресурса по уже сохранённым данным")
    args = parser.parse_args()
    try:
        if args.start_date:
            os.environ["AMOCRM_START_DATE"] = args.start_date
        result = asyncio.run(run(args.mode, resume_from=args.resume_from))
    except Exception as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print("Загрузка завершена. Записано строк по сущностям:")
    for key, value in sorted(result.items()):
        print(f"  {key}: {value}")
    print(f"Всего строк: {sum(result.values())}")
