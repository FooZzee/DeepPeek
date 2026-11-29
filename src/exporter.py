"""Export helpers for DeepPeek scan results (.csv and .txt)."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Sequence

from src.i18n import t
from src.scanner import FoundItem

_UNIT_KEYS = ("unit.b", "unit.kb", "unit.mb", "unit.gb", "unit.tb")


def format_size(size_bytes: int | None, lang: str = "ru") -> str:
    """Format byte size into a localized human-readable string."""
    if size_bytes is None:
        return "—"
    value = float(size_bytes)
    for unit_key in _UNIT_KEYS:
        if value < 1024.0 or unit_key == _UNIT_KEYS[-1]:
            unit = t(unit_key, lang)
            if unit_key == "unit.b":
                return f"{int(value)} {unit}"
            if unit_key in ("unit.gb", "unit.tb"):
                return f"{value:.2f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{int(size_bytes)} {t('unit.b', lang)}"


def format_timestamp(ts: float) -> str:
    """Format a POSIX timestamp as YYYY-MM-DD HH:MM:SS."""
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return "—"


def export_to_csv(
    destination: str | Path,
    items: Sequence[FoundItem],
    lang: str = "ru",
) -> None:
    """Write scan results to a UTF-8 BOM CSV file."""
    path = Path(destination)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(
            [
                t("export.csv_name", lang),
                t("export.csv_kind", lang),
                t("export.csv_path", lang),
                t("export.csv_bytes", lang),
                t("export.csv_size", lang),
                t("export.csv_modified", lang),
            ]
        )
        for item in items:
            writer.writerow(
                [
                    item.name,
                    t("kind.folder" if item.is_dir else "kind.file", lang),
                    item.path,
                    "" if item.size_bytes is None else item.size_bytes,
                    format_size(item.size_bytes, lang=lang),
                    format_timestamp(item.modified_ts),
                ]
            )


def export_to_txt(
    destination: str | Path,
    items: Sequence[FoundItem],
    lang: str = "ru",
) -> None:
    """Write scan results to a clean UTF-8 plain-text report."""
    path = Path(destination)
    total_bytes = sum(item.size_bytes or 0 for item in items)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(
            t(
                "export.txt_header",
                lang,
                count=len(items),
                total=format_size(total_bytes, lang=lang),
            )
            + "\n"
        )
        fh.write("=" * 80 + "\n")
        for item in items:
            kind = t("kind.folder" if item.is_dir else "kind.file", lang)
            size_str = format_size(item.size_bytes, lang=lang)
            dt_str = format_timestamp(item.modified_ts)
            fh.write(f"[{kind}] {item.path} | {size_str} | {dt_str}\n")
