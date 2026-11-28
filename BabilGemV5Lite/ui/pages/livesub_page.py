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
Tower of Babel - LiveSubPage
Live Subtitle configuration page controlling text styling, opacity, and OCR interval.
"""


class LiveSubPage(BasePage):
    """Live Subtitle configuration page controlling text styling, opacity, and OCR interval."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        
        self.livesub_title_lbl = QLabel(tr("livesub_title"))
        self.livesub_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.livesub_title_lbl)
        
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
        
        # Ctrl Card
        self.card_live_mode = self._card(scroll_content, tr("card_mode_capture"))
        
        self.live_subtitle_cb = QCheckBox(tr("cb_live_subtitle"))
        self.live_subtitle_cb.setToolTip(tr("tt_live_toggle"))
        self.live_subtitle_cb.setChecked(state.live_subtitle_mode)
        self.live_subtitle_cb.stateChanged.connect(self.on_live_subtitle_cb)
        self.card_live_mode.body_layout.addWidget(self.live_subtitle_cb)
        
        self.live_inpaint_cb = QCheckBox(tr("cb_live_inpaint"))
        self.live_inpaint_cb.setToolTip(tr("tt_live_inpaint"))
        self.live_inpaint_cb.setChecked(getattr(state, "live_inpaint_mode", False))
        self.live_inpaint_cb.stateChanged.connect(self.on_live_inpaint_cb)
        self.card_live_mode.body_layout.addWidget(self.live_inpaint_cb)
        
        self.live_keep_visible_cb = QCheckBox(tr("cb_keep_visible"))
        self.live_keep_visible_cb.setToolTip(tr("tt_keep_visible"))
        self.live_keep_visible_cb.setChecked(getattr(state, "live_sub_keep_visible", False))
        self.live_keep_visible_cb.stateChanged.connect(self.on_live_keep_visible_cb)
        self.card_live_mode.body_layout.addWidget(self.live_keep_visible_cb)
        
        self.live_tsuki_mode_cb = QCheckBox(tr("cb_tsuki_mode"))
        self.live_tsuki_mode_cb.setToolTip(tr("tt_tsuki_mode"))
        self.live_tsuki_mode_cb.setChecked(getattr(state, "live_sub_tsuki_mode", False))
        self.live_tsuki_mode_cb.stateChanged.connect(self.on_live_tsuki_mode_cb)
        self.card_live_mode.body_layout.addWidget(self.live_tsuki_mode_cb)
        
        # Sliders
        of = QWidget()
        ol = QHBoxLayout(of)
        ol.setContentsMargins(0,0,0,0)
        self.lbl_live_ocr_interval_title = QLabel(tr("lbl_ocr_interval"))
        ol.addWidget(self.lbl_live_ocr_interval_title)
        ol.addStretch()
        self.lbl_live_ocr_delay = QLabel(f"{getattr(state, 'live_ocr_interval', 0.1):.2f} s")
        self.lbl_live_ocr_delay.setStyleSheet(f"color: {C['accent']}; font-weight: bold;")
        ol.addWidget(self.lbl_live_ocr_delay)
        self.card_live_mode.body_layout.addWidget(of)
        
        self.live_ocr_slider = QSlider(Qt.Horizontal)
        self.live_ocr_slider.setRange(1, 100) # 0.01 to 1.00
        self.live_ocr_slider.setValue(int(getattr(state, "live_ocr_interval", 0.1) * 100))
        self.live_ocr_slider.valueChanged.connect(lambda v: self.on_live_ocr_slider(v/100.0))
        self.card_live_mode.body_layout.addWidget(self.live_ocr_slider)
        
        self.card_live_mode.body_layout.addStretch()
        scroll_layout.addWidget(self.card_live_mode, 0, 0)
        
        # Style Card
        self.card_live_style = self._card(scroll_content, tr("card_subtitle_styling"))
        
        tf = QWidget()
        tl = QHBoxLayout(tf)
        tl.setContentsMargins(0,0,0,0)
        self.lbl_live_text_color_title = QLabel(tr("lbl_text_color"))
        tl.addWidget(self.lbl_live_text_color_title)
        tl.addStretch()
        self.live_text_color_menu = QComboBox()
        self.live_text_color_menu.addItems([tr("color_white"), tr("color_yellow"), tr("color_cyan"), tr("color_green"), tr("color_red"), tr("color_orange")])
        color_rev = {
            "White": tr("color_white"),
            "Yellow": tr("color_yellow"),
            "Cyan": tr("color_cyan"),
            "Green": tr("color_green"),
            "Red": tr("color_red"),
            "Orange": tr("color_orange")
        }
        self.live_text_color_menu.setCurrentText(color_rev.get(getattr(state, "live_subtitle_text_color", "Yellow"), tr("color_yellow")))
        self.live_text_color_menu.currentTextChanged.connect(self.on_live_text_color_change)
        tl.addWidget(self.live_text_color_menu)
        self.card_live_style.body_layout.addWidget(tf)
        
        self.live_stroke_cb = QCheckBox(tr("cb_text_stroke"))
        self.live_stroke_cb.setChecked(getattr(state, "live_subtitle_font_stroke", True))
        self.live_stroke_cb.stateChanged.connect(self.on_live_stroke_cb)
        self.card_live_style.body_layout.addWidget(self.live_stroke_cb)
        
        sf = QWidget()
        sl = QHBoxLayout(sf)
        sl.setContentsMargins(0,0,0,0)
        self.lbl_live_font_size_title = QLabel(tr("lbl_text_size"))
        sl.addWidget(self.lbl_live_font_size_title)
        sl.addStretch()
        self.lbl_live_font_size = QLabel(f"{getattr(state, 'live_subtitle_font_size', 20)} px")
        self.lbl_live_font_size.setStyleSheet(f"color: {C['accent']}; font-weight: bold;")
        sl.addWidget(self.lbl_live_font_size)
        self.card_live_style.body_layout.addWidget(sf)
        
        self.live_font_size_slider = QSlider(Qt.Horizontal)
        self.live_font_size_slider.setRange(10, 48)
        self.live_font_size_slider.setValue(getattr(state, "live_subtitle_font_size", 20))
        self.live_font_size_slider.valueChanged.connect(self.on_live_subtitle_font_size_slider)
        self.card_live_style.body_layout.addWidget(self.live_font_size_slider)
        
        self.card_live_style.body_layout.addStretch()
        scroll_layout.addWidget(self.card_live_style, 0, 1)

        # Quick BabilBoxOverlay Card (synced with ToolsPage & C# overlay strip)
        self.card_livesub_box_overlay = self._card(scroll_content, tr("box_overlay_section_title"))
        self.lbl_livesub_box_hint = QLabel(tr("box_overlay_section_hint"))
        self.lbl_livesub_box_hint.setWordWrap(True)
        self.lbl_livesub_box_hint.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 4px;")
        self.card_livesub_box_overlay.body_layout.addWidget(self.lbl_livesub_box_hint)

        box_row = QWidget()
        box_row_lay = QHBoxLayout(box_row)
        box_row_lay.setContentsMargins(0, 2, 0, 0)
        box_row_lay.setSpacing(10)

        self.lbl_livesub_box_mode = QLabel(tr("box_overlay_layout_lbl"))
        box_row_lay.addWidget(self.lbl_livesub_box_mode)
        self.live_box_mode_combo = QComboBox()
        self.live_box_mode_combo.currentIndexChanged.connect(self.on_live_box_mode_change)
        box_row_lay.addWidget(self.live_box_mode_combo)

        box_row_lay.addSpacing(8)
        self.lbl_livesub_box_vis = QLabel(tr("box_overlay_vis_lbl"))
        box_row_lay.addWidget(self.lbl_livesub_box_vis)
        self.live_box_vis_combo = QComboBox()
        self.live_box_vis_combo.currentIndexChanged.connect(self.on_live_box_vis_change)
        box_row_lay.addWidget(self.live_box_vis_combo)
        box_row_lay.addStretch()

        self._live_box_preview_active = False
        self.btn_live_box_preview = QPushButton(tr("box_overlay_btn_preview"))
        self.btn_live_box_preview.setObjectName("PrimaryBtn")
        self.btn_live_box_preview.setCursor(Qt.PointingHandCursor)
        self.btn_live_box_preview.clicked.connect(self.on_live_box_preview_toggle)
        box_row_lay.addWidget(self.btn_live_box_preview)

        self.btn_live_box_reset = QPushButton(tr("box_overlay_btn_reset"))
        self.btn_live_box_reset.setObjectName("DangerBtn")
        self.btn_live_box_reset.setCursor(Qt.PointingHandCursor)
        self.btn_live_box_reset.clicked.connect(self.on_live_box_reset_geom)
        box_row_lay.addWidget(self.btn_live_box_reset)

        self.card_livesub_box_overlay.body_layout.addWidget(box_row)

        self.live_box_dynamic_expand_cb = QCheckBox(tr("box_overlay_dynamic_expand_cb"))
        self.live_box_dynamic_expand_cb.setChecked(bool(getattr(state, "box_overlay_dynamic_expand", True)))
        self.live_box_dynamic_expand_cb.stateChanged.connect(self.on_live_box_dynamic_expand_change)
        self.card_livesub_box_overlay.body_layout.addWidget(self.live_box_dynamic_expand_cb)

        scroll_layout.addWidget(self.card_livesub_box_overlay, 1, 0, 1, 2)

        self._populate_box_overlay_combos()
        self.sync_box_overlay_ui()

        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

    def _build_livesub(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for LiveSubPage."""
        # 4. Live Page
        if hasattr(self, "livesub_title_lbl"): self.livesub_title_lbl.setText(tr("livesub_title"))
        if hasattr(self, "card_live_mode") and self.card_live_mode.hdr_label: self.card_live_mode.hdr_label.setText(tr("card_mode_capture"))
        if hasattr(self, "live_subtitle_cb"):
            self.live_subtitle_cb.setText(tr("cb_live_subtitle"))
            self.live_subtitle_cb.setToolTip(tr("tt_live_toggle"))
        if hasattr(self, "live_inpaint_cb"):
            self.live_inpaint_cb.setText(tr("cb_live_inpaint"))
            self.live_inpaint_cb.setToolTip(tr("tt_live_inpaint"))
        if hasattr(self, "live_keep_visible_cb"):
            self.live_keep_visible_cb.setText(tr("cb_keep_visible"))
            self.live_keep_visible_cb.setToolTip(tr("tt_keep_visible"))
        if hasattr(self, "live_tsuki_mode_cb"):
            self.live_tsuki_mode_cb.setText(tr("cb_tsuki_mode"))
            self.live_tsuki_mode_cb.setToolTip(tr("tt_tsuki_mode"))
        if hasattr(self, "lbl_live_ocr_interval_title"): self.lbl_live_ocr_interval_title.setText(tr("lbl_ocr_interval"))
        
        if hasattr(self, "card_live_style") and self.card_live_style.hdr_label: self.card_live_style.hdr_label.setText(tr("card_subtitle_styling"))
        if hasattr(self, "lbl_live_text_color_title"): self.lbl_live_text_color_title.setText(tr("lbl_text_color"))
        if hasattr(self, "live_text_color_menu"):
            self.live_text_color_menu.blockSignals(True)
            self.live_text_color_menu.clear()
            self.live_text_color_menu.addItems([tr("color_white"), tr("color_yellow"), tr("color_cyan"), tr("color_green"), tr("color_red"), tr("color_orange")])
            color_rev = {"White": tr("color_white"), "Yellow": tr("color_yellow"), "Cyan": tr("color_cyan"), "Green": tr("color_green"), "Red": tr("color_red"), "Orange": tr("color_orange")}
            self.live_text_color_menu.setCurrentText(color_rev.get(getattr(state, "live_subtitle_text_color", "Yellow"), tr("color_yellow")))
            self.live_text_color_menu.blockSignals(False)
        if hasattr(self, "live_stroke_cb"):
            self.live_stroke_cb.setText(tr("cb_text_stroke"))
            self.live_stroke_cb.setToolTip(tr("tt_text_stroke"))
        if hasattr(self, "lbl_live_font_size_title"): self.lbl_live_font_size_title.setText(tr("lbl_text_size"))

        if hasattr(self, "card_livesub_box_overlay") and self.card_livesub_box_overlay.hdr_label:
            self.card_livesub_box_overlay.hdr_label.setText(tr("box_overlay_section_title"))
        if hasattr(self, "lbl_livesub_box_hint"):
            self.lbl_livesub_box_hint.setText(tr("box_overlay_section_hint"))
        if hasattr(self, "lbl_livesub_box_mode"):
            self.lbl_livesub_box_mode.setText(tr("box_overlay_layout_lbl"))
        if hasattr(self, "lbl_livesub_box_vis"):
            self.lbl_livesub_box_vis.setText(tr("box_overlay_vis_lbl"))
        if hasattr(self, "btn_live_box_preview"):
            self.btn_live_box_preview.setText(tr("box_overlay_btn_preview"))
        if hasattr(self, "btn_live_box_reset"):
            self.btn_live_box_reset.setText(tr("box_overlay_btn_reset"))
        if hasattr(self, "live_box_dynamic_expand_cb"):
            self.live_box_dynamic_expand_cb.setText(tr("box_overlay_dynamic_expand_cb"))
        self._populate_box_overlay_combos()
        self.sync_box_overlay_ui()


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to LiveSubPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        if hasattr(self, "livesub_title_lbl") and self.livesub_title_lbl:
            self.livesub_title_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")
        if hasattr(self, "lbl_live_ocr_delay") and self.lbl_live_ocr_delay:
            self.lbl_live_ocr_delay.setStyleSheet(f"color: {C['cyan']}; font-weight: bold;")
        if hasattr(self, "lbl_live_font_size") and self.lbl_live_font_size:
            self.lbl_live_font_size.setStyleSheet(f"color: {C['cyan']}; font-weight: bold;")
        if hasattr(self, "lbl_livesub_box_hint") and self.lbl_livesub_box_hint:
            self.lbl_livesub_box_hint.setStyleSheet(f"font-size: 11px; color: {C['text_dim']}; margin-bottom: 4px;")

    def _populate_box_overlay_combos(self):
        """Populate synced quick BoxOverlay combo boxes."""
        if hasattr(self, "live_box_mode_combo"):
            self.live_box_mode_combo.blockSignals(True)
            self.live_box_mode_combo.clear()
            for label, val in [
                (tr("box_overlay_mode_bar_bottom"), "bar_bottom"),
                (tr("box_overlay_mode_bar_top"), "bar_top"),
                (tr("box_overlay_mode_box"), "box"),
            ]:
                self.live_box_mode_combo.addItem(label, val)
            self.live_box_mode_combo.blockSignals(False)

        if hasattr(self, "live_box_vis_combo"):
            self.live_box_vis_combo.blockSignals(True)
            self.live_box_vis_combo.clear()
            for label, val in [
                (tr("box_overlay_vis_peek"), "peek_line"),
                (tr("box_overlay_vis_auto_hide"), "auto_hide"),
                (tr("box_overlay_vis_always"), "always"),
            ]:
                self.live_box_vis_combo.addItem(label, val)
            self.live_box_vis_combo.blockSignals(False)

    def sync_box_overlay_ui(self):
        """Synchronize LiveSubPage BoxOverlay controls from shared state."""
        if hasattr(self, "live_box_mode_combo"):
            self.live_box_mode_combo.blockSignals(True)
            idx = self.live_box_mode_combo.findData(getattr(state, "box_overlay_mode", "bar_bottom"))
            self.live_box_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.live_box_mode_combo.blockSignals(False)

        if hasattr(self, "live_box_vis_combo"):
            self.live_box_vis_combo.blockSignals(True)
            idx = self.live_box_vis_combo.findData(getattr(state, "box_overlay_bar_visibility", "peek_line"))
            self.live_box_vis_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.live_box_vis_combo.blockSignals(False)

        if hasattr(self, "live_box_dynamic_expand_cb"):
            self.live_box_dynamic_expand_cb.blockSignals(True)
            self.live_box_dynamic_expand_cb.setChecked(bool(getattr(state, "box_overlay_dynamic_expand", True)))
            self.live_box_dynamic_expand_cb.blockSignals(False)

    def _commit_live_box_overlay_change(self):
        config.save_config()
        svc = getattr(state, "box_overlay_instance", None)
        if svc is not None and svc.is_running():
            svc.sync_config()
        if self.main_window and hasattr(self.main_window, "sync_box_overlay_ui"):
            self.main_window.sync_box_overlay_ui()

    def on_live_box_mode_change(self, _index):
        mode = self.live_box_mode_combo.currentData()
        if mode in ("bar_bottom", "bar_top", "box"):
            state.box_overlay_mode = mode
            self._commit_live_box_overlay_change()

    def on_live_box_vis_change(self, _index):
        vis = self.live_box_vis_combo.currentData()
        if vis in ("peek_line", "auto_hide", "always"):
            state.box_overlay_bar_visibility = vis
            self._commit_live_box_overlay_change()

    def on_live_box_dynamic_expand_change(self, state_val):
        state.box_overlay_dynamic_expand = (state_val == 2 or state_val is True)
        self._commit_live_box_overlay_change()

    def on_live_box_preview_toggle(self):
        svc = getattr(state, "box_overlay_instance", None)
        if self._live_box_preview_active:
            if svc is not None and svc.is_running():
                svc.hide()
            self._live_box_preview_active = False
            return

        if svc is None:
            from core.box_overlay_service import BoxOverlayService
            svc = BoxOverlayService(app_instance=self.main_window)
            state.box_overlay_instance = svc
        if not svc.is_running():
            if not svc.start(timeout=8.0, start_visible=True):
                log_sys("[WARN] [BoxOverlay] Could not start BabilBoxOverlay for preview.")
                return
        svc.sync_config(visible=True)
        svc.show_preview()
        self._live_box_preview_active = True

    def on_live_box_reset_geom(self):
        svc = getattr(state, "box_overlay_instance", None)
        if svc is not None:
            svc.reset_geometry()
        else:
            state.box_overlay_geom = [560, 760, 800, 160]
            config.save_config()
        if self.main_window and hasattr(self.main_window, "sync_box_overlay_ui"):
            self.main_window.sync_box_overlay_ui()
        log_sys(f"[INFO] [BoxOverlay] Geometry reset: {state.box_overlay_geom}")

    def on_live_subtitle_cb(self):
        state.live_subtitle_mode = self.live_subtitle_cb.isChecked()
        config.save_config()
        self.update_status()
        if not state.live_subtitle_mode:
            box_svc = getattr(state, "box_overlay_instance", None)
            if box_svc is not None and box_svc.is_running():
                box_svc.hide()
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.update_window_flags())
            if not state.live_subtitle_mode:
                state.ui_queue.put(lambda: state.out_instance.hide())

    def on_live_inpaint_cb(self):
        new_val = self.live_inpaint_cb.isChecked()
        state.live_inpaint_mode = new_val
        from core.ocr_engine import reset_ocr_translation_caches
        reset_ocr_translation_caches()
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide())
        if new_val:
            box_svc = getattr(state, "box_overlay_instance", None)
            if box_svc is not None and box_svc.is_running():
                box_svc.hide()
            # Enable Live Mode when Live Inpaint is toggled on
            if not state.live_subtitle_mode:
                state.live_subtitle_mode = True
                if hasattr(self, "live_subtitle_cb"):
                    self.live_subtitle_cb.blockSignals(True)
                    self.live_subtitle_cb.setChecked(True)
                    self.live_subtitle_cb.blockSignals(False)
                log_sys(f"[INFO] [Live] {tr('msg_live_inpaint_req_live')}")
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_live_inpaint_on")))
        else:
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_live_inpaint_off")))
                
        config.save_config()
        self.update_status()
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.update_window_flags())
            if not state.live_subtitle_mode:
                state.ui_queue.put(lambda: state.out_instance.hide())

    def on_live_keep_visible_cb(self):
        state.live_sub_keep_visible = self.live_keep_visible_cb.isChecked()
        config.save_config()

    def on_live_tsuki_mode_cb(self):
        state.live_sub_tsuki_mode = self.live_tsuki_mode_cb.isChecked()
        config.save_config()
        state.tsuki_buffer = []
        state.tsuki_n = ""
        state.tsuki_tr = ""
        if not state.live_sub_keep_visible:
            if not getattr(state, "live_inpaint_mode", False):
                box_svc = getattr(state, "box_overlay_instance", None)
                if box_svc is not None and box_svc.is_running():
                    box_svc.hide()
            elif state.out_instance:
                state.ui_queue.put(lambda: state.out_instance.hide())
        else:
            import core.ocr_engine as ocr_eng
            ocr_eng.trigger_live_sub_redraw()

    def on_live_ocr_slider(self, val):
        state.live_ocr_interval = round(val, 2)
        self.lbl_live_ocr_delay.setText(f"{state.live_ocr_interval:.2f} s")
        config.save_config()

    def on_live_text_color_change(self, val):
        color_map = {
            tr("color_white"): "White",
            tr("color_yellow"): "Yellow",
            tr("color_cyan"): "Cyan",
            tr("color_green"): "Green",
            tr("color_red"): "Red",
            tr("color_orange"): "Orange",
            "White": "White",
            "Yellow": "Yellow",
            "Cyan": "Cyan",
            "Green": "Green",
            "Red": "Red",
            "Orange": "Orange"
        }
        state.live_subtitle_text_color = color_map.get(val, "Yellow")
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_live_stroke_cb(self):
        state.live_subtitle_font_stroke = self.live_stroke_cb.isChecked()
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

    def on_live_subtitle_font_size_slider(self, val):
        state.live_subtitle_font_size = int(val)
        self.lbl_live_font_size.setText(f"{state.live_subtitle_font_size} px")
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()

