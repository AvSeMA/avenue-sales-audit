from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

SAMARA = ZoneInfo("Europe/Samara")
TABLE = "src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po"
CUTOFF = date(2026, 11, 1)


def _dt(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        epoch = int(float(value))
        return datetime.fromtimestamp(epoch, timezone.utc) if epoch > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _display(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _date_samara(value: datetime | None) -> date | None:
    return value.astimezone(SAMARA).date() if value else None


def map_call(call: dict[str, Any]) -> dict[str, Any]:
    start = _dt(call.get("start_stamp"))
    end = _dt(call.get("end_stamp"))
    events = call.get("events") if isinstance(call.get("events"), list) else []
    event_type = [e.get("type") for e in events if isinstance(e, dict) and e.get("type") is not None]
    event_uuid = [e.get("uuid") for e in events if isinstance(e, dict) and e.get("uuid") is not None]
    event_number = [e.get("number") for e in events if isinstance(e, dict) and e.get("number") is not None]
    arrived = [e.get("timestamp") for e in events if isinstance(e, dict) and e.get("timestamp") is not None]
    answered = [e.get("answered_stamp") for e in events if isinstance(e, dict) and e.get("answered_stamp") is not None]
    finished = [e.get("end_stamp") for e in events if isinstance(e, dict) and e.get("end_stamp") is not None]
    contacted = call.get("contacted")
    if contacted is not None and not isinstance(contacted, bool):
        contacted = str(contacted).strip().lower() in {"1", "true", "yes"}
    quality = call.get("quality_score")
    try:
        quality = float(quality) if quality not in (None, "") else None
    except (TypeError, ValueError):
        quality = None
    def event_datetime(items: list[Any]) -> datetime | None:
        return next((_dt(item) for item in items if _dt(item) is not None), None)
    return {
        "f_001_unikalnyy_identifikator_zvonka": _text(call.get("uuid")),
        "f_002_data_i_vremya_nachala_zvonka_at": start,
        "f_002_data_i_vremya_nachala_zvonka_date": None,
        "f_003_data_i_vremya_okonchaniya_zvonka_at": end,
        "f_003_data_i_vremya_okonchaniya_zvonka_date": None,
        "f_004_napravlenie_zvonka": _text(call.get("accountcode")), "f_004_napravlenie_zvonka_id": None,
        "f_005_nomer_zvonyashchego": _text(call.get("caller_id_number")), "f_005_nomer_zvonyashchego_id": None,
        "f_006_imya_ili_vnutrenniy_nomer_zvonyash": _text(call.get("caller_id_name")), "f_006_imya_ili_vnutrenniy_nomer_zvonyash_id": None,
        "f_007_nomer_poluchatelya": _text(call.get("destination_number")), "f_007_nomer_poluchatelya_id": None,
        "f_008_telefonnaya_liniya_original": _text(call.get("gateway")), "f_008_telefonnaya_liniya_normalized": None,
        "f_009_obshchaya_prodolzhitelnost_vyzova": _integer(call.get("duration")),
        "f_010_prodolzhitelnost_razgovora": _integer(call.get("user_talk_time")),
        "f_011_prichina_zaversheniya_zvonka": _text(call.get("hangup_cause")), "f_011_prichina_zaversheniya_zvonka_id": None,
        "f_012_priznak_contacted": contacted,
        "f_013_otsenka_kachestva_telefonnoy_svyaz": quality,
        "f_014_domen_otpravitelya": _text(call.get("from_host")), "f_014_domen_otpravitelya_id": None,
        "f_015_domen_poluchatelya": _text(call.get("to_host")), "f_015_domen_poluchatelya_id": None,
        "f_016_sposob_initsiirovaniya_zvonka_esli": _text(call.get("origin")), "f_016_sposob_initsiirovaniya_zvonka_esli_id": None,
        "f_017_vse_vnutrennie_sobytiya_zvonka": Jsonb(events),
        "f_018_tip_kazhdogo_vnutrennego_sobytiya": _display(event_type), "f_018_tip_kazhdogo_vnutrennego_sobytiya_id": None,
        "f_019_id_vnutrennego_sobytiya": _display(event_uuid),
        "f_020_vnutrenniy_nomer_sotrudnika": _display(event_number), "f_020_vnutrenniy_nomer_sotrudnika_id": None,
        "f_021_vremya_postupleniya_vyzova_sotrudn_at": event_datetime(arrived), "f_021_vremya_postupleniya_vyzova_sotrudn_date": None,
        "f_022_vremya_otveta_sotrudnika_at": event_datetime(answered), "f_022_vremya_otveta_sotrudnika_date": None,
        "f_023_vremya_zaversheniya_vnutrennego_so_at": event_datetime(finished), "f_023_vremya_zaversheniya_vnutrennego_so_date": None,
        "f_024_polnyy_originalnyy_otvet_api": Jsonb(call),
    }


def _integer(v: Any) -> int | None:
    try:
        return int(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def run(start_date: date = CUTOFF, excluded_gateways: set[str] | None = None) -> tuple[int, int]:
    load_dotenv()
    import psycopg
    from psycopg.rows import dict_row

    conn = psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)
    mapped = skipped = 0
    excluded_gateways = {x.casefold() for x in (excluded_gateways or set())}
    try:
        # Refuse to map if the live registry does not describe all target fields.
        registry = conn.execute(
            "SELECT source_field_number,physical_columns FROM public.field_registry WHERE section_id=33 ORDER BY source_field_number"
        ).fetchall()
        if len(registry) != 24 or any(not row["physical_columns"] for row in registry):
            raise RuntimeError("Реестр OnlinePBX в Supabase не содержит ожидаемые 24 поля")
        rows = conn.execute(
            "SELECT record_id,raw_payload FROM public.source_records WHERE section_id=33 AND record_kind='onlinepbx_call' AND analysis_run_id IS NULL ORDER BY record_id"
        ).fetchall()
        for parent in rows:
            call = parent["raw_payload"]
            starts = _dt(call.get("start_stamp"))
            if not starts or _date_samara(starts) < start_date:
                skipped += 1
                continue
            if str(call.get("gateway") or "").strip().casefold() in excluded_gateways:
                skipped += 1
                continue
            fields = map_call(call)
            names = ["record_id", "section_id", *fields.keys()]
            values = [parent["record_id"], 33, *fields.values()]
            assignments = [sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(k), sql.Identifier(k)) for k in fields]
            statement = sql.SQL("INSERT INTO public.{} ({}) VALUES ({}) ON CONFLICT (record_id) DO UPDATE SET {} ").format(
                sql.Identifier(TABLE), sql.SQL(",").join(map(sql.Identifier, names)),
                sql.SQL(",").join(sql.Placeholder() for _ in names), sql.SQL(",").join(assignments)
            )
            conn.execute(statement, values)
            mapped += 1
        conn.commit()
        return mapped, skipped
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default=CUTOFF.isoformat())
    parser.add_argument("--excluded-gateways", default=os.getenv("ONLINEPBX_EXCLUDED_GATEWAYS", ""))
    args = parser.parse_args()
    exclusions = {item.strip().casefold() for item in args.excluded_gateways.split(",") if item.strip()}
    if len(exclusions) != 3:
        raise SystemExit("Нужно передать ровно три исключаемые телефонные линии")
    count, skipped = run(date.fromisoformat(args.start_date), exclusions)
    print(f"mapper complete: mapped={count}, skipped_before_cutoff_or_missing_time={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
