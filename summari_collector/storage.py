from __future__ import annotations

import json
import re
from typing import Any

from psycopg import sql
from psycopg.types.json import Jsonb

from .mapper import map_summari_call_to_fields

SOURCE_NAME = "Summari"
STREAM_NAME = "processed_calls"
SECTION_ID = 26
RECORD_KIND = "summari_processed_call"
SOURCE_TIMEZONE_RESOLUTION = "configured_source_zone"


class PostgresStore:
    """Persists Summari source rows using field_registry as the column map."""

    def __init__(self, database_url: str) -> None:
        if not database_url.strip():
            raise ValueError("DATABASE_URL is required")
        import psycopg

        url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
        self.conn = psycopg.connect(url, autocommit=True)
        self._registry: list[dict[str, Any]] | None = None

    def close(self) -> None:
        self.conn.close()

    def start_run(self, start_date: str | None) -> int:
        row = self.conn.execute(
            """INSERT INTO ingestion_runs(source_name,status,cursor_start,cursor_end)
               VALUES (%s,'running',%s,NULL) RETURNING run_id""",
            (SOURCE_NAME, start_date),
        ).fetchone()
        return int(row[0])

    def finish_run(self, run_id: int, status: str, seen: int, saved: int, details: dict[str, Any], error: str | None = None) -> None:
        self.conn.execute(
            """UPDATE ingestion_runs SET finished_at=now(),status=%s,records_seen=%s,
                      records_saved=%s,details=%s,error_summary=%s WHERE run_id=%s""",
            (status, seen, saved, Jsonb(details), error, run_id),
        )

    def _load_registry(self) -> list[dict[str, Any]]:
        if self._registry is None:
            rows = self.conn.execute(
                """SELECT registry_id,source_field_number,storage_table,physical_columns,is_identity_field
                   FROM field_registry WHERE section_id=%s ORDER BY registry_id""",
                (SECTION_ID,),
            ).fetchall()
            if not rows:
                raise RuntimeError("section_id=26 is absent from field_registry; apply database migrations first")
            self._registry = [
                {"registry_id": int(r[0]), "number": str(r[1]), "table": r[2],
                 "columns": r[3] if isinstance(r[3], dict) else json.loads(r[3]), "identity": bool(r[4])}
                for r in rows
            ]
        return self._registry

    def has_call(self, call_id: str) -> bool:
        return self.conn.execute(
            """SELECT 1 FROM source_records WHERE section_id=%s AND record_kind=%s
               AND record_key=%s AND analysis_run_id IS NULL""",
            (SECTION_ID, RECORD_KIND, str(call_id)),
        ).fetchone() is not None


    def save_call(self, call: dict[str, Any], run_id: int) -> bool:
        registry = self._load_registry()
        mapped_fields = map_summari_call_to_fields(call)
        identity = next((field for field in registry if field["identity"]), None)
        if identity is None or identity["number"] != "1":
            raise RuntimeError("Summari field 1 call_id must be the identity field in section 26")
        call_id = str(call["call_id"])
        with self.conn.transaction():
            row = self.conn.execute(
                """INSERT INTO source_records
                   (section_id,record_kind,record_key,identity_origin,external_record_id,
                    key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution,ingestion_run_id)
                   VALUES (%s,%s,%s,'source',%s,%s,'A1',%s,'Europe/Samara',%s,%s)
                   ON CONFLICT (section_id,record_kind,record_key) WHERE analysis_run_id IS NULL
                   DO UPDATE SET raw_payload=EXCLUDED.raw_payload,ingestion_run_id=EXCLUDED.ingestion_run_id,ingested_at=now()
                   WHERE source_records.raw_payload IS DISTINCT FROM EXCLUDED.raw_payload
                   RETURNING record_id""",
                (SECTION_ID, RECORD_KIND, call_id, call_id, identity["registry_id"], Jsonb(call["raw_payload"]), SOURCE_TIMEZONE_RESOLUTION, run_id),
            ).fetchone()
            if row:
                record_id = int(row[0])
                changed = True
            else:
                record_id_row = self.conn.execute(
                    """SELECT record_id FROM source_records WHERE section_id=%s AND record_kind=%s
                       AND record_key=%s AND analysis_run_id IS NULL""",
                    (SECTION_ID, RECORD_KIND, call_id),
                ).fetchone()
                if not record_id_row:
                    raise RuntimeError(f"Could not resolve source record for Summari call {call_id}")
                record_id = int(record_id_row[0])
                changed = False

            table = registry[0]["table"]
            if not re.fullmatch(r"src_[a-z0-9_]+", table):
                raise RuntimeError(f"Unsafe generated table name: {table!r}")
            columns: dict[str, Any] = {}
            for field in registry:
                values = mapped_fields.get(field["number"], {})
                for kind, value in values.items():
                    column = field["columns"].get(kind)
                    if value is None or not column:
                        continue
                    if not re.fullmatch(r"f_[a-z0-9_]+", column):
                        raise RuntimeError(f"Unsafe generated column name: {column!r}")
                    columns[column] = Jsonb(value) if isinstance(value, (dict, list)) else value
            columns.update({"record_id": record_id, "section_id": SECTION_ID})
            names = list(columns)
            updates = [name for name in names if name not in {"record_id", "section_id"}]
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (record_id) DO UPDATE SET {}").format(
                sql.Identifier("public", table),
                sql.SQL(",").join(map(sql.Identifier, names)),
                sql.SQL(",").join(sql.Placeholder() for _ in names),
                sql.SQL(",").join(
                    sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(name), sql.Identifier(name)) for name in updates
                ),
            )
            self.conn.execute(statement, [columns[name] for name in names])
        return changed

