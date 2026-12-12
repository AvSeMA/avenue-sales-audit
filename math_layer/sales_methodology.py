"""Approved Sales v1.0.0: deterministic text classification, never fuzzy matching."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence

STAGE_EVENT_MAP = {"13028574":"booked","68906790":"completed","142":"won","143":"lost"}
METHODOLOGY_VERSION = "1.0.0"

def normalize_label(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def classify_additional_services(texts: Sequence[str], aliases: Mapping[str,str]) -> list[str] | None:
    """Return unique controlled service IDs or None for any unclassified input.

    Whole labels take precedence. Only explicit semicolon/newline delimiters
    are supported. Commas, numbers and arbitrary prose are not guessed.
    """
    index = {}
    for alias, service_id in aliases.items():
        key=normalize_label(alias)
        if not key or not service_id or not isinstance(service_id,str):
            raise ValueError("invalid service dictionary entry")
        if key in index and index[key]!=service_id:
            raise ValueError("ambiguous service dictionary")
        index[key]=service_id
    result=set()
    for text in texts:
        if not isinstance(text,str):
            return None
        key=normalize_label(text)
        if not key:
            continue
        if key in index:
            result.add(index[key])
            continue
        for part in re.split(r"[;\r\n]+",text):
            token=normalize_label(part)
            if not token:
                continue
            if token not in index:
                return None
            result.add(index[token])
    return sorted(result)
