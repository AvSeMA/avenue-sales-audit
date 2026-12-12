"""Independent, read-only amoCRM deal/event reconciliation.

This module never trusts collector checkpoints as a completeness certificate.
The explicit scope is the current non-deleted deals in pipeline 379278, with
all their API-visible events before a frozen UTC cutoff. Deleted/moved-out
deals, token visibility, notes/chats and older API retention are separate gates.
No source IDs, payloads, secrets or hashes of individual rows are logged.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from urllib.parse import urlsplit, unquote
from collections.abc import Mapping
from .api import AmoCRMClient

PIPELINE = "379278"
PROJECT = "yhiigmcaejbkeqprzyvi"

class ReconciliationError(RuntimeError):
    pass

def require(condition, reason):
    if not condition:
        raise ReconciliationError(reason)

def numeric_id(value):
    require(isinstance(value, (str, int)) and not isinstance(value, bool)
            and str(value).isascii() and str(value).isdigit(), "invalid_entity_id")
    return str(value)

def event_tuple(row, allowed, cutoff):
    require(isinstance(row, Mapping), "invalid_event")
    eid = row.get("id")
    require(isinstance(eid, str) and bool(eid.strip()), "invalid_event_id")
    require(row.get("entity_type") == "lead", "foreign_entity_type")
    lead = numeric_id(row.get("entity_id"))
    require(lead in allowed, "foreign_entity_id")
    at = row.get("created_at")
    require(isinstance(at, int) and not isinstance(at, bool) and at >= 0, "invalid_event_time")
    require(isinstance(row.get("type"), str) and bool(row["type"]), "invalid_event_type")
    if at >= cutoff:
        return None
    # Compare content relevant to analytical event reconstruction, not HAL links.
    data = {k: row.get(k) for k in ("entity_type", "type", "created_by", "value_before", "value_after")}
    return eid, (lead, at, json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":")))

async def strict_pages(api, path, collection, params, size):
    """Independently verify every page, rejecting malformed or repeated pages."""
    page = 1
    while page <= 10000:
        result = await api.get(path,{**params,"page":page,"limit":size})
        require(isinstance(result,dict), "invalid_page")
        embedded = result.get("_embedded")
        require(isinstance(embedded,dict), "invalid_embedded")
        rows = embedded.get(collection,[])
        require(isinstance(rows,list) and len(rows)<=size, "invalid_collection")
        links = result.get("_links",{})
        require(isinstance(links,dict), "invalid_links")
        require(collection in embedded or not embedded, "missing_collection")
        require("next" not in links or bool(rows), "empty_page_with_next")
        yield rows
        if "next" not in links:
            # A full final page may be truncated by a server limit; prove the
            # terminal empty page instead of assuming it.
            if len(rows)<size:
                return
        page += 1
    raise ReconciliationError("page_limit_exceeded")

async def lead_scope(api):
    ids=set()
    async for rows in strict_pages(api,"api/v4/leads","leads",{"filter[pipeline_id][]":[PIPELINE],"order[id]":"asc"},250):
        for row in rows:
            require(isinstance(row,dict) and str(row.get("pipeline_id"))==PIPELINE, "foreign_pipeline")
            eid=numeric_id(row.get("id"))
            require(eid not in ids, "duplicate_lead")
            ids.add(eid)
    require(bool(ids), "empty_scope")
    return ids

async def event_manifest(api, ids, cutoff):
    events={}
    ordered=sorted(ids)
    for offset in range(0,len(ordered),10):
        batch=ordered[offset:offset+10]
        params={"filter[entity]":"lead","filter[entity_id][]":batch,"filter[created_at][to]":cutoff-1}
        async for rows in strict_pages(api,"api/v4/events","events",params,100):
            for row in rows:
                item=event_tuple(row,set(batch),cutoff)
                if item is None:
                    # An event outside the API filter means the requested cutoff
                    # cannot be trusted. Do not silently drop it.
                    raise ReconciliationError("cutoff_filter_ignored")
                eid,value=item
                require(eid not in events, "duplicate_api_event")
                events[eid]=value
    require(bool(events),"empty_event_manifest")
    return events

def compare(scope, source_scope, expected, actual):
    return {
        "api_leads":len(scope),"db_leads":len(source_scope),
        "missing_leads":len(scope-source_scope),"unexpected_leads":len(source_scope-scope),
        "api_events":len(expected),"db_events":len(actual),
        "missing_events":len(expected.keys()-actual.keys()),
        "unexpected_events":len(actual.keys()-expected.keys()),
        "changed_events":sum(expected[k]!=actual[k] for k in expected.keys()&actual.keys()),
    }

def connect():
    import psycopg
    url=urlsplit(os.environ["DATABASE_URL"])
    host=url.hostname or ""
    user=unquote(url.username or "")
    require(url.path=="/postgres" and url.port==5432 and
            ((host.endswith(".pooler.supabase.com") and user=="avenue_amocrm."+PROJECT)
             or (host=="db."+PROJECT+".supabase.co" and user=="avenue_amocrm")), "unexpected_db_target")
    return psycopg.connect(host=host,port=5432,user=user,password=unquote(url.password or ""),dbname="postgres",
                           sslmode="require",connect_timeout=12,options="-c default_transaction_read_only=on")

async def run():
    # Session-level advisory lock is shared with the collector. No production
    # audit requests run concurrently with that collector's API requests.
    with connect() as db:
        db.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        require(db.execute("SELECT current_user,current_setting('transaction_read_only')").fetchone()==("avenue_amocrm","on"),"unexpected_db_identity")
        require(db.execute("SELECT pg_try_advisory_lock(704202605,1)").fetchone()[0],"collector_active")
        require(not db.execute("SELECT EXISTS(SELECT 1 FROM public.ingestion_runs WHERE lower(source_name)='amocrm' AND status='running')").fetchone()[0],"collector_active")
        cutoff=int(time.time())
        source_scope=set()
        for eid,raw in db.execute("SELECT external_record_id,raw_payload FROM public.source_records WHERE section_id=2 AND record_kind='leads' AND analysis_run_id IS NULL AND raw_payload->>'pipeline_id'=%s AND is_deleted IS NOT TRUE",(PIPELINE,)):
            eid=numeric_id(eid)
            require(numeric_id(raw.get("id"))==eid and eid not in source_scope,"invalid_db_lead")
            source_scope.add(eid)
        actual={}
        for eid,raw in db.execute("SELECT external_record_id,raw_payload FROM public.source_records WHERE section_id=4 AND record_kind='events' AND update_policy='A2' AND analysis_run_id IS NULL"):
            require(isinstance(raw,dict),"invalid_db_event")
            lead=numeric_id(raw.get("entity_id"))
            if lead not in source_scope:
                continue
            item=event_tuple(raw,source_scope,cutoff)
            if item is None:
                continue
            require(item[0]==eid and eid not in actual,"invalid_db_event_identity")
            actual[eid]=item[1]
        api=AmoCRMClient(os.environ["AMOCRM_BASE_URL"],os.environ["AMOCRM_ACCESS_TOKEN"],requests_per_second=3,max_concurrency=1,timeout=60)
        try:
            async with asyncio.timeout(9600):
                scope=await lead_scope(api)
                expected=await event_manifest(api,scope,cutoff)
                repeated=await event_manifest(api,scope,cutoff)
                require(scope==await lead_scope(api) and expected==repeated,"unstable_api_snapshot")
            counts=compare(scope,source_scope,expected,actual)
            print(json.dumps({"cutoff_epoch":cutoff,**counts},sort_keys=True),flush=True)
            require(not any(counts[k] for k in ("missing_leads","unexpected_leads","missing_events","unexpected_events","changed_events")),"reconciliation_mismatch")
            print("PASS: exact API-visible current pipeline deal/event scope; not a full historical coverage certificate",flush=True)
        finally:
            await api.close()
            db.rollback()
            db.execute("SELECT pg_advisory_unlock(704202605,1)")
            db.rollback()

if __name__=="__main__":
    try:
        asyncio.run(run())
    except Exception as exc:
        # Never output HTTP response bodies or SQL error values.
        safe=str(exc) if isinstance(exc,ReconciliationError) else type(exc).__name__
        print("FAIL:",safe,file=sys.stderr)
        sys.exit(1)
