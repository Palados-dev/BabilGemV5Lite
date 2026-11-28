# -*- coding: utf-8 -*-
"""
Tower of Babel - Main Application Window and UI Orchestrator
Houses the frameless main window, custom titlebar, responsive sidebar,
page routing engine, dynamic attribute resolver, and theme management.
"""

import sys
import time
import os
import re
import html
import importlib
import threading
import ctypes
import keyboard

import PySide6.QtCore as QtCore
from PySide6.QtCore import Qt, QTimer, QThread, Signal, Slot, QPoint, QRect, QEvent, QSize
from PySide6.QtGui import (
    QIcon, QFont, QColor, QPainter, QPen, QBrush, QImage, QPixmap, QCursor,
    QTextCursor, QTextCharFormat, QColorConstants, QFontDatabase, QPainterPath,
    QLinearGradient, QFontMetrics
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QLabel, QPushButton, QComboBox, QDoubleSpinBox,
    QScrollArea, QSlider, QCheckBox, QTextEdit, QStackedWidget,
    QGraphicsOpacityEffect, QFileDialog, QDialog, QGraphicsDropShadowEffect,
    QListWidget, QListWidgetItem, QColorDialog, QSpinBox, QLineEdit, QSizePolicy,
    QSizeGrip, QStyledItemDelegate, QStyleOptionComboBox, QStyle,
    QButtonGroup, QRadioButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QProgressBar
)

import state
import config
import theme
from locales import tr, STRINGS
from ui.logger import log_sys
from ui.overlays import OverlayNotification
from ui.titlebar import CustomTitleBar, CustomDialog
import core.input_sim as input_sim
import core.translation as trans_mod

# Re-exports from styles
from ui.styles import (
    get_qss, colorize_log_line, generate_slider_safe_zone_qss,
    get_current_theme_colors, update_theme_colors, C
)

# Re-exports from components
from ui.components import (
    BasePage, METHOD_TO_PAGE_MAP, MinimapCanvas, FormatItemDelegate, FormatColorComboBox,
    get_format_colors, get_format_type_from_text, LunaGameDropZone,
    MouseWheelControlFilter, ModelDeleteConfirmDialog, RegionSelector,
    select_region, set_and_save_region,
    get_key_display_name, switch_profile_by_id, toggle_translation_engine,
    toggle_auto_hide, toggle_bg_clean, toggle_input_lock, toggle_auto_mode
)

# Lazy page import specs: only dashboard and logs are constructed on boot.
_PAGE_SPECS = {
    "dashboard": ("ui.pages.dashboard_page", "DashboardPage"),
    "settings": ("ui.pages.settings_page", "SettingsPage"),
    "appearance": ("ui.pages.appearance_page", "AppearancePage"),
    "lunahook": ("ui.pages.lunahook_page", "LunaHookPage"),
    "textractor": ("ui.pages.lunahook_page", "LunaHookPage"),
    "anime4k": ("ui.pages.anime4k_page", "Anime4KPage"),
    "livesub": ("ui.pages.livesub_page", "LiveSubPage"),
    "keybinds": ("ui.pages.keybinds_page", "KeybindsPage"),
    "tools": ("ui.pages.tools_page", "ToolsPage"),
    "logs": ("ui.pages.logs_page", "LogsPage"),
}
_PAGE_CLASS_BY_NAME = {cls_name: mod_path for mod_path, cls_name in _PAGE_SPECS.values()}

__all__ = [
    "BabilApp",
    "get_qss",
    "colorize_log_line",
    "generate_slider_safe_zone_qss",
    "get_current_theme_colors",
    "update_theme_colors",
    "C",
    "BasePage",
    "METHOD_TO_PAGE_MAP",
    "MinimapCanvas",
    "FormatItemDelegate",
    "FormatColorComboBox",
    "get_format_colors",
    "get_format_type_from_text",
    "LunaGameDropZone",
    "MouseWheelControlFilter",
    "ModelDeleteConfirmDialog",
    "RegionSelector",
    "select_region",
    "set_and_save_region",
    "DashboardPage",
    "SettingsPage",
    "AppearancePage",
    "LunaHookPage",
    "Anime4KPage",
    "LiveSubPage",
    "KeybindsPage",
    "ToolsPage",
    "LogsPage",
    "get_key_display_name",
    "switch_profile_by_id",
    "toggle_translation_engine",
    "toggle_auto_hide",
    "toggle_bg_clean",
    "toggle_input_lock",
    "toggle_auto_mode",
]


class BabilApp(QMainWindow):
    """
    Main application window orchestrator.
    Manages navigation, frameless titlebar, theme switching, and coordinates all sub-pages.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tower of Babel v5.0")
        self.resize(1180, 760)
        self.setMinimumSize(980, 620)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        # On Windows 11+, native DWM rounded corners avoid CPU UpdateLayeredWindow repaints.
        self._use_translucent = not (sys.platform == "win32" and sys.getwindowsversion().build >= 22000)
        if self._use_translucent:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.all_cards = []

        # Apply active theme on launch
        branch = getattr(state, "theme_branch", "dark")
        preset = getattr(state, "theme_preset", "default_dark")
        custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
        update_theme_colors(theme.get_resolved_theme(branch, preset, custom_map))
        self.setStyleSheet(get_qss(C, translucent_main=self._use_translucent))

        # Central Root Container
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        central_layout = QVBoxLayout(self.central_widget)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        # Root Frame with theme borders and rounded corners
        self.root_frame = QFrame(self.central_widget)
        self.root_frame.setObjectName("AppRootFrame")
        central_layout.addWidget(self.root_frame)

        self.root_layout = QVBoxLayout(self.root_frame)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)

        # Global Mouse Wheel filter for controls
        self.wheel_filter = MouseWheelControlFilter(self)
        app_inst = QApplication.instance()
        if app_inst:
            app_inst.installEventFilter(self.wheel_filter)

        # 1. Custom Frameless Title Bar
        self.title_bar = CustomTitleBar(self)
        self.title_bar.apply_theme(C)
        self.root_layout.addWidget(self.title_bar)

        # 2. Main Body (Sidebar + Pages)
        self.body_widget = QWidget()
        self.main_layout = QHBoxLayout(self.body_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self._build_sidebar()

        self.pages_stack = QStackedWidget()
        self.main_layout.addWidget(self.pages_stack, 1)

        self.root_layout.addWidget(self.body_widget, 1)

        # 3. Size Grip for bottom-right resizing
        self.size_grip = QSizeGrip(self.root_frame)
        self.size_grip.setFixedSize(16, 16)

        # Shared log history and hotkey state
        self.raw_sys_logs = []
        self.raw_ocr_logs = []
        self.raw_trans_logs = []
        self._listening_action_in_progress = False
        self.quick_toggles = {}
        self.lunahook_log_entries = []
        self.bind_btns = {}
        self.hf_download_widgets = {}
        self.ex_key_btns = {}

        # Page registry: build only Dashboard and Logs at boot; all other pages load lazily on first visit.
        self.pages = {}
        self._ensure_page("dashboard")
        self._ensure_page("logs")

        # Initial setups
        self.apply_keybindings()
        self.show_page("dashboard")
        self.retranslate_ui()
        self._apply_dwm_corner_preference()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._on_refresh_timer)
        self.refresh_timer.start(2000)

    def _apply_dwm_corner_preference(self):
        """Applies Windows 11 native DWM rounded corners when translucent window mode is disabled."""
        if getattr(self, "_use_translucent", True) or sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            pref = 1 if self.isMaximized() else 2  # DWMWCP_DONOTROUND=1, DWMWCP_ROUND=2
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(pref)), 4)
        except Exception:
            pass

    def _on_refresh_timer(self):
        """Skips periodic dashboard polling while the main window is hidden or minimized."""
        if not self.isVisible() or self.isMinimized():
            return
        self.refresh_dashboard()

    def _ensure_page(self, name):
        """Lazily imports, constructs, themes, and registers a page widget on demand."""
        canonical = "lunahook" if name == "textractor" else name
        if canonical in self.pages:
            if name == "textractor" and "textractor" not in self.pages:
                self.pages["textractor"] = self.pages["lunahook"]
            return self.pages[canonical]

        spec = _PAGE_SPECS.get(canonical)
        if not spec:
            return None

        mod_path, cls_name = spec
        mod = importlib.import_module(mod_path)
        page_cls = getattr(mod, cls_name)
        page_inst = page_cls(main_window=self)
        self.pages[canonical] = page_inst
        if canonical == "lunahook":
            self.pages["textractor"] = page_inst
        self.pages_stack.addWidget(page_inst)

        # Sync only the newly instantiated page without triggering sibling lazy pages
        if canonical not in ("dashboard", "logs"):
            if hasattr(page_inst, "apply_theme") and callable(page_inst.apply_theme):
                page_inst.apply_theme(C)
            if hasattr(page_inst, "retranslate_ui"):
                page_inst.retranslate_ui()
            if canonical in ("tools", "lunahook", "settings"):
                self._update_dynamic_theme_styles()
            if canonical in ("settings", "tools", "livesub", "lunahook"):
                self._sync_settings()
        return page_inst

    def __getattr__(self, name):
        """Resolve attributes and methods dynamically across child pages and proxy maps."""
        if "pages" in self.__dict__:
            # 1. Search instantiated pages for direct attributes or class methods (deduplicated)
            seen_ids = set()
            for page in self.pages.values():
                pid = id(page)
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                if name in page.__dict__ or hasattr(type(page), name):
                    return getattr(page, name)

        # 2. Check METHOD_TO_PAGE_MAP for dynamic proxy dispatch (lazy-builds page when called)
        if name in METHOD_TO_PAGE_MAP:
            target_page_name = METHOD_TO_PAGE_MAP[name]
            def dynamic_proxy(*args, **kwargs):
                page_inst = self.pages.get(target_page_name) or self._ensure_page(target_page_name)
                if page_inst is not None and hasattr(page_inst, name):
                    return getattr(page_inst, name)(*args, **kwargs)
                raise AttributeError(f"Page '{target_page_name}' does not implement method '{name}'")
            return dynamic_proxy

        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    @property
    def listening_action_in_progress(self):
        """Returns whether a key listening action is currently active in KeybindsPage."""
        if "keybinds" in getattr(self, "pages", {}):
            return self.pages["keybinds"].listening_action_in_progress
        return getattr(self, "_listening_action_in_progress", False)

    @listening_action_in_progress.setter
    def listening_action_in_progress(self, val):
        self._listening_action_in_progress = val
        if "keybinds" in getattr(self, "pages", {}):
            self.pages["keybinds"].listening_action_in_progress = val

    # --- Public Delegation Methods ---
    def refresh_dashboard(self):
        """Delegates dashboard status refresh."""
        if "dashboard" in self.pages:
            return self.pages["dashboard"].refresh_dashboard()

    def populate_keybinds(self):
        """Delegates keybinding UI population."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].populate_keybinds()

    def apply_keybindings(self):
        """Registers hotkeys and system hooks without requiring KeybindsPage UI."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].apply_keybindings()
        from ui.components.actions import apply_configured_keybindings
        apply_configured_keybindings(self)

    def start_listen_global(self, *args, **kwargs):
        """Delegates global key listening."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].start_listen_global(*args, **kwargs)

    def start_listen_profile(self, *args, **kwargs):
        """Delegates profile key listening."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].start_listen_profile(*args, **kwargs)

    def start_listen_sim(self, *args, **kwargs):
        """Delegates simulation key listening."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].start_listen_sim(*args, **kwargs)

    def listen_hook(self, *args, **kwargs):
        """Delegates raw key hook listener."""
        if "keybinds" in self.pages:
            return self.pages["keybinds"].listen_hook(*args, **kwargs)

    def append_sys(self, text):
        """Appends a system log line and updates UI log views."""
        if "logs" in self.pages:
            return self.pages["logs"].append_sys(text)

    def append_ocr(self, text):
        """Appends an OCR log line and updates UI log views."""
        if "logs" in self.pages:
            return self.pages["logs"].append_ocr(text)

    def append_trans(self, text):
        """Appends a translation log line and updates UI log views."""
        if "logs" in self.pages:
            return self.pages["logs"].append_trans(text)

    def update_ocr_count(self, count):
        """Updates the OCR scan counter across dashboard and logs."""
        if "logs" in self.pages:
            return self.pages["logs"].update_ocr_count(count)

    def update_trans_count(self, count):
        """Updates the translation counter across dashboard and logs."""
        if "logs" in self.pages:
            return self.pages["logs"].update_trans_count(count)

    def _update_vram_status_ui(self):
        """Updates the local VRAM loaded model status badge."""
        if "tools" in self.pages:
            return self.pages["tools"]._update_vram_status_ui()

    def refresh_local_models_ui(self):
        """Refreshes the local model list and download status."""
        if "tools" in self.pages:
            return self.pages["tools"].refresh_local_models_ui()

    def on_purge_local_vram(self):
        """Purges active local LLM from GPU VRAM."""
        if "tools" in self.pages:
            return self.pages["tools"].on_purge_local_vram()
        from core.local_llm_engine import get_local_engine
        get_local_engine().unload_model()
        if getattr(state, "overlay_instance", None):
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_vram_purged")))

    def on_purge_all_vram(self):
        """Purges all loaded GPU models (Local LLM, RapidOCR, LaMa, AOT-GAN, and PyAnime4K)."""
        try:
            from core.local_llm_engine import get_local_engine
            get_local_engine().unload_model()
        except Exception:
            pass
        try:
            from core.ocr_engine import release_ocr_and_inpaint_vram
            release_ocr_and_inpaint_vram()
        except Exception:
            pass
        try:
            from core.pyanime4k_service import unload_pyanime4k
            unload_pyanime4k()
        except Exception:
            pass
        self._update_vram_status_ui()
        self.refresh_dashboard()
        if getattr(state, "overlay_instance", None):
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_vram_purged")))

    def refresh_anime4k_hotkey_labels(self):
        """Refreshes hotkey status labels for Anime4K scaler."""
        if "anime4k" in self.pages:
            return self.pages["anime4k"].refresh_anime4k_hotkey_labels()

    def populate_anime4k_windows(self):
        """Populates active window candidates for Anime4K scaler."""
        if "anime4k" in self.pages:
            return self.pages["anime4k"].populate_anime4k_windows()

    def refresh_lunahook_shortcut_btn(self):
        """Refreshes hotkey button text on LunaHook page."""
        if "lunahook" in self.pages:
            return self.pages["lunahook"].refresh_lunahook_shortcut_btn()

    def populate_lunahook_dual_settings(self):
        """Populates dual translation stream selectors."""
        if "lunahook" in self.pages:
            return self.pages["lunahook"].populate_lunahook_dual_settings()

    def populate_lunahook_regex_table(self):
        """Populates regex replacement rule table."""
        if "lunahook" in self.pages:
            return self.pages["lunahook"].populate_lunahook_regex_table()

    def populate_textractor_processes(self):
        """Populates active processes in Textractor attach combo."""
        if "lunahook" in self.pages:
            return self.pages["lunahook"].populate_textractor_processes()

    def update_trans_preview(self):
        """Updates the font styling preview box."""
        if "tools" in self.pages:
            return self.pages["tools"].update_trans_preview()

    def toggle_engine_service(self):
        """Toggles translation engine backend service."""
        page = self.pages.get("tools") or self._ensure_page("tools")
        if page:
            return page.toggle_engine_service()

    def toggle_local_model_vram(self):
        """Loads or unloads the active local LLM."""
        page = self.pages.get("tools") or self._ensure_page("tools")
        if page:
            return page.toggle_local_model_vram()

    def trigger_input_lock(self):
        """Toggles global mouse/keyboard input lock."""
        toggle_input_lock()

    def retranslate_ui(self):
        """Retranslates sidebar navigation and dispatches retranslation to instantiated pages."""
        nav_keys = [
            ("dashboard",  "nav_dashboard",  "tt_nav_dashboard"),
            ("settings",   "nav_settings",   "tt_nav_settings"),
            ("keybinds",   "nav_keybinds",   "tt_nav_keybinds"),
            ("tools",      "nav_translate",  "tt_nav_translate"),
            ("lunahook",   "nav_lunahook",   "tt_nav_lunahook"),
            ("anime4k",    "nav_anime4k",    "tt_nav_anime4k"),
            ("livesub",    "nav_livesub",    "tt_nav_livesub"),
            ("logs",       "nav_logs",       "tt_nav_logs"),
            ("appearance", "nav_appearance", "tt_nav_appearance"),
        ]
        for name, key, tt_key in nav_keys:
            if name in getattr(self, "nav_buttons", {}):
                self.nav_buttons[name].setText(f"  {tr(key)}")
                self.nav_buttons[name].setToolTip(tr(tt_key))

        if hasattr(self, "sidebar_vram_purge_btn"):
            self.sidebar_vram_purge_btn.setText(tr("btn_sidebar_purge_vram"))
            self.sidebar_vram_purge_btn.setToolTip(tr("tt_purge_local_vram"))

        seen_ids = set()
        for page in getattr(self, "pages", {}).values():
            pid = id(page)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            if hasattr(page, "retranslate_ui"):
                page.retranslate_ui()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "size_grip") and self.size_grip:
            self.size_grip.move(self.width() - 18, self.height() - 18)
            self.size_grip.setVisible(not self.isMaximized())

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            if hasattr(self, "title_bar") and self.title_bar:
                self.title_bar.update_maximize_button()
                self.title_bar.apply_theme(C)
            self._update_window_frame_style()
            if hasattr(self, "size_grip") and self.size_grip:
                self.size_grip.setVisible(not self.isMaximized())
        super().changeEvent(event)

    def _update_window_frame_style(self):
        if hasattr(self, "root_frame") and self.root_frame:
            is_max = self.isMaximized()
            self.root_frame.setProperty("maximized", "true" if is_max else "false")
            self.root_frame.style().unpolish(self.root_frame)
            self.root_frame.style().polish(self.root_frame)
        if hasattr(self, "sidebar") and self.sidebar:
            is_max = self.isMaximized()
            self.sidebar.setProperty("maximized", "true" if is_max else "false")
            self.sidebar.style().unpolish(self.sidebar)
            self.sidebar.style().polish(self.sidebar)
        self._apply_dwm_corner_preference()

    def closeEvent(self, event):
        try:
            import config
            config.save_config()
        except Exception:
            pass

        try:
            keyboard.unhook_all()
            # Release commonly stuck keys
            for key in ['ctrl', 'left ctrl', 'right ctrl', 'alt', 'left alt', 'right alt', 'shift', 'left shift', 'right shift']:
                try: keyboard.release(key)
                except: pass
        except Exception:
            pass
            
        try:
            trans_mod.stop_google(force=True)
        except Exception:
            pass

        try:
            from core.local_llm_engine import get_local_engine
            get_local_engine().unload_model()
        except Exception:
            pass

        try:
            from core.ocr_engine import release_ocr_and_inpaint_vram
            release_ocr_and_inpaint_vram()
        except Exception:
            pass

        try:
            from core.pyanime4k_service import unload_pyanime4k
            unload_pyanime4k()
        except Exception:
            pass

        try:
            box_svc = getattr(state, "box_overlay_instance", None)
            if box_svc is not None and hasattr(box_svc, "stop"):
                box_svc.stop()
        except Exception:
            pass

        try:
            import core.anime4k_service as a4k
            a4k.stop_magpie()
        except Exception:
            pass
            
        event.accept()

    def _build_sidebar(self):
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(200)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 16)
        sidebar_layout.setSpacing(4)
        
        # Logo
        logo_layout = QHBoxLayout()
        text_layout = QVBoxLayout()
        title = QLabel("Tower of Babel")
        title.setFont(QFont("Segoe UI", 15, QFont.Bold))
        title.setStyleSheet(f"color: {C['text']}; letter-spacing: 0.3px;")
        self.sidebar_title_lbl = title
        version = QLabel("v5 Lite")
        version.setStyleSheet(f"color: {C['accent']}; font-size: 11px; font-weight: 600; letter-spacing: 1px;")
        self.sidebar_ver_lbl = version
        text_layout.addWidget(title)
        text_layout.addWidget(version)
        logo_layout.addLayout(text_layout)
        logo_layout.addStretch()
        sidebar_layout.addLayout(logo_layout)
        
        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {C['border']}; margin: 12px 0px;")
        self.sidebar_sep = sep
        sidebar_layout.addWidget(sep)
        
        # Navigation
        self.nav_buttons = {}
        nav_items = [
            ("dashboard",  "nav_dashboard",  "tt_nav_dashboard"),
            ("settings",   "nav_settings",   "tt_nav_settings"),
            ("keybinds",   "nav_keybinds",   "tt_nav_keybinds"),
            ("tools",      "nav_translate",  "tt_nav_translate"),
            ("lunahook",   "nav_lunahook",   "tt_nav_lunahook"),
            ("anime4k",    "nav_anime4k",    "tt_nav_anime4k"),
            ("livesub",    "nav_livesub",    "tt_nav_livesub"),
            ("logs",       "nav_logs",       "tt_nav_logs"),
            ("appearance", "nav_appearance", "tt_nav_appearance"),
        ]
        
        for page_name, key, tt_key in nav_items:
            btn = QPushButton(f"  {tr(key)}")
            btn.setToolTip(tr(tt_key))
            btn.setObjectName("SidebarBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, p=page_name: self.show_page(p))
            sidebar_layout.addWidget(btn)
            self.nav_buttons[page_name] = btn
            
        sidebar_layout.addStretch()
        
        self.sidebar_status_card = QFrame()
        self.sidebar_status_card.setObjectName("SidebarStatusCard")
        self.sidebar_status_card.setStyleSheet(f"""
            QFrame#SidebarStatusCard {{
                background-color: {C['input_bg']};
                border-radius: 8px;
                border: 1px solid {C['border']};
            }}
        """)
        card_layout = QVBoxLayout(self.sidebar_status_card)
        card_layout.setContentsMargins(10, 10, 10, 10)
        card_layout.setSpacing(8)
        
        self.sidebar_status = QLabel("")
        self.sidebar_status.setTextFormat(Qt.RichText)
        self.sidebar_status.setWordWrap(True)
        self.sidebar_status.setStyleSheet("background: transparent; border: none; padding: 0px;")
        card_layout.addWidget(self.sidebar_status)
        
        self.sidebar_status_sep = QFrame()
        self.sidebar_status_sep.setFixedHeight(1)
        self.sidebar_status_sep.setStyleSheet(f"background-color: {C['border']}; border: none;")
        card_layout.addWidget(self.sidebar_status_sep)
        
        self.sidebar_lock_btn = QPushButton("")
        self.sidebar_lock_btn.setObjectName("SidebarLockBtn")
        self.sidebar_lock_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_lock_btn.clicked.connect(self.trigger_input_lock)
        card_layout.addWidget(self.sidebar_lock_btn)
        
        sidebar_layout.addWidget(self.sidebar_status_card)
        
        # Bottom-Left Sidebar VRAM Purge Button
        self.sidebar_vram_purge_btn = QPushButton(tr("btn_sidebar_purge_vram"))
        self.sidebar_vram_purge_btn.setToolTip(tr("tt_purge_local_vram"))
        self.sidebar_vram_purge_btn.setObjectName("SidebarPurgeVramBtn")
        self.sidebar_vram_purge_btn.setCursor(Qt.PointingHandCursor)
        self._apply_sidebar_vram_purge_theme(C)
        self.sidebar_vram_purge_btn.clicked.connect(self.on_purge_all_vram)
        sidebar_layout.addWidget(self.sidebar_vram_purge_btn)
        
        self.main_layout.addWidget(self.sidebar)

    def show_page(self, name):
        if name not in self.pages:
            self._ensure_page(name)
                
        for pname, btn in self.nav_buttons.items():
            target_val = "true" if pname == name else "false"
            if btn.property("active") != target_val:
                btn.setProperty("active", target_val)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            
        if name in self.pages:
            self.pages_stack.setCurrentWidget(self.pages[name])
        if name == "dashboard":
            self.refresh_dashboard()

    def show_main(self): self.show_page("dashboard")

    def show_appearance(self): self.show_page("appearance")

    def show_keybinds(self): self.show_page("keybinds")

    def show_logs(self): self.show_page("logs")

    def show_manual(self): self.show_page("tools")

    def _card(self, parent, title="", icon=""):
        card = QFrame(parent)
        card.setObjectName("Card")
        
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 14)
        card_layout.setSpacing(10)
        
        if title:
            hdr = QWidget()
            hl = QHBoxLayout(hdr)
            hl.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            card.hdr_label = lbl
            card.hdr_icon = icon
            hl.addWidget(lbl)
            hl.addStretch()
            if icon:
                il = QLabel(icon)
                il.setObjectName("CardIcon")
                card.hdr_icon_lbl = il
                hl.addWidget(il)
            else:
                card.hdr_icon_lbl = None
            card_layout.addWidget(hdr)
        else:
            card.hdr_label = None
            card.hdr_icon = ""
            card.hdr_icon_lbl = None
            
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.addWidget(body)
        card.body_layout = body_layout
        return card

    def _apply_sidebar_vram_purge_theme(self, C):
        """Updates the sidebar Purge VRAM button stylesheet for the active theme."""
        if hasattr(self, "sidebar_vram_purge_btn") and self.sidebar_vram_purge_btn:
            self.sidebar_vram_purge_btn.setStyleSheet(f"""
                QPushButton#SidebarPurgeVramBtn {{
                    background-color: {C.get('card', '#1a1d24')};
                    color: {C.get('red', '#ff4d4f')};
                    border: 1px solid {C.get('border', '#333')};
                    border-radius: 6px;
                    padding: 6px 10px;
                    font-size: 11px;
                    font-weight: bold;
                    text-align: center;
                    margin-top: 4px;
                }}
                QPushButton#SidebarPurgeVramBtn:hover {{
                    background-color: {C.get('red', '#ff4d4f')};
                    color: #ffffff;
                    border: 1px solid {C.get('red', '#ff4d4f')};
                }}
            """)

    def apply_theme(self):
        branch = getattr(state, "theme_branch", "dark")
        preset = getattr(state, "theme_preset", "default_dark")
        custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
        
        resolved = theme.get_resolved_theme(branch, preset, custom_map)
        C.update(resolved)
        update_theme_colors(resolved)
        
        # 1. Update Window StyleSheet & Title Bar
        self.setStyleSheet(get_qss(C, translucent_main=getattr(self, "_use_translucent", True)))
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.apply_theme(C)
        self._update_window_frame_style()
        
        # 1.1 Update Open Modals / Dialogs
        if hasattr(self, 'ocr_history_dialog') and self.ocr_history_dialog and self.ocr_history_dialog.isVisible():
            if hasattr(self.ocr_history_dialog, 'apply_theme'):
                self.ocr_history_dialog.apply_theme(C)
        if hasattr(self, 'trans_history_dialog') and self.trans_history_dialog and self.trans_history_dialog.isVisible():
            if hasattr(self.trans_history_dialog, 'apply_theme'):
                self.trans_history_dialog.apply_theme(C)
        if hasattr(self, 'profile_details_dialog') and self.profile_details_dialog and self.profile_details_dialog.isVisible():
            if hasattr(self.profile_details_dialog, 'apply_theme'):
                self.profile_details_dialog.apply_theme(C)
        
        # 1.2 Update Overlay Notification
        if getattr(state, "overlay_instance", None) and hasattr(state.overlay_instance, "apply_theme"):
            state.overlay_instance.apply_theme(C)
        
        # 2. Update Sidebar Logo and Status
        if hasattr(self, "sidebar_title_lbl") and self.sidebar_title_lbl:
            self.sidebar_title_lbl.setStyleSheet(f"color: {C['text']}; letter-spacing: 0.3px;")
        if hasattr(self, "sidebar_ver_lbl") and self.sidebar_ver_lbl:
            self.sidebar_ver_lbl.setStyleSheet(f"color: {C['accent']}; font-size: 11px; font-weight: 600; letter-spacing: 1px;")
        if hasattr(self, "sidebar_sep") and self.sidebar_sep:
            self.sidebar_sep.setStyleSheet(f"background-color: {C['border']}; margin: 12px 0px;")
        if hasattr(self, "sidebar_status_card") and self.sidebar_status_card:
            self.sidebar_status_card.setStyleSheet(f"""
                QFrame#SidebarStatusCard {{
                    background-color: {C['input_bg']};
                    border-radius: 8px;
                    border: 1px solid {C['border']};
                }}
            """)
        if hasattr(self, "sidebar_status_sep") and self.sidebar_status_sep:
            self.sidebar_status_sep.setStyleSheet(f"background-color: {C['border']}; border: none;")
        if hasattr(self, "sidebar_status") and self.sidebar_status:
            self.sidebar_status.setStyleSheet("background: transparent; border: none; padding: 0px;")
        self._apply_sidebar_vram_purge_theme(C)
            
        # 3. Update Dashboard elements
        if hasattr(self, "dash_title_lbl") and self.dash_title_lbl:
            self.dash_title_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")
        if hasattr(self, "dash_engine_label") and self.dash_engine_label:
            self.dash_engine_label.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {C['text']};")
        if hasattr(self, "dash_profile_label") and self.dash_profile_label:
            self.dash_profile_label.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {C['text']};")
        if hasattr(self, "dash_ocr_count") and self.dash_ocr_count:
            self.dash_ocr_count.setStyleSheet(f"color: {C['accent']}; font-size: 28px; font-weight: 700;")
        if hasattr(self, "dash_total_scans_lbl") and self.dash_total_scans_lbl:
            self.dash_total_scans_lbl.setStyleSheet(f"color: {C['text_dim']}; font-size: 12px;")
        if hasattr(self, "dash_region_label") and self.dash_region_label:
            r = state.profiles.get(state.current_profile_id, {}).get("region")
            self.dash_region_label.setStyleSheet(f"color: {C['text_dim'] if r else C['red']}; font-size: 11px;")
        if hasattr(self, "dash_layout_label") and self.dash_layout_label:
            self.dash_layout_label.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; margin-top: 1px;")
        if hasattr(self, "dash_rec_tip") and self.dash_rec_tip:
            self.dash_rec_tip.setStyleSheet(f"color: {C['yellow']}; font-size: 10px; font-weight: 500;")
        if hasattr(self, "dash_rec_btn") and self.dash_rec_btn:
            self.dash_rec_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C['input_bg']};
                    color: {C['yellow']};
                    border: 1px solid {C['yellow']};
                    border-radius: 6px;
                    padding: 3px 8px;
                    font-size: 11px;
                    font-weight: 600;
                }}
                QPushButton:hover {{
                    background-color: {C['yellow']};
                    color: {C['bg']};
                }}
            """)
            
        # 4. Update Logs page headers
        if hasattr(self, "lbl_ocr_title") and self.lbl_ocr_title:
            self.lbl_ocr_title.setStyleSheet(f"color: {C['cyan']}; font-weight: 600; font-size: 14px;")
        if hasattr(self, "lbl_trans_title") and self.lbl_trans_title:
            self.lbl_trans_title.setStyleSheet(f"color: {C['green']}; font-weight: 600; font-size: 14px;")
        if hasattr(self, "lbl_sys_title") and self.lbl_sys_title:
            self.lbl_sys_title.setStyleSheet(f"color: {C['yellow']}; font-weight: 600; font-size: 14px;")
            
        # 5. Update instantiated page titles and shared label styles (lazy pages update in page.apply_theme)
        for title_attr in ["settings_title_lbl", "appearance_title_lbl", "livesub_title_lbl", "kb_title_lbl", "logs_title_lbl", "tools_title_lbl", "anime4k_title_lbl", "textractor_title_lbl"]:
            if hasattr(self, title_attr):
                lbl = getattr(self, title_attr)
                if lbl:
                    lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")

        if hasattr(self, "lbl_ui_lang") and self.lbl_ui_lang:
            self.lbl_ui_lang.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {C['text']};")
            
        # 7. Update Minimap canvas
        if hasattr(self, "dash_minimap") and self.dash_minimap:
            self.dash_minimap.update()
            
        # 8. Refresh sidebar active button highlighting
        for pname, btn in getattr(self, "nav_buttons", {}).items():
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            
        # 9. Re-render all log views with the new theme colors
        if hasattr(self, "sys_log") and self.sys_log:
            self.sys_log.clear()
            for line in getattr(self, "raw_sys_logs", []):
                fmt = colorize_log_line(line)
                if fmt: self.sys_log.append(fmt)
        if hasattr(self, "dash_log") and self.dash_log:
            self.dash_log.clear()
            for line in getattr(self, "raw_sys_logs", []):
                fmt = colorize_log_line(line)
                if fmt: self.dash_log.append(fmt)
        if hasattr(self, "ocr_log") and self.ocr_log:
            self.ocr_log.clear()
            txt_col = C.get("text", "#e2e8f0")
            border_col = C.get("border", "#1e293b")
            muted_col = C.get("text_muted", "#475569")
            cyan_col = C.get("cyan", "#5eead4")
            for ts, lines in getattr(self, "raw_ocr_logs", []):
                escaped_lines = [html.escape(l) for l in lines]
                content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
                entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {cyan_col}; font-size: 11px;">🔍</span> {content}</div>'
                self.ocr_log.append(entry)
        if hasattr(self, "trans_log") and self.trans_log:
            self.trans_log.clear()
            txt_col = C.get("text", "#e2e8f0")
            border_col = C.get("border", "#1e293b")
            muted_col = C.get("text_muted", "#475569")
            green_col = C.get("green", "#34d399")
            for ts, lines in getattr(self, "raw_trans_logs", []):
                escaped_lines = [html.escape(l) for l in lines]
                content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
                entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {green_col}; font-size: 11px;">🌐</span> {content}</div>'
                self.trans_log.append(entry)
                
        # 10. Refresh Keybinds only if KeybindsPage is already instantiated
        if "keybinds" in self.pages and getattr(self.pages["keybinds"], "kb_scroll_layout", None):
            self.pages["keybinds"].populate_keybinds()
            
        self._update_dynamic_theme_styles()
        seen_ids = set()
        for page in getattr(self, "pages", {}).values():
            pid = id(page)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            if hasattr(page, "apply_theme") and callable(page.apply_theme):
                page.apply_theme(C)
        self.update()
        self.refresh_dashboard()
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.sync_theme()

    def sync_box_overlay_ui(self):
        """Synchronize BoxOverlay setting widgets across pages after on-strip edits."""
        for page_key in ("tools", "livesub"):
            page = getattr(self, "pages", {}).get(page_key)
            if page is not None and hasattr(page, "sync_box_overlay_ui"):
                try:
                    page.sync_box_overlay_ui()
                except Exception:
                    pass

    def _update_dynamic_theme_styles(self):
        """
        Dynamically synchronizes theme accent/text/border/background colors on all
        elements that use inline CSS without requiring an application restart.
        """
        # --- 1. Hugging Face Models & Local AI Tools Section ---
        try:
            from core.model_manager import SUPPORTED_MODELS
            for key, widgets in getattr(self, "hf_download_widgets", {}).items():
                mdata = SUPPORTED_MODELS.get(key)
                if not mdata:
                    continue
                name_lbl = widgets.get("name_lbl")
                if name_lbl:
                    name_lbl.setText(f"<b>{mdata['title']}</b> &nbsp; <span style='color:{C['accent']};'>({mdata['size_str']})</span> &nbsp; <span style='color:{C['text_muted']}; font-size:10px;'>[VRAM: {mdata['vram_req']}]</span>")
                desc_lbl = widgets.get("desc_lbl")
                if desc_lbl:
                    desc_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 10px;")
                btn_del = widgets.get("btn_del")
                if btn_del:
                    btn_del.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; color: {C.get('red', '#ff4d4f')}; border: 1px solid {C.get('red', '#ff4d4f')}; font-weight: bold; border-radius: 4px; padding: 4px 8px;")
        except Exception:
            pass

        if hasattr(self, "txt_models_folder") and self.txt_models_folder:
            self.txt_models_folder.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; padding: 4px 8px; background: {C.get('input_bg', '#1e1e1e')}; border-radius: 4px;")
        if hasattr(self, "btn_browse_models") and self.btn_browse_models:
            self.btn_browse_models.setStyleSheet(f"background: {C.get('card', '#252525')}; border: 1px solid {C['border']}; color: {C['text']}; padding: 4px 12px; border-radius: 4px;")
        if hasattr(self, "btn_delete_active_model") and self.btn_delete_active_model:
            self.btn_delete_active_model.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; color: {C.get('red', '#ff4d4f')}; border: 1px solid {C.get('red', '#ff4d4f')}; padding: 4px 12px; border-radius: 4px; font-weight: bold;")
        if hasattr(self, "btn_purge_vram") and self.btn_purge_vram:
            self.btn_purge_vram.setStyleSheet(f"background: {C.get('red', '#ff4d4f')}; color: #ffffff; border: 1px solid {C.get('red_hover', '#d9363e')}; padding: 4px 12px; border-radius: 4px; font-weight: bold;")
        if hasattr(self, "models_list_sep") and self.models_list_sep:
            self.models_list_sep.setStyleSheet(f"background: {C['border']}; margin: 8px 0;")
        if hasattr(self, "custom_model_sep") and self.custom_model_sep:
            self.custom_model_sep.setStyleSheet(f"background: {C['border']}; margin: 8px 0;")
        if hasattr(self, "txt_custom_model_url") and self.txt_custom_model_url:
            self.txt_custom_model_url.setStyleSheet(f"padding: 6px 10px; font-size: 11px; background: {C.get('input_bg', '#1e1e1e')}; border: 1px solid {C['border']}; border-radius: 4px; color: {C['text']};")
        if hasattr(self, "btn_custom_download") and self.btn_custom_download:
            self.btn_custom_download.setStyleSheet(f"background: {C.get('accent', '#3b82f6')}; color: #ffffff; border: none; font-weight: bold; border-radius: 4px; padding: 6px 16px;")
        if hasattr(self, "custom_status_lbl") and self.custom_status_lbl:
            self.custom_status_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 10px;")

        # Re-apply button colors only if ToolsPage is already instantiated
        if "tools" in self.pages:
            tools_p = self.pages["tools"]
            if not getattr(tools_p, "_initial_scan_pending", False) and hasattr(tools_p, "refresh_local_models_ui"):
                tools_p.refresh_local_models_ui()
            if hasattr(tools_p, "_update_vram_status_ui"):
                tools_p._update_vram_status_ui()

        # Text style and appearance
        if hasattr(self, "inpaint_font_spin") and self.inpaint_font_spin:
            self.inpaint_font_spin.setStyleSheet(f"min-height: 24px; min-width: 75px; padding: 2px 6px; font-size: 11.5px; font-weight: bold; color: {C.get('accent', '#a78bfa')};")
        if hasattr(self, "trans_preview_label") and self.trans_preview_label:
            self.trans_preview_label.setStyleSheet(f"background-color: {C.get('card', '#2a2a2a')}; border: 1px solid {C.get('border', '#555')}; padding: 10px; border-radius: 5px; min-height: 80px;")
        if hasattr(self, "disp_sep1") and self.disp_sep1:
            self.disp_sep1.setStyleSheet(f"color: {C['border']}; margin-top: 14px; margin-bottom: 10px;")
        if hasattr(self, "disp_sep_box") and self.disp_sep_box:
            self.disp_sep_box.setStyleSheet(f"color: {C['border']}; margin-top: 12px; margin-bottom: 8px;")
        if hasattr(self, "lbl_box_customization_title") and self.lbl_box_customization_title:
            self.lbl_box_customization_title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {C['accent']}; margin-bottom: 2px;")
        if hasattr(self, "lbl_box_active_hint") and self.lbl_box_active_hint:
            self.lbl_box_active_hint.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-top: 0px; margin-bottom: 8px;")
        if hasattr(self, "lbl_luna_opacity_val") and self.lbl_luna_opacity_val:
            self.lbl_luna_opacity_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 45px;")
        if hasattr(self, "lbl_luna_font_size_val") and self.lbl_luna_font_size_val:
            self.lbl_luna_font_size_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 45px;")
        if hasattr(self, "lbl_trans_stroke_width") and self.lbl_trans_stroke_width:
            self.lbl_trans_stroke_width.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 20px;")
        if hasattr(self, "lbl_hide_delay") and self.lbl_hide_delay:
            self.lbl_hide_delay.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 40px;")
        if hasattr(self, "lbl_screenshot_quality_val") and self.lbl_screenshot_quality_val:
            self.lbl_screenshot_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 40px;")
        if hasattr(self, "lbl_screenshot_speed_val") and self.lbl_screenshot_speed_val:
            self.lbl_screenshot_speed_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 40px;")

        # Legacy box customizer references guarded while ToolsPage uses unified BabilBoxOverlay controls.
        for lbl_name in ("lbl_box_overlay_bg_val", "lbl_box_overlay_txt_val", "lbl_box_overlay_font_val", "lbl_box_overlay_delay_val"):
            lbl_w = getattr(self, lbl_name, None)
            if lbl_w:
                lbl_w.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 45px;")

        # --- 3. LunaHook / Textractor Page Components (only if instantiated) ---
        if "lunahook" in self.pages:
            self.pages["lunahook"]._update_textractor_install_status()
        if hasattr(self, "textractor_install_btn") and self.textractor_install_btn:
            self.textractor_install_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 10px; font-weight: bold; border-radius: 6px; font-size: 11px;")
        if hasattr(self, "lunahook_proc_box") and self.lunahook_proc_box:
            self.lunahook_proc_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_launch_btn") and self.lunahook_launch_btn:
            self.lunahook_launch_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 5px 12px; font-weight: bold; border-radius: 6px; min-height: 28px; font-size: 11.5px;")
        if hasattr(self, "textractor_attach_btn") and self.textractor_attach_btn:
            self.textractor_attach_btn.setStyleSheet(f"background-color: {C.get('green', '#34d399')}; color: black; padding: 4px 14px; font-weight: bold; border-radius: 6px; min-height: 30px; font-size: 12px;")
        if hasattr(self, "textractor_arch_badge") and self.textractor_arch_badge:
            self.textractor_arch_badge.setStyleSheet(f"""
                padding: 3px 8px;
                border-radius: 5px;
                font-size: 11px;
                font-weight: bold;
                background-color: {C.get('card', '#1e293b')};
                border: 1px solid {C.get('border', '#334155')};
                color: {C.get('cyan', '#38bdf8')};
            """)
        if hasattr(self, "lunahook_hooks_box") and self.lunahook_hooks_box:
            self.lunahook_hooks_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "textractor_send_hook_btn") and self.textractor_send_hook_btn:
            self.textractor_send_hook_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 12px; font-weight: bold; border-radius: 6px; min-height: 28px; font-size: 11.5px;")
        if hasattr(self, "lunahook_delay_spin") and self.lunahook_delay_spin:
            self.lunahook_delay_spin.setStyleSheet(f"min-height: 26px; min-width: 90px; padding: 2px 6px; font-size: 11.5px; font-weight: bold; color: {C.get('cyan', '#38bdf8')};")

        preset_btn_style = f"background-color: {C.get('card', '#1e1b4b')}; border: 1px solid {C.get('border', '#334155')}; color: {C.get('text', '#c7d2fe')}; border-radius: 5px; padding: 2px 8px; font-size: 11px; min-height: 24px;"
        for p_btn in ["lunahook_delay_p200", "lunahook_delay_p300", "lunahook_delay_p500"]:
            if hasattr(self, p_btn) and getattr(self, p_btn):
                getattr(self, p_btn).setStyleSheet(preset_btn_style)

        if hasattr(self, "lunahook_delay_hint") and self.lunahook_delay_hint:
            self.lunahook_delay_hint.setStyleSheet(f"font-size: 10.5px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_render_modes_box") and self.lunahook_render_modes_box:
            self.lunahook_render_modes_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_box_panel") and self.lunahook_box_panel:
            self.lunahook_box_panel.setStyleSheet(f"background-color: {C.get('card', '#131824')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "textractor_edit_box_btn") and self.textractor_edit_box_btn:
            self.textractor_edit_box_btn.setStyleSheet(f"background-color: {C.get('card_hover', '#1e293b')}; border: 1px solid {C.get('border', '#334155')}; padding: 4px 14px; font-size: 11.5px; font-weight: bold; border-radius: 6px; min-height: 28px;")
        if hasattr(self, "lunahook_inpaint_panel") and self.lunahook_inpaint_panel:
            self.lunahook_inpaint_panel.setStyleSheet(f"background-color: {C.get('card', '#131824')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_select_region_btn") and self.lunahook_select_region_btn:
            self.lunahook_select_region_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 14px; font-size: 11.5px; font-weight: bold; border-radius: 6px; min-height: 28px;")

        # Dual translation pipeline
        if hasattr(self, "lunahook_dual_enable_cb") and self.lunahook_dual_enable_cb:
            self.lunahook_dual_enable_cb.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C.get('accent', '#7c5cfc')};")
        if hasattr(self, "lunahook_target_word_cb") and self.lunahook_target_word_cb:
            self.lunahook_target_word_cb.setStyleSheet(f"font-size: 11.5px; font-weight: 500; color: {C.get('cyan', '#38bdf8')};")
        if hasattr(self, "lunahook_s1_box") and self.lunahook_s1_box:
            self.lunahook_s1_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_s1_title_lbl") and self.lunahook_s1_title_lbl:
            self.lunahook_s1_title_lbl.setStyleSheet(f"font-size: 11px; font-weight: bold; padding: 2px 8px; border-radius: 4px; background-color: {C.get('card', '#151a26')}; color: {C.get('text', '#f1f5f9')}; border: 1px solid {C.get('border', '#222d42')};")
        if hasattr(self, "lunahook_s1_sub_lbl") and self.lunahook_s1_sub_lbl:
            self.lunahook_s1_sub_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_s1_arrow") and self.lunahook_s1_arrow:
            self.lunahook_s1_arrow.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_mid_arrow") and self.lunahook_mid_arrow:
            self.lunahook_mid_arrow.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_s2_box") and self.lunahook_s2_box:
            self.lunahook_s2_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_s2_title_lbl") and self.lunahook_s2_title_lbl:
            self.lunahook_s2_title_lbl.setStyleSheet(f"font-size: 11px; font-weight: bold; padding: 2px 8px; border-radius: 4px; background-color: {C.get('card', '#151a26')}; color: {C.get('text', '#f1f5f9')}; border: 1px solid {C.get('border', '#222d42')};")
        if hasattr(self, "lunahook_s2_sub_lbl") and self.lunahook_s2_sub_lbl:
            self.lunahook_s2_sub_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_s2_arrow") and self.lunahook_s2_arrow:
            self.lunahook_s2_arrow.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_dual_shortcut_btn") and self.lunahook_dual_shortcut_btn:
            self.lunahook_dual_shortcut_btn.setStyleSheet(f"background-color: {C.get('card', '#1e1b4b')}; border: 1px solid {C.get('border_light', '#6366f1')}; color: {C.get('text', '#c7d2fe')}; font-weight: bold; padding: 4px 12px; border-radius: 6px; font-size: 11.5px; min-height: 26px;")
        if hasattr(self, "lunahook_dual_shortcut_hint") and self.lunahook_dual_shortcut_hint:
            self.lunahook_dual_shortcut_hint.setStyleSheet(f"font-size: 10.5px; color: {C.get('text_muted', '#64748b')};")
        if hasattr(self, "lunahook_dual_hint_lbl") and self.lunahook_dual_hint_lbl:
            self.lunahook_dual_hint_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")

        # Regex and character filter
        if hasattr(self, "lunahook_regex_enable_cb") and self.lunahook_regex_enable_cb:
            self.lunahook_regex_enable_cb.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C.get('cyan', '#38bdf8')};")
        if hasattr(self, "lunahook_regex_desc_lbl") and self.lunahook_regex_desc_lbl:
            self.lunahook_regex_desc_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_regex_table") and self.lunahook_regex_table:
            self.lunahook_regex_table.setStyleSheet(f"""
                QTableWidget {{
                    background-color: {C.get('input_bg', '#0c0f17')};
                    border: 1px solid {C.get('border', '#1e293b')};
                    border-radius: 8px;
                    gridline-color: {C.get('border', '#141a27')};
                    font-size: 11.5px;
                }}
                QHeaderView::section {{
                    background-color: {C.get('card', '#111520')};
                    color: {C.get('text_dim', '#94a3b8')};
                    font-weight: bold;
                    padding: 6px;
                    border: 1px solid {C.get('border', '#1e293b')};
                }}
            """)
        if hasattr(self, "lunahook_quick_add_box") and self.lunahook_quick_add_box:
            self.lunahook_quick_add_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")
        if hasattr(self, "lunahook_regex_btn_add") and self.lunahook_regex_btn_add:
            self.lunahook_regex_btn_add.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 12px; font-weight: bold; border-radius: 6px; font-size: 11px; min-height: 26px;")
        if "lunahook" in self.pages and getattr(self.pages["lunahook"], "lunahook_regex_table", None):
            self.pages["lunahook"].populate_lunahook_regex_table()

        # Live streams and logs (3 columns support)
        if hasattr(self, "lunahook_log_count_badge") and self.lunahook_log_count_badge:
            self.lunahook_log_count_badge.setStyleSheet(f"padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold; background-color: {C.get('input_bg', '#1e293b')}; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_log_search") and self.lunahook_log_search:
            self.lunahook_log_search.setStyleSheet(f"background-color: {C.get('input_bg', '#0a0d14')}; border: 1px solid {C.get('border', '#2d3a4f')}; border-radius: 5px; padding: 3px 8px; font-size: 10.5px; min-width: 190px;")
        if hasattr(self, "lbl_col_raw_title") and self.lbl_col_raw_title:
            self.lbl_col_raw_title.setStyleSheet(f"color: {C.get('cyan', '#38bdf8')}; font-weight: bold; font-size: 11px; padding: 2px 0px;")
        if hasattr(self, "lbl_col_s1_title") and self.lbl_col_s1_title:
            self.lbl_col_s1_title.setStyleSheet(f"color: {C.get('accent_hover', '#a5b4fc')}; font-weight: bold; font-size: 11px; padding: 2px 0px;")
        if hasattr(self, "lbl_col_s2_title") and self.lbl_col_s2_title:
            self.lbl_col_s2_title.setStyleSheet(f"color: {C.get('green', '#34d399')}; font-weight: bold; font-size: 11px; padding: 2px 0px;")
        for col_edit in [getattr(self, "lunahook_col_raw", None), getattr(self, "lunahook_col_s1", None), getattr(self, "lunahook_col_s2", None), getattr(self, "lunahook_log_display", None)]:
            if col_edit:
                col_edit.setStyleSheet(f"""
                    QTextEdit {{
                        background-color: {C.get('input_bg', '#090b10')};
                        border: 1px solid {C.get('border', '#1a2233')};
                        border-radius: 6px;
                        padding: 6px;
                        font-family: 'Segoe UI', Consolas;
                        font-size: 11px;
                    }}
                """)

        # Settings page screenshot labels
        if hasattr(self, "lbl_screenshot_cg_lossless_note") and self.lbl_screenshot_cg_lossless_note:
            self.lbl_screenshot_cg_lossless_note.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        if hasattr(self, "lbl_screenshot_cg_quality_val") and self.lbl_screenshot_cg_quality_val:
            self.lbl_screenshot_cg_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_screenshot_cg_speed_val") and self.lbl_screenshot_cg_speed_val:
            self.lbl_screenshot_cg_speed_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_screenshot_cg_note") and self.lbl_screenshot_cg_note:
            self.lbl_screenshot_cg_note.setStyleSheet(f"color: {C['green']}; font-size: 11px; margin-top: 2px; margin-left: 16px;")

    def update_status(self):
        self.refresh_dashboard()
        self._sync_settings()

    def _sync_settings(self):
        try:
            if hasattr(self, 'cb_mouse_wheel_adjust'):
                self.cb_mouse_wheel_adjust.blockSignals(True)
                self.cb_mouse_wheel_adjust.setChecked(getattr(state, "enable_mouse_wheel_adjust", False))
                self.cb_mouse_wheel_adjust.blockSignals(False)
            if hasattr(self, 'auto_hide_cb'):
                self.auto_hide_cb.blockSignals(True)
                self.auto_hide_cb.setChecked(state.auto_hide_enabled)
                self.auto_hide_cb.blockSignals(False)
            if hasattr(self, 'live_subtitle_cb'):
                self.live_subtitle_cb.blockSignals(True)
                self.live_subtitle_cb.setChecked(state.live_subtitle_mode)
                self.live_subtitle_cb.blockSignals(False)
            if hasattr(self, 'live_inpaint_cb'):
                self.live_inpaint_cb.blockSignals(True)
                self.live_inpaint_cb.setChecked(getattr(state, "live_inpaint_mode", False))
                self.live_inpaint_cb.blockSignals(False)
            if hasattr(self, "pages") and "lunahook" in self.pages:
                luna_p = self.pages["lunahook"]
                curr_inp_eng = getattr(state, "inpaint_engine", "manga_aot")
                rb_map = {
                    "cv2": getattr(luna_p, "inpaint_engine_cv2_rb", None),
                    "manga_aot": getattr(luna_p, "inpaint_engine_aot_rb", None),
                    "lama": getattr(luna_p, "inpaint_engine_lama_rb", None),
                }
                for rb in rb_map.values():
                    if rb is not None:
                        rb.blockSignals(True)
                target_rb = rb_map.get(curr_inp_eng) or rb_map.get("manga_aot")
                if target_rb is not None:
                    target_rb.setChecked(True)
                for rb in rb_map.values():
                    if rb is not None:
                        rb.blockSignals(False)
            if hasattr(self, 'live_keep_visible_cb'):
                self.live_keep_visible_cb.blockSignals(True)
                self.live_keep_visible_cb.setChecked(getattr(state, "live_sub_keep_visible", False))
                self.live_keep_visible_cb.blockSignals(False)
            if hasattr(self, 'live_tsuki_mode_cb'):
                self.live_tsuki_mode_cb.blockSignals(True)
                self.live_tsuki_mode_cb.setChecked(getattr(state, "live_sub_tsuki_mode", False))
                self.live_tsuki_mode_cb.blockSignals(False)
            if hasattr(self, 'target_word_cb'):
                self.target_word_cb.blockSignals(True)
                self.target_word_cb.setChecked(getattr(state, "word_learning_enabled", False))
                self.target_word_cb.blockSignals(False)
            if hasattr(self, 'lunahook_target_word_cb'):
                self.lunahook_target_word_cb.setEnabled(True)
                self.lunahook_target_word_cb.blockSignals(True)
                self.lunahook_target_word_cb.setChecked(getattr(state, "word_learning_enabled", False))
                self.lunahook_target_word_cb.blockSignals(False)
            if hasattr(self, 'lunahook_delay_spin'):
                self.lunahook_delay_spin.blockSignals(True)
                self.lunahook_delay_spin.setValue(getattr(state, "lunahook_flush_delay", 250))
                self.lunahook_delay_spin.blockSignals(False)
            if hasattr(self, 'target_word_block_cb'):
                self.target_word_block_cb.blockSignals(True)
                self.target_word_block_cb.setChecked(getattr(state, "target_word_block_keyboard", True))
                self.target_word_block_cb.blockSignals(False)
            if "settings" in self.pages and hasattr(self.pages["settings"], 'populate_excluded_keys_ui'):
                self.pages["settings"].populate_excluded_keys_ui()
            if hasattr(self, 'trans_engine_combo'):
                self.trans_engine_combo.blockSignals(True)
                try:
                    engines_map = getattr(self, "trans_engines_map", None) or self._get_trans_engines_map()
                    curr_eng = getattr(state, "translation_engine", "google_api")
                    match_txt = next((k for k, v in engines_map.items() if v == curr_eng), None)
                    if not match_txt and curr_eng in ["fast_google", "translate_a"]:
                        match_txt = tr("engine_google_api")
                    if match_txt:
                        self.trans_engine_combo.setCurrentText(match_txt)
                    self._update_trans_engine_desc()
                finally:
                    self.trans_engine_combo.blockSignals(False)
            if hasattr(self, 'ocr_tier_om'):
                self.ocr_tier_om.blockSignals(True)
                try:
                    tiers_map = getattr(self, "ocr_tiers_map", None) or {
                        tr("ocr_medium"): "medium",
                        tr("ocr_small"): "small",
                        tr("ocr_tiny"): "tiny"
                    }
                    current_tier = getattr(state, "ocr_model_tier", "small").lower()
                    match_tier = next((k for k, v in tiers_map.items() if v == current_tier), None)
                    if match_tier:
                        self.ocr_tier_om.setCurrentText(match_tier)
                    self._update_ocr_engine_desc()
                finally:
                    self.ocr_tier_om.blockSignals(False)
            if hasattr(self, 'auto_start_chrome_cb'):
                self.auto_start_chrome_cb.blockSignals(True)
                self.auto_start_chrome_cb.setChecked(getattr(state, "auto_start_chrome", False))
                self.auto_start_chrome_cb.blockSignals(False)
            if hasattr(self, 'live_sub_box_style_menu'):
                self.live_sub_box_style_menu.blockSignals(True)
                reverse_style = {
                    "Brackets": tr("box_style_brackets"),
                    "Cyber": tr("box_style_cyber"),
                    "Anime": tr("box_style_anime"),
                    "Cinematic": tr("box_style_cinematic"),
                    "Chamfer": tr("box_style_chamfer"),
                    "Chamfered": tr("box_style_chamfer"),
                    "Pill": tr("box_style_pill"),
                    "Curved": tr("box_style_pill")
                }
                self.live_sub_box_style_menu.setCurrentText(reverse_style.get(getattr(state, "live_sub_box_style", "Brackets"), tr("box_style_brackets")))
                self.live_sub_box_style_menu.blockSignals(False)
            if hasattr(self, 'live_sub_bg_menu'):
                self.live_sub_bg_menu.blockSignals(True)
                reverse_bg = {
                    "Semi-Transparent": tr("bg_semi"),
                    "Solid": tr("bg_solid"),
                    "None": tr("bg_none"),
                    "Blur": tr("bg_semi")
                }
                self.live_sub_bg_menu.setCurrentText(reverse_bg.get(getattr(state, "live_sub_bg_mode", "Semi-Transparent"), tr("bg_semi")))
                self.live_sub_bg_menu.blockSignals(False)
        except Exception:
            pass


def __getattr__(name):
    """Lazily resolves re-exported page classes on attribute access."""
    mod_path = _PAGE_CLASS_BY_NAME.get(name)
    if mod_path:
        mod = importlib.import_module(mod_path)
        cls = getattr(mod, name)
        globals()[name] = cls
        return cls
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

