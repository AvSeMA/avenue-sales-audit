"""Deprecated standalone mapper entry point.

Mapping now runs directly on each API page into the approved typed tables;
there is intentionally no raw staging table to remap from.
"""
from __future__ import annotations


def main() -> None:
    raise SystemExit(
        "Отдельный маппинг отключён: записи amoCRM раскладываются в public.src_* "
        "сразу при сборе. Raw staging-таблица не создаётся."
    )


if __name__ == "__main__":
    main()
