"""Unit tests for PyInstaller-safe resource path resolution and version loading."""

from __future__ import annotations

import sys
from pathlib import Path

from src.resources import get_version, resource_path


def test_resource_path_dev_mode() -> None:
    ico = resource_path("assets/ico/DeepPeek.ico")
    assert ico.exists()
    assert ico.name == "DeepPeek.ico"


def test_resource_path_meipass(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    resolved = resource_path("assets/ico/DeepPeek.ico")
    assert resolved == tmp_path / "assets/ico/DeepPeek.ico"


def test_get_version() -> None:
    assert get_version() == "0.4.0"
