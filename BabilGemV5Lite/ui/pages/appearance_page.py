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
Tower of Babel - AppearancePage
Appearance customizer page allowing live theme switching, token color tweaking, and palette presets.
"""


class AppearancePage(BasePage):
    """Appearance customizer page allowing live theme switching, token color tweaking, and palette presets."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self._build_ui()

    def _build_ui(self):
        page = self
        
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)
        
        self.appearance_title_lbl = QLabel(tr("appearance_title"))
        self.appearance_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.appearance_title_lbl)
        
        self.scroll = QScrollArea()
        scroll = self.scroll
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        scroll_content = QWidget()
        self.app_scroll_layout = QVBoxLayout(scroll_content)
        self.app_scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.app_scroll_layout.setSpacing(14)
        
        # Dark / Light mode selector
        self.card_theme_branch = self._card(scroll_content, tr("card_theme_branch"))
        self.lbl_branch_desc = QLabel(tr("branch_dark_desc") if getattr(state, "theme_branch", "dark") == "dark" else tr("branch_light_desc"))
        self.lbl_branch_desc.setObjectName("DescLabel")
        self.lbl_branch_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 6px;")
        self.card_theme_branch.body_layout.addWidget(self.lbl_branch_desc)
        
        branch_btn_layout = QHBoxLayout()
        branch_btn_layout.setSpacing(12)
        
        self.btn_branch_dark = QPushButton(tr("branch_dark"))
        self.btn_branch_dark.setCursor(Qt.PointingHandCursor)
        self.btn_branch_dark.setFixedHeight(42)
        self.btn_branch_dark.clicked.connect(lambda: self.on_theme_branch_change("dark"))
        
        self.btn_branch_light = QPushButton(tr("branch_light"))
        self.btn_branch_light.setCursor(Qt.PointingHandCursor)
        self.btn_branch_light.setFixedHeight(42)
        self.btn_branch_light.clicked.connect(lambda: self.on_theme_branch_change("light"))
        
        branch_btn_layout.addWidget(self.btn_branch_dark)
        branch_btn_layout.addWidget(self.btn_branch_light)
        self.card_theme_branch.body_layout.addLayout(branch_btn_layout)
        self.app_scroll_layout.addWidget(self.card_theme_branch)
        
        # 2. Preset Palettes
        self.card_theme_presets = self._card(scroll_content, tr("card_theme_presets"))
        self.presets_grid = QGridLayout()
        self.presets_grid.setSpacing(12)
        self.card_theme_presets.body_layout.addLayout(self.presets_grid)
        self.app_scroll_layout.addWidget(self.card_theme_presets)
        
        # 3. Token Color Customizer
        self.card_theme_customizer = self._card(scroll_content, tr("card_theme_customizer"))
        cust_top_layout = QHBoxLayout()
        self.lbl_customizer_desc = QLabel(tr("theme_customizer_desc"))
        self.lbl_customizer_desc.setObjectName("DescLabel")
        self.lbl_customizer_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']};")
        self.lbl_customizer_desc.setWordWrap(True)
        cust_top_layout.addWidget(self.lbl_customizer_desc, 1)
        
        self.btn_reset_theme = QPushButton(tr("btn_reset_theme_colors"))
        self.btn_reset_theme.setObjectName("ToggleBtn")
        self.btn_reset_theme.setCursor(Qt.PointingHandCursor)
        self.btn_reset_theme.clicked.connect(self.on_reset_theme_colors)
        
        self.btn_reset_all = QPushButton(tr("btn_reset_all_theme"))
        self.btn_reset_all.setObjectName("ToggleBtn")
        self.btn_reset_all.setCursor(Qt.PointingHandCursor)
        self.btn_reset_all.clicked.connect(self.on_reset_all_theme)
        
        cust_top_layout.addWidget(self.btn_reset_theme)
        cust_top_layout.addWidget(self.btn_reset_all)
        self.card_theme_customizer.body_layout.addLayout(cust_top_layout)
        
        self.customizer_grid = QGridLayout()
        self.customizer_grid.setSpacing(10)
        self.card_theme_customizer.body_layout.addLayout(self.customizer_grid)
        self.app_scroll_layout.addWidget(self.card_theme_customizer)
        
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)
        
        self._refresh_appearance_ui()

    def _build_appearance(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for AppearancePage."""
        # 8. Appearance Page
        if hasattr(self, "appearance_title_lbl"): self.appearance_title_lbl.setText(tr("appearance_title"))
        if hasattr(self, "card_theme_branch") and self.card_theme_branch.hdr_label: self.card_theme_branch.hdr_label.setText(tr("card_theme_branch"))
        if hasattr(self, "btn_branch_dark"): self.btn_branch_dark.setText(tr("branch_dark"))
        if hasattr(self, "btn_branch_light"): self.btn_branch_light.setText(tr("branch_light"))
        if hasattr(self, "card_theme_presets") and self.card_theme_presets.hdr_label: self.card_theme_presets.hdr_label.setText(tr("card_theme_presets"))
        if hasattr(self, "card_theme_customizer") and self.card_theme_customizer.hdr_label: self.card_theme_customizer.hdr_label.setText(tr("card_theme_customizer"))
        if hasattr(self, "lbl_customizer_desc"): self.lbl_customizer_desc.setText(tr("theme_customizer_desc"))
        if hasattr(self, "btn_reset_theme"): self.btn_reset_theme.setText(tr("btn_reset_theme_colors"))
        if hasattr(self, "btn_reset_all"): self.btn_reset_all.setText(tr("btn_reset_all_theme"))
        if hasattr(self, "card_theme_preview") and self.card_theme_preview.hdr_label: self.card_theme_preview.hdr_label.setText(tr("card_theme_preview"))
        if hasattr(self, "preview_sample_card_lbl"): self.preview_sample_card_lbl.setText(tr("preview_sample_card"))
        if hasattr(self, "preview_sample_text_lbl"): self.preview_sample_text_lbl.setText(tr("preview_sample_text"))
        if hasattr(self, "prev_p_btn"): self.prev_p_btn.setText(tr("preview_primary_btn"))
        if hasattr(self, "prev_s_btn"): self.prev_s_btn.setText(tr("preview_success_btn"))
        if hasattr(self, "prev_d_btn"): self.prev_d_btn.setText(tr("preview_danger_btn"))
        if hasattr(self, "prev_t_active"): self.prev_t_active.setText(tr("preview_toggle_active"))
        if hasattr(self, "prev_t_inactive"): self.prev_t_inactive.setText(tr("preview_toggle_inactive"))
        if hasattr(self, "prev_cb"): self.prev_cb.setText(tr("preview_checkbox"))
        if hasattr(self, "_refresh_appearance_ui"): self._refresh_appearance_ui()


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to AppearancePage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        pass

    def _refresh_appearance_ui(self):
        v_pos = self.scroll.verticalScrollBar().value() if hasattr(self, "scroll") else 0
        branch = getattr(state, "theme_branch", "dark")
        current_preset = getattr(state, "theme_preset", "default_dark")
        
        is_dark = (branch == "dark")
        if hasattr(self, "btn_branch_dark"):
            self.btn_branch_dark.setStyleSheet(
                f"background-color: {C['accent']}; color: white; font-weight: bold; border-radius: 10px; font-size: 14px;" if is_dark
                else f"background-color: {C['input_bg']}; color: {C['text_dim']}; border: 1px solid {C['border']}; border-radius: 10px; font-size: 14px;"
            )
        if hasattr(self, "btn_branch_light"):
            self.btn_branch_light.setStyleSheet(
                f"background-color: {C['accent']}; color: white; font-weight: bold; border-radius: 10px; font-size: 14px;" if not is_dark
                else f"background-color: {C['input_bg']}; color: {C['text_dim']}; border: 1px solid {C['border']}; border-radius: 10px; font-size: 14px;"
            )
        if hasattr(self, "lbl_branch_desc"):
            self.lbl_branch_desc.setText(tr("branch_dark_desc") if is_dark else tr("branch_light_desc"))
            self.lbl_branch_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 6px;")
        if hasattr(self, "lbl_customizer_desc"):
            self.lbl_customizer_desc.setStyleSheet(f"font-size: 11px; color: {C['text_dim']};")
            
        # Rebuild Presets Grid
        if hasattr(self, "presets_grid"):
            while self.presets_grid.count():
                item = self.presets_grid.takeAt(0)
                widget = item.widget()
                if widget:
                    widget.deleteLater()
                    
            presets_dict = theme.THEME_PRESETS.get(branch, {})
            col = 0
            row = 0
            for p_id, p_info in presets_dict.items():
                card = self._create_preset_card(branch, p_id, p_info, is_active=(p_id == current_preset))
                self.presets_grid.addWidget(card, row, col)
                col += 1
                if col >= 2:
                    col = 0
                    row += 1
                    
        # Rebuild Customizer Grid
        if hasattr(self, "customizer_grid"):
            while self.customizer_grid.count():
                item = self.customizer_grid.takeAt(0)
                widget = item.widget()
                if widget:
                    widget.deleteLater()
                    
            token_col = 0
            token_row = 0
            for token_key in theme.TOKEN_KEYS:
                token_widget = self._create_token_customizer_widget(token_key)
                self.customizer_grid.addWidget(token_widget, token_row, token_col)
                token_col += 1
                if token_col >= 2:
                    token_col = 0
                    token_row += 1

    def _create_preset_card(self, branch, p_id, p_info, is_active):
        card = QFrame()
        card.setObjectName("Card")
        card.setCursor(Qt.PointingHandCursor)
        
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        
        # Header: Name & Active Badge
        hdr = QHBoxLayout()
        title = QLabel(tr(p_info["name_key"]))
        title.setFont(QFont("Segoe UI", 12, QFont.Bold))
        title.setStyleSheet(f"color: {C['text']}; background: transparent; border: none;")
        hdr.addWidget(title)
        hdr.addStretch()
        
        if is_active:
            badge = QLabel(tr("lbl_active_preset_badge"))
            badge.setStyleSheet(f"background-color: {C['green_dim']}; color: {C['green']}; font-size: 11px; font-weight: bold; border-radius: 4px; padding: 2px 6px; border: 1px solid {C['green']};")
            hdr.addWidget(badge)
            
        layout.addLayout(hdr)
        
        # Description
        desc = QLabel(tr(p_info["desc_key"]))
        desc.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; background: transparent; border: none;")
        desc.setWordWrap(True)
        layout.addWidget(desc)
        
        # Swatch bar
        swatch_layout = QHBoxLayout()
        swatch_layout.setSpacing(6)
        
        # Get preview colors for this preset
        preview_colors = theme.get_resolved_theme(
            branch, p_id,
            state.custom_dark_colors if branch == "dark" else state.custom_light_colors
        )
        sample_keys = ["bg", "card", "border", "accent", "green", "text"]
        for sk in sample_keys:
            sw = QFrame()
            sw.setFixedSize(22, 16)
            c_val = preview_colors.get(sk, '#888')
            sw.setStyleSheet(f"background-color: {c_val}; border-radius: 4px; border: 1px solid {preview_colors.get('border_light', '#555')};")
            swatch_layout.addWidget(sw)
        swatch_layout.addStretch()
        layout.addLayout(swatch_layout)
        
        # Active border highlight
        if is_active:
            card.setStyleSheet(f"QFrame#Card {{ border: 2px solid {C['accent']}; background-color: {C['card']}; border-radius: 12px; }}")
        else:
            card.setStyleSheet(f"QFrame#Card {{ border: 1px solid {C['border']}; background-color: {C['card']}; border-radius: 12px; }} QFrame#Card:hover {{ border: 1px solid {C['border_light']}; background-color: {C['card_hover']}; }}")
            
        card.mousePressEvent = lambda e, pid=p_id: self.on_select_preset(pid)
        return card

    def _create_token_customizer_widget(self, token_key):
        item = QFrame()
        item.setStyleSheet(f"background-color: {C['input_bg']}; border: 1px solid {C['border']}; border-radius: 8px;")
        
        lay = QHBoxLayout(item)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)
        
        # Label
        lbl = QLabel(tr(f"token_{token_key}"))
        lbl.setStyleSheet(f"color: {C['text']}; font-size: 12px; font-weight: 500; background: transparent; border: none;")
        lay.addWidget(lbl, 1)
        
        # Color Box / Hex Button
        current_hex = C.get(token_key, "#ffffff")
        if not str(current_hex).startswith("#"):
            current_hex = "#7c5cfc"
            
        btn = QPushButton(f" {current_hex.upper()} ")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(88, 28)
        
        # Determine readable text color
        r, g, b = theme.hex_to_rgb(current_hex)
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        btn_text_color = "#000000" if luminance > 0.6 else "#ffffff"
        
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {current_hex};
                color: {btn_text_color};
                font-family: 'Segoe UI', monospace;
                font-weight: bold;
                font-size: 11px;
                border: 1px solid {C['border_light']};
                border-radius: 6px;
            }}
            QPushButton:hover {{
                border: 2px solid {C['accent']};
            }}
        """)
        btn.setToolTip(f"{tr(f'token_{token_key}')}: {current_hex} - {tr('btn_select_color')}")
        btn.clicked.connect(lambda checked=False, tk=token_key, ch=current_hex: self.on_pick_token_color(tk, ch))
        
        lay.addWidget(btn)
        return item

    def on_theme_branch_change(self, branch):
        if getattr(state, "theme_branch", "dark") != branch:
            state.theme_branch = branch
            state.theme_preset = "default_light" if branch == "light" else "default_dark"
            self.apply_theme()
            config.save_config()
            self._refresh_appearance_ui()
            log_sys(f"[INFO] [Theme] Switched theme branch to: {branch}")

    def on_select_preset(self, p_id):
        state.theme_preset = p_id
        self.apply_theme()
        config.save_config()
        self._refresh_appearance_ui()
        log_sys(f"[INFO] [Theme] Selected preset: {p_id}")

    def on_reset_theme_colors(self):
        branch = getattr(state, "theme_branch", "dark")
        if branch == "dark":
            state.custom_dark_colors = {}
            state.theme_preset = "default_dark"
        else:
            state.custom_light_colors = {}
            state.theme_preset = "default_light"
        self.apply_theme()
        config.save_config()
        self._refresh_appearance_ui()
        log_sys(f"[INFO] [Theme] Reset colors to default for branch: {branch}")

    def on_reset_all_theme(self):
        state.theme_branch = "dark"
        state.theme_preset = "default_dark"
        state.custom_dark_colors = {}
        state.custom_light_colors = {}
        self.apply_theme()
        config.save_config()
        self._refresh_appearance_ui()
        log_sys(f"[INFO] [Theme] Reset all themes to factory default dark theme.")
        if getattr(state, "overlay_instance", None):
            try:
                state.ui_queue.put(lambda: state.overlay_instance.show_message("Default Dark Restored"))
            except Exception:
                pass

    def on_pick_token_color(self, token_key, current_hex):
        init_color = QColor(current_hex)
        branch = getattr(state, "theme_branch", "dark")
        orig_preset = getattr(state, "theme_preset", "default_dark" if branch == "dark" else "default_light")
        if branch == "dark":
            orig_colors = dict(state.custom_dark_colors) if isinstance(getattr(state, "custom_dark_colors", None), dict) else {}
        else:
            orig_colors = dict(state.custom_light_colors) if isinstance(getattr(state, "custom_light_colors", None), dict) else {}

        def _apply_hex(new_hex):
            if branch == "dark":
                if not isinstance(state.custom_dark_colors, dict):
                    state.custom_dark_colors = {}
                if not state.custom_dark_colors:
                    curr_resolved = theme.get_resolved_theme(branch, getattr(state, "theme_preset", "default_dark"))
                    for k in theme.TOKEN_KEYS:
                        if k in curr_resolved and curr_resolved[k].startswith("#"):
                            state.custom_dark_colors[k] = curr_resolved[k]
                state.custom_dark_colors[token_key] = new_hex
                state.theme_preset = "custom_dark"
            else:
                if not isinstance(state.custom_light_colors, dict):
                    state.custom_light_colors = {}
                if not state.custom_light_colors:
                    curr_resolved = theme.get_resolved_theme(branch, getattr(state, "theme_preset", "default_light"))
                    for k in theme.TOKEN_KEYS:
                        if k in curr_resolved and curr_resolved[k].startswith("#"):
                            state.custom_light_colors[k] = curr_resolved[k]
                state.custom_light_colors[token_key] = new_hex
                state.theme_preset = "custom_light"
            self.apply_theme()

        dlg = QColorDialog(init_color, self)
        dlg.setWindowTitle(tr(f"token_{token_key}"))
        dlg.currentColorChanged.connect(lambda c: c.isValid() and _apply_hex(c.name().lower()))

        v_pos = self.scroll.verticalScrollBar().value() if hasattr(self, "scroll") else 0
        if dlg.exec() == QColorDialog.Accepted:
            picked = dlg.currentColor()
            if picked.isValid():
                new_hex = picked.name().lower()
                _apply_hex(new_hex)
                config.save_config()
                self._refresh_appearance_ui()
                if hasattr(self, "scroll"):
                    QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(v_pos))
                log_sys(f"[INFO] [Theme] Color updated for '{token_key}': {new_hex}")
        else:
            if branch == "dark":
                state.custom_dark_colors = orig_colors
            else:
                state.custom_light_colors = orig_colors
            state.theme_preset = orig_preset
            self.apply_theme()
            if hasattr(self, "scroll"):
                QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(v_pos))

