"""PyInstaller-safe resource and version path helpers."""

from __future__ import annotations

import sys
from pathlib import Path


def get_base_dir() -> Path:
    """Return the runtime base directory (PyInstaller _MEIPASS or project root)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def resource_path(relative_path: str | Path) -> Path:
    """Resolve a resource path for both development and PyInstaller builds."""
    return get_base_dir() / Path(relative_path)


def get_version() -> str:
    """Read application semantic version from the VERSION file."""
    version_file = resource_path("VERSION")
    try:
        version = version_file.read_text(encoding="utf-8").strip()
        return version or "0.1.0"
    except OSError:
        return "0.1.0"
