from __future__ import annotations

import asyncio
import email.utils
import random
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

import httpx


class RadistAPIError(RuntimeError):
    pass


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            date = email.utils.parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            return max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


class RequestPacer:
    """Shared pacing: global ceiling plus the stricter heavy-endpoint ceiling."""

    def __init__(self, global_rps: float = 4.0, heavy_rps: float = 0.8):
        if not 0 < global_rps <= 4.0:
            raise ValueError("RADIST_GLOBAL_RPS должен быть в диапазоне (0, 4]")
        if not 0 < heavy_rps <= 0.8:
            raise ValueError("RADIST_HEAVY_RPS должен быть в диапазоне (0, 0.8]")
        self.global_interval = 1.0 / global_rps
        self.heavy_interval = 1.0 / heavy_rps
        self._global_next = 0.0
        self._heavy_next = 0.0
        self._blocked_until = 0.0
        self._lock = asyncio.Lock()

    async def wait(self, heavy: bool) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                target = max(now, self._global_next, self._blocked_until)
                if heavy:
                    target = max(target, self._heavy_next)
                delay = target - now
                if delay <= 0:
                    self._global_next = now + self.global_interval
                    if heavy:
                        self._heavy_next = now + self.heavy_interval
                    return
            # Re-check shared cooldown after waking: a peer may have received 429.
            await asyncio.sleep(delay)

    async def cooldown(self, seconds: float) -> None:
        async with self._lock:
            self._blocked_until = max(self._blocked_until, time.monotonic() + seconds)


class RadistClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.radist.online/v2/",
        global_rps: float = 4.0,
        heavy_rps: float = 0.8,
        max_in_flight: int = 4,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not api_key:
            raise ValueError("RADIST_API_KEY не задан")
        if not 1 <= max_in_flight <= 4:
            raise ValueError("max_in_flight должен быть в диапазоне 1..4")
        self.base_url = base_url.rstrip("/") + "/"
        self.pacer = RequestPacer(global_rps, heavy_rps)
        self._semaphore = asyncio.Semaphore(max_in_flight)
        self.http = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-Api-Key": api_key, "Accept": "application/json"},
            timeout=httpx.Timeout(timeout, connect=20.0),
            transport=transport,
        )

    async def close(self) -> None:
        await self.http.aclose()

    @staticmethod
    def _is_heavy(path: str) -> bool:
        return "/contacts/" in path or "/chats/with_contacts/" in path

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        # GET-only by design: this collector must not alter Radist data.
        if path.startswith(("http://", "https://")):
            url = path
        else:
            url = urljoin(self.base_url, path.lstrip("/"))
        heavy = self._is_heavy(path)
        last_error: Exception | None = None
        async with self._semaphore:
            for attempt in range(7):
                await self.pacer.wait(heavy)
                try:
                    response = await self.http.get(url, params=params)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_error = exc
                    if attempt == 6:
                        break
                    await asyncio.sleep(min(30.0, 2**attempt) + random.random() * 0.25)
                    continue
                if response.status_code == 429:
                    pause = _retry_after(response)
                    pause = max(5.0, pause if pause is not None else 5.0 + attempt * 2.0)
                    await self.pacer.cooldown(pause)
                    last_error = RadistAPIError(f"Radist API ответил 429; общий cooldown {pause:.1f} с")
                    if attempt < 6:
                        continue
                    break
                if response.status_code in (500, 502, 503, 504):
                    last_error = RadistAPIError(f"Radist API временно недоступен: HTTP {response.status_code}")
                    if attempt < 6:
                        await asyncio.sleep(min(30.0, 2**attempt) + random.random() * 0.25)
                        continue
                    break
                if response.is_error:
                    body = response.text[:1000]
                    raise RadistAPIError(f"Radist API HTTP {response.status_code}: {body}")
                try:
                    return response.json()
                except ValueError as exc:
                    raise RadistAPIError("Radist API вернул невалидный JSON") from exc
        raise RadistAPIError(f"Radist GET не выполнен после повторов: {last_error}") from last_error

    async def connections(self, company_id: str, wanted_ids: set[str] | None = None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = _items(await self.get(f"companies/{company_id}/connections/", {"limit": 100, "offset": offset}))
            rows.extend(page)
            if wanted_ids is not None:
                found = {str(item.get("id", item.get("connection_id"))) for item in rows}
                if wanted_ids.issubset(found):
                    break
            if len(page) < 100:
                break
            offset += len(page)
        return rows

    async def chats_with_contacts(self, company_id: str, connection_ids: list[str], cursor: str | None) -> Any:
        params: dict[str, Any] = {"connection_ids": connection_ids, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        return await self.get(f"companies/{company_id}/messaging/chats/with_contacts/", params)

    async def messages(self, company_id: str, chat_id: str, *, since: str | None = None, until: str | None = None) -> list[dict[str, Any]]:
        if since and until:
            raise ValueError("Radist API запрещает передавать since и until одновременно")
        params: dict[str, Any] = {"chat_id": chat_id, "limit": 100}
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        payload = await self.get(f"companies/{company_id}/messaging/messages/", params)
        return _items(payload)

    async def contact(self, company_id: str, contact_id: str) -> dict[str, Any]:
        payload = await self.get(f"companies/{company_id}/contacts/{contact_id}")
        return payload.get("data", payload) if isinstance(payload, dict) else {}

    async def social_profiles(self, company_id: str, contact_id: str) -> list[dict[str, Any]]:
        payload = await self.get(f"companies/{company_id}/contacts/{contact_id}/social_profiles/")
        return _items(payload)


def _items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("data", "items", "results", "connections"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def next_cursor(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    meta = payload.get("response_metadata") or payload.get("metadata") or {}
    if isinstance(meta, dict):
        value = meta.get("next_cursor") or meta.get("cursor")
        if value:
            return str(value)
    return None

