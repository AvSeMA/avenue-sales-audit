from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from .api import OnlinePBXClient

SAMARA = ZoneInfo("Europe/Samara")
UTC = timezone.utc
CUTOFF = date(2026, 11, 1)


def _epoch(v: Any) -> int | None:
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):
        return None
    return n if n > 0 else None


def _domain_lines(raw: str) -> set[str]:
    values = {item.strip().casefold() for item in raw.split(",") if item.strip()}
    if len(values) != 3:
        raise ValueError("Нужно передать ровно три исключаемые телефонные линии через запятую")
    return values


def _insert_run(conn: Any) -> int:
    row = conn.execute(
        "INSERT INTO public.ingestion_runs(source_name,status,cursor_start,cursor_end,details) "
        "VALUES (%s,'running',%s,%s,%s) RETURNING run_id",
        ("onlinepbx", CUTOFF.isoformat(), datetime.now(UTC).isoformat(), Jsonb({"start_date": CUTOFF.isoformat(), "timezone": "Europe/Samara"})),
    ).fetchone()
    conn.commit()
    return int(row[0])


def _save_calls(conn: Any, calls: list[dict[str, Any]], run_id: int, exclusions: set[str]) -> tuple[int, int]:
    saved = excluded = 0
    with conn.transaction():
        for call in calls:
            key = str(call.get("uuid") or "").strip()
            start = _epoch(call.get("start_stamp"))
            if not key or start is None:
                continue
            start_dt = datetime.fromtimestamp(start, UTC)
            if start_dt.astimezone(SAMARA).date() < CUTOFF:
                continue
            line = str(call.get("gateway") or "").strip().casefold()
            if line in exclusions:
                excluded += 1
                continue
            conn.execute(
                """INSERT INTO public.source_records
                   (section_id,record_kind,record_key,identity_origin,external_record_id,key_registry_id,
                    update_policy,raw_payload,source_created_at,source_timezone,timezone_resolution,ingestion_run_id)
                   VALUES (33,'onlinepbx_call',%s,'source',%s,687,'A1',%s,%s,'UTC','unix_epoch',%s)
                   ON CONFLICT (section_id,record_kind,record_key) WHERE analysis_run_id IS NULL
                   DO UPDATE SET raw_payload=EXCLUDED.raw_payload, source_created_at=EXCLUDED.source_created_at,
                     source_timezone=EXCLUDED.source_timezone, timezone_resolution=EXCLUDED.timezone_resolution,
                     ingestion_run_id=EXCLUDED.ingestion_run_id, is_deleted=false
                   RETURNING record_id""",
                (key, key, Jsonb(call), start_dt, run_id),
            )
            saved += 1
    return saved, excluded


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Collect OnlinePBX call history from 2026-11-01")
    parser.add_argument("--excluded-gateways", default=os.getenv("ONLINEPBX_EXCLUDED_GATEWAYS", ""))
    parser.add_argument("--resume-from-utc", default=os.getenv("ONLINEPBX_RESUME_FROM_UTC", ""), help="Optional ISO-8601 UTC start for resuming after a completed window")
    args = parser.parse_args()
    required = ("ONLINEPBX_DOMAIN", "ONLINEPBX_API_KEY", "DATABASE_URL")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise SystemExit("Не заданы обязательные переменные: " + ", ".join(missing))
    exclusions = _domain_lines(args.excluded_gateways)
    import psycopg

    client = OnlinePBXClient(os.environ["ONLINEPBX_DOMAIN"], os.environ["ONLINEPBX_API_KEY"])
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    # Reconcile the shared PK sequence with committed rows before writing.
    conn.execute("SELECT setval(pg_get_serial_sequence('public.source_records','record_id')::regclass, GREATEST((SELECT COALESCE(MAX(record_id),1) FROM public.source_records), (SELECT last_value FROM public.source_records_record_id_seq)), true)")
    conn.commit()
    run_id = _insert_run(conn)
    seen = saved = excluded = 0
    start_dt = datetime.combine(CUTOFF, dtime.min, tzinfo=SAMARA).astimezone(UTC)
    if args.resume_from_utc.strip():
        resume = datetime.fromisoformat(args.resume_from_utc.strip().replace("Z", "+00:00"))
        if resume.tzinfo is None:
            raise SystemExit("--resume-from-utc должен содержать UTC offset, например +00:00")
        start_dt = resume.astimezone(UTC)
        if start_dt < datetime.combine(CUTOFF, dtime.min, tzinfo=SAMARA).astimezone(UTC):
            raise SystemExit("Точка возобновления не может быть раньше 2026-11-01 Europe/Samara")
    end_dt = datetime.now(UTC)
    cursor = start_dt
    try:
        client.authenticate()
        while cursor <= end_dt:
            # The API clips requests longer than one week; keep a safety margin.
            stop = min(cursor + timedelta(days=6, hours=23, minutes=59, seconds=59), end_dt)
            rows = client.call_history(int(cursor.timestamp()), int(stop.timestamp()))
            seen += len(rows)
            count, omitted = _save_calls(conn, rows, run_id, exclusions)
            saved += count
            excluded += omitted
            print(f"window={cursor.isoformat()}..{stop.isoformat()} received={len(rows)} saved={count} excluded={omitted}", flush=True)
            cursor = stop + timedelta(seconds=1)
            time.sleep(0.25)
        conn.execute(
            "UPDATE public.ingestion_runs SET finished_at=now(),status='succeeded',records_seen=%s,records_saved=%s,error_summary=NULL,details=%s WHERE run_id=%s",
            (seen, saved, Jsonb({"start_date": CUTOFF.isoformat(), "timezone": "Europe/Samara", "excluded_gateway_count": len(exclusions), "excluded_rows": excluded}), run_id),
        )
        conn.commit()
        print(f"collection complete: seen={seen}, upserted={saved}, excluded={excluded}, run_id={run_id}")
        return 0
    except Exception as exc:
        conn.rollback()
        conn.execute(
            "UPDATE public.ingestion_runs SET finished_at=now(),status='failed',records_seen=%s,records_saved=%s,error_summary=%s,details=%s WHERE run_id=%s",
            (seen, saved, str(exc)[:1000], Jsonb({"start_date": CUTOFF.isoformat(), "timezone": "Europe/Samara"}), run_id),
        )
        conn.commit()
        raise
    finally:
        conn.close()
        client.close()


if __name__ == "__main__":
    sys.exit(main())
