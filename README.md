<div align="center">

<img src="docs/assets/logo.png" width="104" alt="DeepPeek logo" />

# DeepPeek

**Fast, read-only Windows desktop utility for inspecting hidden files, folders, and media across NTFS drives.**

[![Version](https://img.shields.io/badge/version-v0.5.0-1f6feb?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases/tag/v0.5.0)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078d4?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776ab?style=flat-square)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-All%20Rights%20Reserved-d97706?style=flat-square)](LICENSE)
[![Build](https://img.shields.io/badge/build-Portable%20.exe-555555?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases/tag/v0.5.0)

**English** | [Русский](README.ru.md)

</div>

---

<p align="center">
  <img src="docs/screenshots/main-window.png" alt="DeepPeek v0.3.0 main window with live image preview" width="100%" />
</p>

## Overview

DeepPeek scans selected logical drives or target directories on Windows using `os.scandir` and native `FILE_ATTRIBUTE_HIDDEN` attribute checks. Results stream into a sortable, filterable table in real time while a non-blocking worker thread keeps the UI responsive and supports instant cancellation.

The interface features full bilingual localization (**English** and **Russian**) with automatic Windows UI locale detection on first launch and instant live switching (`RU | EN`) without restarting. It ships both as a standalone UAC-elevated portable `.exe` and clean Python source.

---

## Core Capabilities

| Area | Details |
| :--- | :--- |
| **7 Scan Modes** | All hidden items, files only, folders only, hidden images, hidden folders containing images (stops directory check at first image), hidden videos, and hidden archives |
| **Targets** | Dynamic Windows logical drive list (`GetLogicalDrives`, `GetDriveTypeW`, `GetVolumeInformationW`) with refresh + custom folder picker (`Выбрать папку...`) |
| **Filters** | Live substring filter (`name` / `path`), custom comma-separated extensions (e.g., `.pdf, .docx`), minimum file size (`> 1 MB` .. `> 1 GB` or custom MB), and optional `.*` dot-prefix matching |
| **Early-Pruned Exclusions** | Skips `FILE_ATTRIBUTE_SYSTEM` items, system root folders (`$Recycle.Bin`, `System Volume Information`, `Recovery`, etc.), `%SystemRoot%` / `Windows`, `Program Files*` / `ProgramData` / `AppData`, `Thumbs.db` (enabled by default), and custom folder names (`node_modules`, `.git`, etc.) before `os.scandir` descent |
| **Live Image Preview** | Collapsible right-hand panel powered by `Pillow` and `CTkImage` displaying thumbnails, pixel dimensions (`W × H`), and file sizes in an async worker thread (including first-image preview for hidden folders) |
| **Result Actions** | Column sorting (numeric byte-exact sorting for sizes), reveal in Explorer (`explorer /select`), open with default app (`os.startfile`), native Windows Properties dialog (`ShellExecuteExW`), copy path, export to `.csv` (UTF-8 BOM) / `.txt`, and confirmation-gated `Unhide` (`SetFileAttributesW`) |
| **Bilingual UI (RU / EN)** | Instant live language switching via the top-right `RU \| EN` toggle; updates labels, scan modes, table headers/rows, preview metadata, context menu, status bar, and CSV/TXT exports without restart; auto-detects Windows locale via `GetUserDefaultUILanguage` |
| **Update Checker** | Non-blocking GitHub Releases check (`src/updater.py`, stdlib `urllib.request`) with modal release notes dialog, `Download Update` / `Skip This Version` / `Later` actions, and toggleable startup check |
| **Persistence & Analytics** | Saves language, update preferences, window geometry, active mode, exclusions, and filters to `%LOCALAPPDATA%\DeepPeek\config.json` with safe fallback; reports live scanned count, match count, and combined file size |

<p align="center">
  <img src="docs/screenshots/filters-view.png" alt="DeepPeek v0.3.0 extension, size, and folder exclusion filters" width="100%" />
</p>

---

## Quick Start

### Option A: Portable Executable (Recommended)

1. Download `DeepPeek.exe` from the [v0.3.0 Release](https://github.com/FooZzee/DeepPeek/releases/tag/v0.3.0).
2. Run `DeepPeek.exe` and accept the Windows UAC prompt.

> **Why does `DeepPeek.exe` request Administrator privileges (`requireAdministrator`)?**
> Windows restricts read access to protected directories and volume metadata under standard user tokens. Embedding the `requireAdministrator` manifest allows DeepPeek to inspect protected locations consistently without silent permission gaps, while still handling locked OS locks (`System Volume Information`, `Windows\CSC`) gracefully.

### Option B: Run or Build from Source

Requires **Windows 10/11** and **Python 3.12+**.

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install runtime and test dependencies
pip install -r requirements.txt

# 3. Run the application
python -m src.main

# 4. Run the unit test suite
python -m pytest -v tests
```

To build the single-file portable executable with an embedded UAC manifest:

```powershell
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin `
  --name DeepPeek --icon assets\ico\DeepPeek.ico --paths . `
  --add-data "assets;assets" --add-data "VERSION;." `
  --collect-all customtkinter src\main.py
```

---

## Architecture & Safety Guarantees

- **Zero Telemetry & Minimal Network Footprint:** DeepPeek collects no telemetry or analytics. The only optional network request is checking `api.github.com/repos/FooZzee/DeepPeek/releases/latest` for updates (which fails silently offline and can be disabled via the `Auto-check updates` checkbox).
- **Read-Only Scanning:** `src/scanner.py` performs zero write operations. An explicit iterative stack avoids recursion depth limits, and `follow_symlinks=False` prevents NTFS junction/symlink loops.
- **Explicit User Control for Attribute Changes:** The only filesystem modification in the entire codebase is `unhide_item()` in `src/win_actions.py`, reachable solely via the `Сделать видимым` context menu action after an explicit confirmation dialog. DeepPeek never deletes or moves user files.
- **PyInstaller-Safe Assets:** `src/resources.py` resolves `VERSION` and `assets/ico/DeepPeek.ico` via `sys._MEIPASS` when frozen, and registers an explicit `AppUserModelID` in `src/main.py` for clean taskbar icon grouping.

---

## Project Structure

```text
DeepPeek/
├── assets/ico/DeepPeek.ico    # Multi-resolution application icon (16–256 px)
├── docs/
│   ├── assets/logo.png        # Extracted 256×256 PNG logo
│   └── screenshots/           # UI documentation screenshots
├── src/
│   ├── __init__.py
│   ├── config.py              # %LOCALAPPDATA%\DeepPeek\config.json persistence
│   ├── drives.py              # Windows GetLogicalDrives / GetVolumeInformationW
│   ├── exporter.py            # Localized CSV (UTF-8 BOM) and TXT report exporters
│   ├── i18n.py                # Bilingual RU/EN translation engine & locale detection
│   ├── main.py                # Entry point & AppUserModelID setup
│   ├── resources.py           # PyInstaller _MEIPASS-safe resource resolver
│   ├── scanner.py             # Iterative read-only scanner, exclusions & filters
│   ├── ui.py                  # CustomTkinter dark-mode UI & async preview pane
│   ├── updater.py             # Stdlib GitHub Releases update checker
│   └── win_actions.py         # Explorer, Properties (ShellExecuteExW), Unhide
├── tests/                     # pytest unit test suite
├── CHANGELOG.md
├── LICENSE
├── requirements.txt
└── VERSION
```

---

## License

Copyright (c) 2026 FooZzee ([foozzee.ru](https://foozzee.ru)). **All Rights Reserved.** See [LICENSE](LICENSE) for proprietary licensing terms.
