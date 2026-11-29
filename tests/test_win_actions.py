"""Unit tests for Windows attribute actions."""

from __future__ import annotations

import ctypes
from pathlib import Path
import pytest

from src.win_actions import FILE_ATTRIBUTE_HIDDEN, unhide_item


def _get_attrs(path: Path) -> int:
    return int(ctypes.windll.kernel32.GetFileAttributesW(str(path)))


def test_unhide_item_removes_hidden_attribute(tmp_path: Path) -> None:
    target = tmp_path / "secret.txt"
    target.write_text("keep content", encoding="utf-8")
    assert ctypes.windll.kernel32.SetFileAttributesW(str(target), FILE_ATTRIBUTE_HIDDEN) != 0
    assert (_get_attrs(target) & FILE_ATTRIBUTE_HIDDEN) != 0

    unhide_item(str(target))

    assert (_get_attrs(target) & FILE_ATTRIBUTE_HIDDEN) == 0
    assert target.read_text(encoding="utf-8") == "keep content"


def test_unhide_item_raises_on_missing_path(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.txt"
    with pytest.raises(OSError):
        unhide_item(str(missing))
