"""Unit tests for persistent JSON configuration."""

from __future__ import annotations

from pathlib import Path

from src.config import AppConfig, load_config, save_config


def test_load_config_defaults_when_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.config.detect_system_language", lambda: "en")
    cfg = load_config(tmp_path / "missing.json")
    assert cfg.language == "en"
    assert cfg.mode == "all"
    assert cfg.exclude_thumbs_db is True
    assert cfg.check_updates_on_startup is True
    assert cfg.skipped_update_version == ""


def test_save_and_load_config_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "DeepPeek" / "config.json"
    expected = AppConfig(
        language="en",
        mode="videos",
        include_dotfiles=True,
        exclude_system=True,
        exclude_windows=True,
        exclude_programs=False,
        exclude_thumbs_db=False,
        custom_excluded_folders="SteamLibrary, .git",
        custom_extensions=".mp4, .mkv",
        min_size_filter="10mb",
        preview_visible=False,
        window_geometry="1300x800+10+20",
        check_updates_on_startup=False,
        skipped_update_version="v0.6.0",
    )
    save_config(expected, cfg_path)
    loaded = load_config(cfg_path)
    assert loaded == expected


def test_load_config_falls_back_on_corrupted_json(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.config.detect_system_language", lambda: "ru")
    cfg_path = tmp_path / "bad.json"
    cfg_path.write_text("{broken json!!!", encoding="utf-8")
    assert load_config(cfg_path) == AppConfig(language="ru")


def test_load_config_sanitizes_bad_field_types(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.config.detect_system_language", lambda: "ru")
    cfg_path = tmp_path / "bad_types.json"
    cfg_path.write_text(
        '{"language": "de", "mode": 123, "exclude_system": "yes", "preview_visible": false}',
        encoding="utf-8",
    )
    loaded = load_config(cfg_path)
    assert loaded.language == "ru"
    assert loaded.mode == "all"
    assert loaded.exclude_system is False
    assert loaded.preview_visible is False
