"""amoCRM typed storage and operational ledger."""
from __future__ import annotations

import json
import hashlib
import os
import time
from typing import Any

from .mapper_storage import AmoCRMMapperStore


class CapacityStop(RuntimeError):
    """Stop before a new write, preserving committed pages and checkpoints."""


class CapacityGuard:
    # Conservative main database bounds in decimal bytes. Reserve extra room
    # for the template databases, ongoing concurrent writers and ledger commits.
    WARN_BYTES = 385_000_000
    STOP_BYTES = 430_000_000

    def __init__(self, conn):
        self.conn = conn
        self.last_checked = None
        self.warned = False

    def check(self, *, force=False):
        now = time.monotonic()
        if not force and self.last_checked is not None and now-self.last_checked < 10:
            return
        try:
            row = self.conn.execute("SELECT pg_database_size(current_database())").fetchone()
            size = row[0] if row else None
            if type(size) is not int or size <= 0:
                raise ValueError("invalid capacity reading")
        except Exception:
            raise CapacityStop("database_capacity_unverified") from None
        if size >= self.STOP_BYTES:
            print(f"CAPACITY_STOP: database_bytes={size}",flush=True)
            raise CapacityStop("database_capacity_threshold")
        self.last_checked = now
        if size >= self.WARN_BYTES and not self.warned:
            print(f"CAPACITY_WARNING: database_bytes={size}",flush=True)
            self.warned = True


class PostgresStore:
    def __init__(self, database_url: str, schema: str = "public", *, fill_missing: bool = False):
        # A dedicated session holds the lock across mapper commits.
        import psycopg
        self.lock_conn = psycopg.connect(database_url, autocommit=True)
        try:
            if not self.lock_conn.execute("SELECT pg_try_advisory_lock(704202605, 1)").fetchone()[0]:
                raise RuntimeError("Another amoCRM collector holds the database lock")
            self.store = AmoCRMMapperStore(database_url, schema=schema, fill_missing=fill_missing)
        except BaseException:
            self.lock_conn.close()
            raise
        self.conn = self.store.conn
        self.capacity = CapacityGuard(self.lock_conn)
        self.run_id = None
        self.records_seen = 0
        self.records_saved = 0
        self.mode = ""
        self.start_date = os.environ.get("AMOCRM_START_DATE", "2026-11-01")

    def close(self) -> None:
        try:
            self.store.close()
        finally:
            self.lock_conn.close()

    def install_schema(self) -> None:
        self.store.install_schema()

    def _check_deadline(self) -> None:
        deadline=getattr(self,"deadline",None)
        if deadline is not None and time.monotonic() >= deadline:
            raise CapacityStop("collector_soft_timeout_before_write")

    def heartbeat(self) -> None:
        self._check_deadline()
        self.lock_conn.execute("SELECT 1")
        self.capacity.check(force=True)

    def start_run(self, mode: str) -> int:
        self.mode = mode
        self.deadline = time.monotonic() + float(os.getenv("AMOCRM_SOFT_TIMEOUT_SECONDS","9600"))
        # The exclusive lock proves no cooperating previous run is active.
        self.lock_conn.execute(
            "UPDATE public.ingestion_runs SET status='failed', finished_at=now(), "
            "error_summary='Interrupted before finalization' WHERE lower(source_name)='amocrm' AND status='running'"
        )
        previous = self.lock_conn.execute(
            "SELECT status,details FROM public.ingestion_runs WHERE lower(source_name)='amocrm' "
            "AND details->>'mode'=%s AND details->>'start_date'=%s "
            "AND details->>'github_sha'=%s ORDER BY run_id DESC LIMIT 1",
            (mode,self.start_date,os.environ.get("GITHUB_SHA","local")),
        ).fetchone()
        self.cycle_id = None
        if previous and len(previous)==2 and previous[0] in {"partial","failed"}:
            self.cycle_id = (previous[1] or {}).get("cycle_id")
        self.run_id = self.lock_conn.execute(
            "INSERT INTO public.ingestion_runs(source_name,status,details) "
            "VALUES ('amocrm','running',%s::jsonb) RETURNING run_id",
            (json.dumps({"mode": mode, "start_date": self.start_date,
                         "github_run_id": os.environ.get("GITHUB_RUN_ID"),
                         "github_sha": os.environ.get("GITHUB_SHA","local")}),),
        ).fetchone()[0]
        if self.cycle_id is None:
            self.cycle_id = self.run_id
        self.lock_conn.execute(
            "UPDATE public.ingestion_runs SET details=details || %s::jsonb WHERE run_id=%s",
            (json.dumps({"cycle_id": self.cycle_id}),self.run_id),
        )
        return self.run_id

    def batch_key(self, name: str, query: dict[str, Any]) -> str:
        digest = hashlib.sha256(json.dumps(query,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        return f"{self.mode}:{self.start_date}:batch:{self.cycle_id}:{name}:{digest}"

    def batch_complete(self, name: str, query: dict[str, Any]) -> bool:
        row = self.lock_conn.execute(
            "SELECT checkpoint_value FROM public.ingestion_checkpoints "
            "WHERE source_name='amocrm' AND stream_name=%s",
            (self.batch_key(name,query),),
        ).fetchone()
        return bool(row and row[0]=="complete")

    def mark_batch_complete(self, name: str, query: dict[str, Any]) -> None:
        self.lock_conn.execute(
            "INSERT INTO public.ingestion_checkpoints(source_name,stream_name,checkpoint_value) "
            "VALUES ('amocrm',%s,'complete') ON CONFLICT(source_name,stream_name) DO UPDATE "
            "SET checkpoint_value='complete',updated_at=now()",
            (self.batch_key(name,query),),
        )

    def finish_run(self, run_id: int, status: str, records_seen: int,
                   details: dict[str, Any]) -> None:
        safe = {k: v for k, v in details.items() if k != "error"}
        self.lock_conn.execute(
            "UPDATE public.ingestion_runs SET status=%s, finished_at=now(), "
            "records_seen=%s, records_saved=%s, error_summary=%s, "
            "details=details || %s::jsonb WHERE run_id=%s AND source_name='amocrm'",
            (status, self.records_seen, self.records_saved,
             None if status == "succeeded" else "Collector did not complete",
             json.dumps(safe), run_id),
        )

    def get_state(self, entity_type: str) -> tuple[int | None, bool] | None:
        # A stage marker is not a verified incremental cursor.
        return None

    def _checkpoint(self, entity_type: str, status: str) -> None:
        stream = f"{self.mode}:{self.start_date}:{entity_type}"
        value = json.dumps({"run_id": self.run_id, "status": status})
        self.lock_conn.execute(
            "INSERT INTO public.ingestion_checkpoints(source_name,stream_name,checkpoint_value) "
            "VALUES ('amocrm',%s,%s) ON CONFLICT(source_name,stream_name) DO UPDATE "
            "SET checkpoint_value=EXCLUDED.checkpoint_value, updated_at=now()",
            (stream, value),
        )

    def mark_started(self, entity_type: str) -> None:
        self._checkpoint(entity_type, "running")

    def mark_complete(self, entity_type: str) -> None:
        self._checkpoint(entity_type, "complete")

    def upsert_page(self, entity_type: str, rows: list[dict[str, Any]]) -> int:
        # Keep legacy API batch hashes unchanged; split only the database write.
        # Mark API completion only after all of these transactions have committed.
        total = 0
        for offset in range(0,len(rows),100):
            chunk = rows[offset:offset+100]
            self._check_deadline()
            self.capacity.check(force=True)
            saved = self.store.upsert_page(entity_type, chunk)
            self.records_seen += len(chunk)
            self.records_saved += saved
            total += saved
            self.lock_conn.execute(
                "UPDATE public.ingestion_runs SET records_seen=%s, records_saved=%s "
                "WHERE run_id=%s AND source_name='amocrm'",
                (self.records_seen, self.records_saved, self.run_id),
            )
        return total
