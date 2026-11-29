"""Persistent JSON configuration for DeepPeek."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from typing import Any

from src.i18n import SUPPORTED_LANGUAGES, detect_system_language


@dataclass(slots=True)
class AppConfig:
    """User preferences persisted across DeepPeek sessions."""

    language: str = ""
    mode: str = "all"
    include_dotfiles: bool = False
    exclude_system: bool = False
    exclude_windows: bool = False
    exclude_programs: bool = False
    exclude_thumbs_db: bool = True
    custom_excluded_folders: str = ""
    custom_extensions: str = ""
    min_size_filter: str = "any"
    preview_visible: bool = True
    window_geometry: str = "1280x780"
    check_updates_on_startup: bool = True
    skipped_update_version: str = ""

    def __post_init__(self) -> None:
        if not self.language:
            self.language = detect_system_language()


def get_config_path() -> Path:
    """Return %LOCALAPPDATA%\\DeepPeek\\config.json path."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "DeepPeek" / "config.json"
    return Path.home() / "AppData" / "Local" / "DeepPeek" / "config.json"


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    return default


def _coerce_str(value: Any, default: str) -> str:
    if isinstance(value, str):
        return value
    return default


def _coerce_lang(value: Any, default: str) -> str:
    if isinstance(value, str):
        code = value.strip().lower()
        if code in SUPPORTED_LANGUAGES:
            return code
    return default


def load_config(path: Path | None = None) -> AppConfig:
    """Load configuration from JSON, falling back to defaults if missing or invalid."""
    cfg_path = path or get_config_path()
    defaults = AppConfig()
    try:
        raw_text = cfg_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, ValueError, TypeError):
        return defaults

    if not isinstance(data, dict):
        return defaults

    return AppConfig(
        language=_coerce_lang(data.get("language"), defaults.language),
        mode=_coerce_str(data.get("mode"), defaults.mode),
        include_dotfiles=_coerce_bool(data.get("include_dotfiles"), defaults.include_dotfiles),
        exclude_system=_coerce_bool(data.get("exclude_system"), defaults.exclude_system),
        exclude_windows=_coerce_bool(data.get("exclude_windows"), defaults.exclude_windows),
        exclude_programs=_coerce_bool(data.get("exclude_programs"), defaults.exclude_programs),
        exclude_thumbs_db=_coerce_bool(data.get("exclude_thumbs_db"), defaults.exclude_thumbs_db),
        custom_excluded_folders=_coerce_str(
            data.get("custom_excluded_folders"), defaults.custom_excluded_folders
        ),
        custom_extensions=_coerce_str(
            data.get("custom_extensions"), defaults.custom_extensions
        ),
        min_size_filter=_coerce_str(data.get("min_size_filter"), defaults.min_size_filter),
        preview_visible=_coerce_bool(data.get("preview_visible"), defaults.preview_visible),
        window_geometry=_coerce_str(data.get("window_geometry"), defaults.window_geometry),
        check_updates_on_startup=_coerce_bool(
            data.get("check_updates_on_startup"), defaults.check_updates_on_startup
        ),
        skipped_update_version=_coerce_str(
            data.get("skipped_update_version"), defaults.skipped_update_version
        ),
    )


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist configuration to JSON safely."""
    cfg_path = path or get_config_path()
    try:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(
            json.dumps(asdict(config), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
