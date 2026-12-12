"""Map amoCRM into existing source_records and approved typed public.src_* tables.

The existing source_records table is the parent identity/raw-history store required
by the database's snapshot triggers. Typed field values go only to the approved
amoCRM src_01–src_14 tables. This module performs no DDL and creates no tables.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from .mapper import MappedRecord, map_record

ALLOWED_SECTION_IDS = frozenset({1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14})
ALLOWED_TABLE = re.compile(r"^src_(?:0[1-9]|1[0-4])_amocrm_[a-z0-9_]+$")

# API resources are mapped to the document sections whose fields describe them.
_SECTION_BY_ENTITY = {
    "contacts": 1,
    "leads": 2,
    "events_lead": 4,
    "events_contact": 5,
    "events_task": 9,
    "events_talk": 10,
    "notes": 6,
    "calls": 7,
    "tasks": 8,
    "talks": 10,
    "contact_chats": 10,
    "users": 11,
    "pipelines": 12,
    "pipeline_statuses": 12,
    "loss_reasons": 12,
    "lead_custom_fields": 13,
    "contact_custom_fields": 13,
    "custom_field_enums": 13,
    "event_types": 14,
    "task_types": 14,
}

_FIELDS: dict[str, dict[str, int]] = {
    "contacts": {
        "id": 1, "first_name": 2, "last_name": 3, "name": 4,
        "phones": 5, "phone_type": 6, "email": 7, "responsible_user_id": 8,
        "created_by": 9, "created_at": 10, "updated_by": 11, "updated_at": 12,
        "group_id": 13, "lead_ids": 14, "company_ids": 15, "tag_ids": 16,
        "tag_names": 17, "custom_field_ids": 18, "custom_field_values": 19,
        "is_deleted": 20, "merged_with_id": 21,
    },
    "leads": {
        "id": 22, "name": 23, "budget": 24, "pipeline_id": 25, "stage_id": 26,
        "responsible_user_id": 27, "created_by": 28, "updated_by": 29,
        "created_at": 30, "updated_at": 31, "closed_at": 32,
        "loss_reason_id": 33, "main_contact_id": 34, "contact_ids": 35,
        "company_id": 36, "source_id": 37, "tag_ids": 38, "tag_names": 39,
        "is_deleted": 40, "group_id": 41, "closest_task_at": 42,
    },
    "notes": {
        "id": 130, "note_type": 131, "text": 132, "created_by": 133,
        "updated_by": 134, "created_at": 135, "updated_at": 136,
        "entity_type": 137, "contact_id": 138, "lead_id": 139,
        "responsible_user_id": 140, "source": 141, "attachment_url": 142,
        "attachment_name": 143, "attachment_id": 144, "is_deleted": 145,
        "previous_version_text": 146,
    },
    "calls": {
        "note_id": 147, "uuid": 148, "direction": 149, "call_at": 150,
        "client_phone": 151, "employee_phone": 152, "duration": 153,
        "status": 154, "result": 155, "employee_id": 156,
        "contact_id": 157, "lead_id": 158, "audio_url": 159,
        "telephony_source": 160, "call_event_id": 161,
    },
    "tasks": {
        "id": 162, "task_type_name": 163, "task_type_id": 164,
        "text": 165, "created_by": 166, "responsible_user_id": 167,
        "updated_by": 168, "created_at": 169, "updated_at": 170,
        "complete_till": 171, "duration": 172, "is_completed": 173,
        "completed_at": 174, "result": 175, "completed_by": 176,
        "entity_type": 177, "contact_id": 178, "lead_id": 179,
        "group_id": 180,
    },
    "events_lead": {
        "id": 83, "lead_id": 84, "created_at": 85, "created_by": 86,
        "old_stage_id": 87, "new_stage_id": 88,
        "old_responsible_user_id": 89, "new_responsible_user_id": 90,
        "old_budget": 91, "new_budget": 92, "old_name": 93, "new_name": 94,
        "changed_custom_field_id": 95, "old_field_value": 96, "new_field_value": 97,
        "old_pipeline_id": 98, "new_pipeline_id": 99,
        "added_tag": 100, "removed_tag": 101,
        "contact_linked_id": 102, "contact_unlinked_id": 103,
        "is_created": 104, "is_deleted": 105, "is_restored": 106,
        "is_merged": 107, "loss_reason_changed": 108,
    },
    "events_contact": {
        "id": 109, "contact_id": 110, "created_at": 111, "created_by": 112,
        "is_created": 113, "old_name": 114, "new_name": 115,
        "old_phone": 116, "new_phone": 117,
        "old_responsible_user_id": 118, "new_responsible_user_id": 119,
        "changed_custom_field_id": 120, "old_field_value": 121, "new_field_value": 122,
        "added_tag": 123, "removed_tag": 124,
        "lead_linked_id": 125, "lead_unlinked_id": 126,
        "is_merged": 127, "is_deleted": 128, "is_restored": 129,
    },
    "talks": {
        "id": 201, "talk_id": 201, "chat_id": 202, "contact_id": 203,
        "lead_id": 204, "entity_type": 205, "entity_id": 206,
        "created_at": 207, "closed_at": 208, "status": 209,
        "responsible_user_id": 210, "origin_id": 211, "source_id": 211,
        "channel_id": 212, "message_id": 213, "incoming_event_id": 214,
        "outgoing_event_id": 215, "message_at": 216, "author_id": 217,
        "direction": 218,
        "is_created": 219, "is_closed": 220, "is_reopened": 221,
        "contact_link_id": 222,
    },
    "contact_chats": {"chat_id": 202, "contact_id": 203, "contact_link_id": 222},
    "events_task": {
        "id": 181, "task_id": 182, "created_at": 183, "created_by": 184,
        "is_created": 185, "is_completed": 186, "is_reopened": 187,
        "is_deleted": 188, "old_deadline": 189, "new_deadline": 190,
        "old_responsible_user_id": 191, "new_responsible_user_id": 192,
        "old_text": 193, "new_text": 194,
        "old_task_type_id": 195, "new_task_type_id": 196,
        "is_result_added": 197, "old_result": 198, "new_result": 199,
        "relation_changed": 200,
    },
    "users": {"id": 223, "name": 224, "is_active": 225, "group_id": 226,
              "group_name": 227, "role_id": 228, "role_name": 229},
    "pipelines": {"id": 230, "name": 231},
    "pipeline_statuses": {"id": 232, "pipeline_id": 230, "name": 233,
                          "sort": 234, "type": 235, "is_system": 236,
                          "is_editable": 237, "color": 238},
    "loss_reasons": {"id": 239, "name": 240},
    "lead_custom_fields": {"id": 241, "name": 242, "code": 243, "type": 244,
                            "entity_type": 245, "group_id": 246, "group_name": 247,
                            "sort": 248, "enum_id": 249, "enum_name": 250,
                            "is_predefined": 251, "is_required": 252,
                            "required_status_ids": 253, "is_editable": 254,
                            "is_multiple": 255},
    "contact_custom_fields": {"id": 241, "name": 242, "code": 243, "type": 244,
                               "entity_type": 245, "group_id": 246, "group_name": 247,
                               "sort": 248, "enum_id": 249, "enum_name": 250,
                               "is_predefined": 251, "is_required": 252,
                               "required_status_ids": 253, "is_editable": 254,
                               "is_multiple": 255},
    "custom_field_enums": {"id": 241, "name": 242, "code": 243, "type": 244,
                            "entity_type": 245, "group_id": 246, "group_name": 247,
                            "sort": 248, "enum_id": 249, "enum_name": 250,
                            "is_predefined": 251, "is_required": 252,
                            "required_status_ids": 253, "is_editable": 254,
                            "is_multiple": 255},
    "event_types": {"id": 258, "name": 259, "entity_type": 260},
    "task_types": {"id": 256, "name": 257},
}

_SECTION_IDENTITY_FIELD = {
    1: 1, 2: 22, 3: 22, 4: 83, 5: 109, 6: 130, 7: 147, 8: 162,
    9: 181, 10: 201, 11: 223, 12: 230, 13: 241, 14: 256,
}

# Section 3 source IDs are taken from the approved field list.  Using these IDs
# avoids shifting values when amoCRM changes the order or labels of fields.
_LEAD_AMOCRM_FIELD_NUMBERS = {
    "2302381": 43, "2302383": 44, "2302385": 45, "2301517": 46,
    "1596476": 47, "1596346": 48, "1596342": 49, "1596354": 50,
    "1596356": 51, "1596358": 52, "1983923": 53, "1983925": 54,
    "1983921": 55, "2300567": 56, "2302441": 57, "2302343": 58,
    "2304755": 59, "1596448": 60, "2000813": 61, "1596598": 62,
    "1596814": 63, "1596818": 64, "2304729": 65, "2301505": 66,
    "2301127": 67, "2305255": 68, "2304691": 69, "2304547": 70,
    "2304771": 71, "2304773": 72, "2304769": 73, "2261413": 74,
    "2261415": 75, "2261417": 76, "2261419": 77, "2261421": 78,
    "2261429": 79,
}

_REFERENCE_LOOKUPS = {
    (4, 87): (12, 232, 233), (4, 88): (12, 232, 233),
    (4, 89): (11, 223, 224), (4, 90): (11, 223, 224),
    (4, 98): (12, 230, 231), (4, 99): (12, 230, 231),
    (4, 102): (1, 1, 4), (4, 103): (1, 1, 4),
    (4, 108): (12, 239, 240),
    (5, 118): (11, 223, 224), (5, 119): (11, 223, 224),
    (5, 121): (13, 249, 250), (5, 122): (13, 249, 250),
    (5, 125): (2, 22, 23), (5, 126): (2, 22, 23),
    (9, 195): (14, 256, 257), (9, 196): (14, 256, 257),
}


def _stable_record_id(section_id: int, entity_type: str, external_id: str) -> int:
    """Produce a deterministic signed-bigint PK without altering source IDs."""
    if external_id.isdecimal() and len(external_id) < 19:
        value = int(external_id)
        if value <= 9_223_372_036_854_775_807:
            return value
    digest = hashlib.sha256(f"amocrm:{section_id}:{entity_type}:{external_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFF_FFFF_FFFF_FFFF


def _first(raw: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in raw:
            return raw[name]
    return None


def _items(raw: Any) -> list[Any]:
    return raw if isinstance(raw, list) else ([raw] if raw is not None else [])


def _id_values(raw: Any) -> list[str]:
    values = []
    for item in _items(raw):
        value = item.get("id") if isinstance(item, Mapping) else item
        if value is not None:
            values.append(str(value))
    return values


def _tag_values(raw: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    embedded = raw.get("_embedded") if isinstance(raw.get("_embedded"), Mapping) else {}
    tags = _items(embedded.get("tags", raw.get("tags")))
    ids, names = [], []
    for tag in tags:
        if isinstance(tag, Mapping):
            if tag.get("id") is not None:
                ids.append(str(tag["id"]))
            if tag.get("name") is not None:
                names.append(str(tag["name"]))
    return ids, names


def _custom_field_value(field: Mapping[str, Any]) -> Any:
    result = []
    for item in _items(field.get("values")):
        result.append(item.get("value") if isinstance(item, Mapping) and "value" in item else item)
    if len(result) == 1:
        return result[0]
    return result or None


def _raw_for(record: MappedRecord) -> dict[str, Any]:
    value = record.fields.get("raw")
    return value if isinstance(value, dict) else {}


def _source_timestamp(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, tz=timezone.utc)
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _event_side(raw: Mapping[str, Any], side: str) -> dict[str, Any]:
    """Flatten amoCRM's value_before/value_after array without guessing values."""
    result: dict[str, Any] = {}
    for item in _items(raw.get(side)):
        if isinstance(item, Mapping):
            result.update(item)
    return result


def _nested_id(value: Any, *keys: str) -> Any:
    """Read a scalar or an object's id from an amoCRM event value."""
    if isinstance(value, Mapping):
        for key in keys:
            if key in value:
                nested = value[key]
                if isinstance(nested, Mapping):
                    return _first(nested, "id", "value", "name", "text")
                return nested
        return _first(value, "id", "value", "name", "text")
    return value


def _ref_display(value: Any) -> Any:
    """Preserve both label and referenced ID for dual-column registry fields."""
    if isinstance(value, Mapping):
        result = {}
        identifier = _first(value, "id", "field_id", "enum_id", "user_id")
        label = _first(value, "name", "text", "value", "label")
        if identifier is not None:
            result["reference_id"] = identifier
        if label is not None:
            result["display_name"] = label
        return result or None
    return {"display_name": value} if value is not None else None


def _event_projection(value: Any) -> Any:
    if isinstance(value, Mapping):
        nested = [item for item in value.values() if isinstance(item, Mapping)]
        if len(nested) == 1 and len(value) == 1:
            return _event_projection(nested[0])
        if "timestamp" in value:
            return value["timestamp"]
        if any(key in value for key in ("id", "field_id", "enum_id", "user_id")):
            return _ref_display(value)
        if any(key in value for key in ("text", "value", "name", "label")):
            return _first(value, "text", "value", "name", "label")
    return value


def _event_flag(kind: str, candidates: set[str], *, present: bool = True) -> bool | None:
    return True if present and kind in candidates else None


def _map_history_event(entity: str, raw: dict[str, Any], put) -> None:
    """Populate documented before/after and event-kind fields when API has evidence."""
    kind = str(raw.get("type") or "").casefold()
    before = _event_side(raw, "value_before")
    after = _event_side(raw, "value_after")

    def pair(old_field: str, new_field: str, *keys: str) -> None:
        for key in keys:
            if key in before:
                put(old_field, _event_projection(before[key]))
                break
        for key in keys:
            if key in after:
                put(new_field, _event_projection(after[key]))
                break

    pair("old_responsible_user_id", "new_responsible_user_id", "responsible_user", "responsible_user_id")
    pair("old_name", "new_name", "name", "lead_name", "contact_name", "name_field_value")
    pair("old_field_value", "new_field_value", "custom_field_value", "field_value", "value")
    pair("old_deadline", "new_deadline", "task_deadline", "complete_till", "deadline")
    pair("old_text", "new_text", "task", "text")
    pair("old_task_type_id", "new_task_type_id", "task_type")
    pair("old_result", "new_result", "task_result", "result")

    if entity == "events_lead":
        pair("old_stage_id", "new_stage_id", "lead_status", "status")
        pair("old_budget", "new_budget", "price", "budget")
        for field, side_data in (("old_budget", before), ("new_budget", after)):
            sale = side_data.get("sale_field_value")
            if isinstance(sale, Mapping) and sale.get("sale") is not None:
                put(field, sale["sale"])
        for side_name, side_data in (("old_pipeline_id", before), ("new_pipeline_id", after)):
            status = side_data.get("lead_status")
            if isinstance(status, Mapping) and status.get("pipeline_id") is not None:
                put(side_name, {"reference_id": status.get("pipeline_id")})
        for side_name, side_data in (("old_field_value", before), ("new_field_value", after)):
            cf = side_data.get("custom_field_value")
            if isinstance(cf, Mapping):
                field_id = cf.get("field_id")
                if field_id is not None:
                    put("changed_custom_field_id", field_id)
                value = _first(cf, "text", "value", "enum_id")
                if value is not None:
                    put(side_name, {"display_name": value, "reference_id": cf.get("enum_id")})
        for side_name, side_data in (("added_tag", after), ("removed_tag", before)):
            tag = side_data.get("tag")
            if isinstance(tag, Mapping):
                put(side_name, _ref_display(tag))
        for side_name, side_data in (("contact_linked_id", after), ("contact_unlinked_id", before)):
            link = side_data.get("link") or side_data.get("unlink")
            if isinstance(link, Mapping) and isinstance(link.get("entity"), Mapping):
                if str(link["entity"].get("type", "")).casefold() in {"contact", "contacts"}:
                    put(side_name, {"reference_id": link["entity"].get("id")})
        if kind == "lead_added":
            put("is_created", {"display_name": kind, "reference_id": raw.get("id")})
        put("is_deleted", _event_flag(kind, {"lead_deleted"}))
        put("is_restored", _event_flag(kind, {"lead_restored"}))
        if kind == "entity_merged":
            put("is_merged", {"display_name": kind, "reference_id": raw.get("id")})
        loss_before, loss_after = before.get("loss_reason"), after.get("loss_reason")
        if loss_before is not None or loss_after is not None:
            put("loss_reason_changed", _ref_display(loss_after if loss_after is not None else loss_before))
    elif entity == "events_contact":
        pair("old_phone", "new_phone", "phone", "PHONE")
        for side_name, side_data in (("added_tag", after), ("removed_tag", before)):
            tag = side_data.get("tag")
            if isinstance(tag, Mapping):
                put(side_name, _ref_display(tag))
        for side_name, side_data in (("lead_linked_id", after), ("lead_unlinked_id", before)):
            link = side_data.get("link") or side_data.get("unlink")
            if isinstance(link, Mapping) and isinstance(link.get("entity"), Mapping):
                if str(link["entity"].get("type", "")).casefold() in {"lead", "leads"}:
                    put(side_name, {"reference_id": link["entity"].get("id")})
        if kind == "contact_added":
            put("is_created", {"display_name": kind, "reference_id": raw.get("id")})
        if kind == "entity_merged":
            put("is_merged", {"display_name": kind, "reference_id": raw.get("id")})
        put("is_deleted", _event_flag(kind, {"contact_deleted"}))
        put("is_restored", _event_flag(kind, {"contact_restored"}))
    elif entity == "events_task":
        if kind == "task_added":
            put("is_created", {"display_name": kind, "reference_id": raw.get("id")})
        if kind == "task_completed":
            put("is_completed", {"display_name": kind, "reference_id": raw.get("id")})
        # amoCRM's documented event API has no task-reopened event type.
        # Keep this field NULL until a source fact explicitly identifies it.
        put("is_deleted", _event_flag(kind, {"task_deleted"}))
        if kind == "task_result_added":
            put("is_result_added", {"display_name": kind, "reference_id": raw.get("id")})
            note = (after.get("note") if isinstance(after.get("note"), Mapping) else {})
            if note.get("id") is not None:
                put("new_result", {"reference_id": note["id"]})
        if kind in {"entity_linked", "entity_unlinked"}:
            linked = after.get("link") or before.get("unlink")
            entity_obj = linked.get("entity") if isinstance(linked, Mapping) else None
            ref_id = entity_obj.get("id") if isinstance(entity_obj, Mapping) else None
            put("relation_changed", {
                "display_name": "linked" if kind == "entity_linked" else "unlinked",
                "reference_id": ref_id,
            })


def _chat_message_values(raw_event: dict[str, Any]) -> tuple[str, dict[int, Any]] | None:
    """Build a section-10 message row only from a stable amoCRM message ID."""
    kind = str(raw_event.get("type") or "").casefold()
    if kind not in {"incoming_chat_message", "outgoing_chat_message", "entity_direct_message"}:
        return None
    event_side = _event_side(raw_event, "value_after")
    message = event_side.get("message")
    if not isinstance(message, Mapping):
        return None
    message_id = _first(message, "id", "message_id")
    if message_id is None:
        return None
    message_time = raw_event.get("created_at")
    if isinstance(message_time, (int, float)):
        message_time = datetime.fromtimestamp(message_time, timezone.utc)
    values: dict[int, Any] = {213: message_id, 216: message_time}
    entity_kind = str(raw_event.get("entity_type") or "").casefold()
    entity_id = raw_event.get("entity_id")
    if entity_id is not None:
        values[205] = entity_kind
        values[206] = entity_id
        if entity_kind in {"lead", "leads"}:
            values[204] = entity_id
        elif entity_kind in {"contact", "contacts"}:
            values[203] = entity_id
    if kind == "incoming_chat_message":
        values[214] = raw_event.get("id")
        values[218] = "incoming"
    elif kind == "outgoing_chat_message":
        values[215] = raw_event.get("id")
        values[218] = "outgoing"
    elif message.get("direction") is not None:
        values[218] = message["direction"]
    author_id = _first(message, "author_id", "actual_author_id")
    if author_id is not None:
        values[217] = author_id
    talk_id = message.get("talk_id")
    chat_id = message.get("chat_id")
    if talk_id is not None:
        values[201] = talk_id
    if chat_id is not None:
        values[202] = chat_id
    return str(message_id), values


def _doc_values(record: MappedRecord, section_id: int) -> dict[int, Any]:
    """Translate the tested pure mapper projection into numbered document fields."""
    entity = record.entity_type
    raw = _raw_for(record)
    fields = record.fields

    if entity == "events":
        kind = str(fields.get("entity_type") or raw.get("entity_type") or "").lower()
        entity = {"lead": "events_lead", "contact": "events_contact", "task": "events_task"}.get(kind, "")
    if entity not in _FIELDS:
        raise ValueError(f"amoCRM type {record.entity_type!r} has no documented target mapping")
    mapping = _FIELDS[entity]
    values: dict[int, Any] = {}

    def put(key: str, value: Any) -> None:
        number = mapping.get(key)
        if number is not None and value is not None:
            values[number] = value

    put("id", record.external_id)
    for key, value in fields.items():
        if key in mapping and key not in {"id", "raw"}:
            put(key, value)

    embedded = raw.get("_embedded") if isinstance(raw.get("_embedded"), Mapping) else {}
    if entity == "contacts":
        phone_fields = [x for x in raw.get("custom_fields_values", []) or []
                        if isinstance(x, Mapping) and str(x.get("field_code", "")).upper() == "PHONE"]
        email_fields = [x for x in raw.get("custom_fields_values", []) or []
                        if isinstance(x, Mapping) and str(x.get("field_code", "")).upper() == "EMAIL"]
        put("phones", phone_fields or None)
        put("email", email_fields or None)
        phone_types = [str(v.get("enum_code") or v.get("enum") or "")
                       for f in phone_fields for v in _items(f.get("values")) if isinstance(v, Mapping)]
        put("phone_type", phone_types or None)
        put("lead_ids", _id_values(_first(raw, "leads", "lead_ids") or embedded.get("leads")) or None)
        put("company_ids", _id_values(_first(raw, "companies", "company_ids") or embedded.get("companies", embedded.get("company"))) or None)
        tag_ids, tag_names = _tag_values(raw)
        put("tag_ids", tag_ids or None)
        put("tag_names", tag_names or None)
        custom = [x for x in raw.get("custom_fields_values", []) or [] if isinstance(x, Mapping)]
        put("custom_field_ids", [str(x["field_id"]) for x in custom if x.get("field_id") is not None] or None)
        put("custom_field_values", custom or None)
    elif entity == "leads":
        put("contact_ids", _id_values(_first(raw, "contacts", "contact_ids") or embedded.get("contacts")) or None)
        company = _first(raw, "company_id", "company") or embedded.get("companies", embedded.get("company"))
        if isinstance(company, Mapping):
            company = company.get("id")
        elif isinstance(company, list):
            company = next((x.get("id") if isinstance(x, Mapping) else x for x in company), None)
        put("company_id", company)
        tag_ids, tag_names = _tag_values(raw)
        put("tag_ids", tag_ids or None)
        put("tag_names", tag_names or None)
        if section_id == 3:
            for field in raw.get("custom_fields_values", []) or []:
                if not isinstance(field, Mapping):
                    continue
                number = _LEAD_AMOCRM_FIELD_NUMBERS.get(str(field.get("field_id", "")))
                if number is not None:
                    if number in {44,45}:
                        items = [item for item in _items(field.get("values")) if isinstance(item, Mapping)]
                        labels = [item["value"] for item in items if item.get("value") is not None]
                        ids = [str(item["enum_id"]) for item in items if item.get("enum_id") is not None]
                        values[number] = {"display_name":labels or None,
                                          "reference_id":ids if len(ids)==len(items) and items else None}
                    else:
                        values[number] = _custom_field_value(field)
    elif entity == "tasks":
        etype = str(fields.get("entity_type") or raw.get("entity_type") or "").lower()
        entity_id = fields.get("entity_id") or raw.get("entity_id")
        if etype in {"lead", "leads"}:
            put("lead_id", entity_id)
        elif etype in {"contact", "contacts"}:
            put("contact_id", entity_id)
    elif entity == "calls":
        etype = str(fields.get("entity_type") or "").lower()
        entity_id = fields.get("entity_id")
        if etype in {"lead", "leads"}:
            put("lead_id", entity_id)
        elif etype in {"contact", "contacts"}:
            put("contact_id", entity_id)
    elif entity == "users":
        embedded_user = raw.get("_embedded") if isinstance(raw.get("_embedded"), Mapping) else {}
        group = _first(embedded_user, "group")
        role = _first(embedded_user, "role")
        if isinstance(group, Mapping):
            put("group_name", group.get("name"))
        if isinstance(role, Mapping):
            put("role_name", role.get("name"))
    elif entity == "notes":
        etype = str(fields.get("entity_type") or "").lower()
        entity_id = fields.get("entity_id")
        if etype == "lead":
            put("lead_id", entity_id)
        elif etype == "contact":
            put("contact_id", entity_id)
        params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
        attachment = _first(params, "attachments", "files", "attachment")
        first_attachment = next((x for x in _items(attachment) if isinstance(x, Mapping)), {})
        put("attachment_url", _first(first_attachment, "url", "link"))
        put("attachment_name", _first(first_attachment, "name", "filename"))
        put("attachment_id", _first(first_attachment, "id", "file_id"))
    elif entity in {"events_lead", "events_contact", "events_task"}:
        put("id", record.external_id)
        entity_key = {"events_lead": "lead_id", "events_contact": "contact_id", "events_task": "task_id"}[entity]
        put(entity_key, fields.get("entity_id"))
        put("created_at", fields.get("created_at"))
        put("created_by", fields.get("created_by"))
        _map_history_event(entity, raw, put)
    elif entity == "contact_chats":
        put("contact_id", _first(raw, "contact_id", "id"))
        chats = _items(_first(raw, "chats", "chat_ids"))
        chat = next((x for x in chats if isinstance(x, Mapping)), None)
        if chat:
            put("chat_id", _first(chat, "chat_id", "id"))
            put("contact_link_id", _first(chat, "id", "link_id"))
    elif entity == "event_types":
        put("id", raw.get("key") or record.external_id)
        put("name", raw.get("lang"))
    elif entity == "loss_reasons":
        put("id", record.external_id)
    elif entity in {"lead_custom_fields", "contact_custom_fields", "custom_field_enums"}:
        group = _first(raw, "group") or (embedded.get("group") if isinstance(embedded, Mapping) else None)
        if isinstance(group, Mapping):
            put("group_name", group.get("name"))
        put("entity_type", raw.get("entity_type") or ("lead" if entity == "lead_custom_fields" else "contact" if entity == "contact_custom_fields" else None))
        if entity == "custom_field_enums":
            put("enum_id", raw.get("enum_id"))
            put("enum_name", raw.get("enum_name"))
        else:
            put("enum_id", None)
            put("enum_name", None)

    # Resolve any projected field aliases for source sections 4, 5, and 9.
    return values


def _projection_roles(spec: Mapping[str, str]) -> tuple[str, ...]:
    if "value" in spec:
        return ("value",)
    return tuple(role for role in ("timestamp", "date", "original", "normalized", "display_name", "reference_id") if role in spec)


def _projection_value(value: Any, role: str) -> Any:
    """Registry storage roles are independent; preserve scalars and explicit IDs."""
    if role in {"timestamp", "date"}:
        raw = value.get("timestamp") if isinstance(value, Mapping) else value
        dt = _source_timestamp(raw)
        return (dt if role == "timestamp" else dt.astimezone(ZoneInfo("Europe/Samara")).date()) if dt else None
    if isinstance(value, Mapping):
        if role in value:
            return value[role]
        if role == "value":
            if "reference_id" in value or "display_name" in value:
                return value.get("reference_id", value.get("display_name"))
            return dict(value)
        return None
    if role in {"value", "original", "display_name"}:
        return value
    if role == "normalized" and isinstance(value, str):
        return value.strip().casefold()
    # Do not infer an ID from a free-form display label or normalize a list.
    return None


def _date_pair(value):
    """The actual schema allows an exact instant OR a date, never both."""
    raw = value.get("timestamp",value.get("date")) if isinstance(value,Mapping) else value
    if isinstance(raw,date) and not isinstance(raw,datetime):
        return None,raw
    if isinstance(raw,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw):
        try:
            return None,date.fromisoformat(raw)
        except ValueError:
            return None,None
    return _source_timestamp(raw),None


class AmoCRMMapperStore:
    """Strictly map rows into pre-existing approved public amoCRM tables."""

    def __init__(self, database_url: str, schema: str = "public", *, fill_missing: bool = False, batch_mode: bool = True):
        if schema != "public":
            raise ValueError("Маппер amoCRM разрешает запись только в схему public")
        import psycopg
        self.conn = psycopg.connect(database_url, autocommit=False)
        self.fill_missing = fill_missing
        self.batch_mode = batch_mode
        self.conn.execute("SELECT set_config('statement_timeout','30s',false), set_config('lock_timeout','5s',false), set_config('idle_in_transaction_session_timeout','30s',false), set_config('transaction_timeout','120s',false)")
        self.conn.commit()
        self.metadata: dict[tuple[int, int], dict[str, Any]] = {}
        self.table_types: dict[tuple[str, str], str] = {}
        self.section_tables: dict[int, str] = {}
        self.identity: dict[int, str] = {}
        self.identity_registry: dict[int, set[int]] = {}
        self.identity_registry_fields: dict[tuple[int, str], int] = {}
        self.section_policy: dict[int, str] = {}
        self.label_cache: dict[tuple[int, int, str], str | None] = {}
        self._load_registry()

    def close(self) -> None:
        self.conn.close()

    def install_schema(self) -> None:
        """Compatibility hook: validate targets; deliberately execute no DDL."""
        self._load_registry()

    def _load_registry(self) -> None:
        rows = self.conn.execute("""
            SELECT fs.section_id, fr.source_field_number, fr.storage_table,
                   fr.physical_columns, fr.update_policy
            FROM public.field_sections fs
            JOIN public.field_registry fr USING (section_id)
            WHERE fs.source_name = 'amoCRM' AND fs.section_id BETWEEN 1 AND 14 AND fs.section_id NOT IN (8,9)
        """).fetchall()
        if not rows:
            raise RuntimeError("В public.field_registry нет утверждённой карты полей amoCRM")
        tables = set()
        for section_id, field_number, table_name, physical_columns, update_policy in rows:
            table_name = str(table_name)
            if int(section_id) not in ALLOWED_SECTION_IDS or not ALLOWED_TABLE.fullmatch(table_name):
                raise RuntimeError(f"Запрещённая цель маппера: section={section_id}, table={table_name}")
            tables.add(table_name)
            previous = self.section_tables.get(int(section_id))
            if previous is not None and previous != table_name:
                raise RuntimeError(f"Раздел amoCRM {section_id} распределён по нескольким таблицам")
            self.section_tables[int(section_id)] = table_name
            self.metadata[(int(section_id), int(field_number))] = dict(physical_columns or {})
            policy = str(update_policy or "A1").split(":", 1)[0].strip()
            old_policy = self.section_policy.get(int(section_id))
            if old_policy is not None and old_policy != policy:
                raise RuntimeError(f"В field_registry разные update_policy для раздела {section_id}")
            self.section_policy[int(section_id)] = policy
        existing = {row[0] for row in self.conn.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema='public' AND table_name = ANY(%s)
        """, (list(tables),)).fetchall()}
        if existing != tables:
            raise RuntimeError(f"Не найдены утверждённые таблицы amoCRM: {sorted(tables - existing)}")
        self.table_types = {
            (str(table), str(column)): str(dtype)
            for table, column, dtype in self.conn.execute("""
                SELECT table_name, column_name, data_type FROM information_schema.columns
                WHERE table_schema='public' AND table_name = ANY(%s)
            """, (list(tables),)).fetchall()
        }
        self.identity = {}
        for section_id, field_number in _SECTION_IDENTITY_FIELD.items():
            self.identity[section_id] = str(field_number)
        identity_rows = self.conn.execute("""
            SELECT rif.section_id, fr.source_field_number, rif.registry_id
            FROM public.record_identity_fields rif
            JOIN public.field_registry fr ON fr.section_id=rif.section_id AND fr.registry_id=rif.registry_id
            JOIN public.field_sections fs ON fs.section_id=rif.section_id
            WHERE fs.source_name='amoCRM' AND fs.section_id BETWEEN 1 AND 14 AND fs.section_id NOT IN (8,9)
        """).fetchall()
        for section_id, field_number, registry_id in identity_rows:
            self.identity_registry.setdefault(int(section_id), set()).add(int(registry_id))
            self.identity_registry_fields[(int(section_id), str(field_number))] = int(registry_id)

        # Sequence reconciliation is an owner-only deployment step.
        self.conn.commit()

    def _coerce(self, table: str, column: str, value: Any) -> Any:
        if value is None:
            return None
        dtype = self.table_types.get((table, column))
        if dtype == "jsonb":
            from psycopg.types.json import Jsonb
            return Jsonb(value)
        if isinstance(value, (list, dict)):
            if dtype in {"text", "character varying"}:
                return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            return value
        if dtype == "numeric":
            try:
                return Decimal(str(value))
            except InvalidOperation:
                return None
        if dtype == "boolean":
            return value if isinstance(value, bool) else None
        if dtype == "date":
            if isinstance(value, date) and not isinstance(value, datetime):
                return value
            try:
                return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
            except ValueError:
                return None
        if dtype == "timestamp with time zone":
            try:
                parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
            except ValueError:
                return None
        if dtype in {"text", "character varying"}:
            return str(value)
        return value

    def _table_for_section(self, section_id: int) -> str:
        table_name = self.section_tables.get(section_id)
        if table_name is None or not ALLOWED_TABLE.fullmatch(table_name):
            raise RuntimeError(f"Для раздела amoCRM {section_id} не задана единственная целевая таблица")
        return table_name

    def _column_for(self, section_id: int, field_number: int, role: str) -> str | None:
        columns = self.metadata.get((section_id, field_number), {})
        value = columns.get(role)
        if value is None:
            return None
        column = str(value)
        if (self._table_for_section(section_id), column) not in self.table_types:
            raise RuntimeError(f"Поле registry указывает на отсутствующую колонку {column}")
        return column

    def _paired_column(self, section_id, column):
        for (section,number),spec in self.metadata.items():
            if section==section_id and "timestamp" in spec and "date" in spec:
                if spec["timestamp"]==column:
                    return spec["date"]
                if spec["date"]==column:
                    return spec["timestamp"]
        return None

    def _reference_label(self, source_section: int, id_number: int,
                         name_number: int, reference_id: Any) -> str | None:
        key = (source_section, id_number, str(reference_id))
        if key in self.label_cache:
            return self.label_cache[key]
        table = self._table_for_section(source_section)
        id_column = self._column_for(source_section, id_number, "value")
        name_column = self._column_for(source_section, name_number, "display_name")
        if not id_column or not name_column:
            self.label_cache[key] = None
            return None
        from psycopg import sql
        result = self.conn.execute(
            sql.SQL("SELECT {} FROM public.{} WHERE {}=%s LIMIT 1").format(
                sql.Identifier(name_column), sql.Identifier(table), sql.Identifier(id_column)
            ), (str(reference_id),),
        ).fetchone()
        label = str(result[0]) if result and result[0] is not None else None
        self.label_cache[key] = label
        return label

    def _find_existing_typed_record(self, table: str, identity_column: str,
                                    identity_value: Any, section_id: int,
                                    entity_type: str, external_id: str):
        """Find projections by canonical parent ID, including derived sections."""
        from psycopg import sql
        if identity_column == "record_id":
            # Sections 3 and 13 use source_records.record_id as their typed PK.
            # Their numeric external ID is not that PK. Look up the parent by
            # its natural key first; retain a fallback for legacy rows without
            # a parent, whose deterministic record_id was written directly.
            record_key = f"{entity_type}:{external_id}"
            return self.conn.execute(
                sql.SQL("""
                    SELECT typed.record_id
                    FROM public.{} typed
                    LEFT JOIN public.source_records sr ON sr.record_id=typed.record_id
                    WHERE (sr.section_id=%s AND sr.record_kind=%s AND sr.record_key=%s
                           AND sr.analysis_run_id IS NULL)
                       OR (sr.record_id IS NULL AND typed.record_id=%s)
                    LIMIT 1
                """).format(sql.Identifier(table)),
                (section_id, entity_type, record_key, identity_value),
            ).fetchone()
        return self.conn.execute(
            sql.SQL("SELECT record_id FROM public.{} WHERE {}=%s LIMIT 1").format(
                sql.Identifier(table), sql.Identifier(identity_column)
            ), (identity_value,),
        ).fetchone()

    def _ensure_source_record(self, section_id: int, entity_type: str, external_id: str,
                              existing_record_id: int | None, raw: Mapping[str, Any],
                              identity_number: int) -> int:
        """Resolve the documented parent record for a typed projection row."""
        key = str(external_id)
        identity_registry = None
        if section_id not in {3, 13}:
            identity_registry = self.identity_registry_fields.get((section_id, str(identity_number)))

        # Custom-field projections and enum variants are derived from a source
        # object, not independent API identities in the approved schema.
        is_source = identity_registry is not None and section_id not in {3, 13}
        identity_origin = "source" if is_source else "derived"
        external_record_id = key if is_source else None
        key_registry_id = identity_registry if is_source else None
        record_key = key if is_source else f"{entity_type}:{key}"
        policy = self.section_policy.get(section_id, "A1")
        # Always keep the exact API object. Older collector versions wrote `{}`
        # for rows that already existed in a typed table, which broke provenance
        # and made those records impossible to audit or selectively backfill.
        raw_json = json.dumps(dict(raw), ensure_ascii=False, separators=(",", ":"))
        created_at = _source_timestamp(raw.get("created_at"))
        updated_at = _source_timestamp(raw.get("updated_at"))
        if existing_record_id is not None:
            if policy == "A2":
                row = self.conn.execute("""
                INSERT INTO public.source_records
                    (record_id,section_id,record_kind,record_key,identity_origin,
                     external_record_id,key_registry_id,update_policy,raw_payload,
                     source_created_at,source_updated_at,timezone_resolution)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,'unix_epoch')
                ON CONFLICT (record_id) DO NOTHING
                RETURNING record_id,section_id,record_kind
            """, (existing_record_id, section_id, entity_type, record_key, identity_origin,
                  external_record_id, key_registry_id, policy, raw_json, created_at, updated_at)).fetchone()
                if row is None:
                    row = self.conn.execute(
                        "SELECT record_id,section_id,record_kind FROM public.source_records WHERE record_id=%s",
                        (existing_record_id,),
                    ).fetchone()
            else:
                if self.fill_missing:
                    row = self.conn.execute("""
                    INSERT INTO public.source_records
                        (record_id,section_id,record_kind,record_key,identity_origin,
                         external_record_id,key_registry_id,update_policy,raw_payload,
                         source_created_at,source_updated_at,timezone_resolution)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,'unix_epoch')
                    ON CONFLICT (record_id) DO UPDATE
                        SET raw_payload=CASE WHEN source_records.raw_payload='{}'::jsonb
                                             THEN EXCLUDED.raw_payload ELSE source_records.raw_payload END,
                            source_created_at=COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                            source_updated_at=COALESCE(source_records.source_updated_at,EXCLUDED.source_updated_at)
                    WHERE source_records.section_id=EXCLUDED.section_id
                      AND source_records.record_kind=EXCLUDED.record_kind
                      AND (source_records.raw_payload='{}'::jsonb
                           OR source_records.source_created_at IS NULL
                           OR source_records.source_updated_at IS NULL)
                    RETURNING record_id,section_id,record_kind
                    """, (existing_record_id, section_id, entity_type, record_key, identity_origin,
                          external_record_id, key_registry_id, policy, raw_json, created_at, updated_at)).fetchone()
                else:
                    row = self.conn.execute("""
                INSERT INTO public.source_records
                    (record_id,section_id,record_kind,record_key,identity_origin,
                     external_record_id,key_registry_id,update_policy,raw_payload,
                     source_created_at,source_updated_at,timezone_resolution)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,'unix_epoch')
                ON CONFLICT (record_id) DO UPDATE
                    SET raw_payload=EXCLUDED.raw_payload,
                        source_created_at=COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                        source_updated_at=EXCLUDED.source_updated_at
                    WHERE source_records.section_id=EXCLUDED.section_id
                      AND source_records.record_kind=EXCLUDED.record_kind
                      AND (source_records.raw_payload, source_records.source_created_at,
                           source_records.source_updated_at) IS DISTINCT FROM
                          (EXCLUDED.raw_payload,
                           COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                           EXCLUDED.source_updated_at)
                RETURNING record_id,section_id,record_kind
                """, (existing_record_id, section_id, entity_type, record_key, identity_origin,
                      external_record_id, key_registry_id, policy, raw_json, created_at, updated_at)).fetchone()
                if row is None:
                    row = self.conn.execute(
                        "SELECT record_id,section_id,record_kind FROM public.source_records WHERE record_id=%s",
                        (existing_record_id,),
                    ).fetchone()
            if not row:
                raise RuntimeError(f"Не удалось привязать amoCRM row к source_records: {section_id}/{record_key}")
            if int(row[1]) != section_id or str(row[2]) != entity_type:
                raise RuntimeError(f"Legacy amoCRM row record_id={existing_record_id} conflicts with source_records")
            return int(row[0])

        if policy == "A2":
            row = self.conn.execute("""
            INSERT INTO public.source_records
                (section_id,record_kind,record_key,identity_origin,external_record_id,
                 key_registry_id,update_policy,raw_payload,source_created_at,source_updated_at,
                 timezone_resolution)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,'unix_epoch')
            ON CONFLICT (section_id,record_kind,record_key) WHERE analysis_run_id IS NULL DO NOTHING
            RETURNING record_id
        """, (section_id, entity_type, record_key, identity_origin, external_record_id,
              key_registry_id, policy, raw_json, created_at, updated_at)).fetchone()
            if row is None:
                row = self.conn.execute("""
                    SELECT record_id FROM public.source_records
                    WHERE section_id=%s AND record_kind=%s AND record_key=%s AND analysis_run_id IS NULL
                    LIMIT 1
                """, (section_id, entity_type, record_key)).fetchone()
        else:
            row = self.conn.execute("""
                INSERT INTO public.source_records
                    (section_id,record_kind,record_key,identity_origin,external_record_id,
                     key_registry_id,update_policy,raw_payload,source_created_at,source_updated_at,
                     timezone_resolution)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,'unix_epoch')
                ON CONFLICT (section_id,record_kind,record_key) WHERE analysis_run_id IS NULL
                DO UPDATE SET raw_payload=EXCLUDED.raw_payload,
                              source_created_at=COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                              source_updated_at=EXCLUDED.source_updated_at
                WHERE source_records.section_id=EXCLUDED.section_id
                  AND source_records.record_kind=EXCLUDED.record_kind
                  AND (source_records.raw_payload, source_records.source_created_at,
                       source_records.source_updated_at) IS DISTINCT FROM
                      (EXCLUDED.raw_payload,
                       COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                       EXCLUDED.source_updated_at)
                RETURNING record_id
            """, (section_id, entity_type, record_key, identity_origin, external_record_id,
                  key_registry_id, policy, raw_json, created_at, updated_at)).fetchone()
            if row is None:
                row = self.conn.execute("""
                    SELECT record_id FROM public.source_records
                    WHERE section_id=%s AND record_kind=%s AND record_key=%s AND analysis_run_id IS NULL
                    LIMIT 1
                """, (section_id, entity_type, record_key)).fetchone()
        if not row:
            raise RuntimeError(f"Не удалось создать amoCRM source_record: {section_id}/{record_key}")
        return int(row[0])

    def _upsert(self, section_id: int, entity_type: str, external_id: str,
                values: dict[int, Any], raw: Mapping[str, Any] | None = None) -> None:
        from psycopg import sql
        table = self._table_for_section(section_id)
        identity_number = _SECTION_IDENTITY_FIELD[section_id]
        identity_column = self._column_for(section_id, identity_number, "value")
        if section_id == 10:
            alternatives = (213, 201, 202) if entity_type == "talk_messages" else ((202, 213) if entity_type == "contact_chats" else (201, 202, 213))
            for alternative in alternatives:
                candidate = self._column_for(section_id, alternative, "value")
                if candidate and alternative in values:
                    identity_number, identity_column = alternative, candidate
                    break
        if section_id == 12 and entity_type == "pipeline_statuses":
            identity_number = 232
            identity_column = self._column_for(section_id, identity_number, "value")
        if section_id == 12 and entity_type == "loss_reasons":
            identity_number = 239
            identity_column = self._column_for(section_id, identity_number, "value")
        if section_id == 14 and entity_type == "event_types":
            identity_number = 258
            identity_column = self._column_for(section_id, identity_number, "value")
        if section_id == 3:
            identity_column = "record_id"
        if section_id == 13:
            identity_column = "record_id"
        if identity_column is None:
            raise RuntimeError(f"Для amoCRM section {section_id} не определён identity-column")

        payload: dict[str, Any] = {}
        for number, value in values.items():
            spec = self.metadata.get((section_id, number))
            if spec is None:
                raise RuntimeError(f"Поле {number} отсутствует в field_registry section={section_id}")
            if "timestamp" in spec and "date" in spec and "value" not in spec:
                instant,day = _date_pair(value)
                if instant is not None or day is not None:
                    # Clear the alternative in a normal update. Backfill must
                    # keep an already present alternative (see pair guard).
                    payload[self._column_for(section_id,number,"timestamp")] = instant
                    payload[self._column_for(section_id,number,"date")] = day
                continue
            for role in _projection_roles(spec):
                column = self._column_for(section_id, number, role)
                if not column:
                    continue
                role_value = _projection_value(value, role)
                if role == "display_name" and isinstance(value, Mapping) and role_value is None and value.get("reference_id") is not None:
                    lookup = _REFERENCE_LOOKUPS.get((section_id, number))
                    if lookup:
                        role_value = self._reference_label(*lookup, value["reference_id"])
                if role_value is None:
                    continue
                coerced = self._coerce(table, column, role_value)
                if coerced is not None:
                    payload[column] = coerced
        payload["section_id"] = section_id
        if identity_column == "record_id":
            # These sections are projections without a dedicated API identity
            # column; keep the prior deterministic key for legacy row lookup.
            payload["record_id"] = _stable_record_id(section_id, entity_type, external_id)
        if identity_column != "record_id":
            payload.setdefault(identity_column, external_id)
        identity_value = payload[identity_column]
        if getattr(self,"_pending",None) is not None:
            registry = None if section_id in {3,13} else self.identity_registry_fields.get((section_id,str(identity_number)))
            key = str(external_id) if registry is not None else f"{entity_type}:{external_id}"
            self._pending.append({"section":section_id,"kind":entity_type,"key":key,
                "external_id":str(external_id),"registry":registry,"table":table,
                "identity_column":identity_column,"payload":payload,
                "raw":dict(raw) if isinstance(raw,Mapping) else {}})
            return
        found = self._find_existing_typed_record(
            table, identity_column, identity_value, section_id, entity_type, external_id
        )
        source_record_id = self._ensure_source_record(
            section_id, entity_type, external_id,
            int(found[0]) if found else None,
            raw if isinstance(raw, Mapping) else {}, identity_number,
        )
        if found and source_record_id != int(found[0]):
            raise RuntimeError(
                f"amoCRM src row record_id={found[0]} disagrees with canonical source_records ID={source_record_id}"
            )
        payload["record_id"] = source_record_id
        if found:
            if self.section_policy.get(section_id) == "A2":
                return
            updates = {k: v for k, v in payload.items() if k not in {"record_id", "section_id"}}
            if updates:
                if self.fill_missing:
                    def fill_assignment(k):
                        pair=self._paired_column(section_id,k)
                        if pair:
                            return sql.SQL("{}=CASE WHEN {} IS NOT NULL THEN {} ELSE COALESCE({},%s) END").format(
                                sql.Identifier(k),sql.Identifier(pair),sql.Identifier(k),sql.Identifier(k))
                        return sql.SQL("{}=COALESCE({}, %s)").format(sql.Identifier(k),sql.Identifier(k))
                    assignments = sql.SQL(", ").join(fill_assignment(k) for k in updates)
                    missing = sql.SQL(" OR ").join(
                        sql.SQL("{} IS NULL").format(sql.Identifier(k)) for k in updates
                    )
                    self.conn.execute(
                        sql.SQL("UPDATE public.{} SET {} WHERE record_id=%s AND ({})").format(
                            sql.Identifier(table), assignments, missing
                        ), (*updates.values(), found[0]),
                    )
                else:
                    assignments = sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in updates)
                    changed_columns = sql.SQL(", ").join(sql.Identifier(k) for k in updates)
                    changed_values = sql.SQL(", ").join(sql.Placeholder() for _ in updates)
                    self.conn.execute(
                        sql.SQL("UPDATE public.{} SET {} WHERE record_id=%s AND ({}) IS DISTINCT FROM ({})").format(
                            sql.Identifier(table), assignments, changed_columns, changed_values
                        ), (*updates.values(), found[0], *updates.values()),
                    )
        else:
            columns = list(payload)
            self.conn.execute(
                sql.SQL("INSERT INTO public.{} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(sql.Identifier(c) for c in columns),
                    sql.SQL(", ").join(sql.Placeholder() for _ in columns),
                ), tuple(payload[c] for c in columns),
            )

    def upsert_page(self, source_type: str, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        if source_type in {"tasks", "tasks_notes", "task_types", "events_task"}:
            raise ValueError("Task collection is outside the approved business scope")
        minimal = source_type == "contacts_minimal"
        if minimal:
            source_type = "contacts"
        saved = 0
        previous_fill = self.fill_missing
        if getattr(self,"batch_mode",False):
            if len(rows)>100:
                raise ValueError("mapper transaction exceeds 100 source rows")
            self._pending=[]
        if minimal:
            self.fill_missing = True
        try:
            for raw in rows:
                result = map_record(source_type, raw)
                for record in result.records:
                    # calls are a typed projection of the same call-note payload.
                    logical_entity = record.entity_type
                    if logical_entity == "events":
                        raw_type = str(record.fields.get("entity_type") or "").lower()
                        if raw_type == "task":
                            continue
                        section_id = {"lead": 4, "contact": 5}.get(raw_type)
                    else:
                        section_id = _SECTION_BY_ENTITY.get(logical_entity)
                    if section_id not in ALLOWED_SECTION_IDS:
                        raise RuntimeError(f"Для amoCRM-сущности {logical_entity!r} нет документированной таблицы")
                    values = _doc_values(record, section_id)
                    if minimal:
                        from .date_scope import CONTACT_BASE_FIELDS
                        values = {k: v for k, v in values.items() if k in CONTACT_BASE_FIELDS}
                    if logical_entity == "tasks" and values.get(164) is not None:
                        task_type_name = self._reference_label(14, 256, 257, values[164])
                        if task_type_name is not None:
                            values[163] = {"display_name": task_type_name, "reference_id": values[164]}
                    if logical_entity == "contact_chats":
                        raw_contact = _raw_for(record)
                        contact_id = _first(raw_contact, "contact_id", "id")
                        chat_rows = _items(_first(raw_contact, "chats", "chat_ids"))
                        if not chat_rows and raw_contact.get("chat_id") is not None:
                            chat_rows = [raw_contact]
                        for chat in chat_rows:
                            if not isinstance(chat, Mapping):
                                continue
                            chat_id = _first(chat, "chat_id", "id")
                            if raw_contact.get("chat_id") is not None:
                                chat_id = raw_contact.get("chat_id")
                            if chat_id is None:
                                continue
                            chat_values = {202: chat_id}
                            contact_id = _first(chat, "contact_id") or contact_id
                            if contact_id is not None:
                                chat_values[203] = contact_id
                            link_id = _first(chat, "contact_link_id", "link_id")
                            if link_id is None and raw_contact.get("chat_id") is not None:
                                link_id = raw_contact.get("id")
                            if link_id is not None:
                                chat_values[222] = link_id
                            self._upsert(10, "contact_chats", str(chat_id), chat_values, raw_contact)
                            saved += 1
                        continue
                    self._upsert(section_id, logical_entity, record.external_id, values, {} if minimal else _raw_for(record))
                    saved += 1
                    if logical_entity in {"lead_custom_fields", "contact_custom_fields"}:
                        raw_field = _raw_for(record)
                        enum_list = raw_field.get("enums", raw_field.get("values"))
                        if isinstance(enum_list, Mapping):
                            enum_list = [{"id": key, "value": value} for key, value in enum_list.items()]
                        for enum in _items(enum_list):
                            if not isinstance(enum, Mapping):
                                continue
                            enum_id = _first(enum, "id", "enum_id")
                            enum_name = _first(enum, "value", "name", "label")
                            if enum_id is None:
                                continue
                            enum_values = dict(values)
                            enum_values[241] = record.external_id
                            enum_values[249] = enum_id
                            enum_values[250] = enum_name
                            enum_external_id = f"{record.external_id}:{enum_id}"
                            self._upsert(13, "custom_field_enums", enum_external_id, enum_values, enum)
                            saved += 1
                    if source_type == "leads":
                        embedded = _raw_for(record).get("_embedded") or {}
                        reasons = _items(embedded.get("loss_reason")) if isinstance(embedded, Mapping) else []
                        for reason in reasons:
                            if not isinstance(reason, Mapping) or reason.get("id") is None:
                                continue
                            reason_id = str(reason["id"])
                            self._upsert(12, "loss_reasons", reason_id,
                            {239: reason_id, 240: reason.get("name")}, reason)
                if source_type == "leads":
                    # Deal custom fields are one row per deal in section 3.
                    mapped = map_record(source_type, raw)
                    lead = mapped.records[0]
                    custom_values = _doc_values(lead, 3)
                    custom_values = {number: value for number, value in custom_values.items()
                                     if 43 <= number <= 82}
                    if custom_values:
                        self._upsert(3, "leads", lead.external_id, custom_values, _raw_for(lead))
                        saved += 1
                if source_type == "events":
                    message = _chat_message_values(raw)
                    if message is not None:
                        message_id, message_values = message
                        self._upsert(10, "talk_messages", message_id, message_values, raw)
                        saved += 1
            if getattr(self,"_pending",None) is not None:
                from .batch_writer import flush
                flush(self,self._pending)
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            # Labels learned in a rolled-back transaction cannot be reused.
            if hasattr(self,"label_cache"):
                self.label_cache.clear()
            raise
        finally:
            self._pending=None
            self.fill_missing = previous_fill
        return saved
