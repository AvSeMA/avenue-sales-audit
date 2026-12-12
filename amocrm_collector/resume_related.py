"""Resume a completed base collection without re-writing directory rows.

The recovered scope is auditable but not a proof of exact original API scope.
Keep the run partial until an independent source reconciliation is available.
No tasks, no direct history changes, no privileged database credentials.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone

from .api import AmoCRMClient
from .app import (CollectionIncomplete, collect_contact_chats, collect_filtered,
                  lead_relations, related_queries, PHYSICAL_PIPELINE_ID)
from .date_scope import start_timestamp, HISTORICAL_BUSINESS_RESOURCES
from .storage import PostgresStore

BASE_STAGES = ("leads","contacts","users","lead_custom_fields",
               "contact_custom_fields","pipelines","pipeline_statuses","event_types")

def recover_scope(store, prior_id, cutoff):
    prior = store.lock_conn.execute(
        "SELECT status,details FROM public.ingestion_runs WHERE run_id=%s AND lower(source_name)='amocrm'",
        (prior_id,)).fetchone()
    if not prior or prior[0] != "partial" or prior[1].get("mode") != "full" or prior[1].get("start_date") != store.start_date:
        raise RuntimeError("recovery requires matching partial full run")
    cycle = int(prior[1]["cycle_id"])
    prefix = f"full:{store.start_date}:"
    # Verify the original completed base-stage markers before recovering.
    for stage in BASE_STAGES:
        row=store.lock_conn.execute(
            "SELECT checkpoint_value FROM public.ingestion_checkpoints WHERE source_name='amocrm' AND stream_name=%s",
            (prefix+stage,)).fetchone()
        if not row:
            raise RuntimeError("missing base-stage checkpoint")
        mark=json.loads(row[0])
        if mark.get("status")!="complete" or mark.get("run_id")!=prior_id:
            raise RuntimeError("base-stage checkpoint mismatch")
    leads=store.conn.execute(
        "SELECT raw_payload FROM public.source_records WHERE section_id=2 AND record_kind='leads' "
        "AND analysis_run_id IS NULL AND raw_payload->>'pipeline_id'=%s "
        "AND raw_payload->>'id'=external_record_id AND is_deleted IS NOT TRUE ORDER BY external_record_id",
        (str(PHYSICAL_PIPELINE_ID),)).fetchall()
    contacts=store.conn.execute(
        "SELECT external_record_id FROM public.source_records WHERE section_id=1 AND record_kind='contacts' "
        "AND analysis_run_id IS NULL AND source_created_at>=%s AND raw_payload->>'id'=external_record_id "
        "AND is_deleted IS NOT TRUE ORDER BY external_record_id",
        (datetime.fromtimestamp(cutoff,timezone.utc),)).fetchall()
    store.conn.commit()
    historical=lead_relations(row[0] for row in leads)
    current={name:set(ids) for name,ids in historical.items()}
    current["contacts"].update(str(row[0]) for row in contacts)
    if not current["leads"] or not current["contacts"]:
        raise RuntimeError("recovered scope empty")
    return cycle,current,historical

def event_batch_keys(store, relations, cutoff):
    result=set()
    for path,collection,params,chunk in related_queries("events",relations):
        ids=list(params["_ids"])
        base={k:v for k,v in params.items() if k not in {"_ids","_contact_ids"}}
        for off in range(0,len(ids),chunk):
            query={"path":path,"collection":collection,"params":base,
                   "id_filter":"filter[entity_id][]","ids":ids[off:off+chunk],"cutoff":cutoff}
            result.add(store.batch_key("events",query))
    return result

async def run():
    prior_id=int(os.environ["AMOCRM_RESUME_RUN_ID"])
    store=PostgresStore(os.environ["DATABASE_URL"],"public")
    api=None
    run_id=None
    try:
        cutoff=start_timestamp(store.start_date)
        cycle,relations,historical=recover_scope(store,prior_id,cutoff)
        # Match the historical checkpoint namespace, and verify that every
        # previously committed event batch is still in the recovered scope.
        store.mode="full"
        store.cycle_id=cycle
        prefix=f"full:{store.start_date}:batch:{cycle}:events:"
        completed={row[0] for row in store.lock_conn.execute(
            "SELECT stream_name FROM public.ingestion_checkpoints WHERE source_name='amocrm' "
            "AND stream_name LIKE %s AND checkpoint_value='complete'",(prefix+"%",)).fetchall()}
        expected=event_batch_keys(store,relations,cutoff)
        if not completed.issubset(expected):
            print(f"CHECKPOINT_MISMATCH: matched={len(completed & expected)} prior={len(completed)} expected={len(expected)}",flush=True)
            # A changed scope must not inherit any completed markers. Replay only
            # related resources using append-only/idempotent writers and a new cycle.
            reuse_cycle=False
        else:
            reuse_cycle=True
        print(f"RECOVERY: matched={len(completed & expected)}/{len(completed)}; leads={len(relations['leads'])}, contacts={len(relations['contacts'])}, reuse_cycle={reuse_cycle}",flush=True)
        run_id=store.start_run("full")
        if reuse_cycle:
            store.cycle_id=cycle
        else:
            store.cycle_id=run_id
        store.lock_conn.execute("UPDATE public.ingestion_runs SET details=details || %s::jsonb WHERE run_id=%s",
            (json.dumps({"cycle_id":store.cycle_id,"resumed_from":prior_id,"scope":"reconstructed","prior_event_batches":len(completed & expected) if reuse_cycle else 0}),run_id))
        api=AmoCRMClient(os.environ["AMOCRM_BASE_URL"],os.environ["AMOCRM_ACCESS_TOKEN"],
            requests_per_second=float(os.getenv("AMOCRM_REQUESTS_PER_SECOND","6")),
            max_concurrency=int(os.getenv("AMOCRM_MAX_CONCURRENCY","6")),timeout=60)
        results={}
        incomplete=[]
        try:
            async with asyncio.timeout(float(os.getenv("AMOCRM_SOFT_TIMEOUT_SECONDS","9600"))):
                # Prioritize the deal/contact event history, then other business data.
                for resource in ("events","leads_notes","contacts_notes","companies_notes","customers_notes","talks"):
                    try:
                        count,_=await collect_filtered(api,store,resource,related_queries(resource,relations),cutoff)
                        results[resource]=count
                    except CollectionIncomplete:
                        incomplete.append(resource)
                try:
                    results["contact_chats"]=await collect_contact_chats(api,store,relations["contacts"])
                except CollectionIncomplete:
                    incomplete.append("contact_chats")
                for resource in sorted(HISTORICAL_BUSINESS_RESOURCES-{"contact_chats"}):
                    try:
                        count,_=await collect_filtered(api,store,resource,related_queries(resource,historical),None)
                        results["historical_"+resource]=count
                    except CollectionIncomplete:
                        incomplete.append("historical_"+resource)
        except (TimeoutError,asyncio.CancelledError):
            store.finish_run(run_id,"partial",0,{"reason":"recovery_timeout","resources":results,"unavailable":incomplete})
            raise
        except Exception:
            store.finish_run(run_id,"failed",0,{"reason":"recovery_error","resources":results,"unavailable":incomplete})
            raise
        store.finish_run(run_id,"partial",0,{"reason":"source_scope_reconciliation_required","resources":results,"unavailable":incomplete})
        print("PARTIAL: recovered business resources; independent source reconciliation still required",flush=True)
        return 2
    finally:
        if api is not None:
            await api.close()
        store.close()

if __name__=="__main__":
    try:
        sys.exit(asyncio.run(run()))
    except Exception as exc:
        # Never log source payloads, customer IDs, or DSNs.
        safe = {"recovery requires matching partial full run","missing base-stage checkpoint","base-stage checkpoint mismatch","recovered scope empty"}
        reason = str(exc) if isinstance(exc,RuntimeError) and str(exc) in safe else type(exc).__name__
        print("FAIL: recovery",reason,getattr(exc,"sqlstate",None) or "-",file=sys.stderr)
        sys.exit(1)
