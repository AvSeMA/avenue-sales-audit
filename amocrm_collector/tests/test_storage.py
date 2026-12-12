import unittest
from unittest.mock import Mock

from amocrm_collector.storage import PostgresStore
from amocrm_collector.mapper_storage import (
    AmoCRMMapperStore,
    ALLOWED_SECTION_IDS,
    ALLOWED_TABLE,
    _FIELDS,
    _chat_message_values,
    _doc_values,
    _stable_record_id,
)
from amocrm_collector.mapper import map_record


class StorageTests(unittest.TestCase):
    def test_storage_delegates_pages_to_documented_mapper(self):
        store = object.__new__(PostgresStore)
        store.store = Mock()
        store.store.upsert_page.return_value = 1
        store.capacity = Mock()
        store.lock_conn = Mock()
        store.run_id = 1
        store.records_seen = store.records_saved = 0
        rows = [{"id": 7, "name": "Тест"}]

        self.assertEqual(store.upsert_page("contacts", rows), 1)
        store.store.upsert_page.assert_called_once_with("contacts", rows)

    def test_lifecycle_registers_run_and_checkpoint(self):
        store = object.__new__(PostgresStore)
        store.lock_conn = Mock()
        store.lock_conn.execute.return_value.fetchone.return_value = (42,)
        store.start_date = "2026-11-01"
        store.records_seen = store.records_saved = 0
        self.assertEqual(store.start_run("full"), 42)
        store.mark_started("contacts")
        store.mark_complete("contacts")
        store.finish_run(42, "succeeded", 0, {})
        statements = [call.args[0] for call in store.lock_conn.execute.call_args_list]
        self.assertTrue(any("INSERT INTO public.ingestion_runs" in s for s in statements))
        self.assertEqual(sum("INSERT INTO public.ingestion_checkpoints" in s for s in statements), 2)
        self.assertTrue(any("finished_at=now()" in s for s in statements))
        self.assertIsNone(store.get_state("contacts"))

    def test_only_documented_amo_sections_and_target_table_names_are_allowed(self):
        self.assertEqual(ALLOWED_SECTION_IDS, frozenset({1,2,3,4,5,6,7,10,11,12,13,14}))
        self.assertTrue(ALLOWED_TABLE.fullmatch("src_01_amocrm_1_kontakty_vsya_klientskaya_baza"))
        self.assertFalse(ALLOWED_TABLE.fullmatch("mapped_records"))
        self.assertFalse(ALLOWED_TABLE.fullmatch("src_17_radist_data"))

    def test_contact_maps_to_section_one_fields(self):
        mapped = map_record("contacts", {
            "id": 123, "first_name": "Анна", "last_name": "Иванова", "name": "Анна Иванова",
            "responsible_user_id": 9, "created_at": 1793476800,
            "custom_fields_values": [{"field_id": 7, "field_code": "PHONE", "values": [{"value": "+7999"}]}],
        }).records[0]
        values = _doc_values(mapped, 1)

        self.assertEqual(values[1], "123")
        self.assertEqual(values[2], "Анна")
        self.assertEqual(values[3], "Иванова")
        self.assertEqual(values[4], "Анна Иванова")
        self.assertEqual(values[8], "9")
        self.assertEqual(values[5][0]["field_code"], "PHONE")

    def test_deal_and_custom_fields_map_to_sections_two_and_three(self):
        raw = {
            "id": 500, "name": "Уборка", "price": 12500, "pipeline_id": 379278,
            "status_id": 10,
            "custom_fields_values": [{"field_id": 1596476, "field_name": "Площадь помещения", "values": [{"value": "450"}]}],
        }
        mapped = map_record("leads", raw).records[0]
        deal = _doc_values(mapped, 2)
        custom = {number: value for number, value in _doc_values(mapped, 3).items() if 43 <= number <= 82}

        self.assertEqual(deal[22], "500")
        self.assertEqual(deal[24], 12500)
        self.assertEqual(deal[25], "379278")
        self.assertFalse(set(deal).intersection(range(43, 83)))
        self.assertEqual(custom[47], "450")

    def test_custom_field_number_uses_documented_amo_id_not_name_or_array_order(self):
        raw = {
            "id": 501, "name": "Уборка",
            "custom_fields_values": [
                {"field_id": 999999, "field_name": "Площадь помещения", "values": [{"value": "wrong"}]},
                {"field_id": 1596476, "field_name": "Переименовано в amoCRM", "values": [{"value": "450"}]},
            ],
        }
        custom = _doc_values(map_record("leads", raw).records[0], 3)
        self.assertNotIn(43, custom)
        self.assertEqual(custom[47], "450")

    def test_event_maps_only_to_its_matching_document_section(self):
        raw = {"id": 91, "type": "lead_status_changed", "entity_type": "lead",
               "entity_id": 500, "created_by": 8, "created_at": 1793476800}
        mapped = map_record("events", raw).records[0]
        values = _doc_values(mapped, 4)

        self.assertEqual(values[83], "91")
        self.assertEqual(values[84], "500")
        self.assertEqual(values[86], "8")
        self.assertEqual(_stable_record_id(4, "events", "91"), 91)

    def test_mapper_covers_documented_amo_fields_1_to_260(self):
        mapped_numbers = {number for fields in _FIELDS.values() for number in fields.values()}
        mapped_numbers.update(range(43, 83))
        expected = set(range(1, 261))
        self.assertTrue(expected.issubset(mapped_numbers), sorted(expected - mapped_numbers))

    def test_history_maps_before_after_reference_ids_and_event_flags(self):
        raw = {
            "id": "evt-2", "type": "lead_status_changed", "entity_type": "lead",
            "entity_id": 700, "created_by": 9, "created_at": 1793476800,
            "value_before": [
                {"lead_status": {"id": 10, "pipeline_id": 1}},
                {"responsible_user": {"id": 8}}, {"price": 100}, {"name": "До"},
                {"custom_field_value": {"field_id": 51, "enum_id": 3, "text": "Старое"}},
            ],
            "value_after": [
                {"lead_status": {"id": 20, "pipeline_id": 2}},
                {"responsible_user": {"id": 7}}, {"price": 250}, {"name": "После"},
                {"custom_field_value": {"field_id": 51, "enum_id": 4, "text": "Новое"}},
            ],
        }
        mapped = map_record("events", raw).records[0]
        values = _doc_values(mapped, 4)

        self.assertEqual(values[87], {"reference_id": 10})
        self.assertEqual(values[88], {"reference_id": 20})
        self.assertEqual(values[89], {"reference_id": 8})
        self.assertEqual(values[90], {"reference_id": 7})
        self.assertEqual(values[91], 100)
        self.assertEqual(values[92], 250)
        self.assertEqual(values[93], "До")
        self.assertEqual(values[94], "После")
        self.assertEqual(values[95], 51)
        self.assertEqual(values[96], {"display_name": "Старое", "reference_id": 3})
        self.assertEqual(values[97], {"display_name": "Новое", "reference_id": 4})
        self.assertEqual(values[98], {"reference_id": 1})
        self.assertEqual(values[99], {"reference_id": 2})

    def test_contact_and_task_history_map_documented_event_values(self):
        contact_raw = {
            "id": 4, "type": "entity_tag_added", "entity_type": "contact",
            "entity_id": 44, "created_at": 1793476800, "created_by": 2,
            "value_after": [{"tag": {"name": "VIP"}}],
        }
        contact = _doc_values(map_record("events", contact_raw).records[0], 5)
        self.assertEqual(contact[123], {"display_name": "VIP"})

        task_raw = {
            "id": 5, "type": "task_deadline_changed", "entity_type": "task",
            "entity_id": 55, "created_at": 1793476800, "created_by": 2,
            "value_before": [{"task_deadline": {"timestamp": 1793476800}}],
            "value_after": [{"task_deadline": {"timestamp": 1793563200}}],
        }
        task = _doc_values(map_record("events", task_raw).records[0], 9)
        self.assertEqual(task[189], 1793476800)
        self.assertEqual(task[190], 1793563200)

    def test_chat_event_maps_message_to_section_10_without_inventing_chat_or_talk_ids(self):
        event = {
            "id": "event-10", "type": "incoming_chat_message", "entity_type": "lead",
            "entity_id": 500, "created_at": 1793476800,
            "value_after": [{"message": {"id": "message-uuid", "author_id": 9}}],
        }
        external_id, values = _chat_message_values(event)
        self.assertEqual(external_id, "message-uuid")
        self.assertEqual(values[213], "message-uuid")
        self.assertEqual(values[214], "event-10")
        self.assertEqual(values[216].isoformat(), "2026-10-31T20:00:00+00:00")
        self.assertEqual(values[217], 9)
        self.assertEqual(values[218], "incoming")
        self.assertEqual(values[204], 500)
        self.assertNotIn(201, values)
        self.assertNotIn(202, values)

    def test_mapper_creates_documented_source_record_parent_for_source_identity(self):
        store = object.__new__(AmoCRMMapperStore)
        store.conn = Mock()
        store.identity_registry = {2: {22}}
        store.identity_registry_fields = {(2, "22"): 22}
        store.section_policy = {2: "A1"}
        inserted = Mock()
        inserted.fetchone.return_value = (90001,)
        store.conn.execute.side_effect = [inserted]

        record_id = store._ensure_source_record(
            2, "leads", "501", None, {"id": 501, "created_at": 1793476800}, 22
        )

        self.assertEqual(record_id, 90001)
        insert_sql, insert_params = store.conn.execute.call_args_list[-1].args
        self.assertIn("INSERT INTO public.source_records", str(insert_sql))
        self.assertEqual(insert_params[0:8], (2, "leads", "501", "source", "501", 22, "A1", '{"id":501,"created_at":1793476800}'))

    def test_mapper_marks_custom_field_projection_as_derived_record(self):
        store = object.__new__(AmoCRMMapperStore)
        store.conn = Mock()
        store.identity_registry = {3: set()}
        store.identity_registry_fields = {}
        store.section_policy = {3: "A1"}
        inserted = Mock()
        inserted.fetchone.return_value = (90002,)
        store.conn.execute.side_effect = [inserted]

        record_id = store._ensure_source_record(3, "leads", "501", None, {"id": 501}, 22)

        self.assertEqual(record_id, 90002)
        _, params = store.conn.execute.call_args_list[-1].args
        self.assertEqual(params[1:5], ("leads", "leads:501", "derived", None))

    def test_legacy_parent_upsert_returns_and_validates_owner(self):
        store = object.__new__(AmoCRMMapperStore)
        store.fill_missing = False
        store.conn = Mock()
        store.identity_registry_fields = {(2, "22"): 22}
        store.section_policy = {2: "A1"}
        response = Mock()
        response.fetchone.return_value = (77, 2, "leads")
        store.conn.execute.return_value = response

        self.assertEqual(store._ensure_source_record(
            2, "leads", "501", 77, {"id": 501}, 22
        ), 77)
        statement = str(store.conn.execute.call_args.args[0])
        self.assertIn("RETURNING record_id,section_id,record_kind", statement)
        self.assertIn("WHERE source_records.section_id=EXCLUDED.section_id", statement)
        self.assertIn("IS DISTINCT FROM", statement)

    def test_unchanged_source_record_is_read_after_noop_upsert(self):
        store = object.__new__(AmoCRMMapperStore)
        store.conn = Mock()
        store.identity_registry_fields = {(2, "22"): 22}
        store.section_policy = {2: "A1"}
        no_change = Mock()
        no_change.fetchone.return_value = None
        existing = Mock()
        existing.fetchone.return_value = (90001,)
        store.conn.execute.side_effect = [no_change, existing]

        record_id = store._ensure_source_record(
            2, "leads", "501", None, {"id": 501}, 22
        )

        self.assertEqual(record_id, 90001)
        upsert_sql = str(store.conn.execute.call_args_list[0].args[0])
        self.assertIn("IS DISTINCT FROM", upsert_sql)
        select_sql, select_params = store.conn.execute.call_args_list[1].args
        self.assertIn("SELECT record_id FROM public.source_records", str(select_sql))
        self.assertEqual(select_params, (2, "leads", "501"))

    def test_legacy_parent_upsert_rejects_different_owner(self):
        store = object.__new__(AmoCRMMapperStore)
        store.fill_missing = False
        store.conn = Mock()
        store.identity_registry_fields = {(2, "22"): 22}
        store.section_policy = {2: "A1"}
        response = Mock()
        response.fetchone.return_value = None
        store.conn.execute.return_value = response

        with self.assertRaisesRegex(RuntimeError, "Не удалось привязать amoCRM row"):
            store._ensure_source_record(2, "leads", "501", 77, {"id": 501}, 22)

    def test_derived_projection_finds_existing_row_by_canonical_parent(self):
        store = object.__new__(AmoCRMMapperStore)
        store.conn = Mock()
        response = Mock()
        response.fetchone.return_value = (152983,)
        store.conn.execute.return_value = response

        self.assertEqual(store._find_existing_typed_record(
            "src_03_amocrm_custom_fields", "record_id", 43886531,
            3, "leads", "43886531",
        ), (152983,))
        statement, params = store.conn.execute.call_args.args
        self.assertIn("LEFT JOIN public.source_records", str(statement))
        self.assertIn("sr.record_key=%s", str(statement))
        self.assertEqual(params, (3, "leads", "leads:43886531", 43886531))


if __name__ == "__main__":
    unittest.main()
