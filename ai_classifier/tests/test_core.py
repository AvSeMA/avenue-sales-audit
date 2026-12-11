from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from ai_classifier.candidates import CandidateStatus, check_candidate, has_usable_text
from ai_classifier.context_builder import build_payload, classification_hash
from ai_classifier.rules import days_until_cleaning, enforce_confirmation_date, history_has_success_in_window, resolve_final_type
from ai_classifier.source_adapter import _direction, _nullable_bool, row_to_call, rows_to_calls
from ai_classifier.validator import ContractError, is_audit_eligible, validate_result

UTC = timezone.utc


def call(**kwargs):
    base = {"call_id": "opaque-1", "is_missed": False, "call_summary": "Обсудили стоимость уборки по телефону +7 999 111-22-33", "transcript_text": "Менеджер: Обсудили стоимость уборки.", "direction": "outbound", "manager_id": "17", "call_at": datetime(2026, 12, 4, 10, tzinfo=UTC), "talk_time": 60, "has_open_deal": False, "has_successful_deal_350d": False, "client_history_complete": True}
    base.update(kwargs)
    return base


def result(**kwargs):
    base = {"call_id": "opaque-1", "is_live_dialogue": True, "primary_purpose": "SALE", "call_type": "SALE", "call_subtype": None, "additional_purposes": [], "confidence": "HIGH", "classification_reason": "Обсуждали стоимость услуги", "evidence": [{"source": "SUMMARY", "quote": "Обсудили стоимость уборки"}], "requires_transcript": False}
    base.update(kwargs)
    return base


class ClassifierCoreTests(unittest.TestCase):
    def test_hard_filters(self):
        allowed = {"17"}
        self.assertEqual(check_candidate(call(is_missed=True), allowed).status, CandidateStatus.EXCLUDED)
        self.assertEqual(check_candidate(call(is_missed=None), allowed).reason, "CALL_STATUS_UNKNOWN")
        self.assertEqual(check_candidate(call(call_summary="—", transcript_text=" "), allowed).reason, "EMPTY_TEXT")
        self.assertEqual(check_candidate(call(direction=None), allowed).reason, "DIRECTION_UNKNOWN")
        self.assertEqual(check_candidate(call(manager_id="x"), allowed).reason, "MANAGER_NOT_ALLOWLISTED")
        self.assertEqual(check_candidate(call(manager_id=None), allowed).reason, "PBX_MANAGER_UNKNOWN")
        self.assertEqual(check_candidate(call(), allowed).status, CandidateStatus.READY)
        self.assertFalse(has_usable_text(" - "))
        self.assertEqual(check_candidate(call(needs_ai_classification=False), allowed).reason, "AUTO_CLASSIFIED_NO_AI_REQUIRED")
        self.assertEqual(check_candidate(call(needs_ai_classification=None), allowed).reason, "AI_ROUTING_UNKNOWN")
        self.assertEqual(check_candidate(call(is_missed=True, source_map_complete=False), allowed).reason, "MISSED_CALL")
        self.assertEqual(check_candidate(call(source_map_complete=False), allowed).reason, "MAPPED_CONTEXT_INCOMPLETE")

    def test_production_adapter_is_exact_and_fail_closed(self):
        self.assertEqual(_direction("Входящий"), "inbound")
        self.assertIsNone(_direction("неизвестно"))
        self.assertTrue(_nullable_bool("Да"))
        self.assertFalse(_nullable_bool("Нет"))
        self.assertIsNone(_nullable_bool("не проверено"))
        row = {
            "source_record_id": 9, "call_id": "sum-1", "is_missed": False,
            "call_summary": "Обсуждали уборку", "transcript_text": "Полная расшифровка",
            "direction_raw": "outgoing", "manager_id": "pbx-7", "pbx_call_at": datetime(2026, 12, 4, tzinfo=UTC),
            "summari_call_at": datetime(2026, 12, 4, tzinfo=UTC),
            "talk_time": 60, "has_open_deal": False, "has_successful_deal_350d": False,
            "client_history_complete_raw": "true", "days_until_cleaning": None,
            "preliminary_type": "UNKNOWN", "preliminary_live": None, "preliminary_confidence": None,
            "needs_ai_raw": "yes", "preliminary_audit_eligible": False,
            "has_crm_map": True, "has_pbx_map": True, "has_rule_map": True,
        }
        call = row_to_call(row)
        self.assertEqual(call["call_id"], "sum-1")
        self.assertEqual(call["source_record_id"], 9)
        self.assertEqual(call["direction"], "outbound")
        self.assertTrue(call["source_map_complete"])
        self.assertTrue(call["needs_ai_classification"])
        missing_pbx = row_to_call({**row, "pbx_call_at": None, "has_pbx_map": False})
        self.assertIsNone(missing_pbx["call_at"])
        self.assertEqual(missing_pbx["filter_at"], row["summari_call_at"])
        self.assertFalse(missing_pbx["source_map_complete"])
        with self.assertRaisesRegex(ValueError, "one-to-one"):
            rows_to_calls([row, row])

    def test_context_allowlist_and_pii_mask(self):
        payload = build_payload(call(), 1, ["Ирина Иванова"])
        encoded = str(payload)
        self.assertNotIn("+7 999 111-22-33", encoded)
        self.assertNotIn("transcript_text': 'Менеджер", encoded)
        self.assertEqual(payload["transcript_text"], None)
        named = build_payload(call(call_summary="Позвонила Анна Иванова"), 1)
        self.assertNotIn("Анна Иванова", str(named))
        self.assertNotIn("manager_id", payload)
        digest = classification_hash(payload, rules_version="r1", prompt_version="p1", model_id="m1")
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, classification_hash(payload, rules_version="r1", prompt_version="p1", model_id="m1"))
        self.assertNotEqual(digest, classification_hash(payload, rules_version="r2", prompt_version="p1", model_id="m1"))

    def test_sale_decision_and_history(self):
        self.assertEqual(resolve_final_type("SALE", "inbound", None, None, False), "SALE")
        self.assertEqual(resolve_final_type("SALE", "outbound", True, False, False), "SALE")
        self.assertEqual(resolve_final_type("SALE", "outbound", False, True, True), "RETURN")
        self.assertEqual(resolve_final_type("SALE", "outbound", False, False, True), "COLD")
        self.assertEqual(resolve_final_type("SALE", "outbound", False, False, False), "UNKNOWN")
        t = datetime(2026, 12, 11, 12, tzinfo=UTC)
        self.assertTrue(history_has_success_in_window(t, [t - timedelta(days=350)]))
        self.assertFalse(history_has_success_in_window(t, [t - timedelta(days=350, seconds=1)]))
        self.assertFalse(history_has_success_in_window(t, [t + timedelta(seconds=1)]))
        self.assertEqual(enforce_confirmation_date("CONFIRM_D2", 2), "CONFIRM_D2")
        self.assertEqual(enforce_confirmation_date("CONFIRM_D2", 3), "UNKNOWN")
        self.assertEqual(enforce_confirmation_date("CONFIRM_D1", 4, organizational_goal_proven=True), "LOGISTICS")

    def test_cleaning_date_uses_samara_local_calendar_date(self):
        call_at = datetime(2026, 12, 1, 21, 30, tzinfo=UTC)  # 2 Dec local
        self.assertEqual(days_until_cleaning(call_at, date(2026, 12, 4)), 2)

    def test_quote_validation_and_stage_rules(self):
        source = "Обсудили стоимость уборки по телефону [PHONE]"
        good = result(evidence=[{"source": "SUMMARY", "quote": "Обсудили стоимость уборки"}])
        self.assertEqual(validate_result(good, call_id="opaque-1", level=1, summary_sent=source, transcript_sent=None), good)
        with self.assertRaises(ContractError):
            validate_result(result(evidence=[{"source": "SUMMARY", "quote": "Сделали скидку"}]), call_id="opaque-1", level=2, summary_sent=source, transcript_sent=None)
        with self.assertRaises(ContractError):
            validate_result(result(requires_transcript=True, confidence="MEDIUM"), call_id="opaque-1", level=1, summary_sent=source, transcript_sent=None)
        self.assertTrue(is_audit_eligible(good, final_type="COLD", level=2))
        self.assertFalse(is_audit_eligible(good, final_type="CONFIRM_D1", level=2))
        self.assertFalse(is_audit_eligible(result(confidence="MEDIUM"), final_type="SALE", level=2))

    def test_nonlive_and_non_sales_type_invariants(self):
        with self.assertRaises(ContractError):
            validate_result(result(is_live_dialogue=False), call_id="opaque-1", level=2, summary_sent="x", transcript_sent="x")
        with self.assertRaises(ContractError):
            validate_result(result(primary_purpose="COMPLAINT", call_type="SALE"), call_id="opaque-1", level=2, summary_sent="x", transcript_sent="x")


if __name__ == "__main__":
    unittest.main()
