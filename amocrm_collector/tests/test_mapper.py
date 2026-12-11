import unittest

from amocrm_collector.mapper import MappingError, _LEAD_FIELD_KEYS, map_record


class AmoCRMMapperTests(unittest.TestCase):
    def test_all_40_documented_lead_custom_fields_have_stable_keys(self):
        self.assertEqual(len(_LEAD_FIELD_KEYS), 40)

    def test_contact_projects_source_values_and_separates_links_and_fields(self):
        raw = {
            "id": 123,
            "name": "Анна Иванова",
            "first_name": "Анна",
            "last_name": "Иванова",
            "responsible_user_id": 9,
            "created_at": 1_767_000_000,
            "custom_fields_values": [
                {"field_id": 10, "field_name": "Телефон", "field_code": "PHONE", "values": [{"value": "+7 999"}]},
                {"field_id": 11, "field_name": "Email", "field_code": "EMAIL", "values": [{"value": "a@example.com", "enum_code": "WORK"}]},
            ],
            "_embedded": {
                "leads": [{"id": 456}],
                "companies": [{"id": 789}],
                "tags": [{"id": 12, "name": "VIP"}],
            },
        }
        result = map_record("contacts", raw)
        contact = result.records[0]
        self.assertEqual(contact.external_id, "123")
        self.assertEqual(contact.fields["first_name"], "Анна")
        self.assertEqual(contact.fields["phones"][0]["field_id"], 10)
        self.assertEqual(contact.fields["emails"][0]["values"][0]["enum_code"], "WORK")
        self.assertEqual({(r.relation_type, r.related_id) for r in result.relations}, {
            ("lead", "456"), ("company", "789"), ("tag", "12")
        })
        self.assertEqual(result.custom_fields[0].value, "+7 999")
        self.assertEqual(contact.fields["raw"], raw)

    def test_lead_maps_documented_core_and_custom_business_field_without_calculation(self):
        raw = {
            "id": 100,
            "name": "Заказ",
            "price": 12500,
            "pipeline_id": 379278,
            "status_id": 101,
            "loss_reason_id": 7,
            "custom_fields_values": [
                {"field_id": 55, "field_name": "Основная услуга", "field_code": "SERVICE", "values": [{"value": "Генеральная"}]}
            ],
            "_embedded": {"contacts": [{"id": 5, "is_main": True}, {"id": 6}]},
        }
        result = map_record("leads", raw)
        lead = result.records[0]
        self.assertEqual(lead.fields["budget"], 12500)
        self.assertEqual(lead.fields["loss_reason_id"], "7")
        self.assertEqual(lead.fields["main_contact_id"], "5")
        self.assertEqual([r.related_id for r in result.relations if r.relation_type == "contact"], ["5", "6"])
        self.assertEqual(result.custom_fields[0].document_key, "primary_service")
        self.assertEqual(result.custom_fields[0].value, "Генеральная")
        self.assertNotIn("normalized_phone", lead.fields)
        self.assertNotIn("customer_status_at_call", lead.fields)

    def test_time_values_are_utc_and_invalid_values_remain_null(self):
        result = map_record("contacts", {"id": "1", "created_at": "2026-01-01T10:00:00+04:00", "updated_at": "bad"})
        self.assertEqual(result.records[0].fields["created_at"], "2026-01-01T06:00:00Z")
        self.assertIsNone(result.records[0].fields["updated_at"])

    def test_history_event_is_preserved_as_a_row_without_invented_previous_state(self):
        raw = {"id": "event-1", "type": "lead_status_changed", "entity_type": "lead", "entity_id": 77,
               "created_by": 9, "created_at": 1767000000, "value_after": [{"lead_status": {"id": 20}}]}
        mapped = map_record("events", raw).records[0]
        self.assertEqual(mapped.fields["entity_id"], "77")
        self.assertIsNone(mapped.fields["value_before"])
        self.assertEqual(mapped.fields["value_after"], raw["value_after"])
        self.assertEqual(mapped.fields["raw"], raw)

    def test_call_note_becomes_note_and_call_rows_keyed_to_source_note(self):
        raw = {"id": "n-1", "note_type": "call_in", "created_at": 1767000000,
               "entity_type": "contact", "entity_id": 23,
               "params": {"uniq": "pbx-uuid", "phone": "+7999", "duration": 45}}
        result = map_record("contacts_notes", raw)
        by_type = {row.entity_type: row for row in result.records}
        self.assertEqual(set(by_type), {"notes", "calls"})
        self.assertEqual(by_type["calls"].fields["uuid"], "pbx-uuid")
        self.assertEqual(by_type["calls"].fields["direction"], "incoming")
        self.assertEqual(by_type["calls"].fields["client_phone"], "+7999")
        self.assertIsNone(by_type["calls"].fields["employee_phone"])
        self.assertEqual(by_type["notes"].fields["text"], None)

    def test_talk_does_not_infer_closed_time_from_updated_at(self):
        raw = {"id": 8, "chat_id": "chat-1", "contact_id": 7, "updated_at": 1767000000}
        result = map_record("talks", raw)
        self.assertIsNone(result.records[0].fields["closed_at"])
        self.assertEqual({(r.relation_type, r.related_id) for r in result.relations}, {("contact", "7"), ("chat", "chat-1")})

    def test_contact_chat_links_are_normalized(self):
        result = map_record("contact_chats", {"contact_id": 4, "chats": [{"chat_id": "c-1"}, {"id": "c-2"}]})
        self.assertEqual(result.records[0].external_id, "4")
        self.assertEqual([r.related_id for r in result.relations], ["c-1", "c-2"])

    def test_unknown_resource_is_preserved_and_missing_id_is_rejected(self):
        raw = {"id": "abc", "extra": {"keep": True}}
        mapped = map_record("new_api_resource", raw).records[0]
        self.assertEqual(mapped.fields["raw"], raw)
        with self.assertRaises(MappingError):
            map_record("contacts", {"name": "no ID"})


if __name__ == "__main__":
    unittest.main()
