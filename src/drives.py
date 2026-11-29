"""Windows logical drive detection via ctypes kernel32 APIs."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

from src.i18n import t

DRIVE_UNKNOWN = 0
DRIVE_NO_ROOT_DIR = 1
DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
DRIVE_REMOTE = 4
DRIVE_CDROM = 5
DRIVE_RAMDISK = 6

_DRIVE_TYPE_KEYS: dict[int, str] = {
    DRIVE_REMOVABLE: "drive.removable",
    DRIVE_FIXED: "drive.fixed",
    DRIVE_REMOTE: "drive.remote",
    DRIVE_CDROM: "drive.cdrom",
    DRIVE_RAMDISK: "drive.ramdisk",
}

_DRIVE_TYPE_LABELS: dict[int, str] = {
    DRIVE_REMOVABLE: "Съёмный",
    DRIVE_FIXED: "Локальный",
    DRIVE_REMOTE: "Сетевой",
    DRIVE_CDROM: "Оптический",
    DRIVE_RAMDISK: "RAM-диск",
}


@dataclass(frozen=True, slots=True)
class DriveInfo:
    """Metadata describing an active Windows logical drive."""

    letter: str
    label: str
    drive_type: int
    type_name: str

    @property
    def display_name(self) -> str:
        """Return a concise Russian-friendly label for UI checkboxes."""
        return self.localized_display_name("ru")

    def localized_display_name(self, lang: str = "ru") -> str:
        """Return a localized label for UI checkboxes."""
        if self.label:
            return f"{self.letter} ({self.label})"
        type_key = _DRIVE_TYPE_KEYS.get(self.drive_type, "drive.unknown")
        return f"{self.letter} ({t(type_key, lang)})"


def parse_drive_mask(bitmask: int) -> list[str]:
    """Convert a GetLogicalDrives() 26-bit mask into root paths like 'C:\\'."""
    drives: list[str] = []
    for index in range(26):
        if bitmask & (1 << index):
            drives.append(f"{chr(65 + index)}:\\")
    return drives


def get_drive_type(root_path: str) -> int:
    """Query Windows GetDriveTypeW for a root path."""
    return int(ctypes.windll.kernel32.GetDriveTypeW(root_path))


def get_volume_label(root_path: str) -> str:
    """Safely query the volume label for a drive root, returning '' on error."""
    volume_name_buf = ctypes.create_unicode_buffer(261)
    fs_name_buf = ctypes.create_unicode_buffer(261)
    serial = ctypes.c_uint32(0)
    max_comp_len = ctypes.c_uint32(0)
    fs_flags = ctypes.c_uint32(0)

    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root_path),
            volume_name_buf,
            len(volume_name_buf),
            ctypes.byref(serial),
            ctypes.byref(max_comp_len),
            ctypes.byref(fs_flags),
            fs_name_buf,
            len(fs_name_buf),
        )
        if ok:
            return volume_name_buf.value.strip()
    except OSError:
        return ""
    return ""


def list_active_drives(include_optical: bool = False) -> list[DriveInfo]:
    """Enumerate active logical drives on Windows."""
    bitmask = int(ctypes.windll.kernel32.GetLogicalDrives())
    result: list[DriveInfo] = []

    for root in parse_drive_mask(bitmask):
        dtype = get_drive_type(root)
        if dtype in (DRIVE_UNKNOWN, DRIVE_NO_ROOT_DIR):
            continue
        if dtype == DRIVE_CDROM and not include_optical:
            continue
        label = get_volume_label(root)
        type_name = _DRIVE_TYPE_LABELS.get(dtype, "Диск")
        result.append(
            DriveInfo(
                letter=root,
                label=label,
                drive_type=dtype,
                type_name=type_name,
            )
        )
    return result
