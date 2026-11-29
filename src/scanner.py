"""Read-only multithreaded-friendly Windows hidden file and folder scanner."""

from __future__ import annotations

import os
import re
import stat
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Sequence

FILE_ATTRIBUTE_HIDDEN = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0x2)
FILE_ATTRIBUTE_SYSTEM = getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 0x4)

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".bmp",
        ".webp",
        ".tiff",
        ".tif",
        ".ico",
        ".heic",
        ".avif",
        ".svg",
    }
)

VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".mp4",
        ".mkv",
        ".avi",
        ".mov",
        ".wmv",
        ".webm",
        ".flv",
        ".m4v",
    }
)

ARCHIVE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".zip",
        ".rar",
        ".7z",
        ".tar",
        ".gz",
        ".iso",
    }
)

_SYSTEM_ROOT_DIRS: frozenset[str] = frozenset(
    {
        "$recycle.bin",
        "system volume information",
        "recovery",
        "config.msi",
        "$winreagent",
        "msocache",
        "boot",
        "efi",
    }
)

_WINDOWS_ROOT_DIRS: frozenset[str] = frozenset(
    {
        "windows",
        "windows.old",
        "perflogs",
    }
)

_PROGRAM_ROOT_DIRS: frozenset[str] = frozenset(
    {
        "program files",
        "program files (x86)",
        "programdata",
    }
)

_PROGRAM_ANY_DEPTH_DIRS: frozenset[str] = frozenset(
    {
        "windowsapps",
        "appdata",
    }
)


class ScanMode(str, Enum):
    """Target item filter modes."""

    ALL = "all"
    FILES = "files"
    FOLDERS = "folders"
    IMAGES = "images"
    IMAGE_FOLDERS = "image_folders"
    VIDEOS = "videos"
    ARCHIVES = "archives"


@dataclass(frozen=True, slots=True)
class ExclusionConfig:
    """Exclusion filters applied during scanning (with early directory pruning)."""

    exclude_system: bool = False
    exclude_windows: bool = False
    exclude_programs: bool = False
    exclude_thumbs_db: bool = True
    custom_excluded_folders: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FoundItem:
    """Represents a discovered hidden file or directory."""

    name: str
    is_dir: bool
    path: str
    size_bytes: int | None
    modified_ts: float


@dataclass(frozen=True, slots=True)
class ScanProgress:
    """Live progress snapshot emitted by the scanner."""

    current_path: str
    scanned_count: int
    matches_count: int
    total_bytes: int = 0


def parse_csv_tokens(raw: str, *, as_extensions: bool = False) -> tuple[str, ...]:
    """Parse a comma/semicolon-separated string into normalized lowercase tokens."""
    tokens: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[,;]", raw):
        token = part.strip().lower()
        if not token:
            continue
        if as_extensions and not token.startswith("."):
            token = f".{token}"
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    return tuple(tokens)


def parse_min_size_bytes(raw: str) -> int:
    """Parse a preset label or numeric megabyte input into bytes."""
    text = raw.strip().lower()
    if not text or text in {"любой", "any", "0", "0 мб", "0 mb"}:
        return 0
    if "гб" in text or "gb" in text:
        match = re.search(r"(\d+(?:[.,]\d+)?)", text)
        if match:
            gb = float(match.group(1).replace(",", "."))
            return int(max(0.0, gb) * 1024 * 1024 * 1024)
        return 0

    match = re.search(r"(\d+(?:[.,]\d+)?)", text)
    if not match:
        return 0
    mb = float(match.group(1).replace(",", "."))
    return int(max(0.0, mb) * 1024 * 1024)


def _get_ext(name: str) -> str:
    _, ext = os.path.splitext(name)
    return ext.lower()


def is_image_filename(name: str) -> bool:
    """Return True if filename has a supported image extension."""
    return _get_ext(name) in IMAGE_EXTENSIONS


def is_video_filename(name: str) -> bool:
    """Return True if filename has a supported video extension."""
    return _get_ext(name) in VIDEO_EXTENSIONS


def is_archive_filename(name: str) -> bool:
    """Return True if filename has a supported archive extension."""
    return _get_ext(name) in ARCHIVE_EXTENSIONS


def _normalize_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _get_system_root_norm() -> str | None:
    sys_root = os.environ.get("SystemRoot")
    if not sys_root:
        return None
    return _normalize_path(sys_root)


def _is_excluded_by_name_or_path(
    entry_name: str,
    entry_path: str,
    is_dir: bool,
    at_scan_root: bool,
    exclusions: ExclusionConfig,
    custom_dir_set: frozenset[str],
    system_root_norm: str | None,
) -> bool:
    """Check name/path-based exclusions before stat() for fast early pruning."""
    name_lower = entry_name.lower()

    if not is_dir:
        if exclusions.exclude_thumbs_db and name_lower == "thumbs.db":
            return True
        return False

    if custom_dir_set and name_lower in custom_dir_set:
        return True

    if exclusions.exclude_system and at_scan_root and name_lower in _SYSTEM_ROOT_DIRS:
        return True

    if exclusions.exclude_windows:
        if at_scan_root and name_lower in _WINDOWS_ROOT_DIRS:
            return True
        if system_root_norm is not None and _normalize_path(entry_path) == system_root_norm:
            return True

    if exclusions.exclude_programs:
        if at_scan_root and name_lower in _PROGRAM_ROOT_DIRS:
            return True
        if name_lower in _PROGRAM_ANY_DEPTH_DIRS:
            return True

    return False


def find_first_image_in_folder(
    folder_path: str,
    exclusions: ExclusionConfig | None = None,
    root_norms: set[str] | None = None,
    system_root_norm: str | None = None,
    stop_event: threading.Event | None = None,
) -> str | None:
    """Find and return the path to the first image file inside folder_path, or None."""
    excl = exclusions or ExclusionConfig()
    roots = root_norms or set()
    sys_root = system_root_norm if system_root_norm is not None else _get_system_root_norm()
    cancel = stop_event or threading.Event()
    custom_dir_set = frozenset(d.strip().lower() for d in excl.custom_excluded_folders if d.strip())

    local_stack: list[str] = [folder_path]
    while local_stack:
        if cancel.is_set():
            return None
        current = local_stack.pop()
        at_root = _normalize_path(current) in roots
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if cancel.is_set():
                        return None
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except (PermissionError, FileNotFoundError, OSError):
                        continue

                    if _is_excluded_by_name_or_path(
                        entry.name,
                        entry.path,
                        is_dir,
                        at_root,
                        excl,
                        custom_dir_set,
                        sys_root,
                    ):
                        continue

                    if excl.exclude_system:
                        try:
                            st = entry.stat(follow_symlinks=False)
                            if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_SYSTEM:
                                continue
                        except (PermissionError, FileNotFoundError, OSError):
                            continue

                    if is_dir:
                        local_stack.append(entry.path)
                    elif is_image_filename(entry.name):
                        return entry.path
        except (PermissionError, FileNotFoundError, OSError):
            continue
    return None


def is_hidden_entry(
    entry: os.DirEntry[str],
    include_dotfiles: bool = False,
) -> tuple[bool, os.stat_result | None]:
    """Check whether a DirEntry has Windows FILE_ATTRIBUTE_HIDDEN (or dot prefix)."""
    try:
        st = entry.stat(follow_symlinks=False)
    except (PermissionError, FileNotFoundError, OSError):
        return False, None

    attrs = getattr(st, "st_file_attributes", 0)
    hidden = bool(attrs & FILE_ATTRIBUTE_HIDDEN)
    if not hidden and include_dotfiles and entry.name.startswith("."):
        hidden = True
    return hidden, st


def scan_drives(
    roots: Sequence[str],
    mode: ScanMode = ScanMode.ALL,
    include_dotfiles: bool = False,
    exclusions: ExclusionConfig | None = None,
    custom_extensions: Sequence[str] | None = None,
    min_size_bytes: int = 0,
    stop_event: threading.Event | None = None,
    on_batch: Callable[[list[FoundItem]], None] | None = None,
    on_progress: Callable[[ScanProgress], None] | None = None,
    batch_size: int = 50,
    progress_interval: float = 0.08,
) -> tuple[int, int, bool]:
    """Scan the given root paths iteratively without modifying any files.

    Returns (scanned_count, matches_count, cancelled).
    """
    cancel = stop_event or threading.Event()
    excl = exclusions or ExclusionConfig()
    custom_dir_set = frozenset(d.strip().lower() for d in excl.custom_excluded_folders if d.strip())
    ext_filter = frozenset(
        (ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}")
        for ext in (custom_extensions or ())
        if ext.strip()
    )

    clean_roots = [os.fspath(r) for r in roots if r]
    root_norms = {_normalize_path(r) for r in clean_roots}
    system_root_norm = _get_system_root_norm()

    stack: list[str] = list(reversed(clean_roots))
    batch: list[FoundItem] = []

    scanned_count = 0
    matches_count = 0
    total_bytes = 0
    last_progress_ts = 0.0

    def emit_progress(path: str, force: bool = False) -> None:
        nonlocal last_progress_ts
        if on_progress is None:
            return
        now = time.monotonic()
        if force or (now - last_progress_ts) >= progress_interval:
            last_progress_ts = now
            on_progress(
                ScanProgress(
                    current_path=path,
                    scanned_count=scanned_count,
                    matches_count=matches_count,
                    total_bytes=total_bytes,
                )
            )

    def flush_batch() -> None:
        if batch and on_batch is not None:
            on_batch(list(batch))
            batch.clear()

    while stack:
        if cancel.is_set():
            flush_batch()
            emit_progress(stack[-1], force=True)
            return scanned_count, matches_count, True

        current_dir = stack.pop()
        at_scan_root = _normalize_path(current_dir) in root_norms
        emit_progress(current_dir)

        try:
            with os.scandir(current_dir) as it:
                for entry in it:
                    if cancel.is_set():
                        flush_batch()
                        emit_progress(current_dir, force=True)
                        return scanned_count, matches_count, True

                    scanned_count += 1
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except (PermissionError, FileNotFoundError, OSError):
                        continue

                    if _is_excluded_by_name_or_path(
                        entry.name,
                        entry.path,
                        is_dir,
                        at_scan_root,
                        excl,
                        custom_dir_set,
                        system_root_norm,
                    ):
                        continue

                    hidden, st = is_hidden_entry(entry, include_dotfiles=include_dotfiles)
                    if st is None:
                        continue

                    if excl.exclude_system and (
                        getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_SYSTEM
                    ):
                        continue

                    if is_dir:
                        stack.append(entry.path)

                    if not hidden:
                        if scanned_count % 250 == 0:
                            emit_progress(current_dir)
                        continue

                    if min_size_bytes > 0 and (is_dir or st.st_size < min_size_bytes):
                        continue

                    if ext_filter and (is_dir or _get_ext(entry.name) not in ext_filter):
                        continue

                    matched = False
                    if mode is ScanMode.ALL:
                        matched = True
                    elif mode is ScanMode.FILES:
                        matched = not is_dir
                    elif mode is ScanMode.FOLDERS:
                        matched = is_dir
                    elif mode is ScanMode.IMAGES:
                        matched = not is_dir and is_image_filename(entry.name)
                    elif mode is ScanMode.IMAGE_FOLDERS:
                        matched = is_dir and (
                            find_first_image_in_folder(
                                entry.path,
                                excl,
                                root_norms,
                                system_root_norm,
                                cancel,
                            )
                            is not None
                        )
                    elif mode is ScanMode.VIDEOS:
                        matched = not is_dir and is_video_filename(entry.name)
                    elif mode is ScanMode.ARCHIVES:
                        matched = not is_dir and is_archive_filename(entry.name)

                    if matched:
                        matches_count += 1
                        if not is_dir:
                            total_bytes += st.st_size
                        batch.append(
                            FoundItem(
                                name=entry.name,
                                is_dir=is_dir,
                                path=entry.path,
                                size_bytes=None if is_dir else st.st_size,
                                modified_ts=st.st_mtime,
                            )
                        )
                        if len(batch) >= batch_size:
                            flush_batch()

                    if scanned_count % 250 == 0:
                        emit_progress(current_dir)
        except (PermissionError, FileNotFoundError, OSError):
            continue

    flush_batch()
    emit_progress("", force=True)
    return scanned_count, matches_count, False
