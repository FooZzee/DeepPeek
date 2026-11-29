"""Application entry point for DeepPeek."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    _project_root = str(Path(__file__).resolve().parent.parent)
    if _project_root not in sys.path:
        sys.path.insert(0, _project_root)

from src.resources import get_version
from src.ui import DeepPeekApp


def _set_windows_app_user_model_id(version: str) -> None:
    """Register explicit AppUserModelID so Windows taskbar renders DeepPeek.ico."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            f"DeepPeek.App.{version}"
        )
    except (AttributeError, OSError):
        pass


def main() -> int:
    """Launch the DeepPeek desktop application."""
    version = get_version()
    _set_windows_app_user_model_id(version)
    app = DeepPeekApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
