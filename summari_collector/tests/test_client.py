from __future__ import annotations

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from summari_collector.client import SummariClient, SummariHTTPError


def _list_page(call_id: int, call_at: str, next_page: int | None = None) -> str:
    next_link = f'<a href="?p={next_page}">Next</a>' if next_page is not None else ""
    return f"""<html><body>
      <table><tbody><tr>
        <td><a href="/calls/processedcall/{call_id}/change/">{call_at}</a></td>
        <td>Контакт 1234</td><td>Готово</td><td>00:57</td>
      </tr></tbody></table>{next_link}
    </body></html>"""


class SummariClientTests(unittest.TestCase):
    def test_reads_all_pages_and_stops_at_the_oldest_requested_date(self) -> None:
        pages = {
            "1": _list_page(7001, "10.12.2026 11:00", 2),
            "2": _list_page(7000, "09.12.2026 09:30", 3),
            "3": _list_page(6999, "31.12.2025 17:00"),
        }

        def handler(request: httpx.Request) -> httpx.Response:
            page = request.url.params.get("p")
            return httpx.Response(200, text=pages[page], request=request)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        client._authenticated = True
        lower_bound = datetime(2026, 1, 1, tzinfo=ZoneInfo("Europe/Samara"))
        refs = list(client.iter_calls(start_at=lower_bound))
        client.close()

        self.assertEqual([ref.call_id for ref in refs], ["7001", "7000"])
        self.assertEqual(refs[0].list_call_at, datetime(2026, 12, 10, 11, 0, tzinfo=ZoneInfo("Europe/Samara")))

    def test_reads_numeric_pages_even_without_next_page_links(self) -> None:
        pages = {
            "1": _list_page(7001, "10.12.2026 11:00"),
            "2": _list_page(7000, "09.12.2026 09:30"),
            "3": "<html><body>No records</body></html>",
        }
        requested_pages: list[str | None] = []

        def handler(request: httpx.Request) -> httpx.Response:
            page = request.url.params.get("p")
            requested_pages.append(page)
            return httpx.Response(200, text=pages[page], request=request)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        client._authenticated = True

        refs = list(client.iter_calls())
        client.close()

        self.assertEqual([ref.call_id for ref in refs], ["7001", "7000"])
        self.assertEqual(requested_pages, ["1", "2", "3"])

    def test_treats_repeated_page_beyond_last_linked_page_as_end(self) -> None:
        pages = {
            "1": _list_page(7001, "10.12.2026 11:00", 2),
            "2": _list_page(7000, "09.12.2026 09:30", 2),
            "3": _list_page(7000, "09.12.2026 09:30", 2),
        }
        requested_pages: list[str | None] = []

        def handler(request: httpx.Request) -> httpx.Response:
            page = request.url.params.get("p")
            requested_pages.append(page)
            return httpx.Response(200, text=pages[page], request=request)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        client._authenticated = True

        refs = list(client.iter_calls())
        client.close()

        self.assertEqual([ref.call_id for ref in refs], ["7001", "7000"])
        self.assertEqual(requested_pages, ["1", "2", "3"])

    def test_stops_with_error_if_numeric_page_repeats_previous_page(self) -> None:
        html = _list_page(7001, "10.12.2026 11:00")
        http = httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text=html, request=request))
        )
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        client._authenticated = True

        with self.assertRaisesRegex(SummariHTTPError, "pagination did not advance"):
            list(client.iter_calls())
        client.close()

    def test_incremental_iteration_stops_on_first_known_call(self) -> None:
        html = _list_page(7001, "10.12.2026 11:00", 2)
        http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=html, request=request)))
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        client._authenticated = True

        refs = list(client.iter_calls(known_call=lambda call_id: call_id == "7001"))
        client.close()

        self.assertEqual(refs, [])

    def test_blocks_non_https_base_url(self) -> None:
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            SummariClient("http://app.summari.ru", request_delay=0)

    def test_blocks_cross_origin_request_before_network_access(self) -> None:
        http = httpx.Client(transport=httpx.MockTransport(lambda request: self.fail("network request must be blocked")))
        client = SummariClient("https://app.summari.ru", request_delay=0, client=http)
        with self.assertRaises(SummariHTTPError):
            client._request("GET", "https://example.com/calls/processedcall/")
        client.close()


if __name__ == "__main__":
    unittest.main()

