"""Windows shell and attribute actions on user-selected items."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import subprocess

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_NORMAL = 0x80
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF

SEE_MASK_INVOKEIDLIST = 0x0000000C
SW_SHOW = 5

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class _SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", wintypes.LPVOID),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def open_in_explorer(path: str) -> None:
    """Open Windows Explorer and highlight the target file or folder."""
    norm_path = os.path.normpath(path)
    subprocess.Popen(["explorer", f"/select,{norm_path}"])


def open_file(path: str) -> None:
    """Open the file or folder with its default Windows association."""
    os.startfile(os.path.normpath(path))


def show_file_properties(path: str) -> bool:
    """Display the native Windows Properties dialog for the given path."""
    norm_path = os.path.normpath(path)
    sei = _SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(_SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_INVOKEIDLIST
    sei.lpVerb = "properties"
    sei.lpFile = norm_path
    sei.nShow = SW_SHOW
    return bool(_shell32.ShellExecuteExW(ctypes.byref(sei)))


def unhide_item(path: str) -> None:
    """Remove FILE_ATTRIBUTE_HIDDEN from the target file or directory.

    Raises OSError / PermissionError if attributes cannot be read or modified.
    """
    norm_path = os.path.normpath(path)
    attrs = int(_kernel32.GetFileAttributesW(norm_path))
    if attrs == INVALID_FILE_ATTRIBUTES:
        err = ctypes.get_last_error()
        raise ctypes.WinError(err)

    new_attrs = attrs & ~FILE_ATTRIBUTE_HIDDEN
    if new_attrs == 0:
        new_attrs = FILE_ATTRIBUTE_NORMAL

    ok = _kernel32.SetFileAttributesW(norm_path, new_attrs)
    if not ok:
        err = ctypes.get_last_error()
        raise ctypes.WinError(err)
