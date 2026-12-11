"""No-customer-data smoke tests against catalog-shaped PostgreSQL 17 fixture.

Run after ACL migration in isolated GH Actions Postgres, never with production DATABASE_URL.
No external API calls. Uses actual collectors' storage/mapper code paths.
"""
import json
import os
from datetime import date
import psycopg
from psycopg.types.json import Jsonb


def assert_local_db(url):
    from urllib.parse import urlparse
    p = urlparse(url)
    assert p.hostname in {"127.0.0.1", "localhost"}, "REFUSE: not isolated localhost"
    assert p.path == "/p001_fixture", "REFUSE: unexpected test database"


url = os.environ["DATABASE_URL"]
assert_local_db(url)

# Synthetic source row only; actual field mappings were seeded separately from metadata.
with psycopg.connect(url) as conn:
    conn.execute(
        """INSERT INTO public.source_records
           (record_id,section_id,record_kind,record_key,identity_origin,external_record_id,
            key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
           VALUES (1,1,'contacts','SYNTHETIC-SEED','source','SYNTHETIC-SEED',
                   1,'A1','{}'::jsonb,'UTC','unix_epoch')"""
    )

# Exercise actual collector code, not just permission metadata.
from amocrm_collector.storage import PostgresStore as AmoCRMStore
amo = AmoCRMStore(url)
try:
    amo.install_schema()
    count = amo.upsert_page("contacts", [{"id": 900001, "name": "TEST SYNTHETIC"}])
    assert count >= 1, f"amoCRM inserted={count}"
finally:
    amo.close()
print("PASS amoCRM registry + source/typed upsert", flush=True)

from radist_collector.storage import PostgresStore as RadistStore
radist = RadistStore(url)
try:
    radist.install_schema()
    run_id = radist.start_run("synthetic")
    count = radist.save_page("messages", [("fake-message-1", {"test":True}, {"test":True})],
                             checkpoint_id="synthetic", complete=True)
    assert count == 1
    assert radist.get_checkpoint("messages","synthetic") is not None
    radist.finish_run(run_id,"succeeded",1,{"fake":True})
finally:
    radist.close()
print("PASS Radist raw writer + checkpoint", flush=True)

from summari_collector.storage import PostgresStore as SummariStore
summari = SummariStore(url)
try:
    run_id = summari.start_run("2026-11-01")
    changed = summari.save_call({"call_id":"TEST-SUMMARI-1","raw_payload":{}},run_id)
    assert changed
    assert summari.has_call("TEST-SUMMARI-1")
    changed2 = summari.save_call({"call_id":"TEST-SUMMARI-1","raw_payload":{}},run_id)
    assert changed2 is False
    summari.finish_run(run_id,"succeeded",2,1,{"fake":True})
finally:
    summari.close()
print("PASS Summari source + typed call upsert/idempotency", flush=True)

with psycopg.connect(url) as conn:
    # Test offline OnlinePBX mapper with made-up event and no external API.
    conn.execute(
        """INSERT INTO public.source_records
           (section_id,record_kind,record_key,identity_origin,external_record_id,
            key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
           VALUES (33,'onlinepbx_call','TEST-PBX-1','source','TEST-PBX-1',
                   33001,'A1',%s,'UTC','unix_epoch')""",
        (Jsonb({"uuid":"TEST-PBX-1","start_stamp":1794100000,"gateway":"synthetic"}),),
    )
from onlinepbx_collector.mapper import run as map_onlinepbx
mapped, skipped = map_onlinepbx(start_date=date(2026, 11, 1))
assert mapped == 1 and skipped == 0, (mapped, skipped)
print("PASS OnlinePBX actual typed mapper", flush=True)

with psycopg.connect(url) as conn:
    conn.execute("SET ROLE service_role")
    result = conn.execute(
        "SELECT analytics.get_sales_dashboard_v1(%s::jsonb)",
        (json.dumps({"date_from":"2026-12-01","date_to":"2026-12-10","event_type":"won"}),)
    ).fetchone()[0]
    assert result["status"] == "blocked_missing_history", result.get("status")
    rows = conn.execute(
        "SELECT count(*) FROM analytics.get_sales_deals_v1(%s::jsonb,1,0)",
        (json.dumps({"date_from":"2026-12-01","date_to":"2026-12-10","event_type":"won"}),)
    ).fetchone()[0]
    assert rows == 0, rows
    # Write-capable RPC are exercised only against the synthetic isolated database.
    conn.execute("""INSERT INTO analytics.fact_sales_events
        (deal_id,event_type,event_date,data_quality_status,is_inferred_event,current_budget)
        VALUES ('FAKE-DEAL-1','won','2026-12-05','verified',false,100)""")
    refreshed = conn.execute(
        "SELECT analytics.refresh_sales_daily('2026-12-01'::date,'2026-12-10'::date)"
    ).fetchone()[0]
    assert refreshed == 1, refreshed
    published = conn.execute(
        "SELECT analytics.publish_sales_v1('2026-12-01'::date,'2026-12-10'::date,1,false)"
    ).fetchone()[0]
    assert published == 1, published
    final = conn.execute(
        "SELECT analytics.get_sales_dashboard_v1(%s::jsonb)",
        (json.dumps({"date_from":"2026-12-01","date_to":"2026-12-10","event_type":"won"}),)
    ).fetchone()[0]
    assert final["status"] == "ready" and final["metrics_available"], final.get("status")
    conn.execute("RESET ROLE")
print("PASS all four real analytics RPC (read, refresh, publish) under service_role", flush=True)

with psycopg.connect(url) as conn:
    for role in ("anon","authenticated"):
        for proc in ("get_sales_dashboard_v1(jsonb)", "get_sales_deals_v1(jsonb,integer,integer)", "refresh_sales_daily(date,date)", "publish_sales_v1(date,date,bigint,boolean)"):
            assert conn.execute(
                "SELECT has_function_privilege(%s,%s,'EXECUTE')",
                (role,"analytics."+proc)
            ).fetchone()[0] is False, (role,proc)
print("PASS denied RPC execution for anon/authenticated",flush=True)
