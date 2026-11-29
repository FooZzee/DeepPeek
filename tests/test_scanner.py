"""Unit tests for DeepPeek hidden file scanner."""

from __future__ import annotations

import ctypes
import os
import threading
from pathlib import Path

from src.scanner import (
    ExclusionConfig,
    FoundItem,
    ScanMode,
    ScanProgress,
    find_first_image_in_folder,
    parse_csv_tokens,
    parse_min_size_bytes,
    scan_drives,
)

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4


def _set_attrs(path: Path, attrs: int) -> None:
    """Apply Windows file attributes to a file or directory."""
    ok = ctypes.windll.kernel32.SetFileAttributesW(str(path), attrs)
    assert ok != 0, f"SetFileAttributesW failed for {path}"


def test_detects_hidden_files_and_folders(tmp_path: Path) -> None:
    visible_file = tmp_path / "visible.txt"
    visible_file.write_text("ok", encoding="utf-8")

    hidden_file = tmp_path / "secret.txt"
    hidden_file.write_text("hidden", encoding="utf-8")
    _set_attrs(hidden_file, FILE_ATTRIBUTE_HIDDEN)

    hidden_dir = tmp_path / "hidden_dir"
    hidden_dir.mkdir()
    _set_attrs(hidden_dir, FILE_ATTRIBUTE_HIDDEN)

    nested_hidden = hidden_dir / "nested.log"
    nested_hidden.write_text("nested", encoding="utf-8")
    _set_attrs(nested_hidden, FILE_ATTRIBUTE_HIDDEN)

    dot_file = tmp_path / ".env"
    dot_file.write_text("KEY=1", encoding="utf-8")

    found: list[FoundItem] = []
    scanned, matches, cancelled = scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        include_dotfiles=False,
        on_batch=found.extend,
    )

    assert not cancelled
    assert scanned >= 5
    assert matches == 3
    found_paths = {Path(item.path) for item in found}
    assert found_paths == {hidden_file, hidden_dir, nested_hidden}


def test_mode_filtering_files_only_and_folders_only(tmp_path: Path) -> None:
    hidden_file = tmp_path / "hfile.dat"
    hidden_file.write_bytes(b"1234")
    _set_attrs(hidden_file, FILE_ATTRIBUTE_HIDDEN)

    hidden_dir = tmp_path / "hdir"
    hidden_dir.mkdir()
    _set_attrs(hidden_dir, FILE_ATTRIBUTE_HIDDEN)

    files_found: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.FILES, on_batch=files_found.extend)
    assert [Path(i.path) for i in files_found] == [hidden_file]
    assert files_found[0].size_bytes == 4
    assert files_found[0].is_dir is False

    dirs_found: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.FOLDERS, on_batch=dirs_found.extend)
    assert [Path(i.path) for i in dirs_found] == [hidden_dir]
    assert dirs_found[0].size_bytes is None
    assert dirs_found[0].is_dir is True


def test_include_dotfiles_option(tmp_path: Path) -> None:
    dot_file = tmp_path / ".gitignore"
    dot_file.write_text("*.pyc", encoding="utf-8")

    found: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        include_dotfiles=True,
        on_batch=found.extend,
    )
    assert [Path(i.path) for i in found] == [dot_file]


def test_gracefully_skips_permission_error(tmp_path: Path, monkeypatch) -> None:
    blocked_dir = tmp_path / "System Volume Information"
    blocked_dir.mkdir()

    ok_dir = tmp_path / "accessible"
    ok_dir.mkdir()
    hidden_file = ok_dir / "found.txt"
    hidden_file.write_text("hi", encoding="utf-8")
    _set_attrs(hidden_file, FILE_ATTRIBUTE_HIDDEN)

    real_scandir = os.scandir

    def fake_scandir(path: str):
        if Path(path) == blocked_dir:
            raise PermissionError("Access is denied")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", fake_scandir)

    found: list[FoundItem] = []
    _scanned, matches, cancelled = scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        on_batch=found.extend,
    )

    assert not cancelled
    assert matches == 1
    assert Path(found[0].path) == hidden_file


def test_stop_event_cancels_scan(tmp_path: Path) -> None:
    for i in range(10):
        f = tmp_path / f"h_{i}.txt"
        f.write_text("x", encoding="utf-8")
        _set_attrs(f, FILE_ATTRIBUTE_HIDDEN)

    stop_event = threading.Event()
    stop_event.set()

    found: list[FoundItem] = []
    scanned, matches, cancelled = scan_drives(
        [str(tmp_path)],
        stop_event=stop_event,
        on_batch=found.extend,
    )

    assert cancelled is True
    assert scanned == 0
    assert matches == 0
    assert found == []


def test_excludes_system_attribute_items(tmp_path: Path) -> None:
    sys_hidden_file = tmp_path / "pagefile.sys"
    sys_hidden_file.write_text("sys", encoding="utf-8")
    _set_attrs(sys_hidden_file, FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)

    sys_hidden_dir = tmp_path / "SysFolder"
    sys_hidden_dir.mkdir()
    _set_attrs(sys_hidden_dir, FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    nested = sys_hidden_dir / "inner.txt"
    nested.write_text("inner", encoding="utf-8")
    _set_attrs(nested, FILE_ATTRIBUTE_HIDDEN)

    normal_hidden = tmp_path / "user_secret.txt"
    normal_hidden.write_text("user", encoding="utf-8")
    _set_attrs(normal_hidden, FILE_ATTRIBUTE_HIDDEN)

    found: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        exclusions=ExclusionConfig(exclude_system=True),
        on_batch=found.extend,
    )
    assert [Path(i.path) for i in found] == [normal_hidden]


def test_prunes_windows_and_program_directories(tmp_path: Path) -> None:
    pruned_dirs = [
        tmp_path / "Windows",
        tmp_path / "Program Files",
        tmp_path / "Program Files (x86)",
        tmp_path / "ProgramData",
        tmp_path / "Users" / "Alice" / "AppData",
    ]
    pruned_files: list[Path] = []
    for d in pruned_dirs:
        d.mkdir(parents=True)
        _set_attrs(d, FILE_ATTRIBUTE_HIDDEN)
        f = d / "inside.txt"
        f.write_text("x", encoding="utf-8")
        _set_attrs(f, FILE_ATTRIBUTE_HIDDEN)
        pruned_files.append(f)

    keep_file = tmp_path / "Users" / "Alice" / "notes.txt"
    keep_file.write_text("keep", encoding="utf-8")
    _set_attrs(keep_file, FILE_ATTRIBUTE_HIDDEN)

    found_filtered: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        exclusions=ExclusionConfig(
            exclude_system=True,
            exclude_windows=True,
            exclude_programs=True,
        ),
        on_batch=found_filtered.extend,
    )
    assert [Path(i.path) for i in found_filtered] == [keep_file]

    found_all: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        exclusions=ExclusionConfig(
            exclude_system=False,
            exclude_windows=False,
            exclude_programs=False,
        ),
        on_batch=found_all.extend,
    )
    found_paths = {Path(i.path) for i in found_all}
    assert keep_file in found_paths
    for f in pruned_files:
        assert f in found_paths


def test_excludes_thumbs_db_by_default(tmp_path: Path) -> None:
    thumbs = tmp_path / "Thumbs.db"
    thumbs.write_bytes(b"thumb")
    _set_attrs(thumbs, FILE_ATTRIBUTE_HIDDEN)

    other = tmp_path / "photo.jpg"
    other.write_bytes(b"jpg")
    _set_attrs(other, FILE_ATTRIBUTE_HIDDEN)

    found_default: list[FoundItem] = []
    scan_drives([str(tmp_path)], on_batch=found_default.extend)
    assert [Path(i.path) for i in found_default] == [other]

    found_with_thumbs: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        exclusions=ExclusionConfig(exclude_thumbs_db=False),
        on_batch=found_with_thumbs.extend,
    )
    assert {Path(i.path) for i in found_with_thumbs} == {thumbs, other}


def test_scan_hidden_images_and_image_folders(tmp_path: Path) -> None:
    img_hidden = tmp_path / "pic.PNG"
    img_hidden.write_bytes(b"png")
    _set_attrs(img_hidden, FILE_ATTRIBUTE_HIDDEN)

    txt_hidden = tmp_path / "readme.txt"
    txt_hidden.write_text("txt", encoding="utf-8")
    _set_attrs(txt_hidden, FILE_ATTRIBUTE_HIDDEN)

    dir_with_img = tmp_path / "Album"
    dir_with_img.mkdir()
    _set_attrs(dir_with_img, FILE_ATTRIBUTE_HIDDEN)
    cover = dir_with_img / "cover.webp"
    cover.write_bytes(b"webp")

    dir_without_img = tmp_path / "Logs"
    dir_without_img.mkdir()
    _set_attrs(dir_without_img, FILE_ATTRIBUTE_HIDDEN)
    (dir_without_img / "app.log").write_text("log", encoding="utf-8")

    images_found: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.IMAGES, on_batch=images_found.extend)
    assert [Path(i.path) for i in images_found] == [img_hidden]

    folders_found: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.IMAGE_FOLDERS, on_batch=folders_found.extend)
    assert [Path(i.path) for i in folders_found] == [dir_with_img]
    assert Path(find_first_image_in_folder(str(dir_with_img)) or "") == cover
    assert find_first_image_in_folder(str(dir_without_img)) is None


def test_scan_hidden_videos_and_archives(tmp_path: Path) -> None:
    vid = tmp_path / "clip.MKV"
    vid.write_bytes(b"video")
    _set_attrs(vid, FILE_ATTRIBUTE_HIDDEN)

    arc = tmp_path / "backup.7z"
    arc.write_bytes(b"archive")
    _set_attrs(arc, FILE_ATTRIBUTE_HIDDEN)

    doc = tmp_path / "doc.pdf"
    doc.write_bytes(b"pdf")
    _set_attrs(doc, FILE_ATTRIBUTE_HIDDEN)

    videos: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.VIDEOS, on_batch=videos.extend)
    assert [Path(i.path) for i in videos] == [vid]

    archives: list[FoundItem] = []
    scan_drives([str(tmp_path)], mode=ScanMode.ARCHIVES, on_batch=archives.extend)
    assert [Path(i.path) for i in archives] == [arc]


def test_custom_extensions_min_size_and_custom_folder_exclusions(tmp_path: Path) -> None:
    node_modules = tmp_path / "project" / "node_modules"
    node_modules.mkdir(parents=True)
    _set_attrs(node_modules, FILE_ATTRIBUTE_HIDDEN)
    ignored_pdf = node_modules / "ignored.pdf"
    ignored_pdf.write_bytes(b"x" * 2048)
    _set_attrs(ignored_pdf, FILE_ATTRIBUTE_HIDDEN)

    small_pdf = tmp_path / "small.pdf"
    small_pdf.write_bytes(b"x" * 100)
    _set_attrs(small_pdf, FILE_ATTRIBUTE_HIDDEN)

    big_pdf = tmp_path / "BIG.PDF"
    big_pdf.write_bytes(b"x" * 2048)
    _set_attrs(big_pdf, FILE_ATTRIBUTE_HIDDEN)

    big_txt = tmp_path / "big.txt"
    big_txt.write_bytes(b"x" * 4096)
    _set_attrs(big_txt, FILE_ATTRIBUTE_HIDDEN)

    progress_updates: list[ScanProgress] = []
    found: list[FoundItem] = []
    scan_drives(
        [str(tmp_path)],
        mode=ScanMode.ALL,
        exclusions=ExclusionConfig(
            custom_excluded_folders=parse_csv_tokens("node_modules, .git"),
        ),
        custom_extensions=parse_csv_tokens("pdf, .docx", as_extensions=True),
        min_size_bytes=1024,
        on_batch=found.extend,
        on_progress=progress_updates.append,
    )

    assert [Path(i.path) for i in found] == [big_pdf]
    assert progress_updates[-1].total_bytes == 2048


def test_parse_min_size_bytes_helpers() -> None:
    assert parse_min_size_bytes("Любой") == 0
    assert parse_min_size_bytes("Any") == 0
    assert parse_min_size_bytes("> 1 МБ") == 1024 * 1024
    assert parse_min_size_bytes("> 1 MB") == 1024 * 1024
    assert parse_min_size_bytes("> 10 МБ") == 10 * 1024 * 1024
    assert parse_min_size_bytes("> 1 ГБ") == 1024 * 1024 * 1024
    assert parse_min_size_bytes("> 1 GB") == 1024 * 1024 * 1024
    assert parse_min_size_bytes("25") == 25 * 1024 * 1024
    assert parse_min_size_bytes("invalid") == 0
