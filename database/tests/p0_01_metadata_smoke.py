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

# Synthetic registry: no actual customer rows or live field_registry rows.
with psycopg.connect(url) as conn:
    conn.execute(
        """INSERT INTO public.field_sections(section_id,source_name,section_name)
           VALUES (1,'amoCRM','synthetic contact'),(26,'Summari','synthetic call'),(33,'OnlinePBX','synthetic call')"""
    )
    for rid, section, number, tab, physical, identity in [
        (101, 1, "1", "src_01_amocrm_1_kontakty_vsya_klientskaya_baza",
         {"value": "f_001_id_kontakta_amocrm"}, True),
        (102, 1, "4", "src_01_amocrm_1_kontakty_vsya_klientskaya_baza",
         {"display_name": "f_004_polnoe_nazvanie_kontakta"}, False),
        (26001, 26, "1", "src_26_summari_1_poluchaem_neposredstvenno_iz_sum",
         {"value": "f_001_call_id"}, True),
        (26011, 26, "11", "src_26_summari_1_poluchaem_neposredstvenno_iz_sum",
         {"value": "f_011_raw_payload"}, False),
    ]:
        conn.execute(
            """INSERT INTO public.field_registry
               (registry_id,section_id,source_field_number,field_name,retrieval_method,
                storage_format,requiredness,update_policy,source_status,storage_table,
                physical_columns,is_identity_field)
               VALUES (%s,%s,%s,'synthetic','test','text','optional','A1','ready',%s,%s,%s)""",
            (rid, section, number, tab, Jsonb(physical), identity),
        )
    for number in range(1, 25):
        conn.execute(
            """INSERT INTO public.field_registry
               (registry_id,section_id,source_field_number,field_name,retrieval_method,
                storage_format,requiredness,update_policy,source_status,storage_table,
                physical_columns,is_identity_field)
               VALUES (%s,33,%s,'synthetic','test','text','optional','A1','ready',
                       'src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po',%s,%s)""",
            (33000+number,str(number),
             Jsonb({"value":"f_001_unikalnyy_identifikator_zvonka"}),
             number == 1),
        )
    conn.execute("INSERT INTO public.record_identity_fields(section_id,registry_id) VALUES (1,101),(26,26001)")
    # Synthetic existing parent: matches non-empty production, no customer information.
    conn.execute("""INSERT INTO public.source_records
       (record_id,section_id,record_kind,record_key,identity_origin,external_record_id,
        key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
       VALUES (1,1,'contacts','SYNTHETIC-SEED','source','SYNTHETIC-SEED',
               101,'A1','{}'::jsonb,'UTC','unix_epoch')""")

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
    conn.execute("RESET ROLE")
print("PASS real analytics dashboard/deals RPC under service_role", flush=True)

with psycopg.connect(url) as conn:
    for role in ("anon","authenticated"):
        for proc in ("get_sales_dashboard_v1(jsonb)", "get_sales_deals_v1(jsonb,integer,integer)"):
            assert conn.execute(
                "SELECT has_function_privilege(%s,%s,'EXECUTE')",
                (role,"analytics."+proc)
            ).fetchone()[0] is False, (role,proc)
print("PASS denied RPC execution for anon/authenticated",flush=True)
