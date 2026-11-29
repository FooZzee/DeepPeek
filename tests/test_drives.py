"""Unit tests for Windows drive bitmask parsing and enumeration."""

from __future__ import annotations

from src.drives import DRIVE_CDROM, DRIVE_FIXED, list_active_drives, parse_drive_mask


def test_parse_drive_mask() -> None:
    # C: (bit 2 -> 4), D: (bit 3 -> 8), F: (bit 5 -> 32) => 44
    assert parse_drive_mask(44) == ["C:\\", "D:\\", "F:\\"]
    assert parse_drive_mask(0) == []


def test_list_active_drives_filters_optical(monkeypatch) -> None:
    monkeypatch.setattr("src.drives.ctypes.windll.kernel32.GetLogicalDrives", lambda: 12)  # C:, D:
    monkeypatch.setattr(
        "src.drives.get_drive_type",
        lambda root: DRIVE_FIXED if root == "C:\\" else DRIVE_CDROM,
    )
    monkeypatch.setattr("src.drives.get_volume_label", lambda root: "System" if root == "C:\\" else "")

    drives = list_active_drives(include_optical=False)
    assert len(drives) == 1
    assert drives[0].letter == "C:\\"
    assert drives[0].display_name == "C:\\ (System)"

    drives_with_cd = list_active_drives(include_optical=True)
    assert len(drives_with_cd) == 2
