# -*- coding: utf-8 -*-
"""
Tower of Babel - Global Actions and Key Display Helpers
Provides hotkey formatting and system toggle actions dispatched across UI pages.
"""

import ctypes
import threading
import state
import config
from locales import tr
from ui.logger import log_sys


def get_key_display_name(key_str):
    """Formats raw key strings or scancodes into human-readable display titles."""
    if not key_str:
        return tr("not_bound")
    key_str = str(key_str).strip()
    if key_str.startswith("mouse_"):
        return key_str.replace("mouse_", "Mouse ").title()
    if key_str.startswith("sc:"):
        try:
            scan_code = int(key_str.split(":")[1])
            lParam = scan_code << 16
            lParam |= (1 << 25)
            buf = ctypes.create_unicode_buffer(128)
            res = ctypes.windll.user32.GetKeyNameTextW(lParam, buf, 128)
            if res > 0:
                return buf.value.upper()
            return f"KEY {scan_code}"
        except Exception:
            pass
    return str(key_str).upper()


def switch_profile_by_id(p_id):
    """Switches active profile by id, resets caches, hides overlays, and refreshes UI."""
    if state.current_profile_id == p_id:
        return
    state.current_profile_id = p_id
    config.save_config()
    import core.ocr_engine as ocr_engine
    ocr_engine.reset_ocr_translation_caches()
    if getattr(state, "out_instance", None):
        state.ui_queue.put(lambda: state.out_instance.hide_overlay())
    if getattr(state, "live_inpaint_instance", None):
        state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
    if getattr(state, "luna_out_instance", None):
        state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

    if getattr(state, "app_instance", None):
        if hasattr(state.app_instance, "profile_menu") and state.app_instance.profile_menu:
            state.ui_queue.put(lambda: state.app_instance.profile_menu.setCurrentText(state.profiles[state.current_profile_id]["name"]))
        state.ui_queue.put(lambda: state.app_instance.populate_keybinds())
        state.ui_queue.put(lambda: state.app_instance.apply_keybindings())
        state.ui_queue.put(lambda: state.app_instance.refresh_dashboard())

    msg = state.profiles[state.current_profile_id]["name"]
    log_sys(f"[INFO] [Config] Profile changed: {msg}")
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(msg))


def toggle_translation_engine():
    """Cycles through translation engine backends and restarts Chrome services if needed."""
    current = getattr(state, "translation_engine", "google_api")
    order = ["google_web_rpc", "google_api", "ts_google", "ts_bing", "ts_yandex", "google", "yandex_chrome"]
    try:
        idx = order.index(current)
        next_eng = order[(idx + 1) % len(order)]
    except ValueError:
        next_eng = "google_web_rpc"

    state.translation_engine = next_eng
    import core.ocr_engine as ocr_engine
    ocr_engine.reset_ocr_translation_caches()
    import core.translation as trans_mod

    # Cleanly stop previous Chrome & Node to prevent ghost processes
    trans_mod.stop_google()

    if next_eng in ["google", "yandex_chrome"]:
        if next_eng == "google":
            msg = "Google Chrome (JS)"
        else:
            msg = "Yandex Translate (JS)"
        threading.Thread(target=trans_mod.start_google, daemon=True).start()
    else:
        if next_eng == "google_web_rpc":
            msg = "Google Web RPC"
        elif next_eng == "google_api":
            msg = "Google Quick (translate_a/single)"
        elif next_eng == "ts_google":
            msg = "Translators (Google)"
        elif next_eng == "ts_bing":
            msg = "Translators (Bing)"
        elif next_eng == "ts_yandex":
            msg = "Translators (Yandex)"
        else:
            msg = next_eng

    config.save_config()
    log_sys(f"[INFO] [Config] Engine changed: {msg}")
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"Engine: {msg}"))
    if getattr(state, "app_instance", None):
        state.ui_queue.put(lambda: state.app_instance.update_status())
        state.ui_queue.put(lambda: state.app_instance.refresh_dashboard())


def toggle_auto_hide():
    """Toggles live overlay auto-hide setting."""
    state.auto_hide_enabled = not state.auto_hide_enabled
    config.save_config()
    status = "ON" if state.auto_hide_enabled else "OFF"
    log_sys(f"[INFO] [Config] Auto hide: {status}")
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"Auto Hide: {status}"))
    if getattr(state, "app_instance", None):
        state.ui_queue.put(lambda: state.app_instance.update_status())


def toggle_bg_clean():
    """Toggles visual novel background cache cleaner."""
    state.bg_clean_enabled = not state.bg_clean_enabled
    config.save_config()
    status = "ON" if state.bg_clean_enabled else "OFF"
    log_sys(f"[INFO] [Config] VN Cache: {status}")
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"VN Cache: {status}"))
    if getattr(state, "app_instance", None):
        state.ui_queue.put(lambda: state.app_instance.update_status())


def toggle_input_lock():
    """Toggles user input lock for mouse and keyboard simulation safety."""
    state.input_locked = not state.input_locked
    status_str = "ON (LOCKED)" if state.input_locked else "OFF (UNLOCKED)"
    log_sys(f"[INFO] [Config] Lock status: {status_str}")
    if state.input_locked and getattr(state, "out_instance", None):
        state.ui_queue.put(lambda: state.out_instance.hide())
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"Lock: {'ON' if state.input_locked else 'OFF'}"))
    if getattr(state, "app_instance", None):
        state.ui_queue.put(lambda: state.app_instance.update_status())


def toggle_auto_mode():
    """Toggles periodic auto-translation mode."""
    state.auto_mode = not state.auto_mode
    status = "ON" if state.auto_mode else "OFF"
    log_sys(f"[INFO] [Config] Auto translation: {status}")
