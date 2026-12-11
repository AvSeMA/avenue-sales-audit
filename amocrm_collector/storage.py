"""amoCRM collector storage: direct writes to the approved typed tables only."""
from __future__ import annotations

from typing import Any

from .mapper_storage import AmoCRMMapperStore


class PostgresStore:
    """Compatibility facade used by the collector.

    The collector keeps the source identity and raw snapshot in the existing
    ``public.source_records`` table, then maps typed fields only into approved
    ``public.src_01`` through ``public.src_14`` tables. It never creates schema
    objects or private mapper tables.
    """

    def __init__(self, database_url: str, schema: str = "public", *, fill_missing: bool = False):
        self.store = AmoCRMMapperStore(database_url, schema=schema, fill_missing=fill_missing)
        self.conn = self.store.conn

    def close(self) -> None:
        self.store.close()

    def install_schema(self) -> None:
        """Legacy entry point retained as a read-only target validation."""
        self.store.install_schema()

    def heartbeat(self) -> None:
        self.conn.execute("SELECT 1")

    def start_run(self, mode: str) -> int:
        # No run ledger table is part of the data-table contract.
        return 0

    def finish_run(self, run_id: int, status: str, records_seen: int,
                   details: dict[str, Any]) -> None:
        return None

    def get_state(self, entity_type: str) -> tuple[int | None, bool] | None:
        # Incremental cursor persistence is intentionally not invented as a new table.
        return None

    def mark_started(self, entity_type: str) -> None:
        return None

    def mark_complete(self, entity_type: str) -> None:
        return None

    def upsert_page(self, entity_type: str, rows: list[dict[str, Any]]) -> int:
        return self.store.upsert_page(entity_type, rows)

