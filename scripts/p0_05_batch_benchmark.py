"""Benchmark actual mapper SQL on two disposable local PostgreSQL databases."""
import json
import os
import time
from pathlib import Path
import psycopg
from psycopg import sql
from amocrm_collector.mapper_storage import AmoCRMMapperStore

BASE="postgresql://postgres:fixture@127.0.0.1:5432/"
FIXTURE=Path("database/tests/p0-05-batch-fixture.sql").read_text()
TABLES=("src_06_amocrm_6_primechaniya","src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr",
        "src_04_amocrm_4_istoriya_izmeneniy_sdelok")
N=2000

def setup(name):
    with psycopg.connect(BASE+"postgres",autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    with psycopg.connect(BASE+name,autocommit=True) as db:
        db.execute(FIXTURE)
    return BASE+name

def notes(n):
    return [{"id":100000+i,"entity_id":700+i%50,
             "created_at":1793476800+i,"updated_at":1793476800+i,
             "created_by":9,"note_type":"call_in" if i%2 else "common",
             "params":{"text":f"synthetic note {i}","duration":25,"uniq":f"fixture-{i}"}} for i in range(n)]

def event(i, stage=142):
    return {"id":f"fixture-event-{i}","type":"lead_status_changed","entity_type":"lead","entity_id":700,
            "created_at":1793476800+i,"created_by":9,
            "value_before":[{"lead_status":{"id":13028574,"pipeline_id":379278}}],
            "value_after":[{"lead_status":{"id":stage,"pipeline_id":379278}}]}

def run_pages(store, resource, rows):
    for i in range(0,len(rows),100):
        store.upsert_page(resource,rows[i:i+100])

def snapshot(dsn):
    with psycopg.connect(dsn) as db:
        parents=db.execute("""SELECT section_id,record_kind,record_key,identity_origin,external_record_id,
             key_registry_id,update_policy,raw_payload,source_created_at,source_updated_at,timezone_resolution
             FROM public.source_records ORDER BY section_id,record_kind,record_key""").fetchall()
        typed=[]
        for t in TABLES:
            typed.extend(db.execute(sql.SQL("""SELECT s.section_id,s.record_key,to_jsonb(t)-'record_id'
                FROM public.{} t JOIN public.source_records s USING(record_id)
                ORDER BY s.section_id,s.record_key""").format(sql.Identifier(t))).fetchall())
        versions=db.execute("""SELECT s.section_id,s.record_key,v.version_no,v.raw_payload,
            v.normalized_snapshot-'record_id' FROM public.source_record_versions v JOIN public.source_records s USING(record_id)
            ORDER BY s.section_id,s.record_key,v.version_no""").fetchall()
        return parents,typed,versions

def test_one(dsn, batch):
    restricted_dsn=dsn.replace("postgres:fixture@","avenue_amocrm:fixture@")
    s=AmoCRMMapperStore(restricted_dsn,batch_mode=batch)
    assert s.conn.execute("SELECT current_user").fetchone()[0]=="avenue_amocrm"
    s.conn.rollback()
    try:
        # Ensure legacy vs batch starts with identical old fixture records.
        run_pages(s,"leads_notes",notes(200))
        run_pages(s,"events",[event(i) for i in range(100)])
        rows=notes(N)
        for r in rows[:200]:
            r["params"]["text"]+=" revised"
            r["updated_at"]+=3600
        start=time.perf_counter()
        run_pages(s,"leads_notes",rows)
        elapsed=time.perf_counter()-start
        first=snapshot(dsn)
        # Repeated payload must not create another history version.
        run_pages(s,"leads_notes",rows)
        run_pages(s,"events",[event(i,stage=143) for i in range(100)])
        assert snapshot(dsn)==first, "replay or A2 mutation changed data"
        if batch:
            s.upsert_page("leads_notes",[rows[0],rows[0]])
            assert snapshot(dsn)==first, "duplicate replay changed data"
            bad=dict(rows[0],params={"text":"conflict"})
            try:
                s.upsert_page("leads_notes",[rows[0],bad])
            except RuntimeError as e:
                assert "conflicting duplicate" in str(e)
            else:
                raise AssertionError("conflicting duplicate was not rejected")
            assert snapshot(dsn)==first, "conflict rollback failed"
            assert s.conn.execute("SHOW statement_timeout").fetchone()[0]=="30s"
            assert s.conn.execute("SHOW transaction_timeout").fetchone()[0]=="2min"
            s.conn.rollback()
        return elapsed,first
    finally:
        s.close()

if __name__=="__main__":
    # Fixed local-only DSN; no production environment or credentials accepted.
    old=setup("p005_rowwise")
    new=setup("p005_batched")
    elapsed_old,old_state=test_one(old,False)
    elapsed_new,new_state=test_one(new,True)
    assert old_state==new_state, "bulk and rowwise output/history mismatch"
    assert len(new_state[0])==3100
    assert len(new_state[2])>0
    print("PASS: restricted collector role, live RLS expressions and history trigger owner; rowwise vs batch logical parity")
    print("PASS: A2 immutability, repeat replay, duplicate conflict rollback, bounded session timeouts")
    print("BENCHMARK "+json.dumps({"source_rows":N,"transaction_rows":100,"rowwise_seconds":round(elapsed_old,4),
      "batched_seconds":round(elapsed_new,4),"speedup":round(elapsed_old/elapsed_new,3),
      "logical_parents":len(new_state[0]),"history_versions":len(new_state[2])}))
