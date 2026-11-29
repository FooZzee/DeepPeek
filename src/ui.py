"""CustomTkinter dark-mode bilingual (RU / EN) GUI for DeepPeek."""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable
import webbrowser

import customtkinter as ctk
from PIL import Image, ImageOps, UnidentifiedImageError

from src.config import AppConfig, load_config, save_config
from src.drives import DriveInfo, list_active_drives
from src.exporter import export_to_csv, export_to_txt, format_size, format_timestamp
from src.i18n import normalize_language, t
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
from src.updater import UpdateCheckResult, UpdateInfo, check_for_updates
from src.win_actions import (
    open_file,
    open_in_explorer,
    show_file_properties,
    unhide_item,
)

_MODE_SPECS: tuple[tuple[ScanMode, str], ...] = (
    (ScanMode.ALL, "mode.all"),
    (ScanMode.FILES, "mode.files"),
    (ScanMode.FOLDERS, "mode.folders"),
    (ScanMode.IMAGES, "mode.images"),
    (ScanMode.IMAGE_FOLDERS, "mode.image_folders"),
    (ScanMode.VIDEOS, "mode.videos"),
    (ScanMode.ARCHIVES, "mode.archives"),
)

_SIZE_PRESET_SPECS: tuple[tuple[str, str], ...] = (
    ("any", "size_preset.any"),
    ("1mb", "size_preset.1mb"),
    ("10mb", "size_preset.10mb"),
    ("100mb", "size_preset.100mb"),
    ("1gb", "size_preset.1gb"),
)

_COLUMN_SPECS: tuple[tuple[str, str, int, str], ...] = (
    ("name", "col.name", 195, "w"),
    ("kind", "col.kind", 75, "center"),
    ("path", "col.path", 340, "w"),
    ("size", "col.size", 95, "e"),
    ("modified", "col.modified", 145, "center"),
)


def _resolve_initial_mode(raw_mode: str) -> ScanMode:
    """Resolve config mode string (canonical ScanMode.value or legacy localized label)."""
    for mode, key in _MODE_SPECS:
        if raw_mode == mode.value or raw_mode in (t(key, "ru"), t(key, "en")):
            return mode
    return ScanMode.ALL


def _resolve_size_key_or_custom(raw_size: str) -> tuple[str | None, str]:
    """Return (preset_key, raw_value) for canonical/localized size presets or custom MB."""
    stripped = raw_size.strip()
    for preset_key, i18n_key in _SIZE_PRESET_SPECS:
        if stripped == preset_key or stripped in (t(i18n_key, "ru"), t(i18n_key, "en")):
            return preset_key, stripped
    return None, stripped


class UpdateDialog(ctk.CTkToplevel):
    """Modal dark-themed update notification dialog."""

    def __init__(
        self,
        parent: DeepPeekApp,
        current_version: str,
        update: UpdateInfo,
        lang: str,
        icon_path: Path,
        on_skip: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self._update = update
        self._on_skip = on_skip
        self._icon_path = icon_path

        self.title(t("update.dialog_title", lang))
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        width, height = 520, 380
        parent.update_idletasks()
        px = parent.winfo_x() + max(0, (parent.winfo_width() - width) // 2)
        py = parent.winfo_y() + max(0, (parent.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{px}+{py}")

        self._apply_icon()
        self.after(200, self._apply_icon)
        self.after(450, self._apply_icon)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text=t("update.header", lang),
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=18, pady=(16, 4), sticky="ew")

        ctk.CTkLabel(
            self,
            text=t("update.version_arrow", lang, current=current_version, latest=update.version),
            text_color="#8ecae6",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=1, column=0, padx=18, pady=(0, 10), sticky="ew")

        notes_box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=12))
        notes_box.grid(row=2, column=0, padx=18, pady=(0, 14), sticky="nsew")
        notes_box.insert("1.0", update.body or t("update.no_notes", lang))
        notes_box.configure(state="disabled")

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=3, column=0, padx=18, pady=(0, 16), sticky="ew")
        btn_row.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            btn_row,
            text=t("update.btn_download", lang),
            width=165,
            command=self._download,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text=t("update.btn_skip", lang),
            width=145,
            fg_color="#2f3e46",
            hover_color="#354f52",
            command=self._skip,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text=t("update.btn_later", lang),
            width=95,
            fg_color="#3a3a3a",
            hover_color="#4a4a4a",
            command=self.destroy,
        ).pack(side="right")

        self.focus_force()

    def _apply_icon(self) -> None:
        if not self._icon_path.exists():
            return
        try:
            self.iconbitmap(str(self._icon_path))
            self.wm_iconbitmap(str(self._icon_path))
        except tk.TclError:
            pass

    def _download(self) -> None:
        webbrowser.open(self._update.html_url)
        self.destroy()

    def _skip(self) -> None:
        self._on_skip(self._update.version)
        self.destroy()


class DeepPeekApp(ctk.CTk):
    """Main desktop application window for DeepPeek."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._config = load_config()
        self._lang = normalize_language(self._config.language)
        self._version = get_version()
        self.title(f"DeepPeek v{self._version}")
        self._apply_initial_geometry(self._config.window_geometry)
        self.minsize(1000, 640)

        self._icon_path = resource_path("assets/ico/DeepPeek.ico")
        self._apply_icon()
        # CustomTkinter on Windows overrides window icon ~200ms after init.
        self.after(250, self._apply_icon)
        self.after(600, self._apply_icon)

        self._current_mode: ScanMode = _resolve_initial_mode(self._config.mode)
        self._all_items: list[FoundItem] = []
        self._row_items: dict[str, FoundItem] = {}
        self._sort_col: str = "name"
        self._sort_reverse: bool = False

        self._scanned_count = 0
        self._matches_count = 0
        self._total_bytes = 0
        self._status_state: tuple[str, dict[str, Any]] = ("status.ready", {})

        self._custom_folder: str | None = None
        self._drives_info: list[DriveInfo] = []
        self._drive_vars: dict[str, ctk.BooleanVar] = {}
        self._drive_checkboxes: list[ctk.CTkCheckBox] = []
        self._select_all_var = ctk.BooleanVar(value=True)
        self._dotfiles_var = ctk.BooleanVar(value=self._config.include_dotfiles)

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
        preset_key, raw_size = _resolve_size_key_or_custom(self._config.min_size_filter)
        initial_size_display = (
            t(dict(_SIZE_PRESET_SPECS)[preset_key], self._lang)
            if preset_key
            else (raw_size or t("size_preset.any", self._lang))
        )
        self._min_size_var = ctk.StringVar(value=initial_size_display)

        # Preview state
        self._preview_visible = self._config.preview_visible
        self._preview_request_id = 0
        self._preview_queue: queue.Queue[tuple[int, str, Any]] = queue.Queue()
        self._preview_polling = False
        self._current_ctk_image: ctk.CTkImage | None = None
        self._preview_state: tuple[str, dict[str, Any]] = ("empty_prompt", {})

        # Scan state
        self._scan_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._msg_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._is_scanning = False

        # Update checker state
        self._auto_updates_var = ctk.BooleanVar(value=self._config.check_updates_on_startup)
        self._skipped_update_version = self._config.skipped_update_version
        self._update_queue: queue.Queue[tuple[bool, UpdateCheckResult]] = queue.Queue()
        self._update_checking = False

        self._build_ui()
        self._refresh_drives()
        self._sync_preview_visibility()
        self._apply_language()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self._auto_updates_var.get():
            self.after(1200, lambda: self._trigger_update_check(manual=False))

    def _tr(self, key: str, **kwargs: object) -> str:
        return t(key, self._lang, **kwargs)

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

        # Row 0: Mode selector + dotfiles + action buttons + RU|EN switcher
        top_row = ctk.CTkFrame(controls_frame, fg_color="transparent")
        top_row.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")
        top_row.grid_columnconfigure(2, weight=1)

        self._mode_label = ctk.CTkLabel(
            top_row,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._mode_label.grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._mode_selector = ctk.CTkOptionMenu(
            top_row,
            values=[self._tr(k) for _, k in _MODE_SPECS],
            width=255,
            command=self._on_mode_changed,
        )
        self._mode_selector.grid(row=0, column=1, padx=(0, 14), sticky="w")

        self._dotfiles_cb = ctk.CTkCheckBox(
            top_row,
            text="",
            variable=self._dotfiles_var,
            font=ctk.CTkFont(size=12),
        )
        self._dotfiles_cb.grid(row=0, column=2, padx=(0, 12), sticky="w")

        btn_frame = ctk.CTkFrame(top_row, fg_color="transparent")
        btn_frame.grid(row=0, column=3, sticky="e")

        self._start_btn = ctk.CTkButton(
            btn_frame,
            text="",
            width=120,
            command=self._start_scan,
        )
        self._start_btn.grid(row=0, column=0, padx=(0, 8))

        self._stop_btn = ctk.CTkButton(
            btn_frame,
            text="",
            width=78,
            fg_color="#9e2a2b",
            hover_color="#781f20",
            state="disabled",
            command=self._stop_scan,
        )
        self._stop_btn.grid(row=0, column=1, padx=(0, 8))

        self._export_btn = ctk.CTkButton(
            btn_frame,
            text="",
            width=96,
            fg_color="#2f3e46",
            hover_color="#354f52",
            state="disabled",
            command=self._export_results,
        )
        self._export_btn.grid(row=0, column=2, padx=(0, 8))

        self._preview_toggle_btn = ctk.CTkButton(
            btn_frame,
            text="",
            width=112,
            fg_color="#2f3e46",
            hover_color="#354f52",
            command=self._toggle_preview_panel,
        )
        self._preview_toggle_btn.grid(row=0, column=3, padx=(0, 10))

        self._lang_switch = ctk.CTkSegmentedButton(
            btn_frame,
            values=["RU", "EN"],
            width=76,
            command=self._on_language_selected,
        )
        self._lang_switch.set(self._lang.upper())
        self._lang_switch.grid(row=0, column=4)

        # Row 1: Drive selector + Custom folder picker
        drives_header = ctk.CTkFrame(controls_frame, fg_color="transparent")
        drives_header.grid(row=1, column=0, padx=12, pady=(4, 4), sticky="ew")

        self._source_label = ctk.CTkLabel(
            drives_header,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._source_label.pack(side="left", padx=(0, 10))

        self._select_all_cb = ctk.CTkCheckBox(
            drives_header,
            text="",
            variable=self._select_all_var,
            command=self._toggle_all_drives,
            font=ctk.CTkFont(size=12),
        )
        self._select_all_cb.pack(side="left", padx=(0, 12))

        self._refresh_drives_btn = ctk.CTkButton(
            drives_header,
            text="",
            width=125,
            height=26,
            fg_color="#2f3e46",
            hover_color="#354f52",
            font=ctk.CTkFont(size=12),
            command=self._refresh_drives,
        )
        self._refresh_drives_btn.pack(side="left", padx=(0, 10))

        self._pick_folder_btn = ctk.CTkButton(
            drives_header,
            text="",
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
            text="",
            width=118,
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

        self._excl_title_label = ctk.CTkLabel(
            excl_frame,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._excl_title_label.pack(side="left", padx=(0, 10))

        self._excl_all_cb = ctk.CTkCheckBox(
            excl_frame,
            text="",
            variable=self._excl_all_var,
            command=self._toggle_all_exclusions,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._excl_all_cb.pack(side="left", padx=(0, 12))

        self._excl_system_cb = ctk.CTkCheckBox(
            excl_frame,
            text="",
            variable=self._excl_system_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_system_cb.pack(side="left", padx=(0, 10))

        self._excl_windows_cb = ctk.CTkCheckBox(
            excl_frame,
            text="",
            variable=self._excl_windows_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_windows_cb.pack(side="left", padx=(0, 10))

        self._excl_programs_cb = ctk.CTkCheckBox(
            excl_frame,
            text="",
            variable=self._excl_programs_var,
            command=self._sync_exclusion_master,
            font=ctk.CTkFont(size=12),
        )
        self._excl_programs_cb.pack(side="left", padx=(0, 10))

        self._excl_thumbs_cb = ctk.CTkCheckBox(
            excl_frame,
            text="",
            variable=self._excl_thumbs_var,
            font=ctk.CTkFont(size=12),
        )
        self._excl_thumbs_cb.pack(side="left")

        # Row 4: Custom folders, custom extensions, minimum size
        adv_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        adv_frame.grid(row=4, column=0, padx=12, pady=(2, 10), sticky="ew")
        adv_frame.grid_columnconfigure(1, weight=2)
        adv_frame.grid_columnconfigure(3, weight=1)

        self._custom_excl_label = ctk.CTkLabel(
            adv_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._custom_excl_label.grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._custom_excl_entry = ctk.CTkEntry(
            adv_frame,
            placeholder_text=self._tr("placeholder.custom_excl"),
        )
        if self._config.custom_excluded_folders:
            self._custom_excl_entry.insert(0, self._config.custom_excluded_folders)
        self._custom_excl_entry.grid(row=0, column=1, padx=(0, 14), sticky="ew")

        self._custom_ext_label = ctk.CTkLabel(
            adv_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._custom_ext_label.grid(row=0, column=2, padx=(0, 8), sticky="w")

        self._custom_ext_entry = ctk.CTkEntry(
            adv_frame,
            placeholder_text=self._tr("placeholder.extensions"),
        )
        if self._config.custom_extensions:
            self._custom_ext_entry.insert(0, self._config.custom_extensions)
        self._custom_ext_entry.grid(row=0, column=3, padx=(0, 14), sticky="ew")

        self._min_size_label = ctk.CTkLabel(
            adv_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._min_size_label.grid(row=0, column=4, padx=(0, 8), sticky="w")

        self._min_size_combo = ctk.CTkComboBox(
            adv_frame,
            values=[self._tr(k) for _, k in _SIZE_PRESET_SPECS],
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
            placeholder_text=self._tr("placeholder.filter"),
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

        col_ids = [col[0] for col in _COLUMN_SPECS]
        self._tree = ttk.Treeview(
            table_frame,
            columns=col_ids,
            show="headings",
            selectmode="browse",
            style="DeepPeek.Treeview",
        )
        for col_id, title_key, width, anchor in _COLUMN_SPECS:
            self._tree.heading(
                col_id,
                text=self._tr(title_key),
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

        self._preview_title_label = ctk.CTkLabel(
            self._preview_frame,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._preview_title_label.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        self._preview_image_label = ctk.CTkLabel(
            self._preview_frame,
            text="",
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

        # Extended Context Menu (indices tracked for live relabeling)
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
            label=self._tr("ctx.open_explorer"),
            command=self._open_selected_in_explorer,
        )  # index 0
        self._context_menu.add_command(
            label=self._tr("ctx.open_file"),
            command=self._open_selected_file,
        )  # index 1
        self._context_menu.add_command(
            label=self._tr("ctx.properties"),
            command=self._show_selected_properties,
        )  # index 2
        self._context_menu.add_separator()  # index 3
        self._context_menu.add_command(
            label=self._tr("ctx.copy_path"),
            command=self._copy_selected_path,
        )  # index 4
        self._context_menu.add_separator()  # index 5
        self._context_menu.add_command(
            label=self._tr("ctx.unhide"),
            command=self._unhide_selected_item,
        )  # index 6

        # --- Status Bar ---
        status_frame = ctk.CTkFrame(self, height=34, corner_radius=8)
        status_frame.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="ew")
        status_frame.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            status_frame,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=0, padx=10, pady=4, sticky="ew")

        self._auto_updates_cb = ctk.CTkCheckBox(
            status_frame,
            text="",
            variable=self._auto_updates_var,
            font=ctk.CTkFont(size=11),
            checkbox_width=16,
            checkbox_height=16,
        )
        self._auto_updates_cb.grid(row=0, column=1, padx=(6, 8), pady=4, sticky="e")

        self._check_updates_btn = ctk.CTkButton(
            status_frame,
            text="",
            width=145,
            height=24,
            fg_color="#2f3e46",
            hover_color="#354f52",
            font=ctk.CTkFont(size=11),
            command=lambda: self._trigger_update_check(manual=True),
        )
        self._check_updates_btn.grid(row=0, column=2, padx=(0, 12), pady=4, sticky="e")

        self._counts_label = ctk.CTkLabel(
            status_frame,
            text="",
            anchor="e",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._counts_label.grid(row=0, column=3, padx=10, pady=4, sticky="e")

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

    # --- Localization ---
    def _on_language_selected(self, value: str) -> None:
        self.set_language(value.lower())

    def set_language(self, lang: str) -> None:
        """Switch active UI language ('ru' or 'en') live without restarting."""
        target = normalize_language(lang)
        if target == self._lang:
            return
        preset_key, raw_size = _resolve_size_key_or_custom(self._min_size_var.get())
        self._lang = target
        self._lang_switch.set(target.upper())
        self._apply_language(preserved_size=(preset_key, raw_size))

    def _on_mode_changed(self, selected_label: str) -> None:
        for mode, key in _MODE_SPECS:
            if selected_label == self._tr(key):
                self._current_mode = mode
                return

    def _apply_language(
        self,
        preserved_size: tuple[str | None, str] | None = None,
    ) -> None:
        # Mode dropdown
        mode_values = [self._tr(key) for _, key in _MODE_SPECS]
        self._mode_selector.configure(values=mode_values)
        current_mode_key = dict(_MODE_SPECS)[self._current_mode]
        self._mode_selector.set(self._tr(current_mode_key))

        # Top row controls
        self._mode_label.configure(text=self._tr("label.mode"))
        self._dotfiles_cb.configure(text=self._tr("check.dotfiles"))
        self._start_btn.configure(text=self._tr("btn.start"))
        self._stop_btn.configure(text=self._tr("btn.stop"))
        self._export_btn.configure(text=self._tr("btn.export"))
        self._preview_toggle_btn.configure(text=self._tr("btn.preview"))

        # Source & drives
        self._source_label.configure(text=self._tr("label.source"))
        self._select_all_cb.configure(text=self._tr("check.all_drives"))
        self._refresh_drives_btn.configure(text=self._tr("btn.refresh_drives"))
        self._pick_folder_btn.configure(text=self._tr("btn.pick_folder"))
        self._clear_folder_btn.configure(text=self._tr("btn.clear_folder"))
        if self._custom_folder is not None:
            self._update_custom_folder_label()
        for drive, cb in zip(self._drives_info, self._drive_checkboxes):
            cb.configure(text=drive.localized_display_name(self._lang))

        # Exclusions
        self._excl_title_label.configure(text=self._tr("label.exclusions"))
        self._excl_all_cb.configure(text=self._tr("check.excl_all"))
        self._excl_system_cb.configure(text=self._tr("check.excl_system"))
        self._excl_windows_cb.configure(text=self._tr("check.excl_windows"))
        self._excl_programs_cb.configure(text=self._tr("check.excl_programs"))
        self._excl_thumbs_cb.configure(text=self._tr("check.excl_thumbs"))

        # Advanced filters & min size
        self._custom_excl_label.configure(text=self._tr("label.custom_excl"))
        self._custom_excl_entry.configure(placeholder_text=self._tr("placeholder.custom_excl"))
        self._custom_ext_label.configure(text=self._tr("label.extensions"))
        self._custom_ext_entry.configure(placeholder_text=self._tr("placeholder.extensions"))
        self._min_size_label.configure(text=self._tr("label.min_size"))

        if preserved_size is None:
            preserved_size = _resolve_size_key_or_custom(self._min_size_var.get())
        preset_key, raw_size = preserved_size
        self._min_size_combo.configure(
            values=[self._tr(k) for _, k in _SIZE_PRESET_SPECS]
        )
        if preset_key:
            self._min_size_var.set(self._tr(dict(_SIZE_PRESET_SPECS)[preset_key]))
        else:
            self._min_size_var.set(raw_size)

        # Filter entry
        self._filter_entry.configure(placeholder_text=self._tr("placeholder.filter"))

        # Table headers & rows
        self._update_heading_indicators()
        self._rebuild_table(preserve_selection=True)

        # Preview panel
        self._preview_title_label.configure(text=self._tr("preview.title"))
        self._refresh_preview_language()

        # Context menu
        self._context_menu.entryconfigure(0, label=self._tr("ctx.open_explorer"))
        self._context_menu.entryconfigure(1, label=self._tr("ctx.open_file"))
        self._context_menu.entryconfigure(2, label=self._tr("ctx.properties"))
        self._context_menu.entryconfigure(4, label=self._tr("ctx.copy_path"))
        self._context_menu.entryconfigure(6, label=self._tr("ctx.unhide"))

        # Status bar, update controls & counts
        self._auto_updates_cb.configure(text=self._tr("check.auto_updates"))
        self._check_updates_btn.configure(text=self._tr("btn.check_updates"))
        self._render_status()
        self._update_counts_label()

    def _set_status(self, key: str, **kwargs: object) -> None:
        self._status_state = (key, dict(kwargs))
        self._render_status()

    def _render_status(self) -> None:
        key, kwargs = self._status_state
        self._status_label.configure(text=self._tr(key, **kwargs))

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

    def _update_custom_folder_label(self) -> None:
        if self._custom_folder is None:
            return
        display = (
            self._custom_folder
            if len(self._custom_folder) <= 48
            else f"...{self._custom_folder[-45:]}"
        )
        self._custom_folder_label.configure(
            text=self._tr("label.selected_folder", path=display)
        )

    def _choose_custom_folder(self) -> None:
        if self._is_scanning:
            return
        folder = filedialog.askdirectory(title=self._tr("dlg.pick_folder_title"))
        if not folder:
            return
        self._custom_folder = os.path.normpath(folder)
        self._update_custom_folder_label()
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
            custom_excluded_folders=parse_csv_tokens(self._custom_excl_entry.get()),
        )

    def _refresh_drives(self) -> None:
        previous_state = {letter: var.get() for letter, var in self._drive_vars.items()}
        for cb in self._drive_checkboxes:
            cb.destroy()
        self._drive_checkboxes.clear()
        self._drive_vars.clear()

        self._drives_info = list_active_drives()
        for idx, drive in enumerate(self._drives_info):
            default_checked = previous_state.get(drive.letter, self._select_all_var.get())
            var = ctk.BooleanVar(value=default_checked)
            cb = ctk.CTkCheckBox(
                self._drives_container,
                text=drive.localized_display_name(self._lang),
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
        text = self._tr(
            "counts.summary",
            scanned=f"{self._scanned_count:,}".replace(",", " "),
            matches=f"{self._matches_count:,}".replace(",", " "),
            total=format_size(self._total_bytes, lang=self._lang),
        )
        self._counts_label.configure(text=text)

    def _start_scan(self) -> None:
        if self._is_scanning:
            return

        if self._custom_folder is not None:
            roots = [self._custom_folder]
        else:
            roots = self._selected_drives()
            if not roots:
                messagebox.showwarning(
                    self._tr("dlg.no_drives_title"),
                    self._tr("dlg.no_drives_msg"),
                )
                return

        self._all_items.clear()
        self._row_items.clear()
        self._tree.delete(*self._tree.get_children())
        self._reset_preview("empty_prompt")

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
        self._set_status("status.starting")

        mode = self._current_mode
        include_dotfiles = self._dotfiles_var.get()
        exclusions = self._current_exclusions()
        custom_exts = parse_csv_tokens(self._custom_ext_entry.get(), as_extensions=True)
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
            self._set_status("status.stopping")

    def _poll_queue(self) -> None:
        finished = False
        filter_text = self._filter_entry.get().strip().casefold()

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
                    self._set_status("status.scanning", path=display_path)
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
                self._set_status("status.stopped" if cancelled else "status.done")
                self._update_counts_label()

        if not finished and self._is_scanning:
            self.after(50, self._poll_queue)

    @staticmethod
    def _item_matches_filter(item: FoundItem, filter_text: str) -> bool:
        return filter_text in item.name.casefold() or filter_text in item.path.casefold()

    def _insert_tree_item(self, item: FoundItem) -> str:
        values = (
            item.name,
            self._tr("kind.folder" if item.is_dir else "kind.file"),
            item.path,
            format_size(item.size_bytes, lang=self._lang),
            format_timestamp(item.modified_ts),
        )
        iid = self._tree.insert("", "end", values=values)
        self._row_items[iid] = item
        return iid

    def _sort_by_column(self, col_id: str) -> None:
        if self._sort_col == col_id:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = col_id
            self._sort_reverse = False

        self._update_heading_indicators()
        self._rebuild_table(preserve_selection=True)

    def _update_heading_indicators(self) -> None:
        arrow = " ▼" if self._sort_reverse else " ▲"
        for col_id, title_key, _w, _a in _COLUMN_SPECS:
            title = self._tr(title_key)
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

    def _rebuild_table(self, preserve_selection: bool = False) -> None:
        selected_path: str | None = None
        if preserve_selection:
            current = self._get_selected_item()
            if current is not None:
                selected_path = current.path

        filter_text = self._filter_entry.get().strip().casefold()
        items = [
            item
            for item in self._all_items
            if not filter_text or self._item_matches_filter(item, filter_text)
        ]
        items.sort(key=self._sort_key, reverse=self._sort_reverse)

        self._tree.delete(*self._tree.get_children())
        self._row_items.clear()
        reselect_iid: str | None = None
        for item in items:
            iid = self._insert_tree_item(item)
            if selected_path is not None and item.path == selected_path:
                reselect_iid = iid

        if reselect_iid is not None:
            self._tree.selection_set(reselect_iid)
            self._tree.focus(reselect_iid)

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
    def _reset_preview(self, state_key: str, **meta_kwargs: object) -> None:
        self._preview_state = (state_key, dict(meta_kwargs))
        self._preview_image_label._label.configure(image="")
        self._preview_image_label.configure(image=None, text=self._tr(f"preview.{state_key}"))
        self._current_ctk_image = None
        self._render_preview_meta()

    def _render_preview_meta(self) -> None:
        state_key, data = self._preview_state
        if state_key == "empty_prompt":
            self._preview_meta_label.configure(text="")
        elif state_key == "non_image":
            self._preview_meta_label.configure(
                text=self._tr(
                    "preview.meta_basic",
                    name=data["name"],
                    size=format_size(data["size_bytes"], lang=self._lang),
                )
            )
        elif state_key == "loading":
            self._preview_meta_label.configure(
                text=self._tr("preview.meta_loading", name=data["name"])
            )
        elif state_key in ("folder_empty", "load_error"):
            self._preview_meta_label.configure(
                text=self._tr("preview.meta_loading", name=data["name"])
            )
        elif state_key == "ok":
            prefix = self._tr("preview.from_folder_prefix") if data["from_folder"] else ""
            self._preview_meta_label.configure(
                text=self._tr(
                    "preview.meta_image",
                    prefix=prefix,
                    name=data["name"],
                    width=data["width"],
                    height=data["height"],
                    size=format_size(data["size_bytes"], lang=self._lang),
                )
            )

    def _refresh_preview_language(self) -> None:
        state_key, _ = self._preview_state
        if state_key != "ok":
            self._preview_image_label.configure(text=self._tr(f"preview.{state_key}"))
        self._render_preview_meta()

    def _on_tree_select(self, _event: tk.Event[Any] | None = None) -> None:
        if not self._preview_visible:
            return
        item = self._get_selected_item()
        if item is None:
            self._reset_preview("empty_prompt")
            return

        self._preview_request_id += 1
        req_id = self._preview_request_id

        if not item.is_dir and not is_image_filename(item.name):
            self._reset_preview("non_image", name=item.name, size_bytes=item.size_bytes)
            return

        self._reset_preview("loading", name=item.name)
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
            self._preview_queue.put((req_id, "folder_empty", (item.name,)))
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
            self._preview_queue.put((req_id, "load_error", (Path(target_path).name,)))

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
                self._preview_state = (
                    "ok",
                    {
                        "name": filename,
                        "width": orig_w,
                        "height": orig_h,
                        "size_bytes": file_size,
                        "from_folder": from_folder,
                    },
                )
                self._render_preview_meta()
            else:
                (filename,) = payload
                self._reset_preview(status, name=filename)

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
            messagebox.showerror(
                self._tr("dlg.error_title"),
                self._tr("dlg.explorer_error_msg", error=exc),
            )

    def _open_selected_file(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        try:
            open_file(item.path)
        except OSError as exc:
            messagebox.showerror(
                self._tr("dlg.open_error_title"),
                self._tr("dlg.open_error_msg", error=exc),
            )

    def _show_selected_properties(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        if not show_file_properties(item.path):
            messagebox.showerror(
                self._tr("dlg.error_title"),
                self._tr("dlg.props_error_msg"),
            )

    def _copy_selected_path(self) -> None:
        item = self._get_selected_item()
        if item is None:
            return
        self.clipboard_clear()
        self.clipboard_append(item.path)
        self._set_status("status.copied", path=item.path)

    def _unhide_selected_item(self) -> None:
        iid, item = self._get_selected_iid_and_item()
        if iid is None or item is None:
            return

        confirmed = messagebox.askyesno(
            self._tr("dlg.confirm_title"),
            self._tr("dlg.unhide_confirm_msg", path=item.path),
        )
        if not confirmed:
            return

        try:
            unhide_item(item.path)
        except (PermissionError, OSError) as exc:
            messagebox.showerror(
                self._tr("dlg.access_error_title"),
                self._tr("dlg.unhide_error_msg", error=exc),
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
        self._set_status("status.unhidden", name=item.name)
        self._reset_preview("empty_prompt")

    def _export_results(self) -> None:
        if not self._all_items:
            return

        filter_text = self._filter_entry.get().strip().casefold()
        items_to_export = [
            item
            for item in self._all_items
            if not filter_text or self._item_matches_filter(item, filter_text)
        ]
        if not items_to_export:
            messagebox.showinfo(
                self._tr("dlg.no_export_title"),
                self._tr("dlg.no_export_msg"),
            )
            return

        dest = filedialog.asksaveasfilename(
            title=self._tr("dlg.export_title"),
            defaultextension=".csv",
            filetypes=[
                (self._tr("dlg.export_csv_filter"), "*.csv"),
                (self._tr("dlg.export_txt_filter"), "*.txt"),
            ],
        )
        if not dest:
            return

        try:
            if Path(dest).suffix.lower() == ".txt":
                export_to_txt(dest, items_to_export, lang=self._lang)
            else:
                export_to_csv(dest, items_to_export, lang=self._lang)
            self._set_status("status.exported", path=dest)
        except OSError as exc:
            messagebox.showerror(
                self._tr("dlg.export_error_title"),
                self._tr("dlg.export_error_msg", error=exc),
            )

    def _build_current_config(self) -> AppConfig:
        preset_key, raw_size = _resolve_size_key_or_custom(self._min_size_var.get())
        return AppConfig(
            language=self._lang,
            mode=self._current_mode.value,
            include_dotfiles=self._dotfiles_var.get(),
            exclude_system=self._excl_system_var.get(),
            exclude_windows=self._excl_windows_var.get(),
            exclude_programs=self._excl_programs_var.get(),
            exclude_thumbs_db=self._excl_thumbs_var.get(),
            custom_excluded_folders=self._custom_excl_entry.get(),
            custom_extensions=self._custom_ext_entry.get(),
            min_size_filter=preset_key if preset_key else raw_size,
            preview_visible=self._preview_visible,
            window_geometry=self.geometry(),
            check_updates_on_startup=self._auto_updates_var.get(),
            skipped_update_version=self._skipped_update_version,
        )

    # --- Update Checker ---
    def _trigger_update_check(self, manual: bool = False) -> None:
        if self._update_checking:
            return
        self._update_checking = True
        if manual:
            self._check_updates_btn.configure(state="disabled")
            self._set_status("update.checking_status")

        current_ver = self._version

        def worker() -> None:
            result = check_for_updates(current_ver)
            self._update_queue.put((manual, result))

        threading.Thread(target=worker, daemon=True).start()
        self.after(80, self._poll_update_queue)

    def _poll_update_queue(self) -> None:
        try:
            manual, result = self._update_queue.get_nowait()
        except queue.Empty:
            if self._update_checking:
                self.after(80, self._poll_update_queue)
            return

        self._update_checking = False
        self._check_updates_btn.configure(state="normal")
        if manual:
            self._set_status("status.ready")

        if result.update is not None:
            if manual or result.update.version != self._skipped_update_version:
                UpdateDialog(
                    parent=self,
                    current_version=self._version,
                    update=result.update,
                    lang=self._lang,
                    icon_path=self._icon_path,
                    on_skip=self._on_skip_update_version,
                )
            return

        if not manual:
            return

        if result.error is not None:
            messagebox.showerror(
                self._tr("update.error_title"),
                self._tr("update.error_msg", error=result.error),
            )
        else:
            messagebox.showinfo(
                self._tr("update.up_to_date_title"),
                self._tr("update.up_to_date_msg", version=self._version),
            )

    def _on_skip_update_version(self, version: str) -> None:
        self._skipped_update_version = version
        save_config(self._build_current_config())

    def _on_close(self) -> None:
        self._stop_event.set()
        save_config(self._build_current_config())
        self.destroy()
