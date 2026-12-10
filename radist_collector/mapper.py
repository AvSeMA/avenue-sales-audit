from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from typing import Any


# Source field numbers and logical field_registry slots from the RADIST
# section of the unified data list / technical specification.
# Each group is kept separate because messages, clients, and authors have
# different identities and belong to related entities, not one wide row.
_MESSAGE_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("1", "value", "radist_message_id"),
    ("2", "value", "messenger_message_id"),
    ("3", "value", "amocrm_message_id"),
    ("4", "value", "radist_chat_id"),
    ("5", "value", "messenger_chat_id"),
    ("6", "value", "radist_channel_id"),
    ("7", "value", "channel_name"),
    ("8", "value", "messenger"),
    ("10", "value", "sent_time"),
    ("11", "value", "direction"),
    ("12", "value", "text"),
    ("13", "value", "message_type"),
    ("16", "value", "reply_to_message_id"),
    ("17", "value", "has_image"),
    ("18", "value", "has_document"),
    ("19", "value", "has_video"),
    ("20", "value", "has_voice"),
    ("21", "value", "attachment_name"),
    ("22", "value", "attachment_size"),
    ("23", "value", "attachment_caption"),
    ("24", "value", "attachment_url"),
    ("25", "value", "send_error"),
)

_CLIENT_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("29", "value", "name"),
    ("30", "value", "phone"),
    ("31", "value", "chat_phone"),
    ("32", "value", "telegram_user_id"),
    ("33", "value", "telegram_username"),
    ("34", "value", "max_user_id"),
    ("35", "value", "profile_url"),
    ("36", "value", "chat_ids"),
)

_AUTHOR_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("48", "value", "external_author_id"),
    ("49", "value", "name"),
    ("50", "value", "user_id"),
)


def _require_mapping(record: Mapping[str, Any], label: str) -> None:
    if not isinstance(record, Mapping):
        raise TypeError(f"Radist {label} must be a mapping")


def _external_id(value: Any, label: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise ValueError(f"Radist {label} is required")
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise TypeError(f"Radist {label} must be a text or integer ID")
    text = str(value)
    if required and not text.strip():
        raise ValueError(f"Radist {label} is required")
    # Keep the source's text as-is; do not strip, parse, or numerically
    # transform external IDs.
    return text


def _text(value: Any, label: str, *, allow_integer: bool = False) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if allow_integer and isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    raise TypeError(f"Radist {label} must be text or None")


def _boolean(value: Any, label: str) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    raise TypeError(f"Radist {label} must be true, false, or None")


def _timestamp_slots(value: Any, label: str) -> dict[str, date | datetime | None]:
    if value is None:
        return {"date": None, "timestamp": None}
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"Radist {label} datetime must include a timezone")
        return {"date": None, "timestamp": value.astimezone(timezone.utc)}
    if type(value) is date:
        return {"date": value, "timestamp": None}
    raise TypeError(f"Radist {label} must be datetime, date, or None")


def _mapped_fields(
    record: Mapping[str, Any],
    fields: tuple[tuple[str, str, str], ...],
    *,
    identifiers: frozenset[str] = frozenset(),
    booleans: frozenset[str] = frozenset(),
    integer_text: frozenset[str] = frozenset(),
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for number, slot, key in fields:
        value = record.get(key)
        if key in identifiers:
            value = _external_id(value, key)
        elif key in booleans:
            value = _boolean(value, key)
        else:
            value = _text(value, key, allow_integer=key in integer_text)
        result[number] = {slot: value}
    return result


def map_radist_message_to_fields(message: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Map one normalized Radist message to source field slots 1–25.

    Expected keys are the canonical names used in _MESSAGE_FIELDS. sent_at,
    delivered_at, and read_at are aware datetimes or date-only values. Send
    flags are mapped only when supplied; they are not inferred from message
    text, author, or attachment shape.
    """
    _require_mapping(message, "message")
    message_id = _external_id(message.get("radist_message_id"), "radist_message_id", required=True)

    result = _mapped_fields(
        message,
        _MESSAGE_FIELDS,
        identifiers=frozenset({
            "radist_message_id", "messenger_message_id", "amocrm_message_id", "radist_chat_id",
            "messenger_chat_id", "radist_channel_id", "reply_to_message_id",
        }),
        booleans=frozenset({"has_image", "has_document", "has_video", "has_voice"}),
        integer_text=frozenset({"attachment_size"}),
    )
    result["1"] = {"value": message_id}
    for number, key in (("9", "sent_at"), ("14", "delivered_at"), ("15", "read_at")):
        result[number] = _timestamp_slots(message.get(key), key)
    return result


def map_radist_client_to_fields(client: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Map one Radist client to source fields 28–36.

    Fields derived by matching with amoCRM (37–46) are intentionally excluded.
    """
    _require_mapping(client, "client")
    client_id = _external_id(client.get("radist_contact_id"), "radist_contact_id", required=True)
    fields = _mapped_fields(
        client,
        _CLIENT_FIELDS,
        identifiers=frozenset({"telegram_user_id", "max_user_id"}),
    )
    fields["28"] = {"value": client_id}

    chat_ids = client.get("chat_ids")
    if chat_ids is not None and (
        not isinstance(chat_ids, Sequence)
        or isinstance(chat_ids, (str, bytes, bytearray))
    ):
        raise TypeError("Radist chat_ids must be an array or None")
    if chat_ids is not None:
        fields["36"] = {"value": list(chat_ids)}
    return fields


def map_radist_author_to_fields(author: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Map Radist author data to source fields 47–50.

    amoCRM event authors and resolved CRM managers (fields 51–59) belong to
    the CRM enrichment/matching layer and are not inferred here.
    """
    _require_mapping(author, "author")
    author_id = _external_id(author.get("radist_author_id"), "radist_author_id", required=True)
    fields = _mapped_fields(
        author,
        _AUTHOR_FIELDS,
        identifiers=frozenset({"external_author_id", "user_id"}),
    )
    fields["47"] = {"value": author_id}
    return fields
