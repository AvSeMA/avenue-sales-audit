from __future__ import annotations

import hashlib
import json
import re
from typing import Any

_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ()\-]{7,}\d)(?!\w)")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_ADDRESS = re.compile(r"\b(?:ул(?:ица)?|пр(?:оспект)?|пер(?:еулок)?|д(?:ом)?|кв(?:артира)?)\.?\s*[^,;\n]{1,60}", re.I)
_NAME = re.compile(r"\b[А-ЯЁ][а-яё-]{1,30}(?:\s+[А-ЯЁ][а-яё-]{1,30}){1,2}\b")


def mask_text(text: str | None, known_pii: list[str] | None = None) -> str | None:
    if text is None:
        return None
    result = str(text)
    # Replace longest values first; markers are stable within the submitted text.
    values = sorted({v.strip() for v in (known_pii or []) if v and v.strip()}, key=len, reverse=True)
    for i, value in enumerate(values, 1):
        result = re.sub(re.escape(value), f"[PERSON_{i}]", result, flags=re.I)
    result = _EMAIL.sub("[EMAIL]", result)
    result = _PHONE.sub("[PHONE]", result)
    result = _ADDRESS.sub("[ADDRESS]", result)
    result = _NAME.sub("[PERSON]", result)
    return result


def build_payload(call: dict[str, Any], level: int, known_pii: list[str] | None = None) -> dict[str, Any]:
    if level not in (1, 2):
        raise ValueError("input level must be 1 or 2")
    summary = mask_text(call.get("call_summary"), known_pii)
    transcript = mask_text(call.get("transcript_text"), known_pii) if level == 2 else None
    # Only the allowlisted logical contract is passed to the provider.
    context = {
        "call_id": str(call["call_id"]),
        "call_at": call.get("call_at").isoformat() if hasattr(call.get("call_at"), "isoformat") else call.get("call_at"),
        "direction": call.get("direction"),
        "talk_time": call.get("talk_time"),
        "has_open_deal": call.get("has_open_deal"),
        "open_deals_count": call.get("open_deals_count"),
        "stage_id_at_call": call.get("stage_id_at_call"),
        "stage_name_at_call": call.get("stage_name_at_call"),
        "has_successful_deal_350d": call.get("has_successful_deal_350d"),
        "days_since_last_success": call.get("days_since_last_success"),
        "cleaning_date_at_call": call.get("cleaning_date_at_call"),
        "days_until_cleaning": call.get("days_until_cleaning"),
        "client_history_complete": bool(call.get("client_history_complete", False)),
        "preliminary_type": call.get("preliminary_type"),
        "preliminary_live": call.get("preliminary_live"),
        "input_level": level,
        "call_summary": summary,
        "transcript_text": transcript,
    }
    return context


def classification_hash(payload: dict[str, Any], *, rules_version: str, prompt_version: str, model_id: str) -> str:
    material = {"payload": payload, "rules_version": rules_version, "prompt_version": prompt_version, "model_id": model_id}
    canonical = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=lambda value: value.isoformat() if hasattr(value, "isoformat") else str(value))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
