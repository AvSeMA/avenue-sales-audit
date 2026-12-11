"""Map collected RADIST messages to the project's typed source sections.

Only source fields in the RADIST field map are written. amoCRM joins and
calculated flags remain NULL until their own processing stages run.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, time, timezone
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

SAMARA = ZoneInfo("Europe/Samara")
TABLES = {
    "messages": "src_17_radist_1_dannye_soobshcheniya_radist",
    "clients": "src_18_radist_2_dannye_klienta",
    "authors": "src_19_radist_3_dannye_menedzhera",
}


def _record_id_sequence_floor(
    sequence_value: int,
    sequence_called: bool,
    source_record_max: int | None,
    typed_record_maxima: list[int | None],
) -> int:
    """Return a safe nextval floor for existing unified and typed records."""
    values = [source_record_max or 0]
    values.extend(value or 0 for value in typed_record_maxima)
    if sequence_called:
        values.append(sequence_value)
    return max(values, default=0)


def _same_source_identity(
    actual_section: int,
    actual_kind: str,
    actual_key: str,
    expected_section: int,
    expected_kind: str,
    expected_key: str,
) -> bool:
    return (
        actual_section == expected_section
        and actual_kind == expected_kind
        and actual_key == expected_key
    )


def _reassign_typed_record_id(conn: Any, table: Any, identity: Any, key: str, record_id: int) -> None:
    conn.execute("SELECT set_config('avenue.record_id_rekey','on',true)")
    row = conn.execute(
        sql.SQL("UPDATE {} SET record_id=%s WHERE {}=%s RETURNING record_id")
        .format(table, identity),
        (record_id, key),
    ).fetchone()
    conn.execute("SELECT set_config('avenue.record_id_rekey','off',true)")
    if not row:
        raise RuntimeError(f"Не найдена строка {key} для переназначения record_id.")


def _record_id_sequence_state(conn: Any) -> tuple[str, int, bool, int]:
    """Read the shared sequence and the highest current parent/typed ID."""
    sequence_name = conn.execute(
        "SELECT pg_get_serial_sequence('public.source_records', 'record_id')"
    ).fetchone()[0]
    if not sequence_name:
        raise RuntimeError("Не найдена последовательность public.source_records.record_id.")

    sequence_parts = sequence_name.split(".")
    if len(sequence_parts) != 2:
        raise RuntimeError(f"Неожиданный формат имени последовательности: {sequence_name!r}.")
    sequence_value, sequence_called = conn.execute(
        sql.SQL("SELECT last_value,is_called FROM {}")
        .format(sql.Identifier(*sequence_parts))
    ).fetchone()
    source_record_max = conn.execute(
        "SELECT max(record_id) FROM public.source_records"
    ).fetchone()[0]
    typed_tables = conn.execute(
        """SELECT DISTINCT c.table_name
           FROM information_schema.columns c
           JOIN public.field_registry fr ON fr.storage_table=c.table_name
           WHERE c.table_schema='public' AND c.table_name LIKE 'src_%'
             AND c.column_name='record_id'
           ORDER BY c.table_name"""
    ).fetchall()
    typed_record_maxima: list[int | None] = []
    for (table_name,) in typed_tables:
        maximum = conn.execute(
            sql.SQL("SELECT max(record_id) FROM {}")
            .format(sql.Identifier("public", table_name))
        ).fetchone()[0]
        typed_record_maxima.append(maximum)

    floor = _record_id_sequence_floor(
        sequence_value, sequence_called, source_record_max, typed_record_maxima
    )
    return sequence_name, sequence_value, sequence_called, floor


def _ensure_record_id_sequence(conn: Any) -> int:
    """Advance the unified record sequence past legacy typed-table IDs.

    The approved source tables predate source_records in production. Their
    record_id values must remain stable, so the shared sequence must start
    above every existing typed ID before source_records rows are allocated.
    """
    sequence_name, sequence_value, sequence_called, floor = _record_id_sequence_state(conn)
    if floor > 0 and (not sequence_called or floor > sequence_value):
        conn.execute("SELECT setval(%s::regclass,%s,true)", (sequence_name, floor))
    return floor


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _date(value: datetime | None) -> date | None:
    return value.astimezone(SAMARA).date() if value else None


def _display(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def map_message(mapped: dict[str, Any]) -> dict[str, Any]:
    sent = _dt(mapped.get("sent_at"))
    delivered = _dt(mapped.get("delivered_at"))
    read = _dt(mapped.get("read_at"))
    # Field names are read from field_registry's physical_columns in production.
    return {
        "f_001_id_soobshcheniya_radist": _text(mapped.get("radist_message_id")),
        "f_002_id_soobshcheniya_v_messendzhere": _text(mapped.get("messenger_message_id")),
        "f_003_id_soobshcheniya_amocrm": _text(mapped.get("amocrm_message_id")),
        "f_004_id_chata_radist": _text(mapped.get("radist_chat_id")),
        "f_005_id_chata_v_messendzhere": _text(mapped.get("messenger_chat_id")),
        "f_006_id_kanala_radist": _text(mapped.get("radist_connection_id")),
        "f_007_nazvanie_kanala": _display(mapped.get("connection_name")),
        "f_007_nazvanie_kanala_id": None,
        "f_008_messendzher_max_telegram": _display(mapped.get("messenger_type")),
        "f_008_messendzher_max_telegram_id": None,
        "f_009_data_otpravki_at": sent,
        # Schema allows either the exact instant or a calendar-only date.
        # Keep the source timestamp; do not write both representations.
        "f_009_data_otpravki_date": None,
        "f_010_vremya_otpravki": _display(mapped.get("sent_time_samara")),
        "f_010_vremya_otpravki_id": None,
        "f_011_napravlenie_soobshcheniya": _display(mapped.get("direction")),
        "f_011_napravlenie_soobshcheniya_id": None,
        "f_012_tekst_soobshcheniya": _display(mapped.get("message_text")),
        "f_012_tekst_soobshcheniya_id": None,
        "f_013_tip_soobshcheniya": _display(mapped.get("message_type")),
        "f_013_tip_soobshcheniya_id": None,
        "f_014_data_i_vremya_dostavki_at": delivered,
        "f_014_data_i_vremya_dostavki_date": None,
        "f_015_data_i_vremya_prochteniya_at": read,
        "f_015_data_i_vremya_prochteniya_date": None,
        "f_016_id_soobshcheniya_na_kotoroe_otvech": _text(mapped.get("reply_to_message_id")),
        "f_017_nalichie_izobrazheniya": mapped.get("has_image"),
        "f_018_nalichie_dokumenta": mapped.get("has_document"),
        "f_019_nalichie_video": mapped.get("has_video"),
        "f_020_nalichie_golosovogo_soobshcheniya": mapped.get("has_voice"),
        "f_021_nazvanie_vlozhennogo_fayla": _display(mapped.get("attachment_name")),
        "f_021_nazvanie_vlozhennogo_fayla_id": None,
        "f_022_razmer_vlozhennogo_fayla": _display(mapped.get("attachment_size")),
        "f_022_razmer_vlozhennogo_fayla_id": None,
        "f_023_podpis_k_vlozheniyu": _display(mapped.get("attachment_caption")),
        "f_023_podpis_k_vlozheniyu_id": None,
        "f_024_ssylka_na_vlozhenie": _display(mapped.get("attachment_url")),
        "f_024_ssylka_na_vlozhenie_id": None,
        "f_025_oshibka_otpravki_soobshcheniya": _display(mapped.get("send_error")),
        "f_025_oshibka_otpravki_soobshcheniya_id": None,
        "f_026_priznak_avtomaticheskogo_soobshche": None,
        "f_027_priznak_massovoy_rassylki": None,
    }


def map_client(mapped: dict[str, Any]) -> dict[str, Any]:
    phone = _text(mapped.get("radist_contact_phone"))
    chat_phone = _text(mapped.get("chat_phone"))
    return {
        "f_028_id_kontakta_radist": _text(mapped.get("radist_contact_id")),
        "f_029_imya_kontakta_radist": _display(mapped.get("radist_contact_name")),
        "f_029_imya_kontakta_radist_id": None,
        "f_030_telefon_kontakta_radist_original": phone,
        "f_030_telefon_kontakta_radist_normalized": None,
        "f_031_telefon_iz_chata_radist_original": chat_phone,
        "f_031_telefon_iz_chata_radist_normalized": None,
        "f_032_telegram_user_id": _text(mapped.get("telegram_user_id")),
        "f_033_telegram_username": _display(mapped.get("telegram_username")),
        "f_033_telegram_username_id": None,
        "f_034_max_user_id": _text(mapped.get("max_user_id")),
        "f_035_ssylka_na_sotsialnyy_profil": _display(mapped.get("social_profile_link")),
        "f_035_ssylka_na_sotsialnyy_profil_id": None,
        "f_036_spisok_chatov_klienta": mapped.get("client_chats"),
    }


def map_chat_index_contact(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Map only contact evidence present in a persisted RADIST inbox index row."""
    contact_id = _text(raw.get("contact_id"))
    if not contact_id:
        return None
    chats = [chat for chat in raw.get("chats", []) if isinstance(chat, dict)]
    # Channel 76759 is the approved TG Avenue connection. Do not treat MAX
    # usernames or messenger chat IDs as Telegram profile identifiers.
    telegram_chats = [chat for chat in chats if str(chat.get("connection_id")) == "76759"]
    first_value = lambda items, key: next(
        (_text(item.get(key)) for item in items if item.get(key) not in (None, "")), None
    )
    mapped = {
        "radist_contact_id": contact_id,
        "radist_contact_name": _text(raw.get("contact_name") or raw.get("name")),
        # The inbox index has no contact-card phone array; do not infer the
        # contact phone from a chat-level phone field.
        "radist_contact_phone": None,
        "chat_phone": first_value(chats, "phone"),
        # The index has no Telegram user_id field. source_chat_id is a chat ID,
        # so it must not be copied into the distinct user-ID field.
        "telegram_user_id": None,
        "telegram_username": first_value(telegram_chats, "username"),
        "max_user_id": None,
        "social_profile_link": first_value(telegram_chats, "profile_link") or first_value(chats, "profile_link"),
        "client_chats": chats or None,
    }
    return map_client(mapped)


def map_author(mapped: dict[str, Any]) -> dict[str, Any]:
    return {
        "f_047_id_avtora_soobshcheniya_radist": _text(mapped.get("author_id")),
        "f_048_vneshniy_id_avtora_radist": _text(mapped.get("author_external_id")),
        "f_049_imya_avtora_soobshcheniya": _display(mapped.get("author_name")),
        "f_049_imya_avtora_soobshcheniya_id": None,
        "f_050_user_id_avtora_radist": _text(mapped.get("author_user_id")),
    }


def _apply_rows(conn: Any, table: str, identity_column: str, section_id: int,
                rows: dict[str, dict[str, Any]], *, record_kind: str,
                identity_field_number: str,
                raw_by_key: dict[str, Any],
                preserve_nulls: bool = False) -> tuple[int, int, int]:
    """Upsert source parents and typed rows by the documented stable ID."""
    if not rows:
        return 0, 0, 0
    identity_meta = conn.execute(
        """SELECT registry_id,physical_columns,is_identity_field,update_policy
           FROM public.field_registry
           WHERE section_id=%s AND source_field_number=%s""",
        (section_id, identity_field_number),
    ).fetchone()
    if not identity_meta or not identity_meta[2]:
        raise RuntimeError(f"В field_registry не подтверждено поле идентичности {section_id}:{identity_field_number}.")
    identity_columns = identity_meta[1] if isinstance(identity_meta[1], dict) else json.loads(identity_meta[1])
    if identity_columns.get("value") != identity_column:
        raise RuntimeError(f"Идентификатор {table}.{identity_column} расходится с field_registry.")
    registry_rows = conn.execute(
        """SELECT storage_table,physical_columns FROM public.field_registry
           WHERE section_id=%s ORDER BY registry_id""",
        (section_id,),
    ).fetchall()
    allowed_columns: set[str] = set()
    for registered_table, physical in registry_rows:
        if registered_table != table:
            raise RuntimeError(f"Поле раздела {section_id} указывает на другую таблицу: {registered_table!r}.")
        physical_map = physical if isinstance(physical, dict) else json.loads(physical)
        allowed_columns.update(value for value in physical_map.values() if isinstance(value, str))
    unexpected = set().union(*(row.keys() for row in rows.values())) - allowed_columns
    if unexpected:
        raise RuntimeError(f"Колонки {table} отсутствуют в field_registry: {sorted(unexpected)}")
    policy = str(identity_meta[3]).split(":", 1)[0].strip()
    if policy not in {"A1", "A2", "A3", "A4", "A5", "A6"}:
        raise RuntimeError(f"Неизвестная политика обновления секции {section_id}: {policy!r}.")
    ident = sql.Identifier(identity_column)
    tbl = sql.Identifier("public", table)
    existing_rows = conn.execute(
        sql.SQL("SELECT record_id, {} FROM {} WHERE {} = ANY(%s)").format(ident, tbl, ident),
        (list(rows),),
    ).fetchall()
    existing = {str(value): int(record_id) for record_id, value in existing_rows if value is not None}
    if len(existing) != len(existing_rows):
        raise RuntimeError(f"В {table} обнаружены дубли идентификатора {identity_column}; остановлено без записи.")

    parent_rows = conn.execute(
        """SELECT record_id,record_key,raw_payload FROM public.source_records
           WHERE section_id=%s AND record_kind=%s AND record_key=ANY(%s)
             AND analysis_run_id IS NULL""",
        (section_id, record_kind, list(rows)),
    ).fetchall()
    parents: dict[str, tuple[int, Any]] = {}
    for record_id, record_key, raw_payload in parent_rows:
        key = str(record_key)
        if key in parents:
            raise RuntimeError(f"В source_records найдены дубли ключа {record_kind}={key}; остановлено без записи.")
        parents[key] = (int(record_id), raw_payload)

    reassignments = 0
    # If a correct parent already exists under a different ID, bring the typed
    # row back in sync before checking legacy IDs occupied by another section.
    for key, (parent_record_id, _) in parents.items():
        if key in existing and existing[key] != parent_record_id:
            _reassign_typed_record_id(conn, tbl, ident, key, parent_record_id)
            existing[key] = parent_record_id
            reassignments += 1

    # Existing typed rows may have legacy IDs that are now occupied by a
    # different section's global source_records parent. Reassign only those
    # rows (or rows whose proper parent already has a different ID), preserving
    # the stable external ID and all source fields.
    collisions = conn.execute(
        sql.SQL("""SELECT t.{},t.record_id,sr.section_id,sr.record_kind,sr.record_key
                   FROM {} AS t JOIN public.source_records AS sr USING(record_id)
                   WHERE t.{}=ANY(%s)""").format(ident, tbl, ident),
        (list(rows),),
    ).fetchall()
    for identity_value, old_record_id, owner_section, owner_kind, owner_key in collisions:
        key = str(identity_value)
        if _same_source_identity(
            int(owner_section), str(owner_kind), str(owner_key),
            section_id, record_kind, key,
        ):
            continue
        raw_payload = raw_by_key.get(key)
        if raw_payload is None:
            raw_payload = {"entity_type": record_kind, "record_key": key, "captured_from_radist_message": True}
        if key not in parents:
            parent_row = conn.execute(
                """INSERT INTO public.source_records
                   (section_id,record_kind,record_key,identity_origin,external_record_id,
                    key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
                   VALUES (%s,%s,%s,'source',%s,%s,%s,%s,'Europe/Samara','configured_source_zone')
                   RETURNING record_id""",
                (section_id, record_kind, key, key, identity_meta[0], policy, Jsonb(raw_payload)),
            ).fetchone()
            parents[key] = (int(parent_row[0]), raw_payload)
        target_record_id = parents[key][0]
        if target_record_id == int(old_record_id):
            raise RuntimeError(f"Коллизия record_id для {record_kind}={key} не разрешена; остановлено без записи.")
        _reassign_typed_record_id(conn, tbl, ident, key, target_record_id)
        existing[key] = target_record_id
        reassignments += 1

    inserted = 0
    updated = 0
    for key, fields in rows.items():
        raw_payload = raw_by_key.get(key)
        if raw_payload is None:
            raw_payload = {"entity_type": record_kind, "record_key": key, "captured_from_radist_message": True}
        parent = parents.get(key)
        if parent:
            record_id, parent_raw_payload = parent
            if key in existing and record_id != existing[key]:
                raise RuntimeError(f"record_id source_records/src не совпадает для {record_kind}={key}; остановлено без записи.")
            if parent_raw_payload != raw_payload:
                conn.execute(
                    "UPDATE public.source_records SET raw_payload=%s,ingested_at=now() WHERE record_id=%s",
                    (Jsonb(raw_payload), record_id),
                )
                parents[key] = (record_id, raw_payload)
        else:
            if key in existing:
                record_id = existing[key]
                conn.execute(
                    """INSERT INTO public.source_records
                       (record_id,section_id,record_kind,record_key,identity_origin,external_record_id,
                        key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
                       VALUES (%s,%s,%s,%s,'source',%s,%s,%s,%s,'Europe/Samara','configured_source_zone')""",
                    (record_id, section_id, record_kind, key, key, identity_meta[0], policy, Jsonb(raw_payload)),
                )
            else:
                row = conn.execute(
                    """INSERT INTO public.source_records
                       (section_id,record_kind,record_key,identity_origin,external_record_id,
                        key_registry_id,update_policy,raw_payload,source_timezone,timezone_resolution)
                       VALUES (%s,%s,%s,'source',%s,%s,%s,%s,'Europe/Samara','configured_source_zone')
                       RETURNING record_id""",
                    (section_id, record_kind, key, key, identity_meta[0], policy, Jsonb(raw_payload)),
                ).fetchone()
                record_id = int(row[0])
        if key in existing:
            updated += 1
        else:
            inserted += 1
        fields["record_id"] = record_id
        fields["section_id"] = section_id
    columns = sorted(set().union(*(row.keys() for row in rows.values())) | {"record_id", "section_id"})
    col_sql = sql.SQL(", ").join(map(sql.Identifier, columns))
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in columns)
    updates = sql.SQL(", ").join(
        sql.SQL("{} = COALESCE(EXCLUDED.{}, target.{})").format(
            sql.Identifier(col), sql.Identifier(col), sql.Identifier(col)
        ) if preserve_nulls else sql.SQL("{} = EXCLUDED.{}").format(sql.Identifier(col), sql.Identifier(col))
        for col in columns if col not in ("record_id", "section_id")
    )
    statement = sql.SQL("INSERT INTO {} AS target ({}) VALUES ({}) ON CONFLICT (record_id) DO UPDATE SET {}").format(
        tbl, col_sql, placeholders, updates
    )
    values = [tuple(Jsonb(row.get(col)) if col == "f_036_spisok_chatov_klienta" and row.get(col) is not None else row.get(col)
                     for col in columns) for row in rows.values()]
    with conn.cursor() as cur:
        cur.executemany(statement, values)
    return inserted, updated, reassignments


def run(start_date: str) -> dict[str, int]:
    boundary_date = date.fromisoformat(start_date)
    boundary = datetime.combine(boundary_date, time.min, tzinfo=SAMARA)
    database_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_SESSION_POOLER")
    schema = os.getenv("RADIST_DB_SCHEMA", "radist_raw")
    if not database_url:
        raise SystemExit("Нужен DATABASE_URL (или DATABASE_SESSION_POOLER).")
    if not schema.replace("_", "").isalnum() or schema.lower() != schema:
        raise SystemExit("Некорректный RADIST_DB_SCHEMA.")
    import psycopg

    counts = {"source_messages": 0, "eligible_messages": 0,
              "source_chat_index_contacts": 0,
              "messages_inserted": 0, "messages_updated": 0,
              "messages_record_ids_reassigned": 0,
              "clients_inserted": 0, "clients_updated": 0,
              "clients_record_ids_reassigned": 0,
              "authors_inserted": 0, "authors_updated": 0,
              "authors_record_ids_reassigned": 0,
              "before_cutoff_skipped": 0, "invalid_timestamp_skipped": 0}
    with psycopg.connect(database_url) as conn:
        prerequisites = conn.execute(
            "SELECT to_regclass('public.source_records'), to_regclass('public.source_record_versions')"
        ).fetchone()
        if not prerequisites or prerequisites[0] is None or prerequisites[1] is None:
            raise RuntimeError(
                "В production отсутствуют public.source_records и/или public.source_record_versions. "
                "Триггеры типизированных разделов требуют эти таблицы; маппинг остановлен до любых записей."
            )
        source_rows = conn.execute(
            sql.SQL("SELECT external_id,raw,mapped FROM {}.records WHERE entity_type='messages' ORDER BY external_id").format(sql.Identifier(schema))
        ).fetchall()
        messages: dict[str, dict[str, Any]] = {}
        clients: dict[str, dict[str, Any]] = {}
        authors: dict[str, dict[str, Any]] = {}
        message_raw: dict[str, Any] = {}
        client_raw: dict[str, Any] = {}
        author_raw: dict[str, Any] = {}
        counts["source_messages"] = len(source_rows)
        for external_id, raw, mapped in source_rows:
            if not isinstance(mapped, dict):
                continue
            sent_at = _dt(mapped.get("sent_at"))
            if sent_at is None:
                counts["invalid_timestamp_skipped"] += 1
                continue
            if sent_at < boundary.astimezone(timezone.utc):
                counts["before_cutoff_skipped"] += 1
                continue
            message_id = _text(mapped.get("radist_message_id"))
            if message_id is None:
                continue
            messages[message_id] = map_message(mapped)
            message_raw[message_id] = raw
            counts["eligible_messages"] += 1
            contact_id = _text(mapped.get("radist_contact_id"))
            if contact_id:
                # Last non-null API evidence wins; nulls never erase known values.
                target = clients.setdefault(contact_id, {})
                for column, value in map_client(mapped).items():
                    if value is not None:
                        target[column] = value
                target["f_028_id_kontakta_radist"] = contact_id
                client_raw[contact_id] = {"contact_id": contact_id, "captured_from_radist_message": raw}
            author_id = _text(mapped.get("author_id"))
            if author_id:
                target = authors.setdefault(author_id, {})
                for column, value in map_author(mapped).items():
                    if value is not None:
                        target[column] = value
                target["f_047_id_avtora_soobshcheniya_radist"] = author_id
                author_raw.setdefault(author_id, {"author_id": author_id, "captured_from_radist_message": raw})
        contact_rows = conn.execute(
            sql.SQL("SELECT external_id,raw FROM {}.records WHERE entity_type='contacts'").format(sql.Identifier(schema))
        ).fetchall()
        for contact_id, raw in contact_rows:
            if str(contact_id) in client_raw and isinstance(raw, dict):
                client_raw[str(contact_id)] = raw
        # Inbox chat-index contact rows were already fetched and persisted by
        # the collector. Use them as the source for section 18 without making
        # another Radist API request.
        index_rows = conn.execute(
            sql.SQL("SELECT external_id,raw FROM {}.records WHERE entity_type='chat_index' AND raw ? 'chats' ORDER BY external_id")
            .format(sql.Identifier(schema))
        ).fetchall()
        counts["source_chat_index_contacts"] = len(index_rows)
        for contact_id, raw in index_rows:
            if not isinstance(raw, dict):
                continue
            mapped_client = map_chat_index_contact(raw)
            if mapped_client is None:
                continue
            contact_key = _text(mapped_client.get("f_028_id_kontakta_radist"))
            if contact_key is None:
                continue
            target = clients.setdefault(contact_key, {})
            # Keep any richer, direct contact-card/message evidence already
            # available; the chat index fills only still-empty source fields.
            for column, value in mapped_client.items():
                if value is not None:
                    target.setdefault(column, value)
            target["f_028_id_kontakta_radist"] = contact_key
            client_raw[contact_key] = raw
        # A current sequence needs no global table lock, so other collectors can
        # continue writing source_records during the RADIST mapping transaction.
        sequence_name, sequence_value, sequence_called, sequence_floor = _record_id_sequence_state(conn)
        if not sequence_called or sequence_value < sequence_floor:
            # Only repair under a short table lock when the sequence actually
            # trails legacy IDs. This prevents a concurrent nextval collision.
            with conn.transaction():
                conn.execute(
                    sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE")
                    .format(sql.Identifier("public", "source_records"))
                )
                counts["record_id_sequence_floor"] = _ensure_record_id_sequence(conn)
        else:
            counts["record_id_sequence_floor"] = sequence_floor
        # psycopg started an implicit outer transaction for staging reads; end
        # it here so any sequence lock acquired above is actually released.
        conn.commit()

        # The shared sequence is now above all pre-existing typed IDs, so new
        # source_record IDs remain collision-free without locking the global
        # parent table while we map thousands of rows.
        with conn.transaction():
            for name in (TABLES["messages"], TABLES["clients"], TABLES["authors"]):
                conn.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(sql.Identifier("public", name)))
            pairs = (
                ("messages", "f_001_id_soobshcheniya_radist", 17, "1", "radist_message", messages, message_raw),
                ("clients", "f_028_id_kontakta_radist", 18, "28", "radist_contact", clients, client_raw),
                ("authors", "f_047_id_avtora_soobshcheniya_radist", 19, "47", "radist_author", authors, author_raw),
            )
            for kind, identity, section, identity_number, record_kind, data, raw_payloads in pairs:
                ins, upd, reassigned = _apply_rows(
                    conn, TABLES[kind], identity, section, data,
                    record_kind=record_kind, identity_field_number=identity_number,
                    raw_by_key=raw_payloads,
                    preserve_nulls=(kind != "messages"),
                )
                counts[f"{kind}_inserted"] = ins
                counts[f"{kind}_updated"] = upd
                counts[f"{kind}_record_ids_reassigned"] = reassigned
    return counts


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Map Radist raw rows into source sections 17–19")
    parser.add_argument("--start-date", default=os.getenv("RADIST_START_DATE", "2026-11-01"))
    args = parser.parse_args()
    result = run(args.start_date)
    print(json.dumps({"status": "completed", "start_date": args.start_date, "counts": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
