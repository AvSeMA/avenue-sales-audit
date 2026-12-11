"""amoCRM typed storage and operational ledger."""
from __future__ import annotations

import json
import os
from typing import Any

from .mapper_storage import AmoCRMMapperStore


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

    def heartbeat(self) -> None:
        self.lock_conn.execute("SELECT 1")

    def start_run(self, mode: str) -> int:
        self.mode = mode
        # The exclusive lock proves no cooperating previous run is active.
        self.lock_conn.execute(
            "UPDATE public.ingestion_runs SET status='failed', finished_at=now(), "
            "error_summary='Interrupted before finalization' WHERE source_name='amocrm' AND status='running'"
        )
        self.run_id = self.lock_conn.execute(
            "INSERT INTO public.ingestion_runs(source_name,status,details) "
            "VALUES ('amocrm','running',%s::jsonb) RETURNING run_id",
            (json.dumps({"mode": mode, "start_date": self.start_date,
                         "github_run_id": os.environ.get("GITHUB_RUN_ID"),
                         "github_sha": os.environ.get("GITHUB_SHA")}),),
        ).fetchone()[0]
        return self.run_id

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
        saved = self.store.upsert_page(entity_type, rows)
        self.records_seen += len(rows)
        self.records_saved += saved
        self.lock_conn.execute(
            "UPDATE public.ingestion_runs SET records_seen=%s, records_saved=%s "
            "WHERE run_id=%s AND source_name='amocrm'",
            (self.records_seen, self.records_saved, self.run_id),
        )
        return saved
