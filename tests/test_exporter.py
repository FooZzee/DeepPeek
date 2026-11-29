"""Unit tests for localized CSV and TXT export helpers."""

from __future__ import annotations

from pathlib import Path

from src.exporter import export_to_csv, export_to_txt, format_size
from src.scanner import FoundItem


def test_format_size_localized() -> None:
    assert format_size(None, "ru") == "—"
    assert format_size(512, "ru") == "512 Б"
    assert format_size(512, "en") == "512 B"
    assert format_size(2 * 1024 * 1024, "en") == "2.0 MB"


def test_export_csv_and_txt_localized(tmp_path: Path) -> None:
    items = [
        FoundItem(name="secret.png", is_dir=False, path="Z:\\secret.png", size_bytes=2048, modified_ts=0.0),
        FoundItem(name="HiddenDir", is_dir=True, path="Z:\\HiddenDir", size_bytes=None, modified_ts=0.0),
    ]

    csv_en = tmp_path / "out_en.csv"
    export_to_csv(csv_en, items, lang="en")
    csv_text = csv_en.read_text(encoding="utf-8-sig")
    assert "Name;Type;Full Path;Size (bytes);Size;Date Modified" in csv_text
    assert ";File;" in csv_text
    assert ";Folder;" in csv_text

    txt_en = tmp_path / "out_en.txt"
    export_to_txt(txt_en, items, lang="en")
    txt_text = txt_en.read_text(encoding="utf-8")
    assert "DeepPeek — Hidden Items Report (total: 2, size: 2.0 KB)" in txt_text
    assert "[File]" in txt_text
    assert "[Folder]" in txt_text
