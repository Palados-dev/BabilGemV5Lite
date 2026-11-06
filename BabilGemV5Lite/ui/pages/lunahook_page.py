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
Tower of Babel - LunaHookPage
LunaHook / Textractor integration page providing game hooking, dual-engine streaming, regex tables, and live logs.
"""


class LunaHookPage(BasePage):
    """LunaHook / Textractor integration page providing game hooking, dual-engine streaming, regex tables, and live logs."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self.lunahook_log_entries = []
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(6)

        import theme
        C = theme.get_colors()

        self.lunahook_log_entries = []

        # =========================================================================
        # Top Header Area: Clean 2-Row Layout
        # =========================================================================
        top_bar = QWidget()
        top_l = QVBoxLayout(top_bar)
        top_l.setContentsMargins(0, 0, 0, 0)
        top_l.setSpacing(6)

        # Row 1: Page Title on left, Status Badge and Install Button on right
        row1 = QWidget()
        row1_l = QHBoxLayout(row1)
        row1_l.setContentsMargins(0, 0, 0, 0)
        row1_l.setSpacing(8)

        self.textractor_title_lbl = QLabel(tr("lunahook_title"))
        self.textractor_title_lbl.setObjectName("PageTitle")
        self.textractor_title_lbl.setToolTip(tr("lunahook_subtitle"))
        row1_l.addWidget(self.textractor_title_lbl)

        row1_l.addStretch()

        self.textractor_status_badge = QLabel("")
        self.textractor_status_badge.setStyleSheet(f"""
            padding: 3px 8px;
            border-radius: 6px;
            font-weight: bold;
            font-size: 11px;
            background-color: {C.get('input_bg', '#1e293b')};
            border: 1px solid {C.get('border', '#334155')};
            color: {C.get('text_dim', '#94a3b8')};
        """)
        row1_l.addWidget(self.textractor_status_badge)

        self.textractor_install_btn = QPushButton("⚡ " + tr("lunahook_btn_install"))
        self.textractor_install_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 10px; font-weight: bold; border-radius: 6px; font-size: 11px;")
        self.textractor_install_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_install_btn.clicked.connect(self.on_textractor_install_clicked)
        row1_l.addWidget(self.textractor_install_btn)
        top_l.addWidget(row1)

        # Row 2: Dedicated Hook Mode & VRAM Management Banner
        mode_strip = QWidget()
        self.lunahook_mode_strip = mode_strip
        mode_strip_l = QHBoxLayout(mode_strip)
        mode_strip_l.setContentsMargins(10, 5, 10, 5)
        mode_strip_l.setSpacing(10)
        mode_strip.setStyleSheet(f"""
            background-color: {C.get('card_bg', '#181b24')};
            border: 1px solid {C.get('border', '#2a2e3d')};
            border-radius: 6px;
        """)

        self.textractor_mode_cb = QCheckBox(tr("lunahook_toggle_mode"))
        self.textractor_mode_cb.setToolTip(tr("lunahook_toggle_mode_desc"))
        self.textractor_mode_cb.setChecked(getattr(state, "lunahook_mode", getattr(state, "textractor_mode", False)))
        self.textractor_mode_cb.toggled.connect(self.on_textractor_mode_toggled)
        self.textractor_mode_cb.setStyleSheet("font-weight: bold; font-size: 11px;")
        mode_strip_l.addWidget(self.textractor_mode_cb)

        self.textractor_mode_info = QLabel("⚡ " + tr("lunahook_vram_notice"))
        self.textractor_mode_info.setStyleSheet(f"color: {C.get('text_dim', '#94a3b8')}; font-size: 10px;")
        mode_strip_l.addWidget(self.textractor_mode_info)
        mode_strip_l.addStretch()

        top_l.addWidget(mode_strip)
        layout.addWidget(top_bar)

        # Scroll Area: vertical scrolling
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("background: transparent;")

        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(8)

        # =========================================================================
        # Card 1: Target Game Process & Hook Codes / Text Streams 
        # =========================================================================
        self.card_lunahook_proc_hooks = self._card(scroll_content, tr("lunahook_card_proc_hooks"))
        self.card_lunahook_proc_hooks.body_layout.setContentsMargins(14, 12, 14, 12)
        self.card_lunahook_proc_hooks.body_layout.setSpacing(10)
        self.card_textractor_proc = self.card_lunahook_proc_hooks
        self.card_textractor_hooks = self.card_lunahook_proc_hooks

        # Sub-section A: Game Selection & Process Connection
        proc_box = QWidget()
        self.lunahook_proc_box = proc_box
        proc_box_l = QVBoxLayout(proc_box)
        proc_box_l.setContentsMargins(10, 8, 10, 8)
        proc_box_l.setSpacing(8)
        proc_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        proc_top_row = QHBoxLayout()
        proc_top_row.setSpacing(8)

        self.lunahook_drop_zone = LunaGameDropZone()
        self.lunahook_drop_zone.fileDropped.connect(self.on_lunahook_file_dropped)
        self.lunahook_drop_zone.clicked.connect(self.on_lunahook_browse_clicked)
        self.lunahook_drop_zone.cleared.connect(self.on_lunahook_game_cleared)
        proc_top_row.addWidget(self.lunahook_drop_zone, 1)

        side_btn_box = QHBoxLayout()
        side_btn_box.setSpacing(6)

        self.lunahook_browse_btn = QPushButton("📁 " + tr("lunahook_btn_browse_exe"))
        self.lunahook_browse_btn.setStyleSheet("padding: 5px 12px; min-height: 28px; font-size: 11.5px;")
        self.lunahook_browse_btn.setCursor(Qt.PointingHandCursor)
        self.lunahook_browse_btn.clicked.connect(self.on_lunahook_browse_clicked)
        side_btn_box.addWidget(self.lunahook_browse_btn)

        self.lunahook_launch_btn = QPushButton("▶️ " + tr("lunahook_btn_launch_game"))
        self.lunahook_launch_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 5px 12px; font-weight: bold; border-radius: 6px; min-height: 28px; font-size: 11.5px;")
        self.lunahook_launch_btn.setCursor(Qt.PointingHandCursor)
        self.lunahook_launch_btn.clicked.connect(self.on_lunahook_launch_clicked)
        side_btn_box.addWidget(self.lunahook_launch_btn)

        proc_top_row.addLayout(side_btn_box)
        proc_box_l.addLayout(proc_top_row)

        proc_row2 = QHBoxLayout()
        proc_row2.setSpacing(6)

        self.textractor_proc_combo = QComboBox()
        self.textractor_proc_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.textractor_proc_combo.setStyleSheet("min-height: 30px; font-size: 12px;")
        self.textractor_proc_combo.currentIndexChanged.connect(self.on_textractor_proc_changed)
        proc_row2.addWidget(self.textractor_proc_combo, 1)

        self.textractor_refresh_proc_btn = QPushButton("⟳")
        self.textractor_refresh_proc_btn.setToolTip(tr("lunahook_refresh_proc"))
        self.textractor_refresh_proc_btn.setStyleSheet("padding: 2px 8px; min-height: 30px; min-width: 30px; font-size: 13px; font-weight: bold;")
        self.textractor_refresh_proc_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_refresh_proc_btn.clicked.connect(self.populate_textractor_processes)
        proc_row2.addWidget(self.textractor_refresh_proc_btn)

        self.textractor_attach_btn = QPushButton("🔗 " + tr("lunahook_attach"))
        self.textractor_attach_btn.setStyleSheet(f"background-color: {C.get('green', '#34d399')}; color: black; padding: 4px 14px; font-weight: bold; border-radius: 6px; min-height: 30px; font-size: 12px;")
        self.textractor_attach_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_attach_btn.clicked.connect(self.on_textractor_attach_clicked)
        proc_row2.addWidget(self.textractor_attach_btn)

        self.textractor_detach_btn = QPushButton("🔌")
        self.textractor_detach_btn.setToolTip(tr("lunahook_detach"))
        self.textractor_detach_btn.setStyleSheet("padding: 2px 8px; border-radius: 6px; min-height: 30px; min-width: 30px; font-size: 12px;")
        self.textractor_detach_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_detach_btn.clicked.connect(self.on_textractor_detach_clicked)
        proc_row2.addWidget(self.textractor_detach_btn)

        self.textractor_arch_badge = QLabel("⚡ x64")
        self.textractor_arch_badge.setStyleSheet(f"""
            padding: 3px 8px;
            border-radius: 5px;
            font-size: 11px;
            font-weight: bold;
            background-color: {C.get('card', '#1e293b')};
            border: 1px solid {C.get('border', '#334155')};
            color: {C.get('cyan', '#38bdf8')};
        """)
        proc_row2.addWidget(self.textractor_arch_badge)

        self.textractor_auto_reconn_cb = QCheckBox(tr("lunahook_cb_auto_reconnect"))
        self.textractor_auto_reconn_cb.setChecked(getattr(state, "lunahook_auto_reconnect", getattr(state, "textractor_auto_reconnect", True)))
        self.textractor_auto_reconn_cb.toggled.connect(self.on_textractor_auto_reconn_toggled)
        self.textractor_auto_reconn_cb.setStyleSheet("font-size: 11.5px; margin-left: 6px;")
        proc_row2.addWidget(self.textractor_auto_reconn_cb)

        proc_box_l.addLayout(proc_row2)
        self.card_lunahook_proc_hooks.body_layout.addWidget(proc_box)

        # Sub-section B: Hook Codes & Stream Selection
        hooks_box = QWidget()
        self.lunahook_hooks_box = hooks_box
        hooks_box_l = QVBoxLayout(hooks_box)
        hooks_box_l.setContentsMargins(10, 8, 10, 8)
        hooks_box_l.setSpacing(8)
        hooks_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        hk_row1 = QHBoxLayout()
        hk_row1.setSpacing(8)

        self.textractor_stream_lbl = QLabel(tr("lunahook_active_stream"))
        self.textractor_stream_lbl.setStyleSheet("font-weight: bold; font-size: 11.5px; min-width: 100px;")
        hk_row1.addWidget(self.textractor_stream_lbl)

        self.textractor_stream_combo = QComboBox()
        self.textractor_stream_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.textractor_stream_combo.setStyleSheet("min-height: 28px; font-size: 11.5px;")
        self.textractor_stream_combo.addItem(tr("lunahook_all_streams"), "all")
        self.textractor_stream_combo.currentIndexChanged.connect(self.on_textractor_stream_changed)
        hk_row1.addWidget(self.textractor_stream_combo, 1)

        self.textractor_saved_hooks_combo = QComboBox()
        self.textractor_saved_hooks_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.textractor_saved_hooks_combo.setStyleSheet("min-height: 28px; font-size: 11.5px;")
        hk_row1.addWidget(self.textractor_saved_hooks_combo, 1)

        self.textractor_del_hook_btn = QPushButton("🗑")
        self.textractor_del_hook_btn.setToolTip(tr("lunahook_delete_hook"))
        self.textractor_del_hook_btn.setStyleSheet("padding: 2px 8px; min-height: 28px; min-width: 28px;")
        self.textractor_del_hook_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_del_hook_btn.clicked.connect(self.on_textractor_del_hook_clicked)
        hk_row1.addWidget(self.textractor_del_hook_btn)

        hooks_box_l.addLayout(hk_row1)

        hk_row2 = QHBoxLayout()
        hk_row2.setSpacing(8)

        self.textractor_hook_input = QLineEdit()
        self.textractor_hook_input.setPlaceholderText(tr("lunahook_hook_placeholder"))
        self.textractor_hook_input.setStyleSheet("min-height: 28px; padding: 3px 8px; font-size: 11.5px;")
        hk_row2.addWidget(self.textractor_hook_input, 1)

        self.textractor_send_hook_btn = QPushButton("🚀 " + tr("lunahook_send_hook"))
        self.textractor_send_hook_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 12px; font-weight: bold; border-radius: 6px; min-height: 28px; font-size: 11.5px;")
        self.textractor_send_hook_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_send_hook_btn.clicked.connect(self.on_textractor_send_hook_clicked)
        hk_row2.addWidget(self.textractor_send_hook_btn)

        hooks_box_l.addLayout(hk_row2)

        # Sub-section C: Flush Delay / Timeout Controls
        hk_row3 = QHBoxLayout()
        hk_row3.setSpacing(8)

        self.lunahook_delay_lbl = QLabel(tr("lunahook_flush_delay"))
        self.lunahook_delay_lbl.setStyleSheet("font-weight: bold; font-size: 11.5px;")
        hk_row3.addWidget(self.lunahook_delay_lbl)

        self.lunahook_delay_spin = QSpinBox()
        self.lunahook_delay_spin.setRange(50, 3000)
        self.lunahook_delay_spin.setSingleStep(50)
        self.lunahook_delay_spin.setSuffix(" ms")
        self.lunahook_delay_spin.setValue(getattr(state, "lunahook_flush_delay", 250))
        self.lunahook_delay_spin.setStyleSheet(f"min-height: 26px; min-width: 90px; padding: 2px 6px; font-size: 11.5px; font-weight: bold; color: {C.get('cyan', '#38bdf8')};")
        self.lunahook_delay_spin.setToolTip(tr("lunahook_flush_delay_tt"))
        self.lunahook_delay_spin.valueChanged.connect(self.on_lunahook_delay_changed)
        hk_row3.addWidget(self.lunahook_delay_spin)

        preset_btn_style = f"background-color: {C.get('card', '#1e1b4b')}; border: 1px solid {C.get('border', '#334155')}; color: {C.get('text', '#c7d2fe')}; border-radius: 5px; padding: 2px 8px; font-size: 11px; min-height: 24px;"

        self.lunahook_delay_p200 = QPushButton(f"200ms ({tr('lunahook_preset_fast')})")
        self.lunahook_delay_p200.setStyleSheet(preset_btn_style)
        self.lunahook_delay_p200.setCursor(Qt.PointingHandCursor)
        self.lunahook_delay_p200.clicked.connect(lambda: self.lunahook_delay_spin.setValue(200))
        hk_row3.addWidget(self.lunahook_delay_p200)

        self.lunahook_delay_p300 = QPushButton(f"300ms ({tr('lunahook_preset_rec')})")
        self.lunahook_delay_p300.setStyleSheet(preset_btn_style)
        self.lunahook_delay_p300.setCursor(Qt.PointingHandCursor)
        self.lunahook_delay_p300.clicked.connect(lambda: self.lunahook_delay_spin.setValue(300))
        hk_row3.addWidget(self.lunahook_delay_p300)

        self.lunahook_delay_p500 = QPushButton(f"500ms ({tr('lunahook_preset_safe')})")
        self.lunahook_delay_p500.setStyleSheet(preset_btn_style)
        self.lunahook_delay_p500.setCursor(Qt.PointingHandCursor)
        self.lunahook_delay_p500.clicked.connect(lambda: self.lunahook_delay_spin.setValue(500))
        hk_row3.addWidget(self.lunahook_delay_p500)

        self.lunahook_delay_hint = QLabel(tr("lunahook_delay_hint"))
        self.lunahook_delay_hint.setStyleSheet(f"font-size: 10.5px; color: {C.get('text_dim', '#94a3b8')};")
        hk_row3.addWidget(self.lunahook_delay_hint)

        hk_row3.addStretch()
        hooks_box_l.addLayout(hk_row3)
        self.card_lunahook_proc_hooks.body_layout.addWidget(hooks_box)

        scroll_layout.addWidget(self.card_lunahook_proc_hooks)

        # =========================================================================
        # Card 2: Render & Output Mode (Subtitle Box vs In-game Inpaint)
        # =========================================================================
        self.card_lunahook_render = self._card(scroll_content, tr("lunahook_card_render_inpaint"))
        self.card_lunahook_render.body_layout.setContentsMargins(14, 12, 14, 12)
        self.card_lunahook_render.body_layout.setSpacing(10)

        # Mode Selection Strip
        render_modes_box = QWidget()
        self.lunahook_render_modes_box = render_modes_box
        render_modes_l = QHBoxLayout(render_modes_box)
        render_modes_l.setContentsMargins(10, 8, 10, 8)
        render_modes_l.setSpacing(16)
        render_modes_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        self.lunahook_render_btn_group = QButtonGroup(self)
        self.lunahook_mode_box_rb = QRadioButton(tr("lunahook_mode_box"))
        self.lunahook_mode_box_rb.setToolTip(tr("lunahook_mode_box_desc"))
        self.lunahook_mode_box_rb.setStyleSheet("font-size: 12px; font-weight: bold;")

        self.lunahook_mode_inpaint_rb = QRadioButton(tr("lunahook_mode_inpaint"))
        self.lunahook_mode_inpaint_rb.setToolTip(tr("lunahook_mode_inpaint_desc"))
        self.lunahook_mode_inpaint_rb.setStyleSheet("font-size: 12px; font-weight: bold;")

        self.lunahook_render_btn_group.addButton(self.lunahook_mode_box_rb, 0)
        self.lunahook_render_btn_group.addButton(self.lunahook_mode_inpaint_rb, 1)

        is_inpaint_init = (getattr(state, "lunahook_render_mode", "box") == "inpaint")
        if is_inpaint_init:
            self.lunahook_mode_inpaint_rb.setChecked(True)
        else:
            self.lunahook_mode_box_rb.setChecked(True)

        self.lunahook_mode_box_rb.toggled.connect(self.on_lunahook_render_mode_changed)
        self.lunahook_mode_inpaint_rb.toggled.connect(self.on_lunahook_render_mode_changed)

        render_modes_l.addWidget(self.lunahook_mode_box_rb)
        render_modes_l.addWidget(self.lunahook_mode_inpaint_rb)
        render_modes_l.addStretch()
        self.card_lunahook_render.body_layout.addWidget(render_modes_box)

        # Dynamic Box Mode Panel
        self.lunahook_box_panel = QWidget()
        box_panel_l = QHBoxLayout(self.lunahook_box_panel)
        box_panel_l.setContentsMargins(10, 8, 10, 8)
        box_panel_l.setSpacing(12)
        self.lunahook_box_panel.setStyleSheet(f"background-color: {C.get('card', '#131824')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        self.textractor_send_box_cb = QCheckBox(tr("lunahook_cb_send_to_box"))
        self.textractor_send_box_cb.setChecked(getattr(state, "lunahook_send_to_box", getattr(state, "textractor_send_to_box", True)))
        self.textractor_send_box_cb.toggled.connect(self.on_textractor_box_toggled)
        self.textractor_send_box_cb.setStyleSheet("font-size: 11.5px;")
        box_panel_l.addWidget(self.textractor_send_box_cb)

        self.lunahook_auto_hide_cb = QCheckBox(tr("lunahook_auto_hide"))
        self.lunahook_auto_hide_cb.setChecked(getattr(state, "lunahook_auto_hide_on_text", False))
        self.lunahook_auto_hide_cb.setToolTip(tr("lunahook_auto_hide_tip"))
        self.lunahook_auto_hide_cb.toggled.connect(self.on_lunahook_auto_hide_toggled)
        self.lunahook_auto_hide_cb.setStyleSheet("font-size: 11.5px;")
        box_panel_l.addWidget(self.lunahook_auto_hide_cb)

        box_panel_l.addStretch()

        self.textractor_edit_box_btn = QPushButton(tr("lunahook_btn_edit_box"))
        self.textractor_edit_box_btn.setStyleSheet(f"background-color: {C.get('card_hover', '#1e293b')}; border: 1px solid {C.get('border', '#334155')}; padding: 4px 14px; font-size: 11.5px; font-weight: bold; border-radius: 6px; min-height: 28px;")
        self.textractor_edit_box_btn.setCursor(Qt.PointingHandCursor)
        self.textractor_edit_box_btn.clicked.connect(self.on_textractor_edit_box_clicked)
        box_panel_l.addWidget(self.textractor_edit_box_btn)

        self.card_lunahook_render.body_layout.addWidget(self.lunahook_box_panel)

        # Dynamic Inpaint Mode Panel
        self.lunahook_inpaint_panel = QWidget()
        inpaint_panel_l = QHBoxLayout(self.lunahook_inpaint_panel)
        inpaint_panel_l.setContentsMargins(10, 8, 10, 8)
        inpaint_panel_l.setSpacing(14)
        self.lunahook_inpaint_panel.setStyleSheet(f"background-color: {C.get('card', '#131824')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        self.lunahook_inpaint_model_title_lbl = QLabel(tr("lunahook_inpaint_model_title"))
        self.lunahook_inpaint_model_title_lbl.setStyleSheet("font-size: 11.5px; font-weight: bold;")
        inpaint_panel_l.addWidget(self.lunahook_inpaint_model_title_lbl)

        self.inpaint_engine_group = QButtonGroup(self)
        self.inpaint_engine_cv2_rb = QRadioButton(tr("lunahook_inpaint_fast_clean"))
        self.inpaint_engine_cv2_rb.setToolTip(tr("lunahook_inpaint_fast_clean_desc"))
        self.inpaint_engine_cv2_rb.setStyleSheet("font-size: 11.5px;")

        self.inpaint_engine_aot_rb = QRadioButton(tr("lunahook_inpaint_deep_ai"))
        self.inpaint_engine_aot_rb.setToolTip(tr("lunahook_inpaint_deep_ai_desc"))
        self.inpaint_engine_aot_rb.setStyleSheet("font-size: 11.5px;")

        self.inpaint_engine_group.addButton(self.inpaint_engine_cv2_rb, 0)
        self.inpaint_engine_group.addButton(self.inpaint_engine_aot_rb, 1)

        curr_inp_eng = getattr(state, "inpaint_engine", "manga_aot")
        if curr_inp_eng == "cv2":
            self.inpaint_engine_cv2_rb.setChecked(True)
        else:
            self.inpaint_engine_aot_rb.setChecked(True)

        self.inpaint_engine_cv2_rb.toggled.connect(self.on_lunahook_inpaint_engine_changed)
        self.inpaint_engine_aot_rb.toggled.connect(self.on_lunahook_inpaint_engine_changed)

        inpaint_panel_l.addWidget(self.inpaint_engine_cv2_rb)
        inpaint_panel_l.addWidget(self.inpaint_engine_aot_rb)
        inpaint_panel_l.addStretch()

        self.lunahook_select_region_btn = QPushButton(tr("lunahook_btn_select_region"))
        self.lunahook_select_region_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 14px; font-size: 11.5px; font-weight: bold; border-radius: 6px; min-height: 28px;")
        self.lunahook_select_region_btn.setCursor(Qt.PointingHandCursor)
        self.lunahook_select_region_btn.clicked.connect(self.on_lunahook_select_region_clicked)
        inpaint_panel_l.addWidget(self.lunahook_select_region_btn)

        self.card_lunahook_render.body_layout.addWidget(self.lunahook_inpaint_panel)

        if is_inpaint_init:
            self.lunahook_box_panel.hide()
            self.lunahook_inpaint_panel.show()
            self.textractor_edit_box_btn.hide()
            self.lunahook_select_region_btn.show()
        else:
            self.lunahook_box_panel.show()
            self.lunahook_inpaint_panel.hide()
            self.textractor_edit_box_btn.show()
            self.lunahook_select_region_btn.hide()

        scroll_layout.addWidget(self.card_lunahook_render)

        # =========================================================================
        # Dual translation pipeline
        # =========================================================================
        self.card_lunahook_dual = self._card(scroll_content, tr("lunahook_dual_title"))
        self.card_lunahook_dual.body_layout.setContentsMargins(14, 12, 14, 12)
        self.card_lunahook_dual.body_layout.setSpacing(10)

        dual_top_row = QHBoxLayout()
        dual_top_row.setSpacing(14)

        self.lunahook_dual_enable_cb = QCheckBox(tr("lunahook_dual_enable"))
        self.lunahook_dual_enable_cb.setChecked(getattr(state, "lunahook_dual_translate_enabled", False))
        self.lunahook_dual_enable_cb.toggled.connect(self.on_lunahook_dual_enable_toggled)
        self.lunahook_dual_enable_cb.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C.get('accent', '#7c5cfc')};")
        dual_top_row.addWidget(self.lunahook_dual_enable_cb)

        dual_top_row.addWidget(QLabel("|"))

        self.lunahook_dual_btn_group = QButtonGroup(self)
        self.lunahook_dual_mode_manual_rb = QRadioButton(tr("lunahook_dual_mode_manual"))
        self.lunahook_dual_mode_auto_rb = QRadioButton(tr("lunahook_dual_mode_auto"))
        self.lunahook_dual_btn_group.addButton(self.lunahook_dual_mode_manual_rb, 0)
        self.lunahook_dual_btn_group.addButton(self.lunahook_dual_mode_auto_rb, 1)

        curr_dual_mode = getattr(state, "lunahook_dual_mode", "manual")
        if curr_dual_mode == "auto":
            self.lunahook_dual_mode_auto_rb.setChecked(True)
        else:
            self.lunahook_dual_mode_manual_rb.setChecked(True)

        self.lunahook_dual_mode_manual_rb.toggled.connect(self.on_lunahook_dual_mode_changed)
        self.lunahook_dual_mode_auto_rb.toggled.connect(self.on_lunahook_dual_mode_changed)
        self.lunahook_dual_mode_manual_rb.setStyleSheet("font-size: 11.5px;")
        self.lunahook_dual_mode_auto_rb.setStyleSheet("font-size: 11.5px;")

        dual_top_row.addWidget(self.lunahook_dual_mode_manual_rb)
        dual_top_row.addWidget(self.lunahook_dual_mode_auto_rb)

        dual_top_row.addWidget(QLabel("|"))

        self.lunahook_target_word_cb = QCheckBox(tr("lunahook_target_word"))
        self.lunahook_target_word_cb.setToolTip(tr("lunahook_target_word_tt"))
        self.lunahook_target_word_cb.setEnabled(True)
        self.lunahook_target_word_cb.setChecked(getattr(state, "word_learning_enabled", False))
        self.lunahook_target_word_cb.toggled.connect(self.on_lunahook_target_word_toggled)
        self.lunahook_target_word_cb.setStyleSheet(f"font-size: 11.5px; font-weight: 500; color: {C.get('cyan', '#38bdf8')};")
        dual_top_row.addWidget(self.lunahook_target_word_cb)

        dual_top_row.addStretch()

        self.card_lunahook_dual.body_layout.addLayout(dual_top_row)

        # Dual Pipeline Step Nodes - Subtle, theme-compliant borders (No eye-searing neon)
        pipeline_steps_row = QHBoxLayout()
        pipeline_steps_row.setSpacing(12)

        # Stage 1 Box
        s1_box = QWidget()
        self.lunahook_s1_box = s1_box
        s1_box_l = QVBoxLayout(s1_box)
        s1_box_l.setContentsMargins(12, 10, 12, 10)
        s1_box_l.setSpacing(8)
        s1_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        s1_hdr = QHBoxLayout()
        self.lunahook_s1_title_lbl = QLabel(tr("lunahook_stage1_title"))
        self.lunahook_s1_title_lbl.setStyleSheet(f"font-size: 11px; font-weight: bold; padding: 2px 8px; border-radius: 4px; background-color: {C.get('card', '#151a26')}; color: {C.get('text', '#f1f5f9')}; border: 1px solid {C.get('border', '#222d42')};")
        s1_hdr.addWidget(self.lunahook_s1_title_lbl)
        s1_hdr.addStretch()
        self.lunahook_s1_sub_lbl = QLabel(tr("lunahook_stage1_sub"))
        self.lunahook_s1_sub_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        s1_hdr.addWidget(self.lunahook_s1_sub_lbl)
        s1_box_l.addLayout(s1_hdr)

        s1_langs_row = QHBoxLayout()
        s1_langs_row.setSpacing(6)
        self.lunahook_s1_langs_lbl = QLabel(tr("lunahook_lbl_langs"))
        self.lunahook_s1_langs_lbl.setStyleSheet("font-size: 11px; min-width: 44px; font-weight: bold;")
        s1_langs_row.addWidget(self.lunahook_s1_langs_lbl)

        self.lunahook_s1_src_combo = QComboBox()
        self.lunahook_s1_tgt_combo = QComboBox()
        self.lunahook_s1_src_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        self.lunahook_s1_tgt_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        s1_langs_row.addWidget(self.lunahook_s1_src_combo, 1)
        s1_arrow = QLabel("➔")
        self.lunahook_s1_arrow = s1_arrow
        s1_arrow.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {C.get('text_dim', '#94a3b8')};")
        s1_langs_row.addWidget(s1_arrow)
        s1_langs_row.addWidget(self.lunahook_s1_tgt_combo, 1)
        s1_box_l.addLayout(s1_langs_row)

        s1_eng_row = QHBoxLayout()
        s1_eng_row.setSpacing(6)
        self.lunahook_s1_eng_lbl = QLabel(tr("lunahook_lbl_engine"))
        self.lunahook_s1_eng_lbl.setStyleSheet("font-size: 11px; min-width: 44px; font-weight: bold;")
        s1_eng_row.addWidget(self.lunahook_s1_eng_lbl)

        self.lunahook_s1_engine_combo = QComboBox()
        self.lunahook_s1_engine_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        s1_eng_row.addWidget(self.lunahook_s1_engine_combo, 1)
        s1_box_l.addLayout(s1_eng_row)

        pipeline_steps_row.addWidget(s1_box, 1)

        mid_arrow = QLabel("➔")
        self.lunahook_mid_arrow = mid_arrow
        mid_arrow.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {C.get('text_dim', '#94a3b8')};")
        pipeline_steps_row.addWidget(mid_arrow)

        # Stage 2 Box
        s2_box = QWidget()
        self.lunahook_s2_box = s2_box
        s2_box_l = QVBoxLayout(s2_box)
        s2_box_l.setContentsMargins(12, 10, 12, 10)
        s2_box_l.setSpacing(8)
        s2_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        s2_hdr = QHBoxLayout()
        self.lunahook_s2_title_lbl = QLabel(tr("lunahook_stage2_title"))
        self.lunahook_s2_title_lbl.setStyleSheet(f"font-size: 11px; font-weight: bold; padding: 2px 8px; border-radius: 4px; background-color: {C.get('card', '#151a26')}; color: {C.get('text', '#f1f5f9')}; border: 1px solid {C.get('border', '#222d42')};")
        s2_hdr.addWidget(self.lunahook_s2_title_lbl)
        s2_hdr.addStretch()
        self.lunahook_s2_sub_lbl = QLabel(tr("lunahook_stage2_sub"))
        self.lunahook_s2_sub_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        s2_hdr.addWidget(self.lunahook_s2_sub_lbl)
        s2_box_l.addLayout(s2_hdr)

        s2_langs_row = QHBoxLayout()
        s2_langs_row.setSpacing(6)
        self.lunahook_s2_langs_lbl = QLabel(tr("lunahook_lbl_langs"))
        self.lunahook_s2_langs_lbl.setStyleSheet("font-size: 11px; min-width: 44px; font-weight: bold;")
        s2_langs_row.addWidget(self.lunahook_s2_langs_lbl)

        self.lunahook_s2_src_combo = QComboBox()
        self.lunahook_s2_tgt_combo = QComboBox()
        self.lunahook_s2_src_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        self.lunahook_s2_tgt_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        s2_langs_row.addWidget(self.lunahook_s2_src_combo, 1)
        s2_arrow = QLabel("➔")
        self.lunahook_s2_arrow = s2_arrow
        s2_arrow.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {C.get('text_dim', '#94a3b8')};")
        s2_langs_row.addWidget(s2_arrow)
        s2_langs_row.addWidget(self.lunahook_s2_tgt_combo, 1)
        s2_box_l.addLayout(s2_langs_row)

        s2_eng_row = QHBoxLayout()
        s2_eng_row.setSpacing(6)
        self.lunahook_s2_eng_lbl = QLabel(tr("lunahook_lbl_engine"))
        self.lunahook_s2_eng_lbl.setStyleSheet("font-size: 11px; min-width: 44px; font-weight: bold;")
        s2_eng_row.addWidget(self.lunahook_s2_eng_lbl)

        self.lunahook_s2_engine_combo = QComboBox()
        self.lunahook_s2_engine_combo.setStyleSheet("font-size: 11px; min-height: 26px;")
        s2_eng_row.addWidget(self.lunahook_s2_engine_combo, 1)
        s2_box_l.addLayout(s2_eng_row)

        pipeline_steps_row.addWidget(s2_box, 1)
        self.card_lunahook_dual.body_layout.addLayout(pipeline_steps_row)

        # Dual Bottom Strip (Shortcut & Hint)
        dual_bottom_row = QHBoxLayout()
        dual_bottom_row.setSpacing(8)

        self.lunahook_dual_shortcut_lbl = QLabel(tr("lunahook_dual_shortcut_lbl"))
        self.lunahook_dual_shortcut_lbl.setStyleSheet("font-size: 11.5px; font-weight: bold;")
        dual_bottom_row.addWidget(self.lunahook_dual_shortcut_lbl)

        self.lunahook_dual_shortcut_btn = QPushButton("")
        self.lunahook_dual_shortcut_btn.setStyleSheet(f"background-color: {C.get('card', '#1e1b4b')}; border: 1px solid {C.get('border_light', '#6366f1')}; color: {C.get('text', '#c7d2fe')}; font-weight: bold; padding: 4px 12px; border-radius: 6px; font-size: 11.5px; min-height: 26px;")
        self.lunahook_dual_shortcut_btn.setCursor(Qt.PointingHandCursor)
        self.lunahook_dual_shortcut_btn.clicked.connect(self.on_lunahook_dual_shortcut_clicked)
        dual_bottom_row.addWidget(self.lunahook_dual_shortcut_btn)

        self.lunahook_dual_shortcut_hint = QLabel(tr("lunahook_dual_shortcut_hint"))
        self.lunahook_dual_shortcut_hint.setStyleSheet(f"font-size: 10.5px; color: {C.get('text_muted', '#64748b')};")
        dual_bottom_row.addWidget(self.lunahook_dual_shortcut_hint)

        dual_bottom_row.addStretch()

        self.lunahook_dual_hint_lbl = QLabel("")
        self.lunahook_dual_hint_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        dual_bottom_row.addWidget(self.lunahook_dual_hint_lbl)

        self.card_lunahook_dual.body_layout.addLayout(dual_bottom_row)
        scroll_layout.addWidget(self.card_lunahook_dual)

        # Populate Dual settings combos
        self.populate_lunahook_dual_settings()

        # =========================================================================
        # Regex and character filter
        # =========================================================================
        self.card_lunahook_regex = self._card(scroll_content, tr("lunahook_regex_title"))
        self.card_lunahook_regex.body_layout.setContentsMargins(14, 12, 14, 12)
        self.card_lunahook_regex.body_layout.setSpacing(10)

        regex_top_row = QHBoxLayout()
        regex_top_row.setSpacing(10)

        self.lunahook_regex_enable_cb = QCheckBox(tr("lunahook_regex_enable"))
        self.lunahook_regex_enable_cb.setChecked(getattr(state, "lunahook_regex_enabled", True))
        self.lunahook_regex_enable_cb.toggled.connect(self.on_lunahook_regex_master_toggled)
        self.lunahook_regex_enable_cb.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {C.get('cyan', '#38bdf8')};")
        regex_top_row.addWidget(self.lunahook_regex_enable_cb)

        self.lunahook_regex_desc_lbl = QLabel(tr("lunahook_regex_desc"))
        self.lunahook_regex_desc_lbl.setStyleSheet(f"font-size: 11px; color: {C.get('text_dim', '#94a3b8')};")
        regex_top_row.addWidget(self.lunahook_regex_desc_lbl)
        regex_top_row.addStretch()

        self.card_lunahook_regex.body_layout.addLayout(regex_top_row)

        regex_main_row = QHBoxLayout()
        regex_main_row.setSpacing(10)

        # Table
        self.lunahook_regex_table = QTableWidget()
        self.lunahook_regex_table.setColumnCount(5)
        self.lunahook_regex_table.setHorizontalHeaderLabels([
            tr("lunahook_col_active"),
            tr("lunahook_col_pattern"),
            tr("lunahook_col_replace"),
            tr("lunahook_col_is_regex"),
            tr("lunahook_col_delete")
        ])
        self.lunahook_regex_table.horizontalHeader().setStretchLastSection(False)
        self.lunahook_regex_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.lunahook_regex_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.lunahook_regex_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.lunahook_regex_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.lunahook_regex_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.lunahook_regex_table.verticalHeader().setVisible(False)
        self.lunahook_regex_table.setSelectionMode(QAbstractItemView.NoSelection)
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
        self.lunahook_regex_table.setMinimumHeight(180)
        regex_main_row.addWidget(self.lunahook_regex_table, 1)

        # Quick Add Box
        quick_add_box = QWidget()
        self.lunahook_quick_add_box = quick_add_box
        quick_add_l = QVBoxLayout(quick_add_box)
        quick_add_l.setContentsMargins(10, 8, 10, 8)
        quick_add_l.setSpacing(6)
        quick_add_box.setFixedWidth(290)
        quick_add_box.setStyleSheet(f"background-color: {C.get('input_bg', '#0c0f17')}; border: 1px solid {C.get('border', '#1e293b')}; border-radius: 8px;")

        self.lunahook_regex_quick_title = QLabel(tr("lunahook_regex_quick_add"))
        self.lunahook_regex_quick_title.setStyleSheet("font-size: 11px; font-weight: bold;")
        quick_add_l.addWidget(self.lunahook_regex_quick_title)

        self.lunahook_regex_input_pat = QLineEdit()
        self.lunahook_regex_input_pat.setPlaceholderText(tr("lunahook_regex_ph_pattern"))
        self.lunahook_regex_input_pat.setStyleSheet("font-size: 11px; padding: 4px 8px; min-height: 26px;")
        quick_add_l.addWidget(self.lunahook_regex_input_pat)

        self.lunahook_regex_input_rep = QLineEdit()
        self.lunahook_regex_input_rep.setPlaceholderText(tr("lunahook_regex_ph_replace"))
        self.lunahook_regex_input_rep.setStyleSheet("font-size: 11px; padding: 4px 8px; min-height: 26px;")
        quick_add_l.addWidget(self.lunahook_regex_input_rep)

        add_btn_row = QHBoxLayout()
        self.lunahook_regex_cb_is_regex = QCheckBox(tr("lunahook_regex_cb_is_regex"))
        self.lunahook_regex_cb_is_regex.setStyleSheet("font-size: 11px;")
        add_btn_row.addWidget(self.lunahook_regex_cb_is_regex)
        add_btn_row.addStretch()

        self.lunahook_regex_btn_add = QPushButton(tr("lunahook_regex_btn_add"))
        self.lunahook_regex_btn_add.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 12px; font-weight: bold; border-radius: 6px; font-size: 11px; min-height: 26px;")
        self.lunahook_regex_btn_add.setCursor(Qt.PointingHandCursor)
        self.lunahook_regex_btn_add.clicked.connect(self.on_lunahook_regex_add_clicked)
        add_btn_row.addWidget(self.lunahook_regex_btn_add)
        quick_add_l.addLayout(add_btn_row)

        regex_main_row.addWidget(quick_add_box)
        self.card_lunahook_regex.body_layout.addLayout(regex_main_row)
        scroll_layout.addWidget(self.card_lunahook_regex)

        self.populate_lunahook_regex_table()

        # =========================================================================
        # Row 4: Expanded Live Dialogue & Translation Stream Card
        # =========================================================================
        self.card_lunahook_live = self._card(scroll_content, tr("lunahook_log_title"))
        self.card_lunahook_live.body_layout.setContentsMargins(10, 8, 10, 8)
        self.card_lunahook_live.body_layout.setSpacing(6)

        live_toolbar = QHBoxLayout()
        live_toolbar.setSpacing(6)

        self.lunahook_log_count_badge = QLabel(tr("lunahook_log_count", count=0))
        self.lunahook_log_count_badge.setStyleSheet(f"padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold; background-color: {C.get('input_bg', '#1e293b')}; color: {C.get('text_dim', '#94a3b8')};")
        live_toolbar.addWidget(self.lunahook_log_count_badge)

        self.lunahook_log_search = QLineEdit()
        self.lunahook_log_search.setPlaceholderText(tr("lunahook_log_search_ph"))
        self.lunahook_log_search.setStyleSheet(f"background-color: {C.get('input_bg', '#0a0d14')}; border: 1px solid {C.get('border', '#2d3a4f')}; border-radius: 5px; padding: 3px 8px; font-size: 10.5px; min-width: 190px;")
        self.lunahook_log_search.textChanged.connect(self._filter_lunahook_logs)
        live_toolbar.addWidget(self.lunahook_log_search)

        live_toolbar.addStretch()

        self.lunahook_btn_copy_latest = QPushButton(tr("lunahook_btn_copy_latest"))
        self.lunahook_btn_copy_latest.setStyleSheet("padding: 2px 7px; font-size: 10px; min-height: 22px;")
        self.lunahook_btn_copy_latest.setCursor(Qt.PointingHandCursor)
        self.lunahook_btn_copy_latest.clicked.connect(self.on_lunahook_copy_latest)
        live_toolbar.addWidget(self.lunahook_btn_copy_latest)

        self.lunahook_btn_copy_all = QPushButton(tr("lunahook_btn_copy_all"))
        self.lunahook_btn_copy_all.setStyleSheet("padding: 2px 7px; font-size: 10px; min-height: 22px;")
        self.lunahook_btn_copy_all.setCursor(Qt.PointingHandCursor)
        self.lunahook_btn_copy_all.clicked.connect(self.on_lunahook_copy_all)
        live_toolbar.addWidget(self.lunahook_btn_copy_all)

        self.lunahook_btn_clear_log = QPushButton(tr("lunahook_btn_clear_log"))
        self.lunahook_btn_clear_log.setStyleSheet("padding: 2px 7px; font-size: 10px; min-height: 22px;")
        self.lunahook_btn_clear_log.setCursor(Qt.PointingHandCursor)
        self.lunahook_btn_clear_log.clicked.connect(self.on_lunahook_clear_log)
        live_toolbar.addWidget(self.lunahook_btn_clear_log)

        self.lunahook_cb_autoscroll = QCheckBox(tr("lunahook_cb_autoscroll"))
        self.lunahook_cb_autoscroll.setChecked(True)
        self.lunahook_cb_autoscroll.setStyleSheet("font-size: 10px;")
        live_toolbar.addWidget(self.lunahook_cb_autoscroll)

        self.card_lunahook_live.body_layout.addLayout(live_toolbar)

        self.lunahook_log_display = QTextEdit()
        self.lunahook_log_display.setReadOnly(True)
        self.lunahook_log_display.setMinimumHeight(170)
        self.lunahook_log_display.setStyleSheet(f"""
            QTextEdit {{
                background-color: {C.get('input_bg', '#090b10')};
                border: 1px solid {C.get('border', '#1a2233')};
                border-radius: 6px;
                padding: 6px;
                font-family: 'Segoe UI', Consolas;
                font-size: 11px;
            }}
        """)
        self.card_lunahook_live.body_layout.addWidget(self.lunahook_log_display)
        scroll_layout.addWidget(self.card_lunahook_live)

        # Backward compatibility alias references
        self.textractor_orig_display = self.lunahook_log_display
        self.textractor_trans_display = self.lunahook_log_display
        self.card_textractor_live = self.card_lunahook_live

        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        # Register callbacks to LunaHook service
        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        ls.register_thread_callback(self._on_service_thread_discovered)
        ls.register_text_callback(self._on_service_text_received)
        ls.register_status_callback(self._on_service_status_changed)

        # Restore previously selected game if remembered
        saved_exe = getattr(state, "lunahook_selected_exe", getattr(state, "textractor_selected_exe", ""))
        if saved_exe and os.path.isfile(saved_exe):
            saved_arch = getattr(state, "lunahook_target_arch", "x64")
            self.lunahook_drop_zone.set_game(saved_exe, saved_arch)

        # Initial populations
        self._update_textractor_install_status()
        self.populate_textractor_processes()
        self.refresh_lunahook_shortcut_btn()

    def _build_lunahook(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for LunaHookPage."""
        # 10. LunaHook Page
        if hasattr(self, "textractor_title_lbl"): self.textractor_title_lbl.setText(tr("lunahook_title"))
        if hasattr(self, "textractor_title_lbl"): self.textractor_title_lbl.setToolTip(tr("lunahook_subtitle"))
        if hasattr(self, "textractor_sub_lbl"): self.textractor_sub_lbl.setText(tr("lunahook_subtitle"))
        if hasattr(self, "textractor_mode_cb"):
            self.textractor_mode_cb.setText(tr("lunahook_toggle_mode"))
            self.textractor_mode_cb.setToolTip(tr("lunahook_toggle_mode_desc"))
        if hasattr(self, "textractor_mode_info"):
            self.textractor_mode_info.setText("⚡ " + tr("lunahook_vram_notice"))
        if hasattr(self, "card_lunahook_proc_hooks") and self.card_lunahook_proc_hooks.hdr_label:
            self.card_lunahook_proc_hooks.hdr_label.setText(tr("lunahook_card_proc_hooks"))
        if hasattr(self, "card_textractor_proc") and self.card_textractor_proc.hdr_label:
            self.card_textractor_proc.hdr_label.setText(tr("lunahook_card_proc_hooks"))
        if hasattr(self, "lunahook_drop_zone"): self.lunahook_drop_zone.update_texts()
        if hasattr(self, "lunahook_browse_btn"): self.lunahook_browse_btn.setText("📁 " + tr("lunahook_btn_browse_exe"))
        if hasattr(self, "lunahook_launch_btn"): self.lunahook_launch_btn.setText("▶️ " + tr("lunahook_btn_launch_game"))
        if hasattr(self, "textractor_refresh_proc_btn"): self.textractor_refresh_proc_btn.setToolTip(tr("lunahook_refresh_proc"))
        if hasattr(self, "textractor_attach_btn"): self.textractor_attach_btn.setText("🔗 " + tr("lunahook_attach"))
        if hasattr(self, "textractor_detach_btn"): self.textractor_detach_btn.setToolTip(tr("lunahook_detach"))
        if hasattr(self, "textractor_hook_input"): self.textractor_hook_input.setPlaceholderText(tr("lunahook_hook_placeholder"))
        if hasattr(self, "textractor_send_hook_btn"): self.textractor_send_hook_btn.setText("🚀 " + tr("lunahook_send_hook"))
        if hasattr(self, "textractor_stream_lbl"): self.textractor_stream_lbl.setText(tr("lunahook_active_stream"))
        if hasattr(self, "textractor_del_hook_btn"): self.textractor_del_hook_btn.setToolTip(tr("lunahook_delete_hook"))
        if hasattr(self, "textractor_auto_reconn_cb"): self.textractor_auto_reconn_cb.setText(tr("lunahook_cb_auto_reconnect"))
        if hasattr(self, "lunahook_delay_lbl"): self.lunahook_delay_lbl.setText(tr("lunahook_flush_delay"))
        if hasattr(self, "lunahook_delay_spin"): self.lunahook_delay_spin.setToolTip(tr("lunahook_flush_delay_tt"))
        if hasattr(self, "lunahook_delay_hint"): self.lunahook_delay_hint.setText(tr("lunahook_delay_hint"))
        if hasattr(self, "lunahook_delay_p200"): self.lunahook_delay_p200.setText(f"200ms ({tr('lunahook_preset_fast')})")
        if hasattr(self, "lunahook_delay_p300"): self.lunahook_delay_p300.setText(f"300ms ({tr('lunahook_preset_rec')})")
        if hasattr(self, "lunahook_delay_p500"): self.lunahook_delay_p500.setText(f"500ms ({tr('lunahook_preset_safe')})")
        
        # Render & Inpaint Card
        if hasattr(self, "card_lunahook_render") and self.card_lunahook_render.hdr_label:
            self.card_lunahook_render.hdr_label.setText(tr("lunahook_card_render_inpaint"))
        if hasattr(self, "lunahook_mode_box_rb"):
            self.lunahook_mode_box_rb.setText(tr("lunahook_mode_box"))
            self.lunahook_mode_box_rb.setToolTip(tr("lunahook_mode_box_desc"))
        if hasattr(self, "lunahook_mode_inpaint_rb"):
            self.lunahook_mode_inpaint_rb.setText(tr("lunahook_mode_inpaint"))
            self.lunahook_mode_inpaint_rb.setToolTip(tr("lunahook_mode_inpaint_desc"))
        if hasattr(self, "textractor_send_box_cb"): self.textractor_send_box_cb.setText(tr("lunahook_cb_send_to_box"))
        if hasattr(self, "lunahook_auto_hide_cb"):
            self.lunahook_auto_hide_cb.setText(tr("lunahook_auto_hide"))
            self.lunahook_auto_hide_cb.setToolTip(tr("lunahook_auto_hide_tip"))
        if hasattr(self, "textractor_edit_box_btn"): self.textractor_edit_box_btn.setText(tr("lunahook_btn_edit_box"))
        if hasattr(self, "inpaint_engine_cv2_rb"):
            self.inpaint_engine_cv2_rb.setText(tr("lunahook_inpaint_fast_clean"))
            self.inpaint_engine_cv2_rb.setToolTip(tr("lunahook_inpaint_fast_clean_desc"))
        if hasattr(self, "lunahook_inpaint_model_title_lbl"):
            self.lunahook_inpaint_model_title_lbl.setText(tr("lunahook_inpaint_model_title"))
        if hasattr(self, "inpaint_engine_aot_rb"):
            self.inpaint_engine_aot_rb.setText(tr("lunahook_inpaint_deep_ai"))
            self.inpaint_engine_aot_rb.setToolTip(tr("lunahook_inpaint_deep_ai_desc"))
        if hasattr(self, "lunahook_select_region_btn"): self.lunahook_select_region_btn.setText(tr("lunahook_btn_select_region"))

        # Dual Translation Card
        if hasattr(self, "card_lunahook_dual") and self.card_lunahook_dual.hdr_label:
            self.card_lunahook_dual.hdr_label.setText(tr("lunahook_dual_title"))
        if hasattr(self, "lunahook_dual_enable_cb"):
            self.lunahook_dual_enable_cb.setText(tr("lunahook_dual_enable"))
        if hasattr(self, "lunahook_dual_mode_manual_rb"):
            self.lunahook_dual_mode_manual_rb.setText(tr("lunahook_dual_mode_manual"))
        if hasattr(self, "lunahook_dual_mode_auto_rb"):
            self.lunahook_dual_mode_auto_rb.setText(tr("lunahook_dual_mode_auto"))
        if hasattr(self, "lunahook_s1_title_lbl"):
            self.lunahook_s1_title_lbl.setText(tr("lunahook_stage1_title"))
        if hasattr(self, "lunahook_s1_sub_lbl"):
            self.lunahook_s1_sub_lbl.setText(tr("lunahook_stage1_sub"))
        if hasattr(self, "lunahook_s2_title_lbl"):
            self.lunahook_s2_title_lbl.setText(tr("lunahook_stage2_title"))
        if hasattr(self, "lunahook_s2_sub_lbl"):
            self.lunahook_s2_sub_lbl.setText(tr("lunahook_stage2_sub"))
        if hasattr(self, "lunahook_s1_langs_lbl"):
            self.lunahook_s1_langs_lbl.setText(tr("lunahook_lbl_langs"))
        if hasattr(self, "lunahook_s2_langs_lbl"):
            self.lunahook_s2_langs_lbl.setText(tr("lunahook_lbl_langs"))
        if hasattr(self, "lunahook_s1_eng_lbl"):
            self.lunahook_s1_eng_lbl.setText(tr("lunahook_lbl_engine"))
        if hasattr(self, "lunahook_s2_eng_lbl"):
            self.lunahook_s2_eng_lbl.setText(tr("lunahook_lbl_engine"))
        if hasattr(self, "lunahook_target_word_cb"):
            self.lunahook_target_word_cb.setText(tr("lunahook_target_word"))
            self.lunahook_target_word_cb.setToolTip(tr("lunahook_target_word_tt"))
        if hasattr(self, "lunahook_dual_shortcut_lbl"):
            self.lunahook_dual_shortcut_lbl.setText(tr("lunahook_dual_shortcut_lbl"))
        if hasattr(self, "lunahook_dual_shortcut_hint"):
            self.lunahook_dual_shortcut_hint.setText(tr("lunahook_dual_shortcut_hint"))
        if hasattr(self, "refresh_lunahook_shortcut_btn"):
            self.refresh_lunahook_shortcut_btn()
        if hasattr(self, "lunahook_s1_src_combo") and hasattr(self, "populate_lunahook_dual_settings"):
            self.populate_lunahook_dual_settings()

        # Regex Card
        if hasattr(self, "card_lunahook_regex") and self.card_lunahook_regex.hdr_label:
            self.card_lunahook_regex.hdr_label.setText(tr("lunahook_regex_title"))
        if hasattr(self, "lunahook_regex_enable_cb"):
            self.lunahook_regex_enable_cb.setText(tr("lunahook_regex_enable"))
        if hasattr(self, "lunahook_regex_desc_lbl"):
            self.lunahook_regex_desc_lbl.setText(tr("lunahook_regex_desc"))
        if hasattr(self, "lunahook_regex_quick_title"):
            self.lunahook_regex_quick_title.setText(tr("lunahook_regex_quick_add"))
        if hasattr(self, "lunahook_regex_input_pat"):
            self.lunahook_regex_input_pat.setPlaceholderText(tr("lunahook_regex_ph_pattern"))
        if hasattr(self, "lunahook_regex_input_rep"):
            self.lunahook_regex_input_rep.setPlaceholderText(tr("lunahook_regex_ph_replace"))
        if hasattr(self, "lunahook_regex_cb_is_regex"):
            self.lunahook_regex_cb_is_regex.setText(tr("lunahook_regex_cb_is_regex"))
        if hasattr(self, "lunahook_regex_btn_add"):
            self.lunahook_regex_btn_add.setText(tr("lunahook_regex_btn_add"))
        if hasattr(self, "lunahook_regex_table"):
            self.lunahook_regex_table.setHorizontalHeaderLabels([
                tr("lunahook_col_active"),
                tr("lunahook_col_pattern"),
                tr("lunahook_col_replace"),
                tr("lunahook_col_is_regex"),
                tr("lunahook_col_delete")
            ])

        # Live Card
        if hasattr(self, "card_lunahook_live") and self.card_lunahook_live.hdr_label:
            self.card_lunahook_live.hdr_label.setText(tr("lunahook_log_title"))
        if hasattr(self, "lunahook_btn_copy_latest"):
            self.lunahook_btn_copy_latest.setText(tr("lunahook_btn_copy_latest"))
        if hasattr(self, "lunahook_btn_copy_all"):
            self.lunahook_btn_copy_all.setText(tr("lunahook_btn_copy_all"))
        if hasattr(self, "lunahook_btn_clear_log"):
            self.lunahook_btn_clear_log.setText(tr("lunahook_btn_clear_log"))
        if hasattr(self, "lunahook_cb_autoscroll"):
            self.lunahook_cb_autoscroll.setText(tr("lunahook_cb_autoscroll"))
        if hasattr(self, "textractor_clear_btn"): self.textractor_clear_btn.setText("✕ " + tr("btn_clear"))
        if hasattr(self, "textractor_install_btn"): self.textractor_install_btn.setText("⚡ " + tr("lunahook_btn_install"))
        if hasattr(self, "_update_textractor_install_status"): self._update_textractor_install_status()

    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to LunaHookPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        # --- 3. LunaHook / Textractor Page Components ---
        if hasattr(self, "_update_textractor_install_status"):
            self._update_textractor_install_status()
        if hasattr(self, "textractor_install_btn") and self.textractor_install_btn:
            self.textractor_install_btn.setStyleSheet(f"background-color: {C.get('accent', '#7c5cfc')}; color: white; padding: 4px 10px; font-weight: bold; border-radius: 6px; font-size: 11px;")
        if hasattr(self, "lunahook_mode_strip") and self.lunahook_mode_strip:
            self.lunahook_mode_strip.setStyleSheet(f"""
                background-color: {C.get('input_bg', '#0c0f17')};
                border: 1px solid {C.get('border', '#1e293b')};
                border-radius: 6px;
            """)
        if hasattr(self, "textractor_mode_info") and self.textractor_mode_info:
            self.textractor_mode_info.setStyleSheet(f"color: {C.get('text_dim', '#94a3b8')}; font-size: 10px;")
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
        if hasattr(self, "lunahook_regex_table") and self.lunahook_regex_table:
            self.populate_lunahook_regex_table()

        # Live streams and logs
        if hasattr(self, "lunahook_log_count_badge") and self.lunahook_log_count_badge:
            self.lunahook_log_count_badge.setStyleSheet(f"padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold; background-color: {C.get('input_bg', '#1e293b')}; color: {C.get('text_dim', '#94a3b8')};")
        if hasattr(self, "lunahook_log_search") and self.lunahook_log_search:
            self.lunahook_log_search.setStyleSheet(f"background-color: {C.get('input_bg', '#0a0d14')}; border: 1px solid {C.get('border', '#2d3a4f')}; border-radius: 5px; padding: 3px 8px; font-size: 10.5px; min-width: 190px;")
        if hasattr(self, "lunahook_log_display") and self.lunahook_log_display:
            self.lunahook_log_display.setStyleSheet(f"""
                QTextEdit {{
                    background-color: {C.get('input_bg', '#090b10')};
                    border: 1px solid {C.get('border', '#1a2233')};
                    border-radius: 6px;
                    padding: 6px;
                    font-family: 'Segoe UI', Consolas;
                    font-size: 11px;
                }}
            """)


    def _build_textractor(self):
        """Backward-compatibility alias for _build_lunahook."""
        return self._build_lunahook()

    def _update_textractor_install_status(self):
        if not hasattr(self, "textractor_install_btn") or not hasattr(self, "textractor_status_badge"):
            return
        import core.lunahook_service as ls
        import theme
        C = theme.get_colors()
        installed = ls.is_lunahook_installed()
        if not installed:
            self.textractor_status_badge.setText("⚠️ " + tr("lunahook_status_not_installed"))
            self.textractor_status_badge.setStyleSheet("padding: 3px 8px; border-radius: 6px; font-weight: bold; font-size: 11px; background-color: #451a1a; border: 1px solid #dc2626; color: #f87171;")
            self.textractor_install_btn.show()
        else:
            self.textractor_install_btn.hide()
            is_conn = getattr(state, "lunahook_connected", False) or getattr(state, "textractor_connected", False)
            if is_conn:
                sel_p = getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", ""))
                sel_pid = getattr(state, "lunahook_selected_pid", getattr(state, "textractor_selected_pid", 0))
                sel_arch = getattr(state, "lunahook_target_arch", getattr(state, "textractor_target_arch", "x64"))
                self.textractor_status_badge.setText("✓ " + tr("lunahook_status_connected", proc=sel_p, pid=sel_pid, arch=sel_arch))
                self.textractor_status_badge.setStyleSheet("padding: 3px 8px; border-radius: 6px; font-weight: bold; font-size: 11px; background-color: #064e3b; border: 1px solid #059669; color: #34d399;")
            else:
                self.textractor_status_badge.setText("● " + tr("lunahook_status_ready"))
                self.textractor_status_badge.setStyleSheet(f"padding: 3px 8px; border-radius: 6px; font-weight: bold; font-size: 11px; background-color: {C.get('input_bg', '#1e293b')}; border: 1px solid {C.get('border', '#334155')}; color: {C.get('text_dim', '#94a3b8')};")

    def on_textractor_mode_toggled(self, checked):
        state.lunahook_mode = checked
        state.textractor_mode = checked
        import config
        config.save_config()
        if checked:
            if getattr(state, "lunahook_render_mode", "box") != "inpaint":
                def _purge_worker():
                    import core.ocr_engine as ocr_eng
                    ocr_eng.release_ocr_and_inpaint_vram()
                    if getattr(state, "overlay_instance", None):
                        state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("lunahook_vram_cleared"), 3.0))
                    log_sys("[INFO] [LunaHook] Hook mode activated. OCR and Inpaint paused and purged from VRAM.")

                import threading
                threading.Thread(target=_purge_worker, daemon=True).start()
        else:
            log_sys("[INFO] [LunaHook] Hook mode deactivated. Normal OCR mode ready.")

    def on_textractor_install_clicked(self):
        import core.lunahook_service as ls
        self.textractor_install_btn.setEnabled(False)
        self.textractor_install_btn.setText(tr("lunahook_installing"))

        def _worker():
            def _prog(pct):
                state.ui_queue.put(lambda: self.textractor_install_btn.setText(f"{tr('lunahook_installing')} {pct}%"))
            ok, msg = ls.download_and_extract_lunahook(_prog)
            def _done():
                self.textractor_install_btn.setEnabled(True)
                if ok:
                    self.textractor_install_btn.setText("✓ " + tr("lunahook_install_success"))
                    self._update_textractor_install_status()
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(tr("lunahook_install_success"), 3.0)
                else:
                    self.textractor_install_btn.setText(tr("lunahook_btn_install"))
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(tr("lunahook_install_fail", err=msg), 3.0)
            state.ui_queue.put(_done)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def on_lunahook_browse_clicked(self):
        fn, _ = QFileDialog.getOpenFileName(
            self,
            tr("lunahook_drop_title"),
            "",
            "Game Executable (*.exe *.lnk);;All Files (*.*)"
        )
        if fn:
            self.on_lunahook_file_dropped(fn)

    def on_lunahook_game_cleared(self):
        state.lunahook_selected_exe = ""
        state.textractor_selected_exe = ""
        import config
        config.save_config()
        if getattr(state, "overlay_instance", None):
            state.overlay_instance.show_message(tr("lunahook_no_game_selected"), 2.0)

    def on_lunahook_file_dropped(self, file_path):
        import core.lunahook_service as ls
        real_path = ls.resolve_lnk(file_path) if file_path.lower().endswith('.lnk') else file_path
        if not os.path.isfile(real_path):
            return
        arch = ls.get_pe_architecture(real_path)
        pname = os.path.basename(real_path)
        state.lunahook_selected_exe = real_path
        state.textractor_selected_exe = real_path
        state.lunahook_selected_process = pname
        state.textractor_selected_process = pname
        state.lunahook_target_arch = arch
        state.textractor_target_arch = arch
        import config
        config.save_config()

        self.lunahook_drop_zone.set_game(real_path, arch)
        self.textractor_arch_badge.setText(f"⚡ {arch}")
        self._refresh_saved_hooks_combo(pname)
        self.populate_textractor_processes()

    def on_lunahook_launch_clicked(self):
        exe_path = getattr(state, "lunahook_selected_exe", getattr(state, "textractor_selected_exe", ""))
        if not exe_path or not os.path.isfile(exe_path):
            self.on_lunahook_browse_clicked()
            exe_path = getattr(state, "lunahook_selected_exe", "")
            if not exe_path or not os.path.isfile(exe_path):
                return

        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        self.lunahook_launch_btn.setEnabled(False)
        self.lunahook_launch_btn.setText("⏳ ...")

        def _worker():
            ok, msg = ls.launch_and_attach(exe_path)
            def _done():
                self.lunahook_launch_btn.setEnabled(True)
                self.lunahook_launch_btn.setText("▶️ " + tr("lunahook_btn_launch_game"))
                if ok:
                    if hasattr(self, "textractor_mode_cb"):
                        self.textractor_mode_cb.setChecked(True)
                    self.populate_textractor_processes()
                    self._update_textractor_install_status()
                    pid = getattr(state, "lunahook_selected_pid", "")
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(tr("lunahook_game_launched", pid=pid), 3.0)
                else:
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(f"Launch failed: {msg}", 3.5)
            state.ui_queue.put(_done)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def populate_textractor_processes(self):
        import core.lunahook_service as ls
        self.textractor_proc_combo.blockSignals(True)
        self.textractor_proc_combo.clear()
        procs = ls.list_game_processes()
        sel_idx = -1
        last_proc = getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", ""))
        dropped_exe = getattr(state, "lunahook_selected_exe", "")
        dropped_name = os.path.basename(dropped_exe).lower() if dropped_exe else ""

        for i, p in enumerate(procs):
            p_title = p['title']
            if len(p_title) > 22:
                p_title = p_title[:20] + ".."
            display = f"{p_title} ({p['name']} - PID: {p['pid']} - {p['arch']})"
            self.textractor_proc_combo.addItem(display, p)
            if dropped_name and p['name'].lower() == dropped_name:
                sel_idx = i
            elif last_proc and p['name'].lower() == last_proc.lower() and sel_idx == -1:
                sel_idx = i

        if sel_idx >= 0:
            self.textractor_proc_combo.setCurrentIndex(sel_idx)
        elif self.textractor_proc_combo.count() > 0:
            self.textractor_proc_combo.setCurrentIndex(0)
        else:
            self.textractor_proc_combo.addItem(tr("lunahook_no_game_selected"), None)

        self.textractor_proc_combo.blockSignals(False)
        self.on_textractor_proc_changed(self.textractor_proc_combo.currentIndex())

    def on_textractor_proc_changed(self, idx):
        p_data = self.textractor_proc_combo.itemData(idx)
        if not p_data:
            return
        arch = p_data.get("arch", "x64")
        pname = p_data.get("name", "")
        exe_path = p_data.get("path") or p_data.get("exe", "")
        self.textractor_arch_badge.setText(f"⚡ {arch}")
        state.lunahook_selected_process = pname
        state.textractor_selected_process = pname
        state.lunahook_target_arch = arch
        state.textractor_target_arch = arch

        if exe_path and os.path.isfile(exe_path) and not getattr(state, "lunahook_selected_exe", ""):
            state.lunahook_selected_exe = exe_path
            state.textractor_selected_exe = exe_path
            if hasattr(self, "lunahook_drop_zone"):
                self.lunahook_drop_zone.set_game(exe_path, arch)

        self._refresh_saved_hooks_combo(pname)

    def _refresh_saved_hooks_combo(self, pname):
        self.textractor_saved_hooks_combo.clear()
        saved_hooks = state.lunahook_saved_hooks.get(pname, state.textractor_saved_hooks.get(pname, []))
        for hk in saved_hooks:
            self.textractor_saved_hooks_combo.addItem(hk, hk)
        if self.textractor_saved_hooks_combo.count() == 0:
            self.textractor_saved_hooks_combo.addItem(tr("lunahook_no_hooks"), "")

    def on_textractor_attach_clicked(self):
        p_data = self.textractor_proc_combo.currentData()
        dropped_exe = getattr(state, "lunahook_selected_exe", "")
        if not p_data:
            if dropped_exe and os.path.isfile(dropped_exe):
                self.on_lunahook_launch_clicked()
            else:
                if getattr(state, "overlay_instance", None):
                    state.overlay_instance.show_message(tr("lunahook_select_proc_first"), 2.5)
            return

        pid = p_data.get("pid")
        pname = p_data.get("name")
        exe_path = p_data.get("path") or p_data.get("exe", "") or dropped_exe

        self.textractor_attach_btn.setEnabled(False)
        self.textractor_attach_btn.setText("⏳ ...")

        def _worker():
            from core.lunahook_service import LunaHookService
            ls = LunaHookService.get_instance()
            ok, msg = ls.attach_process(pid, pname, exe_path)
            def _done():
                self.textractor_attach_btn.setEnabled(True)
                self.textractor_attach_btn.setText("🔗 " + tr("lunahook_attach"))
                self._update_textractor_install_status()
                if ok:
                    if hasattr(self, "textractor_mode_cb"):
                        self.textractor_mode_cb.setChecked(True)
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(tr("lunahook_msg_attached", proc=pname), 3.0)
                else:
                    if getattr(state, "overlay_instance", None):
                        state.overlay_instance.show_message(f"Error: {msg}", 3.5)
            state.ui_queue.put(_done)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def on_textractor_detach_clicked(self):
        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        ls.detach_process()
        if hasattr(self, "textractor_mode_cb"):
            self.textractor_mode_cb.setChecked(False)
        self._update_textractor_install_status()
        if getattr(state, "overlay_instance", None):
            state.overlay_instance.show_message(tr("lunahook_msg_detached"), 2.0)

    def on_lunahook_delay_changed(self, val):
        state.lunahook_flush_delay = int(val)
        import config
        config.save_config()
        try:
            from core.lunahook_service import LunaHookService
            LunaHookService.get_instance().apply_settings(state.lunahook_flush_delay)
        except Exception as e:
            log_sys(f"[WARN] [LunaHook] Could not apply delay setting: {e}")

    def on_textractor_send_hook_clicked(self):
        code = self.textractor_hook_input.text().strip()
        if not code:
            return

        clean_upper = code.upper().replace("-", "")
        if any(clean_upper.startswith(p) for p in ["ULJM", "ULJS", "NPJH", "NPUH", "UCJM", "BLJM", "BCAS", "BLES", "BLUS"]):
            msg = tr("lunahook_err_game_id_not_hook", id=code)
            if getattr(state, "overlay_instance", None):
                state.overlay_instance.show_message(msg, 4.5)
            log_sys(f"[WARN] [LunaHook] {msg}")
            return

        if not code.startswith(("/", "{")):
            msg = tr("lunahook_err_invalid_hook_format")
            if getattr(state, "overlay_instance", None):
                state.overlay_instance.show_message(msg, 3.5)
            log_sys(f"[WARN] [LunaHook] {msg}")
            return

        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        ok, msg = ls.insert_hook_code(code, save=True)
        if ok:
            self.textractor_hook_input.clear()
            pname = getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", ""))
            self._refresh_saved_hooks_combo(pname)
            if getattr(state, "overlay_instance", None):
                state.overlay_instance.show_message(tr("lunahook_msg_hook_sent", code=code), 2.5)

    def on_textractor_del_hook_clicked(self):
        code = self.textractor_saved_hooks_combo.currentData()
        if not code:
            return
        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        ls.remove_saved_hook(code)
        pname = getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", ""))
        self._refresh_saved_hooks_combo(pname)
        if getattr(state, "overlay_instance", None):
            state.overlay_instance.show_message(tr("lunahook_msg_hook_deleted", code=code), 2.0)

    def on_textractor_stream_changed(self, idx):
        handle = self.textractor_stream_combo.itemData(idx) or "all"
        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        ls.active_handle = handle
        state.lunahook_active_hook = handle
        state.textractor_active_hook = handle

    def on_textractor_box_toggled(self, checked):
        state.lunahook_send_to_box = checked
        state.textractor_send_to_box = checked
        import config
        config.save_config()
        if not checked:
            from core.ocr_engine import _route_hide_overlay
            state.ui_queue.put(lambda: _route_hide_overlay())

    def on_textractor_auto_reconn_toggled(self, checked):
        state.lunahook_auto_reconnect = checked
        state.textractor_auto_reconnect = checked
        import config
        config.save_config()

    def on_lunahook_auto_hide_toggled(self, checked):
        state.lunahook_auto_hide_on_text = checked
        import config
        config.save_config()

    def on_lunahook_render_mode_changed(self):
        is_inpaint = self.lunahook_mode_inpaint_rb.isChecked()
        state.lunahook_render_mode = "inpaint" if is_inpaint else "box"
        import config
        config.save_config()

        if hasattr(self, "lunahook_box_panel") and hasattr(self, "lunahook_inpaint_panel"):
            if is_inpaint:
                self.lunahook_box_panel.hide()
                self.lunahook_inpaint_panel.show()
            else:
                self.lunahook_box_panel.show()
                self.lunahook_inpaint_panel.hide()

        if is_inpaint:
            if hasattr(self, "textractor_edit_box_btn"):
                self.textractor_edit_box_btn.hide()
            if hasattr(self, "lunahook_select_region_btn"):
                self.lunahook_select_region_btn.show()
            if getattr(state, "luna_out_instance", None):
                state.luna_out_instance.hide_overlay()
        else:
            if hasattr(self, "textractor_edit_box_btn"):
                self.textractor_edit_box_btn.show()
            if hasattr(self, "lunahook_select_region_btn"):
                self.lunahook_select_region_btn.hide()
            if getattr(state, "out_instance", None):
                state.out_instance.hide()

    def on_lunahook_inpaint_engine_changed(self):
        is_cv2 = hasattr(self, "inpaint_engine_cv2_rb") and self.inpaint_engine_cv2_rb.isChecked()
        state.inpaint_engine = "cv2" if is_cv2 else "manga_aot"
        import config
        config.save_config()

    def on_lunahook_select_region_clicked(self):
        new_region = select_region("LunaHook Inpaint")
        if new_region:
            state.lunahook_inpaint_region = new_region
            import config
            config.save_config()
            from core.ocr_engine import reset_ocr_translation_caches
            reset_ocr_translation_caches()
            if state.out_instance:
                state.ui_queue.put(lambda: state.out_instance.hide())
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message("Luna Inpaint Bölgesi Kaydedildi ✔"))
            log_sys(f"[INFO] [LunaHook] Dedicated Inpaint region saved: {new_region}")
        else:
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message("Luna Inpaint Bölge Seçimi İptal Edildi"))

    def on_textractor_edit_box_clicked(self):
        if getattr(state, "luna_out_instance", None):
            state.luna_out_instance.enable_edit_mode()
        elif getattr(state, "out_instance", None):
            state.out_instance.enable_edit_mode()

    def populate_lunahook_dual_settings(self):
        if not hasattr(self, "lunahook_s1_src_combo"):
            return
        langs = [
            ("ja", tr("lang_ja")),
            ("en", tr("lang_en")),
            ("tr", tr("lang_tr")),
            ("ko", tr("lang_ko")),
            ("zh-CN", tr("lang_zh_cn")),
            ("es", tr("lang_es")),
            ("fr", tr("lang_fr")),
            ("de", tr("lang_de")),
            ("ru", tr("lang_ru"))
        ]
        engines_map = self._get_trans_engines_map()

        all_combos = [
            self.lunahook_s1_src_combo, self.lunahook_s1_tgt_combo,
            self.lunahook_s2_src_combo, self.lunahook_s2_tgt_combo,
            self.lunahook_s1_engine_combo, self.lunahook_s2_engine_combo
        ]

        # Block all signals during population AND value setting to prevent race conditions & unwanted restarts
        for combo in all_combos:
            combo.blockSignals(True)

        try:
            for combo in [self.lunahook_s1_src_combo, self.lunahook_s1_tgt_combo, self.lunahook_s2_src_combo, self.lunahook_s2_tgt_combo]:
                combo.clear()
                for code, name in langs:
                    combo.addItem(name, code)

            for combo in (self.lunahook_s1_engine_combo, self.lunahook_s2_engine_combo):
                combo.clear()
                for disp_name, code in engines_map.items():
                    combo.addItem(disp_name, code)

            # Set saved values
            s1_s = getattr(state, "lunahook_stage1_src", "ja")
            s1_t = getattr(state, "lunahook_stage1_tgt", "en")
            s1_e = getattr(state, "lunahook_stage1_engine", "google_api")
            s2_s = getattr(state, "lunahook_stage2_src", "en")
            s2_t = getattr(state, "lunahook_stage2_tgt", "tr")
            s2_e = getattr(state, "lunahook_stage2_engine", "google_api")

            if s1_t == s2_t:
                s1_t = "en"
                s2_s = "en"
                state.lunahook_stage1_tgt = "en"
                state.lunahook_stage2_src = "en"
            else:
                s2_s = s1_t
                state.lunahook_stage2_src = s1_t

            if s1_e == "google2": s1_e = "google"
            elif s1_e == "translators": s1_e = "ts_google"
            if s2_e == "google2": s2_e = "google"
            elif s2_e == "translators": s2_e = "ts_google"

            # If dual translation is active, sync translation_engine and Settings combo safely
            if getattr(state, "lunahook_dual_translate_enabled", False):
                state.translation_engine = s1_e
                if hasattr(self, "trans_engine_combo") and hasattr(self, "trans_engines_map"):
                    match_key = next((k for k, v in self.trans_engines_map.items() if v == s1_e), None)
                    if match_key:
                        self.trans_engine_combo.blockSignals(True)
                        self.trans_engine_combo.setCurrentText(match_key)
                        self.trans_engine_combo.blockSignals(False)

            def _set_combo(combo, val):
                for i in range(combo.count()):
                    if combo.itemData(i) == val:
                        combo.setCurrentIndex(i)
                        return

            _set_combo(self.lunahook_s1_src_combo, s1_s)
            _set_combo(self.lunahook_s1_tgt_combo, s1_t)
            _set_combo(self.lunahook_s1_engine_combo, s1_e)
            _set_combo(self.lunahook_s2_src_combo, s2_s)
            _set_combo(self.lunahook_s2_tgt_combo, s2_t)
            _set_combo(self.lunahook_s2_engine_combo, s2_e)

            # Keep LunaHook Target Word checkbox enabled and synchronized with state
            if hasattr(self, "lunahook_target_word_cb"):
                self.lunahook_target_word_cb.setEnabled(True)
                self.lunahook_target_word_cb.blockSignals(True)
                self.lunahook_target_word_cb.setChecked(getattr(state, "word_learning_enabled", False))
                self.lunahook_target_word_cb.blockSignals(False)
        finally:
            for combo in all_combos:
                combo.blockSignals(False)

        if not getattr(self, "_lunahook_combos_connected", False):
            self.lunahook_s1_src_combo.currentIndexChanged.connect(self.on_lunahook_dual_s1_changed)
            self.lunahook_s1_tgt_combo.currentIndexChanged.connect(self.on_lunahook_dual_s1_changed)
            self.lunahook_s1_engine_combo.currentIndexChanged.connect(self.on_lunahook_dual_s1_changed)
            self.lunahook_s2_src_combo.currentIndexChanged.connect(self.on_lunahook_dual_s2_changed)
            self.lunahook_s2_tgt_combo.currentIndexChanged.connect(self.on_lunahook_dual_s2_changed)
            self.lunahook_s2_engine_combo.currentIndexChanged.connect(self.on_lunahook_dual_s2_changed)
            self._lunahook_combos_connected = True
        self.refresh_lunahook_shortcut_btn()

    def _check_and_start_dual_chrome(self):
        if not getattr(state, "lunahook_dual_translate_enabled", False):
            return
        import core.translation as trans_mod
        threading.Thread(target=trans_mod.start_google, daemon=True).start()

    def on_lunahook_dual_enable_toggled(self, checked):
        state.lunahook_dual_translate_enabled = checked
        import config
        config.save_config()
        self.refresh_lunahook_shortcut_btn()

        import core.translation as trans_mod
        if checked:
            self._check_and_start_dual_chrome()
        else:
            trans_mod.browser_service_s2.stop(force=True)
            threading.Thread(target=trans_mod.start_google, daemon=True).start()
        self.refresh_dashboard()

    def on_lunahook_target_word_toggled(self, checked):
        state.word_learning_enabled = checked
        state.in_game_word_translate = checked

        if checked:
            s1_txt = getattr(state, "last_lunahook_stage1_text", "") or getattr(state, "last_translated_text", "")
            if s1_txt:
                try:
                    from core.ocr_engine import _process_words_for_learning
                    _process_words_for_learning(s1_txt, force=True)
                except Exception:
                    pass

        app_inst = getattr(state, "app_instance", None) or getattr(self, "app", None)
        if app_inst and hasattr(app_inst, "target_word_cb"):
            app_inst.target_word_cb.blockSignals(True)
            app_inst.target_word_cb.setChecked(checked)
            app_inst.target_word_cb.blockSignals(False)
        elif hasattr(self, 'target_word_cb'):
            self.target_word_cb.blockSignals(True)
            self.target_word_cb.setChecked(checked)
            self.target_word_cb.blockSignals(False)
        import config
        config.save_config()
        self.update_status()

    def on_lunahook_dual_mode_changed(self):
        is_auto = self.lunahook_dual_mode_auto_rb.isChecked()
        state.lunahook_dual_mode = "auto" if is_auto else "manual"
        import config
        config.save_config()
        self.refresh_lunahook_shortcut_btn()

    def on_lunahook_dual_s1_changed(self, idx):
        s1_src = self.lunahook_s1_src_combo.currentData() or "ja"
        s1_tgt = self.lunahook_s1_tgt_combo.currentData() or "en"
        s1_eng = self.lunahook_s1_engine_combo.currentData() or "google_api"

        state.lunahook_stage1_src = s1_src
        state.lunahook_stage1_tgt = s1_tgt
        state.lunahook_stage1_engine = s1_eng

        # 1. Sync intermediate language: Stage 1 target is Stage 2 source
        if getattr(state, "lunahook_stage2_src", "") != s1_tgt:
            state.lunahook_stage2_src = s1_tgt
            if hasattr(self, "lunahook_s2_src_combo"):
                self.lunahook_s2_src_combo.blockSignals(True)
                for i in range(self.lunahook_s2_src_combo.count()):
                    if self.lunahook_s2_src_combo.itemData(i) == s1_tgt:
                        self.lunahook_s2_src_combo.setCurrentIndex(i)
                        break
                self.lunahook_s2_src_combo.blockSignals(False)

        # 2. Sync Settings Active Engine with LunaHook Stage 1 engine
        state.translation_engine = s1_eng
        if hasattr(self, "trans_engine_combo") and hasattr(self, "trans_engines_map"):
            match_key = next((k for k, v in self.trans_engines_map.items() if v == s1_eng), None)
            if match_key:
                self.trans_engine_combo.blockSignals(True)
                self.trans_engine_combo.setCurrentText(match_key)
                self.trans_engine_combo.blockSignals(False)
            self._update_trans_engine_desc()

        if s1_eng.startswith("local_"):
            fname = s1_eng[len("local_"):]
            state.local_active_model = fname
            if hasattr(self, "combo_local_models"):
                for i in range(self.combo_local_models.count()):
                    if self.combo_local_models.itemData(i) == fname:
                        self.combo_local_models.blockSignals(True)
                        self.combo_local_models.setCurrentIndex(i)
                        self.combo_local_models.blockSignals(False)
                        break
            threading.Thread(target=self._async_switch_local_model, args=(fname,), daemon=True).start()

        import config
        config.save_config()
        self._check_and_start_dual_chrome()
        self.refresh_dashboard()

    def on_lunahook_dual_s2_changed(self, idx):
        s2_src = self.lunahook_s2_src_combo.currentData() or "en"
        s2_tgt = self.lunahook_s2_tgt_combo.currentData() or "tr"
        s2_eng = self.lunahook_s2_engine_combo.currentData() or "google_api"

        state.lunahook_stage2_src = s2_src
        state.lunahook_stage2_tgt = s2_tgt
        state.lunahook_stage2_engine = s2_eng

        # 1. Sync intermediate language: Stage 2 source is Stage 1 target
        if getattr(state, "lunahook_stage1_tgt", "") != s2_src:
            state.lunahook_stage1_tgt = s2_src
            if hasattr(self, "lunahook_s1_tgt_combo"):
                self.lunahook_s1_tgt_combo.blockSignals(True)
                for i in range(self.lunahook_s1_tgt_combo.count()):
                    if self.lunahook_s1_tgt_combo.itemData(i) == s2_src:
                        self.lunahook_s1_tgt_combo.setCurrentIndex(i)
                        break
                self.lunahook_s1_tgt_combo.blockSignals(False)

        import config
        config.save_config()
        self._check_and_start_dual_chrome()
        self.refresh_dashboard()

    def on_lunahook_dual_shortcut_clicked(self):
        self.start_listen_global("lunahook_dual_translate")

    def refresh_lunahook_shortcut_btn(self):
        hk = (state.global_binds.get("lunahook_dual_translate") or "F9").upper()
        if hasattr(self, "lunahook_dual_shortcut_btn"):
            self.lunahook_dual_shortcut_btn.setText(tr("lunahook_dual_shortcut_btn", key=hk))
        if hasattr(self, "lunahook_dual_hint_lbl"):
            mode = getattr(state, "lunahook_dual_mode", "manual")
            if mode == "manual":
                self.lunahook_dual_hint_lbl.setText(tr("lunahook_dual_status_hint", key=hk))
            else:
                self.lunahook_dual_hint_lbl.setText(tr("lunahook_dual_mode_auto"))

    def populate_lunahook_regex_table(self):
        if not hasattr(self, "lunahook_regex_table") or self.lunahook_regex_table is None:
            return
        import theme
        C = theme.get_colors()
        rules = getattr(state, "lunahook_regex_filters", [])
        self.lunahook_regex_table.blockSignals(True)
        self.lunahook_regex_table.setRowCount(len(rules))

        for row_idx, r in enumerate(rules):
            pat = r.get("pattern", "")
            rep = r.get("replace", "")
            is_rgx = r.get("is_regex", False)
            en = r.get("enabled", True)

            # Col 0: Active Checkbox
            cb = QCheckBox()
            cb.setChecked(en)
            cb.setStyleSheet("margin-left: 8px;")
            cb.toggled.connect(lambda checked, idx=row_idx: self.on_lunahook_regex_toggle_clicked(idx, checked))
            self.lunahook_regex_table.setCellWidget(row_idx, 0, cb)

            # Col 1: Pattern
            item_pat = QTableWidgetItem(pat)
            item_pat.setForeground(QColor("#f43f5e"))
            self.lunahook_regex_table.setItem(row_idx, 1, item_pat)

            # Col 2: Replace
            item_rep = QTableWidgetItem(rep)
            item_rep.setForeground(QColor("#10b981"))
            self.lunahook_regex_table.setItem(row_idx, 2, item_rep)

            # Col 3: Is Regex
            type_lbl = QLabel(tr("lunahook_regex_type_regex") if is_rgx else tr("lunahook_regex_type_text"))
            type_lbl.setAlignment(Qt.AlignCenter)
            type_lbl.setStyleSheet(f"font-size: 10px; color: {'#38bdf8' if is_rgx else '#94a3b8'}; font-weight: {'bold' if is_rgx else 'normal'};")
            self.lunahook_regex_table.setCellWidget(row_idx, 3, type_lbl)

            # Col 4: Delete Button
            del_btn = QPushButton("✕")
            del_btn.setStyleSheet("background-color: #451a1a; border: 1px solid #dc2626; color: #f87171; border-radius: 4px; padding: 1px 6px; font-weight: bold; font-size: 10px;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(lambda _, idx=row_idx: self.on_lunahook_regex_del_clicked(idx))
            self.lunahook_regex_table.setCellWidget(row_idx, 4, del_btn)

            self.lunahook_regex_table.setRowHeight(row_idx, 24)

        self.lunahook_regex_table.blockSignals(False)

    def on_lunahook_regex_master_toggled(self, checked):
        state.lunahook_regex_enabled = checked
        import config
        config.save_config()

    def on_lunahook_regex_toggle_clicked(self, idx, checked):
        rules = getattr(state, "lunahook_regex_filters", [])
        if 0 <= idx < len(rules):
            rules[idx]["enabled"] = checked
            import config
            config.save_config()

    def on_lunahook_regex_add_clicked(self):
        pat = self.lunahook_regex_input_pat.text().strip()
        rep = self.lunahook_regex_input_rep.text()
        if not pat:
            return
        is_rgx = self.lunahook_regex_cb_is_regex.isChecked()
        rules = getattr(state, "lunahook_regex_filters", [])
        rules.append({
            "pattern": pat,
            "replace": rep,
            "is_regex": is_rgx,
            "enabled": True
        })
        state.lunahook_regex_filters = rules
        import config
        config.save_config()
        self.lunahook_regex_input_pat.clear()
        self.lunahook_regex_input_rep.clear()
        self.populate_lunahook_regex_table()
        if getattr(state, "overlay_instance", None):
            state.overlay_instance.show_message(tr("lunahook_regex_rule_added", pat=pat, rep=rep), 2.5)

    def on_lunahook_regex_del_clicked(self, idx):
        rules = getattr(state, "lunahook_regex_filters", [])
        if 0 <= idx < len(rules):
            rules.pop(idx)
            state.lunahook_regex_filters = rules
            import config
            config.save_config()
            self.populate_lunahook_regex_table()
            if getattr(state, "overlay_instance", None):
                state.overlay_instance.show_message(tr("lunahook_regex_rule_deleted"), 2.0)

    def on_lunahook_copy_latest(self):
        if not getattr(self, "lunahook_log_entries", []):
            return
        latest = self.lunahook_log_entries[-1]
        text_to_copy = latest.get("stage2") or latest.get("stage1") or latest.get("orig", "")
        if text_to_copy:
            QApplication.clipboard().setText(text_to_copy)
            if getattr(state, "overlay_instance", None):
                state.overlay_instance.show_message(tr("lunahook_log_copied"), 2.0)

    def on_lunahook_copy_all(self):
        entries = getattr(self, "lunahook_log_entries", [])
        if not entries:
            return
        lines = []
        for e in entries:
            ts = e.get("time", "")
            hook = e.get("hook", "")
            orig = e.get("orig", "")
            s1 = e.get("stage1", "")
            s2 = e.get("stage2", "")
            lines.append(f"[{ts}] [{hook}]")
            if orig: lines.append(f"  JA: {orig}")
            if s1: lines.append(f"  EN: {s1}")
            if s2: lines.append(f"  TR: {s2}")
            lines.append("")
        full_text = "\n".join(lines)
        QApplication.clipboard().setText(full_text)
        if getattr(state, "overlay_instance", None):
            state.overlay_instance.show_message(tr("lunahook_log_copied"), 2.0)

    def on_lunahook_clear_log(self):
        self.lunahook_log_entries.clear()
        self.lunahook_log_display.clear()
        self.lunahook_log_count_badge.setText(tr("lunahook_log_count", count=0))

    def _filter_lunahook_logs(self, query):
        q = (query or "").strip().lower()
        self.lunahook_log_display.clear()
        for e in self.lunahook_log_entries:
            if q:
                combined = f"{e.get('orig','')} {e.get('stage1','')} {e.get('stage2','')} {e.get('hook','')}".lower()
                if q not in combined:
                    continue
            self._render_log_entry_html(e)

    def _render_log_entry_html(self, entry):
        import html
        import theme
        C = theme.get_colors()

        ts = entry.get("time", "")
        hook = html.escape(entry.get("hook", "Hook"))
        orig = html.escape(entry.get("orig", ""))
        stage1 = html.escape(entry.get("stage1", "") or "")
        stage2 = html.escape(entry.get("stage2", "") or "")
        is_manual = entry.get("is_manual", False)

        border_col = C.get("border", "#1a2233")
        muted_col = C.get("text_dim", "#94a3b8")
        cyan_col = C.get("cyan", "#38bdf8")
        green_col = C.get("green", "#34d399")

        hk_name = (state.global_binds.get("lunahook_dual_translate") or "F9").upper()
        if is_manual:
            meta_badge = f'<span style="color:#34d399; font-weight:bold;">{tr("lunahook_log_manual_badge", lang="TR", key=hk_name)}</span>'
        else:
            meta_badge = f'<span style="color:{muted_col};">Hook: {hook}</span>'

        timing = entry.get("timing", {})
        s1_t = timing.get("s1_elapsed")
        s2_t = timing.get("s2_elapsed")
        tot_t = timing.get("total_elapsed")
        s1_engine = timing.get("s1_engine") or ""
        s2_engine = timing.get("s2_engine") or ""
        single_engine = timing.get("engine") or ""
        s1_tgt = (timing.get("s1_tgt") or getattr(state, "lunahook_stage1_tgt", "en")).upper()
        s2_tgt = (timing.get("s2_tgt") or getattr(state, "lunahook_stage2_tgt", "tr")).upper()
        s1_src = (timing.get("s1_src") or getattr(state, "lunahook_stage1_src", "ja")).upper()

        tot_badge = f'<span style="color:#38bdf8; font-size:10px; margin-left:6px; font-weight:600;">[{tot_t:.2f}s]</span>' if (tot_t is not None and tot_t > 0) else ''

        entry_html = f'<div style="margin-bottom: 7px; padding: 5px 8px; background-color: #10131d; border: 1px solid {border_col}; border-radius: 5px;">'
        entry_html += f'<div style="display:flex; justify-content:space-between; font-size:10px; color:{muted_col}; margin-bottom: 2px;">'
        entry_html += f'<span>[{ts}] {meta_badge}</span>{tot_badge}</div>'
        entry_html += f'<div style="color:{cyan_col}; font-size:11px; margin-bottom: 1px;">[{s1_src}] <b>{tr("lunahook_log_source")}</b> {orig}</div>'

        if stage1:
            s1_badge = f' <span style="color:#94a3b8; font-size:10px; font-weight:normal;">[{s1_t:.2f}s]</span>' if (s1_t is not None and s1_t > 0) else ''
            s1_eng_badge = f' <span style="color:#818cf8; font-size:10px; font-weight:600;">[{s1_engine}]</span>' if s1_engine else ''
            entry_html += f'<div style="color:#a5b4fc; font-size:11px; margin-bottom: 1px;">[{s1_tgt}] <b>{tr("lunahook_log_stage1", lang=s1_tgt)}</b>{s1_eng_badge} {stage1}{s1_badge}</div>'

        if stage2:
            s2_badge = f' <span style="color:#94a3b8; font-size:10px; font-weight:normal;">[{s2_t:.2f}s]</span>' if (s2_t is not None and s2_t > 0) else ''
            eff_eng = s2_engine or single_engine
            s2_eng_badge = f' <span style="color:#34d399; font-size:10px; font-weight:600;">[{eff_eng}]</span>' if eff_eng else ''
            lbl_tag = tr("lunahook_log_stage2", lang=s2_tgt) if stage1 else tr("lunahook_log_trans", default="Çeviri")
            entry_html += f'<div style="color:{green_col}; font-weight:bold; font-size:11.5px;">[{s2_tgt}] <b>{lbl_tag}</b>{s2_eng_badge} {stage2}{s2_badge}</div>'

        entry_html += '</div>'
        self.lunahook_log_display.append(entry_html)

        if getattr(self, "lunahook_cb_autoscroll", None) and self.lunahook_cb_autoscroll.isChecked():
            sb = self.lunahook_log_display.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _on_service_thread_discovered(self, thread_info):
        def _ui_update():
            handle = thread_info.get("handle")
            name = thread_info.get("name")
            code = thread_info.get("code", "")
            lbl = f"[{name}] {code} (ID: {handle})" if code else f"[{name}] (ID: {handle})"
            for i in range(self.textractor_stream_combo.count()):
                if self.textractor_stream_combo.itemData(i) == handle:
                    return
            self.textractor_stream_combo.addItem(lbl, handle)
        state.ui_queue.put(_ui_update)

    def _on_service_text_received(self, thread_info, orig, stage1=None, stage2=None, is_manual=False, timing=None):
        def _ui_update():
            entry = {
                "time": time.strftime("%H:%M:%S"),
                "hook": (thread_info.get("name") if thread_info else "Hook") or "Hook",
                "orig": orig,
                "stage1": stage1,
                "stage2": stage2,
                "is_manual": is_manual,
                "timing": timing or {}
            }
            if len(self.lunahook_log_entries) >= 500:
                self.lunahook_log_entries.pop(0)

            # Check if this is a manual Stage 2 update to the latest entry
            if is_manual and self.lunahook_log_entries and self.lunahook_log_entries[-1].get("orig") == orig:
                self.lunahook_log_entries[-1]["stage2"] = stage2
                self.lunahook_log_entries[-1]["is_manual"] = True
                if timing:
                    self.lunahook_log_entries[-1]["timing"] = timing
                self._filter_lunahook_logs(self.lunahook_log_search.text())
            else:
                self.lunahook_log_entries.append(entry)
                self._render_log_entry_html(entry)
                self.lunahook_log_count_badge.setText(tr("lunahook_log_count", count=len(self.lunahook_log_entries)))

        state.ui_queue.put(_ui_update)

    def _on_service_status_changed(self, connected, msg):
        def _ui_update():
            self._update_textractor_install_status()
            if hasattr(self, "textractor_mode_cb"):
                self.textractor_mode_cb.setChecked(getattr(state, "lunahook_mode", False))
        state.ui_queue.put(_ui_update)

