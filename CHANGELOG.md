# Changelog

All notable changes to DeepPeek are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.0] - 2026-11-30

### Added
- Non-blocking GitHub Releases update checker (`src/updater.py`) using Python stdlib (`urllib.request`, `json`, `re`, `dataclasses`) querying `api.github.com/repos/FooZzee/DeepPeek/releases/latest`.
- Semantic version comparison (`parse_version`, `is_newer_version`) and structured `UpdateInfo` / `UpdateCheckResult` handling with silent startup failure when offline or timed out.
- Bilingual `UpdateDialog` (`CTkToplevel`) displaying current vs. latest version, scrollable release notes, and `Download Update` / `Skip This Version` / `Later` actions.
- `Auto-check updates` toggle and `Check Updates` manual trigger in the bottom bar, persisted via `check_updates_on_startup` and `skipped_update_version` in `%LOCALAPPDATA%\DeepPeek\config.json`.

## [0.4.0] - 2026-11-29

### Added
- Bilingual localization engine (`src/i18n.py`) supporting Russian (`ru`) and English (`en`) with 100% key and placeholder parity.
- Automatic Windows UI locale detection on first launch via `GetUserDefaultUILanguage` (Russian/CIS -> `ru`, otherwise `en`) with `locale.getlocale()` fallback.
- Top-right `RU | EN` language switcher (`CTkSegmentedButton`) updating all labels, buttons, placeholders, scan mode dropdown, size presets, table headings/rows, preview metadata, context menu, dialogs, and status bar live without restarting.
- Persistent `language` preference in `%LOCALAPPDATA%\DeepPeek\config.json` and localized CSV/TXT exports and drive type labels.

## [0.3.0] - 2026-11-29

### Added
- Custom folder scan target (`Выбрать папку...` / `Сбросить папку`) alongside logical drive checkboxes.
- Two new scan modes: `Скрытые видео` (`.mp4`, `.mkv`, `.avi`, `.mov`, `.wmv`, `.webm`, `.flv`, `.m4v`) and `Скрытые архивы` (`.zip`, `.rar`, `.7z`, `.tar`, `.gz`, `.iso`).
- Custom extension filter (`Расширения`, comma-separated, case-insensitive) and minimum file size filter (`Мин. размер (МБ)` presets or arbitrary numeric MB input).
- Custom folder exclusion input (`Свои исключения (папки)`) with early directory pruning prior to `os.scandir`.
- Total combined file size counter (`Всего: ...`) in the status bar and `.txt` export summary.
- Collapsible right-hand live image preview panel (`Pillow` / `CTkImage`) displaying thumbnail, pixel resolution (`W × H`), and file size in a non-blocking worker thread (including first-image discovery for hidden folders).
- Persistent JSON configuration stored in `%LOCALAPPDATA%\DeepPeek\config.json` with safe fallback to defaults on missing or malformed files.
- Extended Windows context menu: `Открыть файл` (`os.startfile`), `Свойства` (native `ShellExecuteExW` Properties dialog), and confirmation-gated `Сделать видимым` (`SetFileAttributesW` removing `FILE_ATTRIBUTE_HIDDEN`).

## [0.2.0] - 2026-11-29

### Added
- `ExclusionConfig` with early pruning for `FILE_ATTRIBUTE_SYSTEM` items, standard system root folders (`$Recycle.Bin`, `System Volume Information`, `Recovery`, `Config.Msi`, `$WinREAgent`, `MSOCache`, `Boot`, `EFI`), OS directories (`Windows`, `Windows.old`, `PerfLogs`, `%SystemRoot%`), and software directories (`Program Files`, `Program Files (x86)`, `ProgramData`, `WindowsApps`, `AppData`).
- Default `Thumbs.db` exclusion toggle (`exclude_thumbs_db=True`).
- Two image-focused scan modes: `Скрытые изображения` and `Скрытые папки с изображениями`.
- Compact `CTkOptionMenu` mode selector and synchronized exclusion master toggle in UI.

## [0.1.0] - 2026-11-29

### Added
- Initial MVP release of DeepPeek for Windows 10/11.
- Windows logical drive enumeration via `ctypes.windll.kernel32` (`GetLogicalDrives`, `GetDriveTypeW`, `GetVolumeInformationW`).
- Iterative `os.scandir` worker thread detecting `FILE_ATTRIBUTE_HIDDEN` (and optional dot-prefixed entries) with `PermissionError` resilience and instant cancellation.
- Dark-mode Russian GUI (`CustomTkinter` + `ttk.Treeview`) with live filtering, column sorting (including numeric size sorting), Explorer reveal (`explorer /select`), path copy, `.csv` (UTF-8 BOM) / `.txt` export, and PyInstaller `--uac-admin` portable build.
