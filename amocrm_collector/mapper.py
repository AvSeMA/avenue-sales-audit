"""Pure, source-only mapping of saved amoCRM API records.

The mapper emits entity records plus separate relationship and custom-field
rows. It does not call amoCRM, derive customer metrics, infer historical state,
or mutate the raw API payload.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

MAPPER_VERSION = "1.0.0"


class MappingError(ValueError):
    """A stored amoCRM record cannot be mapped without inventing an ID."""


@dataclass(frozen=True)
class RelationRow:
    owner_type: str
    owner_id: str
    relation_type: str
    related_id: str
    ordinal: int
    data: dict[str, Any]


@dataclass(frozen=True)
class CustomFieldRow:
    owner_type: str
    owner_id: str
    field_id: str
    ordinal: int
    field_name: str | None
    field_code: str | None
    document_key: str | None
    value: Any
    raw: dict[str, Any]


@dataclass(frozen=True)
class MappedRecord:
    entity_type: str
    external_id: str
    fields: dict[str, Any]


@dataclass(frozen=True)
class MappingResult:
    records: tuple[MappedRecord, ...]
    relations: tuple[RelationRow, ...]
    custom_fields: tuple[CustomFieldRow, ...]


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def _first(raw: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in raw:
            return raw[key]
    return None


def _timestamp(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            dt = datetime.fromtimestamp(value, tz=timezone.utc)
        elif isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            dt = parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
            dt = dt.astimezone(timezone.utc)
        else:
            return None
    except (ValueError, OverflowError, OSError):
        return None
    return dt.isoformat().replace("+00:00", "Z")


def _id_list(value: Any) -> list[tuple[str, dict[str, Any]]]:
    """Normalize common amoCRM embedded relation shapes without losing raw."""
    if value is None:
        return []
    if isinstance(value, Mapping):
        value = [value]
    elif not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        value = [value]
    result: list[tuple[str, dict[str, Any]]] = []
    for item in value:
        if isinstance(item, Mapping):
            related_id = _text(item.get("id", item.get("contact_id", item.get("lead_id", item.get("chat_id")))))
            if related_id is not None:
                result.append((related_id, dict(item)))
        else:
            related_id = _text(item)
            if related_id is not None:
                result.append((related_id, {"id": item}))
    return result


def _embedded(raw: Mapping[str, Any], *keys: str) -> Any:
    embedded = raw.get("_embedded")
    if not isinstance(embedded, Mapping):
        return None
    for key in keys:
        if key in embedded:
            return embedded[key]
    return None


def _relations(
    entity_type: str,
    external_id: str,
    raw: Mapping[str, Any],
) -> list[RelationRow]:
    specs: list[tuple[str, Any]] = []
    if entity_type == "contacts":
        specs.extend([
            ("lead", _first(raw, "leads", "lead_ids") or _embedded(raw, "leads")),
            ("company", _first(raw, "companies", "company_ids") or _embedded(raw, "companies", "company")),
            ("tag", _embedded(raw, "tags") or raw.get("tags")),
        ])
    elif entity_type == "leads":
        specs.extend([
            ("contact", _first(raw, "contacts", "contact_ids") or _embedded(raw, "contacts")),
            ("company", _first(raw, "company_id", "company") or _embedded(raw, "companies", "company")),
            ("tag", _embedded(raw, "tags") or raw.get("tags")),
        ])
    elif entity_type == "tasks":
        specs.append((str(_text(raw.get("entity_type")) or "entity"), raw.get("entity_id")))
    elif entity_type.endswith("_notes"):
        kind = {"leads": "lead", "contacts": "contact", "companies": "company", "customers": "customer", "tasks": "task"}.get(
            entity_type.removesuffix("_notes"), entity_type.removesuffix("_notes")
        )
        specs.append((kind, raw.get("entity_id")))
        params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
        attachment_items = _first(params, "attachments", "files", "attachment")
        if attachment_items is not None:
            specs.append(("attachment", attachment_items))
    elif entity_type == "talks":
        specs.extend([
            ("contact", _first(raw, "contact_id", "contact") or _embedded(raw, "contacts", "contact")),
            ("lead", _first(raw, "lead_id", "deal_id", "entity_id") or _embedded(raw, "leads", "lead")),
            ("chat", _first(raw, "chat_id", "talk_id")),
        ])
    elif entity_type == "contact_chats":
        contact_id = _text(_first(raw, "contact_id", "id"))
        if contact_id is not None:
            specs.append(("chat", raw.get("chats", raw.get("chat_ids"))))
    elif entity_type in {"lead_custom_fields", "contact_custom_fields"}:
        specs.append(("enum_option", raw.get("enums", raw.get("values"))))
    rows: list[RelationRow] = []
    for relation_type, values in specs:
        items = _id_list(values)
        for ordinal, (related_id, data) in enumerate(items, start=1):
            rows.append(RelationRow(entity_type, external_id, relation_type, related_id, ordinal, data))
    return rows


# These keys follow the field groups in the technical specification. Each
# entity retains its complete API object in ``raw`` and gets a stable named
# projection. Absent or API-unavailable values stay null.
_FIELD_MAPS: dict[str, dict[str, tuple[str, ...]]] = {
    "contacts": {
        "name": ("name",), "first_name": ("first_name",), "last_name": ("last_name",),
        "responsible_user_id": ("responsible_user_id",), "created_by": ("created_by",),
        "created_at": ("created_at",), "updated_by": ("updated_by",), "updated_at": ("updated_at",),
        "group_id": ("group_id",), "is_deleted": ("is_deleted",),
        "merged_with_id": ("merged_with_id", "merged_into_id"),
        "phones": ("PHONE",), "emails": ("EMAIL",),
    },
    "leads": {
        "name": ("name",), "budget": ("price", "budget"), "pipeline_id": ("pipeline_id",),
        "stage_id": ("status_id", "stage_id"), "responsible_user_id": ("responsible_user_id",),
        "created_by": ("created_by",), "updated_by": ("updated_by",),
        "created_at": ("created_at",), "updated_at": ("updated_at",), "closed_at": ("closed_at",),
        "loss_reason_id": ("loss_reason_id",), "source_id": ("source_id",),
        "is_deleted": ("is_deleted",), "group_id": ("group_id",),
        "closest_task_at": ("closest_task_at",), "main_contact_id": ("main_contact_id",),
    },
    "tasks": {
        "task_type_id": ("task_type_id",), "text": ("text",), "created_by": ("created_by",),
        "responsible_user_id": ("responsible_user_id",), "updated_by": ("updated_by",),
        "created_at": ("created_at",), "updated_at": ("updated_at",),
        "complete_till": ("complete_till",), "duration": ("duration",),
        "is_completed": ("is_completed",), "result": ("result",),
        "completed_at": ("completed_at",), "completed_by": ("completed_by",),
        "entity_type": ("entity_type",), "entity_id": ("entity_id",), "group_id": ("group_id",),
    },
    "events": {
        "type": ("type",), "entity_type": ("entity_type",), "entity_id": ("entity_id",),
        "created_by": ("created_by",), "created_at": ("created_at",),
        "value_after": ("value_after",), "value_before": ("value_before",),
        "responsible_user_id": ("responsible_user_id",),
    },
    "talks": {
        "chat_id": ("chat_id",), "contact_id": ("contact_id",), "lead_id": ("lead_id", "deal_id"),
        "entity_type": ("entity_type",), "entity_id": ("entity_id",),
        "created_at": ("created_at",), "closed_at": ("closed_at",),
        "status": ("status",), "responsible_user_id": ("responsible_user_id",),
        "origin_id": ("origin_id",), "source_id": ("source_id",), "channel_id": ("channel_id",),
        "message_id": ("message_id",), "event_id": ("event_id",),
        "message_at": ("message_at", "created_at"), "author_id": ("author_id", "created_by"),
        "direction": ("direction",),
    },
    "users": {"name": ("name",), "email": ("email",), "is_active": ("is_active",), "group_id": ("group_id",), "role_id": ("role_id",)},
    "roles": {"name": ("name",)},
    "pipelines": {"name": ("name",), "is_active": ("is_active",)},
    "pipeline_statuses": {"pipeline_id": ("pipeline_id",), "name": ("name",), "sort": ("sort",), "type": ("type",), "color": ("color",), "is_system": ("is_system",), "is_editable": ("is_editable",)},
    "lead_custom_fields": {"name": ("name",), "code": ("code",), "type": ("type",), "entity_type": ("entity_type",), "group_id": ("group_id",), "sort": ("sort",), "is_predefined": ("is_predefined",), "is_required": ("is_required",), "is_multiple": ("is_multiple",), "is_editable": ("is_editable",)},
    "contact_custom_fields": {"name": ("name",), "code": ("code",), "type": ("type",), "entity_type": ("entity_type",), "group_id": ("group_id",), "sort": ("sort",), "is_predefined": ("is_predefined",), "is_required": ("is_required",), "is_multiple": ("is_multiple",), "is_editable": ("is_editable",)},
    "event_types": {"name": ("name",), "key": ("key",), "entity_type": ("entity_type",)},
    "task_types": {"name": ("name",), "id": ("id",), "code": ("code",)},
}

_TIME_KEYS = {"created_at", "updated_at", "closed_at", "complete_till", "completed_at", "message_at"}

# Section 3 (rows 43-82) of the amoCRM source map. Match the field caption
# delivered by amoCRM; unknown/renamed fields remain addressable by ID/name.
_LEAD_FIELD_KEYS = {
    "направление услуг": "service_direction",
    "основная услуга": "primary_service",
    "дополнительные услуги": "additional_services",
    "тип помещения": "premises_type",
    "площадь помещения": "premises_area",
    "адрес": "address",
    "город": "city",
    "подъезд": "entrance",
    "этаж": "floor",
    "квартира (офис)": "apartment_office",
    "планируемая дата уборки": "planned_cleaning_date",
    "время начала уборки": "cleaning_start_time",
    "клинеры": "cleaners",
    "менеджер объекта": "site_manager",
    "основная сумма": "primary_amount",
    "комментарии": "comments",
    "комментарий к уборке": "cleaning_comment",
    "оценка качества": "quality_rating",
    "оценка сервиса": "service_rating",
    "услуга основная — альтернативное поле": "primary_service_alternative",
    "дополнительные услуги — альтернативное поле": "additional_services_alternative",
    "комментарии к услугам": "service_comments",
    "откуда клиент": "client_source",
    "с сайта": "from_website",
    "объявление": "advertisement",
    "ссылка на объявление avito": "avito_listing_url",
    "кп": "proposal",
    "приоритет": "priority",
    "телефон реактивации": "reactivation_phone",
    "канал реактивации": "reactivation_channel",
    "текст реактивации": "reactivation_text",
    "utm_source": "utm_source",
    "utm_medium": "utm_medium",
    "utm_campaign": "utm_campaign",
    "utm_term": "utm_term",
    "utm_content": "utm_content",
    "roistat": "roistat",
    "особенности объекта": "property_features",
    "состав согласованных работ": "agreed_scope_of_work",
    "дополнительные договорённости": "additional_agreements",
}


def _custom_field_rows(entity_type: str, external_id: str, raw: Mapping[str, Any]) -> list[CustomFieldRow]:
    values = raw.get("custom_fields_values")
    if values is None:
        return []
    if not isinstance(values, list):
        raise MappingError("custom_fields_values must be an array or null")
    rows: list[CustomFieldRow] = []
    for field in values:
        if not isinstance(field, Mapping):
            raise MappingError("each custom field must be an object")
        field_id = _text(field.get("field_id"))
        if field_id is None:
            # Preserve malformed field objects at the entity raw level; do not
            # fabricate a relation key that could collide with another field.
            continue
        field_values = field.get("values")
        if field_values is None:
            field_values = []
        if not isinstance(field_values, list):
            field_values = [field_values]
        for ordinal, value_obj in enumerate(field_values, start=1):
            value = value_obj.get("value") if isinstance(value_obj, Mapping) and "value" in value_obj else value_obj
            rows.append(CustomFieldRow(
                owner_type=entity_type,
                owner_id=external_id,
                field_id=field_id,
                ordinal=ordinal,
                field_name=_text(field.get("field_name")),
                field_code=_text(field.get("field_code")),
                document_key=(
                    _LEAD_FIELD_KEYS.get(str(field.get("field_name", "")).strip().casefold())
                    if entity_type == "leads" else None
                ),
                value=value,
                raw=dict(value_obj) if isinstance(value_obj, Mapping) else {"value": value_obj},
            ))
    return rows


def _project_fields(entity_type: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for target, aliases in _FIELD_MAPS.get(entity_type, {}).items():
        if aliases == ("PHONE",):
            fields["phones"] = [dict(x) for x in raw.get("custom_fields_values", []) or []
                                if isinstance(x, Mapping) and str(x.get("field_code", "")).upper() == "PHONE"]
            continue
        if aliases == ("EMAIL",):
            fields["emails"] = [dict(x) for x in raw.get("custom_fields_values", []) or []
                                if isinstance(x, Mapping) and str(x.get("field_code", "")).upper() == "EMAIL"]
            continue
        value = _first(raw, *aliases)
        if target.endswith("_id") or target in {"created_by", "updated_by", "responsible_user_id", "group_id", "source_id", "author_id", "event_id", "message_id", "chat_id"}:
            fields[target] = _text(value)
        elif target in _TIME_KEYS:
            fields[target] = _timestamp(value)
        elif target == "budget":
            # Keep source precision/value; PostgreSQL numeric coercion belongs
            # to the schema layer. A missing/invalid value is not replaced by 0.
            fields[target] = value
        elif target == "result" and isinstance(value, Mapping):
            fields[target] = _text(_first(value, "text", "value", "name"))
        elif target in {"duration", "sort"}:
            fields[target] = value
        elif target in {"value_after", "value_before"}:
            fields[target] = value
        elif target in {"is_deleted", "is_completed", "is_active", "is_predefined", "is_required", "is_multiple", "is_editable"}:
            fields[target] = value if isinstance(value, bool) else None
        else:
            fields[target] = _text(value) if value is not None else None
    if entity_type == "leads" and fields.get("main_contact_id") is None:
        contacts = _id_list(_embedded(raw, "contacts"))
        main = next((item_id for item_id, item in contacts if item.get("is_main") is True), None)
        fields["main_contact_id"] = main
    return fields


def map_record(entity_type: str, raw: Mapping[str, Any]) -> MappingResult:
    """Map one saved API object into entity, relation and custom-field rows."""
    if not isinstance(raw, Mapping):
        raise MappingError("raw amoCRM record must be an object")
    external_id = _text(_first(raw, "id", "talk_id", "key", "code", "contact_id"))
    if external_id is None:
        raise MappingError(f"{entity_type}: record has no source ID")

    fields = _project_fields(entity_type, raw)
    if entity_type in {"contacts", "leads", "tasks", "events", "talks", "contact_chats", "users", "roles", "pipelines", "pipeline_statuses", "lead_custom_fields", "contact_custom_fields", "event_types", "task_types"}:
        fields["raw"] = dict(raw)
        record = MappedRecord(entity_type, external_id, fields)
    elif entity_type.endswith("_notes"):
        params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
        note_entity_type = {"leads": "lead", "contacts": "contact", "companies": "company", "customers": "customer", "tasks": "task"}.get(
            entity_type.removesuffix("_notes"), entity_type.removesuffix("_notes")
        )
        record = MappedRecord("notes", external_id, {
            "note_type": _text(raw.get("note_type")),
            "text": _first(raw, "text", "note") or _first(params, "text", "note"),
            "created_by": _text(raw.get("created_by")),
            "updated_by": _text(raw.get("updated_by")),
            "created_at": _timestamp(raw.get("created_at")),
            "updated_at": _timestamp(raw.get("updated_at")),
            "entity_type": note_entity_type,
            "entity_id": _text(raw.get("entity_id")),
            "responsible_user_id": _text(raw.get("responsible_user_id")),
            "source": _text(_first(raw, "source", "origin")),
            "is_deleted": raw.get("is_deleted") if isinstance(raw.get("is_deleted"), bool) else None,
            "params": params,
            "raw": dict(raw),
        })
        # A call is a typed view of the same source note. Keep the note ID as
        # its provenance key and only populate fields actually present in params.
        if str(raw.get("note_type", "")).lower() in {"call_in", "call_out", "call"}:
            params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
            call_fields = {
                "note_id": external_id,
                "uuid": _text(_first(params, "uniq", "uuid")),
                "direction": "incoming" if str(raw.get("note_type")).lower() == "call_in" else "outgoing" if str(raw.get("note_type")).lower() == "call_out" else None,
                "call_at": _timestamp(_first(params, "call_at", "started_at")),
                "client_phone": _text(_first(params, "phone", "client_phone")),
                "employee_phone": _text(_first(params, "employee_phone", "phone_number", "internal_number")),
                "call_event_id": _text(_first(params, "event_id", "call_event_id")),
                "duration": _first(params, "duration"),
                "status": _text(_first(params, "call_status", "status")),
                "result": _text(_first(params, "call_result", "result")),
                "employee_id": _text(_first(params, "employee_id", "user_id", "manager_id")),
                "note_author_id": _text(raw.get("created_by")),
                "entity_type": raw.get("entity_type"),
                "entity_id": _text(raw.get("entity_id")),
                "audio_url": _text(_first(params, "link", "audio_url")),
                "telephony_source": _text(_first(params, "source", "service")),
                "raw": dict(raw),
            }
            record = MappedRecord("calls", external_id, call_fields)
            primary_records = [MappedRecord("notes", external_id, {
                "note_type": _text(raw.get("note_type")), "text": _first(raw, "text", "note") or _first(params, "text", "note"),
                "created_by": _text(raw.get("created_by")), "updated_by": _text(raw.get("updated_by")),
                "created_at": _timestamp(raw.get("created_at")), "updated_at": _timestamp(raw.get("updated_at")),
                "entity_type": note_entity_type,
                "entity_id": _text(raw.get("entity_id")),
                "responsible_user_id": _text(raw.get("responsible_user_id")),
                "source": _text(_first(raw, "source", "origin")),
                "is_deleted": raw.get("is_deleted") if isinstance(raw.get("is_deleted"), bool) else None,
                "params": params, "raw": dict(raw),
            }), record]
        else:
            primary_records = [record]
        return MappingResult(tuple(primary_records), tuple(_relations(entity_type, external_id, raw)), tuple(_custom_field_rows(entity_type, external_id, raw)))
    else:
        # Unknown resource types are still represented losslessly, which makes
        # a newly collected API resource visible instead of silently discarded.
        record = MappedRecord(entity_type, external_id, {"raw": dict(raw)})

    return MappingResult(
        (record,),
        tuple(_relations(entity_type, external_id, raw)),
        tuple(_custom_field_rows(entity_type, external_id, raw)),
    )


def map_rows(entity_type: str, rows: Sequence[Mapping[str, Any]]) -> list[MappingResult]:
    return [map_record(entity_type, row) for row in rows]
