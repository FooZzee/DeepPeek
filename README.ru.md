<div align="center">

<img src="docs/assets/logo.png" width="104" alt="Логотип DeepPeek" />

# DeepPeek

**Быстрая read-only утилита для Windows для поиска скрытых файлов, папок и медиа на локальных и съёмных дисках.**

[![Версия](https://img.shields.io/badge/version-v0.5.0-1f6feb?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases/tag/v0.5.0)
[![Платформа](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078d4?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776ab?style=flat-square)](https://www.python.org/)
[![Лицензия](https://img.shields.io/badge/license-All%20Rights%20Reserved-d97706?style=flat-square)](LICENSE)
[![Сборка](https://img.shields.io/badge/build-Portable%20.exe-555555?style=flat-square)](https://github.com/FooZzee/DeepPeek/releases/tag/v0.5.0)

[English](README.md) | **Русский**

</div>

---

<p align="center">
  <img src="docs/screenshots/main-window.png" alt="Главное окно DeepPeek v0.3.0 с панелью предпросмотра" width="100%" />
</p>

## Обзор

DeepPeek сканирует выбранные логические диски или отдельную папку в Windows через `os.scandir` с проверкой нативного атрибута `FILE_ATTRIBUTE_HIDDEN`. Найденные объекты в реальном времени поступают в сортируемую таблицу, а фоновый поток позволяет мгновенно остановить поиск без зависания интерфейса.

Программа поддерживает двуязычный интерфейс (**Русский** и **English**) с автоопределением локали Windows при первом запуске и мгновенным переключением (`RU | EN`) без перезапуска, а также поставляется как в виде портативного `.exe` с запросом прав администратора, так и в исходном коде на Python.

---

## Основные возможности

| Раздел | Описание |
| :--- | :--- |
| **7 режимов поиска** | Все скрытые объекты, только файлы, только папки, скрытые изображения, скрытые папки с изображениями (проверка папки останавливается на первом найденном фото), скрытые видео и скрытые архивы |
| **Выбор источника** | Динамический список логических дисков (`GetLogicalDrives`, `GetDriveTypeW`, `GetVolumeInformationW`) с кнопкой обновления + выбор произвольной папки (`Выбрать папку...`) |
| **Гибкая фильтрация** | Мгновенный текстовый фильтр по имени/пути, фильтр расширений (например, `.pdf, .docx`), минимальный размер файла (`> 1 МБ` .. `> 1 ГБ` или ввод в МБ) и опциональный учёт имён с точкой (`.*`) |
| **Раннее отсечение исключений** | Пропуск `FILE_ATTRIBUTE_SYSTEM`, системных корней (`$Recycle.Bin`, `System Volume Information`, `Recovery` и др.), каталогов `%SystemRoot%` / `Windows`, `Program Files*` / `ProgramData` / `AppData`, `Thumbs.db` (включено по умолчанию) и пользовательских папок (`node_modules`, `.git`) до входа в `os.scandir` |
| **Предпросмотр изображений** | Сворачиваемая правая панель на базе `Pillow` и `CTkImage` с асинхронной загрузкой миниатюры, точным разрешением (`W × H`) и размером файла (включая показ первого изображения для скрытых папок) |
| **Работа с результатами** | Сортировка по всем колонкам (числовая сортировка по размеру в байтах), показ в Проводнике (`explorer /select`), открытие файла (`os.startfile`), нативные свойства Windows (`ShellExecuteExW`), копирование пути, экспорт в `.csv` (UTF-8 BOM) / `.txt` и снятие атрибута «Скрытый» с подтверждением |
| **Двуязычность (RU / EN)** | Мгновенное переключение языка кнопкой `RU \| EN` в правом верхнем углу без перезапуска: обновляются все элементы интерфейса, таблица, предпросмотр, контекстное меню, статус-бар и экспорт CSV/TXT; автоопределение языка Windows через `GetUserDefaultUILanguage` |
| **Проверка обновлений** | Неблокирующая проверка GitHub Releases (`src/updater.py`, stdlib `urllib.request`) с модальным окном заметок релиза, кнопками `Скачать обновление` / `Пропустить версию` / `Позже` и отключаемой автопроверкой при старте |
| **Настройки и аналитика** | Сохранение языка, настроек обновлений, геометрии окна, режима, исключений и фильтров в `%LOCALAPPDATA%\DeepPeek\config.json` с откатом к настройкам по умолчанию; в статус-баре отображаются счётчики проверенных, найденных объектов и общий размер |

<p align="center">
  <img src="docs/screenshots/filters-view.png" alt="DeepPeek v0.3.0 — фильтры расширений, минимального размера и исключений" width="100%" />
</p>

---

## Быстрый старт

### Вариант А: Портативный `.exe` (рекомендуется)

1. Скачайте `DeepPeek.exe` со страницы [релиза v0.3.0]([https://github.com/FooZzee/DeepPeek/releases/tag/v0.3.0](https://github.com/FooZzee/DeepPeek/releases)).
2. Запустите файл и подтвердите запрос UAC.

> **Зачем `DeepPeek.exe` запрашивает права администратора (`requireAdministrator`)?**
> Windows ограничивает доступ на чтение к ряду системных каталогов и атрибутов при запуске от обычного пользователя. Встроенный манифест `requireAdministrator` позволяет корректно инспектировать диски без массовых пропусков, сохраняя безопасную обработку заблокированных ОС-папок (`System Volume Information`, `Windows\CSC`).

### Вариант Б: Запуск и сборка из исходников

Требуются **Windows 10/11** и **Python 3.12+**.

```powershell
# 1. Создать и активировать виртуальное окружение
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Установить зависимости
pip install -r requirements.txt

# 3. Запустить приложение
python -m src.main

# 4. Запустить юнит-тесты
python -m pytest -v tests
```

Сборка автономного `.exe` с манифестом администратора:

```powershell
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin `
  --name DeepPeek --icon assets\ico\DeepPeek.ico --paths . `
  --add-data "assets;assets" --add-data "VERSION;." `
  --collect-all customtkinter src\main.py
```

---

## Архитектура и гарантии безопасности

- **Без телеметрии и минимум сети:** DeepPeek не собирает телеметрию и аналитику. Единственный опциональный сетевой запрос — проверка обновлений через `api.github.com/repos/FooZzee/DeepPeek/releases/latest` (тихо пропускается без сети и отключается чекбоксом `Автопроверка обновлений`).
- **Read-only сканирование:** модуль `src/scanner.py` не выполняет операций записи. Итеративный обход на стеке исключает переполнение рекурсии, а `follow_symlinks=False` предотвращает зацикливание на симлинках и junction-точках NTFS.
- **Явный контроль изменений:** единственная операция записи (`unhide_item()` в `src/win_actions.py`) вызывается только через пункт контекстного меню «Сделать видимым» после подтверждения пользователем. Удаление или перемещение файлов отсутствует полностью.
- **Совместимость с PyInstaller:** `src/resources.py` разрешает пути к ресурсам через `sys._MEIPASS`, а `src/main.py` регистрирует `AppUserModelID` для корректной иконки на панели задач Windows.

---

## Структура проекта

```text
DeepPeek/
├── assets/ico/DeepPeek.ico    # Мульти-разрешение иконки (16–256 px)
├── docs/
│   ├── assets/logo.png        # Логотип 256×256 PNG
│   └── screenshots/           # Скриншоты интерфейса
├── src/
│   ├── __init__.py
│   ├── config.py              # Сохранение настроек в %LOCALAPPDATA%\DeepPeek\config.json
│   ├── drives.py              # Определение дисков через GetLogicalDrives / GetVolumeInformationW
│   ├── exporter.py            # Локализованный экспорт отчётов в CSV (UTF-8 BOM) и TXT
│   ├── i18n.py                # Двуязычная локализация RU/EN и автоопределение языка
│   ├── main.py                # Точка входа и регистрация AppUserModelID
│   ├── resources.py           # Разрешение путей ресурсов (_MEIPASS)
│   ├── scanner.py             # Итеративный read-only сканер, исключения и фильтры
│   ├── ui.py                  # Интерфейс на CustomTkinter и панель предпросмотра
│   ├── updater.py             # Проверка обновлений через GitHub API (stdlib)
│   └── win_actions.py         # Проводник, Свойства (ShellExecuteExW), снятие атрибута Hidden
├── tests/                     # Автотесты pytest
├── CHANGELOG.md
├── LICENSE
├── requirements.txt
└── VERSION
```

---

## Лицензия

Copyright (c) 2026 FooZzee ([foozzee.ru](https://foozzee.ru)). **Все права защищены (All Rights Reserved).** См. условия в файле [LICENSE](LICENSE).
