"""Unit tests for DeepPeek bilingual localization and Windows locale detection."""

from __future__ import annotations

import string
import sys

from src.i18n import _TRANSLATIONS, detect_system_language, get_supported_languages, normalize_language, t


def _extract_placeholders(template: str) -> set[str]:
    formatter = string.Formatter()
    return {
        field_name
        for _, field_name, _, _ in formatter.parse(template)
        if field_name is not None
    }


def test_supported_languages_and_100_percent_key_parity() -> None:
    assert get_supported_languages() == ("ru", "en")
    ru_keys = set(_TRANSLATIONS["ru"].keys())
    en_keys = set(_TRANSLATIONS["en"].keys())
    assert ru_keys == en_keys
    assert len(ru_keys) > 40


def test_placeholder_parity_between_ru_and_en() -> None:
    for key in _TRANSLATIONS["ru"]:
        ru_placeholders = _extract_placeholders(_TRANSLATIONS["ru"][key])
        en_placeholders = _extract_placeholders(_TRANSLATIONS["en"][key])
        assert ru_placeholders == en_placeholders, f"Placeholder mismatch for key {key!r}"


def test_t_formatting_and_fallback() -> None:
    assert t("btn.start", "ru") == "Начать поиск"
    assert t("btn.start", "en") == "Start Scan"
    assert t("status.scanning", "en", path="C:\\Demo") == "Scanning: C:\\Demo"
    assert t("btn.start", "fr") == "Start Scan"
    assert t("nonexistent.key", "ru") == "nonexistent.key"


def test_normalize_language() -> None:
    assert normalize_language("RU") == "ru"
    assert normalize_language(" en ") == "en"
    assert normalize_language("de") == "en"
    assert normalize_language(None) == "en"


def test_detect_system_language_windows_ui_id(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")

    # 0x0419 -> Russian
    monkeypatch.setattr("src.i18n.ctypes.windll.kernel32.GetUserDefaultUILanguage", lambda: 0x0419)
    assert detect_system_language() == "ru"

    # 0x0422 -> Ukrainian (CIS -> 'ru')
    monkeypatch.setattr("src.i18n.ctypes.windll.kernel32.GetUserDefaultUILanguage", lambda: 0x0422)
    assert detect_system_language() == "ru"

    # 0x0409 -> US English
    monkeypatch.setattr("src.i18n.ctypes.windll.kernel32.GetUserDefaultUILanguage", lambda: 0x0409)
    assert detect_system_language() == "en"


def test_detect_system_language_locale_fallback(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("src.i18n.locale.getlocale", lambda: ("ru_RU", "UTF-8"))
    assert detect_system_language() == "ru"

    monkeypatch.setattr("src.i18n.locale.getlocale", lambda: ("en_US", "UTF-8"))
    assert detect_system_language() == "en"
