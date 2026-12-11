from __future__ import annotations

import asyncio
import math
import random
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx


class AmoCRMError(RuntimeError):
    pass


class RateGate:
    """One shared pacing gate with a process-wide cooldown after HTTP 429."""

    def __init__(self, requests_per_second: float):
        if not math.isfinite(requests_per_second) or requests_per_second <= 0:
            raise ValueError("requests_per_second должен быть положительным числом")
        self.interval = 1.0 / requests_per_second
        self._next = 0.0
        self._blocked_until = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            scheduled = max(now, self._next, self._blocked_until)
            delay = scheduled - now
            if delay:
                # Keep the lock while pacing so waiting callers cannot reserve
                # stale slots that would all fire immediately after a 429.
                await asyncio.sleep(delay)
            now = time.monotonic()
            self._next = max(now, self._blocked_until) + self.interval

    async def block_for(self, seconds: float) -> None:
        """Stop all newly scheduled requests until the shared cooldown expires."""
        async with self._lock:
            until = time.monotonic() + max(0.0, seconds)
            self._blocked_until = max(self._blocked_until, until)
            self._next = max(self._next, self._blocked_until)


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse Retry-After as either delay-seconds or an HTTP date."""
    if not value:
        return None
    try:
        return max(0.0, float(value.strip()))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - current).total_seconds())


class AmoCRMClient:
    def __init__(
        self,
        base_url: str,
        access_token: str,
        *,
        requests_per_second: float = 6.0,
        max_concurrency: int = 6,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        parsed = urlparse(base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("AMOCRM_BASE_URL должен быть полным HTTPS URL аккаунта")
        self.base_url = base_url.rstrip("/") + "/"
        self.gate = RateGate(requests_per_second)
        if max_concurrency < 1:
            raise ValueError("max_concurrency должен быть не меньше 1")
        self.max_concurrency = max_concurrency
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/hal+json"},
            timeout=timeout,
            transport=transport,
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        # Retry only transient limits/server failures. 401/403 are surfaced immediately.
        for attempt in range(6):
            try:
                async with self.semaphore:
                    # Acquire the rate slot immediately before sending, so waiting
                    # behind the concurrency limit cannot bunch requests together.
                    await self.gate.wait()
                    response = await self.client.get(url, params=params)
            except httpx.TransportError as exc:
                if attempt == 5:
                    raise AmoCRMError(
                        f"amoCRM transport error after retries: {type(exc).__name__}: {exc}"
                    ) from exc
                await asyncio.sleep(min(2**attempt, 30) + random.random() * 0.25)
                continue
            if response.status_code == 204:
                return {"_embedded": {}}
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 5:
                    raise AmoCRMError(f"amoCRM HTTP {response.status_code}: {response.text[:500]}")
                if response.status_code == 429:
                    retry_after = parse_retry_after(response.headers.get("Retry-After"))
                    # A zero/malformed Retry-After must not create an immediate
                    # retry loop. The cooldown applies to all concurrent requests.
                    delay = max(1.0, retry_after) if retry_after is not None else min(2**attempt, 30)
                    await self.gate.block_for(delay + random.random() * 0.25)
                else:
                    await asyncio.sleep(min(2**attempt, 30) + random.random() * 0.25)
                continue
            if response.is_error:
                raise AmoCRMError(f"amoCRM HTTP {response.status_code}: {response.text[:1000]}")
            return response.json()
        raise AmoCRMError("Не удалось выполнить запрос amoCRM")

    async def pages(
        self,
        path: str,
        collection: str,
        *,
        page_size: int,
        params: dict[str, Any] | None = None,
        all_pages: bool = True,
    ) -> AsyncIterator[list[dict[str, Any]]]:
        page = 1
        while True:
            query = dict(params or {})
            query.update({"page": page, "limit": page_size})
            result = await self.get(path, query)
            rows = result.get("_embedded", {}).get(collection, []) or []
            if rows:
                yield rows
            links = result.get("_links", {})
            if not all_pages or not rows or "next" not in links:
                break
            page += 1

    async def small_result(
        self, path: str, collection: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        query = {"limit": 250, **(params or {})}
        result = await self.get(path, query)
        return result.get("_embedded", {}).get(collection, []) or []

