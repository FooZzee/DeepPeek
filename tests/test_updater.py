"""Unit tests for the GitHub Releases update checker."""

from __future__ import annotations

import io
import json
import urllib.error

from src.updater import (
    UpdateInfo,
    check_for_updates,
    fetch_latest_update,
    is_newer_version,
    parse_version,
)


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_parse_version_cases() -> None:
    assert parse_version("v0.5.0") == (0, 5, 0)
    assert parse_version("V1.2.3") == (1, 2, 3)
    assert parse_version("0.5.1") == (0, 5, 1)
    assert parse_version("v0.6.0-beta.1") == (0, 6, 0)
    assert parse_version("") == ()
    assert parse_version("not-a-version") == ()


def test_is_newer_version_cases() -> None:
    assert is_newer_version("v0.5.0", "0.4.0") is True
    assert is_newer_version("0.5.1", "v0.5.0") is True
    assert is_newer_version("v1.0", "0.9.9") is True
    assert is_newer_version("v0.5.0", "0.5.0") is False
    assert is_newer_version("v0.4.0", "0.5.0") is False
    assert is_newer_version("v0.5.0-rc1", "0.5.0") is False
    assert is_newer_version("v0.5.0", "0.5.0-rc1") is True
    assert is_newer_version("invalid", "0.5.0") is False


def test_check_for_updates_returns_update_info_when_newer(monkeypatch) -> None:
    payload = json.dumps(
        {
            "tag_name": "v0.6.0",
            "name": "v0.6.0 — Release",
            "html_url": "https://github.com/FooZzee/DeepPeek/releases/tag/v0.6.0",
            "body": "- Added feature X",
        }
    ).encode("utf-8")
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=5.0: _FakeResponse(payload))

    res = check_for_updates("0.5.0")
    assert res.error is None
    assert res.update == UpdateInfo(
        version="v0.6.0",
        title="v0.6.0 — Release",
        html_url="https://github.com/FooZzee/DeepPeek/releases/tag/v0.6.0",
        body="- Added feature X",
    )


def test_check_for_updates_returns_none_when_up_to_date_or_older(monkeypatch) -> None:
    for tag in ("v0.5.0", "v0.4.0"):
        payload = json.dumps({"tag_name": tag, "html_url": "https://github.com/FooZzee/DeepPeek"}).encode("utf-8")
        monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=5.0, p=payload: _FakeResponse(p))

        res = check_for_updates("0.5.0")
        assert res.error is None
        assert res.update is None
        assert fetch_latest_update("0.5.0") is None


def test_check_for_updates_handles_network_and_json_errors(monkeypatch) -> None:
    def raise_url_error(req, timeout=5.0):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", raise_url_error)
    res_offline = check_for_updates("0.5.0")
    assert res_offline.update is None
    assert res_offline.error is not None

    def raise_timeout(req, timeout=5.0):
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", raise_timeout)
    res_timeout = check_for_updates("0.5.0")
    assert res_timeout.update is None
    assert res_timeout.error is not None

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda req, timeout=5.0: _FakeResponse(b"{bad json"),
    )
    res_bad_json = check_for_updates("0.5.0")
    assert res_bad_json.update is None
    assert res_bad_json.error is not None
