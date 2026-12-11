from __future__ import annotations

import re
from typing import Any

from .schemas import ADDITIONAL_PURPOSES, CALL_TYPES, PRIMARY_PURPOSES, RESULT_KEYS

WS = re.compile(r"\s+")


class ContractError(ValueError):
    pass


def _contains_quote(quote: str, text: str | None) -> bool:
    if not text:
        return False
    return WS.sub(" ", quote).strip() in WS.sub(" ", text).strip()


def validate_result(result: Any, *, call_id: str, level: int,
                    summary_sent: str | None, transcript_sent: str | None) -> dict[str, Any]:
    if not isinstance(result, dict) or set(result) != RESULT_KEYS:
        raise ContractError("response keys do not match strict schema")
    if result["call_id"] != call_id:
        raise ContractError("response call_id mismatch")
    if result["primary_purpose"] not in PRIMARY_PURPOSES or result["call_type"] not in CALL_TYPES:
        raise ContractError("invalid classification enum")
    if result["confidence"] not in {"HIGH", "MEDIUM", "LOW"}:
        raise ContractError("invalid confidence")
    if result["is_live_dialogue"] is not None and not isinstance(result["is_live_dialogue"], bool):
        raise ContractError("invalid live-dialogue value")
    if not isinstance(result["requires_transcript"], bool):
        raise ContractError("requires_transcript must be boolean")
    if result["call_subtype"] is not None and not isinstance(result["call_subtype"], str):
        raise ContractError("invalid call_subtype")
    if not isinstance(result["additional_purposes"], list):
        raise ContractError("additional_purposes must be an array")
    if not isinstance(result["evidence"], list):
        raise ContractError("evidence must be an array")
    if len(set(result["additional_purposes"])) != len(result["additional_purposes"]):
        raise ContractError("duplicate additional purpose")
    if any(x not in ADDITIONAL_PURPOSES for x in result["additional_purposes"]):
        raise ContractError("invalid additional purpose")
    if not isinstance(result["classification_reason"], str):
        raise ContractError("classification_reason must be a string")
    for item in result["evidence"]:
        if not isinstance(item, dict) or set(item) != {"source", "quote"}:
            raise ContractError("invalid evidence shape")
        source_text = summary_sent if item["source"] == "SUMMARY" else transcript_sent if item["source"] == "TRANSCRIPT" else None
        if not isinstance(item["quote"], str) or not item["quote"].strip() or not _contains_quote(item["quote"], source_text):
            raise ContractError("evidence is not a literal quote from the sent text")
    if level == 1 and (result["confidence"] != "HIGH" or result["requires_transcript"]):
        raise ContractError("level 1 result requires level 2")
    if level == 2 and result["requires_transcript"]:
        raise ContractError("level 2 cannot require another transcript")
    if result["is_live_dialogue"] is False and (result["primary_purpose"], result["call_type"]) != ("NO_DIALOGUE", "NO_DIALOGUE"):
        raise ContractError("non-live call must be NO_DIALOGUE")
    if result["primary_purpose"] == "SALE" and result["call_type"] not in {"SALE", "COLD", "RETURN", "UNKNOWN"}:
        raise ContractError("programmatic sale class was pre-assigned incorrectly")
    if result["primary_purpose"] != "SALE" and result["call_type"] != result["primary_purpose"]:
        raise ContractError("non-sales type must equal primary purpose")
    return result


def is_audit_eligible(result: dict[str, Any], *, final_type: str, level: int) -> bool:
    if final_type not in {"SALE", "COLD", "RETURN", "CONFIRM_D2", "RESCHEDULE_CANCEL", "QUALITY_CONTROL", "COMPLAINT"}:
        return False
    return level in (1, 2) and result["is_live_dialogue"] is True and result["confidence"] == "HIGH" and not result["requires_transcript"] and bool(result["classification_reason"].strip()) and bool(result["evidence"])
