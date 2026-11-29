"""Non-blocking GitHub Releases update checker using Python standard library."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import urllib.error
import urllib.request

GITHUB_LATEST_RELEASE_URL = "https://api.github.com/repos/FooZzee/DeepPeek/releases/latest"
_DEFAULT_FALLBACK_URL = "https://github.com/FooZzee/DeepPeek/releases"
_SEMVER_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:[-+].*)?$")


@dataclass(frozen=True, slots=True)
class UpdateInfo:
    """Metadata for an available GitHub release."""

    version: str
    title: str
    html_url: str
    body: str


@dataclass(frozen=True, slots=True)
class UpdateCheckResult:
    """Structured result of an update check."""

    update: UpdateInfo | None
    error: str | None = None


def parse_version(raw: str) -> tuple[int, ...]:
    """Parse a semantic version string like 'v0.5.0' or '0.5.1-beta' into integers."""
    if not isinstance(raw, str):
        return ()
    cleaned = raw.strip()
    if not cleaned:
        return ()
    match = _SEMVER_RE.match(cleaned)
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def _has_prerelease_suffix(raw: str) -> bool:
    cleaned = raw.strip().lstrip("vV")
    return "-" in cleaned.split("+", 1)[0]


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if latest represents a strictly newer version than current."""
    latest_parts = parse_version(latest)
    current_parts = parse_version(current)
    if not latest_parts or not current_parts:
        return False

    max_len = max(len(latest_parts), len(current_parts))
    padded_latest = latest_parts + (0,) * (max_len - len(latest_parts))
    padded_current = current_parts + (0,) * (max_len - len(current_parts))

    if padded_latest != padded_current:
        return padded_latest > padded_current

    # Same numeric tuple: a stable release is newer than a pre-release,
    # whereas a pre-release is NOT newer than the matching stable release.
    return _has_prerelease_suffix(current) and not _has_prerelease_suffix(latest)


def _safe_release_url(url: object) -> str:
    if isinstance(url, str) and url.startswith("https://"):
        return url
    return _DEFAULT_FALLBACK_URL


def check_for_updates(
    current_version: str,
    timeout: float = 5.0,
    api_url: str = GITHUB_LATEST_RELEASE_URL,
) -> UpdateCheckResult:
    """Query GitHub Releases API for a newer version without raising network errors."""
    request = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"DeepPeek/{current_version}",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw_bytes = response.read()
        data = json.loads(raw_bytes.decode("utf-8"))
    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
        TimeoutError,
        ValueError,
        OSError,
    ) as exc:
        return UpdateCheckResult(update=None, error=str(exc))

    if not isinstance(data, dict):
        return UpdateCheckResult(update=None, error="Invalid JSON payload")

    tag_name = str(data.get("tag_name") or "").strip()
    if not tag_name or not is_newer_version(tag_name, current_version):
        return UpdateCheckResult(update=None, error=None)

    title = str(data.get("name") or tag_name).strip()
    html_url = _safe_release_url(data.get("html_url"))
    body = str(data.get("body") or "").strip()

    return UpdateCheckResult(
        update=UpdateInfo(
            version=tag_name,
            title=title,
            html_url=html_url,
            body=body,
        ),
        error=None,
    )


def fetch_latest_update(
    current_version: str,
    timeout: float = 5.0,
    api_url: str = GITHUB_LATEST_RELEASE_URL,
) -> UpdateInfo | None:
    """Return UpdateInfo if a newer release is available, or None otherwise."""
    return check_for_updates(
        current_version=current_version,
        timeout=timeout,
        api_url=api_url,
    ).update
