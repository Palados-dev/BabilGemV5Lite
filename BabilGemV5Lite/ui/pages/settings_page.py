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
Tower of Babel - SettingsPage
Settings page configuring engines, screenshot pipelines, OCR filters, and target vocabulary.
"""


class SettingsPage(BasePage):
    """Settings page configuring engines, screenshot pipelines, OCR filters, and target vocabulary."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self.ex_key_btns = {}
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        
        self.settings_title_lbl = QLabel(tr("settings_title"))
        self.settings_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.settings_title_lbl)
        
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
        
        # 0. UI Language Card
        self.card_ui_lang = self._card(scroll_content, tr("card_ui_language"))
        lang_lay = QHBoxLayout()
        self.lbl_ui_lang = QLabel(tr("lbl_ui_language"))
        self.lbl_ui_lang.setObjectName("FieldLabel")
        lang_lay.addWidget(self.lbl_ui_lang)
        
        self.ui_lang_combo = QComboBox()
        self.ui_lang_combo.addItems(["🇹🇷 TR", "🇬🇧 EN"])
        curr_lang = getattr(state, "app_language", "tr")
        self.ui_lang_combo.setCurrentText("🇹🇷 TR" if curr_lang == "tr" else "🇬🇧 EN")
        self.ui_lang_combo.setToolTip(tr("tt_ui_language"))
        self.ui_lang_combo.currentTextChanged.connect(self.on_ui_lang_change)
        lang_lay.addWidget(self.ui_lang_combo)
        lang_lay.addStretch()
        self.card_ui_lang.body_layout.addLayout(lang_lay)
        self.card_ui_lang.body_layout.addSpacing(10)
        
        self.cb_mouse_wheel_adjust = QCheckBox(tr("cb_mouse_wheel_adjust"))
        self.cb_mouse_wheel_adjust.setToolTip(tr("tt_mouse_wheel_adjust"))
        self.cb_mouse_wheel_adjust.setChecked(getattr(state, "enable_mouse_wheel_adjust", False))
        self.cb_mouse_wheel_adjust.stateChanged.connect(self.on_mouse_wheel_adjust_change)
        self.card_ui_lang.body_layout.addWidget(self.cb_mouse_wheel_adjust)
        
        self.lbl_mouse_wheel_adjust_desc = QLabel(tr("desc_mouse_wheel_adjust"))
        self.lbl_mouse_wheel_adjust_desc.setObjectName("DescLabel")
        self.lbl_mouse_wheel_adjust_desc.setWordWrap(True)
        self.card_ui_lang.body_layout.addWidget(self.lbl_mouse_wheel_adjust_desc)
        self.card_ui_lang.body_layout.addSpacing(10)

        notif_hdr = QWidget()
        notif_hdr_lay = QHBoxLayout(notif_hdr)
        notif_hdr_lay.setContentsMargins(0, 0, 0, 0)
        self.lbl_notif_duration_title = QLabel(tr("lbl_notif_duration"))
        self.lbl_notif_duration_title.setObjectName("FieldLabel")
        notif_hdr_lay.addWidget(self.lbl_notif_duration_title)
        notif_hdr_lay.addStretch()
        self.lbl_notif_duration = QLabel(f"{getattr(state, 'notification_overlay_delay', 1.5):.1f} s")
        self.lbl_notif_duration.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_notif_duration.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        notif_hdr_lay.addWidget(self.lbl_notif_duration)
        self.card_ui_lang.body_layout.addWidget(notif_hdr)

        self.notif_duration_slider = QSlider(Qt.Horizontal)
        self.notif_duration_slider.setRange(5, 50)
        self.notif_duration_slider.setValue(int(round(getattr(state, "notification_overlay_delay", 1.5) * 10)))
        self.notif_duration_slider.setToolTip(tr("tt_notif_duration"))
        self.notif_duration_slider.valueChanged.connect(lambda v: self.on_notif_duration_slider(v / 10.0))
        self.card_ui_lang.body_layout.addWidget(self.notif_duration_slider)

        self.lbl_notif_duration_desc = QLabel(tr("desc_notif_duration"))
        self.lbl_notif_duration_desc.setObjectName("DescLabel")
        self.lbl_notif_duration_desc.setWordWrap(True)
        self.card_ui_lang.body_layout.addWidget(self.lbl_notif_duration_desc)
        
        self.card_ui_lang.body_layout.addStretch()
        scroll_layout.addWidget(self.card_ui_lang, 0, 0, 1, 2)
        
        # OCR Settings
        self.card_ocr = self._card(scroll_content, tr("card_ocr_model"))
        
        self.lbl_active_ocr = QLabel(tr("lbl_active_ocr"))
        self.lbl_active_ocr.setObjectName("FieldLabel")
        self.card_ocr.body_layout.addWidget(self.lbl_active_ocr)
        
        self.ocr_tier_om = QComboBox()
        self.ocr_tiers_map = {
            tr("ocr_medium"): "medium",
            tr("ocr_small"): "small",
            tr("ocr_tiny"): "tiny"
        }
        self.ocr_tier_om.addItems([tr("ocr_medium"), tr("ocr_small"), tr("ocr_tiny")])
        self.ocr_tier_om.setToolTip(tr("tt_ocr_model"))
        current_tier = getattr(state, "ocr_model_tier", "small").lower()
        curr_text = tr("ocr_small")
        if current_tier == "medium": curr_text = tr("ocr_medium")
        elif current_tier == "tiny": curr_text = tr("ocr_tiny")
        self.ocr_tier_om.setCurrentText(curr_text)
        self.ocr_tier_om.currentTextChanged.connect(self.on_ocr_tier_change)
        self.card_ocr.body_layout.addWidget(self.ocr_tier_om)
        
        self.lbl_ocr_engine_desc = QLabel("")
        self.lbl_ocr_engine_desc.setObjectName("DescLabel")
        self.lbl_ocr_engine_desc.setWordWrap(True)
        self.card_ocr.body_layout.addWidget(self.lbl_ocr_engine_desc)
        
        self.chk_rapid_fast = QCheckBox(tr("cb_rapid_fast"))
        self.chk_rapid_fast.setToolTip(tr("tt_rapid_fast"))
        self.chk_rapid_fast.setChecked(getattr(state, "rapidocr_fast_mode", True))
        self.chk_rapid_fast.stateChanged.connect(self._on_rapid_fast_change)
        self.card_ocr.body_layout.addWidget(self.chk_rapid_fast)
        
        self.chk_smart_bg_filter = QCheckBox(tr("cb_smart_bg_filter"))
        self.chk_smart_bg_filter.setToolTip(tr("tt_smart_bg_filter"))
        self.chk_smart_bg_filter.setChecked(getattr(state, "smart_bg_filter_enabled", True))
        self.chk_smart_bg_filter.stateChanged.connect(self._on_smart_bg_filter_change)
        self.card_ocr.body_layout.addWidget(self.chk_smart_bg_filter)
        
        self.chk_vertical_sign_filter = QCheckBox(tr("cb_vertical_sign_filter"))
        self.chk_vertical_sign_filter.setToolTip(tr("tt_vertical_sign_filter"))
        self.chk_vertical_sign_filter.setChecked(getattr(state, "filter_vertical_signs", True))
        self.chk_vertical_sign_filter.stateChanged.connect(self._on_vertical_sign_filter_change)
        self.card_ocr.body_layout.addWidget(self.chk_vertical_sign_filter)
        
        self.card_ocr.body_layout.addStretch()
        scroll_layout.addWidget(self.card_ocr, 1, 0, 1, 2)
        self._update_ocr_engine_desc()
        
        # Target Word Settings
        self.card_vocab = self._card(scroll_content, tr("card_target_word"))
        
        self.lbl_target_word_desc = QLabel(tr("target_word_desc"))
        self.lbl_target_word_desc.setWordWrap(True)
        self.lbl_target_word_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 6px;")
        self.card_vocab.body_layout.addWidget(self.lbl_target_word_desc)
        
        self.target_word_cb = QCheckBox(tr("cb_target_word"))
        self.target_word_cb.setToolTip(tr("tt_target_word"))
        self.target_word_cb.setChecked(getattr(state, "word_learning_enabled", False))
        self.target_word_cb.stateChanged.connect(self.on_target_word_cb)
        self.card_vocab.body_layout.addWidget(self.target_word_cb)
        
        self.target_word_block_cb = QCheckBox(tr("cb_block_keyboard"))
        self.target_word_block_cb.setToolTip(tr("tt_block_keyboard"))
        self.target_word_block_cb.setChecked(getattr(state, "target_word_block_keyboard", True))
        self.target_word_block_cb.stateChanged.connect(self.on_target_word_block_cb)
        self.card_vocab.body_layout.addWidget(self.target_word_block_cb)
        
        # Excluded Keys Section (Interactive Keybinds)
        self.lbl_target_word_excluded_title = QLabel(tr("lbl_excluded_keys"))
        self.lbl_target_word_excluded_title.setStyleSheet(f"font-weight: 600; font-size: 12px; color: {C['text']}; margin-top: 6px;")
        self.card_vocab.body_layout.addWidget(self.lbl_target_word_excluded_title)
        
        self.lbl_target_word_excluded_desc = QLabel(tr("desc_excluded_keys"))
        self.lbl_target_word_excluded_desc.setWordWrap(True)
        self.lbl_target_word_excluded_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 4px;")
        self.card_vocab.body_layout.addWidget(self.lbl_target_word_excluded_desc)
        
        self.excluded_keys_container = QWidget()
        self.excluded_keys_layout = QVBoxLayout(self.excluded_keys_container)
        self.excluded_keys_layout.setContentsMargins(0, 0, 0, 4)
        self.excluded_keys_layout.setSpacing(6)
        self.card_vocab.body_layout.addWidget(self.excluded_keys_container)
        
        self.populate_excluded_keys_ui()
        
        wf = QWidget()
        wl = QHBoxLayout(wf)
        wl.setContentsMargins(0, 0, 0, 0)
        self.lbl_wl_interval_title = QLabel(tr("lbl_wl_speed"))
        wl.addWidget(self.lbl_wl_interval_title)
        wl.addStretch()
        self.lbl_wl_interval = QLabel(f"{getattr(state, 'word_learning_interval', 5.0):.1f} s")
        self.lbl_wl_interval.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_wl_interval.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        wl.addWidget(self.lbl_wl_interval)
        self.card_vocab.body_layout.addWidget(wf)
        
        self.wl_interval_slider = QSlider(Qt.Horizontal)
        self.wl_interval_slider.setRange(10, 100) # 1.0 to 10.0
        self.wl_interval_slider.setValue(int(getattr(state, "word_learning_interval", 5.0) * 10))
        self.wl_interval_slider.valueChanged.connect(lambda v: self.on_wl_interval_slider(v/10.0))
        self.card_vocab.body_layout.addWidget(self.wl_interval_slider)
        
        pf = QWidget()
        pl = QHBoxLayout(pf)
        pl.setContentsMargins(0, 0, 0, 0)
        self.lbl_word_delay_title = QLabel(tr("lbl_popup_duration"))
        pl.addWidget(self.lbl_word_delay_title)
        pl.addStretch()
        self.lbl_word_delay = QLabel(f"{getattr(state, 'word_overlay_delay', 1.5):.1f} s")
        self.lbl_word_delay.setStyleSheet(f"color: {C['green']}; font-weight: bold; min-width: 50px;")
        self.lbl_word_delay.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        pl.addWidget(self.lbl_word_delay)
        self.card_vocab.body_layout.addWidget(pf)
        
        self.word_delay_slider = QSlider(Qt.Horizontal)
        self.word_delay_slider.setRange(5, 50) # 0.5 to 5.0
        self.word_delay_slider.setValue(int(getattr(state, "word_overlay_delay", 1.5) * 10))
        self.word_delay_slider.valueChanged.connect(lambda v: self.on_word_delay_slider(v/10.0))
        self.card_vocab.body_layout.addWidget(self.word_delay_slider)
        
        self.card_vocab.body_layout.addStretch()
        scroll_layout.addWidget(self.card_vocab, 2, 0, 1, 2)
        
        # Screenshot Settings Card
        self.card_screenshot = self._card(scroll_content, tr("card_screenshot"))
        
        fmt_lay = QHBoxLayout()
        self.lbl_screenshot_fmt = QLabel(tr("lbl_screenshot_format"))
        self.lbl_screenshot_fmt.setObjectName("FieldLabel")
        fmt_lay.addWidget(self.lbl_screenshot_fmt)
        
        self.screenshot_fmt_combo = FormatColorComboBox()
        self.screenshot_formats_map = self._get_screenshot_formats_map()
        self.screenshot_fmt_combo.addItems(list(self.screenshot_formats_map.keys()))
        self.screenshot_fmt_combo.setToolTip(tr("tt_screenshot_format"))
        curr_fmt = getattr(state, "screenshot_format", "webp_lossy")
        match_fmt = next((k for k, v in self.screenshot_formats_map.items() if v == curr_fmt), None)
        if match_fmt:
            self.screenshot_fmt_combo.setCurrentText(match_fmt)
        self.screenshot_fmt_combo.currentTextChanged.connect(self.on_screenshot_format_change)
        fmt_lay.addWidget(self.screenshot_fmt_combo)
        fmt_lay.addStretch()
        self.card_screenshot.body_layout.addLayout(fmt_lay)
        
        self.lbl_screenshot_fmt_desc = QLabel()
        self.lbl_screenshot_fmt_desc.setObjectName("DescLabel")
        self.lbl_screenshot_fmt_desc.setWordWrap(True)
        self.card_screenshot.body_layout.addWidget(self.lbl_screenshot_fmt_desc)
        
        # Lossless indicator notice
        self.lbl_screenshot_lossless_note = QLabel(tr("lbl_screenshot_lossless_note"))
        self.lbl_screenshot_lossless_note.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        self.lbl_screenshot_lossless_note.setWordWrap(True)
        self.card_screenshot.body_layout.addWidget(self.lbl_screenshot_lossless_note)
        
        # Quality Slider Container (for lossy modes)
        self.screenshot_quality_container = QWidget()
        sq_lay = QVBoxLayout(self.screenshot_quality_container)
        sq_lay.setContentsMargins(0, 4, 0, 0)
        sq_lay.setSpacing(4)
        
        qf = QWidget()
        ql = QHBoxLayout(qf)
        ql.setContentsMargins(0, 0, 0, 0)
        self.lbl_screenshot_quality_title = QLabel(tr("lbl_screenshot_quality"))
        ql.addWidget(self.lbl_screenshot_quality_title)
        ql.addStretch()
        self.lbl_screenshot_quality_val = QLabel(f"{getattr(state, 'screenshot_quality', 95)}%")
        self.lbl_screenshot_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_screenshot_quality_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        ql.addWidget(self.lbl_screenshot_quality_val)
        sq_lay.addWidget(qf)
        
        self.screenshot_quality_slider = QSlider(Qt.Horizontal)
        self.screenshot_quality_slider.setObjectName("ScreenshotQualitySlider")
        self.screenshot_quality_slider.setRange(50, 100)
        self.screenshot_quality_slider.setValue(int(getattr(state, "screenshot_quality", 95)))
        self.screenshot_quality_slider.setToolTip(tr("tt_screenshot_quality"))
        self.screenshot_quality_slider.valueChanged.connect(self.on_screenshot_quality_slider)
        sq_lay.addWidget(self.screenshot_quality_slider)
        self.card_screenshot.body_layout.addWidget(self.screenshot_quality_container)

        # Speed / Effort Slider Container (for WebP, AVIF, JXL, PNG)
        self.screenshot_speed_container = QWidget()
        spd_lay = QVBoxLayout(self.screenshot_speed_container)
        spd_lay.setContentsMargins(0, 4, 0, 0)
        spd_lay.setSpacing(4)

        spdf = QWidget()
        spdl = QHBoxLayout(spdf)
        spdl.setContentsMargins(0, 0, 0, 0)
        self.lbl_screenshot_speed_title = QLabel()
        spdl.addWidget(self.lbl_screenshot_speed_title)
        spdl.addStretch()
        self.lbl_screenshot_speed_val = QLabel("6")
        self.lbl_screenshot_speed_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_screenshot_speed_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        spdl.addWidget(self.lbl_screenshot_speed_val)
        spd_lay.addWidget(spdf)

        self.screenshot_speed_slider = QSlider(Qt.Horizontal)
        self.screenshot_speed_slider.setObjectName("ScreenshotSpeedSlider")
        self.screenshot_speed_slider.valueChanged.connect(self.on_screenshot_speed_slider)
        spd_lay.addWidget(self.screenshot_speed_slider)

        self.lbl_screenshot_speed_desc = QLabel()
        self.lbl_screenshot_speed_desc.setObjectName("DescLabel")
        self.lbl_screenshot_speed_desc.setWordWrap(True)
        spd_lay.addWidget(self.lbl_screenshot_speed_desc)

        self.card_screenshot.body_layout.addWidget(self.screenshot_speed_container)
        
        # 1. Raw Save Directory Selection Container
        self.screenshot_raw_path_container = QWidget()
        sp_raw_lay = QVBoxLayout(self.screenshot_raw_path_container)
        sp_raw_lay.setContentsMargins(0, 4, 0, 2)
        sp_raw_lay.setSpacing(4)

        sp_raw_hdr = QHBoxLayout()
        self.lbl_screenshot_raw_dir = QLabel(tr("lbl_screenshot_raw_dir"))
        self.lbl_screenshot_raw_dir.setObjectName("FieldLabel")
        sp_raw_hdr.addWidget(self.lbl_screenshot_raw_dir)
        sp_raw_hdr.addStretch()
        sp_raw_lay.addLayout(sp_raw_hdr)

        sp_raw_input_lay = QHBoxLayout()
        sp_raw_input_lay.setSpacing(6)

        self.txt_screenshot_raw_path = QLineEdit()
        self.txt_screenshot_raw_path.setPlaceholderText(tr("ph_screenshot_raw_dir"))
        self.txt_screenshot_raw_path.setText(getattr(state, "screenshot_raw_save_dir", ""))
        self.txt_screenshot_raw_path.setToolTip(tr("tt_screenshot_raw_dir"))
        self.txt_screenshot_raw_path.textChanged.connect(self.on_screenshot_raw_path_changed)
        sp_raw_input_lay.addWidget(self.txt_screenshot_raw_path, stretch=1)

        self.btn_screenshot_raw_browse = QPushButton(tr("btn_screenshot_browse"))
        self.btn_screenshot_raw_browse.setObjectName("ToggleBtn")
        self.btn_screenshot_raw_browse.setToolTip(tr("tt_screenshot_browse"))
        self.btn_screenshot_raw_browse.clicked.connect(self.on_screenshot_raw_browse)
        sp_raw_input_lay.addWidget(self.btn_screenshot_raw_browse)

        self.btn_screenshot_raw_clear = QPushButton(tr("btn_screenshot_clear"))
        self.btn_screenshot_raw_clear.setObjectName("KeyClearBtn")
        self.btn_screenshot_raw_clear.setToolTip(tr("tt_screenshot_clear"))
        self.btn_screenshot_raw_clear.clicked.connect(self.on_screenshot_raw_clear_path)
        sp_raw_input_lay.addWidget(self.btn_screenshot_raw_clear)

        self.btn_screenshot_raw_open = QPushButton(tr("btn_screenshot_open"))
        self.btn_screenshot_raw_open.setObjectName("ToggleBtn")
        self.btn_screenshot_raw_open.setToolTip(tr("tt_screenshot_open"))
        self.btn_screenshot_raw_open.clicked.connect(self.on_screenshot_raw_open_folder)
        sp_raw_input_lay.addWidget(self.btn_screenshot_raw_open)

        sp_raw_lay.addLayout(sp_raw_input_lay)

        self.lbl_screenshot_raw_path_note = QLabel()
        self.lbl_screenshot_raw_path_note.setWordWrap(True)
        sp_raw_lay.addWidget(self.lbl_screenshot_raw_path_note)
        self.card_screenshot.body_layout.addWidget(self.screenshot_raw_path_container)

        # 2. Processed Save Directory Selection Container
        self.screenshot_proc_path_container = QWidget()
        sp_proc_lay = QVBoxLayout(self.screenshot_proc_path_container)
        sp_proc_lay.setContentsMargins(0, 4, 0, 4)
        sp_proc_lay.setSpacing(4)

        sp_proc_hdr = QHBoxLayout()
        self.lbl_screenshot_processed_dir = QLabel(tr("lbl_screenshot_processed_dir"))
        self.lbl_screenshot_processed_dir.setObjectName("FieldLabel")
        sp_proc_hdr.addWidget(self.lbl_screenshot_processed_dir)
        sp_proc_hdr.addStretch()
        sp_proc_lay.addLayout(sp_proc_hdr)

        sp_proc_input_lay = QHBoxLayout()
        sp_proc_input_lay.setSpacing(6)

        self.txt_screenshot_proc_path = QLineEdit()
        self.txt_screenshot_proc_path.setPlaceholderText(tr("ph_screenshot_processed_dir"))
        self.txt_screenshot_proc_path.setText(getattr(state, "screenshot_processed_save_dir", ""))
        self.txt_screenshot_proc_path.setToolTip(tr("tt_screenshot_processed_dir"))
        self.txt_screenshot_proc_path.textChanged.connect(self.on_screenshot_proc_path_changed)
        sp_proc_input_lay.addWidget(self.txt_screenshot_proc_path, stretch=1)

        self.btn_screenshot_proc_browse = QPushButton(tr("btn_screenshot_browse"))
        self.btn_screenshot_proc_browse.setObjectName("ToggleBtn")
        self.btn_screenshot_proc_browse.setToolTip(tr("tt_screenshot_browse"))
        self.btn_screenshot_proc_browse.clicked.connect(self.on_screenshot_proc_browse)
        sp_proc_input_lay.addWidget(self.btn_screenshot_proc_browse)

        self.btn_screenshot_proc_clear = QPushButton(tr("btn_screenshot_clear"))
        self.btn_screenshot_proc_clear.setObjectName("KeyClearBtn")
        self.btn_screenshot_proc_clear.setToolTip(tr("tt_screenshot_clear"))
        self.btn_screenshot_proc_clear.clicked.connect(self.on_screenshot_proc_clear_path)
        sp_proc_input_lay.addWidget(self.btn_screenshot_proc_clear)

        self.btn_screenshot_proc_open = QPushButton(tr("btn_screenshot_open"))
        self.btn_screenshot_proc_open.setObjectName("ToggleBtn")
        self.btn_screenshot_proc_open.setToolTip(tr("tt_screenshot_open"))
        self.btn_screenshot_proc_open.clicked.connect(self.on_screenshot_proc_open_folder)
        sp_proc_input_lay.addWidget(self.btn_screenshot_proc_open)

        sp_proc_lay.addLayout(sp_proc_input_lay)

        self.lbl_screenshot_proc_path_note = QLabel()
        self.lbl_screenshot_proc_path_note.setWordWrap(True)
        sp_proc_lay.addWidget(self.lbl_screenshot_proc_path_note)
        self.card_screenshot.body_layout.addWidget(self.screenshot_proc_path_container)

        self._update_screenshot_path_status()
        
        # Smart CG Mode Toggle
        self.cb_screenshot_cg_mode = QCheckBox(tr("cb_screenshot_cg_mode"))
        self.cb_screenshot_cg_mode.setChecked(getattr(state, "screenshot_cg_mode_enabled", True))
        self.cb_screenshot_cg_mode.setToolTip(tr("tt_screenshot_cg_mode"))
        self.cb_screenshot_cg_mode.toggled.connect(self.on_screenshot_cg_mode_toggle)
        self.card_screenshot.body_layout.addWidget(self.cb_screenshot_cg_mode)

        # CG Settings Container (visible when CG mode is active)
        self.screenshot_cg_container = QWidget()
        cg_v_lay = QVBoxLayout(self.screenshot_cg_container)
        cg_v_lay.setContentsMargins(16, 2, 0, 2)
        cg_v_lay.setSpacing(4)

        cg_row_lay = QHBoxLayout()
        self.lbl_screenshot_cg_fmt = QLabel(tr("lbl_screenshot_cg_format"))
        self.lbl_screenshot_cg_fmt.setObjectName("FieldLabel")
        cg_row_lay.addWidget(self.lbl_screenshot_cg_fmt)

        self.screenshot_cg_fmt_combo = FormatColorComboBox()
        self.screenshot_cg_formats_map = self._get_screenshot_cg_formats_map()
        self.screenshot_cg_fmt_combo.addItems(list(self.screenshot_cg_formats_map.keys()))
        self.screenshot_cg_fmt_combo.setToolTip(tr("tt_screenshot_cg_format"))
        curr_cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
        match_cg_fmt = next((k for k, v in self.screenshot_cg_formats_map.items() if v == curr_cg_fmt), None)
        if match_cg_fmt:
            self.screenshot_cg_fmt_combo.setCurrentText(match_cg_fmt)
        self.screenshot_cg_fmt_combo.currentTextChanged.connect(self.on_screenshot_cg_format_change)
        cg_row_lay.addWidget(self.screenshot_cg_fmt_combo)
        cg_row_lay.addStretch()
        cg_v_lay.addLayout(cg_row_lay)

        # CG Lossless indicator notice
        self.lbl_screenshot_cg_lossless_note = QLabel(tr("lbl_screenshot_cg_lossless_note"))
        self.lbl_screenshot_cg_lossless_note.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        self.lbl_screenshot_cg_lossless_note.setWordWrap(True)
        cg_v_lay.addWidget(self.lbl_screenshot_cg_lossless_note)

        # CG Quality Slider Container (for lossy CG modes)
        self.screenshot_cg_quality_container = QWidget()
        cg_sq_lay = QVBoxLayout(self.screenshot_cg_quality_container)
        cg_sq_lay.setContentsMargins(0, 2, 0, 0)
        cg_sq_lay.setSpacing(4)

        cg_qf = QWidget()
        cg_ql = QHBoxLayout(cg_qf)
        cg_ql.setContentsMargins(0, 0, 0, 0)
        self.lbl_screenshot_cg_quality_title = QLabel(tr("lbl_screenshot_cg_quality"))
        cg_ql.addWidget(self.lbl_screenshot_cg_quality_title)
        cg_ql.addStretch()
        self.lbl_screenshot_cg_quality_val = QLabel(f"{getattr(state, 'screenshot_cg_quality', 90)}%")
        self.lbl_screenshot_cg_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_screenshot_cg_quality_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        cg_ql.addWidget(self.lbl_screenshot_cg_quality_val)
        cg_sq_lay.addWidget(cg_qf)

        self.screenshot_cg_quality_slider = QSlider(Qt.Horizontal)
        self.screenshot_cg_quality_slider.setObjectName("ScreenshotCgQualitySlider")
        self.screenshot_cg_quality_slider.setRange(50, 100)
        self.screenshot_cg_quality_slider.setValue(int(getattr(state, "screenshot_cg_quality", 90)))
        self.screenshot_cg_quality_slider.setToolTip(tr("tt_screenshot_cg_quality"))
        self.screenshot_cg_quality_slider.valueChanged.connect(self.on_screenshot_cg_quality_slider)
        cg_sq_lay.addWidget(self.screenshot_cg_quality_slider)
        cg_v_lay.addWidget(self.screenshot_cg_quality_container)

        # CG Speed / Effort Slider Container (for WebP, AVIF, JXL, PNG)
        self.screenshot_cg_speed_container = QWidget()
        cg_spd_lay = QVBoxLayout(self.screenshot_cg_speed_container)
        cg_spd_lay.setContentsMargins(0, 2, 0, 0)
        cg_spd_lay.setSpacing(4)

        cg_spdf = QWidget()
        cg_spdl = QHBoxLayout(cg_spdf)
        cg_spdl.setContentsMargins(0, 0, 0, 0)
        self.lbl_screenshot_cg_speed_title = QLabel()
        cg_spdl.addWidget(self.lbl_screenshot_cg_speed_title)
        cg_spdl.addStretch()
        self.lbl_screenshot_cg_speed_val = QLabel("6")
        self.lbl_screenshot_cg_speed_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        self.lbl_screenshot_cg_speed_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        cg_spdl.addWidget(self.lbl_screenshot_cg_speed_val)
        cg_spd_lay.addWidget(cg_spdf)

        self.screenshot_cg_speed_slider = QSlider(Qt.Horizontal)
        self.screenshot_cg_speed_slider.setObjectName("ScreenshotCgSpeedSlider")
        self.screenshot_cg_speed_slider.valueChanged.connect(self.on_screenshot_cg_speed_slider)
        cg_spd_lay.addWidget(self.screenshot_cg_speed_slider)

        self.lbl_screenshot_cg_speed_desc = QLabel()
        self.lbl_screenshot_cg_speed_desc.setObjectName("DescLabel")
        self.lbl_screenshot_cg_speed_desc.setWordWrap(True)
        cg_spd_lay.addWidget(self.lbl_screenshot_cg_speed_desc)

        cg_v_lay.addWidget(self.screenshot_cg_speed_container)

        self.card_screenshot.body_layout.addWidget(self.screenshot_cg_container)

        self.lbl_screenshot_cg_note = QLabel(tr("lbl_screenshot_cg_note"))
        self.lbl_screenshot_cg_note.setStyleSheet(f"color: {C['green']}; font-size: 11px; margin-top: 2px; margin-left: 16px;")
        self.lbl_screenshot_cg_note.setWordWrap(True)
        self.card_screenshot.body_layout.addWidget(self.lbl_screenshot_cg_note)
        
        cg_active = getattr(state, "screenshot_cg_mode_enabled", True)
        self.screenshot_cg_container.setVisible(cg_active)
        self.lbl_screenshot_cg_note.setVisible(cg_active)
        self._update_screenshot_cg_format_desc()
        
        self.card_screenshot.body_layout.addStretch()
        scroll_layout.addWidget(self.card_screenshot, 3, 0, 1, 2)
        self._update_screenshot_format_desc()
        self._update_screenshot_speed_ui()
        self._update_screenshot_cg_speed_ui()
        self._update_screenshot_safe_zones()
        
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

    def _build_settings(self):
        """Backward compatible alias for page setup."""
        return self

    def on_ui_lang_change(self, val):
        """Switches the application UI language and retranslates all interface elements."""
        new_lang = "tr" if ("TR" in val or "Türkçe" in val) else "en"
        if getattr(state, "app_language", "tr") != new_lang:
            state.app_language = new_lang
            config.save_config()
            mw = getattr(self, "main_window", None) or getattr(state, "app_instance", None)
            if mw and hasattr(mw, "retranslate_ui"):
                mw.retranslate_ui()
            else:
                self.retranslate_ui()

    def retranslate_ui(self):
        """Retranslates all text strings for SettingsPage."""
        if hasattr(self, "settings_title_lbl"): self.settings_title_lbl.setText(tr("settings_title"))
        if hasattr(self, "card_ui_lang") and self.card_ui_lang.hdr_label: self.card_ui_lang.hdr_label.setText(tr("card_ui_language"))
        if hasattr(self, "lbl_ui_lang"): self.lbl_ui_lang.setText(tr("lbl_ui_language"))
        if hasattr(self, "ui_lang_combo"):
            self.ui_lang_combo.blockSignals(True)
            curr = getattr(state, "app_language", "tr")
            self.ui_lang_combo.setCurrentText("🇹🇷 TR" if curr == "tr" else "🇬🇧 EN")
            self.ui_lang_combo.setToolTip(tr("tt_ui_language"))
            self.ui_lang_combo.blockSignals(False)
        
        if hasattr(self, "cb_mouse_wheel_adjust"):
            self.cb_mouse_wheel_adjust.setText(tr("cb_mouse_wheel_adjust"))
            self.cb_mouse_wheel_adjust.setToolTip(tr("tt_mouse_wheel_adjust"))
        if hasattr(self, "lbl_mouse_wheel_adjust_desc"):
            self.lbl_mouse_wheel_adjust_desc.setText(tr("desc_mouse_wheel_adjust"))
        if hasattr(self, "lbl_notif_duration_title"):
            self.lbl_notif_duration_title.setText(tr("lbl_notif_duration"))
        if hasattr(self, "notif_duration_slider"):
            self.notif_duration_slider.setToolTip(tr("tt_notif_duration"))
        if hasattr(self, "lbl_notif_duration_desc"):
            self.lbl_notif_duration_desc.setText(tr("desc_notif_duration"))
        if hasattr(self, "card_ocr") and self.card_ocr.hdr_label: self.card_ocr.hdr_label.setText(tr("card_ocr_model"))
        if hasattr(self, "lbl_active_ocr"): self.lbl_active_ocr.setText(tr("lbl_active_ocr"))
        if hasattr(self, "ocr_tier_om"):
            self.ocr_tiers_map = {
                tr("ocr_medium"): "medium",
                tr("ocr_small"): "small",
                tr("ocr_tiny"): "tiny"
            }
            self.ocr_tier_om.blockSignals(True)
            self.ocr_tier_om.clear()
            self.ocr_tier_om.addItems([tr("ocr_medium"), tr("ocr_small"), tr("ocr_tiny")])
            self.ocr_tier_om.setToolTip(tr("tt_ocr_model"))
            c_tier = getattr(state, "ocr_model_tier", "small").lower()
            ct_txt = tr("ocr_small")
            if c_tier == "medium": ct_txt = tr("ocr_medium")
            elif c_tier == "tiny": ct_txt = tr("ocr_tiny")
            self.ocr_tier_om.setCurrentText(ct_txt)
            self.ocr_tier_om.blockSignals(False)
        if hasattr(self, "chk_rapid_fast"):
            self.chk_rapid_fast.setText(tr("cb_rapid_fast"))
            self.chk_rapid_fast.setToolTip(tr("tt_rapid_fast"))
        if hasattr(self, "chk_smart_bg_filter"):
            self.chk_smart_bg_filter.setText(tr("cb_smart_bg_filter"))
            self.chk_smart_bg_filter.setToolTip(tr("tt_smart_bg_filter"))
        if hasattr(self, "chk_vertical_sign_filter"):
            self.chk_vertical_sign_filter.setText(tr("cb_vertical_sign_filter"))
            self.chk_vertical_sign_filter.setToolTip(tr("tt_vertical_sign_filter"))
        self._update_ocr_engine_desc()
        
        if hasattr(self, "auto_hide_cb"):
            self.auto_hide_cb.setText(tr("cb_auto_hide"))
            self.auto_hide_cb.setToolTip(tr("tt_auto_hide"))
        if hasattr(self, "lbl_auto_hide_note"): self.lbl_auto_hide_note.setText(tr("lbl_auto_hide_desc"))
        if hasattr(self, "lbl_auto_hide_delay_title"): self.lbl_auto_hide_delay_title.setText(tr("lbl_hide_delay"))
        
        if hasattr(self, "card_vocab") and self.card_vocab.hdr_label: self.card_vocab.hdr_label.setText(tr("card_target_word"))
        if hasattr(self, "lbl_target_word_desc"): self.lbl_target_word_desc.setText(tr("target_word_desc"))
        if hasattr(self, "target_word_cb"):
            self.target_word_cb.setText(tr("cb_target_word"))
            self.target_word_cb.setToolTip(tr("tt_target_word"))
        if hasattr(self, "target_word_block_cb"):
            self.target_word_block_cb.setText(tr("cb_block_keyboard"))
            self.target_word_block_cb.setToolTip(tr("tt_block_keyboard"))
        if hasattr(self, "lbl_target_word_excluded_title"): self.lbl_target_word_excluded_title.setText(tr("lbl_excluded_keys"))
        if hasattr(self, "lbl_target_word_excluded_desc"): self.lbl_target_word_excluded_desc.setText(tr("desc_excluded_keys"))
        if hasattr(self, "populate_excluded_keys_ui"): self.populate_excluded_keys_ui()
        if hasattr(self, "lbl_wl_interval_title"): self.lbl_wl_interval_title.setText(tr("lbl_wl_speed"))
        if hasattr(self, "lbl_word_delay_title"): self.lbl_word_delay_title.setText(tr("lbl_popup_duration"))
        
        if hasattr(self, "card_screenshot") and self.card_screenshot.hdr_label: self.card_screenshot.hdr_label.setText(tr("card_screenshot"))
        if hasattr(self, "lbl_screenshot_fmt"): self.lbl_screenshot_fmt.setText(tr("lbl_screenshot_format"))
        if hasattr(self, "screenshot_fmt_combo"):
            self.screenshot_formats_map = self._get_screenshot_formats_map()
            self.screenshot_fmt_combo.blockSignals(True)
            self.screenshot_fmt_combo.clear()
            self.screenshot_fmt_combo.addItems(list(self.screenshot_formats_map.keys()))
            self.screenshot_fmt_combo.setToolTip(tr("tt_screenshot_format"))
            curr_fmt = getattr(state, "screenshot_format", "webp_lossy")
            match_fmt = next((k for k, v in self.screenshot_formats_map.items() if v == curr_fmt), None)
            if match_fmt:
                self.screenshot_fmt_combo.setCurrentText(match_fmt)
            self.screenshot_fmt_combo.blockSignals(False)
            self.screenshot_fmt_combo.updateGeometry()
        if hasattr(self, "lbl_screenshot_quality_title"): self.lbl_screenshot_quality_title.setText(tr("lbl_screenshot_quality"))
        if hasattr(self, "lbl_screenshot_lossless_note"): self.lbl_screenshot_lossless_note.setText(tr("lbl_screenshot_lossless_note"))
        if hasattr(self, "screenshot_quality_slider"): self.screenshot_quality_slider.setToolTip(tr("tt_screenshot_quality"))
        if hasattr(self, "lbl_screenshot_raw_dir"): self.lbl_screenshot_raw_dir.setText(tr("lbl_screenshot_raw_dir"))
        if hasattr(self, "txt_screenshot_raw_path"):
            self.txt_screenshot_raw_path.setPlaceholderText(tr("ph_screenshot_raw_dir"))
            self.txt_screenshot_raw_path.setToolTip(tr("tt_screenshot_raw_dir"))
        if hasattr(self, "btn_screenshot_raw_browse"):
            self.btn_screenshot_raw_browse.setText(tr("btn_screenshot_browse"))
            self.btn_screenshot_raw_browse.setToolTip(tr("tt_screenshot_browse"))
        if hasattr(self, "btn_screenshot_raw_clear"):
            self.btn_screenshot_raw_clear.setText(tr("btn_screenshot_clear"))
            self.btn_screenshot_raw_clear.setToolTip(tr("tt_screenshot_clear"))
        if hasattr(self, "btn_screenshot_raw_open"):
            self.btn_screenshot_raw_open.setText(tr("btn_screenshot_open"))
            self.btn_screenshot_raw_open.setToolTip(tr("tt_screenshot_open"))

        if hasattr(self, "lbl_screenshot_processed_dir"): self.lbl_screenshot_processed_dir.setText(tr("lbl_screenshot_processed_dir"))
        if hasattr(self, "txt_screenshot_proc_path"):
            self.txt_screenshot_proc_path.setPlaceholderText(tr("ph_screenshot_processed_dir"))
            self.txt_screenshot_proc_path.setToolTip(tr("tt_screenshot_processed_dir"))
        if hasattr(self, "btn_screenshot_proc_browse"):
            self.btn_screenshot_proc_browse.setText(tr("btn_screenshot_browse"))
            self.btn_screenshot_proc_browse.setToolTip(tr("tt_screenshot_browse"))
        if hasattr(self, "btn_screenshot_proc_clear"):
            self.btn_screenshot_proc_clear.setText(tr("btn_screenshot_clear"))
            self.btn_screenshot_proc_clear.setToolTip(tr("tt_screenshot_clear"))
        if hasattr(self, "btn_screenshot_proc_open"):
            self.btn_screenshot_proc_open.setText(tr("btn_screenshot_open"))
            self.btn_screenshot_proc_open.setToolTip(tr("tt_screenshot_open"))

        if hasattr(self, "_update_screenshot_path_status"): self._update_screenshot_path_status()
        if hasattr(self, "cb_screenshot_cg_mode"):
            self.cb_screenshot_cg_mode.setText(tr("cb_screenshot_cg_mode"))
            self.cb_screenshot_cg_mode.setToolTip(tr("tt_screenshot_cg_mode"))
        if hasattr(self, "lbl_screenshot_cg_fmt"): self.lbl_screenshot_cg_fmt.setText(tr("lbl_screenshot_cg_format"))
        if hasattr(self, "screenshot_cg_fmt_combo"):
            self.screenshot_cg_formats_map = self._get_screenshot_cg_formats_map()
            self.screenshot_cg_fmt_combo.blockSignals(True)
            self.screenshot_cg_fmt_combo.clear()
            self.screenshot_cg_fmt_combo.addItems(list(self.screenshot_cg_formats_map.keys()))
            self.screenshot_cg_fmt_combo.setToolTip(tr("tt_screenshot_cg_format"))
            curr_cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
            match_cg_fmt = next((k for k, v in self.screenshot_cg_formats_map.items() if v == curr_cg_fmt), None)
            if match_cg_fmt:
                self.screenshot_cg_fmt_combo.setCurrentText(match_cg_fmt)
            self.screenshot_cg_fmt_combo.blockSignals(False)
            self.screenshot_cg_fmt_combo.updateGeometry()
        if hasattr(self, "lbl_screenshot_cg_quality_title"): self.lbl_screenshot_cg_quality_title.setText(tr("lbl_screenshot_cg_quality"))
        if hasattr(self, "lbl_screenshot_cg_lossless_note"): self.lbl_screenshot_cg_lossless_note.setText(tr("lbl_screenshot_cg_lossless_note"))
        if hasattr(self, "screenshot_cg_quality_slider"): self.screenshot_cg_quality_slider.setToolTip(tr("tt_screenshot_cg_quality"))
        if hasattr(self, "lbl_screenshot_cg_note"): self.lbl_screenshot_cg_note.setText(tr("lbl_screenshot_cg_note"))
        if hasattr(self, "_update_screenshot_cg_format_desc"): self._update_screenshot_cg_format_desc()
        if hasattr(self, "_update_screenshot_format_desc"): self._update_screenshot_format_desc()
        if hasattr(self, "_update_screenshot_speed_ui"): self._update_screenshot_speed_ui()
        if hasattr(self, "_update_screenshot_cg_speed_ui"): self._update_screenshot_cg_speed_ui()
        if hasattr(self, "_update_screenshot_safe_zones"): self._update_screenshot_safe_zones()


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to SettingsPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        if hasattr(self, "settings_title_lbl") and self.settings_title_lbl:
            self.settings_title_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")
        if hasattr(self, "lbl_active_ocr") and self.lbl_active_ocr:
            self.lbl_active_ocr.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C['text']};")
        if hasattr(self, "lbl_target_word_desc") and self.lbl_target_word_desc:
            self.lbl_target_word_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 6px;")
        if hasattr(self, "lbl_target_word_excluded_title") and self.lbl_target_word_excluded_title:
            self.lbl_target_word_excluded_title.setStyleSheet(f"font-weight: 600; font-size: 12px; color: {C['text']}; margin-top: 6px;")
        if hasattr(self, "lbl_target_word_excluded_desc") and self.lbl_target_word_excluded_desc:
            self.lbl_target_word_excluded_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 4px;")
        if hasattr(self, "populate_excluded_keys_ui"):
            self.populate_excluded_keys_ui()
        if hasattr(self, "lbl_wl_interval") and self.lbl_wl_interval:
            self.lbl_wl_interval.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_notif_duration") and self.lbl_notif_duration:
            self.lbl_notif_duration.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_word_delay") and self.lbl_word_delay:
            self.lbl_word_delay.setStyleSheet(f"color: {C['green']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "_update_ocr_engine_desc"):
            self._update_ocr_engine_desc()
        if hasattr(self, "lbl_screenshot_quality_val") and self.lbl_screenshot_quality_val:
            self.lbl_screenshot_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_screenshot_lossless_note") and self.lbl_screenshot_lossless_note:
            self.lbl_screenshot_lossless_note.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        if hasattr(self, "_update_screenshot_path_status"):
            self._update_screenshot_path_status()
        if hasattr(self, "_update_screenshot_format_desc"):
            self._update_screenshot_format_desc()
        if hasattr(self, "_update_screenshot_safe_zones"):
            self._update_screenshot_safe_zones()
        if hasattr(self, "screenshot_fmt_combo") and self.screenshot_fmt_combo:
            self.screenshot_fmt_combo.update()
        if hasattr(self, "screenshot_cg_fmt_combo") and self.screenshot_cg_fmt_combo:
            self.screenshot_cg_fmt_combo.update()
        # Settings page CG screenshot labels
        if hasattr(self, "lbl_screenshot_cg_lossless_note") and self.lbl_screenshot_cg_lossless_note:
            self.lbl_screenshot_cg_lossless_note.setStyleSheet(f"color: {C['cyan']}; font-size: 11px;")
        if hasattr(self, "lbl_screenshot_cg_quality_val") and self.lbl_screenshot_cg_quality_val:
            self.lbl_screenshot_cg_quality_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_screenshot_cg_speed_val") and self.lbl_screenshot_cg_speed_val:
            self.lbl_screenshot_cg_speed_val.setStyleSheet(f"color: {C['accent']}; font-weight: bold; min-width: 50px;")
        if hasattr(self, "lbl_screenshot_cg_note") and self.lbl_screenshot_cg_note:
            self.lbl_screenshot_cg_note.setStyleSheet(f"color: {C['green']}; font-size: 11px; margin-top: 2px; margin-left: 16px;")


    def _get_screenshot_formats_map(self):
        return {
            tr("fmt_webp_lossy"): "webp_lossy",
            tr("fmt_webp_lossless"): "webp_lossless",
            tr("fmt_png"): "png",
            tr("fmt_jxl_lossless"): "jxl_lossless",
            tr("fmt_jxl_lossy"): "jxl_lossy",
            tr("fmt_avif_lossless"): "avif_lossless",
            tr("fmt_avif_lossy"): "avif_lossy",
            tr("fmt_jpg"): "jpg",
        }

    def _get_screenshot_cg_formats_map(self):
        return {
            tr("fmt_webp_lossless"): "webp_lossless",
            tr("fmt_jxl_lossless"): "jxl_lossless",
            tr("fmt_avif_lossless"): "avif_lossless",
            tr("fmt_png"): "png",
            tr("fmt_avif_lossy"): "avif_lossy",
            tr("fmt_jxl_lossy"): "jxl_lossy",
            tr("fmt_webp_lossy"): "webp_lossy",
            tr("fmt_jpg"): "jpg",
        }

    def _get_format_safe_zone(self, fmt_key):
        fmt_key = str(fmt_key).lower()
        if "webp" in fmt_key:
            return 0, 6, 4, 6
        elif "avif" in fmt_key:
            return 0, 10, 6, 8
        elif "jxl" in fmt_key:
            return 1, 9, 6, 8
        elif fmt_key == "png":
            return 0, 9, 5, 7
        return 0, 10, 0, 10

    def _update_screenshot_quality_label(self, val):
        val = int(val)
        is_safe = (80 <= val <= 95)
        badge = f" ({tr('lbl_slider_recommended_badge')})" if is_safe else ""
        color = C.get("green", "#34d399") if is_safe else C.get("accent", "#7c5cfc")
        if hasattr(self, "lbl_screenshot_quality_val") and self.lbl_screenshot_quality_val:
            self.lbl_screenshot_quality_val.setText(f"{val}%{badge}")
            self.lbl_screenshot_quality_val.setStyleSheet(f"color: {color}; font-weight: bold; min-width: 50px;")

    def _update_screenshot_cg_quality_label(self, val):
        val = int(val)
        is_safe = (80 <= val <= 95)
        badge = f" ({tr('lbl_slider_recommended_badge')})" if is_safe else ""
        color = C.get("green", "#34d399") if is_safe else C.get("accent", "#7c5cfc")
        if hasattr(self, "lbl_screenshot_cg_quality_val") and self.lbl_screenshot_cg_quality_val:
            self.lbl_screenshot_cg_quality_val.setText(f"{val}%{badge}")
            self.lbl_screenshot_cg_quality_val.setStyleSheet(f"color: {color}; font-weight: bold; min-width: 50px;")

    def _update_screenshot_speed_label(self, val):
        val = int(val)
        fmt_key = getattr(state, "screenshot_format", "webp_lossy")
        vmin, vmax, smin, smax = self._get_format_safe_zone(fmt_key)
        is_safe = (smin <= val <= smax)
        badge = f" ({tr('lbl_slider_recommended_badge')})" if is_safe else ""
        color = C.get("green", "#34d399") if is_safe else C.get("accent", "#7c5cfc")
        if hasattr(self, "lbl_screenshot_speed_val") and self.lbl_screenshot_speed_val:
            self.lbl_screenshot_speed_val.setText(f"{val}{badge}")
            self.lbl_screenshot_speed_val.setStyleSheet(f"color: {color}; font-weight: bold; min-width: 50px;")

    def _update_screenshot_cg_speed_label(self, val):
        val = int(val)
        cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
        vmin, vmax, smin, smax = self._get_format_safe_zone(cg_fmt)
        is_safe = (smin <= val <= smax)
        badge = f" ({tr('lbl_slider_recommended_badge')})" if is_safe else ""
        color = C.get("green", "#34d399") if is_safe else C.get("accent", "#7c5cfc")
        if hasattr(self, "lbl_screenshot_cg_speed_val") and self.lbl_screenshot_cg_speed_val:
            self.lbl_screenshot_cg_speed_val.setText(f"{val}{badge}")
            self.lbl_screenshot_cg_speed_val.setStyleSheet(f"color: {color}; font-weight: bold; min-width: 50px;")

    def _update_screenshot_safe_zones(self):
        # 1. Standard Quality Slider (50-100, safe: 80-95)
        if hasattr(self, "screenshot_quality_slider") and self.screenshot_quality_slider:
            qss = generate_slider_safe_zone_qss("ScreenshotQualitySlider", 50, 100, 80, 95, C)
            self.screenshot_quality_slider.setStyleSheet(qss)
            self._update_screenshot_quality_label(self.screenshot_quality_slider.value())

        # 2. CG Quality Slider (50-100, safe: 80-95)
        if hasattr(self, "screenshot_cg_quality_slider") and self.screenshot_cg_quality_slider:
            qss = generate_slider_safe_zone_qss("ScreenshotCgQualitySlider", 50, 100, 80, 95, C)
            self.screenshot_cg_quality_slider.setStyleSheet(qss)
            self._update_screenshot_cg_quality_label(self.screenshot_cg_quality_slider.value())

        # 3. Standard Speed Slider
        if hasattr(self, "screenshot_speed_slider") and self.screenshot_speed_slider:
            fmt_key = getattr(state, "screenshot_format", "webp_lossy")
            vmin, vmax, smin, smax = self._get_format_safe_zone(fmt_key)
            qss = generate_slider_safe_zone_qss("ScreenshotSpeedSlider", vmin, vmax, smin, smax, C)
            self.screenshot_speed_slider.setStyleSheet(qss)
            self._update_screenshot_speed_label(self.screenshot_speed_slider.value())

        # 4. CG Speed Slider
        if hasattr(self, "screenshot_cg_speed_slider") and self.screenshot_cg_speed_slider:
            cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
            vmin, vmax, smin, smax = self._get_format_safe_zone(cg_fmt)
            qss = generate_slider_safe_zone_qss("ScreenshotCgSpeedSlider", vmin, vmax, smin, smax, C)
            self.screenshot_cg_speed_slider.setStyleSheet(qss)
            self._update_screenshot_cg_speed_label(self.screenshot_cg_speed_slider.value())

    def on_screenshot_format_change(self, val):
        fmt_map = getattr(self, "screenshot_formats_map", None) or self._get_screenshot_formats_map()
        fmt_key = fmt_map.get(val, "webp_lossy")
        state.screenshot_format = fmt_key
        config.save_config()
        self._update_screenshot_format_desc()
        self._update_screenshot_speed_ui()
        self._update_screenshot_safe_zones()
        log_sys(f"[INFO] [Screenshot] Format updated: {fmt_key.upper()}")

    def on_screenshot_cg_mode_toggle(self, checked):
        state.screenshot_cg_mode_enabled = bool(checked)
        config.save_config()
        if hasattr(self, "screenshot_cg_container") and self.screenshot_cg_container:
            self.screenshot_cg_container.setVisible(bool(checked))
        if hasattr(self, "lbl_screenshot_cg_note") and self.lbl_screenshot_cg_note:
            self.lbl_screenshot_cg_note.setVisible(bool(checked))
        log_sys(f"[INFO] [Screenshot] CG Mode toggled: {bool(checked)}")

    def on_screenshot_cg_format_change(self, val):
        fmt_map = getattr(self, "screenshot_cg_formats_map", None) or self._get_screenshot_cg_formats_map()
        fmt_key = fmt_map.get(val, "webp_lossless")
        state.screenshot_cg_format = fmt_key
        config.save_config()
        self._update_screenshot_cg_format_desc()
        self._update_screenshot_cg_speed_ui()
        self._update_screenshot_safe_zones()
        log_sys(f"[INFO] [Screenshot] CG Format updated: {fmt_key.upper()}")

    def on_screenshot_cg_quality_slider(self, val):
        state.screenshot_cg_quality = int(val)
        self._update_screenshot_cg_quality_label(val)
        config.save_config()

    def _update_screenshot_cg_format_desc(self):
        fmt_key = getattr(state, "screenshot_cg_format", "webp_lossless")
        is_lossless = fmt_key in ("webp_lossless", "png", "jxl_lossless", "avif_lossless")
        if hasattr(self, "screenshot_cg_quality_container") and self.screenshot_cg_quality_container:
            self.screenshot_cg_quality_container.setVisible(not is_lossless)
        if hasattr(self, "lbl_screenshot_cg_lossless_note") and self.lbl_screenshot_cg_lossless_note:
            self.lbl_screenshot_cg_lossless_note.setVisible(is_lossless)

    def on_screenshot_speed_slider(self, val):
        fmt_key = getattr(state, "screenshot_format", "webp_lossy")
        val = int(val)
        if "webp" in fmt_key:
            state.screenshot_webp_method = val
        elif "avif" in fmt_key:
            state.screenshot_avif_speed = val
        elif "jxl" in fmt_key:
            state.screenshot_jxl_effort = val
        elif fmt_key == "png":
            state.screenshot_png_compress_level = val
        self._update_screenshot_speed_label(val)
        config.save_config()

    def _update_screenshot_speed_ui(self):
        if not hasattr(self, "screenshot_speed_container"): return
        fmt_key = getattr(state, "screenshot_format", "webp_lossy")
        self.screenshot_speed_slider.blockSignals(True)
        if "webp" in fmt_key:
            self.screenshot_speed_container.setVisible(True)
            self.lbl_screenshot_speed_title.setText(tr("lbl_screenshot_speed_webp"))
            self.screenshot_speed_slider.setRange(0, 6)
            val = int(getattr(state, "screenshot_webp_method", 6))
            self.screenshot_speed_slider.setValue(val)
            self._update_screenshot_speed_label(val)
            self.screenshot_speed_slider.setToolTip(tr("tt_screenshot_speed_webp"))
            self.lbl_screenshot_speed_desc.setText(tr("desc_screenshot_speed_webp"))
        elif "avif" in fmt_key:
            self.screenshot_speed_container.setVisible(True)
            self.lbl_screenshot_speed_title.setText(tr("lbl_screenshot_speed_avif"))
            self.screenshot_speed_slider.setRange(0, 10)
            val = int(getattr(state, "screenshot_avif_speed", 8))
            self.screenshot_speed_slider.setValue(val)
            self._update_screenshot_speed_label(val)
            self.screenshot_speed_slider.setToolTip(tr("tt_screenshot_speed_avif"))
            self.lbl_screenshot_speed_desc.setText(tr("desc_screenshot_speed_avif"))
        elif "jxl" in fmt_key:
            self.screenshot_speed_container.setVisible(True)
            self.lbl_screenshot_speed_title.setText(tr("lbl_screenshot_speed_jxl"))
            self.screenshot_speed_slider.setRange(1, 9)
            val = int(getattr(state, "screenshot_jxl_effort", 7))
            self.screenshot_speed_slider.setValue(val)
            self._update_screenshot_speed_label(val)
            self.screenshot_speed_slider.setToolTip(tr("tt_screenshot_speed_jxl"))
            self.lbl_screenshot_speed_desc.setText(tr("desc_screenshot_speed_jxl"))
        elif fmt_key == "png":
            self.screenshot_speed_container.setVisible(True)
            self.lbl_screenshot_speed_title.setText(tr("lbl_screenshot_speed_png"))
            self.screenshot_speed_slider.setRange(0, 9)
            val = int(getattr(state, "screenshot_png_compress_level", 6))
            self.screenshot_speed_slider.setValue(val)
            self._update_screenshot_speed_label(val)
            self.screenshot_speed_slider.setToolTip(tr("tt_screenshot_speed_png"))
            self.lbl_screenshot_speed_desc.setText(tr("desc_screenshot_speed_png"))
        else:
            self.screenshot_speed_container.setVisible(False)
        self.screenshot_speed_slider.blockSignals(False)
        self._update_screenshot_safe_zones()

    def on_screenshot_cg_speed_slider(self, val):
        cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
        val = int(val)
        if "webp" in cg_fmt:
            state.screenshot_cg_webp_method = val
        elif "avif" in cg_fmt:
            state.screenshot_cg_avif_speed = val
        elif "jxl" in cg_fmt:
            state.screenshot_cg_jxl_effort = val
        elif cg_fmt == "png":
            state.screenshot_cg_png_compress_level = val
        self._update_screenshot_cg_speed_label(val)
        config.save_config()

    def _update_screenshot_cg_speed_ui(self):
        if not hasattr(self, "screenshot_cg_speed_container"): return
        cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
        self.screenshot_cg_speed_slider.blockSignals(True)
        if "webp" in cg_fmt:
            self.screenshot_cg_speed_container.setVisible(True)
            self.lbl_screenshot_cg_speed_title.setText(tr("lbl_screenshot_cg_speed_webp"))
            self.screenshot_cg_speed_slider.setRange(0, 6)
            val = int(getattr(state, "screenshot_cg_webp_method", 6))
            self.screenshot_cg_speed_slider.setValue(val)
            self._update_screenshot_cg_speed_label(val)
            self.screenshot_cg_speed_slider.setToolTip(tr("tt_screenshot_speed_webp"))
            self.lbl_screenshot_cg_speed_desc.setText(tr("desc_screenshot_speed_webp"))
        elif "avif" in cg_fmt:
            self.screenshot_cg_speed_container.setVisible(True)
            self.lbl_screenshot_cg_speed_title.setText(tr("lbl_screenshot_cg_speed_avif"))
            self.screenshot_cg_speed_slider.setRange(0, 10)
            val = int(getattr(state, "screenshot_cg_avif_speed", 8))
            self.screenshot_cg_speed_slider.setValue(val)
            self._update_screenshot_cg_speed_label(val)
            self.screenshot_cg_speed_slider.setToolTip(tr("tt_screenshot_speed_avif"))
            self.lbl_screenshot_cg_speed_desc.setText(tr("desc_screenshot_speed_avif"))
        elif "jxl" in cg_fmt:
            self.screenshot_cg_speed_container.setVisible(True)
            self.lbl_screenshot_cg_speed_title.setText(tr("lbl_screenshot_cg_speed_jxl"))
            self.screenshot_cg_speed_slider.setRange(1, 9)
            val = int(getattr(state, "screenshot_cg_jxl_effort", 7))
            self.screenshot_cg_speed_slider.setValue(val)
            self._update_screenshot_cg_speed_label(val)
            self.screenshot_cg_speed_slider.setToolTip(tr("tt_screenshot_speed_jxl"))
            self.lbl_screenshot_cg_speed_desc.setText(tr("desc_screenshot_speed_jxl"))
        elif cg_fmt == "png":
            self.screenshot_cg_speed_container.setVisible(True)
            self.lbl_screenshot_cg_speed_title.setText(tr("lbl_screenshot_cg_speed_png"))
            self.screenshot_cg_speed_slider.setRange(0, 9)
            val = int(getattr(state, "screenshot_cg_png_compress_level", 6))
            self.screenshot_cg_speed_slider.setValue(val)
            self._update_screenshot_cg_speed_label(val)
            self.screenshot_cg_speed_slider.setToolTip(tr("tt_screenshot_speed_png"))
            self.lbl_screenshot_cg_speed_desc.setText(tr("desc_screenshot_speed_png"))
        else:
            self.screenshot_cg_speed_container.setVisible(False)
        self.screenshot_cg_speed_slider.blockSignals(False)
        self._update_screenshot_safe_zones()

    def on_screenshot_quality_slider(self, val):
        state.screenshot_quality = int(val)
        self._update_screenshot_quality_label(val)
        config.save_config()

    def _update_screenshot_format_desc(self):
        if not hasattr(self, "lbl_screenshot_fmt_desc"): return
        fmt_key = getattr(state, "screenshot_format", "webp_lossy")
        desc_map = {
            "webp_lossy": tr("desc_fmt_webp_lossy"),
            "webp_lossless": tr("desc_fmt_webp_lossless"),
            "png": tr("desc_fmt_png"),
            "jxl_lossless": tr("desc_fmt_jxl_lossless"),
            "jxl_lossy": tr("desc_fmt_jxl_lossy"),
            "avif_lossless": tr("desc_fmt_avif_lossless"),
            "avif_lossy": tr("desc_fmt_avif_lossy"),
            "jpg": tr("desc_fmt_jpg"),
        }
        self.lbl_screenshot_fmt_desc.setText(desc_map.get(fmt_key, ""))
        is_lossless = fmt_key in ("webp_lossless", "png", "jxl_lossless", "avif_lossless")
        if hasattr(self, "screenshot_quality_container") and self.screenshot_quality_container:
            self.screenshot_quality_container.setVisible(not is_lossless)
        if hasattr(self, "lbl_screenshot_lossless_note") and self.lbl_screenshot_lossless_note:
            self.lbl_screenshot_lossless_note.setVisible(is_lossless)

    def on_screenshot_raw_browse(self):
        import core.screenshot as sc
        curr = getattr(state, "screenshot_raw_save_dir", "").strip() or sc.get_screenshot_raw_save_dir()
        selected_dir = QFileDialog.getExistingDirectory(self, tr("dialog_select_screenshot_raw_dir"), curr)
        if selected_dir:
            selected_dir = os.path.normpath(selected_dir)
            state.screenshot_raw_save_dir = selected_dir
            if hasattr(self, "txt_screenshot_raw_path"):
                self.txt_screenshot_raw_path.blockSignals(True)
                self.txt_screenshot_raw_path.setText(selected_dir)
                self.txt_screenshot_raw_path.blockSignals(False)
            config.save_config()
            self._update_screenshot_path_status()
            log_sys(f"[INFO] [Screenshot] Raw save directory set to: {selected_dir}")

    def on_screenshot_raw_clear_path(self):
        state.screenshot_raw_save_dir = ""
        if hasattr(self, "txt_screenshot_raw_path"):
            self.txt_screenshot_raw_path.blockSignals(True)
            self.txt_screenshot_raw_path.clear()
            self.txt_screenshot_raw_path.blockSignals(False)
        config.save_config()
        self._update_screenshot_path_status()
        log_sys("[INFO] [Screenshot] Raw save directory cleared, reverted to default Screenshots.")

    def on_screenshot_raw_open_folder(self):
        import core.screenshot as sc
        target_dir = sc.get_screenshot_raw_save_dir()
        try:
            os.startfile(target_dir)
        except Exception as e:
            log_sys(f"[WARN] [Screenshot] Could not open raw folder '{target_dir}': {e}")

    def on_screenshot_raw_path_changed(self, text):
        clean_path = text.strip()
        state.screenshot_raw_save_dir = clean_path
        config.save_config()
        self._update_screenshot_path_status()

    def on_screenshot_proc_browse(self):
        import core.screenshot as sc
        curr = getattr(state, "screenshot_processed_save_dir", "").strip() or sc.get_screenshot_processed_save_dir()
        selected_dir = QFileDialog.getExistingDirectory(self, tr("dialog_select_screenshot_proc_dir"), curr)
        if selected_dir:
            selected_dir = os.path.normpath(selected_dir)
            state.screenshot_processed_save_dir = selected_dir
            if hasattr(self, "txt_screenshot_proc_path"):
                self.txt_screenshot_proc_path.blockSignals(True)
                self.txt_screenshot_proc_path.setText(selected_dir)
                self.txt_screenshot_proc_path.blockSignals(False)
            config.save_config()
            self._update_screenshot_path_status()
            log_sys(f"[INFO] [Screenshot] Processed save directory set to: {selected_dir}")

    def on_screenshot_proc_clear_path(self):
        state.screenshot_processed_save_dir = ""
        if hasattr(self, "txt_screenshot_proc_path"):
            self.txt_screenshot_proc_path.blockSignals(True)
            self.txt_screenshot_proc_path.clear()
            self.txt_screenshot_proc_path.blockSignals(False)
        config.save_config()
        self._update_screenshot_path_status()
        log_sys("[INFO] [Screenshot] Processed save directory cleared, reverted to default Screenshots.")

    def on_screenshot_proc_open_folder(self):
        import core.screenshot as sc
        target_dir = sc.get_screenshot_processed_save_dir()
        try:
            os.startfile(target_dir)
        except Exception as e:
            log_sys(f"[WARN] [Screenshot] Could not open processed folder '{target_dir}': {e}")

    def on_screenshot_proc_path_changed(self, text):
        clean_path = text.strip()
        state.screenshot_processed_save_dir = clean_path
        config.save_config()
        self._update_screenshot_path_status()

    def _update_screenshot_path_status(self):
        from core.screenshot import validate_directory_path
        
        # 1. Update Raw Status
        if hasattr(self, "lbl_screenshot_raw_path_note"):
            raw_path = getattr(state, "screenshot_raw_save_dir", "").strip()
            is_valid, reason, clean = validate_directory_path(raw_path)
            if not raw_path:
                self.lbl_screenshot_raw_path_note.setText(tr("lbl_screenshot_default_path_active"))
                self.lbl_screenshot_raw_path_note.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_raw_clear"): self.btn_screenshot_raw_clear.setEnabled(False)
            elif is_valid:
                self.lbl_screenshot_raw_path_note.setText(tr("lbl_screenshot_custom_raw_active", path=clean))
                self.lbl_screenshot_raw_path_note.setStyleSheet(f"color: {C['green']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_raw_clear"): self.btn_screenshot_raw_clear.setEnabled(True)
            else:
                self.lbl_screenshot_raw_path_note.setText(tr("lbl_screenshot_path_invalid"))
                self.lbl_screenshot_raw_path_note.setStyleSheet(f"color: {C['red']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_raw_clear"): self.btn_screenshot_raw_clear.setEnabled(True)

        # 2. Update Processed Status
        if hasattr(self, "lbl_screenshot_proc_path_note"):
            proc_path = getattr(state, "screenshot_processed_save_dir", "").strip()
            is_valid, reason, clean = validate_directory_path(proc_path)
            if not proc_path:
                self.lbl_screenshot_proc_path_note.setText(tr("lbl_screenshot_default_path_active"))
                self.lbl_screenshot_proc_path_note.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_proc_clear"): self.btn_screenshot_proc_clear.setEnabled(False)
            elif is_valid:
                self.lbl_screenshot_proc_path_note.setText(tr("lbl_screenshot_custom_proc_active", path=clean))
                self.lbl_screenshot_proc_path_note.setStyleSheet(f"color: {C['green']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_proc_clear"): self.btn_screenshot_proc_clear.setEnabled(True)
            else:
                self.lbl_screenshot_proc_path_note.setText(tr("lbl_screenshot_path_invalid"))
                self.lbl_screenshot_proc_path_note.setStyleSheet(f"color: {C['red']}; font-size: 11px; margin-top: 2px;")
                if hasattr(self, "btn_screenshot_proc_clear"): self.btn_screenshot_proc_clear.setEnabled(True)

    def on_ocr_tier_change(self, val):
        tier = getattr(self, "ocr_tiers_map", {}).get(val, "medium")
        state.ocr_model_tier = tier
        state.ocr_engine = "rapidocr"
        from core.ocr_engine import _release_rapidocr_instance
        _release_rapidocr_instance()
        config.save_config()
        self._update_ocr_engine_desc()
        log_sys(f"[INFO] [Engine] Active OCR Model changed: PP-OCRv6 {tier.upper()}")
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"OCR Model: PP-OCRv6 {tier.upper()}"))

    def _on_rapid_fast_change(self):
        state.rapidocr_fast_mode = self.chk_rapid_fast.isChecked()
        config.save_config()

    def _on_smart_bg_filter_change(self):
        state.smart_bg_filter_enabled = self.chk_smart_bg_filter.isChecked()
        config.save_config()

    def _on_vertical_sign_filter_change(self):
        state.filter_vertical_signs = self.chk_vertical_sign_filter.isChecked()
        config.save_config()

    def _update_ocr_engine_desc(self):
        if not hasattr(self, "lbl_ocr_engine_desc"): return
        current_tier = getattr(state, "ocr_model_tier", "medium").lower()
        if current_tier == "tiny":
            self.lbl_ocr_engine_desc.setText("⚡ Fast / Ultra-Lightweight")
            self.lbl_ocr_engine_desc.setStyleSheet(f"color: {C['green']};")
        elif current_tier == "small":
            self.lbl_ocr_engine_desc.setText("⚖ Balanced / Standard (Recommended)")
            self.lbl_ocr_engine_desc.setStyleSheet(f"color: {C['cyan']};")
        else: # medium
            self.lbl_ocr_engine_desc.setText("🧠 Slow / Powerful")
            self.lbl_ocr_engine_desc.setStyleSheet(f"color: {C['yellow']};")

    def on_winocr_prep_mode_change(self, val):
        rev_map = {
            "None": "None",
            "Grayscale": "Grayscale",
            "Grayscale + Median Blur": "Gray_Median",
            "Grayscale + Autocontrast": "Gray_Autocontrast",
            "Grayscale + Bilateral Filter": "Gray_Bilateral"
        }
        mode = rev_map.get(val, "None")
        state.winocr_prep_mode = mode
        config.save_config()
        log_sys(f"[INFO] [Config] WinOCR PreP Mode changed: {val}")

    def on_target_word_cb(self):
        state.word_learning_enabled = self.target_word_cb.isChecked()
        state.in_game_word_translate = self.target_word_cb.isChecked()
        if hasattr(self, 'lunahook_target_word_cb'):
            self.lunahook_target_word_cb.blockSignals(True)
            self.lunahook_target_word_cb.setChecked(state.word_learning_enabled)
            self.lunahook_target_word_cb.blockSignals(False)
        config.save_config()
        self.update_status()

    def on_target_word_block_cb(self):
        state.target_word_block_keyboard = self.target_word_block_cb.isChecked()
        config.save_config()

    def populate_excluded_keys_ui(self):
        if not hasattr(self, "excluded_keys_layout") or self.excluded_keys_layout is None:
            return
        
        while self.excluded_keys_layout.count():
            child = self.excluded_keys_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                sub = child.layout()
                while sub.count():
                    sub_child = sub.takeAt(0)
                    if sub_child.widget():
                        sub_child.widget().deleteLater()

        self.ex_key_btns = {}
        ex_keys = getattr(state, "target_word_excluded_keys", ["w", "a", "s", "d"])
        
        if not ex_keys:
            self.lbl_no_ex_keys = QLabel(tr("lbl_no_excluded_keys"))
            self.lbl_no_ex_keys.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; font-style: italic; padding: 4px 0;")
            self.excluded_keys_layout.addWidget(self.lbl_no_ex_keys)
        else:
            grid_w = QWidget()
            gl = QGridLayout(grid_w)
            gl.setContentsMargins(0, 0, 0, 0)
            gl.setSpacing(6)
            
            cols = 2
            for idx, key in enumerate(ex_keys):
                row = idx // cols
                col = idx % cols
                
                chip_w = QWidget()
                chip_l = QHBoxLayout(chip_w)
                chip_l.setContentsMargins(0, 0, 0, 0)
                chip_l.setSpacing(4)
                
                btn = QPushButton(get_key_display_name(key))
                btn.setObjectName("ToggleBtn")
                btn.setFixedHeight(30)
                btn.setMinimumWidth(80)
                btn.setCursor(Qt.PointingHandCursor)
                btn.setToolTip(tr("tt_change_excluded_key"))
                btn.clicked.connect(lambda checked=False, i=idx: self.start_listen_excluded_key(i))
                chip_l.addWidget(btn, 1)
                
                x_btn = QPushButton("✕")
                x_btn.setObjectName("KeyClearBtn")
                x_btn.setFixedSize(26, 26)
                x_btn.setCursor(Qt.PointingHandCursor)
                x_btn.setToolTip(tr("tt_remove_excluded_key"))
                x_btn.setStyleSheet(f"background-color: {C['red']}; color: #ffffff; border-radius: 6px; font-weight: bold; font-size: 12px; border: none;")
                x_btn.clicked.connect(lambda checked=False, i=idx: self.remove_excluded_key(i))
                chip_l.addWidget(x_btn)
                
                gl.addWidget(chip_w, row, col)
                self.ex_key_btns[idx] = btn
                
            self.excluded_keys_layout.addWidget(grid_w)
            
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 4, 0, 0)
        action_row.setSpacing(8)
        
        self.btn_add_ex_key = QPushButton(tr("btn_add_excluded_key"))
        self.btn_add_ex_key.setFixedHeight(30)
        self.btn_add_ex_key.setCursor(Qt.PointingHandCursor)
        self.btn_add_ex_key.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['input_bg']};
                color: {C['accent']};
                border: 1px dashed {C['accent']};
                border-radius: 6px;
                padding: 4px 12px;
                font-weight: 600;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {C['accent']};
                color: {C['bg']};
                border-style: solid;
            }}
        """)
        self.btn_add_ex_key.clicked.connect(self.start_listen_add_excluded_key)
        action_row.addWidget(self.btn_add_ex_key)
        
        if ex_keys:
            self.btn_clear_all_ex = QPushButton(tr("btn_clear_all_excluded"))
            self.btn_clear_all_ex.setFixedHeight(30)
            self.btn_clear_all_ex.setCursor(Qt.PointingHandCursor)
            self.btn_clear_all_ex.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C['input_bg']};
                    color: {C['text_dim']};
                    border: 1px solid {C['border']};
                    border-radius: 6px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 500;
                }}
                QPushButton:hover {{
                    background-color: {C['red']};
                    color: #ffffff;
                    border-color: {C['red']};
                }}
            """)
            self.btn_clear_all_ex.clicked.connect(self.clear_all_excluded_keys)
            action_row.addWidget(self.btn_clear_all_ex)
            
        action_row.addStretch()
        self.excluded_keys_layout.addLayout(action_row)

    def start_listen_excluded_key(self, idx):
        if idx in getattr(self, "ex_key_btns", {}):
            self.ex_key_btns[idx].setText("...")
        def cb(k):
            if k:
                k_lower = k.lower().strip()
                ex_list = list(getattr(state, "target_word_excluded_keys", []))
                if idx < len(ex_list):
                    ex_list[idx] = k_lower
                    seen = set()
                    unique_list = []
                    for item in ex_list:
                        if item and item not in seen:
                            seen.add(item)
                            unique_list.append(item)
                    state.target_word_excluded_keys = unique_list
                    config.save_config()
            self.populate_excluded_keys_ui()
        self.listen_hook(cb)

    def start_listen_add_excluded_key(self):
        if hasattr(self, "btn_add_ex_key") and self.btn_add_ex_key:
            self.btn_add_ex_key.setText("...")
        def cb(k):
            if k:
                k_lower = k.lower().strip()
                ex_list = list(getattr(state, "target_word_excluded_keys", []))
                if k_lower not in ex_list:
                    ex_list.append(k_lower)
                    state.target_word_excluded_keys = ex_list
                    config.save_config()
            self.populate_excluded_keys_ui()
        self.listen_hook(cb)

    def remove_excluded_key(self, idx):
        ex_list = list(getattr(state, "target_word_excluded_keys", []))
        if 0 <= idx < len(ex_list):
            ex_list.pop(idx)
            state.target_word_excluded_keys = ex_list
            config.save_config()
            self.populate_excluded_keys_ui()

    def clear_all_excluded_keys(self):
        state.target_word_excluded_keys = []
        config.save_config()
        self.populate_excluded_keys_ui()

    def on_wl_interval_slider(self, val):
        state.word_learning_interval = round(val, 1)
        self.lbl_wl_interval.setText(f"{state.word_learning_interval:.1f} s")
        config.save_config()

    def on_word_delay_slider(self, val):
        state.word_overlay_delay = round(val, 1)
        self.lbl_word_delay.setText(f"{state.word_overlay_delay:.1f} s")
        config.save_config()

    def on_notif_duration_slider(self, val):
        state.notification_overlay_delay = round(val, 1)
        self.lbl_notif_duration.setText(f"{state.notification_overlay_delay:.1f} s")
        config.save_config()

