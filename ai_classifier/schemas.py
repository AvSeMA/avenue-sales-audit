from __future__ import annotations

CALL_TYPES = (
    "SALE", "COLD", "RETURN", "CONFIRM_D2", "RESCHEDULE_CANCEL",
    "QUALITY_CONTROL", "COMPLAINT", "CONFIRM_D1", "LOGISTICS",
    "PAYMENT_DOCUMENTS", "NON_TARGET", "NO_DIALOGUE", "UNKNOWN",
)
PRIMARY_PURPOSES = (
    "SALE", "CONFIRM_D2", "RESCHEDULE_CANCEL", "QUALITY_CONTROL",
    "COMPLAINT", "CONFIRM_D1", "LOGISTICS", "PAYMENT_DOCUMENTS",
    "NON_TARGET", "NO_DIALOGUE", "UNKNOWN",
)
ADDITIONAL_PURPOSES = (
    "DRY_CLEANING_UPSELL", "ADDITIONAL_SERVICE_UPSELL", "REPEAT_SALE", "SALE",
    "CONFIRMATION", "RESCHEDULE_CANCEL", "QUALITY_CONTROL", "COMPLAINT",
    "LOGISTICS", "PAYMENT_DOCUMENTS", "CALLBACK",
)

CLASSIFICATION_SCHEMA = {
    "name": "avenue_call_classification_v1_1",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "call_id", "is_live_dialogue", "primary_purpose", "call_type",
            "call_subtype", "additional_purposes", "confidence",
            "classification_reason", "evidence", "requires_transcript",
        ],
        "properties": {
            "call_id": {"type": "string"},
            "is_live_dialogue": {"type": ["boolean", "null"]},
            "primary_purpose": {"type": "string", "enum": list(PRIMARY_PURPOSES)},
            "call_type": {"type": "string", "enum": list(CALL_TYPES)},
            "call_subtype": {"type": ["string", "null"]},
            "additional_purposes": {"type": "array", "items": {"type": "string", "enum": list(ADDITIONAL_PURPOSES)}},
            "confidence": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
            "classification_reason": {"type": "string"},
            "evidence": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["source", "quote"],
                "properties": {"source": {"type": "string", "enum": ["SUMMARY", "TRANSCRIPT"]}, "quote": {"type": "string"}},
            }},
            "requires_transcript": {"type": "boolean"},
        },
    },
}

RESULT_KEYS = frozenset(CLASSIFICATION_SCHEMA["schema"]["required"])
