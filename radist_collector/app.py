from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, time as dtime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from .api import RadistAPIError, RadistClient, _items, next_cursor
from .normalization import normalize_contact, normalize_message
from .storage import PostgresStore

SAMARA = ZoneInfo("Europe/Samara")
DEFAULT_CONNECTION_IDS = ("81082", "87228", "76759")


def start_boundary(value: str) -> datetime:
    date = datetime.strptime(value, "%Y-%m-%d").date()
    return datetime.combine(date, dtime.min, tzinfo=SAMARA)


def parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        # Schema defines created_at as ISO date-time. Numeric timestamps are not
        # silently reinterpreted, to avoid converting an undocumented unit.
        return None
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def as_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def connection_id(row: dict[str, Any]) -> str | None:
    value = row.get("id", row.get("connection_id"))
    return None if value is None else str(value)


def chat_id(row: dict[str, Any]) -> str | None:
    value = row.get("chat_id")
    return None if value is None else str(value)


class Collector:
    def __init__(self, client: RadistClient, store: PostgresStore, company_id: str, channel_ids: list[str], start: datetime):
        self.client = client
        self.store = store
        self.company_id = company_id
        self.channel_ids = channel_ids
        self.start = start
        self.db_lock = asyncio.Lock()
        self.counts: dict[str, int] = {}
        self.enrichment_errors: list[str] = []

    async def save(self, *args: Any, **kwargs: Any) -> int:
        async with self.db_lock:
            return self.store.save_page(*args, **kwargs)

    async def collect_connections(self) -> dict[str, dict[str, Any]]:
        rows = await self.client.connections(self.company_id, set(self.channel_ids))
        selected: dict[str, dict[str, Any]] = {}
        batch = []
        for row in rows:
            cid = connection_id(row)
            if cid is None:
                batch.append((None, row, None))
            elif cid in self.channel_ids:
                selected[cid] = row
                batch.append((cid, row, {"connection_id": cid, "name": row.get("name"), "messenger_type": row.get("type")}))
        self.counts["connections"] = await self.save("connections", batch)
        missing = sorted(set(self.channel_ids) - set(selected))
        if missing:
            raise RadistAPIError(f"Не найдены настроенные подключения Radist: {', '.join(missing)}")
        return selected

    async def collect_chat_index(self, mode: str) -> None:
        checkpoint_id = self.company_id
        checkpoint = self.store.get_checkpoint("chat_index", checkpoint_id)
        if mode == "resume" and checkpoint is None:
            raise RadistAPIError("Нет checkpoint списка чатов. Чтобы начать первичную загрузку, требуется явный --mode initial.")
        if mode == "resume" and checkpoint and checkpoint["complete"]:
            print("Список чатов уже полностью пройден; сохраняю продолжение по незавершённым чатам.")
            return
        cursor = None if mode == "initial" else (checkpoint or {}).get("cursor")
        seen_cursors: set[str] = set()
        while True:
            payload = await self.client.chats_with_contacts(self.company_id, self.channel_ids, cursor)
            contacts = _items(payload)
            rows: list[tuple[str | None, dict[str, Any], dict[str, Any] | None]] = []
            for contact in contacts:
                contact_key = contact.get("contact_id")
                if contact_key is not None:
                    rows.append((str(contact_key), contact, {"contact_id": str(contact_key), "name": contact.get("contact_name"), "chats": contact.get("chats")}))
                else:
                    rows.append((None, contact, None))
                for chat in contact.get("chats") or []:
                    if not isinstance(chat, dict):
                        continue
                    cid, chid = chat.get("connection_id"), chat_id(chat)
                    key = f"{cid}:{chid}" if cid is not None and chid is not None else None
                    rows.append((key, chat, {"connection_id": str(cid) if cid is not None else None, "chat_id": chid, "contact_id": str(contact_key) if contact_key is not None else None}))
            new_cursor = next_cursor(payload)
            await self.save("chat_index", rows, checkpoint_id=checkpoint_id, cursor=new_cursor, complete=new_cursor is None)
            self.counts["chat_index"] = self.counts.get("chat_index", 0) + len([r for r in rows if r[0] is not None])
            print(f"Radist chat index: сохранено {self.counts['chat_index']} строк; следующая страница={'есть' if new_cursor else 'нет'}")
            if not new_cursor:
                return
            if new_cursor == cursor or new_cursor in seen_cursors:
                raise RadistAPIError("Radist вернул повторяющийся cursor списка чатов; остановлено без пропуска данных")
            seen_cursors.add(new_cursor)
            cursor = new_cursor

    async def enrich_contacts(self) -> dict[str, dict[str, Any]]:
        contact_rows = self.store.list_records("chat_index")
        # Contact and chat records share one entity bucket; keep contact rows with IDs
        # that are also referenced as contact_id by a chat.
        chats = [row["raw"] for row in contact_rows if isinstance(row["raw"], dict) and "chat_id" in row["raw"]]
        contact_ids = sorted({str(chat.get("contact_id")) for chat in chats if chat.get("contact_id") is not None})
        contacts: dict[str, dict[str, Any]] = {}
        inbox_contacts = {
            str(row["raw"].get("contact_id")): row["raw"]
            for row in contact_rows
            if isinstance(row["raw"], dict) and row["raw"].get("contact_id") is not None and "chats" in row["raw"]
        }
        existing_contacts = {row["external_id"]: row for row in self.store.list_records("contacts")}
        for contact_id in contact_ids:
            existing = existing_contacts.get(contact_id)
            raw = existing.get("raw") if existing else None
            mapped_existing = existing.get("mapped") if existing else None
            enriched_at = parse_iso(mapped_existing.get("enriched_at")) if isinstance(mapped_existing, dict) else None
            is_fresh = enriched_at is not None and (datetime.now(timezone.utc) - enriched_at).total_seconds() < 24 * 3600
            if not is_fresh:
                enriched_ok = True
                try:
                    detail = await self.client.contact(self.company_id, contact_id)
                    profiles = await self.client.social_profiles(self.company_id, contact_id)
                except RadistAPIError as exc:
                    # Preserve contact index facts; missing enrichment is explicit and
                    # can be retried on the next resume without failing all messages.
                    print(f"Не удалось обогатить контакт {contact_id}: {exc}", file=sys.stderr)
                    self.enrichment_errors.append(f"{contact_id}: {exc}")
                    detail = raw if isinstance(raw, dict) else inbox_contacts.get(contact_id, {})
                    profiles = ((mapped_existing or {}).get("social_profiles") or []) if isinstance(mapped_existing, dict) else []
                    enriched_ok = False
                # The inbox response is also an authoritative source for contact
                # display name and its grouped chat list. Keep it if the detail
                # endpoint omits those fields.
                inbox = inbox_contacts.get(contact_id, {})
                detail = {**inbox, **(detail if isinstance(detail, dict) else {}), "contact_id": contact_id}
                if not detail.get("name") and inbox.get("contact_name"):
                    detail["name"] = inbox["contact_name"]
                if not detail.get("chats"):
                    detail["chats"] = inbox.get("chats")
                mapped = normalize_contact(detail, profiles)
                if enriched_ok:
                    mapped["enriched_at"] = datetime.now(timezone.utc).isoformat()
                await self.save("contacts", [(contact_id, detail, mapped)])
                raw = detail
                mapped_existing = mapped
                await self.save("social_profiles", [(f"{contact_id}:{p.get('id', i)}", p, {"contact_id": contact_id, **p}) for i, p in enumerate(profiles)])
            profile_list = (mapped_existing or {}).get("social_profiles", []) if isinstance(mapped_existing, dict) else []
            contacts[contact_id] = {**(raw if isinstance(raw, dict) else {}), "social_profiles": profile_list}
        self.counts["contacts"] = len(contacts)
        return contacts

    async def _collect_one_chat(self, chat: dict[str, Any], contacts: dict[str, dict[str, Any]], connections: dict[str, dict[str, Any]], mode: str) -> int:
        chid = chat_id(chat)
        if chid is None:
            await self.save("chat_index", [(None, chat, None)])
            return 0
        connection = str(chat.get("connection_id", ""))
        key = f"{connection}:{chid}"
        checkpoint = self.store.get_checkpoint("messages", key)
        if mode == "resume" and checkpoint is None:
            # A newly encountered chat during resume starts from the configured
            # boundary only if it exists in the persisted chat index. This cannot
            # turn the entire account into an accidental initial run.
            checkpoint = {"cursor": None, "cursor_time": None, "complete": False}
        if mode == "resume" and checkpoint and checkpoint["complete"]:
            return 0
        if mode == "resume":
            sync_mode = (checkpoint or {}).get("cursor") if checkpoint else "initial"
            if sync_mode not in ("initial", "incremental"):
                sync_mode = "initial"
            cursor_time = (checkpoint or {}).get("cursor_time")
            lower_bound = (checkpoint or {}).get("lower_bound") or self.start
            previous_latest = ((checkpoint or {}).get("baseline_time")
                               if sync_mode == "incremental"
                               else (checkpoint or {}).get("latest_time"))
            baseline_time = previous_latest if sync_mode == "incremental" else None
        elif mode == "initial":
            sync_mode, cursor_time, lower_bound, previous_latest, baseline_time = "initial", None, self.start, None, None
        else:
            if checkpoint is None:
                # A chat first appearing in the refreshed index has no prior
                # baseline; collect its configured history once, idempotently.
                sync_mode, cursor_time, lower_bound, previous_latest, baseline_time = "initial", None, self.start, None, None
            elif not checkpoint["complete"]:
                raise RadistAPIError(f"Для инкрементальной загрузки чата {chid} нужен завершённый initial checkpoint; сначала используйте --mode resume или --mode initial")
            elif checkpoint.get("latest_time") is None:
                # Empty chat baseline: recheck from the configured boundary to
                # detect its first message without forcing a whole-account reload.
                sync_mode, cursor_time, lower_bound, previous_latest, baseline_time = "initial", None, self.start, None, None
            else:
                sync_mode = "incremental"
                cursor_time = None
                previous_latest = checkpoint["latest_time"]
                baseline_time = previous_latest
                lower_bound = max(self.start.astimezone(timezone.utc), previous_latest.astimezone(timezone.utc) - timedelta(hours=24))
        total = 0
        previous_oldest: datetime | None = None
        latest_seen = previous_latest
        while True:
            # Radist returns messages newest-first and paginates history with
            # `until`. A `since=lower_bound` request is limited to the nearest
            # 100 newer messages, so it can silently omit the rest of a busy chat.
            # Start at the newest available message, then walk backward until the
            # configured boundary (or the prior checkpoint for incremental sync).
            page = await self.client.messages(
                self.company_id,
                chid,
                since=None,
                until=as_iso(cursor_time) if cursor_time is not None else None,
            )
            if not page:
                await self.save("messages", [], checkpoint_id=key, cursor=sync_mode, cursor_time=cursor_time, latest_time=latest_seen, lower_bound=lower_bound, baseline_time=baseline_time, complete=True)
                return total

            times = [parse_iso(row.get("created_at")) for row in page]
            valid_times = [item for item in times if item is not None]
            if not valid_times:
                raise RadistAPIError(f"В ответе сообщений чата {chid} нет разбираемого created_at; checkpoint не продвинут")
            oldest = min(valid_times)
            if previous_oldest is not None and oldest >= previous_oldest:
                raise RadistAPIError(f"Пагинация чата {chid} не движется назад по created_at; checkpoint оставлен для безопасного продолжения")

            contact_id = chat.get("contact_id")
            contact = contacts.get(str(contact_id), {}) if contact_id is not None else {}
            con = connections.get(connection, {})
            rows = []
            for message in page:
                mid = message.get("message_id")
                ts = parse_iso(message.get("created_at"))
                if ts is not None and ts < lower_bound.astimezone(timezone.utc):
                    continue
                mapped = normalize_message(message, chat=chat, contact=contact, connection=con)
                rows.append((str(mid) if mid is not None else None, message, mapped))
            page_latest = max(valid_times)
            if latest_seen is None or page_latest > latest_seen:
                latest_seen = page_latest
            count = await self.save("messages", rows, checkpoint_id=key, cursor=sync_mode, cursor_time=oldest, latest_time=latest_seen, lower_bound=lower_bound, baseline_time=baseline_time, complete=False)
            total += count
            # Save the next cursor before leaving this page. Repeated inclusive
            # boundaries are de-duplicated by message_id; a non-moving API page stops.
            if sync_mode == "initial" and oldest < lower_bound.astimezone(timezone.utc):
                await self.save("messages", [], checkpoint_id=key, cursor=sync_mode, cursor_time=oldest, latest_time=latest_seen, lower_bound=lower_bound, baseline_time=baseline_time, complete=True)
                return total
            if sync_mode == "incremental" and previous_latest is not None and oldest < previous_latest.astimezone(timezone.utc):
                await self.save("messages", [], checkpoint_id=key, cursor=sync_mode, cursor_time=oldest, latest_time=latest_seen, lower_bound=lower_bound, baseline_time=baseline_time, complete=True)
                return total
            previous_oldest = oldest
            cursor_time = oldest
            if len(page) < 100:
                # The response is exhausted for this chat's available history.
                await self.save("messages", [], checkpoint_id=key, cursor=sync_mode, cursor_time=cursor_time, latest_time=page_latest, lower_bound=lower_bound, baseline_time=baseline_time, complete=True)
                return total

    async def collect_messages(self, connections: dict[str, dict[str, Any]], mode: str) -> None:
        indexed = self.store.list_records("chat_index")
        chats = [row["raw"] for row in indexed if isinstance(row["raw"], dict) and row["raw"].get("chat_id") is not None]
        contacts = await self.enrich_contacts()
        semaphore = asyncio.Semaphore(4)
        progress_lock = asyncio.Lock()
        done = 0
        saved = 0

        async def worker(chat: dict[str, Any]) -> int:
            nonlocal done, saved
            async with semaphore:
                result = await self._collect_one_chat(chat, contacts, connections, mode)
            async with progress_lock:
                done += 1
                saved += result
                print(f"Radist messages: чатов {done}/{len(chats)}, новых/обновлённых сообщений {saved}")
            return result

        # Chat/message endpoints use the global 4-rps gate; four in-flight GETs
        # improve latency without raising the API request rate.
        results = await asyncio.gather(*(worker(chat) for chat in chats), return_exceptions=True)
        self.counts["messages"] = sum(result for result in results if isinstance(result, int))
        errors = [result for result in results if isinstance(result, BaseException)]
        if errors:
            raise RadistAPIError(f"Не завершено чатов: {len(errors)} из {len(chats)}; checkpoint сохранён. Перезапустите --mode resume. Первая ошибка: {errors[0]}") from errors[0]


async def run(args: argparse.Namespace) -> None:
    load_dotenv()
    api_key = os.getenv("RADIST_API_KEY")
    company_id = os.getenv("RADIST_COMPANY_ID")
    database_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_SESSION_POOLER")
    if not api_key or not company_id or not database_url:
        raise SystemExit("Нужны RADIST_API_KEY, RADIST_COMPANY_ID и DATABASE_URL (или DATABASE_SESSION_POOLER).")
    channel_ids = [item.strip() for item in os.getenv("RADIST_CONNECTION_IDS", ",".join(DEFAULT_CONNECTION_IDS)).split(",") if item.strip()]
    start = start_boundary(os.getenv("RADIST_START_DATE", "2026-01-01"))
    try:
        global_rps = float(os.getenv("RADIST_GLOBAL_RPS", "4"))
        heavy_rps = float(os.getenv("RADIST_HEAVY_RPS", "0.8"))
    except ValueError as exc:
        raise SystemExit("Лимиты RADIST_GLOBAL_RPS и RADIST_HEAVY_RPS должны быть числами.") from exc

    store = PostgresStore(database_url, os.getenv("RADIST_DB_SCHEMA", "radist_raw"))
    client = RadistClient(
        api_key,
        base_url=os.getenv("RADIST_BASE_URL", "https://api.radist.online/v2/"),
        global_rps=global_rps,
        heavy_rps=heavy_rps,
        max_in_flight=int(os.getenv("RADIST_MAX_IN_FLIGHT", "4")),
    )
    run_id = None
    total = 0
    try:
        store.install_schema()
        run_id = store.start_run(args.mode)
        collector = Collector(client, store, company_id, channel_ids, start)
        connections = await collector.collect_connections()
        await collector.collect_chat_index(args.mode)
        await collector.collect_messages(connections, args.mode)
        total = sum(collector.counts.values())
        status = "partial" if collector.enrichment_errors else "completed"
        store.finish_run(run_id, status, total, {
            "counts": collector.counts,
            "contact_enrichment_errors": collector.enrichment_errors,
            "start_date": start.isoformat(),
            "connection_ids": channel_ids,
            "mode": args.mode,
        })
        print(json.dumps({"status": status, "counts": collector.counts, "contact_enrichment_errors": len(collector.enrichment_errors)}, ensure_ascii=False))
    except Exception as exc:
        if "collector" in locals():
            total = sum(collector.counts.values())
        if run_id is not None:
            try:
                store.finish_run(run_id, "failed", total, {"error": str(exc)[:1000], "mode": args.mode})
            except Exception:
                pass
        raise
    finally:
        await client.close()
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="GET-only resumable Radist API v2 collector")
    parser.add_argument("--mode", choices=("resume", "initial", "incremental"), default="resume", help="resume продолжает checkpoint; initial начинает историю с RADIST_START_DATE; incremental перечитывает 24 часа")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()

