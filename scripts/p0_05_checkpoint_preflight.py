"""Read-only validation of the cancelled cycle, without any API or ledger writes."""
import hashlib
import os
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit,unquote
from types import SimpleNamespace
import psycopg
from amocrm_collector.resume_related import recover_scope, expected_batch_keys
from amocrm_collector.storage import PostgresStore
from amocrm_collector.date_scope import start_timestamp

def main():
    dsn=os.environ["AMOCRM_DATABASE_URL"]
    u=urlsplit(dsn)
    ref="yhiigmcaejbkeqprzyvi"
    host=u.hostname or ""
    username=unquote(u.username or "")
    if u.path!="/postgres" or u.port!=5432 or not ((host.endswith(".pooler.supabase.com") and username=="avenue_amocrm."+ref) or (host=="db."+ref+".supabase.co" and username=="avenue_amocrm")):
        raise RuntimeError("unexpected db target")
    with psycopg.connect(dsn,sslmode="require",connect_timeout=12) as db:
        db.read_only=True
        if db.execute("SELECT current_user,current_setting('transaction_read_only')").fetchone()!=("avenue_amocrm","on"):
            raise RuntimeError("unexpected role or transaction")
        if not db.execute("SELECT pg_try_advisory_lock_shared(704202605,1)").fetchone()[0]:
            raise RuntimeError("collector active")
        store=object.__new__(PostgresStore)
        store.lock_conn=store.conn=db
        store.start_date="2026-11-01"
        store.mode="full"
        cutoff=start_timestamp(store.start_date)
        cycle,current,historical=recover_scope(store,24,cutoff)
        store.cycle_id=cycle
        completed={r[0] for r in db.execute("SELECT stream_name FROM public.ingestion_checkpoints WHERE source_name='amocrm' AND stream_name LIKE %s AND checkpoint_value='complete'",(f"full:{store.start_date}:batch:{cycle}:%",))}
        expected=expected_batch_keys(store,current,historical,cutoff)
        digest=hashlib.sha256("\n".join(sorted(completed)).encode()).hexdigest()
        if cycle!=23 or len(completed)!=309 or digest!="957d6fccee7db0d596ec1c64e7d48769765ede4a062c67b6722526e1214bf7cc" or not completed.issubset(expected):
            raise RuntimeError("approved checkpoint baseline mismatch")
        print(f"PASS: actual legacy checkpoints matched {len(completed & expected)}/{len(completed)}; expected {len(expected)}; cycle={cycle}; no API requests or writes")
        db.rollback()
if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL: checkpoint preflight",type(exc).__name__,getattr(exc,"sqlstate",None) or "-",file=sys.stderr)
        sys.exit(1)
