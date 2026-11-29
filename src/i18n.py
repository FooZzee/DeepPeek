"""Bilingual localization (Russian / English) and Windows locale detection."""

from __future__ import annotations

import ctypes
import locale
import sys

SUPPORTED_LANGUAGES: tuple[str, ...] = ("ru", "en")

# Primary Windows LANGID codes for Russian and CIS locales that default to Russian UI.
_CIS_PRIMARY_LANG_IDS: frozenset[int] = frozenset(
    {
        0x19,  # Russian (ru)
        0x22,  # Ukrainian (uk)
        0x23,  # Belarusian (be)
        0x28,  # Tajik (tg)
        0x2B,  # Armenian (hy)
        0x2C,  # Azerbaijani (az)
        0x37,  # Georgian (ka)
        0x3F,  # Kazakh (kk)
        0x40,  # Kyrgyz (ky)
        0x42,  # Turkmen (tk)
        0x43,  # Uzbek (uz)
    }
)

_CIS_LOCALE_PREFIXES: tuple[str, ...] = (
    "ru",
    "uk",
    "be",
    "kk",
    "uz",
    "ky",
    "tg",
    "tk",
    "az",
    "hy",
    "ka",
)

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        # Scan modes
        "mode.all": "Скрытые файлы и папки",
        "mode.files": "Только скрытые файлы",
        "mode.folders": "Только скрытые папки",
        "mode.images": "Скрытые изображения",
        "mode.image_folders": "Скрытые папки с изображениями",
        "mode.videos": "Скрытые видео",
        "mode.archives": "Скрытые архивы",
        # Top controls
        "label.mode": "Режим:",
        "check.dotfiles": "Учитывать имена с точкой (.*)",
        "btn.start": "Начать поиск",
        "btn.stop": "Стоп",
        "btn.export": "Экспорт...",
        "btn.preview": "Предпросмотр",
        # Source & drives
        "label.source": "Источник:",
        "check.all_drives": "Выбрать все диски",
        "btn.refresh_drives": "Обновить диски",
        "btn.pick_folder": "Выбрать папку...",
        "btn.clear_folder": "Сбросить папку",
        "label.selected_folder": "Папка: {path}",
        "drive.removable": "Съёмный",
        "drive.fixed": "Локальный",
        "drive.remote": "Сетевой",
        "drive.cdrom": "Оптический",
        "drive.ramdisk": "RAM-диск",
        "drive.unknown": "Диск",
        # Exclusions
        "label.exclusions": "Исключения:",
        "check.excl_all": "Исключить всё (Системные + Windows + Программы)",
        "check.excl_system": "Системные файлы",
        "check.excl_windows": "Файлы Windows",
        "check.excl_programs": "Файлы программ",
        "check.excl_thumbs": "Исключить Thumbs.db",
        # Advanced filters
        "label.custom_excl": "Свои исключения (папки):",
        "placeholder.custom_excl": "SteamLibrary, node_modules, .git",
        "label.extensions": "Расширения:",
        "placeholder.extensions": ".pdf, .docx, .exe",
        "label.min_size": "Мин. размер (МБ):",
        "size_preset.any": "Любой",
        "size_preset.1mb": "> 1 МБ",
        "size_preset.10mb": "> 10 МБ",
        "size_preset.100mb": "> 100 МБ",
        "size_preset.1gb": "> 1 ГБ",
        # Filter bar
        "placeholder.filter": "Фильтр по имени или пути...",
        # Table
        "col.name": "Имя",
        "col.kind": "Тип",
        "col.path": "Полный путь",
        "col.size": "Размер",
        "col.modified": "Дата изменения",
        "kind.file": "Файл",
        "kind.folder": "Папка",
        # Size units
        "unit.b": "Б",
        "unit.kb": "КБ",
        "unit.mb": "МБ",
        "unit.gb": "ГБ",
        "unit.tb": "ТБ",
        # Preview panel
        "preview.title": "Предпросмотр",
        "preview.empty_prompt": "Выберите изображение\nили папку с изображениями",
        "preview.non_image": "Предпросмотр доступен\nтолько для изображений",
        "preview.loading": "Загрузка предпросмотра...",
        "preview.folder_empty": "Изображения в папке не найдены",
        "preview.load_error": "Не удалось загрузить миниатюру",
        "preview.meta_basic": "Имя: {name}\nРазмер: {size}",
        "preview.meta_loading": "Имя: {name}",
        "preview.meta_image": "{prefix}Имя: {name}\nРазрешение: {width} × {height}\nРазмер: {size}",
        "preview.from_folder_prefix": "Первое фото в папке:\n",
        # Context menu
        "ctx.open_explorer": "Открыть в Проводнике",
        "ctx.open_file": "Открыть файл",
        "ctx.properties": "Свойства",
        "ctx.copy_path": "Копировать путь",
        "ctx.unhide": "Сделать видимым",
        # Dialogs
        "dlg.no_drives_title": "Диски не выбраны",
        "dlg.no_drives_msg": "Выберите хотя бы один диск или папку для поиска.",
        "dlg.pick_folder_title": "Выберите папку для сканирования",
        "dlg.no_export_title": "Нет данных",
        "dlg.no_export_msg": "Нет отображаемых результатов для экспорта.",
        "dlg.export_title": "Экспорт результатов",
        "dlg.export_csv_filter": "CSV (разделитель ;)",
        "dlg.export_txt_filter": "Текстовый файл",
        "dlg.export_error_title": "Ошибка экспорта",
        "dlg.export_error_msg": "Не удалось сохранить файл:\n{error}",
        "dlg.error_title": "Ошибка",
        "dlg.explorer_error_msg": "Не удалось открыть Проводник:\n{error}",
        "dlg.open_error_title": "Ошибка открытия",
        "dlg.open_error_msg": "Не удалось открыть объект:\n{error}",
        "dlg.props_error_msg": "Не удалось открыть окно свойств Windows.",
        "dlg.confirm_title": "Подтверждение",
        "dlg.unhide_confirm_msg": "Снять атрибут «Скрытый» с выбранного объекта?\n\n{path}",
        "dlg.access_error_title": "Ошибка доступа",
        "dlg.unhide_error_msg": "Не удалось снять атрибут «Скрытый»:\n{error}",
        # Status bar
        "status.ready": "Готово к сканированию",
        "status.starting": "Запуск сканирования...",
        "status.scanning": "Сканирование: {path}",
        "status.stopping": "Остановка сканирования...",
        "status.stopped": "Сканирование остановлено",
        "status.done": "Сканирование завершено",
        "status.copied": "Путь скопирован: {path}",
        "status.exported": "Экспортировано: {path}",
        "status.unhidden": "Атрибут «Скрытый» снят: {name}",
        "counts.summary": "Проверено: {scanned}  |  Найдено: {matches}  |  Всего: {total}",
        # Export
        "export.csv_name": "Имя",
        "export.csv_kind": "Тип",
        "export.csv_path": "Полный путь",
        "export.csv_bytes": "Размер (байт)",
        "export.csv_size": "Размер",
        "export.csv_modified": "Дата изменения",
        "export.txt_header": "DeepPeek — Отчёт о скрытых объектах (всего: {count}, размер: {total})",
        # Updates
        "btn.check_updates": "Проверить обновления",
        "check.auto_updates": "Автопроверка обновлений",
        "update.dialog_title": "Доступно обновление",
        "update.header": "Доступна новая версия DeepPeek",
        "update.version_arrow": "Текущая: v{current}  →  Новая: {latest}",
        "update.no_notes": "Описание изменений отсутствует.",
        "update.btn_download": "Скачать обновление",
        "update.btn_skip": "Пропустить версию",
        "update.btn_later": "Позже",
        "update.checking_status": "Проверка обновлений...",
        "update.up_to_date_title": "Обновления",
        "update.up_to_date_msg": "У вас установлена последняя версия (v{version}).",
        "update.error_title": "Ошибка проверки обновлений",
        "update.error_msg": "Не удалось проверить обновления. Проверьте подключение к интернету.\n\n{error}",
    },
    "en": {
        # Scan modes
        "mode.all": "Hidden files and folders",
        "mode.files": "Hidden files only",
        "mode.folders": "Hidden folders only",
        "mode.images": "Hidden images",
        "mode.image_folders": "Hidden image folders",
        "mode.videos": "Hidden videos",
        "mode.archives": "Hidden archives",
        # Top controls
        "label.mode": "Mode:",
        "check.dotfiles": "Include dot-prefixed (.*)",
        "btn.start": "Start Scan",
        "btn.stop": "Stop",
        "btn.export": "Export...",
        "btn.preview": "Preview",
        # Source & drives
        "label.source": "Source:",
        "check.all_drives": "Select all drives",
        "btn.refresh_drives": "Refresh drives",
        "btn.pick_folder": "Select folder...",
        "btn.clear_folder": "Clear folder",
        "label.selected_folder": "Folder: {path}",
        "drive.removable": "Removable",
        "drive.fixed": "Local",
        "drive.remote": "Network",
        "drive.cdrom": "Optical",
        "drive.ramdisk": "RAM Disk",
        "drive.unknown": "Drive",
        # Exclusions
        "label.exclusions": "Exclusions:",
        "check.excl_all": "Exclude all (System + Windows + Programs)",
        "check.excl_system": "System files",
        "check.excl_windows": "Windows files",
        "check.excl_programs": "Program files",
        "check.excl_thumbs": "Exclude Thumbs.db",
        # Advanced filters
        "label.custom_excl": "Custom exclusions (folders):",
        "placeholder.custom_excl": "SteamLibrary, node_modules, .git",
        "label.extensions": "Extensions:",
        "placeholder.extensions": ".pdf, .docx, .exe",
        "label.min_size": "Min size (MB):",
        "size_preset.any": "Any",
        "size_preset.1mb": "> 1 MB",
        "size_preset.10mb": "> 10 MB",
        "size_preset.100mb": "> 100 MB",
        "size_preset.1gb": "> 1 GB",
        # Filter bar
        "placeholder.filter": "Filter by name or path...",
        # Table
        "col.name": "Name",
        "col.kind": "Type",
        "col.path": "Full Path",
        "col.size": "Size",
        "col.modified": "Date Modified",
        "kind.file": "File",
        "kind.folder": "Folder",
        # Size units
        "unit.b": "B",
        "unit.kb": "KB",
        "unit.mb": "MB",
        "unit.gb": "GB",
        "unit.tb": "TB",
        # Preview panel
        "preview.title": "Preview",
        "preview.empty_prompt": "Select an image\nor a folder with images",
        "preview.non_image": "Preview is available\nfor image files only",
        "preview.loading": "Loading preview...",
        "preview.folder_empty": "No images found in folder",
        "preview.load_error": "Unable to load thumbnail",
        "preview.meta_basic": "Name: {name}\nSize: {size}",
        "preview.meta_loading": "Name: {name}",
        "preview.meta_image": "{prefix}Name: {name}\nResolution: {width} × {height}\nSize: {size}",
        "preview.from_folder_prefix": "First image in folder:\n",
        # Context menu
        "ctx.open_explorer": "Open in Explorer",
        "ctx.open_file": "Open file",
        "ctx.properties": "Properties",
        "ctx.copy_path": "Copy path",
        "ctx.unhide": "Make visible",
        # Dialogs
        "dlg.no_drives_title": "No drives selected",
        "dlg.no_drives_msg": "Select at least one drive or folder to scan.",
        "dlg.pick_folder_title": "Select folder to scan",
        "dlg.no_export_title": "No data",
        "dlg.no_export_msg": "No visible results to export.",
        "dlg.export_title": "Export results",
        "dlg.export_csv_filter": "CSV (semicolon-delimited)",
        "dlg.export_txt_filter": "Text file",
        "dlg.export_error_title": "Export error",
        "dlg.export_error_msg": "Could not save file:\n{error}",
        "dlg.error_title": "Error",
        "dlg.explorer_error_msg": "Could not open Explorer:\n{error}",
        "dlg.open_error_title": "Open error",
        "dlg.open_error_msg": "Could not open item:\n{error}",
        "dlg.props_error_msg": "Could not open Windows Properties dialog.",
        "dlg.confirm_title": "Confirmation",
        "dlg.unhide_confirm_msg": "Remove the Hidden attribute from the selected item?\n\n{path}",
        "dlg.access_error_title": "Access error",
        "dlg.unhide_error_msg": "Could not remove Hidden attribute:\n{error}",
        # Status bar
        "status.ready": "Ready to scan",
        "status.starting": "Starting scan...",
        "status.scanning": "Scanning: {path}",
        "status.stopping": "Stopping scan...",
        "status.stopped": "Scan stopped",
        "status.done": "Scan complete",
        "status.copied": "Path copied: {path}",
        "status.exported": "Exported: {path}",
        "status.unhidden": "Hidden attribute removed: {name}",
        "counts.summary": "Scanned: {scanned}  |  Found: {matches}  |  Total: {total}",
        # Export
        "export.csv_name": "Name",
        "export.csv_kind": "Type",
        "export.csv_path": "Full Path",
        "export.csv_bytes": "Size (bytes)",
        "export.csv_size": "Size",
        "export.csv_modified": "Date Modified",
        "export.txt_header": "DeepPeek — Hidden Items Report (total: {count}, size: {total})",
        # Updates
        "btn.check_updates": "Check Updates",
        "check.auto_updates": "Auto-check updates",
        "update.dialog_title": "Update Available",
        "update.header": "A new version of DeepPeek is available",
        "update.version_arrow": "Current: v{current}  →  Latest: {latest}",
        "update.no_notes": "No release notes provided.",
        "update.btn_download": "Download Update",
        "update.btn_skip": "Skip This Version",
        "update.btn_later": "Later",
        "update.checking_status": "Checking for updates...",
        "update.up_to_date_title": "Updates",
        "update.up_to_date_msg": "You are running the latest version (v{version}).",
        "update.error_title": "Update Check Failed",
        "update.error_msg": "Could not check for updates. Please verify your internet connection.\n\n{error}",
    },
}


def get_supported_languages() -> tuple[str, ...]:
    """Return tuple of supported UI language codes."""
    return SUPPORTED_LANGUAGES


def normalize_language(lang: str | None) -> str:
    """Normalize language code to 'ru' or 'en', defaulting to 'en' if unknown."""
    if isinstance(lang, str):
        code = lang.strip().lower()
        if code in SUPPORTED_LANGUAGES:
            return code
    return "en"


def detect_system_language() -> str:
    """Detect Windows UI locale and return 'ru' for Russian/CIS or 'en' otherwise."""
    if sys.platform == "win32":
        try:
            lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            primary_id = lang_id & 0x3FF
            if primary_id in _CIS_PRIMARY_LANG_IDS:
                return "ru"
            if lang_id != 0:
                return "en"
        except (AttributeError, OSError):
            pass

    try:
        loc_name, _ = locale.getlocale()
    except (ValueError, TypeError):
        loc_name = None

    if loc_name:
        lowered = loc_name.lower()
        if lowered.startswith(_CIS_LOCALE_PREFIXES) or "russian" in lowered:
            return "ru"
    return "en"


def t(key: str, lang: str = "ru", **kwargs: object) -> str:
    """Translate a key into the requested language, formatting any placeholders."""
    table = _TRANSLATIONS.get(lang) or _TRANSLATIONS["en"]
    template = table.get(key)
    if template is None:
        template = _TRANSLATIONS["en"].get(key, key)
    if kwargs:
        return template.format(**kwargs)
    return template
