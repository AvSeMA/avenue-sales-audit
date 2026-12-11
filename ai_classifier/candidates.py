from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class CandidateStatus(StrEnum):
    READY = "READY"
    EXCLUDED = "EXCLUDED"
    BLOCKED_DATA = "BLOCKED_DATA"


@dataclass(frozen=True)
class CandidateCheck:
    status: CandidateStatus
    reason: str


def has_usable_text(value: Any) -> bool:
    if value is None:
        return False
    normalized = " ".join(str(value).split()).strip().lower()
    return normalized not in {"", "-", "—", "–", "нет", "null", "none"}


def check_candidate(call: dict[str, Any], allowed_manager_ids: set[str]) -> CandidateCheck:
    """Fail-closed, free filters. Never substitute CRM deal owner for PBX agent."""
    # These rules must win even if another mapped stage is incomplete.
    if call.get("is_missed") is True:
        return CandidateCheck(CandidateStatus.EXCLUDED, "MISSED_CALL")
    if "needs_ai_classification" in call:
        if call.get("needs_ai_classification") is False:
            return CandidateCheck(CandidateStatus.EXCLUDED, "AUTO_CLASSIFIED_NO_AI_REQUIRED")
        if call.get("needs_ai_classification") is not True:
            return CandidateCheck(CandidateStatus.BLOCKED_DATA, "AI_ROUTING_UNKNOWN")
    if call.get("is_missed") is not False:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "CALL_STATUS_UNKNOWN")
    if call.get("source_map_complete") is False:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "MAPPED_CONTEXT_INCOMPLETE")
    if not has_usable_text(call.get("call_summary")) and not has_usable_text(call.get("transcript_text")):
        return CandidateCheck(CandidateStatus.EXCLUDED, "EMPTY_TEXT")
    direction = call.get("direction")
    if direction not in {"inbound", "outbound"}:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "DIRECTION_UNKNOWN")
    manager_id = call.get("manager_id")
    if not manager_id:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "PBX_MANAGER_UNKNOWN")
    if not allowed_manager_ids:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "MANAGER_ALLOWLIST_NOT_CONFIGURED")
    if str(manager_id) not in allowed_manager_ids:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "MANAGER_NOT_ALLOWLISTED")
    if call.get("call_at") is None:
        return CandidateCheck(CandidateStatus.BLOCKED_DATA, "CALL_TIME_UNKNOWN")
    return CandidateCheck(CandidateStatus.READY, "ELIGIBLE_FOR_FREE_OR_AI_CLASSIFICATION")
