"""Export helpers for DeepPeek scan results (.csv and .txt)."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Sequence

from src.scanner import FoundItem

_SIZE_UNITS = ("Б", "КБ", "МБ", "ГБ", "ТБ")


def format_size(size_bytes: int | None) -> str:
    """Format byte size into a human-readable Russian string."""
    if size_bytes is None:
        return "—"
    value = float(size_bytes)
    for unit in _SIZE_UNITS:
        if value < 1024.0 or unit == _SIZE_UNITS[-1]:
            if unit == "Б":
                return f"{int(value)} {unit}"
            if unit in ("ГБ", "ТБ"):
                return f"{value:.2f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{int(size_bytes)} Б"


def format_timestamp(ts: float) -> str:
    """Format a POSIX timestamp as YYYY-MM-DD HH:MM:SS."""
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return "—"


def export_to_csv(destination: str | Path, items: Sequence[FoundItem]) -> None:
    """Write scan results to a UTF-8 BOM CSV file."""
    path = Path(destination)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["Имя", "Тип", "Полный путь", "Размер (байт)", "Размер", "Дата изменения"])
        for item in items:
            writer.writerow(
                [
                    item.name,
                    "Папка" if item.is_dir else "Файл",
                    item.path,
                    "" if item.size_bytes is None else item.size_bytes,
                    format_size(item.size_bytes),
                    format_timestamp(item.modified_ts),
                ]
            )


def export_to_txt(destination: str | Path, items: Sequence[FoundItem]) -> None:
    """Write scan results to a clean UTF-8 plain-text report."""
    path = Path(destination)
    total_bytes = sum(item.size_bytes or 0 for item in items)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(
            f"DeepPeek — Отчёт о скрытых объектах (всего: {len(items)}, размер: {format_size(total_bytes)})\n"
        )
        fh.write("=" * 80 + "\n")
        for item in items:
            kind = "Папка" if item.is_dir else "Файл"
            size_str = format_size(item.size_bytes)
            dt_str = format_timestamp(item.modified_ts)
            fh.write(f"[{kind}] {item.path} | {size_str} | {dt_str}\n")
