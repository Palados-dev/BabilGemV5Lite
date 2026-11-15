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
Tower of Babel - Anime4KPage
Anime4K window scaler page integrating Magpie shaders, resolution management, and FPS targeting.
"""


class Anime4KPage(BasePage):
    """Anime4K window scaler page integrating Magpie shaders, resolution management, and FPS targeting."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        
        self.anime4k_title_lbl = QLabel(tr("anime4k_title"))
        self.anime4k_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.anime4k_title_lbl)
        
        self.anime4k_sub_lbl = QLabel(tr("anime4k_subtitle"))
        self.anime4k_sub_lbl.setStyleSheet("color: #888888; font-size: 12px; margin-bottom: 8px;")
        self.anime4k_sub_lbl.setWordWrap(True)
        layout.addWidget(self.anime4k_sub_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(14)

        # Card 1: Anime4K Real-Time Game Scaler
        self.card_scale = self._card(scroll_content, tr("anime4k_title"))

        # Row 1: Target Window Selection
        win_box = QWidget()
        win_layout = QHBoxLayout(win_box)
        win_layout.setContentsMargins(0, 0, 0, 0)
        win_layout.setSpacing(8)

        self.anime4k_win_lbl = QLabel(tr("anime4k_target_window") + ":")
        self.anime4k_win_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        win_layout.addWidget(self.anime4k_win_lbl)

        self.anime4k_window_combo = QComboBox()
        self.anime4k_window_combo.setStyleSheet("min-height: 28px;")
        self.anime4k_window_combo.currentIndexChanged.connect(self.on_anime4k_window_changed)
        win_layout.addWidget(self.anime4k_window_combo, 1)

        self.anime4k_refresh_btn = QPushButton("⟳ " + tr("anime4k_refresh_windows"))
        self.anime4k_refresh_btn.setStyleSheet("padding: 4px 12px; min-height: 28px;")
        self.anime4k_refresh_btn.clicked.connect(self.populate_anime4k_windows)
        win_layout.addWidget(self.anime4k_refresh_btn)

        self.card_scale.body_layout.addWidget(win_box)

        # Row 2: Anime4K Model Selection
        mode_box = QWidget()
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(8)
        
        self.anime4k_mode_lbl = QLabel(tr("anime4k_mode_label") + ":")
        self.anime4k_mode_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        mode_layout.addWidget(self.anime4k_mode_lbl)
        
        self.anime4k_mode_combo = QComboBox()
        self.anime4k_mode_combo.setStyleSheet("min-height: 28px;")
        self.anime4k_mode_combo.addItem(tr("anime4k_model_s"), "anime4k-s")
        self.anime4k_mode_combo.addItem(tr("anime4k_model_soft"), "anime4k-soft")
        self.anime4k_mode_combo.addItem(tr("anime4k_model_l"), "anime4k-l")
        self.anime4k_mode_combo.addItem(tr("anime4k_model_vl"), "anime4k-vl")
        self.anime4k_mode_combo.addItem(tr("anime4k_model_ul"), "anime4k-ul")
        
        curr_model = getattr(state, "anime4k_model", "anime4k-l")
        if curr_model in ("acnet-gan", "acnet-hdn0"):
            curr_model = "anime4k-l"
        elif curr_model == "acnet-hdn1":
            curr_model = "anime4k-vl"
        elif curr_model in ("acnet-hdn2", "acnet-hdn3"):
            curr_model = "anime4k-ul"
        elif curr_model == "arnet-hdn":
            curr_model = "anime4k-soft"
        state.anime4k_model = curr_model
        
        idx = self.anime4k_mode_combo.findData(curr_model)
        if idx >= 0:
            self.anime4k_mode_combo.setCurrentIndex(idx)
        else:
            self.anime4k_mode_combo.setCurrentIndex(0)
        self.anime4k_mode_combo.currentIndexChanged.connect(self.on_anime4k_mode_changed)
        mode_layout.addWidget(self.anime4k_mode_combo, 1)
        
        self.card_scale.body_layout.addWidget(mode_box)

        # Row 3: Frame Rate Limiter (FPS)
        fps_container = QWidget()
        fps_vlayout = QVBoxLayout(fps_container)
        fps_vlayout.setContentsMargins(0, 0, 0, 0)
        fps_vlayout.setSpacing(3)

        fps_box = QWidget()
        fps_layout = QHBoxLayout(fps_box)
        fps_layout.setContentsMargins(0, 0, 0, 0)
        fps_layout.setSpacing(8)

        self.anime4k_fps_lbl = QLabel(tr("anime4k_fps_label") + ":")
        self.anime4k_fps_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        fps_layout.addWidget(self.anime4k_fps_lbl)

        self.anime4k_fps_combo = QComboBox()
        self.anime4k_fps_combo.setStyleSheet("min-height: 28px;")
        self.anime4k_fps_combo.addItem(tr("anime4k_fps_unlimited"), 0)
        self.anime4k_fps_combo.addItem(tr("anime4k_fps_24"), 24)
        self.anime4k_fps_combo.addItem(tr("anime4k_fps_30"), 30)
        self.anime4k_fps_combo.addItem(tr("anime4k_fps_60"), 60)

        curr_fps = getattr(state, "anime4k_fps_limit", 0)
        idx = self.anime4k_fps_combo.findData(curr_fps)
        if idx >= 0:
            self.anime4k_fps_combo.setCurrentIndex(idx)
        else:
            self.anime4k_fps_combo.setCurrentIndex(0)
        self.anime4k_fps_combo.currentIndexChanged.connect(self.on_anime4k_fps_changed)
        fps_layout.addWidget(self.anime4k_fps_combo, 1)

        fps_vlayout.addWidget(fps_box)



        self.card_scale.body_layout.addWidget(fps_container)

        # Row 4: Aspect ratio fill checkbox
        self.anime4k_fill_cb = QCheckBox(tr("anime4k_fill_screen"))
        self.anime4k_fill_cb.setToolTip(tr("anime4k_fill_screen_desc"))
        self.anime4k_fill_cb.setChecked(getattr(state, "anime4k_fill_screen", True))
        self.anime4k_fill_cb.stateChanged.connect(self.on_anime4k_fill_changed)
        self.card_scale.body_layout.addWidget(self.anime4k_fill_cb)

        # Row 4: Action Trigger Button
        scale_hk = state.global_binds.get("toggle_anime4k_theater", "f11").upper()
        self.anime4k_launch_btn = QPushButton(f"▶ {tr('anime4k_launch_scale')}  [{scale_hk}]")
        self.anime4k_launch_btn.setObjectName("Anime4kLaunchBtn")
        self.anime4k_launch_btn.setToolTip(tr("anime4k_scale_desc"))
        self.anime4k_launch_btn.setCursor(Qt.PointingHandCursor)
        self.anime4k_launch_btn.clicked.connect(self.launch_anime4k_scale)
        self._update_anime4k_btn_theme()
        self.card_scale.body_layout.addWidget(self.anime4k_launch_btn)

        scroll_layout.addWidget(self.card_scale)

        # Card 2: AI Screenshot Upscale
        self.card_ss = self._card(scroll_content, tr("anime4k_ss_upscale"))

        self.anime4k_ss_cb = QCheckBox(tr("anime4k_ss_upscale"))
        self.anime4k_ss_cb.setToolTip(tr("anime4k_ss_upscale_desc"))
        self.anime4k_ss_cb.setChecked(getattr(state, "anime4k_screenshot_upscale", True))
        self.anime4k_ss_cb.stateChanged.connect(self.on_anime4k_ss_changed)
        self.card_ss.body_layout.addWidget(self.anime4k_ss_cb)

        self.anime4k_ss_info = QLabel()
        self.anime4k_ss_info.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.anime4k_ss_info.setWordWrap(True)
        self.card_ss.body_layout.addWidget(self.anime4k_ss_info)

        # Apply dynamic hotkey labels
        self.refresh_anime4k_hotkey_labels()

        scroll_layout.addWidget(self.card_ss)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        # Initial populate of open windows
        self.populate_anime4k_windows()

    def _build_anime4k(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for Anime4KPage."""
        # 9. Anime4K Page
        if hasattr(self, "anime4k_title_lbl"): self.anime4k_title_lbl.setText(tr("anime4k_title"))
        if hasattr(self, "anime4k_sub_lbl"): self.anime4k_sub_lbl.setText(tr("anime4k_subtitle"))
        if hasattr(self, "card_scale") and self.card_scale.hdr_label: self.card_scale.hdr_label.setText(tr("anime4k_title"))
        if hasattr(self, "anime4k_win_lbl"): self.anime4k_win_lbl.setText(tr("anime4k_target_window") + ":")
        if hasattr(self, "anime4k_refresh_btn"): self.anime4k_refresh_btn.setText("⟳ " + tr("anime4k_refresh_windows"))
        if hasattr(self, "anime4k_mode_lbl"): self.anime4k_mode_lbl.setText(tr("anime4k_mode_label") + ":")
        if hasattr(self, "anime4k_mode_combo"):
            curr_model = self.anime4k_mode_combo.currentData() or getattr(state, "anime4k_model", "anime4k-l")
            if curr_model in ("acnet-gan", "acnet-hdn0"):
                curr_model = "anime4k-l"
            elif curr_model == "acnet-hdn1":
                curr_model = "anime4k-vl"
            elif curr_model in ("acnet-hdn2", "acnet-hdn3"):
                curr_model = "anime4k-ul"
            elif curr_model == "arnet-hdn":
                curr_model = "anime4k-soft"
            self.anime4k_mode_combo.blockSignals(True)
            self.anime4k_mode_combo.clear()
            self.anime4k_mode_combo.addItem(tr("anime4k_model_s"), "anime4k-s")
            self.anime4k_mode_combo.addItem(tr("anime4k_model_soft"), "anime4k-soft")
            self.anime4k_mode_combo.addItem(tr("anime4k_model_l"), "anime4k-l")
            self.anime4k_mode_combo.addItem(tr("anime4k_model_vl"), "anime4k-vl")
            self.anime4k_mode_combo.addItem(tr("anime4k_model_ul"), "anime4k-ul")
            idx = self.anime4k_mode_combo.findData(curr_model)
            if idx >= 0:
                self.anime4k_mode_combo.setCurrentIndex(idx)
            else:
                self.anime4k_mode_combo.setCurrentIndex(0)
            self.anime4k_mode_combo.blockSignals(False)
        if hasattr(self, "anime4k_fps_lbl"): self.anime4k_fps_lbl.setText(tr("anime4k_fps_label") + ":")
        if hasattr(self, "anime4k_fps_combo"):
            curr_fps = self.anime4k_fps_combo.currentData()
            if curr_fps is None:
                curr_fps = getattr(state, "anime4k_fps_limit", 0)
            self.anime4k_fps_combo.blockSignals(True)
            self.anime4k_fps_combo.clear()
            self.anime4k_fps_combo.addItem(tr("anime4k_fps_unlimited"), 0)
            self.anime4k_fps_combo.addItem(tr("anime4k_fps_24"), 24)
            self.anime4k_fps_combo.addItem(tr("anime4k_fps_30"), 30)
            self.anime4k_fps_combo.addItem(tr("anime4k_fps_60"), 60)
            idx = self.anime4k_fps_combo.findData(curr_fps)
            if idx >= 0:
                self.anime4k_fps_combo.setCurrentIndex(idx)
            else:
                self.anime4k_fps_combo.setCurrentIndex(0)
            self.anime4k_fps_combo.blockSignals(False)

        if hasattr(self, "anime4k_fill_cb"):
            self.anime4k_fill_cb.setText(tr("anime4k_fill_screen"))
            self.anime4k_fill_cb.setToolTip(tr("anime4k_fill_screen_desc"))
        if hasattr(self, "refresh_anime4k_hotkey_labels"):
            self.refresh_anime4k_hotkey_labels()
        if hasattr(self, "card_ss") and self.card_ss.hdr_label: self.card_ss.hdr_label.setText(tr("anime4k_ss_upscale"))
        if hasattr(self, "anime4k_ss_cb"):
            self.anime4k_ss_cb.setText(tr("anime4k_ss_upscale"))
            self.anime4k_ss_cb.setToolTip(tr("anime4k_ss_upscale_desc"))


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to Anime4KPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        if hasattr(self, "anime4k_title_lbl") and self.anime4k_title_lbl:
            self.anime4k_title_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {C['text']}; letter-spacing: 0.5px;")
        self._update_anime4k_btn_theme()

    def refresh_anime4k_hotkey_labels(self):
        try:
            if hasattr(self, "anime4k_launch_btn") and self.anime4k_launch_btn:
                scale_hk = (state.global_binds.get("toggle_anime4k_theater") or "f11").strip()
                if scale_hk:
                    self.anime4k_launch_btn.setText(f"▶ {tr('anime4k_launch_scale')}  [{scale_hk.upper()}]")
                else:
                    self.anime4k_launch_btn.setText(f"▶ {tr('anime4k_launch_scale')}")
                self.anime4k_launch_btn.setToolTip(tr("anime4k_scale_desc"))
            if hasattr(self, "anime4k_ss_info") and self.anime4k_ss_info:
                ss_key = (state.global_binds.get("take_screenshot") or "SCROLL LOCK").strip()
                if ss_key:
                    self.anime4k_ss_info.setText(tr("anime4k_ss_info", key=ss_key.upper()))
                else:
                    self.anime4k_ss_info.setText(tr("anime4k_ss_info", key=tr("not_bound")))
        except Exception:
            pass

    def _update_anime4k_gpu_badge(self):
        pass

    def _update_anime4k_btn_theme(self):
        try:
            if hasattr(self, "anime4k_launch_btn") and self.anime4k_launch_btn:
                self.anime4k_launch_btn.setStyleSheet(f"""
                    QPushButton#Anime4kLaunchBtn {{
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C['accent']}, stop:1 {C['accent_hover']});
                        color: #ffffff;
                        font-weight: bold;
                        font-size: 13px;
                        padding: 10px 18px;
                        border-radius: 8px;
                        border: 1px solid {C['accent_hover']};
                    }}
                    QPushButton#Anime4kLaunchBtn:hover {{
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C['accent_hover']}, stop:1 {C['accent']});
                        border-color: {C['accent_hover']};
                    }}
                    QPushButton#Anime4kLaunchBtn:pressed {{
                        background: {C['accent']};
                    }}
                """)
        except Exception:
            pass

    def populate_anime4k_windows(self):
        try:
            from core.pyanime4k_service import get_window_list
            if not hasattr(self, 'anime4k_window_combo'):
                return
            self.anime4k_window_combo.blockSignals(True)
            self.anime4k_window_combo.clear()
            self.anime4k_window_combo.addItem(tr("anime4k_select_placeholder"), 0)

            windows = get_window_list()
            target_hwnd = getattr(state, "anime4k_target_hwnd", None)
            target_title = getattr(state, "anime4k_target_title", "")
            target_idx = 0

            for idx, (hwnd, title) in enumerate(windows, start=1):
                disp = title if len(title) <= 55 else title[:52] + "..."
                self.anime4k_window_combo.addItem(disp, hwnd)
                if (target_hwnd and hwnd == target_hwnd) or (target_title and target_title == title):
                    target_idx = idx
                    state.anime4k_target_hwnd = hwnd
                    state.anime4k_target_title = title

            self.anime4k_window_combo.setCurrentIndex(target_idx)
            self.anime4k_window_combo.blockSignals(False)
        except Exception as e:
            log_sys(f"[ERROR] [Anime4K] Failed to populate windows: {e}")

    def on_anime4k_window_changed(self, idx):
        hwnd = self.anime4k_window_combo.itemData(idx)
        title = self.anime4k_window_combo.currentText()
        if hwnd and hwnd != 0:
            state.anime4k_target_hwnd = hwnd
            state.anime4k_target_title = title
            log_sys(f"[INFO] [Anime4K] Target window selected: {title} ({hex(hwnd)})")
        else:
            state.anime4k_target_hwnd = None
            state.anime4k_target_title = ""
            log_sys("[INFO] [Anime4K] Target window cleared.")
        config.save_config()

    def on_anime4k_enable_changed(self, state_val):
        state.anime4k_enabled = (state_val == Qt.Checked.value or state_val == True or state_val == 2)
        config.save_config()
        log_sys(f"[INFO] [Anime4K] Enabled: {state.anime4k_enabled}")

    def on_anime4k_fill_changed(self, state_val):
        state.anime4k_fill_screen = (state_val == Qt.Checked.value or state_val == True or state_val == 2)
        config.save_config()
        log_sys(f"[INFO] [Anime4K] Fill screen mode: {state.anime4k_fill_screen}")
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie(fill_screen=state.anime4k_fill_screen)
        except Exception:
            pass

    def on_anime4k_ss_changed(self, state_val):
        state.anime4k_screenshot_upscale = (state_val == Qt.Checked.value or state_val == True or state_val == 2)
        config.save_config()
        log_sys(f"[INFO] [Anime4K] Screenshot Upscale: {state.anime4k_screenshot_upscale}")

    def on_anime4k_mode_changed(self, idx):
        model = self.anime4k_mode_combo.itemData(idx)
        if model:
            state.anime4k_model = model
            config.save_config()
            try:
                import core.anime4k_service as a4k
                a4k.configure_magpie(model_name=model)
            except Exception:
                pass
            log_sys(f"[INFO] [Anime4K] Model changed to: {model}")

    def on_anime4k_fps_changed(self, idx):
        fps_val = self.anime4k_fps_combo.itemData(idx)
        if fps_val is None:
            fps_val = 0
        state.anime4k_fps_limit = int(fps_val)
        import config
        config.save_config()
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie(fps_limit=state.anime4k_fps_limit)
        except Exception as e:
            log_sys(f"[WARN] [Anime4K] Failed to apply FPS limit: {e}")
        fps_str = f"{state.anime4k_fps_limit} FPS" if state.anime4k_fps_limit > 0 else "Unlimited"
        log_sys(f"[INFO] [Anime4K] FPS Limiter set to: {fps_str}")

    def launch_anime4k_scale(self):
        try:
            import time
            import core.anime4k_service as a4k

            now = time.time()
            if hasattr(self, "_last_scale_launch_time") and now - self._last_scale_launch_time < 0.7:
                return
            self._last_scale_launch_time = now

            if a4k.is_magpie_scaling():
                a4k.toggle_magpie_scale(None)
                return

            babil_hwnd = int(self.winId()) if hasattr(self, 'winId') else 0
            target_hwnd = None

            # 1. Read directly from dropdown if available
            if hasattr(self, "anime4k_window_combo"):
                combo_hwnd = self.anime4k_window_combo.currentData()
                if combo_hwnd and ctypes.windll.user32.IsWindow(combo_hwnd):
                    target_hwnd = combo_hwnd

            # 2. Fallback to state
            if not target_hwnd or not ctypes.windll.user32.IsWindow(target_hwnd):
                saved_hwnd = getattr(state, "anime4k_target_hwnd", None)
                if saved_hwnd and ctypes.windll.user32.IsWindow(saved_hwnd):
                    target_hwnd = saved_hwnd

            # 3. Fallback to current foreground window
            if not target_hwnd or not ctypes.windll.user32.IsWindow(target_hwnd):
                fg = ctypes.windll.user32.GetForegroundWindow()
                if fg and fg != babil_hwnd and ctypes.windll.user32.IsWindow(fg):
                    target_hwnd = fg

            if not target_hwnd or not ctypes.windll.user32.IsWindow(target_hwnd):
                if hasattr(state, "overlay_instance") and state.overlay_instance:
                    state.ui_queue.put(lambda: state.overlay_instance.show_message("Lütfen önce hedef oyun penceresini seçin!"))
                log_sys("[WARN] [Anime4K] No game window selected to scale.")
                return

            state.anime4k_target_hwnd = target_hwnd
            a4k.toggle_magpie_scale(target_hwnd)
        except Exception as e:
            log_sys(f"[ERROR] [Anime4K] Launch scaling failed: {e}")

