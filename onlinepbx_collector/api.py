from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import httpx


class OnlinePBXError(RuntimeError):
    pass


class OnlinePBXClient:
    def __init__(self, domain: str, api_key: str, *, timeout: float = 90.0):
        self.domain = domain.strip().removeprefix("https://").removeprefix("http://").strip("/")
        if not self.domain or "/" in self.domain:
            raise ValueError("ONLINEPBX_DOMAIN должен быть доменом аккаунта без схемы и пути")
        self.api_key = api_key.strip()
        if not self.api_key:
            raise ValueError("ONLINEPBX_API_KEY пуст")
        self.base = f"https://api2.onlinepbx.ru/{quote(self.domain, safe='.-')}/"
        self.http = httpx.Client(timeout=timeout)
        self.auth_header: str | None = None

    def close(self) -> None:
        self.http.close()

    def _post(self, path: str, data: dict[str, Any], *, authenticated: bool = True) -> dict[str, Any]:
        headers = {"x-pbx-authentication": self.auth_header} if authenticated and self.auth_header else {}
        response = self.http.post(self.base + path, data=data, headers=headers)
        if response.status_code in (429, 500, 502, 503, 504):
            time.sleep(2)
            response = self.http.post(self.base + path, data=data, headers=headers)
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError as exc:
            raise OnlinePBXError(f"OnlinePBX {path}: ответ не JSON") from exc
        if not isinstance(body, dict):
            raise OnlinePBXError(f"OnlinePBX {path}: неожиданный формат ответа")
        return body

    def authenticate(self) -> None:
        body = self._post("auth.json", {"auth_key": self.api_key}, authenticated=False)
        data = body.get("data") or {}
        key_id, key = data.get("key_id"), data.get("key")
        if str(body.get("status")) != "1" or not key_id or not key:
            raise OnlinePBXError("Авторизация OnlinePBX не прошла; проверьте API key и домен")
        self.auth_header = f"{key_id}:{key}"

    def call_history(self, start_epoch: int, end_epoch: int) -> list[dict[str, Any]]:
        if not self.auth_header:
            self.authenticate()
        params = {"start_stamp_from": str(start_epoch), "start_stamp_to": str(end_epoch)}
        body = self._post("mongo_history/search.json", params)
        if body.get("isNotAuth") is True:
            self.authenticate()
            body = self._post("mongo_history/search.json", params)
        if str(body.get("status", "1")) not in ("1", "True", "true"):
            raise OnlinePBXError(f"OnlinePBX history API вернул ошибку: {body.get('message') or body.get('error') or 'без описания'}")
        data = body.get("data")
        if isinstance(data, dict):
            data = data.get("calls") or data.get("items") or data.get("result")
        if not isinstance(data, list):
            raise OnlinePBXError("OnlinePBX history API: поле data не является списком звонков")
        if any(not isinstance(item, dict) for item in data):
            raise OnlinePBXError("OnlinePBX history API: в списке есть запись неожиданного формата")
        return data
