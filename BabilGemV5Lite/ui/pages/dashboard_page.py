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
Tower of Babel - DashboardPage
Home Dashboard page displaying real-time engine status, active profiles, and quick toggles.
"""


class DashboardPage(BasePage):
    """Home Dashboard page displaying real-time engine status, active profiles, and quick toggles."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self.quick_toggles = {}
        self._build_ui()

    def _build_ui(self):
        page = self
        
        layout = QGridLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)
        
        self.dash_title_lbl = QLabel(tr("dash_title"))
        self.dash_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.dash_title_lbl, 0, 0, 1, 4)
        
        # 1. Engine
        self.card_c1 = self._card(page, tr("card_engine"))
        self.card_c1.setCursor(Qt.PointingHandCursor)
        self.card_c1.setToolTip(tr("tt_engine_card"))
        self.card_c1.mousePressEvent = lambda e: self.toggle_engine_service()
        self.dash_engine_label = QLabel("Google JS")
        self.dash_engine_label.setObjectName("FieldLabel")
        self.card_c1.body_layout.addWidget(self.dash_engine_label)
        
        ef = QWidget()
        ef_layout = QHBoxLayout(ef)
        ef_layout.setContentsMargins(0, 0, 0, 0)
        self.dash_engine_dot = QLabel("●")
        self.dash_engine_dot.setStyleSheet(f"color: {C['green']}; font-size: 14px;")
        self.dash_engine_status = QLabel(tr("status_ready"))
        self.dash_engine_status.setStyleSheet(f"color: {C['green']}; font-size: 12px;")
        ef_layout.addWidget(self.dash_engine_dot)
        ef_layout.addWidget(self.dash_engine_status)
        ef_layout.addStretch()
        self.card_c1.body_layout.addWidget(ef)
        
        self.dash_layout_label = QLabel(tr("dash_layout_mode", mode=tr("pm_dialogue_box")))
        self.dash_layout_label.setObjectName("DescLabel")
        self.dash_layout_label.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; margin-top: 1px;")
        self.card_c1.body_layout.addWidget(self.dash_layout_label)
        
        self.dash_local_vram_btn = QPushButton(tr("dash_btn_load_model"))
        self.dash_local_vram_btn.setObjectName("DashVramToggleBtn")
        self.dash_local_vram_btn.setCursor(Qt.PointingHandCursor)
        self.dash_local_vram_btn.clicked.connect(self.toggle_local_model_vram)
        self.card_c1.body_layout.addWidget(self.dash_local_vram_btn)
        self.dash_local_vram_btn.setVisible(False)
        
        # Recommendation Widget for Fast API / Translators engines
        self.dash_rec_widget = QWidget()
        rec_layout = QVBoxLayout(self.dash_rec_widget)
        rec_layout.setContentsMargins(0, 3, 0, 0)
        rec_layout.setSpacing(3)
        
        self.dash_rec_tip = QLabel(tr("layout_rec_tip"))
        self.dash_rec_tip.setWordWrap(True)
        self.dash_rec_tip.setStyleSheet(f"color: {C['yellow']}; font-size: 10px; font-weight: 500;")
        rec_layout.addWidget(self.dash_rec_tip)
        
        self.dash_rec_btn = QPushButton(tr("btn_switch_fluid"))
        self.dash_rec_btn.setObjectName("ToggleBtn")
        self.dash_rec_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['input_bg']};
                color: {C['yellow']};
                border: 1px solid {C['yellow']};
                border-radius: 6px;
                padding: 2px 6px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {C['yellow']};
                color: {C['bg']};
            }}
        """)
        self.dash_rec_btn.setCursor(Qt.PointingHandCursor)
        self.dash_rec_btn.clicked.connect(self.switch_to_fluid_split)
        rec_layout.addWidget(self.dash_rec_btn)
        
        self.card_c1.body_layout.addWidget(self.dash_rec_widget)
        self.dash_rec_widget.setVisible(False)
        layout.addWidget(self.card_c1, 1, 0)
        
        # 2. Profile
        self.card_c2 = self._card(page, tr("card_profile"))
        self.card_c2.setCursor(Qt.PointingHandCursor)
        self.card_c2.setToolTip(tr("tt_profile_card"))
        self.card_c2.mousePressEvent = lambda e: self.show_profile_details_modal()
        
        prof_f = QWidget()
        prof_layout = QHBoxLayout(prof_f)
        prof_layout.setContentsMargins(0, 0, 0, 0)
        self.dash_profile_label = QLabel("Profile 1")
        self.dash_profile_label.setObjectName("FieldLabel")

        prof_layout.addWidget(self.dash_profile_label)
        
        self.dash_minimap = MinimapCanvas()
        prof_layout.addStretch()
        prof_layout.addWidget(self.dash_minimap)
        self.card_c2.body_layout.addWidget(prof_f)
        
        self.dash_region_label = QLabel(tr("region_not_set"))
        self.dash_region_label.setObjectName("DescLabel")
        self.card_c2.body_layout.addWidget(self.dash_region_label)
        layout.addWidget(self.card_c2, 1, 1)
        
        # 3. OCR
        self.card_c3 = self._card(page, tr("card_ocr"))
        self.card_c3.setCursor(Qt.PointingHandCursor)
        self.card_c3.setToolTip(tr("ocr_history_tooltip"))
        self.card_c3.mousePressEvent = lambda e: self.show_ocr_history_modal()

        self.dash_ocr_count = QLabel("0")
        self.dash_ocr_count.setObjectName("OcrCountLabel")
        self.card_c3.body_layout.addWidget(self.dash_ocr_count)
        self.dash_total_scans_lbl = QLabel(tr("total_scans"))
        self.dash_total_scans_lbl.setObjectName("DescLabel")
        self.card_c3.body_layout.addWidget(self.dash_total_scans_lbl)
        layout.addWidget(self.card_c3, 1, 2)

        # 4. Modes (pre-allocated rows updated in-place to avoid layout teardown churn)
        self.card_c4 = self._card(page, tr("card_modes"))
        self.dash_modes_frame = QWidget()
        self.dash_modes_layout = QVBoxLayout(self.dash_modes_frame)
        self.dash_modes_layout.setContentsMargins(0, 0, 0, 0)
        self.dash_modes_layout.setSpacing(4)
        self.dash_mode_rows = {}
        for mode_key in ("inpaint", "live_inpaint", "live_sub", "target_word"):
            mf = QWidget()
            ml = QHBoxLayout(mf)
            ml.setContentsMargins(0, 0, 0, 0)
            dot = QLabel("●")
            txt = QLabel("")
            ml.addWidget(dot)
            ml.addWidget(txt)
            ml.addStretch()
            self.dash_modes_layout.addWidget(mf)
            self.dash_mode_rows[mode_key] = (dot, txt)
        self._dash_cache = {}
        self.card_c4.body_layout.addWidget(self.dash_modes_frame)
        layout.addWidget(self.card_c4, 1, 3)
        
        # Profile Management & Quick Toggles
        ctrl_frame = QWidget()
        ctrl_layout = QHBoxLayout(ctrl_frame)
        ctrl_layout.setContentsMargins(0, 0, 0, 0)
        ctrl_layout.setSpacing(12)
        
        self.card_prof_card = self._card(page, tr("card_prof_mgmt"))
        pf_layout = QHBoxLayout()
        self.profile_menu = QComboBox()
        self.profile_menu.addItems([p["name"] for p in state.profiles.values()])
        self.profile_menu.setCurrentText(state.profiles[state.current_profile_id]["name"])
        self.profile_menu.currentTextChanged.connect(self.change_profile)
        self.profile_menu.setFixedWidth(150)
        self.profile_menu.setToolTip(tr("tt_profile_select"))
        pf_layout.addWidget(self.profile_menu)
        
        add_btn = QPushButton("+")
        add_btn.setObjectName("ProfileAddBtn")
        add_btn.setFixedSize(34, 34)
        add_btn.setToolTip(tr("tt_profile_add"))
        add_btn.clicked.connect(self.add_new_profile)
        pf_layout.addWidget(add_btn)

        self.profile_rename_btn = QPushButton("✏️")
        self.profile_rename_btn.setObjectName("ProfileRenameBtn")
        self.profile_rename_btn.setFixedSize(34, 34)
        self.profile_rename_btn.setCursor(Qt.PointingHandCursor)
        self.profile_rename_btn.setToolTip(tr("tt_profile_rename"))
        self.profile_rename_btn.clicked.connect(self.rename_current_profile)
        pf_layout.addWidget(self.profile_rename_btn)
        
        del_btn = QPushButton("−")
        del_btn.setObjectName("ProfileDelBtn")
        del_btn.setFixedSize(34, 34)
        del_btn.setToolTip(tr("tt_profile_del"))
        del_btn.clicked.connect(self.delete_profile)
        pf_layout.addWidget(del_btn)
        pf_layout.addStretch()
        self.card_prof_card.body_layout.addLayout(pf_layout)
        ctrl_layout.addWidget(self.card_prof_card, 1)
        
        # Quick Toggles
        self.card_toggle = self._card(page, tr("card_quick_ctrl"))
        tf_layout = QGridLayout()
        tf_layout.setSpacing(8)
        toggles_data = [
            ("cv2_inpaint", "mode_cv2_inpaint", "mode_cv2_inpaint_desc", self._qt_cv2inpaint),
            ("manga_aot", "mode_manga_aot", "mode_manga_aot_desc", self._qt_manga_aot),
            ("lama_inpaint", "mode_lama_inpaint", "mode_lama_inpaint_desc", self._qt_lama),
            ("box_translate", "mode_box_translate", "mode_box_translate_desc", self._qt_box_translate),
            ("live_inpaint", "mode_live_inpaint", "mode_live_inpaint_desc", self._qt_live_inpaint),
            ("live_sub",  "mode_live_sub", "mode_live_sub_desc", self._qt_live),
            ("tsuki_mod", "mode_tsuki_mod", "mode_tsuki_mod_desc", self._qt_tsuki),
            ("target_word", "mode_target_word", "mode_target_word_desc", self._qt_target_word),
        ]
        
        for i, (key, label_key, desc_key, cmd) in enumerate(toggles_data):
            btn = QPushButton(tr(label_key))
            btn.setToolTip(tr(desc_key))
            btn.setObjectName("ToggleBtn")
            btn.setMinimumHeight(32)
            btn.setMinimumWidth(100)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.clicked.connect(cmd)
            tf_layout.addWidget(btn, i//4, i%4)
            self.quick_toggles[key] = btn
            
        self.card_toggle.body_layout.addLayout(tf_layout)
        ctrl_layout.addWidget(self.card_toggle, 2)
        
        layout.addWidget(ctrl_frame, 2, 0, 1, 4)
        
        # Mini Log (System Events)
        self.card_log = self._card(page, tr("card_sys_events"))
        self.dash_log = QTextEdit()
        self.dash_log.setReadOnly(True)
        self.dash_log.document().setMaximumBlockCount(400)
        for line in getattr(self, "raw_sys_logs", []):
            fmt = colorize_log_line(line)
            if fmt:
                self.dash_log.append(fmt)
        self.card_log.body_layout.addWidget(self.dash_log)
        layout.addWidget(self.card_log, 3, 0, 1, 4)
        layout.setRowStretch(3, 1)

    def _build_dashboard(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for DashboardPage."""
        if hasattr(self, "dash_title_lbl"): self.dash_title_lbl.setText(tr("dash_title"))
        if hasattr(self, "card_c1") and self.card_c1.hdr_label:
            self.card_c1.hdr_label.setText(tr("card_engine"))
            self.card_c1.setToolTip(tr("tt_engine_card"))
        if hasattr(self, "card_c2") and self.card_c2.hdr_label:
            self.card_c2.hdr_label.setText(tr("card_profile"))
            self.card_c2.setToolTip(tr("tt_profile_card"))
        if hasattr(self, "card_c3") and self.card_c3.hdr_label:
            self.card_c3.hdr_label.setText(tr("card_ocr"))
            self.card_c3.setToolTip(tr("ocr_history_tooltip"))
        if hasattr(self, "card_c4") and self.card_c4.hdr_label: self.card_c4.hdr_label.setText(tr("card_modes"))
        if hasattr(self, "card_prof_card") and self.card_prof_card.hdr_label: self.card_prof_card.hdr_label.setText(tr("card_prof_mgmt"))
        if hasattr(self, "card_toggle") and self.card_toggle.hdr_label: self.card_toggle.hdr_label.setText(tr("card_quick_ctrl"))
        if hasattr(self, "card_log") and self.card_log.hdr_label: self.card_log.hdr_label.setText(tr("card_sys_events"))
        
        if hasattr(self, "profile_menu"): self.profile_menu.setToolTip(tr("tt_profile_select"))
        if hasattr(self, "dash_total_scans_lbl"): self.dash_total_scans_lbl.setText(tr("total_scans"))
        
        toggles_data = [
            ("cv2_inpaint", "mode_cv2_inpaint", "mode_cv2_inpaint_desc"),
            ("manga_aot", "mode_manga_aot", "mode_manga_aot_desc"),
            ("lama_inpaint", "mode_lama_inpaint", "mode_lama_inpaint_desc"),
            ("box_translate", "mode_box_translate", "mode_box_translate_desc"),
            ("live_inpaint", "mode_live_inpaint", "mode_live_inpaint_desc"),
            ("live_sub",  "mode_live_sub", "mode_live_sub_desc"),
            ("tsuki_mod", "mode_tsuki_mod", "mode_tsuki_mod_desc"),
            ("target_word", "mode_target_word", "mode_target_word_desc"),
        ]
        for key, l_key, d_key in toggles_data:
            btn = self.quick_toggles.get(key)
            if btn:
                btn.setText(tr(l_key))
                btn.setToolTip(tr(d_key))
                
        self.refresh_dashboard()


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to DashboardPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        pass

    def _qt_auto(self):
        toggle_auto_mode()
        self.refresh_dashboard()

    def _qt_live(self):
        state.live_subtitle_mode = not state.live_subtitle_mode
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_live_inpaint(self):
        new_val = not getattr(state, "live_inpaint_mode", False)
        state.live_inpaint_mode = new_val
        from core.ocr_engine import reset_ocr_translation_caches
        reset_ocr_translation_caches()
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.hide()
            
        if new_val:
            # Mutual exclusion: enable CV2 inpaint mode when Live Inpaint is active
            if not getattr(state, "use_cv2_inpaint", True):
                state.use_cv2_inpaint = True
                if not getattr(state, "inpaint_engine", None):
                    state.inpaint_engine = "manga_aot"
            # Automatically activate Live Mode when Live Inpaint is enabled
            if not state.live_subtitle_mode:
                state.live_subtitle_mode = True
                log_sys(f"[INFO] [Live] {tr('msg_live_inpaint_req_live')}")
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_live_inpaint_on")))
        else:
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_live_inpaint_off")))
            
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_target_word(self):
        new_state = not getattr(state, "word_learning_enabled", False)
        state.word_learning_enabled = new_state
        state.in_game_word_translate = new_state
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_bgclean(self):
        toggle_bg_clean()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_autohide(self):
        toggle_auto_hide()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_manga_aot(self):
        state.use_cv2_inpaint = True
        state.inpaint_engine = "manga_aot"
        state.box_refresh_active = False
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide_overlay())
        if getattr(state, "live_inpaint_instance", None):
            state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.hide()
        if getattr(state, "lama_inpaint", None) is not None:
            import core.lama_utils as lama_utils
            lama_utils.unload_lama()
            log_sys("[System] LaMa model cleared from VRAM.")
        log_sys("[System] Inpaint: AOT-GAN")
        if getattr(state, "manga_aot", None) is None:
            def _load():
                import core.manga_aot_utils as manga_aot_utils
                manga_aot_utils.load_manga_aot()
            threading.Thread(target=_load, daemon=True).start()
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_lama(self):
        state.use_cv2_inpaint = True
        state.inpaint_engine = "lama"
        state.box_refresh_active = False
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide_overlay())
        if getattr(state, "live_inpaint_instance", None):
            state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.hide()
        if getattr(state, "manga_aot", None) is not None:
            import core.manga_aot_utils as manga_aot_utils
            manga_aot_utils.unload_manga_aot()
            log_sys("[System] AOT-GAN model cleared from VRAM.")
        log_sys("[System] Inpaint: LaMa Inpainting (DirectML)")
        if getattr(state, "lama_inpaint", None) is None:
            import core.lama_utils as lama_utils
            lama_utils.load_lama()
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_cv2inpaint(self):
        state.use_cv2_inpaint = True
        state.inpaint_engine = "cv2"
        state.box_refresh_active = False
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide_overlay())
        if getattr(state, "live_inpaint_instance", None):
            state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.hide()
        log_sys("[System] Inpaint: CV2 Inpaint")
        if getattr(state, "manga_aot", None) is not None or getattr(state, "lama_inpaint", None) is not None:
            from core.ocr_engine import unload_inpaint_models_only
            unload_inpaint_models_only()
            log_sys("[System] AI Inpaint model cleared from VRAM.")
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_box_translate(self):
        state.use_cv2_inpaint = False
        state.box_overlay_enabled = True
        state.box_refresh_active = False
        if getattr(state, "live_inpaint_mode", False):
            state.live_inpaint_mode = False
            if hasattr(self, "live_inpaint_cb"):
                self.live_inpaint_cb.blockSignals(True)
                self.live_inpaint_cb.setChecked(False)
                self.live_inpaint_cb.blockSignals(False)
        if state.out_instance:
            state.ui_queue.put(lambda: state.out_instance.hide_overlay())
        if getattr(state, "live_inpaint_instance", None):
            state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.sync_config()
        log_sys("[System] Inpaint Off: BoxOverlay")
        if getattr(state, "manga_aot", None) is not None or getattr(state, "lama_inpaint", None) is not None:
            from core.ocr_engine import unload_inpaint_models_only
            unload_inpaint_models_only()
            log_sys("[System] AI Inpaint model cleared from VRAM.")
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def _qt_tsuki(self):
        state.live_sub_tsuki_mode = not getattr(state, "live_sub_tsuki_mode", False)
        state.tsuki_buffer = []
        state.tsuki_n = ""
        state.tsuki_tr = ""
        if not getattr(state, "live_sub_keep_visible", False):
            import core.ocr_engine as ocr_eng
            ocr_eng.trigger_live_sub_redraw()
        config.save_config()
        self.refresh_dashboard()
        self._sync_settings()

    def switch_to_fluid_split(self):
        """Switches placement mode to Accurate Flow (Fluid Split) recommended for Fast API/Translators engines."""
        state.placement_mode = "Accurate Flow"
        if hasattr(self, "pm_combo"):
            self.pm_combo.blockSignals(True)
            pm_rev = {
                "Dialogue Box": tr("pm_dialogue_box"),
                "Accurate Flow": tr("pm_accurate_flow"),
                "Accurate": tr("pm_accurate"),
            }
            self.pm_combo.setCurrentText(pm_rev.get("Accurate Flow", tr("pm_accurate_flow")))
            self.pm_combo.blockSignals(False)
            self._update_pm_desc("Accurate Flow")
        config.save_config()
        self.refresh_dashboard()
        if state.overlay_instance:
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_switched_fluid")))
        log_sys(f"[INFO] [Layout] {tr('msg_switched_fluid')}")

    def _sync_dash_vram_btn(self, visible: bool, text: str = "", style_mode: str = ""):
        """Updates the dashboard local VRAM button only when visibility, text, or theme colors change."""
        btn = getattr(self, "dash_local_vram_btn", None)
        if btn is None:
            return
        cache = getattr(self, "_dash_cache", None)
        if cache is None:
            cache = {}
            self._dash_cache = cache
        if not visible:
            if cache.get("vram_btn_vis") is not False:
                btn.setVisible(False)
                cache["vram_btn_vis"] = False
            return

        theme_sig = (C.get("card"), C.get("red"), C.get("yellow"), C.get("green"))
        state_key = (visible, text, style_mode, theme_sig)
        if cache.get("vram_btn_state") == state_key:
            return
        if cache.get("vram_btn_vis") is not True:
            btn.setVisible(True)
            cache["vram_btn_vis"] = True
        if cache.get("vram_btn_text") != text:
            btn.setText(text)
            cache["vram_btn_text"] = text
        style_key = (style_mode, theme_sig)
        if cache.get("vram_btn_style") != style_key:
            if style_mode == "unload":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C.get('red', '#ff4d4f')};
                        border: 1px solid {C.get('red', '#ff4d4f')};
                        border-radius: 6px;
                        padding: 3px 8px;
                        font-size: 11px;
                        font-weight: bold;
                        margin-top: 4px;
                    }}
                    QPushButton:hover {{
                        background-color: {C.get('red', '#ff4d4f')};
                        color: #ffffff;
                    }}
                """)
            elif style_mode == "loading":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C['yellow']};
                        border: 1px solid {C['yellow']};
                        border-radius: 6px;
                        padding: 3px 8px;
                        font-size: 11px;
                        font-weight: bold;
                        margin-top: 4px;
                    }}
                """)
            elif style_mode == "load":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C.get('green', '#52c41a')};
                        border: 1px solid {C.get('green', '#52c41a')};
                        border-radius: 6px;
                        padding: 3px 8px;
                        font-size: 11px;
                        font-weight: bold;
                        margin-top: 4px;
                    }}
                    QPushButton:hover {{
                        background-color: {C.get('green', '#52c41a')};
                        color: #ffffff;
                    }}
                """)
            elif style_mode == "dual_unload":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C.get('red', '#ff4d4f')};
                        border: 1px solid {C.get('red', '#ff4d4f')};
                        border-radius: 6px;
                        padding: 5px 10px;
                        font-size: 11px;
                        font-weight: 600;
                    }}
                    QPushButton:hover {{
                        background-color: rgba(255, 77, 79, 0.15);
                    }}
                """)
            elif style_mode == "dual_loading":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C['yellow']};
                        border: 1px solid {C['yellow']};
                        border-radius: 6px;
                        padding: 5px 10px;
                        font-size: 11px;
                        font-weight: 600;
                    }}
                """)
            elif style_mode == "dual_load":
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {C.get('card', '#1e1e1e')};
                        color: {C.get('green', '#52c41a')};
                        border: 1px solid {C.get('green', '#52c41a')};
                        border-radius: 6px;
                        padding: 5px 10px;
                        font-size: 11px;
                        font-weight: 600;
                    }}
                    QPushButton:hover {{
                        background-color: rgba(82, 196, 26, 0.15);
                    }}
                """)
            cache["vram_btn_style"] = style_key
        cache["vram_btn_state"] = state_key

    def refresh_dashboard(self):
        try:
            eng_code = getattr(state, "translation_engine", "google_api")
            is_single_local = (eng_code in ["local_llm"] or eng_code.startswith("local_"))
            if not is_single_local and not getattr(state, "lunahook_dual_translate_enabled", False):
                self._sync_dash_vram_btn(False)
            if eng_code == "google_web_rpc":
                eng_name = "Google Web RPC"
                status_text = tr("status_ready")
                dot_color = C["green"]
            elif eng_code in ["google_api", "fast_google", "translate_a"]:
                eng_name = "Google Quick"
                status_text = tr("status_ready")
                dot_color = C["green"]
            elif eng_code == "ts_google":
                eng_name = "Translators (Google)"
                status_text = tr("status_ready")
                dot_color = C["green"]
            elif eng_code == "ts_bing":
                eng_name = "Translators (Bing)"
                status_text = tr("status_ready")
                dot_color = C["green"]
            elif eng_code == "ts_yandex":
                eng_name = "Translators (Yandex)"
                status_text = tr("status_ready")
                dot_color = C["green"]
            elif eng_code in ["local_llm"] or eng_code.startswith("local_"):
                m_name = getattr(state, "local_active_model", "GGUF")
                from core.model_manager import SUPPORTED_MODELS
                meta = SUPPORTED_MODELS.get(m_name)
                title = meta["title"] if meta else m_name
                eng_name = f"Local AI ({title})"
                from core.local_llm_engine import get_local_engine
                llm_eng = get_local_engine()
                if llm_eng.is_model_loaded():
                    status_text = tr("dash_status_loaded")
                    dot_color = C["green"]
                    self._sync_dash_vram_btn(True, tr("dash_btn_unload_model"), "unload")
                elif getattr(state, "local_vram_status", "unloaded") == "loading":
                    status_text = tr("dash_status_loading")
                    dot_color = C["yellow"]
                    self._sync_dash_vram_btn(True, tr("dash_status_loading"), "loading")
                else:
                    status_text = tr("dash_status_unloaded")
                    dot_color = C["text_muted"]
                    self._sync_dash_vram_btn(True, tr("dash_btn_load_model"), "load")
            elif eng_code == "yandex_chrome":
                eng_name = "Yandex Translate JS"
                import core.translation as trans_mod
                if getattr(trans_mod, "google_ready", False):
                    status_text = tr("status_ready")
                    dot_color = C["green"]
                elif getattr(trans_mod, "google_starting", False):
                    status_text = tr("status_starting")
                    dot_color = C["yellow"]
                else:
                    status_text = tr("status_stopped")
                    dot_color = C["text_muted"]
            else:
                eng_name = "Google Chrome JS"
                import core.translation as trans_mod
                if getattr(trans_mod, "google_ready", False):
                    status_text = tr("status_ready")
                    dot_color = C["green"]
                elif getattr(trans_mod, "google_starting", False):
                    status_text = tr("status_starting")
                    dot_color = C["yellow"]
                else:
                    status_text = tr("status_stopped")
                    dot_color = C["text_muted"]

            # Dual translation pipeline
            dual_active = getattr(state, "lunahook_dual_translate_enabled", False)
            if dual_active:
                s1_e = getattr(state, "lunahook_stage1_engine", "google_api")
                s2_e = getattr(state, "lunahook_stage2_engine", "google_api")

                def _fmt_dash_eng(code):
                    if code.startswith("local_"):
                        fname = code[len("local_"):]
                        from core.model_manager import SUPPORTED_MODELS
                        meta = SUPPORTED_MODELS.get(fname)
                        return meta["title"] if meta else fname.replace(".gguf", "")
                    elif code in ("google_api", "fast_google"):
                        return "Google Quick"
                    elif code == "google_web_rpc":
                        return "Google Web RPC"
                    elif code in ("google", "google2"):
                        return "Google Chrome JS"
                    elif code == "yandex_chrome":
                        return "Yandex Chrome JS"
                    elif code in ("ts_google", "translators"):
                        return "Translators (Google)"
                    elif code == "ts_bing":
                        return "Translators (Bing)"
                    elif code == "ts_yandex":
                        return "Translators (Yandex)"
                    return code

                s1_label = _fmt_dash_eng(s1_e)
                s2_label = _fmt_dash_eng(s2_e)
                eng_name = f"{s1_label} ➔ {s2_label}"

                has_local = s1_e.startswith("local_") or s2_e.startswith("local_")
                if has_local:
                    from core.local_llm_engine import get_local_engine
                    local_engine = get_local_engine()
                    if local_engine.is_model_loaded():
                        status_text = tr("dash_status_loaded")
                        dot_color = C["green"]
                        self._sync_dash_vram_btn(True, tr("dash_btn_unload_model"), "dual_unload")
                    elif getattr(state, "local_vram_status", "") == "loading":
                        status_text = tr("dash_status_loading")
                        dot_color = C["yellow"]
                        self._sync_dash_vram_btn(True, tr("dash_status_loading"), "dual_loading")
                    else:
                        status_text = tr("dash_status_unloaded")
                        dot_color = C["text_muted"]
                        self._sync_dash_vram_btn(True, tr("dash_btn_load_model"), "dual_load")
                elif s1_e in ("google", "yandex_chrome") or s2_e in ("google", "yandex_chrome"):
                    self._sync_dash_vram_btn(False)
                    import core.translation as trans_mod
                    if getattr(trans_mod, "google_ready", False):
                        status_text = tr("status_ready")
                        dot_color = C["green"]
                    elif getattr(trans_mod, "google_starting", False):
                        status_text = tr("status_starting")
                        dot_color = C["yellow"]
                    else:
                        status_text = tr("status_stopped")
                        dot_color = C["text_muted"]
                else:
                    status_text = tr("status_ready")
                    dot_color = C["green"]
                    self._sync_dash_vram_btn(False)
            else:
                if not (eng_code in ["local_llm"] or eng_code.startswith("local_")):
                    self._sync_dash_vram_btn(False)

            if self._dash_cache.get("eng_label") != eng_name:
                self.dash_engine_label.setText(eng_name)
                self._dash_cache["eng_label"] = eng_name
            if self._dash_cache.get("eng_status") != status_text:
                self.dash_engine_status.setText(status_text)
                self._dash_cache["eng_status"] = status_text
            if self._dash_cache.get("eng_dot_color") != dot_color:
                self.dash_engine_status.setStyleSheet(f"color: {dot_color}; font-size: 12px;")
                self.dash_engine_dot.setStyleSheet(f"color: {dot_color}; font-size: 14px;")
                self._dash_cache["eng_dot_color"] = dot_color
            
            # Text Layout Mode & Smart Recommendation
            pm = getattr(state, "placement_mode", "Dialogue Box")
            pm_names = {
                "Dialogue Box": tr("pm_dialogue_box"),
                "Accurate Flow": tr("pm_accurate_flow"),
                "Accurate": tr("pm_accurate"),
            }
            pm_display = pm_names.get(pm, pm)
            if hasattr(self, "dash_layout_label"):
                layout_txt = tr("dash_layout_mode", mode=pm_display)
                if self._dash_cache.get("layout_txt") != layout_txt:
                    self.dash_layout_label.setText(layout_txt)
                    self._dash_cache["layout_txt"] = layout_txt
            
            # Display layout recommendation widget for non-Chrome engines
            is_non_chrome = eng_code in ["google_web_rpc", "google_api", "fast_google", "translate_a", "ts_google", "ts_bing", "ts_yandex"]
            needs_recommendation = is_non_chrome and (pm not in ["Accurate Flow", "Dialogue Box"])
            if hasattr(self, "dash_rec_widget"):
                if self._dash_cache.get("rec_vis") != needs_recommendation:
                    self.dash_rec_widget.setVisible(needs_recommendation)
                    self._dash_cache["rec_vis"] = needs_recommendation
                if needs_recommendation:
                    rec_tip = tr("layout_rec_tip")
                    rec_btn = tr("btn_switch_fluid")
                    if self._dash_cache.get("rec_texts") != (rec_tip, rec_btn):
                        if hasattr(self, "dash_rec_tip"):
                            self.dash_rec_tip.setText(rec_tip)
                        if hasattr(self, "dash_rec_btn"):
                            self.dash_rec_btn.setText(rec_btn)
                        self._dash_cache["rec_texts"] = (rec_tip, rec_btn)
            
            p = state.profiles[state.current_profile_id]
            if self._dash_cache.get("prof_name") != p["name"]:
                self.dash_profile_label.setText(p["name"])
                self._dash_cache["prof_name"] = p["name"]
            r = p.get("region")
            
            screen = QApplication.primaryScreen().geometry()
            screen_w = screen.width()
            screen_h = screen.height()
            
            minimap_key = (tuple(r) if r else None, screen_w, screen_h)
            if self._dash_cache.get("minimap_key") != minimap_key:
                self.dash_minimap.set_region(r, screen_w, screen_h)
                self._dash_cache["minimap_key"] = minimap_key
            
            if r and screen_w > 0 and screen_h > 0:
                reg_txt = tr("region_set", x1=r[0], y1=r[1], x2=r[2], y2=r[3])
                reg_color = C["text_dim"]
            else:
                reg_txt = tr("region_not_set")
                reg_color = C["red"]
            if self._dash_cache.get("reg_txt") != reg_txt:
                self.dash_region_label.setText(reg_txt)
                self._dash_cache["reg_txt"] = reg_txt
            if self._dash_cache.get("reg_color") != reg_color:
                self.dash_region_label.setStyleSheet(f"color: {reg_color}; font-size: 11px;")
                self._dash_cache["reg_color"] = reg_color
                
            ocr_cnt_str = str(state.ocr_counter)
            if self._dash_cache.get("ocr_cnt") != ocr_cnt_str:
                self.dash_ocr_count.setText(ocr_cnt_str)
                self._dash_cache["ocr_cnt"] = ocr_cnt_str
            
            inpaint_active = getattr(state, "use_cv2_inpaint", True) and (getattr(state, "inpaint_engine", "manga_aot") in ["cv2", "manga_aot", "lama"])
            modes = [
                ("inpaint", tr("mode_inpaint_label"), inpaint_active),
                ("live_inpaint", tr("mode_live_inpaint"), getattr(state, "live_inpaint_mode", False)),
                ("live_sub", tr("mode_live_sub"), state.live_subtitle_mode),
                ("target_word", tr("mode_target_word"), getattr(state, "word_learning_enabled", False)),
            ]

            prev_modes = self._dash_cache.setdefault("modes", {})
            for mode_key, label, active in modes:
                row = self.dash_mode_rows.get(mode_key)
                if not row:
                    continue
                dot, txt = row
                dot_c = C["green"] if active else C["text_muted"]
                txt_c = C["text"] if active else C["text_dim"]
                sig = (label, dot_c, txt_c)
                if prev_modes.get(mode_key) != sig:
                    if txt.text() != label:
                        txt.setText(label)
                    dot.setStyleSheet(f"color: {dot_c};")
                    txt.setStyleSheet(f"color: {txt_c}; font-size: 12px;")
                    prev_modes[mode_key] = sig
                
            toggle_states = {
                "auto_mode": state.auto_mode,
                "live_sub": state.live_subtitle_mode,
                "live_inpaint": getattr(state, "live_inpaint_mode", False),
                "cv2_inpaint": getattr(state, "use_cv2_inpaint", True) and getattr(state, "inpaint_engine", "manga_aot") == "cv2",
                "manga_aot": getattr(state, "use_cv2_inpaint", True) and getattr(state, "inpaint_engine", "manga_aot") == "manga_aot",
                "lama_inpaint": getattr(state, "use_cv2_inpaint", True) and getattr(state, "inpaint_engine", "manga_aot") == "lama",
                "box_translate": not getattr(state, "use_cv2_inpaint", True),
                "tsuki_mod": getattr(state, "live_sub_tsuki_mode", False),
                "target_word": getattr(state, "word_learning_enabled", False),
            }
            
            for key, active in toggle_states.items():
                btn = self.quick_toggles.get(key)
                if btn:
                    target_val = "true" if active else "false"
                    if btn.property("active") != target_val:
                        btn.setProperty("active", target_val)
                        btn.style().unpolish(btn)
                        btn.style().polish(btn)
                    
            from ui.app import get_key_display_name
            binds = p.get("binds", {})
            h_trans = get_key_display_name(binds.get("translate", ""))
            h_clear = get_key_display_name(binds.get("hide", ""))
            
            ss_raw = state.global_binds.get("take_screenshot", "")
            h_screen = get_key_display_name(ss_raw)
            
            sims = p.get('simulations', [])
            if sims:
                sim_str = ", ".join([f"{get_key_display_name(s['trigger'])}➔{get_key_display_name(s['target'])}" for s in sims])
            else:
                sim_str = tr("not_bound")
                
            if hasattr(self, "sidebar_status") and self.sidebar_status:
                lbl_c = C.get("text_dim", "#94a3b8")
                val_c = C.get("accent", "#7c5cfc")
                muted_c = C.get("text_muted", "#475569")
                
                c_trans = val_c if binds.get("translate") else muted_c
                c_clear = val_c if binds.get("hide") else muted_c
                c_screen = val_c if ss_raw else muted_c
                c_macro = val_c if sims else muted_c
                
                p_name_escaped = html.escape(str(p.get("name", "Default")))
                h_trans_escaped = html.escape(str(h_trans))
                h_clear_escaped = html.escape(str(h_clear))
                h_screen_escaped = html.escape(str(h_screen))
                sim_str_escaped = html.escape(str(sim_str))
                
                status_html = (
                    f"<div style='line-height: 135%; font-family: Segoe UI, sans-serif;'>"
                    f"<div style='margin-bottom: 2px;'><span style='color: {lbl_c}; font-size: 11px;'>{tr('sidebar_profile')}: </span>"
                    f"<b style='color: {val_c}; font-size: 11px;'>{p_name_escaped}</b></div>"
                    f"<div style='margin-bottom: 2px;'><span style='color: {lbl_c}; font-size: 11px;'>{tr('sidebar_translate')}: </span>"
                    f"<b style='color: {c_trans}; font-size: 11px;'>{h_trans_escaped}</b></div>"
                    f"<div style='margin-bottom: 2px;'><span style='color: {lbl_c}; font-size: 11px;'>{tr('sidebar_hide')}: </span>"
                    f"<b style='color: {c_clear}; font-size: 11px;'>{h_clear_escaped}</b></div>"
                    f"<div style='margin-bottom: 2px;'><span style='color: {lbl_c}; font-size: 11px;'>{tr('sidebar_screenshot')}: </span>"
                    f"<b style='color: {c_screen}; font-size: 11px;'>{h_screen_escaped}</b></div>"
                    f"<div><span style='color: {lbl_c}; font-size: 11px;'>{tr('sidebar_macros')}: </span>"
                    f"<b style='color: {c_macro}; font-size: 11px;'>{sim_str_escaped}</b></div>"
                    f"</div>"
                )
                if self._dash_cache.get("sidebar_html") != status_html:
                    self.sidebar_status.setText(status_html)
                    self._dash_cache["sidebar_html"] = status_html
                
            if hasattr(self, "sidebar_lock_btn") and self.sidebar_lock_btn:
                is_locked = getattr(state, "input_locked", False)
                lock_hk = get_key_display_name(state.global_binds.get("toggle_input_lock", "."))
                not_bound_str = tr("not_bound")
                has_valid_hk = lock_hk and lock_hk != not_bound_str
                btn_label = tr("sidebar_status_locked") if is_locked else tr("sidebar_status_unlocked")
                test_label = f"{btn_label} [{lock_hk}]" if has_valid_hk else btn_label
                disp_label = test_label if len(test_label) <= 26 else btn_label
                lock_sig = (
                    is_locked, disp_label, lock_hk,
                    C.get('card'), C.get('card_hover'), C.get('input_bg'),
                    C.get('red'), C.get('green'), C.get('border')
                )
                if self._dash_cache.get("lock_sig") != lock_sig:
                    self._dash_cache["lock_sig"] = lock_sig
                    self.sidebar_lock_btn.setText(disp_label)
                    if is_locked:
                        self.sidebar_lock_btn.setToolTip(tr("sidebar_tt_unlock", key=lock_hk))
                        self.sidebar_lock_btn.setStyleSheet(f"""
                            QPushButton#SidebarLockBtn {{
                                background-color: {C.get('card', '#161b26')};
                                color: {C.get('red', '#f87171')};
                                border: 1px solid {C.get('red', '#f87171')};
                                border-radius: 6px;
                                padding: 5px 8px;
                                font-size: 11px;
                                font-weight: bold;
                                text-align: center;
                            }}
                            QPushButton#SidebarLockBtn:hover {{
                                background-color: {C.get('card_hover', '#1e2536')};
                                border-color: {C.get('red', '#f87171')};
                                color: #ff9999;
                            }}
                            QPushButton#SidebarLockBtn:pressed {{
                                background-color: {C.get('input_bg', '#0f1420')};
                            }}
                        """)
                    else:
                        self.sidebar_lock_btn.setToolTip(tr("sidebar_tt_lock", key=lock_hk))
                        self.sidebar_lock_btn.setStyleSheet(f"""
                            QPushButton#SidebarLockBtn {{
                                background-color: {C.get('card', '#161b26')};
                                color: {C.get('green', '#34d399')};
                                border: 1px solid {C.get('border', '#1e293b')};
                                border-radius: 6px;
                                padding: 5px 8px;
                                font-size: 11px;
                                font-weight: 600;
                                text-align: center;
                            }}
                            QPushButton#SidebarLockBtn:hover {{
                                background-color: {C.get('card_hover', '#1e2536')};
                                border-color: {C.get('green', '#34d399')};
                                color: {C.get('green', '#34d399')};
                            }}
                            QPushButton#SidebarLockBtn:pressed {{
                                background-color: {C.get('input_bg', '#0f1420')};
                            }}
                        """)
        except Exception as e:
            print("Dashboard refresh error:", e)

    def on_mouse_wheel_adjust_change(self, val):
        state.enable_mouse_wheel_adjust = bool(val)
        config.save_config()

    def on_ui_lang_change(self, val):
        new_lang = "tr" if ("TR" in val or "Türkçe" in val) else "en"
        if getattr(state, "app_language", "tr") != new_lang:
            state.app_language = new_lang
            config.save_config()
            mw = getattr(self, "main_window", None) or getattr(state, "app_instance", None)
            if mw and hasattr(mw, "retranslate_ui"):
                mw.retranslate_ui()
            else:
                self.retranslate_ui()

