from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Iterator
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup


class SummariHTTPError(RuntimeError):
    pass


@dataclass(frozen=True)
class CallRef:
    call_id: str
    url: str
    list_call_at: datetime | date | None


class SummariClient:
    """Read-only collector using the authenticated Summari HTML interface."""

    LIST_PATH = "/calls/processedcall/"
    DETAIL_RE = re.compile(r"/calls/processedcall/(\d+)/change/?$")
    SAMARA = ZoneInfo("Europe/Samara")

    def __init__(
        self,
        base_url: str,
        *,
        cookie_header: str = "",
        username: str = "",
        password: str = "",
        timeout: float = 60.0,
        request_delay: float = 0.25,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("SUMMARI_BASE_URL is required")
        self.base_url = base_url.rstrip("/") + "/"
        parsed_base = urlparse(self.base_url)
        if parsed_base.scheme != "https" or not parsed_base.netloc:
            raise ValueError("SUMMARI_BASE_URL must be an HTTPS URL")
        self._origin = (parsed_base.scheme.lower(), parsed_base.netloc.lower())
        headers = {"Accept": "text/html,application/xhtml+xml", "User-Agent": "AvenueSalesAudit/1.0"}
        if cookie_header.strip():
            headers["Cookie"] = cookie_header.strip()
        self.client = client or httpx.Client(
            timeout=timeout,
            headers=headers,
            follow_redirects=False,
        )
        self.username = username
        self.password = password
        self.request_delay = max(0.0, request_delay)
        self._last_request = 0.0
        self._authenticated = False

    def close(self) -> None:
        self.client.close()

    def _request(self, method: str, url: str, *, data: dict[str, str] | None = None) -> httpx.Response:
        self._assert_same_origin(url)
        response: httpx.Response | None = None
        for attempt in range(5):
            wait = self.request_delay - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            current_method, current_url, current_data = method, url, data
            for _redirect in range(6):
                response = self.client.request(
                    current_method,
                    current_url,
                    data=current_data,
                    headers={"Referer": self.base_url},
                )
                if response.status_code not in {301, 302, 303, 307, 308}:
                    break
                location = response.headers.get("Location")
                if not location:
                    break
                current_url = urljoin(str(response.url), location)
                self._assert_same_origin(current_url)
                if response.status_code == 303 or (response.status_code in {301, 302} and current_method != "GET"):
                    current_method, current_data = "GET", None
            else:
                raise SummariHTTPError("Summari exceeded the same-origin redirect limit.")
            self._last_request = time.monotonic()
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 4:
                    break
                retry_after = response.headers.get("Retry-After")
                try:
                    pause = max(float(retry_after), 1.0) if retry_after else min(2**attempt, 20)
                except ValueError:
                    pause = min(2**attempt, 20)
                time.sleep(pause)
                continue
            if response.is_error:
                raise SummariHTTPError(f"Summari {method} failed with HTTP {response.status_code} at {response.url.path}")
            return response
        status = response.status_code if response is not None else "no response"
        raise SummariHTTPError(f"Summari {method} failed after retries with HTTP {status}")

    def _assert_same_origin(self, url: str) -> None:
        parsed = urlparse(url)
        if (parsed.scheme.lower(), parsed.netloc.lower()) != self._origin:
            raise SummariHTTPError("Summari page referenced a different origin; request was blocked to protect session credentials.")

    @staticmethod
    def _looks_like_login(response: httpx.Response) -> bool:
        soup = BeautifulSoup(response.text, "html.parser")
        return bool(
            urlparse(str(response.url)).path.rstrip("/").endswith("login")
            or soup.select_one('input[type="password"]')
        )

    def _login(self, response: httpx.Response) -> httpx.Response:
        if not self.username or not self.password:
            raise SummariHTTPError(
                "Summari returned a sign-in page. Set SUMMARI_COOKIE_HEADER, or configure "
                "SUMMARI_USERNAME and SUMMARI_PASSWORD as environment secrets."
            )
        soup = BeautifulSoup(response.text, "html.parser")
        form = soup.find("form")
        if form is None:
            raise SummariHTTPError("Summari sign-in page has no HTML form; SSO or an interactive login may be required.")
        fields: dict[str, str] = {}
        username_name: str | None = None
        password_name: str | None = None
        for element in form.select("input[name]"):
            name = str(element.get("name"))
            value = str(element.get("value") or "")
            input_type = str(element.get("type") or "text").lower()
            fields[name] = value
            if input_type == "password":
                password_name = name
            elif input_type in {"text", "email"} and username_name is None:
                username_name = name
        if not username_name or not password_name:
            raise SummariHTTPError("Could not identify username/password fields in the Summari HTML login form.")
        fields[username_name] = self.username
        fields[password_name] = self.password
        action = urljoin(str(response.url), str(form.get("action") or response.url))
        signed_in = self._request("POST", action, data=fields)
        if self._looks_like_login(signed_in):
            raise SummariHTTPError("Summari sign-in did not leave the login page; check the configured credentials or SSO requirements.")
        return signed_in

    def authenticate(self) -> None:
        response = self._request("GET", urljoin(self.base_url, self.LIST_PATH.lstrip("/")))
        if self._looks_like_login(response):
            response = self._login(response)
        if self._looks_like_login(response):
            raise SummariHTTPError("Summari session is not authenticated.")
        self._authenticated = True

    @staticmethod
    def _parse_list_datetime(value: str) -> datetime | date | None:
        text = " ".join(value.split())
        for pattern in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
            try:
                return datetime.strptime(text, pattern).replace(tzinfo=SummariClient.SAMARA)
            except ValueError:
                pass
        try:
            return datetime.strptime(text, "%d.%m.%Y").date()
        except ValueError:
            pass
        return None

    def _list_page(self, page: int) -> tuple[list[CallRef], str]:
        params = {"p": str(page)}
        url = urljoin(self.base_url, self.LIST_PATH.lstrip("/")) + "?" + urlencode(params)
        response = self._request("GET", url)
        if self._looks_like_login(response):
            raise SummariHTTPError("Summari session expired while reading the processed calls list.")
        soup = BeautifulSoup(response.text, "html.parser")
        refs: list[CallRef] = []
        seen: set[str] = set()
        for anchor in soup.select("a[href]"):
            href = str(anchor.get("href") or "")
            absolute = urljoin(str(response.url), href)
            match = self.DETAIL_RE.search(urlparse(absolute).path)
            if not match:
                continue
            call_id = match.group(1)
            if call_id in seen:
                continue
            seen.add(call_id)
            row = anchor.find_parent("tr")
            first_cell = row.find("td") if row else None
            list_date = self._parse_list_datetime(first_cell.get_text(" ", strip=True)) if first_cell else None
            refs.append(CallRef(call_id=call_id, url=absolute, list_call_at=list_date))
        return refs, response.text

    @staticmethod
    def _max_linked_page(html: str) -> int | None:
        soup = BeautifulSoup(html, "html.parser")
        pages: list[int] = []
        for anchor in soup.select("a[href]"):
            values = parse_qs(urlparse(str(anchor.get("href") or "")).query).get("p", [])
            for value in values:
                if value.isdigit():
                    pages.append(int(value))
        return max(pages) if pages else None

    def iter_calls(self, *, start_at: datetime | None = None, known_call: Callable[[str], bool] | None = None, max_pages: int = 1000) -> Iterator[CallRef]:
        if not self._authenticated:
            raise SummariHTTPError("Call authenticate() before reading Summari pages.")
        seen_call_ids: set[str] = set()
        for page in range(1, max_pages + 1):
            refs, _html = self._list_page(page)
            if not refs:
                return
            new_refs = [ref for ref in refs if ref.call_id not in seen_call_ids]
            if page > 0 and not new_refs:
                last_linked_page = self._max_linked_page(_html)
                if last_linked_page is not None and page > last_linked_page:
                    return
                soup = BeautifulSoup(_html, "html.parser")
                pagination_links: list[str] = []
                for anchor in soup.select("a[href]"):
                    href = str(anchor.get("href") or "").strip()
                    if not href or self.DETAIL_RE.search(urlparse(urljoin(self.base_url, href)).path):
                        continue
                    text = " ".join(anchor.get_text(" ", strip=True).split())
                    classes = " ".join(anchor.get("class", []))
                    rel = " ".join(anchor.get("rel", []))
                    if "?" in href or "page" in classes.lower() or "next" in rel.lower():
                        pagination_links.append(f"{text[:40]!r}: {href[:200]}")
                    if len(pagination_links) >= 30:
                        break
                candidates = "; ".join(pagination_links) or "(none found)"
                raise SummariHTTPError(
                    f"Summari pagination did not advance at page {page}; repeated call IDs. "
                    f"Response URL: {self.LIST_PATH}?p={page}. Candidate links: {candidates}"
                )
            for ref in new_refs:
                if start_at is not None and ref.list_call_at is not None:
                    listed_at = ref.list_call_at
                    if isinstance(listed_at, date) and not isinstance(listed_at, datetime):
                        listed_at = datetime.combine(listed_at, datetime.min.time(), tzinfo=self.SAMARA)
                    if listed_at < start_at:
                        return
                if known_call is not None and known_call(ref.call_id):
                    return
                seen_call_ids.add(ref.call_id)
                yield ref
        raise SummariHTTPError(f"Summari pagination exceeded safety limit ({max_pages} pages).")

    def get_call(self, ref: CallRef) -> httpx.Response:
        if not self._authenticated:
            raise SummariHTTPError("Call authenticate() before reading Summari pages.")
        response = self._request("GET", ref.url)
        if self._looks_like_login(response):
            raise SummariHTTPError(f"Summari session expired while reading call {ref.call_id}.")
        return response

