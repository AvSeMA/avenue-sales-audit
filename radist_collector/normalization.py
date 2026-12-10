from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

SAMARA = ZoneInfo("Europe/Samara")


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _attachment_details(message: dict[str, Any]) -> tuple[str | None, Any, str | None, str | None]:
    """Return filename, size, caption, URL without assuming undocumented shapes."""
    for key in ("file", "image", "audio", "video", "voice"):
        value = message.get(key)
        if not value:
            continue
        item = value if isinstance(value, dict) else {"value": value}
        name = item.get("file_name") or item.get("filename") or item.get("name")
        size = item.get("size") or item.get("file_size")
        caption = item.get("caption")
        url = item.get("url") or item.get("link") or item.get("download_url")
        return _text(name), size, _text(caption), _text(url)
    return None, None, None, None


def _has_payload(message: dict[str, Any], key: str) -> bool | None:
    # API schema has explicit nullable media fields. Missing fields mean unknown,
    # not false: this is required by the data map's null semantics.
    if key not in message:
        return None
    return message[key] is not None


def normalize_message(
    message: dict[str, Any],
    *,
    chat: dict[str, Any] | None = None,
    contact: dict[str, Any] | None = None,
    connection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Map only directly evidenced Radist fields; leave joins/derived fields absent."""
    chat = chat or {}
    contact = contact or {}
    connection = connection or {}
    author = message.get("author") if isinstance(message.get("author"), dict) else {}
    reply = message.get("reply_to") if isinstance(message.get("reply_to"), dict) else {}
    profiles = contact.get("social_profiles") or []
    if not isinstance(profiles, list):
        profiles = []
    telegram = next((p for p in profiles if isinstance(p, dict) and "telegram" in str(p.get("social_profile_type", p.get("type", ""))).lower()), {})
    max_profile = next((p for p in profiles if isinstance(p, dict) and "max" in str(p.get("social_profile_type", p.get("type", ""))).lower()), {})
    contact_phones = contact.get("phones") if isinstance(contact.get("phones"), list) else []
    contact_phone = contact.get("phone") or next(
        (item.get("value") for item in contact_phones if isinstance(item, dict) and item.get("value") is not None),
        None,
    )
    filename, size, caption, url = _attachment_details(message)
    file_payload = message.get("file")
    if isinstance(file_payload, dict):
        filename = filename or _text(file_payload.get("file_name") or file_payload.get("filename") or file_payload.get("name"))
        size = size if size is not None else file_payload.get("size", file_payload.get("file_size"))
    text_payload = message.get("text")
    text = text_payload.get("text") if isinstance(text_payload, dict) else text_payload
    text = _text(text)
    if caption is None:
        caption = _text(message.get("caption"))
    sent_at = message.get("created_at")
    sent_local_date = sent_local_time = None
    if isinstance(sent_at, str):
        try:
            parsed = datetime.fromisoformat(sent_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                # API timestamps should include a timezone. Do not silently guess
                # a zone if the source violates that contract.
                parsed = None
            else:
                local = parsed.astimezone(SAMARA)
                sent_local_date = local.date().isoformat()
                sent_local_time = local.strftime("%H:%M:%S.%f").rstrip("0").rstrip(".")
        except ValueError:
            pass

    fields = {
        "radist_message_id": _text(message.get("message_id")),
        "messenger_message_id": _text(message.get("source_message_id")),
        # amoCRM message ID is not a Radist message field in API v2.
        "amocrm_message_id": _text(message.get("amocrm_message_id")),
        # `message.chat_id` in Radist message payloads is the messenger-side
        # identifier (as shown in Radist's API response examples). The path/chat
        # object carries Radist's own chat_id.
        "radist_chat_id": _text(chat.get("chat_id")),
        "messenger_chat_id": _text(chat.get("source_chat_id") or message.get("chat_id")),
        "radist_connection_id": _text(chat.get("connection_id") or connection.get("id")),
        "connection_name": _text(connection.get("name")),
        "messenger_type": _text(connection.get("type")),
        "sent_at": sent_at,
        "sent_date_samara": sent_local_date,
        "sent_time_samara": sent_local_time,
        "direction": _text(message.get("direction")),
        "message_text": text,
        "message_type": _text(message.get("message_type")),
        "delivered_at": message.get("delivered_at"),
        "read_at": message.get("read_at"),
        "reply_to_message_id": _text(reply.get("message_id") or reply.get("source_message_id")) if reply else None,
        "has_image": _has_payload(message, "image"),
        "has_document": _has_payload(message, "file"),
        "has_video": _has_payload(message, "video"),
        "has_voice": _has_payload(message, "voice") if "voice" in message else _has_payload(message, "audio"),
        "attachment_name": filename,
        "attachment_size": _text(size),
        "attachment_caption": caption,
        "attachment_url": url,
        "send_error": {
            key: message.get(key)
            for key in ("error_at", "error_type", "error_text")
            if message.get(key) is not None
        } or None,
        # Automation/broadcast are derived only by the analysis layer.
        "is_automated": None,
        "is_broadcast": None,
        "radist_contact_id": _text(contact.get("contact_id") or chat.get("contact_id")),
        "radist_contact_name": _text(contact.get("name") or contact.get("contact_name") or chat.get("contact_name")),
        "radist_contact_phone": _text(contact_phone),
        "chat_phone": _text(chat.get("phone")),
        "telegram_user_id": _text(telegram.get("user_id")),
        "telegram_username": _text(telegram.get("username")),
        "max_user_id": _text(max_profile.get("user_id")),
        "social_profile_link": _text(telegram.get("profile_link") or telegram.get("link") or max_profile.get("profile_link") or max_profile.get("link") or chat.get("profile_link")),
        "social_profiles": contact.get("social_profiles"),
        "client_chats": contact.get("chats"),
        "author_id": _text(author.get("id")),
        "author_external_id": _text(author.get("external_id")),
        "author_name": _text(author.get("name")),
        "author_user_id": _text(author.get("user_id")),
        "author_phone": _text(author.get("phone")),
        "raw_author": author or None,
    }
    return fields


def normalize_contact(contact: dict[str, Any], social_profiles: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    profiles = social_profiles if social_profiles is not None else contact.get("social_profiles")
    profiles = profiles if isinstance(profiles, list) else []
    telegram = next((p for p in profiles if isinstance(p, dict) and "telegram" in str(p.get("social_profile_type", p.get("type", ""))).lower()), {})
    max_profile = next((p for p in profiles if isinstance(p, dict) and "max" in str(p.get("social_profile_type", p.get("type", ""))).lower()), {})
    phones = contact.get("phones")
    if not isinstance(phones, list):
        phones = []
    phone_values = [str(item.get("value")) for item in phones if isinstance(item, dict) and item.get("value") is not None]
    phone_value = contact.get("phone") or (phone_values[0] if phone_values else None)
    return {
        "radist_contact_id": _text(contact.get("contact_id") or contact.get("id")),
        "name": _text(contact.get("name") or contact.get("contact_name")),
        "phone": _text(phone_value),
        "phones": phones or None,
        "telegram_user_id": _text(telegram.get("user_id")),
        "telegram_username": _text(telegram.get("username")),
        "max_user_id": _text(max_profile.get("user_id")),
        "social_profile_link": _text(telegram.get("profile_link") or telegram.get("link") or max_profile.get("profile_link") or max_profile.get("link")),
        "social_profiles": profiles,
        "chats": contact.get("chats"),
        "raw": contact,
    }

