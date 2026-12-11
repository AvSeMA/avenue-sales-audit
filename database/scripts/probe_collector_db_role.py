#!/usr/bin/env python3
"""Read-only PostgreSQL identity probe. Never prints connection strings or secrets.

Usage (inside an approved GitHub Actions job with DATABASE_URL):
    python database/scripts/probe_collector_db_role.py
"""
from __future__ import annotations

import os
import sys


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("BLOCKED: DATABASE_URL not configured", file=sys.stderr)
        return 2
    try:
        import psycopg
    except ImportError:
        print("BLOCKED: install psycopg[binary] before running the probe", file=sys.stderr)
        return 2

    # Never print the URL, host, user credentials or raw exception (may contain host).
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    """
                    SELECT current_user, session_user, current_setting('transaction_read_only'),
                           (SELECT rolbypassrls FROM pg_roles WHERE rolname=current_user),
                           pg_has_role(current_user, 'anon', 'member'),
                           pg_has_role(current_user, 'authenticated', 'member'),
                           pg_has_role(current_user, 'service_role', 'member')
                    """
                )
                effective, login, read_only, bypass, anon, auth, service = cur.fetchone()
                if read_only != "on":
                    raise RuntimeError("Read-only verification failed")
                # PostgreSQL role names are identifiers, not credentials.
                print(f"effective_role={effective} login_role={login} transaction_read_only={read_only}")
                print(f"bypassrls={bypass} member_anon={anon} member_authenticated={auth} member_service_role={service}")
    except Exception:
        print("BLOCKED: database role probe failed; inspect connection settings privately", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
