# -*- coding: utf-8 -*-
import time
import os
import re
import html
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
from core.ocr_engine import process_translation_overlay, translate_now, toggle_ocr_engine
from ui.styles import (
    C, get_current_theme_colors, update_theme_colors, get_qss,
    colorize_log_line, generate_slider_safe_zone_qss
)
from ui.components import (
    BasePage, MinimapCanvas, FormatItemDelegate, FormatColorComboBox,
    get_format_colors, get_format_type_from_text, LunaGameDropZone,
    MouseWheelControlFilter, ModelDeleteConfirmDialog, RegionSelector,
    select_region, set_and_save_region,
    get_key_display_name, switch_profile_by_id, toggle_translation_engine,
    toggle_auto_hide, toggle_bg_clean, toggle_input_lock, toggle_auto_mode
)

"""
Tower of Babel - ToolsPage
Translation and Manual Tools page configuring translation engines, local LLMs, font styling, and subtitle box geometry.
"""


class QuickTranslateWorker(QThread):
    """Background worker thread executing text translation asynchronously."""
    finished = Signal(str, str, bool, str)

    def __init__(self, request_id: str, text: str, engine: str, src_lang: str, target_lang: str):
        super().__init__()
        self.request_id = request_id
        self.text = text
        self.engine = engine
        self.src_lang = src_lang
        self.target_lang = target_lang

    def run(self):
        try:
            if not self.text or not self.text.strip():
                self.finished.emit(self.request_id, "", True, "")
                return
            res = trans_mod.translate_lunahook_step(
                self.text,
                engine=self.engine,
                src_lang=self.src_lang,
                target_lang=self.target_lang
            )
            self.finished.emit(self.request_id, res or "", True, "")
        except Exception as e:
            self.finished.emit(self.request_id, "", False, str(e))


class ToolsPage(BasePage):
    """Translation and Manual Tools page configuring translation engines, local LLMs, font styling, and subtitle box geometry."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self.hf_download_widgets = {}
        self._quick_trans_worker = None
        self._latest_quick_trans_id = 0
        self.quick_trans_debounce_timer = QTimer(self)
        self.quick_trans_debounce_timer.setSingleShot(True)
        self.quick_trans_debounce_timer.timeout.connect(self.trigger_quick_translation)
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        
        self.tools_title_lbl = QLabel(tr("translate_title"))
        self.tools_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.tools_title_lbl)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        scroll_content = QWidget()
        scroll_layout = QGridLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(12)
        scroll_layout.setColumnStretch(0, 1)
        scroll_layout.setColumnStretch(1, 1)
        
        # Language settings
        self.card_tools_lang = self._card(scroll_content, tr("card_lang_settings"))
        
        self.lbl_src_lang_title = QLabel(tr("lbl_src_lang"))
        self.card_tools_lang.body_layout.addWidget(self.lbl_src_lang_title)
        
        self.source_lang_menu = QComboBox()
        self.source_langs = {
            "Auto Detect": "auto",
            "English": "en",
            "Japanese": "ja",
            "Chinese (Simplified)": "zh-CN",
            "Chinese (Traditional)": "zh-TW",
            "German": "de",
            "French": "fr",
            "Spanish": "es",
            "Italian": "it",
            "Turkish": "tr",
            "Portuguese": "pt",
            "Dutch": "nl",
            "Polish": "pl",
            "Vietnamese": "vi",
            "Indonesian": "id",
            "Swedish": "sv",
            "Czech": "cs",
            "Romanian": "ro",
            "Hungarian": "hu",
            "Danish": "da",
            "Finnish": "fi",
            "Norwegian": "no",
            "Slovak": "sk",
            "Croatian": "hr",
            "Slovenian": "sl",
            "Lithuanian": "lt",
            "Latvian": "lv",
            "Estonian": "et",
            "Catalan": "ca",
            "Malay": "ms",
            "Filipino": "tl",
            "Swahili": "sw",
            "Afrikaans": "af",
            "Albanian": "sq",
            "Icelandic": "is"
        }
        self.source_lang_menu.addItems(list(self.source_langs.keys()))
        curr_src = getattr(state, "source_lang", "en")
        curr_src_name = next((k for k, v in self.source_langs.items() if v == curr_src), "English")
        self.source_lang_menu.setCurrentText(curr_src_name)
        self.source_lang_menu.currentTextChanged.connect(self.on_lang_change)
        self.card_tools_lang.body_layout.addWidget(self.source_lang_menu)
        
        self.card_tools_lang.body_layout.addSpacing(10)
        
        self.lbl_target_lang_title = QLabel(tr("lbl_target_lang"))
        self.card_tools_lang.body_layout.addWidget(self.lbl_target_lang_title)
        self.target_lang_menu = QComboBox()
        self.target_langs = {
            "Turkish": "tr",
            "English": "en",
            "Japanese": "ja",
            "German": "de",
            "French": "fr",
            "Spanish": "es",
            "Russian": "ru",
            "Italian": "it",
            "Korean": "ko",
            "Chinese (Simplified)": "zh-CN",
            "Chinese (Traditional)": "zh-TW",
            "Portuguese": "pt",
            "Dutch": "nl",
            "Polish": "pl",
            "Arabic": "ar",
            "Vietnamese": "vi",
            "Thai": "th",
            "Hindi": "hi",
            "Indonesian": "id",
            "Ukrainian": "uk",
            "Swedish": "sv",
            "Greek": "el",
            "Czech": "cs",
            "Romanian": "ro",
            "Hungarian": "hu",
            "Danish": "da",
            "Finnish": "fi",
            "Norwegian": "no",
            "Slovak": "sk",
            "Bulgarian": "bg",
            "Croatian": "hr",
            "Serbian": "sr",
            "Slovenian": "sl",
            "Lithuanian": "lt",
            "Latvian": "lv",
            "Estonian": "et",
            "Catalan": "ca",
            "Hebrew": "he",
            "Persian": "fa",
            "Bengali": "bn",
            "Tamil": "ta",
            "Telugu": "te",
            "Malay": "ms",
            "Filipino": "tl",
            "Urdu": "ur",
            "Swahili": "sw",
            "Afrikaans": "af",
            "Albanian": "sq",
            "Icelandic": "is",
            "Belarusian": "be"
        }
        self.target_lang_menu.addItems(list(self.target_langs.keys()))
        curr_target = getattr(state, "target_lang", "tr")
        curr_target_name = next((k for k, v in self.target_langs.items() if v == curr_target), "Turkish")
        self.target_lang_menu.setCurrentText(curr_target_name)
        self.target_lang_menu.currentTextChanged.connect(self.on_target_lang_change)
        self.card_tools_lang.body_layout.addWidget(self.target_lang_menu)
        
        self.card_tools_lang.body_layout.addStretch()
        scroll_layout.addWidget(self.card_tools_lang, 0, 1)
        

        # Chrome & Engine Settings
        self.card_chrome = self._card(scroll_content, tr("card_chrome"))
        
        self.lbl_active_engine = QLabel(tr("lbl_active_engine"))
        self.lbl_active_engine.setObjectName("FieldLabel")
        self.card_chrome.body_layout.addWidget(self.lbl_active_engine)
        
        self.trans_engine_combo = QComboBox()
        self.trans_engines_map = self._get_trans_engines_map()
        self.trans_engine_combo.addItems(list(self.trans_engines_map.keys()))
        self.trans_engine_combo.setToolTip(tr("tt_engine_select"))
        curr_engine = getattr(state, "translation_engine", "google_api")
        match_key = next((k for k, v in self.trans_engines_map.items() if v == curr_engine), None)
        if not match_key and curr_engine in ["fast_google", "translate_a"]:
            match_key = tr("engine_google_api")
        elif not match_key and (curr_engine == "local_llm" or curr_engine.startswith("local_")):
            active_m = getattr(state, "local_active_model", "")
            match_key = next((k for k, v in self.trans_engines_map.items() if v == f"local_{active_m}"), None)
            if not match_key:
                match_key = next((k for k, v in self.trans_engines_map.items() if v.startswith("local_")), None)
        if match_key:
            self.trans_engine_combo.setCurrentText(match_key)
        self.trans_engine_combo.currentTextChanged.connect(self.on_trans_engine_change)
        self.card_chrome.body_layout.addWidget(self.trans_engine_combo)
        
        self.lbl_trans_engine_desc = QLabel()
        self.lbl_trans_engine_desc.setObjectName("DescLabel")
        self.lbl_trans_engine_desc.setWordWrap(True)
        self.card_chrome.body_layout.addWidget(self.lbl_trans_engine_desc)
        self._update_trans_engine_desc()

        c_path = getattr(state, 'chrome_path', '') or tr("lbl_chrome_path_auto")
        self.lbl_chrome_path = QLabel(tr("lbl_chrome_path", path=c_path))
        self.lbl_chrome_path.setObjectName("DescLabel")
        self.lbl_chrome_path.setWordWrap(True)
        self.card_chrome.body_layout.addWidget(self.lbl_chrome_path)
        
        self.btn_chrome = QPushButton(tr("btn_select_chrome"))
        self.btn_chrome.setToolTip(tr("tt_btn_chrome"))
        self.btn_chrome.setObjectName("PrimaryBtn")
        self.btn_chrome.clicked.connect(self.on_select_chrome_button)
        self.card_chrome.body_layout.addWidget(self.btn_chrome)

        self.btn_clear_chrome_cache = QPushButton(tr("btn_clear_chrome_cache"))
        self.btn_clear_chrome_cache.setToolTip(tr("tt_clear_chrome_cache"))
        self.btn_clear_chrome_cache.setStyleSheet(f"""
            QPushButton {{
                background: {C.get('card', '#252525')};
                border: 1px solid {C['border']};
                color: {C['text']};
                padding: 5px 12px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background: {C.get('card_hover', C['input_bg'])};
                border-color: {C['accent']};
            }}
            QPushButton:pressed {{
                background: {C['input_bg']};
            }}
            QPushButton:disabled {{
                color: {C['text_dim']};
                border-color: {C['border']};
            }}
        """)
        self.btn_clear_chrome_cache.setCursor(Qt.PointingHandCursor)
        self.btn_clear_chrome_cache.clicked.connect(self.on_clear_chrome_cache_click)
        self.card_chrome.body_layout.addWidget(self.btn_clear_chrome_cache)
        
        self.auto_start_chrome_cb = QCheckBox(tr("cb_auto_start_chrome"))
        self.auto_start_chrome_cb.setToolTip(tr("tt_auto_chrome"))
        self.auto_start_chrome_cb.setChecked(getattr(state, "auto_start_chrome", False))
        self.auto_start_chrome_cb.stateChanged.connect(self.on_auto_start_chrome_cb)
        self.card_chrome.body_layout.addWidget(self.auto_start_chrome_cb)

        self.chrome_daemon_cb = QCheckBox(tr("cb_chrome_daemon_mode"))
        self.chrome_daemon_cb.setToolTip(tr("tt_chrome_daemon_mode"))
        self.chrome_daemon_cb.setChecked(getattr(state, "chrome_daemon_mode", True))
        self.chrome_daemon_cb.stateChanged.connect(self.on_chrome_daemon_cb)
        self.card_chrome.body_layout.addWidget(self.chrome_daemon_cb)

        self.auto_load_local_model_cb = QCheckBox(tr("cb_auto_load_local_model"))
        self.auto_load_local_model_cb.setToolTip(tr("tt_auto_load_local_model"))
        self.auto_load_local_model_cb.setChecked(getattr(state, "auto_load_local_model", False))
        self.auto_load_local_model_cb.stateChanged.connect(self.on_auto_load_local_model_cb)
        self.card_chrome.body_layout.addWidget(self.auto_load_local_model_cb)
        
        self.card_chrome.body_layout.addStretch()
        scroll_layout.addWidget(self.card_chrome, 0, 0)
        

        # Local AI Vulkan / GGUF Models Card
        self.card_local_ai = self._card(scroll_content, tr("card_local_ai"))
        
        # Folder selection row
        folder_row = QHBoxLayout()
        self.lbl_models_folder = QLabel(tr("lbl_local_models_folder"))
        self.lbl_models_folder.setObjectName("FieldLabel")
        folder_row.addWidget(self.lbl_models_folder)
        
        self.txt_models_folder = QLabel(getattr(state, "local_models_dir", "") or "models")
        self.txt_models_folder.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; padding: 4px 8px; background: {C.get('input_bg', '#1e1e1e')}; border-radius: 4px;")
        self.txt_models_folder.setWordWrap(True)
        folder_row.addWidget(self.txt_models_folder, 1)
        
        self.btn_browse_models = QPushButton(tr("btn_browse_models_folder"))
        self.btn_browse_models.setToolTip(tr("tt_browse_models_folder"))
        self.btn_browse_models.setStyleSheet(f"background: {C.get('card', '#252525')}; border: 1px solid {C['border']}; color: {C['text']}; padding: 4px 12px; border-radius: 4px;")
        self.btn_browse_models.clicked.connect(self.on_browse_models_folder)
        folder_row.addWidget(self.btn_browse_models)
        self.card_local_ai.body_layout.addLayout(folder_row)
        
        # Active local model row & VRAM Purge
        model_row = QHBoxLayout()
        self.lbl_active_local_model = QLabel(tr("lbl_active_local_model"))
        self.lbl_active_local_model.setObjectName("FieldLabel")
        model_row.addWidget(self.lbl_active_local_model)
        
        self.combo_local_models = QComboBox()
        self.combo_local_models.setToolTip(tr("tt_active_local_model"))
        self.combo_local_models.currentTextChanged.connect(self.on_local_model_changed)
        model_row.addWidget(self.combo_local_models, 1)
        
        self.btn_delete_active_model = QPushButton(tr("btn_delete_active_model"))
        self.btn_delete_active_model.setToolTip(tr("tt_delete_model"))
        self.btn_delete_active_model.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; color: {C.get('red', '#ff4d4f')}; border: 1px solid {C.get('red', '#ff4d4f')}; padding: 4px 12px; border-radius: 4px; font-weight: bold;")
        self.btn_delete_active_model.setCursor(Qt.PointingHandCursor)
        self.btn_delete_active_model.clicked.connect(self.on_delete_active_model_click)
        model_row.addWidget(self.btn_delete_active_model)

        self.btn_purge_vram = QPushButton(tr("btn_purge_local_vram"))
        self.btn_purge_vram.setToolTip(tr("tt_purge_local_vram"))
        self.btn_purge_vram.setStyleSheet(f"background: {C.get('red', '#ff4d4f')}; color: {'#ffffff'}; border: 1px solid {C.get('red_hover', '#d9363e')}; padding: 4px 12px; border-radius: 4px; font-weight: bold;")
        self.btn_purge_vram.clicked.connect(self.on_purge_local_vram)
        model_row.addWidget(self.btn_purge_vram)
        self.card_local_ai.body_layout.addLayout(model_row)
        
        # VRAM Status label
        self.lbl_vram_status = QLabel()
        self.lbl_vram_status.setStyleSheet("font-size: 11px; margin-top: 2px;")
        self.card_local_ai.body_layout.addWidget(self.lbl_vram_status)
        self._update_vram_status_ui()
        
        # Separator line
        sep = QFrame()
        self.models_list_sep = sep
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        sep.setStyleSheet(f"background: {C['border']}; margin: 8px 0;")
        self.card_local_ai.body_layout.addWidget(sep)
        
        # Downloadable Hugging Face models list
        self.lbl_hf_title = QLabel(tr("lbl_available_downloads"))
        self.lbl_hf_title.setObjectName("FieldLabel")
        self.card_local_ai.body_layout.addWidget(self.lbl_hf_title)
        
        # Container for model download rows
        self.hf_download_widgets = {}
        from core.model_manager import SUPPORTED_MODELS
        for key, mdata in SUPPORTED_MODELS.items():
            mrow = QHBoxLayout()
            
            # Model info
            info_vbox = QVBoxLayout()
            info_vbox.setSpacing(2)
            name_lbl = QLabel(f"<b>{mdata['title']}</b> &nbsp; <span style='color:{C['accent']};'>({mdata['size_str']})</span> &nbsp; <span style='color:{C['text_muted']}; font-size:10px;'>[VRAM: {mdata['vram_req']}]</span>")
            desc_key = mdata.get("desc_key")
            if desc_key:
                desc_text = tr(desc_key)
            else:
                desc_text = mdata['desc_tr'] if getattr(state, "app_language", "tr") == "tr" else mdata['desc_en']
            desc_lbl = QLabel(desc_text)
            desc_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 10px;")
            info_vbox.addWidget(name_lbl)
            info_vbox.addWidget(desc_lbl)
            mrow.addLayout(info_vbox, 1)
            
            # Progress bar & status
            pbar = QProgressBar()
            pbar.setRange(0, 100)
            pbar.setValue(0)
            pbar.setTextVisible(True)
            pbar.setFixedHeight(16)
            pbar.setVisible(False)
            
            status_lbl = QLabel("")
            status_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 10px;")
            status_lbl.setVisible(False)
            
            prog_vbox = QVBoxLayout()
            prog_vbox.addWidget(pbar)
            prog_vbox.addWidget(status_lbl)
            mrow.addLayout(prog_vbox)
            
            # Download / Installed button
            btn_dl = QPushButton()
            btn_dl.setMinimumWidth(160)
            btn_dl.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            btn_dl.clicked.connect(lambda checked=False, k=key: self.on_model_download_click(k))
            mrow.addWidget(btn_dl)

            # Delete button (visible when model is installed)
            btn_del = QPushButton(tr("btn_delete_model"))
            btn_del.setMinimumWidth(75)
            btn_del.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            btn_del.setToolTip(tr("tt_delete_model"))
            btn_del.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; color: {C.get('red', '#ff4d4f')}; border: 1px solid {C.get('red', '#ff4d4f')}; font-weight: bold; border-radius: 4px; padding: 4px 8px;")
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.clicked.connect(lambda checked=False, k=key: self.confirm_delete_model(k))
            btn_del.setVisible(False)
            mrow.addWidget(btn_del)
            
            self.hf_download_widgets[key] = {
                "btn": btn_dl,
                "btn_del": btn_del,
                "pbar": pbar,
                "status": status_lbl,
                "worker": None,
                "name_lbl": name_lbl,
                "desc_lbl": desc_lbl
            }
            self.card_local_ai.body_layout.addLayout(mrow)

        # Custom Hugging Face / GGUF direct URL download section
        custom_sep = QFrame()
        self.custom_model_sep = custom_sep
        custom_sep.setFrameShape(QFrame.HLine)
        custom_sep.setFrameShadow(QFrame.Sunken)
        custom_sep.setStyleSheet(f"background: {C['border']}; margin: 8px 0;")
        self.card_local_ai.body_layout.addWidget(custom_sep)

        self.lbl_custom_download = QLabel(tr("lbl_custom_download_title"))
        self.lbl_custom_download.setObjectName("FieldLabel")
        self.card_local_ai.body_layout.addWidget(self.lbl_custom_download)

        custom_row = QHBoxLayout()
        self.txt_custom_model_url = QLineEdit()
        self.txt_custom_model_url.setPlaceholderText(tr("ph_custom_download_url"))
        self.txt_custom_model_url.setStyleSheet(f"padding: 6px 10px; font-size: 11px; background: {C.get('input_bg', '#1e1e1e')}; border: 1px solid {C['border']}; border-radius: 4px; color: {C['text']};")
        custom_row.addWidget(self.txt_custom_model_url, 1)

        self.btn_custom_download = QPushButton(tr("btn_custom_download"))
        self.btn_custom_download.setToolTip(tr("tt_custom_download"))
        self.btn_custom_download.setStyleSheet(f"background: {C.get('accent', '#3b82f6')}; color: #ffffff; border: none; font-weight: bold; border-radius: 4px; padding: 6px 16px;")
        self.btn_custom_download.setCursor(Qt.PointingHandCursor)
        self.btn_custom_download.clicked.connect(self.on_custom_model_download_click)
        custom_row.addWidget(self.btn_custom_download)
        self.card_local_ai.body_layout.addLayout(custom_row)

        # Custom download progress & status
        self.custom_pbar = QProgressBar()
        self.custom_pbar.setRange(0, 100)
        self.custom_pbar.setValue(0)
        self.custom_pbar.setFixedHeight(16)
        self.custom_pbar.setVisible(False)
        self.card_local_ai.body_layout.addWidget(self.custom_pbar)

        self.custom_status_lbl = QLabel("")
        self.custom_status_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 10px;")
        self.custom_status_lbl.setVisible(False)
        self.card_local_ai.body_layout.addWidget(self.custom_status_lbl)
            
        self.card_local_ai.body_layout.addStretch()
        scroll_layout.addWidget(self.card_local_ai, 2, 0, 1, 2)
        

        # Text style and appearance
        # Add Styling Card
        self.card_tools_style = self._card(scroll_content, tr("card_text_styling"))
        self.card_disp = self.card_tools_style  # Aliased for backward compatibility

        
        f_lay = QHBoxLayout()
        self.lbl_font_title = QLabel(tr("lbl_font"))
        f_lay.addWidget(self.lbl_font_title)
        
        # Draw star icon
        def _make_star_icon(color_hex, filled=False):
            from PySide6.QtGui import QPixmap, QPainter, QPen, QBrush, QColor, QPolygonF
            from PySide6.QtCore import QPointF
            import math
            sz = 24
            pix = QPixmap(sz, sz)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            color = QColor(color_hex)
            cx, cy, r_out, r_in = sz/2, sz/2, sz/2 - 1, sz/5
            pts = []
            for i in range(10):
                angle = math.pi/2 + i * math.pi/5
                r = r_out if i % 2 == 0 else r_in
                pts.append(QPointF(cx + r * math.cos(angle), cy - r * math.sin(angle)))
            poly = QPolygonF(pts)
            if filled:
                p.setPen(QPen(color, 1))
                p.setBrush(QBrush(color))
            else:
                p.setPen(QPen(color, 1.5))
                p.setBrush(Qt.NoBrush)
            p.drawPolygon(poly)
            p.end()
            return QIcon(pix)
        
        self._make_star_icon = _make_star_icon
        self.btn_fav_font = QPushButton()
        self.btn_fav_font.setFixedSize(30, 30)
        self.btn_fav_font.setStyleSheet("background-color: transparent; border: none;")
        self.btn_fav_font.setIcon(self._make_star_icon("#888", False))
        self.btn_fav_font.setIconSize(self.btn_fav_font.size())
        self.btn_fav_font.setCursor(Qt.PointingHandCursor)
        self.btn_fav_font.clicked.connect(self.on_fav_font_click)
        f_lay.addWidget(self.btn_fav_font)
        
        from PySide6.QtWidgets import QCompleter
        self.text_font_om = QComboBox()
        self.text_font_om.setEditable(True)
        self.text_font_om.setInsertPolicy(QComboBox.NoInsert)
        self.text_font_om.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.text_font_om.completer().setFilterMode(Qt.MatchContains)
        
        # Style the completer popup to match dark theme
        completer_popup = self.text_font_om.completer().popup()
        completer_popup.setStyleSheet(f"""
            QAbstractItemView {{
                background-color: {C.get('bg_dark', '#1e1e1e')};
                color: {C.get('text_light', '#ffffff')};
                border: 1px solid {C.get('border_color', '#333')};
                selection-background-color: {C.get('accent_color', '#6b4c9a')};
                selection-color: {C.get('text_light', '#ffffff')};
                outline: 0;
            }}
            QScrollBar:vertical {{
                background: {C.get('bg_dark', '#1e1e1e')};
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {C.get('border_color', '#333')};
                min-height: 20px;
                border-radius: 5px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {C.get('text_dim', '#888')};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)
        
        self.text_font_om.setMinimumWidth(200)
        f_lay.addWidget(self.text_font_om)
        
        f_lay.addSpacing(10)
        self.text_font_bold_cb = QCheckBox(tr("cb_bold"))
        self.text_font_bold_cb.setChecked(getattr(state, "text_font_bold", False))
        self.text_font_bold_cb.stateChanged.connect(self.on_text_font_bold_change)
        f_lay.addWidget(self.text_font_bold_cb)
        
        f_lay.addStretch()
        self.card_tools_style.body_layout.addLayout(f_lay)
        self.card_tools_style.body_layout.addSpacing(10)
        
        sl = QHBoxLayout()
        
        # Outline Checkbox
        self.trans_stroke_cb = QCheckBox(tr("cb_enable_outline"))
        self.trans_stroke_cb.setChecked(getattr(state, "trans_font_stroke", True))
        self.trans_stroke_cb.stateChanged.connect(self.on_trans_stroke_change)
        sl.addWidget(self.trans_stroke_cb)
        
        sl.addSpacing(20)
        
        # Outline Width
        self.lbl_thickness_title = QLabel(tr("lbl_thickness"))
        sl.addWidget(self.lbl_thickness_title)
        
        self.trans_stroke_width_slider = QSlider(Qt.Horizontal)
        self.trans_stroke_width_slider.setRange(0, 10)
        self.trans_stroke_width_slider.setValue(getattr(state, "trans_stroke_width", 1))
        self.trans_stroke_width_slider.valueChanged.connect(self.on_trans_stroke_width_change)
        sl.addWidget(self.trans_stroke_width_slider)
        
        self.lbl_trans_stroke_width = QLabel(str(getattr(state, "trans_stroke_width", 1)))
        self.lbl_trans_stroke_width.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 20px;")
        sl.addWidget(self.lbl_trans_stroke_width)
        
        self.card_tools_style.body_layout.addLayout(sl)
        
        cl = QHBoxLayout()
        # Text Color
        self.lbl_text_color_title = QLabel(tr("lbl_text_color_btn"))
        cl.addWidget(self.lbl_text_color_title)
        self.trans_text_color_btn = QPushButton()
        self.trans_text_color_btn.setStyleSheet(f"background-color: {getattr(state, 'trans_text_color', '#ffffff')}; min-width: 30px;")
        self.trans_text_color_btn.clicked.connect(self.pick_trans_text_color)
        cl.addWidget(self.trans_text_color_btn)
        
        cl.addSpacing(15)
        
        # Outline Color
        self.lbl_outline_color_title = QLabel(tr("lbl_outline_color_btn"))
        cl.addWidget(self.lbl_outline_color_title)
        self.trans_stroke_color_btn = QPushButton()
        self.trans_stroke_color_btn.setStyleSheet(f"background-color: {getattr(state, 'trans_stroke_color', '#0a0a0a')}; min-width: 30px;")
        self.trans_stroke_color_btn.clicked.connect(self.pick_trans_stroke_color)
        cl.addWidget(self.trans_stroke_color_btn)
        cl.addStretch()
        
        self.card_tools_style.body_layout.addLayout(cl)

        # Inpaint Font Size Control
        self.card_tools_style.body_layout.addSpacing(6)
        inpaint_fs_lay = QHBoxLayout()
        inpaint_fs_lay.setSpacing(12)
        self.lbl_inpaint_font_size_title = QLabel(tr("lbl_inpaint_font_size"))
        self.lbl_inpaint_font_size_title.setToolTip(tr("tt_inpaint_font_size"))
        inpaint_fs_lay.addWidget(self.lbl_inpaint_font_size_title)

        self.inpaint_font_auto_cb = QCheckBox(tr("cb_inpaint_font_auto"))
        self.inpaint_font_auto_cb.setChecked(getattr(state, "inpaint_font_size_auto", True))
        self.inpaint_font_auto_cb.setToolTip(tr("tt_inpaint_font_size"))
        self.inpaint_font_auto_cb.toggled.connect(self.on_inpaint_font_auto_toggled)
        inpaint_fs_lay.addWidget(self.inpaint_font_auto_cb)

        self.inpaint_font_spin = QSpinBox()
        self.inpaint_font_spin.setRange(12, 60)
        self.inpaint_font_spin.setValue(getattr(state, "inpaint_font_size", 22))
        self.inpaint_font_spin.setEnabled(not getattr(state, "inpaint_font_size_auto", True))
        self.inpaint_font_spin.setSuffix(" px")
        self.inpaint_font_spin.setToolTip(tr("tt_inpaint_font_size"))
        self.inpaint_font_spin.setStyleSheet(f"min-height: 24px; min-width: 75px; padding: 2px 6px; font-size: 11.5px; font-weight: bold; color: {C.get('accent', '#a78bfa')};")
        self.inpaint_font_spin.valueChanged.connect(self.on_inpaint_font_size_changed)
        inpaint_fs_lay.addWidget(self.inpaint_font_spin)
        inpaint_fs_lay.addStretch()

        self.card_tools_style.body_layout.addLayout(inpaint_fs_lay)
        
        # Preview Area
        self.card_tools_style.body_layout.addSpacing(10)
        self.lbl_preview_title = QLabel(tr("lbl_live_preview"))
        self.card_tools_style.body_layout.addWidget(self.lbl_preview_title)
        self.trans_preview_label = QLabel()
        self.trans_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trans_preview_label.setWordWrap(True)
        self.trans_preview_label.setStyleSheet("background-color: #2a2a2a; border: 1px solid #555; padding: 10px; border-radius: 5px; min-height: 80px;")
        self.card_tools_style.body_layout.addWidget(self.trans_preview_label)
        

        # Separator: Appearance and Placement Section
        sep_disp1 = QFrame()
        self.disp_sep1 = sep_disp1
        sep_disp1.setFrameShape(QFrame.HLine)
        sep_disp1.setStyleSheet(f"color: {C['border']}; margin-top: 14px; margin-bottom: 10px;")
        self.card_tools_style.body_layout.addWidget(sep_disp1)
        
        # Display Settings
                # Placement Mode Combo
        self.lbl_pm = QLabel(tr("lbl_placement_mode"))
        self.pm_combo = QComboBox()
        self.pm_combo.addItems([tr("pm_dialogue_box"), tr("pm_accurate_flow"), tr("pm_accurate")])
        self.pm_combo.setToolTip(tr("tt_placement_mode"))
        pm_rev = {
            "Dialogue Box": tr("pm_dialogue_box"),
            "Accurate Flow": tr("pm_accurate_flow"),
            "Accurate": tr("pm_accurate"),
        }
        self.pm_combo.setCurrentText(pm_rev.get(getattr(state, "placement_mode", "Dialogue Box"), tr("pm_dialogue_box")))
        self.pm_combo.currentTextChanged.connect(self.on_placement_mode_changed)
        
        pm_layout = QHBoxLayout()
        pm_layout.addWidget(self.lbl_pm)
        pm_layout.addWidget(self.pm_combo)
        pm_layout.addStretch()
        self.card_tools_style.body_layout.addLayout(pm_layout)
        
        self.lbl_pm_note = QLabel()
        self.lbl_pm_note.setObjectName("DescLabel")
        self.lbl_pm_note.setWordWrap(True)
        self.card_tools_style.body_layout.addWidget(self.lbl_pm_note)
        self._update_pm_desc()
        
        # Custom settings container
        self.custom_pm_widget = QWidget()
        custom_layout = QVBoxLayout()
        custom_layout.setContentsMargins(10, 5, 0, 5)
        
        # Multiplier
        mult_layout = QHBoxLayout()
        self.lbl_mult = QLabel(tr("lbl_gap_mult"))
        self.mult_spin = QDoubleSpinBox()
        self.mult_spin.setRange(0.1, 1.5)
        self.mult_spin.setSingleStep(0.05)
        self.mult_spin.setValue(getattr(state, "custom_multiplier", 0.45))
        self.mult_spin.valueChanged.connect(self.on_custom_mult_changed)
        mult_layout.addWidget(self.lbl_mult)
        mult_layout.addWidget(self.mult_spin)
        mult_layout.addStretch()
        custom_layout.addLayout(mult_layout)
        
        self.lbl_mult_desc = QLabel(tr("lbl_mult_desc"))
        self.lbl_mult_desc.setObjectName("MutedLabel")
        self.lbl_mult_desc.setWordWrap(True)
        custom_layout.addWidget(self.lbl_mult_desc)
        
        # Break Ratio
        ratio_layout = QHBoxLayout()
        self.lbl_ratio = QLabel(tr("lbl_break_ratio"))
        self.ratio_spin = QDoubleSpinBox()
        self.ratio_spin.setRange(1.0, 5.0)
        self.ratio_spin.setSingleStep(0.1)
        self.ratio_spin.setValue(getattr(state, "custom_break_ratio", 2.2))
        self.ratio_spin.valueChanged.connect(self.on_custom_ratio_changed)
        ratio_layout.addWidget(self.lbl_ratio)
        ratio_layout.addWidget(self.ratio_spin)
        ratio_layout.addStretch()
        custom_layout.addLayout(ratio_layout)
        
        self.lbl_ratio_desc = QLabel(tr("lbl_ratio_desc"))
        self.lbl_ratio_desc.setObjectName("MutedLabel")
        self.lbl_ratio_desc.setWordWrap(True)
        custom_layout.addWidget(self.lbl_ratio_desc)
        
        self.custom_pm_widget.setLayout(custom_layout)
        self.card_tools_style.body_layout.addWidget(self.custom_pm_widget)
        
        self.custom_pm_widget.setVisible(self.pm_combo.currentText() in [tr("pm_custom"), "Custom"])
        
        self.card_tools_style.body_layout.addSpacing(15)
        
        self.auto_hide_cb = QCheckBox(tr("cb_auto_hide"))
        self.auto_hide_cb.setToolTip(tr("tt_auto_hide"))
        self.auto_hide_cb.setChecked(state.auto_hide_enabled)
        self.auto_hide_cb.stateChanged.connect(self.on_auto_hide_cb)
        self.card_tools_style.body_layout.addWidget(self.auto_hide_cb)
        
        self.lbl_auto_hide_note = QLabel(tr("lbl_auto_hide_desc"))
        self.lbl_auto_hide_note.setWordWrap(True)
        self.card_tools_style.body_layout.addWidget(self.lbl_auto_hide_note)
        
        hf = QWidget()
        hl = QHBoxLayout(hf)
        hl.setContentsMargins(0, 0, 0, 0)
        self.lbl_auto_hide_delay_title = QLabel(tr("lbl_hide_delay"))
        hl.addWidget(self.lbl_auto_hide_delay_title)
        hl.addStretch()
        self.lbl_hide_delay = QLabel(f"{state.auto_hide_delay:.1f} s")
        self.lbl_hide_delay.setStyleSheet(f"color: {C['yellow']}; font-weight: bold; min-width: 50px;")
        self.lbl_hide_delay.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hl.addWidget(self.lbl_hide_delay)
        self.card_tools_style.body_layout.addWidget(hf)
        
        self.auto_hide_slider = QSlider(Qt.Horizontal)
        self.auto_hide_slider.setRange(5, 50) # 0.5 to 5.0
        self.auto_hide_slider.setValue(int(state.auto_hide_delay * 10))
        self.auto_hide_slider.valueChanged.connect(lambda v: self.on_auto_hide_slider(v/10.0))
        self.card_tools_style.body_layout.addWidget(self.auto_hide_slider)
        
        # =========================================================================
        # Box Customization Section (Dual Architecture: LunaHook vs OCR Box)
        # =========================================================================
        sep_box = QFrame()
        self.disp_sep_box = sep_box
        sep_box.setFrameShape(QFrame.HLine)
        sep_box.setStyleSheet(f"color: {C['border']}; margin-top: 12px; margin-bottom: 8px;")
        self.card_tools_style.body_layout.addWidget(sep_box)

        self.lbl_box_customization_title = QLabel(f"📐  {tr('card_overlay_box')}")
        self.lbl_box_customization_title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {C['accent']}; margin-bottom: 2px;")
        self.card_tools_style.body_layout.addWidget(self.lbl_box_customization_title)

        # Dual Tab Switcher Buttons
        tab_btn_box = QWidget()
        tab_btn_lay = QHBoxLayout(tab_btn_box)
        tab_btn_lay.setContentsMargins(0, 4, 0, 8)
        tab_btn_lay.setSpacing(10)

        self.btn_tab_luna = QPushButton(tr("tab_lunahook_box"))
        self.btn_tab_luna.setCursor(Qt.PointingHandCursor)
        self.btn_tab_luna.setToolTip(tr("tt_tab_lunahook_box"))
        self.btn_tab_luna.clicked.connect(lambda: self._set_box_tab("luna"))
        tab_btn_lay.addWidget(self.btn_tab_luna)

        self.btn_tab_ocr = QPushButton(tr("tab_ocr_box"))
        self.btn_tab_ocr.setCursor(Qt.PointingHandCursor)
        self.btn_tab_ocr.setToolTip(tr("tt_tab_ocr_box"))
        self.btn_tab_ocr.clicked.connect(lambda: self._set_box_tab("ocr"))
        tab_btn_lay.addWidget(self.btn_tab_ocr)
        tab_btn_lay.addStretch()
        self.card_tools_style.body_layout.addWidget(tab_btn_box)

        self.lbl_box_active_hint = QLabel(tr("lbl_box_active_note"))
        self.lbl_box_active_hint.setWordWrap(True)
        self.lbl_box_active_hint.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-top: 0px; margin-bottom: 8px;")
        self.card_tools_style.body_layout.addWidget(self.lbl_box_active_hint)

        # -------------------------------------------------------------------------
        # Panel 1: LunaHook Dedicated Semi-Transparent Box
        # -------------------------------------------------------------------------
        self.panel_luna_box = QWidget()
        luna_lay = QVBoxLayout(self.panel_luna_box)
        luna_lay.setContentsMargins(6, 4, 6, 6)
        luna_lay.setSpacing(8)

        # Row 1: Box Style & Accent Color
        luna_r1 = QWidget()
        luna_r1_lay = QHBoxLayout(luna_r1)
        luna_r1_lay.setContentsMargins(0, 0, 0, 0)
        luna_r1_lay.setSpacing(12)

        self.lbl_luna_box_style = QLabel(tr("lbl_luna_box_style"))
        luna_r1_lay.addWidget(self.lbl_luna_box_style)
        self.luna_box_style_menu = QComboBox()
        self.luna_box_style_menu.setToolTip(tr("tt_luna_box_style"))
        self.luna_box_style_menu.addItems([
            tr("luna_style_obsidian"),
            tr("luna_style_cyber"),
            tr("luna_style_twilight"),
            tr("luna_style_cinematic"),
            tr("luna_style_emerald"),
            tr("luna_style_minimal")
        ])
        rev_luna_styles = {
            "Obsidian": tr("luna_style_obsidian"),
            "Cyber": tr("luna_style_cyber"),
            "Twilight": tr("luna_style_twilight"),
            "Cinematic": tr("luna_style_cinematic"),
            "Emerald": tr("luna_style_emerald"),
            "Minimal": tr("luna_style_minimal")
        }
        self.luna_box_style_menu.setCurrentText(rev_luna_styles.get(getattr(state, "lunahook_box_style", "Obsidian"), tr("luna_style_obsidian")))
        self.luna_box_style_menu.currentTextChanged.connect(self.on_luna_box_style_change)
        luna_r1_lay.addWidget(self.luna_box_style_menu)

        luna_r1_lay.addSpacing(16)
        self.lbl_luna_accent = QLabel(tr("lbl_luna_accent"))
        luna_r1_lay.addWidget(self.lbl_luna_accent)
        self.luna_accent_menu = QComboBox()
        self.luna_accent_menu.setToolTip(tr("tt_luna_accent"))
        self.luna_accent_menu.addItems([
            tr("luna_accent_cyan"),
            tr("luna_accent_violet"),
            tr("luna_accent_emerald"),
            tr("luna_accent_amber"),
            tr("luna_accent_white"),
            tr("luna_accent_none")
        ])
        rev_luna_accents = {
            "#00e5ff": tr("luna_accent_cyan"),
            "#d946ef": tr("luna_accent_violet"),
            "#2ed573": tr("luna_accent_emerald"),
            "#fbbf24": tr("luna_accent_amber"),
            "#ffffff": tr("luna_accent_white"),
            "None": tr("luna_accent_none")
        }
        self.luna_accent_menu.setCurrentText(rev_luna_accents.get(getattr(state, "lunahook_box_accent", "#00e5ff"), tr("luna_accent_cyan")))
        self.luna_accent_menu.currentTextChanged.connect(self.on_luna_accent_change)
        luna_r1_lay.addWidget(self.luna_accent_menu)
        luna_r1_lay.addStretch()
        luna_lay.addWidget(luna_r1)

        # Row 2: Opacity Slider
        luna_r2 = QWidget()
        luna_r2_lay = QHBoxLayout(luna_r2)
        luna_r2_lay.setContentsMargins(0, 0, 0, 0)
        self.lbl_luna_opacity_title = QLabel(tr("lbl_luna_opacity"))
        luna_r2_lay.addWidget(self.lbl_luna_opacity_title)
        luna_r2_lay.addStretch()
        self.lbl_luna_opacity_val = QLabel(f"{getattr(state, 'lunahook_box_opacity', 78)}%")
        self.lbl_luna_opacity_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 45px;")
        self.lbl_luna_opacity_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        luna_r2_lay.addWidget(self.lbl_luna_opacity_val)
        luna_lay.addWidget(luna_r2)

        self.luna_opacity_slider = QSlider(Qt.Horizontal)
        self.luna_opacity_slider.setRange(20, 100)
        self.luna_opacity_slider.setValue(int(getattr(state, "lunahook_box_opacity", 78)))
        self.luna_opacity_slider.setToolTip(tr("tt_luna_opacity"))
        self.luna_opacity_slider.valueChanged.connect(self.on_luna_opacity_change)
        luna_lay.addWidget(self.luna_opacity_slider)

        # Row 3: Font Family & Style
        luna_r_font = QWidget()
        luna_r_font_lay = QHBoxLayout(luna_r_font)
        luna_r_font_lay.setContentsMargins(0, 2, 0, 0)
        luna_r_font_lay.setSpacing(12)

        self.lbl_luna_font_family = QLabel(tr("lbl_font_family"))
        luna_r_font_lay.addWidget(self.lbl_luna_font_family)

        self.luna_font_om = QComboBox()
        self.luna_font_om.setEditable(True)
        self.luna_font_om.setInsertPolicy(QComboBox.NoInsert)
        self.luna_font_om.setMinimumWidth(220)
        from PySide6.QtWidgets import QCompleter
        self.luna_font_om.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.luna_font_om.completer().setFilterMode(Qt.MatchContains)
        self.luna_font_om.currentTextChanged.connect(self.on_luna_font_change)
        luna_r_font_lay.addWidget(self.luna_font_om)

        self.luna_font_bold_cb = QCheckBox(tr("cb_bold"))
        self.luna_font_bold_cb.setChecked(getattr(state, "text_font_bold", False))
        self.luna_font_bold_cb.stateChanged.connect(self.on_luna_font_bold_change)
        luna_r_font_lay.addWidget(self.luna_font_bold_cb)
        luna_r_font_lay.addStretch()
        luna_lay.addWidget(luna_r_font)

        # Row 4: Subtitle Typography (Font Size & Text Color & Stroke)
        luna_r3 = QWidget()
        luna_r3_lay = QHBoxLayout(luna_r3)
        luna_r3_lay.setContentsMargins(0, 2, 0, 0)
        luna_r3_lay.setSpacing(12)

        self.lbl_luna_font_size_title = QLabel(tr("lbl_text_size"))
        luna_r3_lay.addWidget(self.lbl_luna_font_size_title)
        self.lbl_luna_font_size_val = QLabel(f"{getattr(state, 'lunahook_box_font_size', 22)} px")
        self.lbl_luna_font_size_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 45px;")
        luna_r3_lay.addWidget(self.lbl_luna_font_size_val)

        self.luna_font_size_slider = QSlider(Qt.Horizontal)
        self.luna_font_size_slider.setRange(12, 44)
        self.luna_font_size_slider.setValue(int(getattr(state, "lunahook_box_font_size", 22)))
        self.luna_font_size_slider.valueChanged.connect(self.on_luna_font_size_change)
        luna_r3_lay.addWidget(self.luna_font_size_slider)

        luna_r3_lay.addSpacing(16)
        self.lbl_luna_text_color_title = QLabel(tr("lbl_text_color"))
        luna_r3_lay.addWidget(self.lbl_luna_text_color_title)
        self.luna_text_color_menu = QComboBox()
        self.luna_text_color_menu.addItems([tr("color_white"), tr("color_yellow"), tr("color_cyan"), tr("color_green"), tr("color_red"), tr("color_orange")])
        rev_luna_colors = {
            "White": tr("color_white"),
            "Yellow": tr("color_yellow"),
            "Cyan": tr("color_cyan"),
            "Green": tr("color_green"),
            "Red": tr("color_red"),
            "Orange": tr("color_orange")
        }
        self.luna_text_color_menu.setCurrentText(rev_luna_colors.get(getattr(state, "lunahook_box_text_color", "White"), tr("color_white")))
        self.luna_text_color_menu.currentTextChanged.connect(self.on_luna_text_color_change)
        luna_r3_lay.addWidget(self.luna_text_color_menu)

        self.luna_stroke_cb = QCheckBox(tr("cb_text_stroke"))
        self.luna_stroke_cb.setChecked(getattr(state, "trans_font_stroke", True))
        self.luna_stroke_cb.stateChanged.connect(self.on_luna_stroke_change)
        luna_r3_lay.addWidget(self.luna_stroke_cb)
        luna_lay.addWidget(luna_r3)

        # Row 4: Action Buttons (Set Size/Position & Reset)
        luna_btns = QWidget()
        luna_btns_lay = QHBoxLayout(luna_btns)
        luna_btns_lay.setContentsMargins(0, 6, 0, 0)
        luna_btns_lay.setSpacing(10)

        self.btn_luna_edit_geom = QPushButton(f"📐  {tr('btn_luna_edit_geom')}")
        self.btn_luna_edit_geom.setObjectName("PrimaryBtn")
        self.btn_luna_edit_geom.setCursor(Qt.PointingHandCursor)
        self.btn_luna_edit_geom.setToolTip(tr("tt_luna_edit_geom"))
        self.btn_luna_edit_geom.clicked.connect(self.on_enable_luna_box_edit)
        luna_btns_lay.addWidget(self.btn_luna_edit_geom)

        self.btn_luna_reset_geom = QPushButton(f"🔄  {tr('btn_luna_reset_geom')}")
        self.btn_luna_reset_geom.setObjectName("DangerBtn")
        self.btn_luna_reset_geom.setCursor(Qt.PointingHandCursor)
        self.btn_luna_reset_geom.setToolTip(tr("tt_luna_reset_geom"))
        self.btn_luna_reset_geom.clicked.connect(self.on_reset_luna_box_geom)
        luna_btns_lay.addWidget(self.btn_luna_reset_geom)
        luna_btns_lay.addStretch()
        luna_lay.addWidget(luna_btns)

        self.card_tools_style.body_layout.addWidget(self.panel_luna_box)

        # -------------------------------------------------------------------------
        # Panel 2: OCR Box Translate (Solid / Colorkey Architecture)
        # -------------------------------------------------------------------------
        self.panel_ocr_box = QWidget()
        ocr_lay = QVBoxLayout(self.panel_ocr_box)
        ocr_lay.setContentsMargins(6, 4, 6, 6)
        ocr_lay.setSpacing(8)

        # Row 1: Box Style
        bf_style = QWidget()
        bl_style = QHBoxLayout(bf_style)
        bl_style.setContentsMargins(0, 0, 0, 0)
        self.lbl_box_style_title = QLabel(tr("lbl_box_style"))
        bl_style.addWidget(self.lbl_box_style_title)
        bl_style.addStretch()

        self.live_sub_box_style_menu = QComboBox()
        self.live_sub_box_style_menu.setToolTip(tr("tt_box_style"))
        self.live_sub_box_style_menu.addItems([
            tr("box_style_brackets"),
            tr("box_style_cyber"),
            tr("box_style_anime"),
            tr("box_style_cinematic"),
            tr("box_style_chamfer"),
            tr("box_style_pill")
        ])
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
        self.live_sub_box_style_menu.currentTextChanged.connect(self.on_live_sub_box_style_change)
        bl_style.addWidget(self.live_sub_box_style_menu)
        ocr_lay.addWidget(bf_style)

        # Row 2: Background Mode & Border Color
        bf = QWidget()
        bl = QHBoxLayout(bf)
        bl.setContentsMargins(0, 4, 0, 0)
        self.lbl_bg_mode_title = QLabel(tr("lbl_bg_mode"))
        bl.addWidget(self.lbl_bg_mode_title)
        self.live_sub_bg_menu = QComboBox()
        self.live_sub_bg_menu.addItems([tr("bg_solid")])
        self.live_sub_bg_menu.setCurrentText(tr("bg_solid"))
        state.live_sub_bg_mode = "Solid"
        self.live_sub_bg_menu.currentTextChanged.connect(self.on_live_sub_bg_mode_change)
        bl.addWidget(self.live_sub_bg_menu)

        bl.addStretch()
        self.lbl_border_color_title = QLabel(tr("lbl_border_color"))
        bl.addWidget(self.lbl_border_color_title)
        self.live_sub_border_menu = QComboBox()
        self.live_sub_border_menu.addItems([tr("color_white"), tr("color_cyan"), tr("color_red"), tr("color_green"), tr("color_yellow"), tr("color_orange"), tr("border_none")])
        reverse_color = {
            "#ffffff": tr("color_white"),
            "#00ffff": tr("color_cyan"),
            "#ff4757": tr("color_red"),
            "#2ed573": tr("color_green"),
            "#ffa502": tr("color_yellow"),
            "#ff7f50": tr("color_orange"),
            "None": tr("border_none")
        }
        self.live_sub_border_menu.setCurrentText(reverse_color.get(getattr(state, "live_sub_border_color", "#ffffff"), tr("color_white")))
        self.live_sub_border_menu.currentTextChanged.connect(self.on_live_sub_border_color_change)
        bl.addWidget(self.live_sub_border_menu)
        ocr_lay.addWidget(bf)

        # Row 3: Action Buttons
        bbtns = QWidget()
        bbl = QHBoxLayout(bbtns)
        bbl.setContentsMargins(0, 6, 0, 0)
        bbl.setSpacing(10)

        self.btn_edit_geom = QPushButton(f"📐  {tr('btn_edit_geom')}")
        self.btn_edit_geom.setObjectName("PrimaryBtn")
        self.btn_edit_geom.setCursor(Qt.PointingHandCursor)
        self.btn_edit_geom.setToolTip(tr("tt_edit_geom"))
        self.btn_edit_geom.clicked.connect(self.on_enable_live_sub_edit)
        bbl.addWidget(self.btn_edit_geom)

        self.btn_reset_geom = QPushButton(f"🔄  {tr('btn_reset_geom')}")
        self.btn_reset_geom.setObjectName("DangerBtn")
        self.btn_reset_geom.setCursor(Qt.PointingHandCursor)
        self.btn_reset_geom.setToolTip(tr("tt_reset_geom"))
        self.btn_reset_geom.clicked.connect(self.on_reset_live_sub_geom)
        bbl.addWidget(self.btn_reset_geom)
        bbl.addStretch()
        ocr_lay.addWidget(bbtns)

        self.card_tools_style.body_layout.addWidget(self.panel_ocr_box)

        # Populate font combo in luna box panel if available
        
        # Initialize Tab State with saved active_box_type
        
        
        self.card_tools_style.body_layout.addStretch()
        scroll_layout.addWidget(self.card_tools_style, 1, 0, 1, 2)
        
        # Row 3: Interactive Quick Translation Card
        self._build_interactive_translation(scroll_content, scroll_layout)
        
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)
        
        # Defer heavy font enumeration and local model folder scans until right after first frame
        curr_font = getattr(state, "text_font_family", "Default") or "Default"
        for cb_name in ("text_font_om", "luna_font_om"):
            cb = getattr(self, cb_name, None)
            if cb is not None and cb.count() == 0:
                cb.blockSignals(True)
                cb.addItem(curr_font)
                cb.setCurrentText(curr_font)
                cb.blockSignals(False)
        self.text_font_om.currentTextChanged.connect(self.on_text_font_change)
        self.update_trans_preview()
        self._set_box_tab(getattr(state, "active_box_type", "luna"))
        self._initial_scan_pending = True
        self.apply_theme(C)
        QTimer.singleShot(0, self.update_font_combo)
        QTimer.singleShot(0, self._finish_initial_local_model_scan)

    def _finish_initial_local_model_scan(self):
        self._initial_scan_pending = False
        self.refresh_local_models_ui()

    def _build_interactive_translation(self, scroll_content, scroll_layout):
        """Builds interactive translation panel with source/target text inputs and controls."""
        self.card_interactive_translate = self._card(scroll_content, tr("card_quick_translate"), "🌐")

        # Top Control Bar: Language Selectors, Swap, Status, and Action Button
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(10)

        # Source Language Box
        self.lbl_quick_src = QLabel(tr("lbl_src_lang"))
        self.lbl_quick_src.setObjectName("FieldLabel")
        ctrl_layout.addWidget(self.lbl_quick_src)

        self.quick_trans_src_combo = QComboBox()
        self.quick_trans_src_combo.addItems(list(self.source_langs.keys()))
        curr_src = getattr(state, "source_lang", "en")
        curr_src_name = next((k for k, v in self.source_langs.items() if v == curr_src), "Auto Detect")
        self.quick_trans_src_combo.setCurrentText(curr_src_name)
        self.quick_trans_src_combo.currentTextChanged.connect(self.on_quick_lang_changed)
        ctrl_layout.addWidget(self.quick_trans_src_combo)

        # Language Swap Button
        self.btn_quick_trans_swap = QPushButton("⇄")
        self.btn_quick_trans_swap.setToolTip(tr("btn_quick_swap"))
        self.btn_quick_trans_swap.setCursor(Qt.PointingHandCursor)
        self.btn_quick_trans_swap.setFixedSize(36, 28)
        self.btn_quick_trans_swap.clicked.connect(self.on_quick_swap_clicked)
        ctrl_layout.addWidget(self.btn_quick_trans_swap)

        # Target Language Box
        self.lbl_quick_tgt = QLabel(tr("lbl_target_lang"))
        self.lbl_quick_tgt.setObjectName("FieldLabel")
        ctrl_layout.addWidget(self.lbl_quick_tgt)

        self.quick_trans_tgt_combo = QComboBox()
        self.quick_trans_tgt_combo.addItems(list(self.target_langs.keys()))
        curr_tgt = getattr(state, "target_lang", "tr")
        curr_tgt_name = next((k for k, v in self.target_langs.items() if v == curr_tgt), "Turkish")
        self.quick_trans_tgt_combo.setCurrentText(curr_tgt_name)
        self.quick_trans_tgt_combo.currentTextChanged.connect(self.on_quick_lang_changed)
        ctrl_layout.addWidget(self.quick_trans_tgt_combo)

        ctrl_layout.addStretch()

        # Status indicator
        self.quick_trans_status_lbl = QLabel(tr("quick_trans_ready"))
        ctrl_layout.addWidget(self.quick_trans_status_lbl)

        # Manual Translate Button
        self.btn_quick_trans_run = QPushButton(f"🌐  {tr('btn_quick_translate')}")
        self.btn_quick_trans_run.setCursor(Qt.PointingHandCursor)
        self.btn_quick_trans_run.clicked.connect(self.trigger_quick_translation)
        ctrl_layout.addWidget(self.btn_quick_trans_run)

        self.card_interactive_translate.body_layout.addLayout(ctrl_layout)

        # Dual text areas side-by-side
        boxes_layout = QHBoxLayout()
        boxes_layout.setSpacing(12)

        # Left Column: Source Text Area
        src_col = QVBoxLayout()
        src_col.setSpacing(6)

        self.quick_trans_src_edit = QTextEdit()
        self.quick_trans_src_edit.setPlaceholderText(tr("ph_quick_translate_src"))
        self.quick_trans_src_edit.setAcceptRichText(False)
        self.quick_trans_src_edit.setMinimumHeight(150)
        self.quick_trans_src_edit.textChanged.connect(self.on_quick_src_text_changed)
        src_col.addWidget(self.quick_trans_src_edit)

        src_bottom_bar = QHBoxLayout()
        src_bottom_bar.setSpacing(8)
        self.quick_trans_char_count = QLabel(tr("quick_trans_char_count", count=0))
        src_bottom_bar.addWidget(self.quick_trans_char_count)
        src_bottom_bar.addStretch()

        self.btn_quick_trans_clear = QPushButton(f"✕  {tr('btn_quick_clear')}")
        self.btn_quick_trans_clear.setCursor(Qt.PointingHandCursor)
        self.btn_quick_trans_clear.clicked.connect(self.on_quick_clear_clicked)
        src_bottom_bar.addWidget(self.btn_quick_trans_clear)
        src_col.addLayout(src_bottom_bar)

        boxes_layout.addLayout(src_col, 1)

        # Right Column: Translated Text Area
        tgt_col = QVBoxLayout()
        tgt_col.setSpacing(6)

        self.quick_trans_tgt_edit = QTextEdit()
        self.quick_trans_tgt_edit.setPlaceholderText(tr("ph_quick_translate_tgt"))
        self.quick_trans_tgt_edit.setReadOnly(True)
        self.quick_trans_tgt_edit.setMinimumHeight(150)
        tgt_col.addWidget(self.quick_trans_tgt_edit)

        tgt_bottom_bar = QHBoxLayout()
        tgt_bottom_bar.setSpacing(8)
        self.quick_trans_engine_lbl = QLabel(self._get_quick_engine_display())
        tgt_bottom_bar.addWidget(self.quick_trans_engine_lbl)
        tgt_bottom_bar.addStretch()

        self.btn_quick_trans_copy = QPushButton(f"📋  {tr('btn_quick_copy')}")
        self.btn_quick_trans_copy.setCursor(Qt.PointingHandCursor)
        self.btn_quick_trans_copy.clicked.connect(self.on_quick_copy_clicked)
        tgt_bottom_bar.addWidget(self.btn_quick_trans_copy)
        tgt_col.addLayout(tgt_bottom_bar)

        boxes_layout.addLayout(tgt_col, 1)

        self.card_interactive_translate.body_layout.addLayout(boxes_layout)

        # Add to scroll layout at Row 3, Column 0, spanning 2 columns
        scroll_layout.addWidget(self.card_interactive_translate, 3, 0, 1, 2)
        self._update_quick_trans_styles(C)

    def _update_quick_trans_styles(self, C):
        """Applies theme colors to interactive translation widgets and action buttons."""
        # Source input text area
        if hasattr(self, "quick_trans_src_edit") and self.quick_trans_src_edit:
            self.quick_trans_src_edit.setStyleSheet(f"""
                QTextEdit {{
                    background-color: {C.get('input_bg', '#1e1e1e')};
                    color: {C.get('text', '#f0f0f0')};
                    border: 1px solid {C.get('border_light', '#3d3d3d')};
                    border-radius: 8px;
                    padding: 10px;
                    font-size: 13px;
                    line-height: 1.4;
                }}
                QTextEdit:focus {{
                    border: 1px solid {C.get('accent', '#7c5cfc')};
                }}
            """)

        # Target output text area
        if hasattr(self, "quick_trans_tgt_edit") and self.quick_trans_tgt_edit:
            self.quick_trans_tgt_edit.setStyleSheet(f"""
                QTextEdit {{
                    background-color: {C.get('card', '#222222')};
                    color: {C.get('text', '#f0f0f0')};
                    border: 1px solid {C.get('border_light', '#3d3d3d')};
                    border-radius: 8px;
                    padding: 10px;
                    font-size: 13px;
                    line-height: 1.4;
                }}
                QTextEdit:focus {{
                    border: 1px solid {C.get('accent', '#7c5cfc')};
                }}
            """)

        # Primary translate button
        if hasattr(self, "btn_quick_trans_run") and self.btn_quick_trans_run:
            self.btn_quick_trans_run.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C.get('accent', '#7c5cfc')};
                    color: #ffffff;
                    border: 1px solid {C.get('accent_hover', '#9071ff')};
                    border-radius: 6px;
                    padding: 6px 18px;
                    font-weight: bold;
                    font-size: 12px;
                    min-height: 22px;
                }}
                QPushButton:hover {{
                    background-color: {C.get('accent_hover', '#9071ff')};
                    border-color: {C.get('accent_hover', '#9071ff')};
                }}
                QPushButton:pressed {{
                    background-color: {C.get('accent', '#7c5cfc')};
                }}
            """)

        # Copy button
        if hasattr(self, "btn_quick_trans_copy") and self.btn_quick_trans_copy:
            self.btn_quick_trans_copy.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C.get('card', '#252525')};
                    color: {C.get('text', '#ffffff')};
                    border: 1px solid {C.get('border_light', '#444444')};
                    border-radius: 6px;
                    padding: 5px 14px;
                    font-size: 12px;
                    font-weight: 600;
                    min-height: 20px;
                }}
                QPushButton:hover {{
                    background-color: {C.get('card_hover', '#2d2d2d')};
                    border-color: {C.get('accent', '#7c5cfc')};
                    color: {C.get('accent', '#7c5cfc')};
                }}
                QPushButton:pressed {{
                    background-color: {C.get('input_bg', '#1e1e1e')};
                }}
            """)

        # Clear button
        if hasattr(self, "btn_quick_trans_clear") and self.btn_quick_trans_clear:
            self.btn_quick_trans_clear.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C.get('card', '#252525')};
                    color: {C.get('text_dim', '#aaaaaa')};
                    border: 1px solid {C.get('border_light', '#444444')};
                    border-radius: 6px;
                    padding: 5px 14px;
                    font-size: 12px;
                    font-weight: 600;
                    min-height: 20px;
                }}
                QPushButton:hover {{
                    background-color: {C.get('card_hover', '#2d2d2d')};
                    border-color: {C.get('red', '#ff4d4f')};
                    color: {C.get('red', '#ff4d4f')};
                }}
                QPushButton:pressed {{
                    background-color: {C.get('input_bg', '#1e1e1e')};
                }}
            """)

        # Swap button
        if hasattr(self, "btn_quick_trans_swap") and self.btn_quick_trans_swap:
            self.btn_quick_trans_swap.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C.get('card', '#252525')};
                    color: {C.get('text', '#ffffff')};
                    border: 1px solid {C.get('border_light', '#444444')};
                    border-radius: 6px;
                    font-size: 15px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: {C.get('card_hover', '#2d2d2d')};
                    border-color: {C.get('accent', '#7c5cfc')};
                    color: {C.get('accent', '#7c5cfc')};
                }}
                QPushButton:pressed {{
                    background-color: {C.get('input_bg', '#1e1e1e')};
                }}
            """)

        # Language Combos
        combo_qss = f"""
            QComboBox {{
                background-color: {C.get('input_bg', '#1e1e1e')};
                color: {C.get('text', '#f0f0f0')};
                border: 1px solid {C.get('border_light', '#444444')};
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
                min-width: 130px;
            }}
            QComboBox:hover {{
                border-color: {C.get('accent', '#7c5cfc')};
            }}
        """
        if hasattr(self, "quick_trans_src_combo") and self.quick_trans_src_combo:
            self.quick_trans_src_combo.setStyleSheet(combo_qss)
        if hasattr(self, "quick_trans_tgt_combo") and self.quick_trans_tgt_combo:
            self.quick_trans_tgt_combo.setStyleSheet(combo_qss)

        # Labels
        if hasattr(self, "quick_trans_status_lbl") and self.quick_trans_status_lbl:
            self.quick_trans_status_lbl.setStyleSheet(f"color: {C.get('accent', '#7c5cfc')}; font-size: 11px; font-weight: bold; padding: 0 4px;")
        if hasattr(self, "quick_trans_char_count") and self.quick_trans_char_count:
            self.quick_trans_char_count.setStyleSheet(f"color: {C.get('text_muted', '#888888')}; font-size: 11px;")
        if hasattr(self, "quick_trans_engine_lbl") and self.quick_trans_engine_lbl:
            self.quick_trans_engine_lbl.setStyleSheet(f"color: {C.get('text_muted', '#888888')}; font-size: 11px;")
        if hasattr(self, "lbl_quick_src") and self.lbl_quick_src:
            self.lbl_quick_src.setStyleSheet(f"color: {C.get('text_dim', '#aaaaaa')}; font-size: 11px; font-weight: bold;")
        if hasattr(self, "lbl_quick_tgt") and self.lbl_quick_tgt:
            self.lbl_quick_tgt.setStyleSheet(f"color: {C.get('text_dim', '#aaaaaa')}; font-size: 11px; font-weight: bold;")

    def _get_quick_engine_display(self):
        eng = getattr(state, "translation_engine", "google_api")
        if eng.startswith("local_"):
            fname = eng[len("local_"):]
            from core.model_manager import SUPPORTED_MODELS
            meta = SUPPORTED_MODELS.get(fname)
            title = meta["title"] if meta else fname.replace(".gguf", "")
            eng_name = f"Local AI ({title})"
        elif eng in ("google_api", "fast_google"):
            eng_name = "Google Quick"
        elif eng == "google_web_rpc":
            eng_name = "Google Web RPC"
        elif eng in ("google", "google2"):
            eng_name = "Google Chrome JS"
        elif eng == "yandex_chrome":
            eng_name = "Yandex Chrome JS"
        elif eng == "ts_google":
            eng_name = "Translators (Google)"
        elif eng == "ts_bing":
            eng_name = "Translators (Bing)"
        elif eng == "ts_yandex":
            eng_name = "Translators (Yandex)"
        else:
            eng_name = eng
        return tr("quick_trans_engine_info", engine=eng_name)

    def on_quick_src_text_changed(self):
        text = self.quick_trans_src_edit.toPlainText()
        self.quick_trans_char_count.setText(tr("quick_trans_char_count", count=len(text)))
        if not text.strip():
            self.quick_trans_tgt_edit.clear()
            self.quick_trans_status_lbl.setText(tr("quick_trans_ready"))
            self.quick_trans_debounce_timer.stop()
            return

        self.quick_trans_status_lbl.setText("...")
        self.quick_trans_debounce_timer.start(500)

    def on_quick_lang_changed(self, text=None):
        if hasattr(self, "quick_trans_src_edit") and self.quick_trans_src_edit.toPlainText().strip():
            self.quick_trans_debounce_timer.start(300)

    def on_quick_swap_clicked(self):
        src_name = self.quick_trans_src_combo.currentText()
        tgt_name = self.quick_trans_tgt_combo.currentText()

        # Swap languages if source is not Auto Detect
        if src_name != "Auto Detect":
            if src_name in self.target_langs:
                self.quick_trans_tgt_combo.setCurrentText(src_name)
            if tgt_name in self.source_langs:
                self.quick_trans_src_combo.setCurrentText(tgt_name)

        # Swap text contents
        src_text = self.quick_trans_src_edit.toPlainText()
        tgt_text = self.quick_trans_tgt_edit.toPlainText()
        self.quick_trans_src_edit.blockSignals(True)
        self.quick_trans_src_edit.setPlainText(tgt_text)
        self.quick_trans_src_edit.blockSignals(False)
        self.quick_trans_tgt_edit.setPlainText(src_text)

        if tgt_text.strip():
            self.trigger_quick_translation()

    def on_quick_clear_clicked(self):
        self.quick_trans_src_edit.clear()
        self.quick_trans_tgt_edit.clear()
        self.quick_trans_status_lbl.setText(tr("quick_trans_ready"))

    def on_quick_copy_clicked(self):
        text = self.quick_trans_tgt_edit.toPlainText()
        if text:
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.quick_trans_status_lbl.setText(tr("quick_trans_copied"))
            QTimer.singleShot(2000, lambda: self.quick_trans_status_lbl.setText(tr("quick_trans_ready")))

    def trigger_quick_translation(self):
        self.quick_trans_debounce_timer.stop()
        text = self.quick_trans_src_edit.toPlainText().strip()
        if not text:
            self.quick_trans_tgt_edit.clear()
            self.quick_trans_status_lbl.setText(tr("quick_trans_ready"))
            return

        src_name = self.quick_trans_src_combo.currentText()
        tgt_name = self.quick_trans_tgt_combo.currentText()
        src_code = self.source_langs.get(src_name, "auto")
        tgt_code = self.target_langs.get(tgt_name, "tr")
        engine = getattr(state, "translation_engine", "google_api")

        self.quick_trans_status_lbl.setText(tr("quick_trans_translating"))
        self.quick_trans_engine_lbl.setText(self._get_quick_engine_display())

        self._latest_quick_trans_id += 1
        req_id = str(self._latest_quick_trans_id)

        # Kill running worker if still processing
        if self._quick_trans_worker is not None and self._quick_trans_worker.isRunning():
            try:
                self._quick_trans_worker.terminate()
            except Exception:
                pass

        self._quick_trans_worker = QuickTranslateWorker(req_id, text, engine, src_code, tgt_code)
        self._quick_trans_worker.finished.connect(self._on_quick_trans_finished)
        self._quick_trans_worker.start()

    def _on_quick_trans_finished(self, req_id: str, result: str, success: bool, err_msg: str):
        if req_id != str(self._latest_quick_trans_id):
            return

        if success:
            self.quick_trans_tgt_edit.setPlainText(result)
            self.quick_trans_status_lbl.setText("✓ " + tr("quick_trans_ready"))
        else:
            self.quick_trans_tgt_edit.setPlainText(f"[Çeviri Hatası: {err_msg}]" if getattr(state, "app_language", "tr") == "tr" else f"[Translation Error: {err_msg}]")
            self.quick_trans_status_lbl.setText("⚠ " + (err_msg[:20] if err_msg else "Error"))

    def _build_tools(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for ToolsPage."""
        # 7. Translate / Tools Page
        if hasattr(self, "tools_title_lbl"): self.tools_title_lbl.setText(tr("translate_title"))
        if hasattr(self, "card_interactive_translate") and hasattr(self.card_interactive_translate, "hdr_label") and self.card_interactive_translate.hdr_label:
            self.card_interactive_translate.hdr_label.setText(tr("card_quick_translate"))
        if hasattr(self, "lbl_quick_src"): self.lbl_quick_src.setText(tr("lbl_src_lang"))
        if hasattr(self, "lbl_quick_tgt"): self.lbl_quick_tgt.setText(tr("lbl_target_lang"))
        if hasattr(self, "btn_quick_trans_run"): self.btn_quick_trans_run.setText(f"🌐  {tr('btn_quick_translate')}")
        if hasattr(self, "btn_quick_trans_swap"): self.btn_quick_trans_swap.setToolTip(tr("btn_quick_swap"))
        if hasattr(self, "btn_quick_trans_clear"): self.btn_quick_trans_clear.setText(f"✕  {tr('btn_quick_clear')}")
        if hasattr(self, "btn_quick_trans_copy"): self.btn_quick_trans_copy.setText(f"📋  {tr('btn_quick_copy')}")
        if hasattr(self, "quick_trans_src_edit"): self.quick_trans_src_edit.setPlaceholderText(tr("ph_quick_translate_src"))
        if hasattr(self, "quick_trans_tgt_edit"): self.quick_trans_tgt_edit.setPlaceholderText(tr("ph_quick_translate_tgt"))
        if hasattr(self, "quick_trans_engine_lbl"): self.quick_trans_engine_lbl.setText(self._get_quick_engine_display())
        if hasattr(self, "card_tools_lang") and self.card_tools_lang.hdr_label: self.card_tools_lang.hdr_label.setText(tr("card_lang_settings"))
        if hasattr(self, "lbl_src_lang_title"): self.lbl_src_lang_title.setText(tr("lbl_src_lang"))
        if hasattr(self, "src_lang_menu"): self.src_lang_menu.setToolTip(tr("tt_src_lang"))
        if hasattr(self, "lbl_target_lang_title"): self.lbl_target_lang_title.setText(tr("lbl_target_lang"))
        if hasattr(self, "target_lang_menu"): self.target_lang_menu.setToolTip(tr("tt_target_lang"))
        if hasattr(self, "card_tools_style") and self.card_tools_style.hdr_label: self.card_tools_style.hdr_label.setText(tr("card_text_styling"))
        if hasattr(self, "lbl_font_title"): self.lbl_font_title.setText(tr("lbl_font"))
        if hasattr(self, "font_menu"): self.font_menu.setToolTip(tr("tt_font"))
        if hasattr(self, "text_font_bold_cb"): self.text_font_bold_cb.setText(tr("cb_bold"))
        if hasattr(self, "trans_stroke_cb"): self.trans_stroke_cb.setText(tr("cb_enable_outline"))
        if hasattr(self, "lbl_thickness_title"): self.lbl_thickness_title.setText(tr("lbl_thickness"))
        if hasattr(self, "lbl_text_color_title"): self.lbl_text_color_title.setText(tr("lbl_text_color_btn"))
        if hasattr(self, "lbl_outline_color_title"): self.lbl_outline_color_title.setText(tr("lbl_outline_color_btn"))
        if hasattr(self, "lbl_preview_title"): self.lbl_preview_title.setText(tr("lbl_live_preview"))
        if hasattr(self, "lbl_inpaint_font_size_title"):
            self.lbl_inpaint_font_size_title.setText(tr("lbl_inpaint_font_size"))
            self.lbl_inpaint_font_size_title.setToolTip(tr("tt_inpaint_font_size"))
        if hasattr(self, "inpaint_font_auto_cb"):
            self.inpaint_font_auto_cb.setText(tr("cb_inpaint_font_auto"))
            self.inpaint_font_auto_cb.setToolTip(tr("tt_inpaint_font_size"))
        if hasattr(self, "inpaint_font_spin"):
            self.inpaint_font_spin.setToolTip(tr("tt_inpaint_font_size"))

        if hasattr(self, "lbl_box_customization_title"): self.lbl_box_customization_title.setText(f"📐  {tr('card_overlay_box')}")
        active_tab = getattr(state, "active_box_type", "luna")
        if hasattr(self, "btn_tab_luna"):
            self.btn_tab_luna.setText(f"{tr('tab_lunahook_box')}  [✓ {tr('lbl_active')}]" if active_tab == "luna" else tr("tab_lunahook_box"))
        if hasattr(self, "btn_tab_ocr"):
            self.btn_tab_ocr.setText(f"{tr('tab_ocr_box')}  [✓ {tr('lbl_active')}]" if active_tab == "ocr" else tr("tab_ocr_box"))
        if hasattr(self, "lbl_box_active_hint"): self.lbl_box_active_hint.setText(tr("lbl_box_active_note"))
        if hasattr(self, "lbl_luna_font_family"): self.lbl_luna_font_family.setText(tr("lbl_font_family"))
        if hasattr(self, "luna_font_bold_cb"): self.luna_font_bold_cb.setText(tr("cb_bold"))
        if hasattr(self, "lbl_luna_box_style"): self.lbl_luna_box_style.setText(tr("lbl_luna_box_style"))
        if hasattr(self, "lbl_luna_accent"): self.lbl_luna_accent.setText(tr("lbl_luna_accent"))
        if hasattr(self, "lbl_luna_opacity_title"): self.lbl_luna_opacity_title.setText(tr("lbl_luna_opacity"))
        if hasattr(self, "btn_luna_edit_geom"): self.btn_luna_edit_geom.setText(f"📐  {tr('btn_luna_edit_geom')}")
        if hasattr(self, "btn_luna_reset_geom"): self.btn_luna_reset_geom.setText(f"🔄  {tr('btn_luna_reset_geom')}")
        if hasattr(self, "card_live_box") and hasattr(self.card_live_box, "hdr_label") and self.card_live_box.hdr_label: self.card_live_box.hdr_label.setText(tr("card_overlay_box"))
        if hasattr(self, "lbl_box_style_title"): self.lbl_box_style_title.setText(tr("lbl_box_style"))
        if hasattr(self, "live_sub_box_style_menu"):
            self.live_sub_box_style_menu.blockSignals(True)
            self.live_sub_box_style_menu.clear()
            self.live_sub_box_style_menu.addItems([
                tr("box_style_brackets"),
                tr("box_style_cyber"),
                tr("box_style_anime"),
                tr("box_style_cinematic"),
                tr("box_style_chamfer"),
                tr("box_style_pill")
            ])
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
        if hasattr(self, "lbl_bg_mode_title"): self.lbl_bg_mode_title.setText(tr("lbl_bg_mode"))
        if hasattr(self, "live_sub_bg_menu"):
            self.live_sub_bg_menu.blockSignals(True)
            self.live_sub_bg_menu.clear()
            self.live_sub_bg_menu.addItems([tr("bg_solid")])
            self.live_sub_bg_menu.setCurrentText(tr("bg_solid"))
            self.live_sub_bg_menu.blockSignals(False)
        if hasattr(self, "lbl_border_color_title"): self.lbl_border_color_title.setText(tr("lbl_border_color"))
        if hasattr(self, "live_sub_border_menu"):
            self.live_sub_border_menu.blockSignals(True)
            self.live_sub_border_menu.clear()
            self.live_sub_border_menu.addItems([tr("color_white"), tr("color_cyan"), tr("color_red"), tr("color_green"), tr("color_yellow"), tr("color_orange"), tr("border_none")])
            reverse_color = {"#ffffff": tr("color_white"), "#00ffff": tr("color_cyan"), "#ff4757": tr("color_red"), "#2ed573": tr("color_green"), "#ffa502": tr("color_yellow"), "#ff7f50": tr("color_orange"), "None": tr("border_none")}
            self.live_sub_border_menu.setCurrentText(reverse_color.get(getattr(state, "live_sub_border_color", "#ffffff"), tr("color_white")))
            self.live_sub_border_menu.blockSignals(False)
        if hasattr(self, "btn_edit_geom"):
            self.btn_edit_geom.setText(f"📐  {tr('btn_edit_geom')}")
            self.btn_edit_geom.setToolTip(tr("tt_edit_geom"))
        if hasattr(self, "btn_reset_geom"):
            self.btn_reset_geom.setText(f"🔄  {tr('btn_reset_geom')}")
            self.btn_reset_geom.setToolTip(tr("tt_reset_geom"))

        if hasattr(self, "card_disp") and self.card_disp.hdr_label: self.card_disp.hdr_label.setText(tr("card_appearance"))
        if hasattr(self, "lbl_pm"): self.lbl_pm.setText(tr("lbl_placement_mode"))
        if hasattr(self, "pm_combo"):
            self.pm_combo.blockSignals(True)
            self.pm_combo.clear()
            self.pm_combo.addItems([tr("pm_dialogue_box"), tr("pm_accurate_flow"), tr("pm_accurate")])
            self.pm_combo.setToolTip(tr("tt_placement_mode"))
            pm_rev = {
                "Dialogue Box": tr("pm_dialogue_box"),
                "Accurate Flow": tr("pm_accurate_flow"),
                "Accurate": tr("pm_accurate"),
            }
            self.pm_combo.setCurrentText(pm_rev.get(getattr(state, "placement_mode", "Dialogue Box"), tr("pm_dialogue_box")))
            self.pm_combo.blockSignals(False)
        self._update_pm_desc()
        if hasattr(self, "lbl_mult"): self.lbl_mult.setText(tr("lbl_gap_mult"))
        if hasattr(self, "lbl_mult_desc"): self.lbl_mult_desc.setText(tr("lbl_mult_desc"))
        if hasattr(self, "lbl_ratio"): self.lbl_ratio.setText(tr("lbl_break_ratio"))
        if hasattr(self, "lbl_ratio_desc"): self.lbl_ratio_desc.setText(tr("lbl_ratio_desc"))

        # Chrome & Engine Cards
        if hasattr(self, "card_chrome") and hasattr(self.card_chrome, "hdr_label") and self.card_chrome.hdr_label:
            self.card_chrome.hdr_label.setText(tr("card_chrome"))
        if hasattr(self, "lbl_active_engine"):
            self.lbl_active_engine.setText(tr("lbl_active_engine"))
        if hasattr(self, "lbl_chrome_path"):
            c_path = getattr(state, 'chrome_path', '') or tr("lbl_chrome_path_auto")
            self.lbl_chrome_path.setText(tr("lbl_chrome_path", path=c_path))
        if hasattr(self, "btn_chrome"):
            self.btn_chrome.setText(tr("btn_select_chrome"))
            self.btn_chrome.setToolTip(tr("tt_btn_chrome"))
        if hasattr(self, "btn_clear_chrome_cache"):
            self.btn_clear_chrome_cache.setText(tr("btn_clear_chrome_cache"))
            self.btn_clear_chrome_cache.setToolTip(tr("tt_clear_chrome_cache"))
        if hasattr(self, "auto_start_chrome_cb"):
            self.auto_start_chrome_cb.setText(tr("cb_auto_start_chrome"))
            self.auto_start_chrome_cb.setToolTip(tr("tt_auto_chrome"))
        if hasattr(self, "chrome_daemon_cb"):
            self.chrome_daemon_cb.setText(tr("cb_chrome_daemon_mode"))
            self.chrome_daemon_cb.setToolTip(tr("tt_chrome_daemon_mode"))
        if hasattr(self, "auto_load_local_model_cb"):
            self.auto_load_local_model_cb.setText(tr("cb_auto_load_local_model"))
            self.auto_load_local_model_cb.setToolTip(tr("tt_auto_load_local_model"))
        if hasattr(self, "card_local_ai") and hasattr(self.card_local_ai, "hdr_label") and self.card_local_ai.hdr_label:
            self.card_local_ai.hdr_label.setText(tr("card_local_ai"))
        if hasattr(self, "lbl_models_folder"):
            self.lbl_models_folder.setText(tr("lbl_local_models_folder"))
        if hasattr(self, "btn_browse_models"):
            self.btn_browse_models.setText(tr("btn_browse_models_folder"))
            self.btn_browse_models.setToolTip(tr("tt_browse_models_folder"))
        if hasattr(self, "lbl_active_local_model"):
            self.lbl_active_local_model.setText(tr("lbl_active_local_model"))
        if hasattr(self, "btn_delete_active_model"):
            self.btn_delete_active_model.setText(tr("btn_delete_active_model"))
            self.btn_delete_active_model.setToolTip(tr("tt_delete_model"))
        if hasattr(self, "btn_purge_vram"):
            self.btn_purge_vram.setText(tr("btn_purge_local_vram"))
            self.btn_purge_vram.setToolTip(tr("tt_purge_local_vram"))
        if hasattr(self, "lbl_hf_title"):
            self.lbl_hf_title.setText(tr("lbl_available_downloads"))
        if hasattr(self, "lbl_custom_download"):
            self.lbl_custom_download.setText(tr("lbl_custom_download_title"))
        if hasattr(self, "txt_custom_model_url"):
            self.txt_custom_model_url.setPlaceholderText(tr("ph_custom_download_url"))
        if hasattr(self, "btn_custom_download"):
            self.btn_custom_download.setText(tr("btn_custom_download"))
            self.btn_custom_download.setToolTip(tr("tt_custom_download"))
        try:
            from core.model_manager import SUPPORTED_MODELS
            for key, widgets in getattr(self, "hf_download_widgets", {}).items():
                mdata = SUPPORTED_MODELS.get(key)
                if not mdata:
                    continue
                desc_lbl = widgets.get("desc_lbl")
                if desc_lbl:
                    desc_key = mdata.get("desc_key")
                    desc_text = tr(desc_key) if desc_key else (
                        mdata["desc_tr"] if getattr(state, "app_language", "tr") == "tr" else mdata["desc_en"]
                    )
                    desc_lbl.setText(desc_text)
                btn_del = widgets.get("btn_del")
                if btn_del:
                    btn_del.setText(tr("btn_delete_model"))
                    btn_del.setToolTip(tr("tt_delete_model"))
        except Exception:
            pass
        if hasattr(self, "btn_load_unload_vram"):
            is_loaded = False
            try:
                from core.local_llm_engine import get_local_engine
                is_loaded = get_local_engine().is_model_loaded()
            except Exception:
                pass
            self.btn_load_unload_vram.setText(f"🧹 {tr('btn_unload_model')}" if is_loaded else f"⚡ {tr('btn_load_model')}")
        if hasattr(self, "refresh_local_models_ui") and not getattr(self, "_initial_scan_pending", False):
            self.refresh_local_models_ui()

    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to ToolsPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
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

        if hasattr(self, "tools_title_lbl") and self.tools_title_lbl:
            self.tools_title_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")
        if hasattr(self, "lbl_active_engine") and self.lbl_active_engine:
            self.lbl_active_engine.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C['text']};")
        if hasattr(self, "lbl_chrome_path") and self.lbl_chrome_path:
            self.lbl_chrome_path.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; margin-top: 4px;")
        if hasattr(self, "lbl_pm_note") and self.lbl_pm_note:
            self.lbl_pm_note.setStyleSheet(f"font-size: 11px; color: {C['text_dim']};")
        if hasattr(self, "lbl_hide_delay") and self.lbl_hide_delay:
            self.lbl_hide_delay.setStyleSheet(f"color: {C['yellow']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "_update_trans_engine_desc"):
            self._update_trans_engine_desc()

        if hasattr(self, "txt_models_folder") and self.txt_models_folder:
            self.txt_models_folder.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; padding: 4px 8px; background: {C.get('input_bg', '#1e1e1e')}; border-radius: 4px;")
        if hasattr(self, "btn_browse_models") and self.btn_browse_models:
            self.btn_browse_models.setStyleSheet(f"background: {C.get('card', '#252525')}; border: 1px solid {C['border']}; color: {C['text']}; padding: 4px 12px; border-radius: 4px;")
        if hasattr(self, "btn_clear_chrome_cache") and self.btn_clear_chrome_cache:
            self.btn_clear_chrome_cache.setStyleSheet(f"""
                QPushButton {{
                    background: {C.get('card', '#252525')};
                    border: 1px solid {C['border']};
                    color: {C['text']};
                    padding: 5px 12px;
                    border-radius: 6px;
                }}
                QPushButton:hover {{
                    background: {C.get('card_hover', C['input_bg'])};
                    border-color: {C['accent']};
                }}
                QPushButton:pressed {{
                    background: {C['input_bg']};
                }}
                QPushButton:disabled {{
                    color: {C['text_dim']};
                    border-color: {C['border']};
                }}
            """)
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

        # Re-apply button colors without duplicating the deferred initial disk scan
        if hasattr(self, "refresh_local_models_ui") and not getattr(self, "_initial_scan_pending", False):
            self.refresh_local_models_ui()
        if hasattr(self, "_update_vram_status_ui"):
            self._update_vram_status_ui()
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

        # Active box toggle tab buttons
        if hasattr(self, "_set_box_tab") and hasattr(self, "btn_tab_luna") and self.btn_tab_luna:
            active_tab = getattr(state, "active_box_type", "luna")
            self._set_box_tab(active_tab)

        # --- 4. Interactive Quick Translation Card Dynamic Theme Styling ---
        self._update_quick_trans_styles(C)


    def _sync_stage1_langs_from_tools(self, src_code=None, tgt_code=None):
        """Synchronizes Translation Language Settings with LunaHook Stage 1 languages."""
        if src_code is not None:
            state.lunahook_stage1_src = src_code
        if tgt_code is not None:
            state.lunahook_stage1_tgt = tgt_code
            state.lunahook_stage2_src = tgt_code
        if self.main_window and "lunahook" in getattr(self.main_window, "pages", {}):
            luna_page = self.main_window.pages["lunahook"]
            if hasattr(luna_page, "sync_s1_langs_from_state"):
                luna_page.sync_s1_langs_from_state()

    def on_lang_change(self, val):
        new_lang = getattr(self, "source_langs", {}).get(val, "en")
        if getattr(state, "source_lang", "en") != new_lang or getattr(state, "lunahook_stage1_src", None) != new_lang:
            state.source_lang = new_lang
            self._sync_stage1_langs_from_tools(src_code=new_lang)
            import config
            config.save_config()
            import core.ocr_engine as ocr_engine
            ocr_engine.reset_ocr_translation_caches()
            from ui.logger import log_sys
            log_sys(f"[INFO] Source language changed: {new_lang.upper()}")
            trans_mod.sync_google_js_languages(new_lang, getattr(state, "target_lang", "tr"))

    def on_target_lang_change(self, val):
        new_lang = self.target_langs.get(val, "tr")
        if getattr(state, "target_lang", "tr") != new_lang or getattr(state, "lunahook_stage1_tgt", None) != new_lang:
            state.target_lang = new_lang
            self._sync_stage1_langs_from_tools(tgt_code=new_lang)
            import config
            config.save_config()
            import core.ocr_engine as ocr_engine
            ocr_engine.reset_ocr_translation_caches()
            from ui.logger import log_sys
            log_sys(f"[INFO] Target language changed: {new_lang.upper()}")
            trans_mod.sync_google_js_languages(getattr(state, "source_lang", "en"), new_lang)
            self.update_font_combo()
            self.update_trans_preview()

    def on_select_chrome_button(self):
        import core.translation as trans
        path, _ = QFileDialog.getOpenFileName(self, "Select Chrome Executable", "", "Executables (*.exe)")
        if path:
            state.chrome_path = path
            config.save_config()
            self.lbl_chrome_path.setText(tr("lbl_chrome_path", path=path))

    def on_clear_chrome_cache_click(self):
        """Clears Chrome GPU/shader cache directories on user request in a background thread."""
        if hasattr(self, "btn_clear_chrome_cache") and self.btn_clear_chrome_cache:
            self.btn_clear_chrome_cache.setEnabled(False)

        def _worker():
            removed = 0
            try:
                import core.translation as trans_mod
                removed = trans_mod.clear_chrome_shader_caches(stop_running=True)
            except Exception as ex:
                log_sys(f"[WARN] [ChromeMaintenance] Failed to clear browser cache: {ex}")

            def _done():
                if hasattr(self, "btn_clear_chrome_cache") and self.btn_clear_chrome_cache:
                    self.btn_clear_chrome_cache.setEnabled(True)
                if getattr(state, "overlay_instance", None):
                    state.overlay_instance.show_message(tr("msg_chrome_cache_cleared", count=removed))
                self.refresh_dashboard()

            if hasattr(state, "ui_queue"):
                state.ui_queue.put(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def on_auto_start_chrome_cb(self):
        state.auto_start_chrome = self.auto_start_chrome_cb.isChecked()
        config.save_config()

    def on_chrome_daemon_cb(self):
        enabled = self.chrome_daemon_cb.isChecked()
        import core.translation as trans_mod
        trans_mod.set_chrome_daemon_mode(enabled)

    def _get_trans_engines_map(self):
        engines = {
            tr("engine_google_web_rpc"): "google_web_rpc",
            tr("engine_google_api"): "google_api",
            tr("engine_ts_google"): "ts_google",
            tr("engine_ts_bing"): "ts_bing",
            tr("engine_ts_yandex"): "ts_yandex",
            tr("engine_google_chrome"): "google",
            tr("engine_yandex_chrome"): "yandex_chrome",
        }
        from core.model_manager import scan_local_models, SUPPORTED_MODELS
        scanned = scan_local_models(getattr(state, "local_models_dir", ""))
        for m in scanned:
            fname = m["filename"]
            meta = SUPPORTED_MODELS.get(fname)
            title = meta["title"] if meta else fname
            disp_name = f"🦙 {title} (Vulkan / Offline)"
            engines[disp_name] = f"local_{fname}"
        return engines

    def on_trans_engine_change(self, val):
        engines_map = getattr(self, "trans_engines_map", None) or self._get_trans_engines_map()
        engine_key = engines_map.get(val, "google_api")
        old_engine = getattr(state, "translation_engine", "google_api")
        if old_engine != engine_key or engine_key.startswith("local_"):
            state.translation_engine = engine_key
            # Sync Stage 1 engine so changing engine in Translation tab reliably updates Stage 1
            state.lunahook_stage1_engine = engine_key
            if hasattr(self, "lunahook_s1_engine_combo"):
                self.lunahook_s1_engine_combo.blockSignals(True)
                for i in range(self.lunahook_s1_engine_combo.count()):
                    if self.lunahook_s1_engine_combo.itemData(i) == engine_key:
                        self.lunahook_s1_engine_combo.setCurrentIndex(i)
                        break
                self.lunahook_s1_engine_combo.blockSignals(False)
            if self.main_window and "lunahook" in getattr(self.main_window, "pages", {}):
                luna_page = self.main_window.pages["lunahook"]
                if hasattr(luna_page, "lunahook_s1_engine_combo"):
                    luna_page.lunahook_s1_engine_combo.blockSignals(True)
                    for i in range(luna_page.lunahook_s1_engine_combo.count()):
                        if luna_page.lunahook_s1_engine_combo.itemData(i) == engine_key:
                            luna_page.lunahook_s1_engine_combo.setCurrentIndex(i)
                            break
                    luna_page.lunahook_s1_engine_combo.blockSignals(False)
                if hasattr(luna_page, "_update_s2_engine_combo_colors"):
                    luna_page._update_s2_engine_combo_colors()
            import core.ocr_engine as ocr_engine
            ocr_engine.reset_ocr_translation_caches()
            import core.translation as trans_mod
            # Stop existing Chrome and Node processes for single engine mode
            trans_mod.stop_google(force=False)
            if engine_key in ["google", "yandex_chrome"] or trans_mod.is_chrome_needed():
                threading.Thread(target=trans_mod.start_google, daemon=True).start()
            
            # If selecting a local model, sync state.local_active_model & switch in VRAM
            if engine_key.startswith("local_"):
                fname = engine_key[len("local_"):]
                state.local_active_model = fname
                if hasattr(self, "combo_local_models"):
                    for i in range(self.combo_local_models.count()):
                        if self.combo_local_models.itemData(i) == fname:
                            self.combo_local_models.blockSignals(True)
                            self.combo_local_models.setCurrentIndex(i)
                            self.combo_local_models.blockSignals(False)
                            break
                threading.Thread(target=self._async_switch_local_model, args=(fname,), daemon=True).start()
            else:
                from core.local_llm_engine import unload_local_llm_if_unused
                unload_local_llm_if_unused(notify_ui=True, async_unload=True)
            
            config.save_config()
            self._update_trans_engine_desc()
            if hasattr(self, "quick_trans_engine_lbl"):
                self.quick_trans_engine_lbl.setText(self._get_quick_engine_display())
            log_engine_name = "translate_a/single" if engine_key == "google_api" else engine_key.upper()
            log_sys(f"[INFO] [Engine] Translation engine changed: {log_engine_name}")
            state.ui_queue.put(lambda: state.overlay_instance.show_message(f"Engine: {val}"))
            self.refresh_dashboard()

    def _fmt_engine_disp(self, code):
        if not code: return ""
        if code.startswith("local_"):
            fname = code[len("local_"):]
            from core.model_manager import SUPPORTED_MODELS
            meta = SUPPORTED_MODELS.get(fname)
            return meta["title"] if meta else fname.replace(".gguf", "")
        elif code in ("google_api", "fast_google"): return "Google Quick"
        elif code == "google_web_rpc": return "Google Web RPC"
        elif code in ("google", "google2"): return "Google Chrome JS"
        elif code == "yandex_chrome": return "Yandex Chrome JS"
        elif code in ("ts_google", "translators"): return "Translators (Google)"
        elif code == "ts_bing": return "Translators (Bing)"
        elif code == "ts_yandex": return "Translators (Yandex)"
        return code

    def _update_trans_engine_desc(self):
        if not hasattr(self, "lbl_trans_engine_desc"): return
        engine_code = getattr(state, "translation_engine", "google_api")
        if engine_code == "google_web_rpc":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_google_web_rpc"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['accent']}; font-size: 11px;")
        elif engine_code in ["google_api", "fast_google", "translate_a"]:
            self.lbl_trans_engine_desc.setText(tr("engine_desc_google_api"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['green']}; font-size: 11px;")
        elif engine_code in ["local_llm"] or engine_code.startswith("local_"):
            m_name = getattr(state, "local_active_model", "GGUF")
            self.lbl_trans_engine_desc.setText(f"{tr('engine_desc_local_llm')} [{m_name}]")
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['green']}; font-size: 11px;")
        elif engine_code == "ts_google":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_ts_google"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['accent']}; font-size: 11px;")
        elif engine_code == "ts_bing":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_ts_bing"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        elif engine_code == "ts_yandex":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_ts_yandex"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['yellow']}; font-size: 11px;")
        elif engine_code == "google":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_google_chrome"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['accent']}; font-size: 11px;")
        elif engine_code == "yandex_chrome":
            self.lbl_trans_engine_desc.setText(tr("engine_desc_yandex_chrome"))
            self.lbl_trans_engine_desc.setStyleSheet(f"color: {C['accent']}; font-size: 11px;")

        if getattr(state, "lunahook_dual_translate_enabled", False):
            s1_e = getattr(state, "lunahook_stage1_engine", "google_api")
            s2_e = getattr(state, "lunahook_stage2_engine", "google_api")
            s1_name = self._fmt_engine_disp(s1_e)
            s2_name = self._fmt_engine_disp(s2_e)
            prefix = tr("lunahook_dual_title")
            cur_desc = self.lbl_trans_engine_desc.text()
            self.lbl_trans_engine_desc.setText(f"{cur_desc}\n⚡ [{prefix}: 1. {s1_name} ➔ 2. {s2_name}]")

    def on_browse_models_folder(self):
        from PySide6.QtWidgets import QFileDialog
        start_dir = getattr(state, "local_models_dir", "") or os.getcwd()
        chosen = QFileDialog.getExistingDirectory(self, tr("tt_browse_models_folder"), start_dir)
        if chosen and os.path.isdir(chosen):
            state.local_models_dir = chosen
            self.txt_models_folder.setText(chosen)
            config.save_config()
            self.refresh_local_models_ui()
            log_sys(f"[INFO] [LocalLLM] Models folder set to: {chosen}")

    def refresh_local_models_ui(self):
        if not hasattr(self, "combo_local_models"):
            return
        from core.model_manager import scan_local_models, is_model_installed, SUPPORTED_MODELS
        scanned = scan_local_models(getattr(state, "local_models_dir", ""))
        self.combo_local_models.blockSignals(True)
        self.combo_local_models.clear()
        
        current_active = getattr(state, "local_active_model", "")
        found_active = False
        for m in scanned:
            fname = m["filename"]
            meta = SUPPORTED_MODELS.get(fname)
            title = meta["title"] if meta else fname
            disp = f"{title} ({m['size_str']})"
            self.combo_local_models.addItem(disp, fname)
            if fname.lower() == current_active.lower():
                self.combo_local_models.setCurrentIndex(self.combo_local_models.count() - 1)
                found_active = True
                
        if not found_active and scanned:
            self.combo_local_models.setCurrentIndex(0)
            state.local_active_model = scanned[0]["filename"]
            config.save_config()
        elif not scanned:
            self.combo_local_models.addItem("Model bulunamadı (Aşağıdan İndirin)", "")
            
        self.combo_local_models.blockSignals(False)

        # Refresh trans_engine_combo items
        if hasattr(self, "trans_engine_combo"):
            self.trans_engines_map = self._get_trans_engines_map()
            self.trans_engine_combo.blockSignals(True)
            self.trans_engine_combo.clear()
            self.trans_engine_combo.addItems(list(self.trans_engines_map.keys()))
            curr_engine = getattr(state, "translation_engine", "google_api")
            match_key = next((k for k, v in self.trans_engines_map.items() if v == curr_engine), None)
            if not match_key and curr_engine in ["fast_google", "translate_a"]:
                match_key = tr("engine_google_api")
            elif not match_key and curr_engine.startswith("local_"):
                active_m = getattr(state, "local_active_model", "")
                match_key = next((k for k, v in self.trans_engines_map.items() if v == f"local_{active_m}"), None)
            if match_key:
                self.trans_engine_combo.setCurrentText(match_key)
            self.trans_engine_combo.blockSignals(False)

        # Refresh LunaHook dual combos only if LunaHookPage is already instantiated
        if self.main_window and "lunahook" in getattr(self.main_window, "pages", {}):
            luna_page = self.main_window.pages["lunahook"]
            if hasattr(luna_page, "lunahook_s1_engine_combo"):
                luna_page.populate_lunahook_dual_settings()
        
        if hasattr(self, "btn_delete_active_model"):
            self.btn_delete_active_model.setEnabled(bool(scanned))

        for key, widgets in getattr(self, "hf_download_widgets", {}).items():
            btn = widgets["btn"]
            btn_del = widgets.get("btn_del")
            if widgets.get("worker") is not None and widgets["worker"].isRunning():
                if btn_del:
                    btn_del.setVisible(False)
                continue
            installed = is_model_installed(key, getattr(state, "local_models_dir", ""))
            if installed:
                btn.setText(tr("btn_downloaded_model", size=SUPPORTED_MODELS[key]["size_str"]))
                btn.setEnabled(False)
                btn.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; color: {C['green']}; border: 1px solid {C['green']}; font-weight: bold; border-radius: 4px; padding: 4px;")
                if btn_del:
                    btn_del.setVisible(True)
            else:
                btn.setText(tr("btn_download_model", size=SUPPORTED_MODELS[key]["size_str"]))
                btn.setEnabled(True)
                btn.setStyleSheet(f"background: {C['accent']}; color: #ffffff; border: none; font-weight: bold; border-radius: 4px; padding: 4px;")
                if btn_del:
                    btn_del.setVisible(False)
                
        self._update_vram_status_ui()

    def _async_switch_local_model(self, fname):
        from core.local_llm_engine import get_local_engine
        engine = get_local_engine()
        state.local_vram_status = "loading"
        state.ui_queue.put(self._update_vram_status_ui)
        success = engine.load_model(fname)
        state.ui_queue.put(self._update_vram_status_ui)
        state.ui_queue.put(self._update_trans_engine_desc)
        state.ui_queue.put(self.refresh_dashboard)

    def on_local_model_changed(self, text):
        fname = self.combo_local_models.currentData()
        if fname:
            state.local_active_model = fname
            if getattr(state, "translation_engine", "").startswith("local_") or getattr(state, "translation_engine", "") == "local_llm":
                state.translation_engine = f"local_{fname}"
                if hasattr(self, "trans_engine_combo"):
                    match_key = next((k for k, v in self.trans_engines_map.items() if v == f"local_{fname}"), None)
                    if match_key:
                        self.trans_engine_combo.blockSignals(True)
                        self.trans_engine_combo.setCurrentText(match_key)
                        self.trans_engine_combo.blockSignals(False)
            config.save_config()
            log_sys(f"[INFO] [LocalLLM] Active local model set to: {fname}")
            from core.local_llm_engine import get_local_engine, is_local_llm_needed
            if is_local_llm_needed() or get_local_engine().is_model_loaded():
                threading.Thread(target=self._async_switch_local_model, args=(fname,), daemon=True).start()
            self._update_trans_engine_desc()
            self.refresh_dashboard()

    def on_purge_local_vram(self):
        from core.local_llm_engine import get_local_engine
        get_local_engine().unload_model()
        self._update_vram_status_ui()
        state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_vram_purged")))

    def _update_vram_status_ui(self):
        if not hasattr(self, "lbl_vram_status"):
            return
        from core.local_llm_engine import get_local_engine
        engine = get_local_engine()
        if engine.is_model_loaded():
            loaded_name = engine.get_loaded_model_name()
            self.lbl_vram_status.setText(tr("vram_status_loaded", model=loaded_name))
            self.lbl_vram_status.setStyleSheet(f"color: {C['green']}; font-weight: bold;")
            if hasattr(self, "btn_purge_vram"):
                self.btn_purge_vram.setEnabled(True)
        else:
            st = getattr(state, "local_vram_status", "unloaded")
            if st == "loading":
                self.lbl_vram_status.setText(tr("vram_status_loading"))
                self.lbl_vram_status.setStyleSheet(f"color: {C['accent']};")
            elif st == "error":
                self.lbl_vram_status.setText(tr("vram_status_error"))
                self.lbl_vram_status.setStyleSheet(f"color: {'#ffffff'};")
            else:
                self.lbl_vram_status.setText(tr("vram_status_unloaded"))
                self.lbl_vram_status.setStyleSheet(f"color: {C['text_muted']};")
            if hasattr(self, "btn_purge_vram"):
                self.btn_purge_vram.setEnabled(False)

    def on_model_download_click(self, model_key):
        w = self.hf_download_widgets.get(model_key)
        if not w: return
        
        from core.model_manager import ModelDownloadWorker
        worker = ModelDownloadWorker(model_key, getattr(state, "local_models_dir", ""))
        w["worker"] = worker
        w["btn"].setEnabled(False)
        w["btn"].setText(tr("btn_downloading_model"))
        w["pbar"].setVisible(True)
        w["pbar"].setValue(0)
        w["status"].setVisible(True)
        w["status"].setText("Connecting...")
        
        def on_prog(k, pct, spd, sz):
            if k == model_key:
                w["pbar"].setValue(int(pct))
                w["status"].setText(f"{sz} ({spd})")
                
        def on_stat(k, st):
            if k == model_key:
                w["status"].setText(st)
                
        def on_done(k, success, msg):
            if k == model_key:
                w["worker"] = None
                w["pbar"].setVisible(False)
                if success:
                    w["status"].setText("Completed ✓")
                    self.refresh_local_models_ui()
                else:
                    w["btn"].setEnabled(True)
                    w["btn"].setText("Retry")
                    w["status"].setText(f"Error: {msg}")
                    
        worker.progress.connect(on_prog)
        worker.status_changed.connect(on_stat)
        worker.finished.connect(on_done)
        worker.start()

    def on_delete_active_model_click(self):
        curr_active = getattr(state, "local_active_model", "")
        if not curr_active:
            return
        self.confirm_delete_model(curr_active)

    def confirm_delete_model(self, model_key_or_name):
        from core.model_manager import find_model_path, delete_model_file, scan_local_models, SUPPORTED_MODELS
        
        meta = SUPPORTED_MODELS.get(model_key_or_name)
        filename = meta["filename"] if meta else model_key_or_name
        
        path = find_model_path(filename, getattr(state, "local_models_dir", ""))
        if not path or not os.path.exists(path):
            log_sys(f"[WARN] [ModelManager] Model file to delete not found: {filename}")
            return
            
        try:
            sz = os.path.getsize(path)
            sz_gb = sz / (1024 * 1024 * 1024)
            sz_mb = sz / (1024 * 1024)
            sz_str = f"{sz_gb:.2f} GB" if sz_gb >= 1.0 else f"{sz_mb:.0f} MB"
        except Exception:
            sz_str = meta.get("size_str", "Bilinmiyor") if meta else "Bilinmiyor"
            
        dlg = ModelDeleteConfirmDialog(filename, path, sz_str, self)
        if dlg.exec() == QDialog.Accepted:
            success, msg = delete_model_file(filename, getattr(state, "local_models_dir", ""))
            if success:
                # If deleted model was the active model
                if getattr(state, "local_active_model", "").lower() == filename.lower():
                    scanned = scan_local_models(getattr(state, "local_models_dir", ""))
                    if scanned:
                        state.local_active_model = scanned[0]["filename"]
                    else:
                        state.local_active_model = ""
                    config.save_config()
                
                # Refresh UI
                self.refresh_local_models_ui()
                self.refresh_dashboard()
                log_sys(f"[SUCCESS] [LocalLLM] {filename} successfully deleted.")
                state.ui_queue.put(lambda: state.overlay_instance.show_message(f"{filename} silindi ✓") if getattr(state, "overlay_instance", None) else None)
            else:
                log_sys(f"[ERROR] [LocalLLM] Failed to delete model: {msg}")

    def on_custom_model_download_click(self):
        url = self.txt_custom_model_url.text().strip()
        if not url:
            return
        
        # Determine filename from URL
        clean_url = url.split("?")[0]
        filename = clean_url.split("/")[-1]
        if not filename.lower().endswith(".gguf"):
            log_sys(f"[ERROR] [Downloader] URL must point directly to a .gguf file: {url}")
            return
            
        from core.model_manager import ModelDownloadWorker
        self.btn_custom_download.setEnabled(False)
        self.btn_custom_download.setText(tr("btn_downloading_model"))
        self.custom_pbar.setVisible(True)
        self.custom_pbar.setValue(0)
        self.custom_status_lbl.setVisible(True)
        self.custom_status_lbl.setText("Connecting...")
        
        worker = ModelDownloadWorker(filename, getattr(state, "local_models_dir", ""), custom_url=url, custom_filename=filename)
        self.custom_worker = worker
        
        def on_prog(k, pct, spd, sz):
            self.custom_pbar.setValue(int(pct))
            self.custom_status_lbl.setText(f"{sz} ({spd})")
            
        def on_stat(k, st):
            self.custom_status_lbl.setText(st)
            
        def on_done(k, success, msg):
            self.custom_worker = None
            self.custom_pbar.setVisible(False)
            self.btn_custom_download.setEnabled(True)
            self.btn_custom_download.setText(tr("btn_custom_download"))
            if success:
                self.custom_status_lbl.setText("Completed ✓")
                self.txt_custom_model_url.clear()
                self.refresh_local_models_ui()
            else:
                self.custom_status_lbl.setText(f"Error: {msg}")
                
        worker.progress.connect(on_prog)
        worker.status_changed.connect(on_stat)
        worker.finished.connect(on_done)
        worker.start()

    def toggle_local_model_vram(self):
        from core.local_llm_engine import get_local_engine
        engine = get_local_engine()
        if engine.is_model_loaded():
            engine.unload_model()
            self._update_vram_status_ui()
            self.refresh_dashboard()
            if getattr(state, "overlay_instance", None):
                state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_vram_purged"), 2.0))
        else:
            fname = getattr(state, "local_active_model", "")
            if not fname:
                s1_e = getattr(state, "lunahook_stage1_engine", "")
                s2_e = getattr(state, "lunahook_stage2_engine", "")
                if s1_e.startswith("local_"):
                    fname = s1_e[len("local_"):]
                elif s2_e.startswith("local_"):
                    fname = s2_e[len("local_"):]
                else:
                    fname = "Hy-MT3-1.8B-Q4_K_M.gguf"
            import threading
            threading.Thread(target=self._async_switch_local_model, args=(fname,), daemon=True).start()

    def on_auto_load_local_model_cb(self):
        state.auto_load_local_model = self.auto_load_local_model_cb.isChecked()
        config.save_config()
        mode_str = "Açık" if state.auto_load_local_model else "Kapalı"
        log_sys(f"[INFO] [LocalLLM] Auto load model on launch: {mode_str}")

    def update_font_combo(self):
        combos = []
        if hasattr(self, 'text_font_om'): combos.append(self.text_font_om)
        if hasattr(self, 'luna_font_om'): combos.append(self.luna_font_om)
        if not combos: return
        
        current_text = getattr(state, "text_font_family", "Default")
        for cb in combos:
            cb.blockSignals(True)
            cb.clear()
        
        active_lang = getattr(state, "target_lang", "tr")
        
        recs = []
        if active_lang == "ja": recs = ["Yu Gothic UI", "Meiryo", "MS Gothic", "BIZ UDPGothic"]
        elif active_lang == "ko": recs = ["Malgun Gothic", "Batang", "Gulim"]
        elif active_lang in ["zh-cn", "zh-tw", "zh"]: recs = ["Microsoft YaHei", "SimSun", "SimHei"]
        elif active_lang in ["ru", "uk"]: recs = ["Arial", "Times New Roman", "Consolas", "Courier New"]
        elif active_lang == "ar": recs = ["Segoe UI", "Traditional Arabic", "Arial"]
        elif active_lang == "th": recs = ["Leelawadee UI", "Tahoma", "Angsana New"]
        elif active_lang == "hi": recs = ["Nirmala UI", "Mangal"]
        else: recs = ["Segoe UI", "Arial", "Roboto", "Open Sans", "Tahoma", "Trebuchet MS"]
        
        families = getattr(ToolsPage, "_cached_font_families", None)
        if families is None:
            families = list(QFontDatabase.families())
            ToolsPage._cached_font_families = families
        ws = QFontDatabase.Latin
        if active_lang == "ja": ws = QFontDatabase.Japanese
        elif active_lang == "ko": ws = QFontDatabase.Korean
        elif active_lang in ["zh-cn", "zh-tw", "zh"]: ws = QFontDatabase.SimplifiedChinese
        elif active_lang in ["ru", "uk"]: ws = QFontDatabase.Cyrillic
        
        sys_recommended = []
        others = []
        for f in families:
            if f in recs: continue
            if ws != QFontDatabase.Latin and ws in QFontDatabase.writingSystems(f):
                sys_recommended.append(f)
            else:
                others.append(f)
                
        favs = getattr(state, "favorite_fonts", [])
        
        for cb in combos:
            cb.addItem("Default")
            
            if favs:
                cb.insertSeparator(cb.count())
                for f in favs:
                    if f in families:
                        cb.addItem(f)
            
            installed_recs = [f for f in recs if f in families and f not in favs]
            if installed_recs:
                cb.insertSeparator(cb.count())
                for r in installed_recs:
                    cb.addItem(r)
                    
            if sys_recommended:
                sys_rec_filtered = [f for f in sys_recommended if f not in favs]
                if sys_rec_filtered:
                    cb.insertSeparator(cb.count())
                    for r in sys_rec_filtered:
                        cb.addItem(r)
                    
            cb.insertSeparator(cb.count())
            for o in others:
                if o not in favs:
                    cb.addItem(o)
                
            model = cb.model()
            for i in range(cb.count()):
                text = cb.itemText(i)
                if text in favs:
                    model.setData(model.index(i, 0), QColor("#FFD700"), Qt.ForegroundRole)
                elif text in installed_recs or text in sys_recommended:
                    model.setData(model.index(i, 0), QColor("#90EE90"), Qt.ForegroundRole)
                    
            idx = cb.findText(current_text)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            else:
                cb.setCurrentText("Default")
            cb.blockSignals(False)
            
        if hasattr(self, 'btn_fav_font'):
            if current_text in favs:
                self.btn_fav_font.setIcon(self._make_star_icon("#FFD700", True))
            else:
                self.btn_fav_font.setIcon(self._make_star_icon("#888", False))

    def on_fav_font_click(self):
        current_font = self.text_font_om.currentText()
        if current_font == "Default" or not current_font:
            return
            
        favs = getattr(state, "favorite_fonts", [])
        if current_font in favs:
            favs.remove(current_font)
        else:
            favs.append(current_font)
            
        state.favorite_fonts = favs
        import config
        config.save_config()
        
        self.update_font_combo()

    def on_text_font_bold_change(self, state_val):
        state.text_font_bold = (state_val == 2 or state_val is True)
        import config
        config.save_config()
        if hasattr(self, 'luna_font_bold_cb') and self.luna_font_bold_cb.isChecked() != state.text_font_bold:
            self.luna_font_bold_cb.blockSignals(True)
            self.luna_font_bold_cb.setChecked(state.text_font_bold)
            self.luna_font_bold_cb.blockSignals(False)
        if hasattr(self, 'text_font_bold_cb') and self.text_font_bold_cb.isChecked() != state.text_font_bold:
            self.text_font_bold_cb.blockSignals(True)
            self.text_font_bold_cb.setChecked(state.text_font_bold)
            self.text_font_bold_cb.blockSignals(False)
        self.update_trans_preview()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_text_font_change(self, val):
        state.text_font_family = val
        import config
        config.save_config()
        if hasattr(self, 'luna_font_om') and self.luna_font_om.currentText() != val:
            self.luna_font_om.blockSignals(True)
            self.luna_font_om.setCurrentText(val)
            self.luna_font_om.blockSignals(False)
        if hasattr(self, 'text_font_om') and self.text_font_om.currentText() != val:
            self.text_font_om.blockSignals(True)
            self.text_font_om.setCurrentText(val)
            self.text_font_om.blockSignals(False)
        self.update_trans_preview()
        
        if hasattr(self, 'btn_fav_font'):
            if val in getattr(state, "favorite_fonts", []):
                self.btn_fav_font.setIcon(self._make_star_icon("#FFD700", True))
            else:
                self.btn_fav_font.setIcon(self._make_star_icon("#888", False))
            
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def pick_trans_text_color(self):
        color = QColorDialog.getColor(QColor(getattr(state, "trans_text_color", "#ffffff")), self, "Select Color", QColorDialog.DontUseNativeDialog)
        if color.isValid():
            state.trans_text_color = color.name()
            self.trans_text_color_btn.setStyleSheet(f"background-color: {color.name()}; min-width: 30px;")
            import config
            config.save_config()
            self.update_trans_preview()
            import core.ocr_engine as ocr_eng
            ocr_eng.trigger_live_sub_redraw()

    def pick_trans_stroke_color(self):
        color = QColorDialog.getColor(QColor(getattr(state, "trans_stroke_color", "#0a0a0a")), self, "Select Color", QColorDialog.DontUseNativeDialog)
        if color.isValid():
            state.trans_stroke_color = color.name()
            self.trans_stroke_color_btn.setStyleSheet(f"background-color: {color.name()}; min-width: 30px;")
            import config
            config.save_config()
            self.update_trans_preview()
            import core.ocr_engine as ocr_eng
            ocr_eng.trigger_live_sub_redraw()

    def on_trans_stroke_change(self, state_val):
        is_checked = (state_val == 2 or state_val is True)
        state.trans_font_stroke = is_checked
        state.lunahook_box_font_stroke = is_checked
        import config
        config.save_config()
        if hasattr(self, 'luna_stroke_cb') and self.luna_stroke_cb.isChecked() != is_checked:
            self.luna_stroke_cb.blockSignals(True)
            self.luna_stroke_cb.setChecked(is_checked)
            self.luna_stroke_cb.blockSignals(False)
        if hasattr(self, 'trans_stroke_cb') and self.trans_stroke_cb.isChecked() != is_checked:
            self.trans_stroke_cb.blockSignals(True)
            self.trans_stroke_cb.setChecked(is_checked)
            self.trans_stroke_cb.blockSignals(False)
        self.update_trans_preview()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_trans_stroke_width_change(self, val):
        try: state.trans_stroke_width = int(val)
        except: pass
        if hasattr(self, 'lbl_trans_stroke_width'):
            self.lbl_trans_stroke_width.setText(str(state.trans_stroke_width))
        import config
        config.save_config()
        self.update_trans_preview()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_inpaint_font_auto_toggled(self, checked):
        state.inpaint_font_size_auto = bool(checked)
        if hasattr(self, "inpaint_font_spin"):
            self.inpaint_font_spin.setEnabled(not checked)
        import config
        config.save_config()

    def on_inpaint_font_size_changed(self, val):
        state.inpaint_font_size = int(val)
        import config
        config.save_config()

    def update_trans_preview(self):
        if not hasattr(self, 'trans_preview_label') or not self.trans_preview_label:
            return
        import state
        
        target = getattr(state, "target_lang", "tr")
        hello_dict = {
            "tr": "Merhaba Dünya (ğ, ü, ş, ı, ö, ç, İ)",
            "en": "Hello World (A, B, C, a, b, c)",
            "ja": "こんにちは世界 (漢字, ひらがな, カタカナ)",
            "de": "Hallo Welt (ä, ö, ü, ß)",
            "fr": "Bonjour le monde (é, à, è, ù, ç, ë, ï)",
            "es": "Hola Mundo (ñ, á, é, í, ó, ú, ¿, ¡)",
            "ru": "Привет, мир (ё, ж, ч, ш, щ, ъ, ы, ь, э, ю, я)",
            "it": "Ciao Mondo (à, è, é, ì, ò, ù)",
            "ko": "안녕하세요 세계 (가, 힣, 뜌, 쀍)",
            "zh-cn": "你好世界 (简体中文)",
            "zh-tw": "你好世界 (繁體中文)",
            "pt": "Olá Mundo (ç, á, é, í, ó, ú, ã, õ)",
            "nl": "Hallo Wereld (é, ë, ij)",
            "pl": "Witaj Świecie (ą, ć, ę, ł, ń, ó, ś, ź, ż)",
            "ar": "مرحبا بالعالم (العربية)",
            "vi": "Xin chào thế giới (tiếng Việt)",
            "th": "สวัสดีชาวโลก (ภาษาไทย)",
            "hi": "नमस्ते दुनिया (हिंदी)",
            "id": "Halo Dunia (Bahasa Indonesia)",
            "uk": "Привіт, світ (українська)",
            "sv": "Hej världen (å, ä, ö)",
            "el": "Γεια σου κόσμε (Ελληνικά)",
            "cs": "Ahoj světe (č, ď, ě, ň, ř, š, ť, ů, ž)",
            "ro": "Salut Lume (ă, â, î, ș, ț)",
            "hu": "Helló Világ (á, é, í, ó, ö, ő, ú, ü, ű)"
        }
        text = hello_dict.get(target, "Hello World")
        
        w, h = 800, 100
        qimg = QImage(w, h, QImage.Format_ARGB32)
        qimg.fill(QColor(42, 42, 42))
        
        p = QPainter(qimg)
        p.setRenderHint(QPainter.Antialiasing)
        
        font_family = getattr(state, "text_font_family", "Default")
        font_size = 28
        
        if font_family == "Default":
            font = QFont("Segoe UI")
        else:
            font = QFont(font_family)
            
        font.setPixelSize(font_size)
        if getattr(state, "text_font_bold", False):
            font.setBold(True)
            
        font.setStyleStrategy(QFont.PreferAntialias)
        p.setFont(font)
        
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(text)
        tx = (w - tw) // 2
        ty = (h + fm.ascent() - fm.descent()) // 2
        
        if getattr(state, "trans_font_stroke", True):
            path = QPainterPath()
            path.addText(tx, ty, font, text)
            ow = getattr(state, "trans_stroke_width", 1)
            oc = QColor(getattr(state, "trans_stroke_color", "#0a0a0a"))
            pen = QPen(oc, ow, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            
        p.setPen(Qt.NoPen)
        tc = QColor(getattr(state, "trans_text_color", "#ffffff"))
        p.setBrush(QBrush(tc))
        path = QPainterPath()
        path.addText(tx, ty, font, text)
        p.drawPath(path)
        
        p.end()
        self.trans_preview_label.setPixmap(QPixmap.fromImage(qimg))

    def add_new_profile(self):
        new_id = str(max([int(k) for k in state.profiles.keys()] + [0]) + 1)
        default_name = f"Profile {new_id}"
        
        dialog = CustomDialog(self, title=tr("prof_new_title"), badge="Profile", show_min=False, show_max=False)
        dialog.setFixedSize(380, 200)
        dialog.apply_dialog_theme(C, get_qss())
        
        layout = dialog.content_layout
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        
        lbl = QLabel(tr("prof_new_prompt"))
        lbl.setStyleSheet(f"font-weight: 600; font-size: 13px; color: {C['text']}; background: transparent;")
        layout.addWidget(lbl)
        
        name_input = QLineEdit(default_name)
        name_input.setStyleSheet(f"padding: 8px 12px; font-size: 13px; border-radius: 8px; background-color: {C['input_bg']}; color: {C['text']}; border: 1px solid {C['border']};")
        name_input.selectAll()
        layout.addWidget(name_input)
        
        err_lbl = QLabel("")
        err_lbl.setStyleSheet(f"color: {C['red']}; font-size: 11px; font-weight: bold; background: transparent;")
        err_lbl.setVisible(False)
        layout.addWidget(err_lbl)
        
        layout.addStretch()
        
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        btn_box.addStretch()
        
        cancel_btn = QPushButton(tr("btn_cancel"))
        cancel_btn.setStyleSheet(f"padding: 6px 16px; border-radius: 8px; font-size: 12px; background-color: {C['input_bg']}; border: 1px solid {C['border']}; color: {C['text']};")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(dialog.reject)
        btn_box.addWidget(cancel_btn)
        
        create_btn = QPushButton("✨ " + tr("btn_create"))
        create_btn.setStyleSheet(f"padding: 6px 18px; border-radius: 8px; font-size: 12px; font-weight: bold; background-color: {C['accent']}; color: white; border: none;")
        create_btn.setCursor(Qt.PointingHandCursor)
        
        def _do_create():
            chosen_name = name_input.text().strip()
            if not chosen_name:
                chosen_name = default_name
            # Check for duplicate
            for p_id, p_data in state.profiles.items():
                if p_data.get("name", "").strip().lower() == chosen_name.lower():
                    err_lbl.setText(tr("err_profile_name_exists"))
                    err_lbl.setVisible(True)
                    name_input.setStyleSheet(f"padding: 8px 12px; font-size: 13px; border-radius: 8px; background-color: {C['input_bg']}; color: {C['text']}; border: 1.5px solid {C['red']};")
                    return
            
            state.profiles[new_id] = {
                "name": chosen_name, "region": None,
                "binds": {"translate": "", "hide": "", "activate": ""}, "simulations": []
            }
            import config
            config.save_config()
            self.profile_menu.blockSignals(True)
            self.profile_menu.clear()
            self.profile_menu.addItems([p["name"] for p in state.profiles.values()])
            self.profile_menu.setCurrentText(chosen_name)
            self.profile_menu.blockSignals(False)
            switch_profile_by_id(new_id)
            dialog.accept()

        create_btn.clicked.connect(_do_create)
        name_input.returnPressed.connect(_do_create)
        btn_box.addWidget(create_btn)
        
        layout.addLayout(btn_box)
        dialog.exec()

    def rename_current_profile(self):
        curr_id = state.current_profile_id
        curr_name = state.profiles.get(curr_id, {}).get("name", f"Profile {curr_id}")
        
        dialog = CustomDialog(self, title=tr("prof_rename_title"), badge="Profile", show_min=False, show_max=False)
        dialog.setFixedSize(380, 200)
        dialog.apply_dialog_theme(C, get_qss())
        
        layout = dialog.content_layout
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        
        lbl = QLabel(tr("prof_rename_prompt"))
        lbl.setStyleSheet(f"font-weight: 600; font-size: 13px; color: {C['text']}; background: transparent;")
        layout.addWidget(lbl)
        
        name_input = QLineEdit(curr_name)
        name_input.setStyleSheet(f"padding: 8px 12px; font-size: 13px; border-radius: 8px; background-color: {C['input_bg']}; color: {C['text']}; border: 1px solid {C['border']};")
        name_input.selectAll()
        layout.addWidget(name_input)
        
        err_lbl = QLabel("")
        err_lbl.setStyleSheet(f"color: {C['red']}; font-size: 11px; font-weight: bold; background: transparent;")
        err_lbl.setVisible(False)
        layout.addWidget(err_lbl)
        
        layout.addStretch()
        
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        btn_box.addStretch()
        
        cancel_btn = QPushButton(tr("btn_cancel"))
        cancel_btn.setStyleSheet(f"padding: 6px 16px; border-radius: 8px; font-size: 12px; background-color: {C['input_bg']}; border: 1px solid {C['border']}; color: {C['text']};")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(dialog.reject)
        btn_box.addWidget(cancel_btn)
        
        save_btn = QPushButton("💾 " + tr("btn_save"))
        save_btn.setStyleSheet(f"padding: 6px 18px; border-radius: 8px; font-size: 12px; font-weight: bold; background-color: {C['accent']}; color: white; border: none;")
        save_btn.setCursor(Qt.PointingHandCursor)
        
        def _do_save():
            new_name = name_input.text().strip()
            if not new_name:
                err_lbl.setText(tr("err_profile_name_empty"))
                err_lbl.setVisible(True)
                name_input.setStyleSheet(f"padding: 8px 12px; font-size: 13px; border-radius: 8px; background-color: {C['input_bg']}; color: {C['text']}; border: 1.5px solid {C['red']};")
                return
            
            # Check for duplicate names in other profiles
            for p_id, p_data in state.profiles.items():
                if p_id != curr_id and p_data.get("name", "").strip().lower() == new_name.lower():
                    err_lbl.setText(tr("err_profile_name_exists"))
                    err_lbl.setVisible(True)
                    name_input.setStyleSheet(f"padding: 8px 12px; font-size: 13px; border-radius: 8px; background-color: {C['input_bg']}; color: {C['text']}; border: 1.5px solid {C['red']};")
                    return
            
            # Apply rename
            state.profiles[curr_id]["name"] = new_name
            import config
            config.save_config()
            
            # Update profile_menu
            self.profile_menu.blockSignals(True)
            self.profile_menu.clear()
            self.profile_menu.addItems([p["name"] for p in state.profiles.values()])
            self.profile_menu.setCurrentText(new_name)
            self.profile_menu.blockSignals(False)
            
            # Update dash_profile_label
            if hasattr(self, "dash_profile_label"):
                self.dash_profile_label.setText(new_name)
                
            # Update keybinds list in Shortcuts tab if visible
            if hasattr(self, "populate_keybinds"):
                self.populate_keybinds()
                
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(f"✓ {new_name}", 2.0))
                
            log_sys(f"[INFO] [Profile] Profile {curr_id} renamed to '{new_name}'.")
            dialog.accept()

        save_btn.clicked.connect(_do_save)
        name_input.returnPressed.connect(_do_save)
        btn_box.addWidget(save_btn)
        
        layout.addLayout(btn_box)
        dialog.exec()

    def delete_profile(self):
        if len(state.profiles) <= 1:
            log_sys("[WARN] [Config] The last profile cannot be deleted.")
            return
        del state.profiles[state.current_profile_id]
        state.current_profile_id = list(state.profiles.keys())[0]
        self.profile_menu.blockSignals(True)
        self.profile_menu.clear()
        self.profile_menu.addItems([p["name"] for p in state.profiles.values()])
        self.profile_menu.setCurrentText(state.profiles[state.current_profile_id]["name"])
        self.profile_menu.blockSignals(False)
        switch_profile_by_id(state.current_profile_id)
        log_sys(f"[INFO] [Config] Profile deleted, switched to: '{state.profiles[state.current_profile_id]['name']}'.")

    def change_profile(self, val):
        try:
            p_id = next(k for k, v in state.profiles.items() if v["name"] == val)
            switch_profile_by_id(p_id)
        except StopIteration:
            pass

    def trigger_engine(self):
        toggle_translation_engine()
        state.ui_queue.put(self.update_status)

    def toggle_engine_service(self):
        import core.translation as trans_mod
        dual_on = getattr(state, "lunahook_dual_translate_enabled", False)
        s1 = getattr(state, "lunahook_stage1_engine", "")
        s2 = getattr(state, "lunahook_stage2_engine", "")
        if dual_on and (s1 in ["google", "yandex_chrome"] or s2 in ["google", "yandex_chrome"]):
            if trans_mod.google_ready or trans_mod.google_starting:
                threading.Thread(target=trans_mod.stop_google, kwargs={"force": True}, daemon=True).start()
            else:
                target_e = s1 if s1 in ["google", "yandex_chrome"] else s2
                threading.Thread(target=trans_mod.start_google, args=(target_e,), daemon=True).start()
            self.update_status()
            return

        eng = getattr(state, "translation_engine", "google_api")
        if eng in ["google", "yandex_chrome"]:
            if trans_mod.google_ready or trans_mod.google_starting:
                threading.Thread(target=trans_mod.stop_google, kwargs={"force": True}, daemon=True).start()
            else:
                threading.Thread(target=trans_mod.start_google, daemon=True).start()
        elif eng.startswith("local_") or eng == "local_llm":
            self.toggle_local_model_vram()
        else:
            toggle_translation_engine()
        self.update_status()

    def show_profile_details_modal(self):
        p = state.profiles[state.current_profile_id]
        dialog = CustomDialog(self, title=p['name'], badge="Profile", show_min=False, show_max=False)
        self.profile_details_dialog = dialog
        dialog.setFixedSize(420, 520)
        dialog.apply_dialog_theme(C, get_qss())
        
        layout = dialog.content_layout
        
        title_row = QHBoxLayout()
        title = QLabel(f"{p['name']}")
        title.setStyleSheet(f"color: {C['cyan']}; font-weight: 600; font-size: 18px; letter-spacing: 0.3px; background: transparent;")
        title_row.addWidget(title)
        title_row.addStretch()

        rename_in_modal_btn = QPushButton("✏️ " + tr("prof_rename_title"))
        rename_in_modal_btn.setStyleSheet(f"padding: 4px 10px; font-size: 11px; font-weight: bold; border-radius: 6px; background-color: {C['input_bg']}; color: {C['cyan']}; border: 1px solid {C['border']};")
        rename_in_modal_btn.setCursor(Qt.PointingHandCursor)
        def _on_rename_from_modal():
            dialog.reject()
            self.rename_current_profile()
        rename_in_modal_btn.clicked.connect(_on_rename_from_modal)
        title_row.addWidget(rename_in_modal_btn)

        layout.addLayout(title_row)
        
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {C['border']}; margin: 4px 0px;")
        layout.addWidget(sep)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(f"background-color: {C['bg']}; border: none;")
        s_widget = QWidget()
        s_widget.setStyleSheet(f"background-color: {C['bg']};")
        sl = QVBoxLayout(s_widget)
        
        # Region
        rf = QFrame()
        rf.setObjectName("Card")
        rl = QVBoxLayout(rf)
        rl.addWidget(QLabel(tr("mod_ocr_region_map")))
        
        min_cv = MinimapCanvas()
        r = p.get("region")
        screen = QApplication.primaryScreen().geometry()
        min_cv.set_region(r, screen.width(), screen.height())
        rl.addWidget(min_cv, alignment=Qt.AlignCenter)
        
        if r:
            reg_text = tr("region_set", x1=r[0], y1=r[1], x2=r[2], y2=r[3]) + f"\nSize: {r[2]-r[0]} x {r[3]-r[1]} px"
        else:
            reg_text = tr("region_not_set")
        rl.addWidget(QLabel(reg_text))
        sl.addWidget(rf)
        
        # Binds
        bf = QFrame()
        bf.setObjectName("Card")
        bl = QVBoxLayout(bf)
        bl.addWidget(QLabel(tr("mod_hotkey_assign")))
        
        binds = p.get("binds", {})
        h_trans = get_key_display_name(binds.get('translate', ''))
        h_hide = get_key_display_name(binds.get('hide', ''))
        h_act = get_key_display_name(binds.get('activate', ''))
        bl.addWidget(QLabel(tr("mod_manual_translate", key=h_trans)))
        bl.addWidget(QLabel(tr("mod_hide_overlay", key=h_hide)))
        bl.addWidget(QLabel(tr("mod_toggle_active", key=h_act)))
        sl.addWidget(bf)
        
        # Macros
        mf = QFrame()
        mf.setObjectName("Card")
        ml = QVBoxLayout(mf)
        ml.addWidget(QLabel(tr("mod_macro_sim")))
        
        sims = p.get("simulations", [])
        if sims:
            for idx, s in enumerate(sims):
                strigger = get_key_display_name(s.get("trigger", ""))
                starget = get_key_display_name(s.get("target", ""))
                ml.addWidget(QLabel(f"Macro {idx+1}:  {strigger}  →  {starget}"))
        else:
            ml.addWidget(QLabel(tr("mod_no_macros")))
            
        sl.addWidget(mf)
        sl.addStretch()
        
        scroll.setWidget(s_widget)
        layout.addWidget(scroll)
        
        btn_close = QPushButton(tr("btn_close"))
        btn_close.setObjectName("ToggleBtn")
        btn_close.clicked.connect(dialog.reject)
        layout.addWidget(btn_close, alignment=Qt.AlignCenter)
        
        def apply_prof_theme(current_C):
            dialog.apply_dialog_theme(current_C, get_qss())
            title.setStyleSheet(f"color: {current_C['cyan']}; font-weight: 600; font-size: 18px; letter-spacing: 0.3px; background: transparent;")
            sep.setStyleSheet(f"background-color: {current_C['border']}; margin: 4px 0px;")
            scroll.setStyleSheet(f"background-color: {current_C['bg']}; border: none;")
            s_widget.setStyleSheet(f"background-color: {current_C['bg']};")
        dialog.apply_theme = apply_prof_theme
        
        dialog.exec()

    def _set_box_tab(self, tab):
        branch = getattr(state, "theme_branch", "dark")
        preset = getattr(state, "theme_preset", "default_dark")
        custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
        C = theme.get_resolved_theme(branch, preset, custom_map)

        state.active_box_type = tab
        import config
        config.save_config()

        if tab == "luna":
            self.panel_luna_box.setVisible(True)
            self.panel_ocr_box.setVisible(False)
            self.btn_tab_luna.setText(f"{tr('tab_lunahook_box')}  [✓ {tr('lbl_active')}]")
            self.btn_tab_ocr.setText(tr("tab_ocr_box"))
            self.btn_tab_luna.setStyleSheet(f"background: {C['accent']}; color: #ffffff; font-weight: bold; border-radius: 6px; padding: 6px 14px;")
            self.btn_tab_ocr.setStyleSheet(f"background: {C.get('card', '#161b26')}; color: {C['text_dim']}; border: 1px solid {C['border']}; border-radius: 6px; padding: 6px 14px;")
        else:
            self.panel_luna_box.setVisible(False)
            self.panel_ocr_box.setVisible(True)
            self.btn_tab_luna.setText(tr("tab_lunahook_box"))
            self.btn_tab_ocr.setText(f"{tr('tab_ocr_box')}  [✓ {tr('lbl_active')}]")
            self.btn_tab_ocr.setStyleSheet(f"background: {C['accent']}; color: #ffffff; font-weight: bold; border-radius: 6px; padding: 6px 14px;")
            self.btn_tab_luna.setStyleSheet(f"background: {C.get('card', '#161b26')}; color: {C['text_dim']}; border: 1px solid {C['border']}; border-radius: 6px; padding: 6px 14px;")

        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_luna_font_change(self, val):
        self.on_text_font_change(val)

    def on_luna_font_bold_change(self, state_val):
        self.on_text_font_bold_change(state_val)

    def on_luna_box_style_change(self, val):
        styles_map = {
            tr("luna_style_obsidian"): "Obsidian",
            tr("luna_style_cyber"): "Cyber",
            tr("luna_style_twilight"): "Twilight",
            tr("luna_style_cinematic"): "Cinematic",
            tr("luna_style_emerald"): "Emerald",
            tr("luna_style_minimal"): "Minimal",
            "Obsidian": "Obsidian",
            "Cyber": "Cyber",
            "Twilight": "Twilight",
            "Sinematik": "Cinematic",
            "Cinematic": "Cinematic",
            "Zümrüt": "Emerald",
            "Emerald": "Emerald",
            "Minimal": "Minimal",
            "Frosted Obsidian (Buzlu Cam)": "Obsidian",
            "Frosted Obsidian (Dark Glass)": "Obsidian",
            "Cyber Glow (Siber HUD)": "Cyber",
            "Cyber Glow (Sci-Fi HUD)": "Cyber",
            "Velvet Twilight (Alacakaranlık)": "Twilight",
            "Velvet Twilight (Amethyst)": "Twilight",
            "Cinematic Horizon (Sinematik)": "Cinematic",
            "Cinematic Horizon (Widescreen)": "Cinematic",
            "Aurora Emerald (Zümrüt Cam)": "Emerald",
            "Aurora Emerald (Teal Glass)": "Emerald",
            "Minimal Pure Glass (Saf Cam)": "Minimal",
            "Minimal Pure Glass (Clean)": "Minimal"
        }
        state.lunahook_box_style = styles_map.get(val, "Obsidian")
        config.save_config()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())

    def on_luna_accent_change(self, val):
        accents_map = {
            tr("luna_accent_cyan"): "#00e5ff",
            tr("luna_accent_violet"): "#d946ef",
            tr("luna_accent_emerald"): "#2ed573",
            tr("luna_accent_amber"): "#fbbf24",
            tr("luna_accent_white"): "#ffffff",
            tr("luna_accent_none"): "None",
            "Turkuaz": "#00e5ff",
            "Eflatun": "#d946ef",
            "Zümrüt": "#2ed573",
            "Altın": "#fbbf24",
            "Beyaz": "#ffffff",
            "Yok": "None",
            "Cyan Laser": "#00e5ff",
            "Violet Neon": "#d946ef",
            "Emerald Mist": "#2ed573",
            "Amber Gold": "#fbbf24",
            "Pure White": "#ffffff",
            "None": "None",
            "Cyan Laser (Turkuaz)": "#00e5ff",
            "Violet Neon (Eflatun)": "#d946ef",
            "Emerald Mist (Zümrüt)": "#2ed573",
            "Amber Gold (Altın Sarısı)": "#fbbf24",
            "Pure White (Beyaz)": "#ffffff",
            "Yok (Çerçevesiz)": "None"
        }
        state.lunahook_box_accent = accents_map.get(val, "#00e5ff")
        config.save_config()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())

    def on_luna_opacity_change(self, val):
        state.lunahook_box_opacity = val
        if hasattr(self, "lbl_luna_opacity_val"):
            self.lbl_luna_opacity_val.setText(f"{val}%")
        config.save_config()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())

    def on_luna_font_size_change(self, val):
        state.lunahook_box_font_size = val
        if hasattr(self, "lbl_luna_font_size_val"):
            self.lbl_luna_font_size_val.setText(f"{val} px")
        config.save_config()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())

    def on_luna_text_color_change(self, val):
        color_rev = {
            tr("color_white"): "White",
            tr("color_yellow"): "Yellow",
            tr("color_cyan"): "Cyan",
            tr("color_green"): "Green",
            tr("color_red"): "Red",
            tr("color_orange"): "Orange",
            "Beyaz": "White",
            "Sarı": "Yellow",
            "Turkuaz": "Cyan",
            "Yeşil": "Green",
            "Kırmızı": "Red",
            "Turuncu": "Orange",
            "White": "White",
            "Yellow": "Yellow",
            "Cyan": "Cyan",
            "Green": "Green",
            "Red": "Red",
            "Orange": "Orange"
        }
        state.lunahook_box_text_color = color_rev.get(val, "White")
        config.save_config()
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())

    def on_luna_stroke_change(self, *args):
        is_checked = self.luna_stroke_cb.isChecked()
        self.on_trans_stroke_change(is_checked)

    def on_enable_luna_box_edit(self):
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.enable_edit_mode())
        log_sys("[INFO] [LunaHook] LunaHook box edit mode opened.")

    def on_reset_luna_box_geom(self):
        screen = QApplication.primaryScreen().geometry()
        screen_w = screen.width()
        screen_h = screen.height()
        default_w = 800
        default_h = 130
        default_x = (screen_w - default_w) // 2
        default_y = screen_h - default_h - 100
        state.lunahook_box_geom = [default_x, default_y, default_w, default_h]
        config.save_config()
        log_sys(f"[INFO] [LunaHook] Area reset: {state.lunahook_box_geom}")
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.enable_edit_mode())

    def on_live_sub_box_style_change(self, val):
        style_map = {
            tr("box_style_brackets"): "Brackets",
            tr("box_style_cyber"): "Cyber",
            tr("box_style_anime"): "Anime",
            tr("box_style_cinematic"): "Cinematic",
            tr("box_style_chamfer"): "Chamfer",
            tr("box_style_pill"): "Pill",
            "Köşebent (Varsayılan)": "Brackets",
            "Siber HUD": "Cyber",
            "Anime / RPG": "Anime",
            "Sinematik": "Cinematic",
            "Köşe Kesik": "Chamfer",
            "Kavisli": "Pill",
            "Brackets (Default)": "Brackets",
            "Cyber HUD": "Cyber",
            "Cinematic": "Cinematic",
            "Chamfered": "Chamfer",
            "Curved / Pill": "Pill",
            "Brackets": "Brackets",
            "Cyber": "Cyber",
            "Anime": "Anime",
            "Cinematic": "Cinematic",
            "Chamfer": "Chamfer",
            "Chamfered": "Chamfer",
            "Pill": "Pill",
            "Curved": "Pill"
        }
        state.live_sub_box_style = style_map.get(val, "Brackets")
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_live_sub_bg_mode_change(self, val):
        state.live_sub_bg_mode = "Solid"
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_live_sub_border_color_change(self, val):
        colors_map = {
            tr("color_white"): "#ffffff",
            tr("color_cyan"): "#00ffff",
            tr("color_red"): "#ff4757",
            tr("color_green"): "#2ed573",
            tr("color_yellow"): "#ffa502",
            tr("color_orange"): "#ff7f50",
            tr("border_none"): "None",
            "White": "#ffffff",
            "Cyan": "#00ffff",
            "Red": "#ff4757",
            "Green": "#2ed573",
            "Yellow": "#ffa502",
            "Orange": "#ff7f50",
            "None": "None"
        }
        state.live_sub_border_color = colors_map.get(val, "#ffffff")
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_enable_live_sub_edit(self):
        state.region_lock = False
        config.save_config()
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.enable_edit_mode())
        log_sys("[INFO] [Live] Live box edit mode opened.")

    def on_reset_live_sub_geom(self):
        screen = QApplication.primaryScreen().geometry()
        screen_w = screen.width()
        screen_h = screen.height()
        default_w = 800
        default_h = 120
        default_x = (screen_w - default_w) // 2
        default_y = screen_h - default_h - 100
        state.live_sub_geom = [default_x, default_y, default_w, default_h]
        config.save_config()
        log_sys(f"[INFO] [Live] Area reset: {state.live_sub_geom}")
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.enable_edit_mode())

    def _update_pm_desc(self, mode=None):
        if not hasattr(self, "lbl_pm_note"):
            return
        curr_mode = mode or getattr(state, "placement_mode", "Dialogue Box")
        desc_map = {
            "Dialogue Box": tr("desc_pm_dialogue_box"),
            "Accurate Flow": tr("desc_pm_accurate_flow"),
            "Accurate": tr("desc_pm_accurate"),
        }
        self.lbl_pm_note.setText(desc_map.get(curr_mode, tr("desc_pm_dialogue_box")))

    def on_placement_mode_changed(self, mode):
        pm_map = {
            tr("pm_dialogue_box"): "Dialogue Box",
            tr("pm_accurate_flow"): "Accurate Flow",
            tr("pm_accurate"): "Accurate",
            "Dialogue Box": "Dialogue Box",
            "Accurate Flow": "Accurate Flow",
            "Accurate": "Accurate",
            # Legacy fallbacks
            "Precise Mode": "Dialogue Box",
            "Wide Mode": "Dialogue Box",
            "Custom": "Dialogue Box",
        }
        internal_mode = pm_map.get(mode, "Dialogue Box")
        state.placement_mode = internal_mode
        if hasattr(self, "custom_pm_widget"):
            self.custom_pm_widget.setVisible(False)
        self._update_pm_desc(internal_mode)
        config.save_config()

    def on_custom_mult_changed(self, val):
        state.custom_multiplier = val
        config.save_config()

    def on_custom_ratio_changed(self, val):
        state.custom_break_ratio = val
        config.save_config()

    def on_auto_hide_cb(self):
        state.auto_hide_enabled = self.auto_hide_cb.isChecked()
        config.save_config()
        self.update_status()

    def on_auto_hide_slider(self, val):
        state.auto_hide_delay = round(val, 1)
        self.lbl_hide_delay.setText(f"{state.auto_hide_delay:.1f} s")
        config.save_config()

