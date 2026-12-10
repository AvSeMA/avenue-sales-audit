from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from .client import SummariClient
from .parsing import parse_call_html
from .storage import PostgresStore

SAMARA = ZoneInfo("Europe/Samara")


def _start_of_day(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.combine(date.fromisoformat(value), time.min, tzinfo=SAMARA)
    except ValueError as exc:
        raise ValueError("start date must use YYYY-MM-DD") from exc


def run(mode: str, start_date: str | None, env: dict[str, str] | None = None) -> dict[str, int]:
    env = env or os.environ
    base_url = env.get("SUMMARI_BASE_URL", "https://app.summari.ru").strip()
    database_url = env.get("DATABASE_URL", "").strip()
    cookie_header = env.get("SUMMARI_COOKIE_HEADER", "").strip()
    username = env.get("SUMMARI_USERNAME", "").strip()
    password = env.get("SUMMARI_PASSWORD", "")
    if not database_url:
        raise ValueError("DATABASE_URL is required")
    if not cookie_header and not (username and password):
        raise ValueError("Configure SUMMARI_COOKIE_HEADER or both SUMMARI_USERNAME and SUMMARI_PASSWORD")
    if mode not in {"full", "incremental"}:
        raise ValueError("mode must be full or incremental")
    if mode == "full" and not start_date:
        raise ValueError("For a full run, specify --from YYYY-MM-DD; the source has no confirmed default start date")

    lower_bound = _start_of_day(start_date)
    store = PostgresStore(database_url)
    client = SummariClient(
        base_url,
        cookie_header=cookie_header,
        username=username,
        password=password,
        timeout=float(env.get("SUMMARI_HTTP_TIMEOUT_SECONDS", "60")),
        request_delay=float(env.get("SUMMARI_REQUEST_DELAY_SECONDS", "0.25")),
    )
    run_id = store.start_run(start_date)
    seen = saved = 0
    details: dict[str, object] = {
        "mode": mode,
        "source_transport": "authenticated_html_over_http",
        "start_date": start_date,
        "source_timezone": "Europe/Samara",
        "read_only_source_access": True,
    }
    try:
        client.authenticate()
        for ref in client.iter_calls(
            start_at=lower_bound,
            known_call=store.has_call if mode == "incremental" else None,
            max_pages=int(env.get("SUMMARI_MAX_PAGES", "1000")),
        ):
            seen += 1
            response = client.get_call(ref)
            call = parse_call_html(response.text, str(response.url), fallback_call_at=ref.list_call_at)
            call_at = call.get("call_at")
            comparable_call_at = call_at
            if isinstance(call_at, date) and not isinstance(call_at, datetime):
                comparable_call_at = datetime.combine(call_at, time.min, tzinfo=SAMARA)
            if lower_bound and comparable_call_at is not None and comparable_call_at < lower_bound:
                # The list is sorted newest first; older pages are outside the requested window.
                break
            if lower_bound and call_at is None:
                details["calls_without_call_at"] = int(details.get("calls_without_call_at", 0)) + 1
            if store.save_call(call, run_id):
                saved += 1
            if seen % 100 == 0:
                print(f"Summari: просмотрено {seen}, новых/изменённых записей {saved}")
        details["pagination_note"] = "sequentially until end, start date, or first known incremental record"
        details["http_delay_seconds"] = client.request_delay
        store.finish_run(run_id, "succeeded", seen, saved, details)
        return {"records_seen": seen, "records_saved": saved}
    except Exception as exc:
        store.finish_run(
            run_id,
            "failed",
            seen,
            saved,
            details,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        client.close()
        store.close()


def main() -> None:
    load_dotenv(Path(".env"))
    parser = argparse.ArgumentParser(description="Read-only Summari HTML collector for Avenue sales audit")
    parser.add_argument("--mode", choices=("full", "incremental"), default="full")
    parser.add_argument("--from", dest="start_date", help="Inclusive start date in Europe/Samara, YYYY-MM-DD")
    args = parser.parse_args()
    try:
        result = run(args.mode, args.start_date)
    except Exception as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"Summari: просмотрено {result['records_seen']}, новых/изменённых записей {result['records_saved']}")
