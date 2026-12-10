from __future__ import annotations

import re
from typing import Any

SAFE_SCHEMA = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def _json_safe(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("\x00", r"\u0000")
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {_json_safe(k): _json_safe(v) for k, v in value.items()}
    return value


class PostgresStore:
    """Raw + directly mapped source records, with page/checkpoint atomicity."""

    def __init__(self, database_url: str, schema: str = "radist_raw"):
        if not SAFE_SCHEMA.fullmatch(schema):
            raise ValueError("DB_SCHEMA должен содержать только строчные латинские буквы, цифры и _")
        import psycopg

        self.schema = schema
        self.database_url = database_url
        self.conn = psycopg.connect(database_url, autocommit=False)

    def close(self) -> None:
        self.conn.close()

    def install_schema(self) -> None:
        from psycopg import sql

        s = sql.Identifier(self.schema)
        self.conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {} ").format(s))
        self.conn.execute(sql.SQL("""
            CREATE TABLE IF NOT EXISTS {}.records (
                entity_type text NOT NULL,
                external_id text NOT NULL,
                raw jsonb NOT NULL,
                mapped jsonb,
                ingested_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY(entity_type, external_id)
            )
        """).format(s))
        self.conn.execute(sql.SQL("""
            CREATE TABLE IF NOT EXISTS {}.checkpoints (
                entity_type text NOT NULL,
                external_id text NOT NULL,
                cursor text,
                cursor_time timestamptz,
                latest_time timestamptz,
                lower_bound timestamptz,
                baseline_time timestamptz,
                complete boolean NOT NULL DEFAULT false,
                updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY(entity_type, external_id)
            )
        """).format(s))
        self.conn.execute(sql.SQL("ALTER TABLE {}.checkpoints ADD COLUMN IF NOT EXISTS latest_time timestamptz").format(s))
        self.conn.execute(sql.SQL("ALTER TABLE {}.checkpoints ADD COLUMN IF NOT EXISTS lower_bound timestamptz").format(s))
        self.conn.execute(sql.SQL("ALTER TABLE {}.checkpoints ADD COLUMN IF NOT EXISTS baseline_time timestamptz").format(s))
        self.conn.execute(sql.SQL("""
            CREATE TABLE IF NOT EXISTS {}.quarantine (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                entity_type text NOT NULL,
                reason text NOT NULL,
                raw jsonb NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now()
            )
        """).format(s))
        self.conn.execute(sql.SQL("""
            CREATE TABLE IF NOT EXISTS {}.sync_runs (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                started_at timestamptz NOT NULL DEFAULT now(),
                finished_at timestamptz,
                mode text NOT NULL,
                status text NOT NULL,
                records_seen bigint NOT NULL DEFAULT 0,
                details jsonb NOT NULL DEFAULT '{{}}'::jsonb
            )
        """).format(s))
        self.conn.execute(sql.SQL("CREATE INDEX IF NOT EXISTS records_type_ingested_idx ON {}.records(entity_type, ingested_at)").format(s))
        self.conn.commit()

    def start_run(self, mode: str) -> int:
        cur = self.conn.execute(
            f'INSERT INTO "{self.schema}".sync_runs(mode,status) VALUES (%s,%s) RETURNING id',
            (mode, "running"),
        )
        run_id = cur.fetchone()[0]
        self.conn.commit()
        return run_id

    def finish_run(self, run_id: int, status: str, count: int, details: dict[str, Any]) -> None:
        from psycopg.types.json import Jsonb

        self.conn.execute(
            f'UPDATE "{self.schema}".sync_runs SET finished_at=now(),status=%s,records_seen=%s,details=%s WHERE id=%s',
            (status, count, Jsonb(_json_safe(details)), run_id),
        )
        self.conn.commit()

    def get_checkpoint(self, entity_type: str, external_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            f'SELECT cursor,cursor_time,latest_time,lower_bound,baseline_time,complete FROM "{self.schema}".checkpoints WHERE entity_type=%s AND external_id=%s',
            (entity_type, external_id),
        ).fetchone()
        if not row:
            return None
        return {"cursor": row[0], "cursor_time": row[1], "latest_time": row[2], "lower_bound": row[3], "baseline_time": row[4], "complete": row[5]}

    def list_records(self, entity_type: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            f'SELECT external_id,raw,mapped FROM "{self.schema}".records WHERE entity_type=%s ORDER BY external_id',
            (entity_type,),
        ).fetchall()
        return [{"external_id": row[0], "raw": row[1], "mapped": row[2]} for row in rows]

    def save_page(
        self,
        entity_type: str,
        rows: list[tuple[str | None, dict[str, Any], dict[str, Any] | None]],
        *,
        checkpoint_id: str | None = None,
        cursor: str | None = None,
        cursor_time: Any = None,
        latest_time: Any = None,
        lower_bound: Any = None,
        baseline_time: Any = None,
        complete: bool = False,
    ) -> int:
        from psycopg.types.json import Jsonb

        persisted = 0
        try:
            with self.conn.cursor() as cur:
                values = []
                invalid = []
                for external_id, raw, mapped in rows:
                    safe_raw = _json_safe(raw)
                    if external_id is None:
                        invalid.append((entity_type, "Отсутствует исходный стабильный ID", Jsonb(safe_raw)))
                        continue
                    values.append((entity_type, str(external_id), Jsonb(safe_raw), Jsonb(_json_safe(mapped)) if mapped is not None else None))
                if values:
                    cur.executemany(
                        f'''INSERT INTO "{self.schema}".records(entity_type,external_id,raw,mapped)
                            VALUES (%s,%s,%s,%s)
                            ON CONFLICT(entity_type,external_id) DO UPDATE SET
                              raw=EXCLUDED.raw, mapped=EXCLUDED.mapped, ingested_at=now()''',
                        values,
                    )
                    persisted = len(values)
                if invalid:
                    cur.executemany(
                        f'INSERT INTO "{self.schema}".quarantine(entity_type,reason,raw) VALUES (%s,%s,%s)',
                        invalid,
                    )
                if checkpoint_id is not None:
                    cur.execute(
                        f'''INSERT INTO "{self.schema}".checkpoints(entity_type,external_id,cursor,cursor_time,latest_time,lower_bound,baseline_time,complete)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                            ON CONFLICT(entity_type,external_id) DO UPDATE SET
                              cursor=EXCLUDED.cursor, cursor_time=EXCLUDED.cursor_time,
                              latest_time=GREATEST("{self.schema}".checkpoints.latest_time,EXCLUDED.latest_time),
                              lower_bound=EXCLUDED.lower_bound,
                              baseline_time=EXCLUDED.baseline_time,
                              complete=EXCLUDED.complete, updated_at=now()''',
                        (entity_type, checkpoint_id, cursor, cursor_time, latest_time, lower_bound, baseline_time, complete),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return persisted

    def set_checkpoint(self, entity_type: str, external_id: str, *, cursor: str | None = None, cursor_time: Any = None, latest_time: Any = None, lower_bound: Any = None, baseline_time: Any = None, complete: bool = False) -> None:
        self.save_page(entity_type, [], checkpoint_id=external_id, cursor=cursor, cursor_time=cursor_time, latest_time=latest_time, lower_bound=lower_bound, baseline_time=baseline_time, complete=complete)

