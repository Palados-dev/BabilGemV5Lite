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
Tower of Babel - KeybindsPage
Keybindings management page configuring global shortcuts, profile hotkeys, and simulated inputs.
"""


class KeybindsPage(BasePage):
    """Keybindings management page configuring global shortcuts, profile hotkeys, and simulated inputs."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self.bind_btns = {}
        self.listening_action_in_progress = False
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        
        self.kb_title_lbl = QLabel(tr("keybinds_title"))
        self.kb_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.kb_title_lbl)
        
        self.kb_scroll = QScrollArea()
        self.kb_scroll.setWidgetResizable(True)
        self.kb_scroll.setFrameShape(QFrame.NoFrame)
        self.kb_scroll.setStyleSheet("background: transparent;")
        
        self.kb_scroll_content = QWidget()
        self.kb_scroll_layout = QVBoxLayout(self.kb_scroll_content)
        self.kb_scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.kb_scroll_layout.setSpacing(12)
        
        self.kb_scroll.setWidget(self.kb_scroll_content)
        layout.addWidget(self.kb_scroll)
        
        self.listening_action_in_progress = False
        self.bind_btns = {}
        self.populate_keybinds()

    def _build_keybinds(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for KeybindsPage."""
        # 5. Keybinds Page
        if hasattr(self, "kb_title_lbl"): self.kb_title_lbl.setText(tr("keybinds_title"))
        self.populate_keybinds()


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to KeybindsPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        pass

    def listen_hook(self, callback):
        if self.listening_action_in_progress: return
        self.listening_action_in_progress = True
        state.is_assigning_hotkey = True
        
        def listener():
            user32 = ctypes.windll.user32
            while user32.GetAsyncKeyState(0x01) & 0x8000:
                time.sleep(0.01)
                
            key_pressed = [None]
            
            def kb_worker():
                try:
                    hk = keyboard.read_hotkey(suppress=False)
                    if not key_pressed[0]:
                        key_pressed[0] = hk
                except: pass
                
            t = threading.Thread(target=kb_worker, daemon=True)
            t.start()
            
            while not key_pressed[0]:
                for vk, m_name in input_sim.MOUSE_KEYS.items():
                    if user32.GetAsyncKeyState(vk) & 0x8000:
                        if not key_pressed[0]:
                            key_pressed[0] = m_name
                        break
                time.sleep(0.01)
                
            if key_pressed[0].startswith("mouse_"):
                vk = next((k for k, v in input_sim.MOUSE_KEYS.items() if v == key_pressed[0]), None)
                if vk:
                    while user32.GetAsyncKeyState(vk) & 0x8000:
                        time.sleep(0.01)
                try: keyboard.send('f24')
                except: pass
            
            final_key = key_pressed[0].lower()
            if final_key == 'f24':
                final_key = ''
                
            state.ui_queue.put(lambda: callback(final_key))
            self.listening_action_in_progress = False
            state.is_assigning_hotkey = False
            
        threading.Thread(target=listener, daemon=True).start()

    def start_listen_global(self, action):
        if hasattr(self, "bind_btns") and f"global_{action}" in self.bind_btns:
            self.bind_btns[f"global_{action}"].setText("...")
        if action == "lunahook_dual_translate" and hasattr(self, "lunahook_dual_shortcut_btn"):
            self.lunahook_dual_shortcut_btn.setText(tr("lunahook_dual_shortcut_listening"))
        def cb(k):
            state.global_binds[action] = k
            config.save_config()
            if hasattr(self, "populate_keybinds"):
                try:
                    self.populate_keybinds()
                except Exception:
                    pass
            self.apply_keybindings()
            if hasattr(self, "refresh_lunahook_shortcut_btn"):
                self.refresh_lunahook_shortcut_btn()
        self.listen_hook(cb)

    def start_listen_profile(self, action):
        self.bind_btns[f"prof_{action}"].setText("...")
        def cb(k):
            state.profiles[state.current_profile_id]["binds"][action] = k
            config.save_config()
            self.populate_keybinds()
            self.apply_keybindings()
        self.listen_hook(cb)

    def start_listen_sim(self, idx, field):
        self.bind_btns[f"sim_{idx}_{field}"].setText("...")
        def cb(k):
            state.profiles[state.current_profile_id]["simulations"][idx][field] = k
            config.save_config()
            self.populate_keybinds()
            self.apply_keybindings()
        self.listen_hook(cb)

    def add_sim(self):
        if "simulations" not in state.profiles[state.current_profile_id]:
            state.profiles[state.current_profile_id]["simulations"] = []
        state.profiles[state.current_profile_id]["simulations"].append({"trigger": "", "target": ""})
        config.save_config()
        self.populate_keybinds()

    def delete_sim(self, idx):
        state.profiles[state.current_profile_id]["simulations"].pop(idx)
        config.save_config()
        self.populate_keybinds()
        self.apply_keybindings()

    def clear_global_bind(self, action):
        state.global_binds[action] = ""
        import config
        config.save_config()
        self.populate_keybinds()
        self.apply_keybindings()

    def clear_profile_bind(self, action):
        state.profiles[state.current_profile_id]["binds"][action] = ""
        import config
        config.save_config()
        self.populate_keybinds()
        self.apply_keybindings()

    def populate_keybinds(self):
        if not hasattr(self, "kb_scroll_layout") or self.kb_scroll_layout is None:
            return
        while self.kb_scroll_layout.count():
            child = self.kb_scroll_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
                
        self.bind_btns = {}
        
        # Global Binds
        g_card = self._card(self.kb_scroll_content, tr("card_global_binds"))
        
        gi = 0
        gf = QWidget()
        gl = QGridLayout(gf)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(10)
        gl.setColumnStretch(0, 1)
        gl.setColumnStretch(1, 0)
        
        for action, key in state.global_binds.items():
            act_title = tr(f"action_{action}")
            act_desc = tr(f"action_{action}_desc")
            
            lbl_w = QWidget()
            lbl_v = QVBoxLayout(lbl_w)
            lbl_v.setContentsMargins(0, 0, 0, 0)
            lbl_v.setSpacing(2)
            
            t_lbl = QLabel(act_title)
            t_lbl.setObjectName("KeybindTitle")
            t_lbl.setWordWrap(True)
            d_lbl = QLabel(act_desc)
            d_lbl.setObjectName("KeybindDesc")
            d_lbl.setWordWrap(True)
            
            lbl_v.addWidget(t_lbl)
            lbl_v.addWidget(d_lbl)
            gl.addWidget(lbl_w, gi, 0)
            
            hbox = QHBoxLayout()
            hbox.setContentsMargins(0, 0, 0, 0)
            hbox.setSpacing(5)
            hbox.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            
            b = QPushButton(get_key_display_name(key))
            b.setObjectName("ToggleBtn")
            b.setFixedSize(115, 32)
            b.clicked.connect(lambda checked=False, a=action: self.start_listen_global(a))
            hbox.addWidget(b)
            
            x_btn = QPushButton("✕")
            x_btn.setObjectName("KeyClearBtn")
            x_btn.setFixedSize(28, 28)
            x_btn.setStyleSheet(f"background-color: {C['red']}; color: #ffffff; border-radius: 8px; font-weight: bold; font-size: 13px; padding: 0px; padding-bottom: 1px; border: none;")
            x_btn.clicked.connect(lambda checked=False, a=action: self.clear_global_bind(a))
            x_btn.setVisible(bool(key))
            hbox.addWidget(x_btn)
            
            gl.addLayout(hbox, gi, 1)
            
            self.bind_btns[f"global_{action}"] = b
            gi += 1
            
        g_card.body_layout.addWidget(gf)
        self.kb_scroll_layout.addWidget(g_card)
        
        # Profile Binds
        p_name = state.profiles[state.current_profile_id]["name"]
        p_card = self._card(self.kb_scroll_content, tr("card_profile_binds", name=p_name), "")
        
        pi = 0
        pf = QWidget()
        pl = QGridLayout(pf)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(10)
        pl.setColumnStretch(0, 1)
        pl.setColumnStretch(1, 0)
        
        for action in ["activate", "translate", "hide"]:
            val = state.profiles[state.current_profile_id]["binds"].get(action, "")
            act_title = tr(f"action_{action}")
            act_desc = tr(f"action_{action}_desc")
            
            lbl_w = QWidget()
            lbl_v = QVBoxLayout(lbl_w)
            lbl_v.setContentsMargins(0, 0, 0, 0)
            lbl_v.setSpacing(2)
            
            t_lbl = QLabel(act_title)
            t_lbl.setObjectName("KeybindTitle")
            t_lbl.setWordWrap(True)
            d_lbl = QLabel(act_desc)
            d_lbl.setObjectName("KeybindDesc")
            d_lbl.setWordWrap(True)
            
            lbl_v.addWidget(t_lbl)
            lbl_v.addWidget(d_lbl)
            pl.addWidget(lbl_w, pi, 0)
            
            hbox = QHBoxLayout()
            hbox.setContentsMargins(0, 0, 0, 0)
            hbox.setSpacing(5)
            hbox.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            
            b = QPushButton(get_key_display_name(val))
            b.setObjectName("ToggleBtn")
            b.setFixedSize(115, 32)
            b.clicked.connect(lambda checked=False, a=action: self.start_listen_profile(a))
            hbox.addWidget(b)
            
            x_btn = QPushButton("✕")
            x_btn.setObjectName("KeyClearBtn")
            x_btn.setFixedSize(28, 28)
            x_btn.setStyleSheet(f"background-color: {C['red']}; color: #ffffff; border-radius: 8px; font-weight: bold; font-size: 13px; padding: 0px; padding-bottom: 1px; border: none;")
            x_btn.clicked.connect(lambda checked=False, a=action: self.clear_profile_bind(a))
            x_btn.setVisible(bool(val))
            hbox.addWidget(x_btn)
            
            pl.addLayout(hbox, pi, 1)
            self.bind_btns[f"prof_{action}"] = b
            pi += 1
            
        p_card.body_layout.addWidget(pf)
        self.kb_scroll_layout.addWidget(p_card)
        
        # Macros
        s_card = self._card(self.kb_scroll_content, tr("card_game_macros", name=p_name), "")
        
        sims = state.profiles[state.current_profile_id].get("simulations", [])
        for idx, sim in enumerate(sims):
            sf = QWidget()
            sl = QHBoxLayout(sf)
            sl.setContentsMargins(0, 0, 0, 0)
            
            trig_name = get_key_display_name(sim["trigger"]) if sim["trigger"] else tr("btn_trigger")
            tb = QPushButton(trig_name)
            tb.setObjectName("ToggleBtn")
            tb.setFixedSize(120, 30)
            tb.clicked.connect(lambda checked=False, i=idx: self.start_listen_sim(i, "trigger"))
            sl.addWidget(tb)
            
            arr_lbl = QLabel("→")
            arr_lbl.setObjectName("DescLabel")
            sl.addWidget(arr_lbl)
            
            targ_name = get_key_display_name(sim["target"]) if sim["target"] else tr("btn_target")
            bb = QPushButton(targ_name)
            bb.setObjectName("ToggleBtn")
            bb.setFixedSize(120, 30)
            bb.clicked.connect(lambda checked=False, i=idx: self.start_listen_sim(i, "target"))
            sl.addWidget(bb)
            
            db = QPushButton("✕")
            db.setObjectName("KeyClearBtn")
            db.setFixedSize(28, 28)
            db.setStyleSheet(f"background-color: {C['red']}; color: #ffffff; border-radius: 8px; font-weight: bold; font-size: 13px; padding: 0px; padding-bottom: 1px; border: none;")
            db.clicked.connect(lambda checked=False, i=idx: self.delete_sim(i))
            sl.addWidget(db)
            sl.addStretch()
            
            s_card.body_layout.addWidget(sf)
            self.bind_btns[f"sim_{idx}_trigger"] = tb
            self.bind_btns[f"sim_{idx}_target"] = bb
            
        add_b = QPushButton(tr("btn_add_macro"))
        add_b.setObjectName("ToggleBtn")
        add_b.clicked.connect(self.add_sim)
        s_card.body_layout.addWidget(add_b)
        
        self.kb_scroll_layout.addWidget(s_card)
        self.kb_scroll_layout.addStretch()

    def apply_keybindings(self):
        keyboard.unhook_all()
        if hasattr(state, '_typing_hook_fn') and state._typing_hook_fn:
            keyboard.hook(state._typing_hook_fn, suppress=True)
        state.current_mouse_binds.clear()
        state._program_hotkeys = {}
        
        def not_locked(): return not state.input_locked
        def can_prof(): return not state.input_locked
        
        def run_in_thread(func, *args):
            threading.Thread(target=func, args=args, daemon=True).start()
            
        def trigger_region_lock():
            state.region_lock = not state.region_lock
            config.save_config()
            status = tr("status_on") if state.region_lock else tr("status_off")
            log_sys(f"[INFO] [Config] Region lock: {status}")
            msg = f"{tr('action_toggle_region_lock')}: {status}"
            state.ui_queue.put(lambda: state.overlay_instance.show_message(msg))
            if state.out_instance:
                if not state.region_lock:
                    state.ui_queue.put(lambda: state.out_instance.enable_edit_mode())
                else:
                    state.ui_queue.put(lambda: state.out_instance.auto_lock())
            state.ui_queue.put(self.refresh_dashboard)
 
        def safe_wrapper(f):
            def wrapped(*args, **kwargs):
                try:
                    f(*args, **kwargs)
                except Exception as ex:
                    log_sys(f"[Keyboard Error] Error running hotkey: {ex}")
            return wrapped
 
        def add_safe_hotkey(hk_str, func):
            if not hk_str: return
            hk = str(hk_str).lower().strip()
            
            wrapped_func = safe_wrapper(func)
            
            reverse_mouse = {v: k for k, v in input_sim.MOUSE_KEYS.items()}
            hk_clean = hk.replace(" ", "_")
            if hk in reverse_mouse:
                state.current_mouse_binds[reverse_mouse[hk]] = wrapped_func
                return
            if hk_clean in reverse_mouse:
                state.current_mouse_binds[reverse_mouse[hk_clean]] = wrapped_func
                return
            
            if hk.startswith("sc:"):
                try:
                    sc = int(hk.split(":")[1])
                    keyboard.add_hotkey(sc, wrapped_func, suppress=False, trigger_on_release=False)
                    state._program_hotkeys[sc] = wrapped_func
                except Exception as ex:
                    log_sys(f"[Keyboard Error] Failed to add hotkey (scan code {hk}): {ex}")
                return
            
            try:
                keyboard.add_hotkey(hk, wrapped_func, suppress=False, trigger_on_release=False)
                state._program_hotkeys[hk] = wrapped_func
                if hk in ("alt", "ctrl", "shift"):
                    state._program_hotkeys[f"left {hk}"] = wrapped_func
                    state._program_hotkeys[f"right {hk}"] = wrapped_func
            except Exception as e:
                log_sys(f"[Keyboard Error] Failed to assign shortcut ({hk}): {e}")

        try:
            hk = state.global_binds.get("set_region")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and not state.region_lock and run_in_thread(state.ui_queue.put, set_and_save_region))
            
            hk = state.global_binds.get("toggle_region_lock")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(trigger_region_lock))
            
            hk = state.global_binds.get("toggle_engine")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(self.trigger_engine))
            
            hk = state.global_binds.get("toggle_ocr_engine")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_ocr_engine))
            
            hk = state.global_binds.get("toggle_auto_hide")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_auto_hide))
            
            hk = state.global_binds.get("toggle_auto")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(self.trigger_auto))
            
            def toggle_live_pause():
                state.live_subtitle_mode = not state.live_subtitle_mode
                if not state.live_subtitle_mode:
                    from core.ocr_engine import reset_ocr_translation_caches
                    reset_ocr_translation_caches()
                config.save_config()
                if hasattr(self, 'live_subtitle_cb'):
                    def _update_cb():
                        self.live_subtitle_cb.blockSignals(True)
                        self.live_subtitle_cb.setChecked(state.live_subtitle_mode)
                        self.live_subtitle_cb.blockSignals(False)
                    state.ui_queue.put(_update_cb)
                
                status = "ON" if state.live_subtitle_mode else "OFF"
                log_sys(f"[INFO] [Live] Live mode status: {status}")
                if getattr(state, "live_inpaint_mode", False):
                    msg_live = tr("msg_live_inpaint_on") if state.live_subtitle_mode else tr("msg_live_inpaint_off")
                else:
                    msg_live = tr("msg_live_on") if state.live_subtitle_mode else tr("msg_live_off")
                state.ui_queue.put(lambda: state.overlay_instance.show_message(msg_live))
                if state.out_instance:
                    state.ui_queue.put(lambda: state.out_instance.update_window_flags())
                    if not state.live_subtitle_mode:
                        state.ui_queue.put(lambda: state.out_instance.hide())
                state.ui_queue.put(self.refresh_dashboard)
                
            hk = state.global_binds.get("live_sub")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_live_pause))
            
            hk = state.global_binds.get("toggle_bg_clean")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_bg_clean))
            
            hk = state.global_binds.get("toggle_input_lock")
            if hk: add_safe_hotkey(hk, lambda: run_in_thread(self.trigger_input_lock))
            
            hk = state.global_binds.get("take_screenshot")
            if hk: 
                import core.screenshot
                add_safe_hotkey(hk, lambda: run_in_thread(core.screenshot.take_dual_screenshot))

            hk = state.global_binds.get("toggle_anime4k_theater")
            if hk:
                add_safe_hotkey(hk, lambda: run_in_thread(self.launch_anime4k_scale))

            hk = state.global_binds.get("lunahook_dual_translate")
            if hk:
                def _trigger_dual_tr():
                    from core.lunahook_service import LunaHookService
                    ls = LunaHookService.get_instance()
                    ls.trigger_stage2_translation()
                add_safe_hotkey(hk, lambda: run_in_thread(_trigger_dual_tr))
            
            for p_id, p_data in state.profiles.items():
                act_key = p_data.get("binds", {}).get("activate", "")
                if act_key:
                    add_safe_hotkey(act_key, lambda pid=p_id: not_locked() and run_in_thread(switch_profile_by_id, pid))

            p_binds = state.profiles[state.current_profile_id].get("binds", {})
            
            hk = p_binds.get("translate")
            if hk: add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(translate_now))
            
            def _do_hide_and_purge():
                import core.ocr_engine as ocr_eng
                ocr_eng.reset_ocr_translation_caches()
                if state.out_instance:
                    state.ui_queue.put(lambda: state.out_instance.hide_overlay())
                if getattr(state, "live_inpaint_instance", None):
                    state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
                if getattr(state, "luna_out_instance", None):
                    state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

            hk = p_binds.get("hide")
            if hk: add_safe_hotkey(hk, lambda: can_prof() and run_in_thread(_do_hide_and_purge))
                
            sims = state.profiles[state.current_profile_id].get("simulations", [])
            for sim in sims:
                trig = sim.get("trigger")
                targ = sim.get("target")
                if trig and targ:
                    add_safe_hotkey(trig, lambda t=targ: can_prof() and run_in_thread(input_sim.simulate_keypress, t))
                    
        except Exception as e:
            log_sys(f"[ERROR] [Keybind] Key binding error: {e}")
        
        # Refresh dynamic Anime4K hotkey labels whenever keybindings are updated
        self.refresh_anime4k_hotkey_labels()

