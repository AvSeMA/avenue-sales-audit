from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from summari_collector.parsing import parse_call_html
from summari_collector.mapper import map_summari_call_to_fields
from summari_collector.storage import SOURCE_TIMEZONE_RESOLUTION


class SummariMappingTests(unittest.TestCase):
    def test_storage_timezone_resolution_matches_database_enum(self) -> None:
        self.assertEqual(SOURCE_TIMEZONE_RESOLUTION, "configured_source_zone")

    def setUp(self) -> None:
        self.html = """<!doctype html>
        <html><head><title>ProcessedCall object (7001) | Изменить Звонок | Summari.ru</title></head>
        <body data-admin-utc-offset="10800">
          <div class="form-row"><label>ID заметки</label><div class="readonly">note-88</div></div>
          <div class="form-row"><label>Сущность в amoCRM</label><div class="readonly">
            43981445 · <a href="https://avenue1.amocrm.ru/leads/detail/43981445">открыть в amoCRM</a>
          </div></div>
          <div class="form-row"><label>Тип сущности</label><div class="readonly">lead</div></div>
          <div class="form-row"><label>Статус</label><div class="readonly">Готово</div></div>
          <div class="form-row"><label>URL аудио</label><div class="readonly">https://audio.example/call.mp3</div></div>
          <div class="form-row"><label>Длительность, сек</label><div class="readonly">57</div></div>
          <div class="form-row"><label>Хронология</label><div class="readonly"><table>
            <tr><td>Звонок начат</td><td>10.12.2026 09:42:06</td></tr>
            <tr><td>Звонок завершён</td><td>10.12.2026 09:43:03</td></tr>
          </table></div></div>
          <div class="form-row"><label>Саммари звонка</label><div class="readonly">
            <div style="white-space:pre-wrap">Менеджер уточнил планы клиента.\nКлиент попросил перезвонить позже.</div>
          </div></div>
          <div class="form-row"><label>Транскрипт</label><div class="readonly">
            <pre>[00:00:01 Менеджер] Добрый день.\n[00:00:03 Клиент] Здравствуйте.</pre>
          </div></div>
        </body></html>"""

    def test_maps_detail_page_to_section_26_fields(self) -> None:
        result = parse_call_html(self.html, "https://app.summari.ru/calls/processedcall/7001/change/")

        self.assertEqual(result["call_id"], "7001")
        self.assertEqual(result["note_id"], "note-88")
        self.assertEqual(result["entity_id"], "43981445")
        self.assertEqual(result["entity_type"], "Сделка")
        self.assertEqual(result["entity_type_code"], "lead")
        self.assertEqual(result["duration_sec"], 57)
        self.assertEqual(result["audio_url"], "https://audio.example/call.mp3")
        self.assertEqual(result["source_url"], "https://app.summari.ru/calls/processedcall/7001/change/")
        self.assertEqual(result["call_at"], datetime(2026, 12, 10, 9, 42, 6, tzinfo=ZoneInfo("Europe/Samara")))
        self.assertIn("Клиент попросил перезвонить позже.", result["call_summary"])
        self.assertIn("[00:00:03 Клиент] Здравствуйте.", result["transcript_text"])
        self.assertEqual(result["raw_payload"]["chronology"]["Звонок завершён"], "10.12.2026 09:43:03")
        self.assertEqual(result["raw_payload"]["fields"]["Статус"], "Готово")

    def test_uses_call_id_from_detail_url_when_title_has_no_id(self) -> None:
        html = self.html.replace("ProcessedCall object (7001)", "ProcessedCall object").replace(
            "calls/processedcall/7001/change/", "calls/processedcall/7002/change/"
        )
        result = parse_call_html(html, "https://app.summari.ru/calls/processedcall/7002/change/")
        self.assertEqual(result["call_id"], "7002")

    def test_parses_date_only_call_start_without_inventing_a_time(self) -> None:
        html = self.html.replace("10.12.2026 09:42:06", "10.12.2026")

        result = parse_call_html(
            html,
            "https://app.summari.ru/calls/processedcall/7001/change/",
        )

        self.assertEqual(result["call_at"], date(2026, 12, 10))
        mapped = map_summari_call_to_fields(result)
        self.assertEqual(mapped["5"]["date"], date(2026, 12, 10))
        self.assertIsNone(mapped["5"]["timestamp"])


    def test_maps_all_summari_v22_source_fields_to_section_26(self) -> None:
        call = parse_call_html(
            self.html,
            "https://app.summari.ru/calls/processedcall/7001/change/",
        )

        mapped = map_summari_call_to_fields(call)

        self.assertEqual(mapped["1"], {"value": "7001"})
        self.assertEqual(mapped["2"], {"value": "note-88"})
        self.assertEqual(mapped["3"], {"value": "43981445"})
        self.assertEqual(mapped["4"], {"display_name": "Сделка", "reference_id": "lead"})
        self.assertIsNone(mapped["5"]["date"])
        self.assertEqual(mapped["5"]["timestamp"], call["call_at"])
        self.assertEqual(mapped["6"], {"value": 57})
        self.assertEqual(mapped["7"], {"display_name": "https://audio.example/call.mp3"})
        self.assertEqual(mapped["8"]["display_name"], call["call_summary"])
        self.assertEqual(mapped["9"]["display_name"], call["transcript_text"])
        self.assertEqual(mapped["10"], {"display_name": call["source_url"]})
        self.assertEqual(mapped["11"], {"value": call["raw_payload"]})

    def test_preserves_nullable_fields_as_none(self) -> None:
        mapped = map_summari_call_to_fields({"call_id": "7003", "raw_payload": {"fields": {}}})

        self.assertEqual(mapped["1"], {"value": "7003"})
        self.assertIsNone(mapped["2"]["value"])
        self.assertIsNone(mapped["5"]["timestamp"])
        self.assertIsNone(mapped["5"]["date"])
        self.assertIsNone(mapped["9"]["display_name"])

    def test_keeps_call_timestamp_in_samara_timezone_without_filling_date_slot(self) -> None:
        mapped = map_summari_call_to_fields(
            {
                "call_id": "7005",
                "call_at": datetime(2026, 12, 10, 22, 30, tzinfo=timezone.utc),
                "raw_payload": {"fields": {}},
            }
        )

        self.assertIsNone(mapped["5"]["date"])
        self.assertEqual(mapped["5"]["timestamp"].hour, 2)
        self.assertEqual(mapped["5"]["timestamp"].minute, 30)

    def test_maps_date_only_call_at_to_date_slot(self) -> None:
        mapped = map_summari_call_to_fields(
            {
                "call_id": "7006",
                "call_at": date(2026, 12, 10),
                "raw_payload": {"fields": {}},
            }
        )

        self.assertEqual(mapped["5"]["date"], date(2026, 12, 10))
        self.assertIsNone(mapped["5"]["timestamp"])

    def test_requires_identity_and_captured_source_payload(self) -> None:
        with self.assertRaisesRegex(ValueError, "call_id is required"):
            map_summari_call_to_fields({"raw_payload": {"fields": {}}})
        with self.assertRaisesRegex(ValueError, "raw_payload must be a mapping"):
            map_summari_call_to_fields({"call_id": "7004"})


if __name__ == "__main__":
    unittest.main()

