"""CustomTkinter dark-mode Russian GUI for DeepPeek."""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

import customtkinter as ctk
from PIL import Image, ImageOps, UnidentifiedImageError

from src.config import AppConfig, load_config, save_config
from src.drives import DriveInfo, list_active_drives
from src.exporter import export_to_csv, export_to_txt, format_size, format_timestamp
from src.resources import get_version, resource_path
from src.scanner import (
    ExclusionConfig,
    FoundItem,
    ScanMode,
    ScanProgress,
    find_first_image_in_folder,
    is_image_filename,
    parse_csv_tokens,
    parse_min_size_bytes,
    scan_drives,
)
from src.win_actions import (
    open_file,
    open_in_explorer,
    show_file_properties,
    unhide_item,
)

_MODE_LABELS: dict[str, ScanMode] = {
    "Скрытые файлы и папки": ScanMode.ALL,
    "Только скрытые файлы": ScanMode.FILES,
    "Только скрытые папки": ScanMode.FOLDERS,
    "Скрытые изображения": ScanMode.IMAGES,
    "Скрытые папки с изображениями": ScanMode.IMAGE_FOLDERS,
    "Скрытые видео": ScanMode.VIDEOS,
    "Скрытые архивы": ScanMode.ARCHIVES,
}

_SIZE_PRESETS: list[str] = [
    "Любой",
    "> 1 МБ",
    "> 10 МБ",
    "> 100 МБ",
    "> 1 ГБ",
]

_COLUMNS: tuple[tuple[str, str, int, str], ...] = (
    ("name", "Имя", 195, "w"),
    ("kind", "Тип", 75, "center"),
    ("path", "Полный путь", 340, "w"),
    ("size", "Размер", 95, "e"),
    ("modified", "Дата изменения", 145, "center"),
)


class DeepPeekApp(ctk.CTk):
    """Main desktop application window for DeepPeek."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._config = load_config()
        self._version = get_version()
        self.title(f"DeepPeek v{self._version}")
        self._apply_initial_geometry(self._config.window_geometry)
        self.minsize(980, 640)

        self._icon_path = resource_path("assets/ico/DeepPeek.ico")
        self._apply_icon()
        # CustomTkinter on Windows overrides window icon ~200ms after init.
        self.after(250, self._apply_icon)
        self.after(600, self._apply_icon)

        self._all_items: list[FoundItem] = []
        self._row_items: dict[str, FoundItem] = {}
        self._sort_col: str = "name"
        self._sort_reverse: bool = False

        self._scanned_count = 0
        self._matches_count = 0
        self._total_bytes = 0

        self._custom_folder: str | None = None
        self._drive_vars: dict[str, ctk.BooleanVar] = {}
        self._drive_checkboxes: list[ctk.CTkCheckBox] = []
        self._select_all_var = ctk.BooleanVar(value=True)
        self._dotfiles_var = ctk.BooleanVar(value=self._config.include_dotfiles)
        self._filter_var = ctk.StringVar(value="")

        # Exclusion & filter variables
        self._excl_system_var = ctk.BooleanVar(value=self._config.exclude_system)
        self._excl_windows_var = ctk.BooleanVar(value=self._config.exclude_windows)
        self._excl_programs_var = ctk.BooleanVar(value=self._config.exclude_programs)
        self._excl_all_var = ctk.BooleanVar(
            value=(
                self._config.exclude_system
                and self._config.exclude_windows
                and self._config.exclude_programs
            )
        )
        self._excl_thumbs_var = ctk.BooleanVar(value=self._config.exclude_thumbs_db)
        self._custom_excl_var = ctk.StringVar(value=self._config.custom_excluded_folders)
        self._custom_ext_var = ctk.StringVar(value=self._config.custom_extensions)
        self._min_size_var = ctk.StringVar(value=self._config.min_size_filter or "Любой")

        # Preview state
        self._preview_visible = self._config.preview_visible
        self._preview_request_id = 0
        self._preview_queue: queue.Queue[tuple[int, str, Any]] = queue.Queue()
        self._preview_polling = False
        self._current_ctk_image: ctk.CTkImage | None = None

        # Scan state
        self._scan_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._msg_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._is_scanning = False

        self._build_ui()
        self._refresh_drives()
        self._sync_preview_visibility()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_initial_geometry(self, geometry: str) -> None:
        try:
            self.geometry(geometry)
        except tk.TclError:
            self.geometry("1280x780")

    def _apply_icon(self) -> None:
        """Apply DeepPeek.ico to titlebar and taskbar safely."""
        if not self._icon_path.exists():
            return
        try:
            self.iconbitmap(str(self._icon_path))
            self.wm_iconbitmap(str(self._icon_path))
        except tk.TclError:
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Top Control Panel ---
        controls_frame = ctk.CTkFrame(self, corner_radius=10)
        controls_frame.grid(row=0, column=0, padx=14, pady=(12, 8), sticky="ew")
        controls_frame.grid_columnconfigure(0, weight=1)

        # Row 0: Mode selector + dotfiles + action buttons
        top_row = ctk.CTkFrame(controls_frame, fg_color="transparent")
        top_row.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")
        top_row.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(
            top_row,
            text="Режим:",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._mode_selector = ctk.CTkOptionMenu(
            top_row,
            values=list(_MODE_LABELS.keys()),
            width=260,
        )
        initial_mode = (
            self._config.mode
            if self._config.mode in _MODE_LABELS
            else "Скрытые файлы и папки"
        )
        self._mode_selector.set(initial_mode)
        self._mode_selector.grid(row=0, column=1, padx=(0, 14), sticky="w")

        self._dotfiles_cb = ctk.CTkCheckBox(
            top_row,
            text="Учитывать имена с точкой (.*)",
            variable=self._dotfiles_var,
            font=ctk.CTkFont(size=12),
        )
        self._dotfiles_cb.grid(row=0, column=2, padx=(0, 14), sticky="w")

        btn_frame = ctk.CTkFrame(top_row, fg_color="transparent")
        btn_frame.grid(row=0, column=3, sticky="e")

        self._start_btn = ctk.CTkButton(
            btn_frame,
            text="Начать поиск",
            width=125,
            command=self._start_scan,
        )
        self._start_btn.grid(row=0, column=0, padx=(0, 8))

        self._stop_btn = ctk.CTkButton(
            btn_frame,
            text="Стоп",
            width=82,
            fg_color="#9e2a2b",
            hover_color="#781f20",
            state="disabled",
            command=self._stop_scan,
        )
        self._stop_btn.grid(row=0, column=1, padx=(0, 8))

        self._export_btn = ctk.CTkButton(
            btn_frame,
            text="Экспорт...",
            width=100,
            fg_color="#2f3e46",
            hover_color="#354f52",
            state="disabled",
            command=self._export_results,
        )
        self._export_btn.grid(row=0, column=2, padx=(0, 8))

        self._preview_toggle_btn = ctk.CTkButton(
            btn_frame,
            text="Предпросмотр",
            width=115,
            fg_color="#2f3e46",
            hover_color="#354f52",
            command=self._toggle_preview_panel,
        )
        self._preview_toggle_btn.grid(row=0, column=3)

        # Row 1: Drive selector + Custom folder picker
        drives_header = ctk.CTkFrame(controls_frame, fg_color="transparent")
        drives_header.grid(row=1, column=0, padx=12, pady=(4, 4), sticky="ew")

        ctk.CTkLabel(
            drives_header,
            text="Источник:",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left", padx=(0, 10))

        self._select_all_cb = ctk.CTkCheckBox(
            drives_header,
            text="Выбрать все диски",
            variable=self._select_all_var,
            command=self._toggle_all_drives,
            font=ctk.CTkFont(size=12),
        )
        self._select_all_cb.pack(side="left", padx=(0, 12))

        self._refresh_drives_btn = ctk.CTkButton(
            drives_header,
            text="Обновить диски",
            width=120,
            height=26,
            fg_color="#2f3e46",
            hover_color="#354f52",
            font=ctk.CTkFont(size=12),
            command=self._refresh_drives,
        )
        self._refresh_drives_btn.pack(side="left", padx=(0, 10))

        self._pick_folder_btn = ctk.CTkButton(
            drives_header,
            text="Выбрать папку...",
            width=125,
            height=26,
            fg_color="#2f3e46",
            hover_color="#354f52",
            font=ctk.CTkFont(size=12),
            command=self._choose_custom_folder,
        )
        self._pick_folder_btn.pack(side="left", padx=(0, 8))

        self._clear_folder_btn = ctk.CTkButton(
            drives_header,
            text="Сбросить папку",
            width=115,
            height=26,
            fg_color="#5c3a21",
            hover_color="#7a4c2a",
            font=ctk.CTkFont(size=12),
            command=self._clear_custom_folder,
        )

        self._custom_folder_label = ctk.CTkLabel(
            drives_header,
            text="",
            text_color="#8ecae6",
            font=ctk.CTkFont(size=12),
        )

        self._drives_container = ctk.CTkFrame(controls_frame, fg_color="transparent")
        self._drives_container.grid(row=2, column=0, padx=12, pady=(2, 4), sticky="ew")

        # Row 3: Exclusion Filters
        excl_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        excl_frame.grid(row=3, column=0, padx=12, pady=(2, 4), sticky="ew")

        ctk.CTkLabel(
            excl_frame,
            text="Исключения:",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left", padx=(0, 10))

        self._excl_all_cb = ctk.CTkCheckBox(
            excl_frame,
            text="Исключить всё (Системные + Windows + Программы)",
            variable=self._excl_all_var,
            command=self._toggle_all_exclusions,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._excl_all_cb.pack(side="left", padx=(0, 12))

        self._excl_system_cb = ctk.CTkCheckBox(
            excl_frame,
            text="Системные файлы",
            variable=self._excl_system_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_system_cb.pack(side="left", padx=(0, 10))

        self._excl_windows_cb = ctk.CTkCheckBox(
            excl_frame,
            text="Файлы Windows",
            variable=self._excl_windows_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_windows_cb.pack(side="left", padx=(0, 10))

        self._excl_programs_cb = ctk.CTkCheckBox(
            excl_frame,
            text="Файлы программ",
            variable=self._excl_programs_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_programs_cb.pack(side="left", padx=(0, 10))

        self._excl_thumbs_cb = ctk.CTkCheckBox(
            excl_frame,
            text="Исключить Thumbs.db",
            variable=self._excl_thumbs_var,
            font=ctk.CTkFont(size=12),
        )
        self._excl_thumbs_cb.pack(side="left")

        # Row 4: Custom folders, custom extensions, minimum size
        adv_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        adv_frame.grid(row=4, column=0, padx=12, pady=(2, 10), sticky="ew")
        adv_frame.grid_columnconfigure(1, weight=2)
        adv_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(
            adv_frame,
            text="Свои исключения (папки):",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._custom_excl_entry = ctk.CTkEntry(
            adv_frame,
            placeholder_text="SteamLibrary, node_modules, .git",
            textvariable=self._custom_excl_var,
        )
        self._custom_excl_entry.grid(row=0, column=1, padx=(0, 14), sticky="ew")

        ctk.CTkLabel(
            adv_frame,
            text="Расширения:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=0, column=2, padx=(0, 8), sticky="w")

        self._custom_ext_entry = ctk.CTkEntry(
            adv_frame,
            placeholder_text=".pdf, .docx, .exe",
            textvariable=self._custom_ext_var,
        )
        self._custom_ext_entry.grid(row=0, column=3, padx=(0, 14), sticky="ew")

        ctk.CTkLabel(
            adv_frame,
            text="Мин. размер (МБ):",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=0, column=4, padx=(0, 8), sticky="w")

        self._min_size_combo = ctk.CTkComboBox(
            adv_frame,
            values=_SIZE_PRESETS,
            variable=self._min_size_var,
            width=125,
        )
        self._min_size_combo.grid(row=0, column=5, sticky="e")

        # --- Filter Bar ---
        filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        filter_frame.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        filter_frame.grid_columnconfigure(0, weight=1)

        self._filter_entry = ctk.CTkEntry(
            filter_frame,
            placeholder_text="Фильтр по имени или пути...",
            textvariable=self._filter_var,
        )
        self._filter_entry.grid(row=0, column=0, sticky="ew")
        self._filter_entry.bind("<KeyRelease>", lambda _e: self._rebuild_table())

        # --- Main Split Area (Results Table + Preview Pane) ---
        self._split_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._split_frame.grid(row=2, column=0, padx=14, pady=(0, 8), sticky="nsew")
        self._split_frame.grid_columnconfigure(0, weight=1)
        self._split_frame.grid_rowconfigure(0, weight=1)

        table_frame = ctk.CTkFrame(self._split_frame, corner_radius=10)
        table_frame.grid(row=0, column=0, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)

        self._configure_treeview_style()

        col_ids = [col[0] for col in _COLUMNS]
        self._tree = ttk.Treeview(
            table_frame,
            columns=col_ids,
            show="headings",
            selectmode="browse",
            style="DeepPeek.Treeview",
        )
        for col_id, title, width, anchor in _COLUMNS:
            self._tree.heading(
                col_id,
                text=title,
                command=lambda c=col_id: self._sort_by_column(c),
            )
            self._tree.column(col_id, width=width, minwidth=60, anchor=anchor)

        y_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self._tree.yview)
        x_scroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self._tree.grid(row=0, column=0, padx=(8, 0), pady=(8, 0), sticky="nsew")
        y_scroll.grid(row=0, column=1, padx=(0, 6), pady=(8, 0), sticky="ns")
        x_scroll.grid(row=1, column=0, padx=(8, 0), pady=(0, 6), sticky="ew")

        self._tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self._tree.bind("<Double-1>", self._on_double_click)
        self._tree.bind("<Button-3>", self._on_right_click)

        # Right-hand Live Image Preview Pane
        self._preview_frame = ctk.CTkFrame(self._split_frame, width=290, corner_radius=10)
        self._preview_frame.grid_propagate(False)
        self._preview_frame.grid_columnconfigure(0, weight=1)
        self._preview_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            self._preview_frame,
            text="Предпросмотр",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        self._preview_image_label = ctk.CTkLabel(
            self._preview_frame,
            text="Выберите изображение\nили папку с изображениями",
            text_color="#9a9a9a",
            fg_color="#161616",
            corner_radius=8,
            width=266,
            height=240,
            wraplength=230,
        )
        self._preview_image_label.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="nsew")

        self._preview_meta_label = ctk.CTkLabel(
            self._preview_frame,
            text="",
            justify="left",
            anchor="nw",
            wraplength=262,
            font=ctk.CTkFont(size=12),
        )
        self._preview_meta_label.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")

        # Extended Context Menu
        self._context_menu = tk.Menu(
            self,
            tearoff=0,
            bg="#2b2b2b",
            fg="#f1f1f1",
            activebackground="#1f538d",
            activeforeground="#ffffff",
            relief="flat",
        )
        self._context_menu.add_command(
            label="Открыть в Проводнике",
            command=self._open_selected_in_explorer,
        )
        self._context_menu.add_command(
            label="Открыть файл",
            command=self._open_selected_file,
        )
        self._context_menu.add_command(
            label="Свойства",
            command=self._show_selected_properties,
        )
        self._context_menu.add_separator()
        self._context_menu.add_command(
            label="Копировать путь",
            command=self._copy_selected_path,
        )
        self._context_menu.add_separator()
        self._context_menu.add_command(
            label="Сделать видимым",
            command=self._unhide_selected_item,
        )

        # --- Status Bar ---
        status_frame = ctk.CTkFrame(self, height=32, corner_radius=8)
        status_frame.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="ew")
        status_frame.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            status_frame,
            text="Готово к сканированию",
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=0, padx=10, pady=4, sticky="ew")

        self._counts_label = ctk.CTkLabel(
            status_frame,
            text="Проверено: 0  |  Найдено: 0  |  Всего: 0 Б",
            anchor="e",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._counts_label.grid(row=0, column=1, padx=10, pady=4, sticky="e")

    def _configure_treeview_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "DeepPeek.Treeview",
            background="#1e1e1e",
            foreground="#e6e6e6",
            fieldbackground="#1e1e1e",
            borderwidth=0,
            rowheight=26,
            font=("Segoe UI", 10),
        )
        style.map(
            "DeepPeek.Treeview",
            background=[("selected", "#1f538d")],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "DeepPeek.Treeview.Heading",
            background="#2b2b2b",
            foreground="#f0f0f0",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padding=(6, 5),
        )
        style.map(
            "DeepPeek.Treeview.Heading",
            background=[("active", "#383838")],
        )

    def _toggle_preview_panel(self) -> None:
        self._preview_visible = not self._preview_visible
        self._sync_preview_visibility()
        if self._preview_visible:
            self._on_tree_select()

    def _sync_preview_visibility(self) -> None:
        if self._preview_visible:
            self._preview_frame.grid(row=0, column=1, padx=(10, 0), sticky="nsew")
            self._preview_toggle_btn.configure(fg_color="#1f538d", hover_color="#144870")
        else:
            self._preview_frame.grid_forget()
            self._preview_toggle_btn.configure(fg_color="#2f3e46", hover_color="#354f52")

    def _choose_custom_folder(self) -> None:
        if self._is_scanning:
            return
        folder = filedialog.askdirectory(title="Выберите папку для сканирования")
        if not folder:
            return
        self._custom_folder = os.path.normpath(folder)
        display = (
            self._custom_folder
            if len(self._custom_folder) <= 50
            else f"...{self._custom_folder[-47:]}"
        )
        self._custom_folder_label.configure(text=f"Папка: {display}")
        self._clear_folder_btn.pack(side="left", padx=(0, 8))
        self._custom_folder_label.pack(side="left")
        self._set_drive_controls_state("disabled")

    def _clear_custom_folder(self) -> None:
        if self._is_scanning:
            return
        self._custom_folder = None
        self._clear_folder_btn.pack_forget()
        self._custom_folder_label.pack_forget()
        self._custom_folder_label.configure(text="")
        self._set_drive_controls_state("normal")

    def _set_drive_controls_state(self, state: str) -> None:
        self._select_all_cb.configure(state=state)
        self._refresh_drives_btn.configure(state=state)
        for cb in self._drive_checkboxes:
            cb.configure(state=state)

    def _toggle_all_exclusions(self) -> None:
        checked = self._excl_all_var.get()
        self._excl_system_var.set(checked)
        self._excl_windows_var.set(checked)
        self._excl_programs_var.set(checked)

    def _sync_exclusion_master(self) -> None:
        all_checked = (
            self._excl_system_var.get()
            and self._excl_windows_var.get()
            and self._excl_programs_var.get()
        )
        self._excl_all_var.set(all_checked)

    def _current_exclusions(self) -> ExclusionConfig:
        return ExclusionConfig(
            exclude_system=self._excl_system_var.get(),
            exclude_windows=self._excl_windows_var.get(),
            exclude_programs=self._excl_programs_var.get(),
            exclude_thumbs_db=self._excl_thumbs_var.get(),
            custom_excluded_folders=parse_csv_tokens(self._custom_excl_var.get()),
        )

    def _refresh_drives(self) -> None:
        previous_state = {letter: var.get() for letter, var in self._drive_vars.items()}
        for cb in self._drive_checkboxes:
            cb.destroy()
        self._drive_checkboxes.clear()
        self._drive_vars.clear()

        drives: list[DriveInfo] = list_active_drives()
        for idx, drive in enumerate(drives):
            default_checked = previous_state.get(drive.letter, self._select_all_var.get())
            var = ctk.BooleanVar(value=default_checked)
            cb = ctk.CTkCheckBox(
                self._drives_container,
                text=drive.display_name,
                variable=var,
                command=self._sync_select_all_checkbox,
                font=ctk.CTkFont(size=12),
            )
            cb.grid(row=idx // 6, column=idx % 6, padx=(0, 14), pady=2, sticky="w")
            self._drive_vars[drive.letter] = var
            self._drive_checkboxes.append(cb)

        self._sync_select_all_checkbox()
        if self._custom_folder is not None:
            self._set_drive_controls_state("disabled")

    def _toggle_all_drives(self) -> None:
        checked = self._select_all_var.get()
        for var in self._drive_vars.values():
            var.set(checked)

    def _sync_select_all_checkbox(self) -> None:
        if not self._drive_vars:
            self._select_all_var.set(False)
            return
        self._select_all_var.set(all(v.get() for v in self._drive_vars.values()))

    def _selected_drives(self) -> list[str]:
        return [letter for letter, var in self._drive_vars.items() if var.get()]

    def _update_counts_label(self) -> None:
        text = (
            f"Проверено: {self._scanned_count:,}  |  "
            f"Найдено: {self._matches_count:,}  |  "
            f"Всего: {format_size(self._total_bytes)}"
        ).replace(",", " ")
        self._counts_label.configure(text=text)

    def _start_scan(self) -> None:
        if self._is_scanning:
            return

        if self._custom_folder is not None:
            roots = [self._custom_folder]
        else:
            roots = self._selected_drives()
            if not roots:
                messagebox.showwarning("Диски не выбраны", "Выберите хотя бы один диск или папку для поиска.")
                return

        self._all_items.clear()
        self._row_items.clear()
        self._tree.delete(*self._tree.get_children())
        self._reset_preview("Выберите изображение\nили папку с изображениями")

        self._scanned_count = 0
        self._matches_count = 0
        self._total_bytes = 0
        self._update_counts_label()

        self._stop_event.clear()
        self._is_scanning = True
        self._start_btn.configure(state="disabled")
        self._pick_folder_btn.configure(state="disabled")
        self._clear_folder_btn.configure(state="disabled")
        self._set_drive_controls_state("disabled")
        self._export_btn.configure(state="disabled")
        self._stop_btn.configure(state="normal")
        self._status_label.configure(text="Запуск сканирования...")

        mode = _MODE_LABELS[self._mode_selector.get()]
        include_dotfiles = self._dotfiles_var.get()
        exclusions = self._current_exclusions()
        custom_exts = parse_csv_tokens(self._custom_ext_var.get(), as_extensions=True)
        min_size_bytes = parse_min_size_bytes(self._min_size_var.get())

        self._scan_thread = threading.Thread(
            target=self._run_scan_worker,
            args=(roots, mode, include_dotfiles, exclusions, custom_exts, min_size_bytes),
            daemon=True,
        )
        self._scan_thread.start()
        self.after(50, self._poll_queue)

    def _run_scan_worker(
        self,
        roots: list[str],
        mode: ScanMode,
        include_dotfiles: bool,
        exclusions: ExclusionConfig,
        custom_exts: tuple[str, ...],
        min_size_bytes: int,
    ) -> None:
        def on_batch(batch: list[FoundItem]) -> None:
            self._msg_queue.put(("batch", batch))

        def on_progress(progress: ScanProgress) -> None:
            self._msg_queue.put(("progress", progress))

        scanned, matches, cancelled = scan_drives(
            roots=roots,
            mode=mode,
            include_dotfiles=include_dotfiles,
            exclusions=exclusions,
            custom_extensions=custom_exts,
            min_size_bytes=min_size_bytes,
            stop_event=self._stop_event,
            on_batch=on_batch,
            on_progress=on_progress,
        )
        self._msg_queue.put(("done", (scanned, matches, cancelled)))

    def _stop_scan(self) -> None:
        if self._is_scanning:
            self._stop_event.set()
            self._stop_btn.configure(state="disabled")
            self._status_label.configure(text="Остановка сканирования...")

    def _poll_queue(self) -> None:
        finished = False
        filter_text = self._filter_var.get().strip().casefold()

        while True:
            try:
                kind, payload = self._msg_queue.get_nowait()
            except queue.Empty:
                break

            if kind == "batch":
                batch: list[FoundItem] = payload
                self._all_items.extend(batch)
                for item in batch:
                    if item.size_bytes is not None:
                        self._total_bytes += item.size_bytes
                    if not filter_text or self._item_matches_filter(item, filter_text):
                        self._insert_tree_item(item)
            elif kind == "progress":
                prog: ScanProgress = payload
                self._scanned_count = prog.scanned_count
                self._matches_count = prog.matches_count
                if prog.current_path:
                    display_path = (
                        prog.current_path
                        if len(prog.current_path) <= 85
                        else f"...{prog.current_path[-82:]}"
                    )
                    self._status_label.configure(text=f"Сканирование: {display_path}")
                self._update_counts_label()
            elif kind == "done":
                scanned, matches, cancelled = payload
                finished = True
                self._is_scanning = False
                self._scanned_count = scanned
                self._matches_count = matches
                self._total_bytes = sum(i.size_bytes or 0 for i in self._all_items)

                self._start_btn.configure(state="normal")
                self._pick_folder_btn.configure(state="normal")
                self._clear_folder_btn.configure(state="normal")
                if self._custom_folder is None:
                    self._set_drive_controls_state("normal")
                self._stop_btn.configure(state="disabled")
                if self._all_items:
                    self._export_btn.configure(state="normal")
                status_text = (
                    "Сканирование остановлено" if cancelled else "Сканирование завершено"
                )
                self._status_label.configure(text=status_text)
                self._update_counts_label()

        if not finished and self._is_scanning:
            self.after(50, self._poll_queue)

    @staticmethod
    def _item_matches_filter(item: FoundItem, filter_text: str) -> bool:
        return filter_text in item.name.casefold() or filter_text in item.path.casefold()

    def _insert_tree_item(self, item: FoundItem) -> None:
        values = (
            item.name,
            "Папка" if item.is_dir else "Файл",
            item.path,
            format_size(item.size_bytes),
            format_timestamp(item.modified_ts),
        )
        iid = self._tree.insert("", "end", values=values)
        self._row_items[iid] = item

    def _sort_by_column(self, col_id: str) -> None:
        if self._sort_col == col_id:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = col_id
            self._sort_reverse = False

        self._update_heading_indicators()
        self._rebuild_table()

    def _update_heading_indicators(self) -> None:
        arrow = " ▼" if self._sort_reverse else " ▲"
        for col_id, title, _w, _a in _COLUMNS:
            text = f"{title}{arrow}" if col_id == self._sort_col else title
            self._tree.heading(col_id, text=text)

    def _sort_key(self, item: FoundItem) -> Any:
        if self._sort_col == "name":
            return item.name.casefold()
        if self._sort_col == "kind":
            return 0 if item.is_dir else 1
        if self._sort_col == "path":
            return item.path.casefold()
        if self._sort_col == "size":
            return -1 if item.size_bytes is None else item.size_bytes
        if self._sort_col == "modified":
            return item.modified_ts
        return item.name.casefold()

    def _rebuild_table(self) -> None:
        filter_text = self._filter_var.get().strip().casefold()
        items = [
            item
            for item in self._all_items
            if not filter_text or self._item_matches_filter(item, filter_text)
        ]
        items.sort(key=self._sort_key, reverse=self._sort_reverse)

        self._tree.delete(*self._tree.get_children())
        self._row_items.clear()
        for item in items:
            self._insert_tree_item(item)

    def _get_selected_iid_and_item(self) -> tuple[str | None, FoundItem | None]:
        selection = self._tree.selection()
        if not selection:
            return None, None
        iid = selection[0]
        return iid, self._row_items.get(iid)

    def _get_selected_item(self) -> FoundItem | None:
        _, item = self._get_selected_iid_and_item()
        return item

    # --- Live Image Preview ---
    def _reset_preview(self, message: str, meta: str = "") -> None:
        self._preview_image_label._label.configure(image="")
        self._preview_image_label.configure(image=None, text=message)
        self._current_ctk_image = None
        self._preview_meta_label.configure(text=meta)

    def _on_tree_select(self, _event: tk.Event[Any] | None = None) -> None:
        if not self._preview_visible:
            return
        item = self._get_selected_item()
        if item is None:
            self._reset_preview("Выберите изображение\nили папку с изображениями")
            return

        self._preview_request_id += 1
        req_id = self._preview_request_id

        if not item.is_dir and not is_image_filename(item.name):
            self._reset_preview(
                "Предпросмотр доступен\nтолько для изображений",
                meta=f"Имя: {item.name}\nРазмер: {format_size(item.size_bytes)}",
            )
            return

        self._reset_preview("Загрузка предпросмотра...", meta=f"Имя: {item.name}")
        exclusions = self._current_exclusions()
        threading.Thread(
            target=self._load_preview_worker,
            args=(req_id, item, exclusions),
            daemon=True,
        ).start()
        if not self._preview_polling:
            self._preview_polling = True
            self.after(40, self._poll_preview_queue)

    def _load_preview_worker(
        self,
        req_id: int,
        item: FoundItem,
        exclusions: ExclusionConfig,
    ) -> None:
        target_path: str | None = item.path
        from_folder = False
        if item.is_dir:
            from_folder = True
            target_path = find_first_image_in_folder(item.path, exclusions=exclusions)

        if target_path is None:
            self._preview_queue.put((req_id, "empty", (item.name, "Изображения в папке не найдены")))
            return

        try:
            file_size = os.path.getsize(target_path)
            with Image.open(target_path) as raw_img:
                img = ImageOps.exif_transpose(raw_img)
                orig_w, orig_h = img.size
                rgba_img = img.convert("RGBA")
                rgba_img.thumbnail((256, 230), Image.Resampling.LANCZOS)
                thumb = rgba_img.copy()
            self._preview_queue.put(
                (req_id, "ok", (thumb, orig_w, orig_h, file_size, Path(target_path).name, from_folder))
            )
        except (UnidentifiedImageError, OSError, ValueError):
            self._preview_queue.put(
                (req_id, "empty", (Path(target_path).name, "Не удалось загрузить миниатюру"))
            )

    def _poll_preview_queue(self) -> None:
        got_latest = False
        while True:
            try:
                req_id, status, payload = self._preview_queue.get_nowait()
            except queue.Empty:
                break

            if req_id != self._preview_request_id:
                continue
            got_latest = True

            if status == "ok":
                thumb, orig_w, orig_h, file_size, filename, from_folder = payload
                ctk_img = ctk.CTkImage(
                    light_image=thumb,
                    dark_image=thumb,
                    size=thumb.size,
                )
                self._current_ctk_image = ctk_img
                self._preview_image_label.configure(image=ctk_img, text="")
                prefix = "Первое фото в папке:\n" if from_folder else ""
                self._preview_meta_label.configure(
                    text=(
                        f"{prefix}Имя: {filename}\n"
                        f"Разрешение: {orig_w} × {orig_h}\n"
                        f"Размер: {format_size(file_size)}"
                    )
                )
            else:
                filename, msg = payload
                self._reset_preview(msg, meta=f"Имя: {filename}")

        if got_latest or not self._preview_queue.empty():
            self._preview_polling = False
            if not self._preview_queue.empty():
                self._preview_polling = True
                self.after(40, self._poll_preview_queue)
        else:
            self.after(40, self._poll_preview_queue)

    # --- Context Actions ---
    def _on_double_click(self, _event: tk.Event[Any]) -> None:
        self._open_selected_in_explorer()

    def _on_right_click(self, event: tk.Event[Any]) -> None:
        row_id = self._tree.identify_row(event.y)
        if not row_id:
            return
        self._tree.selection_set(row_id)
        try:
            self._context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._context_menu.grab_release()

    def _open_selected_in_explorer(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        try:
            open_in_explorer(item.path)
        except OSError as exc:
            messagebox.showerror("Ошибка", f"Не удалось открыть Проводник:\n{exc}")

    def _open_selected_file(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        try:
            open_file(item.path)
        except OSError as exc:
            messagebox.showerror("Ошибка открытия", f"Не удалось открыть объект:\n{exc}")

    def _show_selected_properties(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        if not show_file_properties(item.path):
            messagebox.showerror("Ошибка", "Не удалось открыть окно свойств Windows.")

    def _copy_selected_path(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        self.clipboard_clear()
        self.clipboard_append(item.path)
        self._status_label.configure(text=f"Путь скопирован: {item.path}")

    def _unhide_selected_item(self) -> None:
        iid, item = self._get_selected_iid_and_item()
        if iid is None or item is None:
            return

        confirmed = messagebox.askyesno(
            "Подтверждение",
            f"Снять атрибут «Скрытый» с выбранного объекта?\n\n{item.path}",
        )
        if not confirmed:
            return

        try:
            unhide_item(item.path)
        except (PermissionError, OSError) as exc:
            messagebox.showerror(
                "Ошибка доступа",
                f"Не удалось снять атрибут «Скрытый»:\n{exc}",
            )
            return

        self._tree.delete(iid)
        self._row_items.pop(iid, None)
        try:
            self._all_items.remove(item)
        except ValueError:
            pass

        if item.size_bytes is not None:
            self._total_bytes = max(0, self._total_bytes - item.size_bytes)
        self._matches_count = len(self._all_items)
        self._update_counts_label()
        self._status_label.configure(text=f"Атрибут «Скрытый» снят: {item.name}")
        self._reset_preview("Выберите изображение\nили папку с изображениями")

    def _export_results(self) -> None:
        if not self._all_items:
            return

        filter_text = self._filter_var.get().strip().casefold()
        items_to_export = [
            item
            for item in self._all_items
            if not filter_text or self._item_matches_filter(item, filter_text)
        ]
        if not items_to_export:
            messagebox.showinfo("Нет данных", "Нет отображаемых результатов для экспорта.")
            return

        dest = filedialog.asksaveasfilename(
            title="Экспорт результатов",
            defaultextension=".csv",
            filetypes=[
                ("CSV (разделитель ;)", "*.csv"),
                ("Текстовый файл", "*.txt"),
            ],
        )
        if not dest:
            return

        try:
            if Path(dest).suffix.lower() == ".txt":
                export_to_txt(dest, items_to_export)
            else:
                export_to_csv(dest, items_to_export)
            self._status_label.configure(text=f"Экспортировано: {dest}")
        except OSError as exc:
            messagebox.showerror("Ошибка экспорта", f"Не удалось сохранить файл:\n{exc}")

    def _build_current_config(self) -> AppConfig:
        return AppConfig(
            mode=self._mode_selector.get(),
            include_dotfiles=self._dotfiles_var.get(),
            exclude_system=self._excl_system_var.get(),
            exclude_windows=self._excl_windows_var.get(),
            exclude_programs=self._excl_programs_var.get(),
            exclude_thumbs_db=self._excl_thumbs_var.get(),
            custom_excluded_folders=self._custom_excl_var.get(),
            custom_extensions=self._custom_ext_var.get(),
            min_size_filter=self._min_size_var.get(),
            preview_visible=self._preview_visible,
            window_geometry=self.geometry(),
        )

    def _on_close(self) -> None:
        self._stop_event.set()
        save_config(self._build_current_config())
        self.destroy()
