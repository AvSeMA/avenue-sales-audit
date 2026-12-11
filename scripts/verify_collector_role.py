"""Fail closed unless the workflow connects using its assigned production role."""
import os
import sys
from urllib.parse import urlsplit, unquote
import psycopg

ROLES = {"avenue_amocrm","avenue_radist","avenue_onlinepbx","avenue_summari","avenue_math_login"}
REF = "yhiigmcaejbkeqprzyvi"

def verify(role, dsn):
    if role not in ROLES or not dsn:
        raise ValueError("Missing or unknown role")
    url = urlsplit(dsn)
    host = url.hostname or ""
    user = unquote(url.username or "")
    if url.scheme not in {"postgres","postgresql"} or url.path != "/postgres" or url.port != 5432:
        raise ValueError("Unexpected database URI")
    if not ((host.endswith(".pooler.supabase.com") and user == role+"."+REF) or
            (host == "db."+REF+".supabase.co" and user == role)):
        raise ValueError("Database project or role mismatch")
    with psycopg.connect(dsn, sslmode="require", connect_timeout=12) as conn:
        actual = conn.execute("SELECT current_user,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole,rolreplication FROM pg_roles WHERE rolname=current_user").fetchone()
        if actual != (role,False,False,False,False,False):
            raise ValueError("Unexpected database identity")
        unsafe = conn.execute("SELECT has_schema_privilege(current_user,'public','CREATE') OR has_schema_privilege(current_user,'radist_raw','CREATE') OR has_sequence_privilege(current_user,'public.source_records_record_id_seq','UPDATE') OR has_table_privilege(current_user,'public.source_record_versions','INSERT,UPDATE,DELETE,TRUNCATE')").fetchone()[0]
        if unsafe:
            raise ValueError("Unsafe privileges")
        conn.rollback()

if __name__ == "__main__":
    try:
        verify(sys.argv[1], os.environ.get("DATABASE_URL",""))
        print("PASS: verified restricted database identity",sys.argv[1])
    except Exception as exc:
        print("FAIL: restricted database identity check",type(exc).__name__,getattr(exc,"sqlstate",None) or "-",file=sys.stderr)
        sys.exit(1)
