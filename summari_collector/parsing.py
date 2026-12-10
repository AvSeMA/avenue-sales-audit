from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

SAMARA = ZoneInfo("Europe/Samara")
_CALL_ID_RE = re.compile(r"ProcessedCall object \((\d+)\)")
_ENTITY_ID_RE = re.compile(r"/(?:leads|contacts)/detail/(\d+)")


def _clean_text(node: Any, *, preserve_newlines: bool = False) -> str:
    if node is None:
        return ""
    separator = "" if preserve_newlines else " "
    text = node.get_text(separator=separator, strip=not preserve_newlines)
    return text.strip() if preserve_newlines else " ".join(text.split())


def _parse_call_date(value: str) -> datetime | date | None:
    text = " ".join(value.split())
    for pattern in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            return datetime.strptime(text, pattern).replace(tzinfo=SAMARA)
        except ValueError:
            pass
    try:
        return datetime.strptime(text, "%d.%m.%Y").date()
    except ValueError:
        pass
    return None


def _read_chronology(node: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    if node is None:
        return result
    for row in node.select("tr"):
        cells = row.find_all("td")
        if len(cells) >= 2:
            result[_clean_text(cells[0])] = _clean_text(cells[1])
    return result


def parse_call_html(html: str, detail_url: str, fallback_call_at: datetime | None = None) -> dict[str, Any]:
    """Extract the labelled values shown by a Summari ProcessedCall HTML form."""
    soup = BeautifulSoup(html, "html.parser")
    title = _clean_text(soup.title)
    match = _CALL_ID_RE.search(title)
    if not match:
        match = re.search(r"/calls/processedcall/(\d+)/change/?$", urlparse(detail_url).path)
    if not match:
        raise ValueError("Summari detail page does not expose a ProcessedCall ID in its title or URL")
    call_id = match.group(1)

    fields: dict[str, str] = {}
    entity_href = ""
    entity_id: str | None = None
    for row in soup.select(".form-row"):
        label_node = row.find("label")
        value_node = row.select_one(".readonly")
        if label_node is None:
            continue
        label = _clean_text(label_node)
        if label == "Транскрипт" and value_node is not None:
            value = _clean_text(value_node.find("pre") or value_node, preserve_newlines=True)
        elif label == "Саммари звонка" and value_node is not None:
            summary_node = value_node.find(style=re.compile(r"white-space\s*:\s*pre-wrap")) or value_node
            value = _clean_text(summary_node, preserve_newlines=True)
        else:
            value = _clean_text(value_node)
        fields[label] = value
        if label == "Сущность в amoCRM" and value_node is not None:
            link = value_node.find("a", href=True)
            if link is not None:
                entity_href = str(link.get("href") or "")
                entity_match = _ENTITY_ID_RE.search(urlparse(entity_href).path)
                if entity_match:
                    entity_id = entity_match.group(1)

    chronology_node = next(
        (row.select_one(".readonly") for row in soup.select(".form-row")
         if _clean_text(row.find("label")) == "Хронология"),
        None,
    )
    chronology = _read_chronology(chronology_node)
    call_at_raw = chronology.get("Звонок начат", "")
    call_at = _parse_call_date(call_at_raw) or fallback_call_at

    entity_type_raw = fields.get("Тип сущности", "").strip().lower()
    entity_type = {"lead": "Сделка", "contact": "Контакт"}.get(entity_type_raw, fields.get("Тип сущности") or None)
    note_id = fields.get("ID заметки", "").strip() or None
    duration_raw = fields.get("Длительность, сек", "").strip()
    try:
        duration_sec = int(duration_raw) if duration_raw else None
    except ValueError:
        duration_sec = None

    return {
        "call_id": call_id,
        "note_id": note_id,
        "entity_id": entity_id,
        "entity_type": entity_type,
        "entity_type_code": entity_type_raw or None,
        "call_at": call_at,
        "duration_sec": duration_sec,
        "audio_url": fields.get("URL аудио") or None,
        "call_summary": fields.get("Саммари звонка") or None,
        "transcript_text": fields.get("Транскрипт") or None,
        "source_url": detail_url,
        "raw_payload": {
            "call_id": call_id,
            "source_url": detail_url,
            "entity_url": entity_href or None,
            "source_timezone": "Europe/Samara",
            "call_at_raw": call_at_raw or None,
            "chronology": chronology,
            "fields": fields,
        },
    }
