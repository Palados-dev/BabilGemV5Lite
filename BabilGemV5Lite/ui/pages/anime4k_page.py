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
    toggle_auto_hide, toggle_bg_clean, toggle_input_lock, toggle_auto_mode,
    trigger_borderless_fullscreen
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

    @staticmethod
    def _normalize_upscale_model(model_name):
        """Maps legacy pyanime4k model identifiers onto active Magpie/ScaleForce keys."""
        import core.anime4k_service as a4k
        return a4k.normalize_model_key(model_name)

    def _populate_profile_combo(self, selected_profile):
        """Populates quality profile dropdown without triggering change signals."""
        import core.anime4k_service as a4k
        combo = getattr(self, "upscale_profile_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        combo.clear()
        for prof in a4k.get_upscale_profiles():
            combo.addItem(tr(f"upscale_profile_{prof}"), prof)
            combo.setItemData(combo.count() - 1, tr(f"tt_upscale_profile_{prof}"), Qt.ToolTipRole)
        idx = combo.findData(selected_profile)
        combo.setCurrentIndex(idx if idx >= 0 else 1)
        combo.blockSignals(False)

    def _populate_family_combo(self, selected_family, include_auto=True):
        """Populates upscale engine selector without triggering change signals."""
        import core.anime4k_service as a4k
        combo = getattr(self, "anime4k_family_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        combo.clear()
        for fam in a4k.get_upscale_engine_modes(include_auto=include_auto):
            combo.addItem(tr(f"upscale_family_{fam}"), fam)
            combo.setItemData(combo.count() - 1, tr(f"tt_upscale_family_{fam}"), Qt.ToolTipRole)
        idx = combo.findData(selected_family)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _populate_mode_combo(self, selected_model, family=None):
        """Populates upscale model variant dropdown for the active engine family."""
        import core.anime4k_service as a4k
        combo = getattr(self, "anime4k_mode_combo", None)
        if combo is None:
            return
        target_family = family or a4k.get_family_for_model(selected_model)
        models = a4k.get_models_for_family(target_family)
        combo.blockSignals(True)
        combo.clear()
        for entry in models:
            combo.addItem(tr(entry["locale_key"]), entry["key"])
            combo.setItemData(combo.count() - 1, tr(f"tt_{entry['locale_key']}"), Qt.ToolTipRole)
        idx = combo.findData(selected_model)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _populate_resampler_combo(self, selected_resampler):
        """Populates final resampling filter options without triggering change signals."""
        combo = getattr(self, "upscale_resampler_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        combo.clear()
        for r_key in ("bicubic", "lanczos", "jinc", "bilinear"):
            combo.addItem(tr(f"upscale_resampler_{r_key}"), r_key)
            combo.setItemData(combo.count() - 1, tr(f"tt_upscale_resampler_{r_key}"), Qt.ToolTipRole)
        idx = combo.findData(selected_resampler)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    _FPS_MIN = 20
    _FPS_MAX_LIMITED = 144
    _FPS_UNLIMITED_TICK = 145

    @classmethod
    def _fps_limit_to_slider(cls, fps_limit):
        """Maps stored FPS limit (0 = unlimited, 20..144 = cap) onto slider range."""
        try:
            val = int(fps_limit)
        except Exception:
            val = 0
        if val <= 0 or val > cls._FPS_MAX_LIMITED:
            return cls._FPS_UNLIMITED_TICK
        return max(cls._FPS_MIN, val)

    @classmethod
    def _slider_to_fps_limit(cls, slider_val):
        """Converts slider position to Magpie FPS limit (values > 144 map to 0 = unlimited)."""
        val = int(slider_val)
        if val > cls._FPS_MAX_LIMITED:
            return 0
        return max(cls._FPS_MIN, val)

    def _update_fps_val_label(self, fps_limit=None):
        """Updates the right-aligned FPS value badge next to the FPS slider."""
        lbl = getattr(self, "anime4k_fps_val_lbl", None)
        if lbl is None:
            return
        if fps_limit is None:
            fps_limit = getattr(state, "anime4k_fps_limit", 0)
        try:
            fps_val = int(fps_limit)
        except Exception:
            fps_val = 0
        if fps_val <= 0 or fps_val > self._FPS_MAX_LIMITED:
            lbl.setText(tr("anime4k_fps_unlimited_short"))
        else:
            lbl.setText(f"{fps_val} FPS")

    def _apply_active_upscale_preset(self, save=True):
        """Resolves and applies the active quality profile + engine preset."""
        import core.anime4k_service as a4k

        profile = str(getattr(state, "upscale_profile", "good") or "good").strip().lower()
        engine_mode = str(getattr(state, "upscale_engine_mode", "auto") or "auto").strip().lower()
        cunny_dn = bool(getattr(state, "upscale_cunny_denoise", False))
        a4k_480p = bool(getattr(state, "upscale_anime4k_480p", False))

        preset = a4k.resolve_upscale_preset(
            profile,
            engine_mode,
            cunny_denoise=cunny_dn,
            anime4k_480p=a4k_480p,
        )
        if preset is None:
            self._sync_upscale_controls_state()
            return

        state.anime4k_model = preset["model"]
        state.upscale_resampler = preset["resampler"]
        state.upscale_cas_enabled = bool(preset["cas_enabled"])
        state.upscale_cas_sharpness = float(preset["cas_sharpness"])
        state.upscale_scaleforce_2x = bool(preset["use_2x_scaleforce"])

        # Keep hidden manual widgets synchronized so switching to Manual starts from this preset.
        real_family = a4k.get_family_for_model(state.anime4k_model)
        self._populate_mode_combo(state.anime4k_model, family=real_family)
        self._populate_resampler_combo(state.upscale_resampler)
        if hasattr(self, "upscale_cas_cb"):
            self.upscale_cas_cb.blockSignals(True)
            self.upscale_cas_cb.setChecked(state.upscale_cas_enabled)
            self.upscale_cas_cb.blockSignals(False)
        if hasattr(self, "upscale_cas_slider"):
            self.upscale_cas_slider.blockSignals(True)
            self.upscale_cas_slider.setValue(int(round(state.upscale_cas_sharpness * 100)))
            self.upscale_cas_slider.blockSignals(False)

        if save:
            config.save_config()
            try:
                a4k.configure_magpie(
                    model_name=state.anime4k_model,
                    resampler=state.upscale_resampler,
                    cas_enabled=state.upscale_cas_enabled,
                    cas_sharpness=state.upscale_cas_sharpness,
                    scaleforce_2x=state.upscale_scaleforce_2x,
                )
            except Exception:
                pass
            log_sys(
                f"[INFO] [Upscale] Profile applied: {profile}/{engine_mode} -> "
                f"{state.anime4k_model} ({state.upscale_resampler})"
            )

        self._sync_upscale_controls_state()

    def _sync_upscale_controls_state(self):
        """Updates preset/manual visibility, resampler/CAS enable states, and pipeline summary."""
        import core.anime4k_service as a4k

        profile = str(getattr(state, "upscale_profile", "good") or "good").strip().lower()
        if profile not in a4k.UPSCALE_PROFILES:
            profile = "good"
        is_manual = (profile == "manual")

        engine_mode = str(getattr(state, "upscale_engine_mode", "auto") or "auto").strip().lower()
        if engine_mode not in a4k.UPSCALE_ENGINE_MODES:
            engine_mode = "auto"

        show_cunny_dn = (not is_manual) and (engine_mode == "cunny")
        show_a4k_480p = (not is_manual) and (engine_mode == "anime4k")

        if hasattr(self, "upscale_preset_opts_box"):
            self.upscale_preset_opts_box.setVisible(show_cunny_dn or show_a4k_480p)
        if hasattr(self, "upscale_cunny_denoise_cb"):
            self.upscale_cunny_denoise_cb.setVisible(show_cunny_dn)
        if hasattr(self, "upscale_anime4k_480p_cb"):
            self.upscale_anime4k_480p_cb.setVisible(show_a4k_480p)
        if hasattr(self, "upscale_manual_container"):
            self.upscale_manual_container.setVisible(is_manual)

        if is_manual and hasattr(self, "anime4k_mode_combo"):
            model_key = self.anime4k_mode_combo.currentData() or getattr(state, "anime4k_model", "cunny2-4x24")
        else:
            model_key = getattr(state, "anime4k_model", "cunny2-4x24")
        entry = a4k.get_model_entry(model_key)
        is_direct = bool(entry.get("direct_scale", False))
        force_cas = bool(entry.get("force_cas", False))

        resampler = getattr(state, "upscale_resampler", "lanczos")
        cas_enabled = bool(getattr(state, "upscale_cas_enabled", False))
        cas_sharp = float(getattr(state, "upscale_cas_sharpness", 0.35))
        sf_2x = bool(getattr(state, "upscale_scaleforce_2x", False))

        if hasattr(self, "upscale_resampler_combo"):
            self.upscale_resampler_combo.setEnabled(not is_direct)

        if hasattr(self, "upscale_cas_cb"):
            self.upscale_cas_cb.blockSignals(True)
            if is_direct:
                self.upscale_cas_cb.setChecked(force_cas)
                self.upscale_cas_cb.setEnabled(False)
            else:
                self.upscale_cas_cb.setChecked(cas_enabled)
                self.upscale_cas_cb.setEnabled(True)
            self.upscale_cas_cb.blockSignals(False)

        cas_active_for_slider = (force_cas if is_direct else cas_enabled)
        if hasattr(self, "upscale_cas_slider"):
            self.upscale_cas_slider.setEnabled(cas_active_for_slider)
        if hasattr(self, "upscale_cas_val_lbl"):
            self.upscale_cas_val_lbl.setEnabled(cas_active_for_slider)
            self.upscale_cas_val_lbl.setText(f"{int(round(cas_sharp * 100))}%")

        if hasattr(self, "upscale_pipeline_lbl"):
            chain = a4k.get_model_pipeline_summary(
                model_key,
                resampler=resampler,
                cas_enabled=cas_enabled,
                cas_sharpness=cas_sharp,
                scaleforce_2x=sf_2x,
            )
            gpu_lbl = tr(f"upscale_gpu_{entry.get('gpu_tier', 'medium')}")
            self.upscale_pipeline_lbl.setText(
                f"{tr('upscale_pipeline_prefix')}: {chain}  •  {gpu_lbl}"
            )

        resampler_tt = (
            tr("upscale_resampler_direct_note")
            if is_direct
            else tr(f"tt_upscale_resampler_{resampler}")
        )
        family_tt_key = entry["family"] if is_manual else engine_mode
        tooltip_targets = [
            (("anime4k_win_lbl", "anime4k_window_combo"), tr("tt_upscale_window")),
            (("upscale_profile_lbl",), tr("tt_upscale_profile")),
            (("upscale_profile_combo",), tr(f"tt_upscale_profile_{profile}")),
            (("upscale_engine_lbl",), tr("tt_upscale_engine")),
            (("anime4k_family_combo",), tr(f"tt_upscale_family_{family_tt_key}")),
            (("upscale_cunny_denoise_cb",), tr("tt_upscale_cunny_denoise")),
            (("upscale_anime4k_480p_cb",), tr("tt_upscale_anime4k_480p")),
            (("anime4k_mode_lbl", "anime4k_mode_combo"), tr(f"tt_{entry['locale_key']}")),
            (("upscale_pipeline_lbl",), tr("tt_upscale_pipeline")),
            (("upscale_resampler_lbl",), tr("tt_upscale_resampler")),
            (("upscale_resampler_combo",), resampler_tt),
            (("upscale_cas_cb", "upscale_cas_slider", "upscale_cas_val_lbl"), tr("tt_upscale_cas")),
            (("anime4k_fps_lbl", "anime4k_fps_slider", "anime4k_fps_val_lbl"), tr("tt_upscale_fps")),
        ]
        for attr_names, tip in tooltip_targets:
            for attr_name in attr_names:
                widget = getattr(self, attr_name, None)
                if widget is not None:
                    widget.setToolTip(tip)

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

        # Resolve initial preset vs manual configuration in memory.
        import core.anime4k_service as a4k

        curr_profile = str(getattr(state, "upscale_profile", "good") or "good").strip().lower()
        if curr_profile not in a4k.UPSCALE_PROFILES:
            curr_profile = "good"
        state.upscale_profile = curr_profile

        curr_engine_mode = str(getattr(state, "upscale_engine_mode", "auto") or "auto").strip().lower()
        if curr_engine_mode not in a4k.UPSCALE_ENGINE_MODES:
            curr_engine_mode = "auto"

        curr_cunny_dn = bool(getattr(state, "upscale_cunny_denoise", False))
        curr_a4k_480p = bool(getattr(state, "upscale_anime4k_480p", False))

        curr_model = self._normalize_upscale_model(getattr(state, "anime4k_model", "cunny2-4x24"))
        if curr_profile != "manual":
            preset = a4k.resolve_upscale_preset(
                curr_profile,
                curr_engine_mode,
                cunny_denoise=curr_cunny_dn,
                anime4k_480p=curr_a4k_480p,
            )
            if preset is not None:
                curr_model = preset["model"]
                state.upscale_resampler = preset["resampler"]
                state.upscale_cas_enabled = bool(preset["cas_enabled"])
                state.upscale_cas_sharpness = float(preset["cas_sharpness"])
                state.upscale_scaleforce_2x = bool(preset["use_2x_scaleforce"])
        else:
            state.upscale_scaleforce_2x = False
            if curr_engine_mode == "auto":
                curr_engine_mode = a4k.get_family_for_model(curr_model)

        state.anime4k_model = curr_model
        state.upscale_engine_mode = curr_engine_mode
        curr_family = a4k.get_family_for_model(curr_model)

        # Row 2: Quality Profile Selection
        profile_box = QWidget()
        profile_layout = QHBoxLayout(profile_box)
        profile_layout.setContentsMargins(0, 0, 0, 0)
        profile_layout.setSpacing(8)

        self.upscale_profile_lbl = QLabel(tr("upscale_profile_label") + ":")
        self.upscale_profile_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        profile_layout.addWidget(self.upscale_profile_lbl)

        self.upscale_profile_combo = QComboBox()
        self.upscale_profile_combo.setStyleSheet("min-height: 28px;")
        self._populate_profile_combo(curr_profile)
        self.upscale_profile_combo.currentIndexChanged.connect(self.on_upscale_profile_changed)
        profile_layout.addWidget(self.upscale_profile_combo, 1)

        self.card_scale.body_layout.addWidget(profile_box)

        # Row 3: Upscale Engine Selection
        fam_box = QWidget()
        fam_layout = QHBoxLayout(fam_box)
        fam_layout.setContentsMargins(0, 0, 0, 0)
        fam_layout.setSpacing(8)

        self.upscale_engine_lbl = QLabel(tr("upscale_engine_label") + ":")
        self.upscale_engine_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        fam_layout.addWidget(self.upscale_engine_lbl)

        self.anime4k_family_combo = QComboBox()
        self.anime4k_family_combo.setStyleSheet("min-height: 28px;")
        self._populate_family_combo(curr_engine_mode, include_auto=(curr_profile != "manual"))
        self.anime4k_family_combo.currentIndexChanged.connect(self.on_upscale_family_changed)
        fam_layout.addWidget(self.anime4k_family_combo, 1)

        self.card_scale.body_layout.addWidget(fam_box)

        # Row 3a: Conditional engine-specific preset options (Denoise for CuNNy v1, 480p GAN for Anime4K)
        self.upscale_preset_opts_box = QWidget()
        opts_layout = QVBoxLayout(self.upscale_preset_opts_box)
        opts_layout.setContentsMargins(148, 0, 0, 0)
        opts_layout.setSpacing(4)

        self.upscale_cunny_denoise_cb = QCheckBox(tr("upscale_cunny_denoise_cb"))
        self.upscale_cunny_denoise_cb.setChecked(curr_cunny_dn)
        self.upscale_cunny_denoise_cb.stateChanged.connect(self.on_upscale_cunny_denoise_changed)
        opts_layout.addWidget(self.upscale_cunny_denoise_cb)

        self.upscale_anime4k_480p_cb = QCheckBox(tr("upscale_anime4k_480p_cb"))
        self.upscale_anime4k_480p_cb.setChecked(curr_a4k_480p)
        self.upscale_anime4k_480p_cb.stateChanged.connect(self.on_upscale_anime4k_480p_changed)
        opts_layout.addWidget(self.upscale_anime4k_480p_cb)

        self.card_scale.body_layout.addWidget(self.upscale_preset_opts_box)

        # Row 4: Manual Advanced Controls Container (hidden unless profile == "manual")
        self.upscale_manual_container = QWidget()
        manual_layout = QVBoxLayout(self.upscale_manual_container)
        manual_layout.setContentsMargins(0, 0, 0, 0)
        manual_layout.setSpacing(self.card_scale.body_layout.spacing())

        # Row 4a: Model Variant Selection
        mode_box = QWidget()
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(8)

        self.anime4k_mode_lbl = QLabel(tr("anime4k_mode_label") + ":")
        self.anime4k_mode_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        mode_layout.addWidget(self.anime4k_mode_lbl)

        self.anime4k_mode_combo = QComboBox()
        self.anime4k_mode_combo.setStyleSheet("min-height: 28px;")
        self._populate_mode_combo(curr_model, family=curr_family)
        self.anime4k_mode_combo.currentIndexChanged.connect(self.on_anime4k_mode_changed)
        mode_layout.addWidget(self.anime4k_mode_combo, 1)

        manual_layout.addWidget(mode_box)

        # Row 4b: Final Resampler Selection
        res_box = QWidget()
        res_layout = QHBoxLayout(res_box)
        res_layout.setContentsMargins(0, 0, 0, 0)
        res_layout.setSpacing(8)

        self.upscale_resampler_lbl = QLabel(tr("upscale_resampler_label") + ":")
        self.upscale_resampler_lbl.setStyleSheet("font-weight: bold; min-width: 140px;")
        res_layout.addWidget(self.upscale_resampler_lbl)

        self.upscale_resampler_combo = QComboBox()
        self.upscale_resampler_combo.setStyleSheet("min-height: 28px;")
        curr_resampler = getattr(state, "upscale_resampler", "lanczos")
        self._populate_resampler_combo(curr_resampler)
        self.upscale_resampler_combo.currentIndexChanged.connect(self.on_upscale_resampler_changed)
        res_layout.addWidget(self.upscale_resampler_combo, 1)

        manual_layout.addWidget(res_box)

        # Row 4c: CAS Sharpening Checkbox & Strength Slider
        cas_box = QWidget()
        cas_layout = QHBoxLayout(cas_box)
        cas_layout.setContentsMargins(0, 0, 0, 0)
        cas_layout.setSpacing(8)

        self.upscale_cas_cb = QCheckBox(tr("upscale_cas_enable"))
        self.upscale_cas_cb.setStyleSheet("min-width: 140px;")
        self.upscale_cas_cb.setChecked(bool(getattr(state, "upscale_cas_enabled", False)))
        self.upscale_cas_cb.stateChanged.connect(self.on_upscale_cas_changed)
        cas_layout.addWidget(self.upscale_cas_cb)

        self.upscale_cas_slider = QSlider(Qt.Horizontal)
        self.upscale_cas_slider.setRange(0, 100)
        self.upscale_cas_slider.setValue(int(round(float(getattr(state, "upscale_cas_sharpness", 0.35)) * 100)))
        self.upscale_cas_slider.valueChanged.connect(self.on_upscale_cas_changed)
        cas_layout.addWidget(self.upscale_cas_slider, 1)

        self.upscale_cas_val_lbl = QLabel(f"{self.upscale_cas_slider.value()}%")
        self.upscale_cas_val_lbl.setStyleSheet("font-weight: bold; min-width: 40px;")
        self.upscale_cas_val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        cas_layout.addWidget(self.upscale_cas_val_lbl)

        manual_layout.addWidget(cas_box)
        self.card_scale.body_layout.addWidget(self.upscale_manual_container)

        # Row 5: Pipeline & GPU Load Info Label (always visible in both preset and manual modes)
        self.upscale_pipeline_lbl = QLabel("")
        self.upscale_pipeline_lbl.setWordWrap(True)
        self.upscale_pipeline_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; padding-left: 148px;")
        self.card_scale.body_layout.addWidget(self.upscale_pipeline_lbl)

        # Row 6: Frame Rate Limiter (FPS)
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

        self.anime4k_fps_slider = QSlider(Qt.Horizontal)
        self.anime4k_fps_slider.setRange(self._FPS_MIN, self._FPS_UNLIMITED_TICK)
        self.anime4k_fps_slider.setSingleStep(1)
        self.anime4k_fps_slider.setPageStep(10)
        curr_fps = getattr(state, "anime4k_fps_limit", 0)
        self.anime4k_fps_slider.setValue(self._fps_limit_to_slider(curr_fps))
        self.anime4k_fps_slider.valueChanged.connect(self.on_anime4k_fps_changed)
        fps_layout.addWidget(self.anime4k_fps_slider, 1)

        self.anime4k_fps_val_lbl = QLabel("")
        self.anime4k_fps_val_lbl.setStyleSheet("font-weight: bold; min-width: 76px;")
        self.anime4k_fps_val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._update_fps_val_label(curr_fps)
        fps_layout.addWidget(self.anime4k_fps_val_lbl)

        fps_vlayout.addWidget(fps_box)

        self.card_scale.body_layout.addWidget(fps_container)

        self._sync_upscale_controls_state()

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

        # Card 2: Borderless Fullscreen Mode
        self.card_borderless = self._card(scroll_content, tr("borderless_card_title"))

        self.borderless_desc_lbl = QLabel(tr("borderless_desc"))
        self.borderless_desc_lbl.setWordWrap(True)
        self.card_borderless.body_layout.addWidget(self.borderless_desc_lbl)

        bl_hk_row = QHBoxLayout()
        bl_hk_row.setContentsMargins(0, 0, 0, 0)
        bl_hk_row.setSpacing(8)

        self.borderless_shortcut_lbl = QLabel(tr("borderless_shortcut_lbl"))
        self.borderless_shortcut_lbl.setStyleSheet("font-size: 11.5px; font-weight: bold;")
        bl_hk_row.addWidget(self.borderless_shortcut_lbl)

        self.borderless_shortcut_btn = QPushButton("")
        self.borderless_shortcut_btn.setCursor(Qt.PointingHandCursor)
        self.borderless_shortcut_btn.clicked.connect(self.on_borderless_shortcut_clicked)
        bl_hk_row.addWidget(self.borderless_shortcut_btn)

        self.borderless_shortcut_clear_btn = QPushButton("✕")
        self.borderless_shortcut_clear_btn.setFixedWidth(30)
        self.borderless_shortcut_clear_btn.setToolTip(tr("borderless_shortcut_clear_tt"))
        self.borderless_shortcut_clear_btn.setCursor(Qt.PointingHandCursor)
        self.borderless_shortcut_clear_btn.clicked.connect(self.on_borderless_shortcut_cleared)
        bl_hk_row.addWidget(self.borderless_shortcut_clear_btn)

        bl_hk_row.addStretch()
        self.card_borderless.body_layout.addLayout(bl_hk_row)

        self.borderless_toggle_btn = QPushButton("")
        self.borderless_toggle_btn.setObjectName("BorderlessToggleBtn")
        self.borderless_toggle_btn.setToolTip(tr("action_toggle_borderless_fullscreen_desc"))
        self.borderless_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.borderless_toggle_btn.clicked.connect(self.toggle_borderless_fullscreen_action)
        self._update_borderless_btn_theme()
        self.card_borderless.body_layout.addWidget(self.borderless_toggle_btn)

        scroll_layout.addWidget(self.card_borderless)

        # Card 3: AI Screenshot Upscale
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
        if hasattr(self, "upscale_profile_lbl"): self.upscale_profile_lbl.setText(tr("upscale_profile_label") + ":")
        if hasattr(self, "upscale_profile_combo"):
            curr_profile = getattr(state, "upscale_profile", "good")
            self._populate_profile_combo(curr_profile)
        if hasattr(self, "upscale_engine_lbl"): self.upscale_engine_lbl.setText(tr("upscale_engine_label") + ":")
        if hasattr(self, "upscale_cunny_denoise_cb"): self.upscale_cunny_denoise_cb.setText(tr("upscale_cunny_denoise_cb"))
        if hasattr(self, "upscale_anime4k_480p_cb"): self.upscale_anime4k_480p_cb.setText(tr("upscale_anime4k_480p_cb"))
        if hasattr(self, "anime4k_mode_lbl"): self.anime4k_mode_lbl.setText(tr("anime4k_mode_label") + ":")
        if hasattr(self, "anime4k_mode_combo") and hasattr(self, "anime4k_family_combo"):
            curr_profile = getattr(state, "upscale_profile", "good")
            is_manual = (curr_profile == "manual")
            curr_model = self._normalize_upscale_model(getattr(state, "anime4k_model", "cunny2-4x24"))
            import core.anime4k_service as a4k
            curr_family = a4k.get_family_for_model(curr_model)
            curr_engine_mode = getattr(state, "upscale_engine_mode", "auto")
            if is_manual and curr_engine_mode == "auto":
                curr_engine_mode = curr_family
            self._populate_family_combo(curr_engine_mode, include_auto=(not is_manual))
            self._populate_mode_combo(curr_model, family=curr_family)
        if hasattr(self, "upscale_resampler_lbl"): self.upscale_resampler_lbl.setText(tr("upscale_resampler_label") + ":")
        if hasattr(self, "upscale_resampler_combo"):
            curr_resampler = getattr(state, "upscale_resampler", "lanczos")
            self._populate_resampler_combo(curr_resampler)
        if hasattr(self, "upscale_cas_cb"): self.upscale_cas_cb.setText(tr("upscale_cas_enable"))
        if hasattr(self, "anime4k_fps_lbl"): self.anime4k_fps_lbl.setText(tr("anime4k_fps_label") + ":")
        self._update_fps_val_label()
        self._sync_upscale_controls_state()

        if hasattr(self, "anime4k_fill_cb"):
            self.anime4k_fill_cb.setText(tr("anime4k_fill_screen"))
            self.anime4k_fill_cb.setToolTip(tr("anime4k_fill_screen_desc"))
        if hasattr(self, "card_borderless") and self.card_borderless.hdr_label:
            self.card_borderless.hdr_label.setText(tr("borderless_card_title"))
        if hasattr(self, "borderless_desc_lbl"):
            self.borderless_desc_lbl.setText(tr("borderless_desc"))
        if hasattr(self, "borderless_shortcut_lbl"):
            self.borderless_shortcut_lbl.setText(tr("borderless_shortcut_lbl"))
        if hasattr(self, "borderless_shortcut_clear_btn"):
            self.borderless_shortcut_clear_btn.setToolTip(tr("borderless_shortcut_clear_tt"))
        if hasattr(self, "borderless_toggle_btn"):
            self.borderless_toggle_btn.setToolTip(tr("action_toggle_borderless_fullscreen_desc"))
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
        if hasattr(self, "upscale_pipeline_lbl") and self.upscale_pipeline_lbl:
            self.upscale_pipeline_lbl.setStyleSheet(
                f"color: {C.get('text_dim', '#94a3b8')}; font-size: 11px; padding-left: 148px;"
            )
        if hasattr(self, "upscale_cas_val_lbl") and self.upscale_cas_val_lbl:
            self.upscale_cas_val_lbl.setStyleSheet(
                f"font-weight: bold; color: {C.get('text', '#f1eafc')}; min-width: 40px;"
            )
        if hasattr(self, "anime4k_fps_val_lbl") and self.anime4k_fps_val_lbl:
            self.anime4k_fps_val_lbl.setStyleSheet(
                f"font-weight: bold; color: {C.get('text', '#f1eafc')}; min-width: 76px;"
            )
        self._update_anime4k_btn_theme()
        self._update_borderless_btn_theme(theme_C=C)

    def refresh_anime4k_hotkey_labels(self):
        try:
            if hasattr(self, "anime4k_launch_btn") and self.anime4k_launch_btn:
                scale_hk = (state.global_binds.get("toggle_anime4k_theater") or "f11").strip()
                if scale_hk:
                    self.anime4k_launch_btn.setText(f"▶ {tr('anime4k_launch_scale')}  [{scale_hk.upper()}]")
                else:
                    self.anime4k_launch_btn.setText(f"▶ {tr('anime4k_launch_scale')}")
                self.anime4k_launch_btn.setToolTip(tr("anime4k_scale_desc"))
            bl_hk = (state.global_binds.get("toggle_borderless_fullscreen") or "").strip()
            disp_bl = get_key_display_name(bl_hk) if bl_hk else tr("not_bound")
            if hasattr(self, "borderless_shortcut_btn") and self.borderless_shortcut_btn:
                self.borderless_shortcut_btn.setText(tr("borderless_shortcut_btn", key=disp_bl))
            if hasattr(self, "borderless_toggle_btn") and self.borderless_toggle_btn:
                if bl_hk:
                    self.borderless_toggle_btn.setText(f"⛶ {tr('borderless_btn_toggle')}  [{disp_bl}]")
                else:
                    self.borderless_toggle_btn.setText(f"⛶ {tr('borderless_btn_toggle')}")
                self.borderless_toggle_btn.setToolTip(tr("action_toggle_borderless_fullscreen_desc"))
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

    def _update_borderless_btn_theme(self, theme_C=None):
        """Applies active theme colors to the Borderless Fullscreen card widgets."""
        try:
            theme_colors = theme_C or get_current_theme_colors()
            if hasattr(self, "borderless_desc_lbl") and self.borderless_desc_lbl:
                self.borderless_desc_lbl.setStyleSheet(
                    f"color: {theme_colors.get('text_dim', '#94a3b8')}; font-size: 11.5px;"
                )
            if hasattr(self, "borderless_shortcut_btn") and self.borderless_shortcut_btn:
                self.borderless_shortcut_btn.setStyleSheet(
                    f"background-color: {theme_colors.get('input_bg', '#171a1a')}; "
                    f"border: 1px solid {theme_colors.get('border_light', '#60635e')}; "
                    f"color: {theme_colors.get('text', '#f1eafc')}; "
                    f"font-weight: bold; padding: 4px 12px; border-radius: 6px; font-size: 11.5px; min-height: 26px;"
                )
            if hasattr(self, "borderless_shortcut_clear_btn") and self.borderless_shortcut_clear_btn:
                self.borderless_shortcut_clear_btn.setStyleSheet(
                    f"background-color: {theme_colors.get('input_bg', '#171a1a')}; "
                    f"border: 1px solid {theme_colors.get('border', '#333d45')}; "
                    f"color: {theme_colors.get('text_dim', '#94a3b8')}; "
                    f"font-weight: bold; padding: 4px 6px; border-radius: 6px; font-size: 11px; min-height: 26px;"
                )
            if hasattr(self, "borderless_toggle_btn") and self.borderless_toggle_btn:
                self.borderless_toggle_btn.setStyleSheet(f"""
                    QPushButton#BorderlessToggleBtn {{
                        background-color: {theme_colors.get('input_bg', '#171a1a')};
                        color: {theme_colors.get('text', '#f1eafc')};
                        font-weight: bold;
                        font-size: 12.5px;
                        padding: 9px 16px;
                        border-radius: 8px;
                        border: 1px solid {theme_colors.get('accent', '#7c5cfc')};
                    }}
                    QPushButton#BorderlessToggleBtn:hover {{
                        background-color: {theme_colors.get('card_hover', '#2c302d')};
                        border-color: {theme_colors.get('accent_hover', '#a78bfa')};
                    }}
                    QPushButton#BorderlessToggleBtn:pressed {{
                        background-color: {theme_colors.get('accent', '#7c5cfc')};
                        color: #ffffff;
                    }}
                """)
        except Exception:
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

    def on_upscale_profile_changed(self, idx):
        """Handles Quality Profile changes between preset tiers and manual mode."""
        import core.anime4k_service as a4k
        profile = self.upscale_profile_combo.itemData(idx)
        if not profile:
            return
        state.upscale_profile = profile

        if profile == "manual":
            state.upscale_scaleforce_2x = False
            curr_model = self._normalize_upscale_model(getattr(state, "anime4k_model", "cunny2-4x24"))
            state.anime4k_model = curr_model
            real_family = a4k.get_family_for_model(curr_model)
            curr_engine = getattr(state, "upscale_engine_mode", "auto")
            if curr_engine == "auto" or curr_engine not in a4k.UPSCALE_FAMILIES:
                curr_engine = real_family
            state.upscale_engine_mode = curr_engine

            self._populate_family_combo(curr_engine, include_auto=False)
            self._populate_mode_combo(curr_model, family=curr_engine)
            self._populate_resampler_combo(getattr(state, "upscale_resampler", "lanczos"))
            if hasattr(self, "upscale_cas_cb"):
                self.upscale_cas_cb.blockSignals(True)
                self.upscale_cas_cb.setChecked(bool(getattr(state, "upscale_cas_enabled", False)))
                self.upscale_cas_cb.blockSignals(False)
            if hasattr(self, "upscale_cas_slider"):
                self.upscale_cas_slider.blockSignals(True)
                self.upscale_cas_slider.setValue(int(round(float(getattr(state, "upscale_cas_sharpness", 0.35)) * 100)))
                self.upscale_cas_slider.blockSignals(False)
            config.save_config()
            try:
                a4k.configure_magpie(
                    model_name=curr_model,
                    resampler=getattr(state, "upscale_resampler", "lanczos"),
                    cas_enabled=bool(getattr(state, "upscale_cas_enabled", False)),
                    cas_sharpness=float(getattr(state, "upscale_cas_sharpness", 0.35)),
                    scaleforce_2x=False,
                )
            except Exception:
                pass
            self._sync_upscale_controls_state()
            log_sys(f"[INFO] [Upscale] Switched to Manual mode ({curr_model})")
            return

        curr_engine = getattr(state, "upscale_engine_mode", "auto")
        if curr_engine not in a4k.UPSCALE_ENGINE_MODES:
            curr_engine = "auto"
        state.upscale_engine_mode = curr_engine
        self._populate_family_combo(curr_engine, include_auto=True)
        self._apply_active_upscale_preset(save=True)

    def on_upscale_family_changed(self, idx):
        """Handles engine selection changes in both preset and manual modes."""
        import core.anime4k_service as a4k
        engine_mode = self.anime4k_family_combo.itemData(idx)
        if not engine_mode:
            return
        state.upscale_engine_mode = engine_mode

        if getattr(state, "upscale_profile", "good") != "manual":
            self._apply_active_upscale_preset(save=True)
            return

        state.upscale_scaleforce_2x = False
        curr_model = self._normalize_upscale_model(getattr(state, "anime4k_model", "cunny2-4x24"))
        if a4k.get_family_for_model(curr_model) == engine_mode:
            target_model = curr_model
        else:
            target_model = a4k.get_default_model_for_family(engine_mode)
        self._populate_mode_combo(target_model, family=engine_mode)
        state.anime4k_model = target_model
        config.save_config()
        try:
            a4k.configure_magpie(model_name=target_model, scaleforce_2x=False)
        except Exception:
            pass
        self._sync_upscale_controls_state()
        log_sys(f"[INFO] [Upscale] Engine switched to: {engine_mode} ({target_model})")

    def on_upscale_cunny_denoise_changed(self, state_val):
        """Toggles CuNNy v1 -DN preset variants for noisy legacy games."""
        state.upscale_cunny_denoise = (state_val == Qt.Checked.value or state_val == True or state_val == 2)
        if getattr(state, "upscale_profile", "good") != "manual":
            self._apply_active_upscale_preset(save=True)
        else:
            config.save_config()

    def on_upscale_anime4k_480p_changed(self, state_val):
        """Toggles Anime4K 480p GAN preset variants for low-resolution games."""
        state.upscale_anime4k_480p = (state_val == Qt.Checked.value or state_val == True or state_val == 2)
        if getattr(state, "upscale_profile", "good") != "manual":
            self._apply_active_upscale_preset(save=True)
        else:
            config.save_config()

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
            self._sync_upscale_controls_state()
            log_sys(f"[INFO] [Upscale] Model changed to: {model}")

    def on_upscale_resampler_changed(self, idx):
        """Updates Magpie final resampling filter preference."""
        resampler = self.upscale_resampler_combo.itemData(idx)
        if resampler:
            state.upscale_resampler = resampler
            config.save_config()
            try:
                import core.anime4k_service as a4k
                a4k.configure_magpie(resampler=resampler)
            except Exception:
                pass
            self._sync_upscale_controls_state()
            log_sys(f"[INFO] [Upscale] Resampler changed to: {resampler}")

    def on_upscale_cas_changed(self, *_args):
        """Updates CAS sharpening enable flag and strength percentage."""
        if hasattr(self, "upscale_cas_cb") and self.upscale_cas_cb.isEnabled():
            state.upscale_cas_enabled = self.upscale_cas_cb.isChecked()
        if hasattr(self, "upscale_cas_slider"):
            state.upscale_cas_sharpness = round(self.upscale_cas_slider.value() / 100.0, 2)
        config.save_config()
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie(
                cas_enabled=getattr(state, "upscale_cas_enabled", True),
                cas_sharpness=getattr(state, "upscale_cas_sharpness", 0.35),
            )
        except Exception:
            pass
        self._sync_upscale_controls_state()

    def on_anime4k_fps_changed(self, slider_val):
        """Maps continuous FPS slider (20..144 or >144 = Unlimited) to state and Magpie config."""
        fps_limit = self._slider_to_fps_limit(slider_val)
        state.anime4k_fps_limit = fps_limit
        self._update_fps_val_label(fps_limit)
        import config
        config.save_config()
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie(fps_limit=fps_limit)
        except Exception as e:
            log_sys(f"[WARN] [Upscale] Failed to apply FPS limit: {e}")
        fps_str = f"{fps_limit} FPS" if fps_limit > 0 else "Unlimited"
        log_sys(f"[INFO] [Upscale] FPS Limiter set to: {fps_str}")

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

    def on_borderless_shortcut_clicked(self):
        """Starts listening for a new global borderless fullscreen shortcut."""
        self.start_listen_global("toggle_borderless_fullscreen")

    def on_borderless_shortcut_cleared(self):
        """Clears the global borderless fullscreen shortcut."""
        self.clear_global_bind("toggle_borderless_fullscreen")

    def toggle_borderless_fullscreen_action(self):
        """Applies or restores borderless fullscreen on the selected target window."""
        target_hwnd = None
        if hasattr(self, "anime4k_window_combo"):
            combo_hwnd = self.anime4k_window_combo.currentData()
            if combo_hwnd and ctypes.windll.user32.IsWindow(combo_hwnd):
                target_hwnd = int(combo_hwnd)
        if not target_hwnd:
            saved_hwnd = getattr(state, "anime4k_target_hwnd", None)
            if saved_hwnd and ctypes.windll.user32.IsWindow(saved_hwnd):
                target_hwnd = int(saved_hwnd)
        threading.Thread(
            target=trigger_borderless_fullscreen,
            args=(target_hwnd, True),
            daemon=True,
        ).start()

