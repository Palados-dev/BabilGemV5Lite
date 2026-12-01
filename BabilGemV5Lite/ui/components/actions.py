# -*- coding: utf-8 -*-
"""
Tower of Babel - Global Actions and Key Display Helpers
Provides hotkey formatting and system toggle actions dispatched across UI pages.
"""

import ctypes
import threading
import time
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

    # Stop existing browser processes before starting engine
    trans_mod.stop_google()
    try:
        from core.local_llm_engine import unload_local_llm_if_unused
        unload_local_llm_if_unused(notify_ui=True, async_unload=True)
    except Exception:
        pass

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


_last_lock_toggle_ts = 0.0
_lock_sleep_lock = threading.Lock()
_lock_sleep_timer = None
_lock_sleep_generation = 0
_lock_snapshot = {}
LOCK_TRANSLATION_UNLOAD_DELAY_SEC = 20.0


def _unload_translation_engines_for_lock(expected_gen):
    """Unloads translation models and browser JS services after prolonged lock."""
    global _lock_sleep_timer
    with _lock_sleep_lock:
        if expected_gen != _lock_sleep_generation or not getattr(state, "input_locked", False):
            return

    try:
        from core.local_llm_engine import get_local_engine

        llm = get_local_engine()
        if llm.is_model_loaded():
            model_name = llm.get_loaded_model_name()
            with _lock_sleep_lock:
                if expected_gen != _lock_sleep_generation or not getattr(state, "input_locked", False):
                    return
                _lock_snapshot["local_llm_model"] = model_name
            llm.unload_model()
            app_inst = getattr(state, "app_instance", None)
            if app_inst:
                state.ui_queue.put(app_inst._update_vram_status_ui)
                state.ui_queue.put(app_inst.refresh_dashboard)
    except Exception as e:
        log_sys(f"[WARN] [LockSleep] Local LLM unload error: {e}")

    try:
        import core.translation as trans_mod

        chrome_active = bool(
            trans_mod.browser_service_s1.ready
            or trans_mod.browser_service_s1.starting
            or trans_mod.browser_service_s2.ready
            or trans_mod.browser_service_s2.starting
            or trans_mod.google_ready
            or trans_mod.google_starting
            or (
                trans_mod.is_chrome_needed()
                and (
                    getattr(trans_mod.browser_service_s1, "chrome_proc", None) is not None
                    or getattr(trans_mod.browser_service_s1, "node_proc", None) is not None
                    or getattr(trans_mod.browser_service_s2, "chrome_proc", None) is not None
                    or getattr(trans_mod.browser_service_s2, "node_proc", None) is not None
                )
            )
        )
        if chrome_active:
            with _lock_sleep_lock:
                if expected_gen != _lock_sleep_generation or not getattr(state, "input_locked", False):
                    return
                _lock_snapshot["chrome_was_active"] = True
            trans_mod.stop_google(force=True)
    except Exception as e:
        log_sys(f"[WARN] [LockSleep] Browser JS unload error: {e}")

    with _lock_sleep_lock:
        if expected_gen == _lock_sleep_generation:
            _lock_snapshot["engines_unloaded"] = True
            _lock_sleep_timer = None
    log_sys("[INFO] [LockSleep] Locked for 20s: Translation engines unloaded from VRAM & RAM.")


def _handle_input_locked():
    """Immediately frees OCR/inpaint VRAM and schedules translation unload in 20s."""
    global _lock_sleep_timer, _lock_sleep_generation, _lock_snapshot
    import core.ocr_engine as ocr_engine

    with _lock_sleep_lock:
        _lock_sleep_generation += 1
        gen = _lock_sleep_generation
        if _lock_sleep_timer is not None:
            _lock_sleep_timer.cancel()
            _lock_sleep_timer = None

        inpaint_engine = ""
        if getattr(state, "manga_aot", None) is not None or getattr(state, "manga_aot_loading", False):
            inpaint_engine = "manga_aot"
        elif getattr(state, "lama_inpaint", None) is not None or getattr(state, "lama_loading", False):
            inpaint_engine = "lama"

        _lock_snapshot = {
            "ocr_was_loaded": getattr(ocr_engine, "_ocr_instance", None) is not None,
            "inpaint_engine": inpaint_engine,
            "local_llm_model": "",
            "chrome_was_active": False,
            "engines_unloaded": False,
        }

        timer = threading.Timer(
            LOCK_TRANSLATION_UNLOAD_DELAY_SEC,
            _unload_translation_engines_for_lock,
            args=(gen,),
        )
        timer.daemon = True
        _lock_sleep_timer = timer
        timer.start()

    def _release_ocr_inpaint():
        with _lock_sleep_lock:
            if gen != _lock_sleep_generation or not getattr(state, "input_locked", False):
                return
        try:
            ocr_engine.release_ocr_and_inpaint_vram()
            log_sys("[INFO] [LockSleep] Input locked: OCR and Inpaint models unloaded from VRAM.")
        except Exception as e:
            log_sys(f"[WARN] [LockSleep] OCR/Inpaint unload error: {e}")
        try:
            import core.pyanime4k_service as py4k_svc
            py4k_svc.unload_pyanime4k()
        except Exception as e:
            log_sys(f"[WARN] [LockSleep] PyAnime4K unload error: {e}")

    threading.Thread(target=_release_ocr_inpaint, daemon=True).start()


def _handle_input_unlocked():
    """Cancels pending lock-sleep unload and restores unloaded engines in parallel."""
    global _lock_sleep_timer, _lock_sleep_generation, _lock_snapshot

    with _lock_sleep_lock:
        _lock_sleep_generation += 1
        gen = _lock_sleep_generation
        if _lock_sleep_timer is not None:
            _lock_sleep_timer.cancel()
            _lock_sleep_timer = None
        snapshot = dict(_lock_snapshot)
        _lock_snapshot.clear()

    def _should_abort():
        return getattr(state, "input_locked", False) or gen != _lock_sleep_generation

    def _restore_ocr():
        if _should_abort():
            return
        if snapshot.get("ocr_was_loaded") and getattr(state, "ocr_engine", "rapidocr") == "rapidocr":
            try:
                import core.ocr_engine as ocr_engine

                ocr_engine.get_rapidocr_instance()
            except Exception as e:
                log_sys(f"[WARN] [LockSleep] OCR restore error: {e}")

    def _restore_inpaint():
        if _should_abort():
            return
        inp = snapshot.get("inpaint_engine", "")
        try:
            if inp == "manga_aot":
                import core.manga_aot_utils as manga_aot_utils

                manga_aot_utils.load_manga_aot()
            elif inp == "lama":
                import core.lama_utils as lama_utils

                lama_utils.load_lama()
        except Exception as e:
            log_sys(f"[WARN] [LockSleep] Inpaint restore error: {e}")

    def _restore_local_llm():
        if _should_abort():
            return
        model_name = snapshot.get("local_llm_model", "")
        if snapshot.get("engines_unloaded") and model_name:
            try:
                from core.local_llm_engine import get_local_engine

                get_local_engine().load_model(model_name)
                app_inst = getattr(state, "app_instance", None)
                if app_inst:
                    state.ui_queue.put(app_inst.refresh_dashboard)
                    state.ui_queue.put(app_inst._update_vram_status_ui)
            except Exception as e:
                log_sys(f"[WARN] [LockSleep] Local LLM restore error: {e}")

    def _restore_chrome():
        if _should_abort():
            return
        if snapshot.get("engines_unloaded") and snapshot.get("chrome_was_active"):
            try:
                import core.translation as trans_mod

                if trans_mod.is_chrome_needed():
                    trans_mod.start_google()
            except Exception as e:
                log_sys(f"[WARN] [LockSleep] Browser JS restore error: {e}")

    threading.Thread(target=_restore_ocr, daemon=True).start()
    threading.Thread(target=_restore_inpaint, daemon=True).start()
    threading.Thread(target=_restore_local_llm, daemon=True).start()
    threading.Thread(target=_restore_chrome, daemon=True).start()
    log_sys("[INFO] [LockSleep] Input unlocked: Restoring OCR, Inpaint, and translation engines.")


def toggle_input_lock():
    """Toggles user input lock for mouse and keyboard simulation safety."""
    global _last_lock_toggle_ts
    now = time.monotonic()
    if now - _last_lock_toggle_ts < 0.3:
        return
    _last_lock_toggle_ts = now
    state.input_locked = not state.input_locked
    status_str = "ON (LOCKED)" if state.input_locked else "OFF (UNLOCKED)"
    log_sys(f"[INFO] [Config] Lock status: {status_str}")
    if state.input_locked and getattr(state, "out_instance", None):
        state.ui_queue.put(lambda: state.out_instance.hide())
    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"Lock: {'ON' if state.input_locked else 'OFF'}"))
    if getattr(state, "app_instance", None):
        state.ui_queue.put(lambda: state.app_instance.update_status())
    if state.input_locked:
        _handle_input_locked()
    else:
        _handle_input_unlocked()


def toggle_auto_mode():
    """Toggles periodic auto-translation mode."""
    state.auto_mode = not state.auto_mode
    status = "ON" if state.auto_mode else "OFF"
    log_sys(f"[INFO] [Config] Auto translation: {status}")


_borderless_trigger_lock = threading.Lock()
_last_borderless_trigger = 0.0


def trigger_borderless_fullscreen(preferred_hwnd=None, from_ui_button=False):
    """Toggles Win32 borderless fullscreen mode for the active or selected game window."""
    global _last_borderless_trigger
    with _borderless_trigger_lock:
        now_m = time.monotonic()
        if (now_m - _last_borderless_trigger) < 0.4:
            return
        _last_borderless_trigger = now_m

    from core.window_utils import toggle_borderless_fullscreen

    fallback_hwnd = preferred_hwnd if preferred_hwnd else getattr(state, "anime4k_target_hwnd", None)
    if from_ui_button:
        status, title = toggle_borderless_fullscreen(hwnd=fallback_hwnd, fallback_hwnd=None)
    else:
        status, title = toggle_borderless_fullscreen(hwnd=None, fallback_hwnd=fallback_hwnd)

    label = title or "Window"
    if status == "enabled":
        log_sys(f"[INFO] [Borderless] Enabled for '{label}'.")
        msg = tr("msg_borderless_on")
    elif status == "disabled":
        log_sys(f"[INFO] [Borderless] Restored original frame for '{label}'.")
        msg = tr("msg_borderless_off")
    elif status == "need_windowed":
        log_sys(f"[WARN] [Borderless] '{label}' is in Exclusive Fullscreen; press Alt+Enter first.")
        msg = tr("msg_borderless_need_windowed")
    else:
        log_sys("[WARN] [Borderless] No valid target window found.")
        msg = tr("msg_borderless_no_window")

    if getattr(state, "overlay_instance", None):
        state.ui_queue.put(lambda m=msg: state.overlay_instance.show_message(m))


def apply_configured_keybindings(app_ref):
    """
    Registers all global, profile, and simulation hotkeys without requiring
    KeybindsPage UI widgets to be instantiated first.
    """
    import threading
    import keyboard
    import core.input_sim as input_sim
    from core.ocr_engine import translate_now, toggle_ocr_engine
    from ui.components.dialogs import set_and_save_region

    keyboard.unhook_all()
    if hasattr(state, '_typing_hook_fn') and state._typing_hook_fn:
        keyboard.hook(state._typing_hook_fn, suppress=True)
    state.current_mouse_binds.clear()
    state._program_hotkeys = {}

    def not_locked():
        return not state.input_locked

    def can_prof():
        return not state.input_locked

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
        if app_ref and hasattr(app_ref, "refresh_dashboard"):
            state.ui_queue.put(app_ref.refresh_dashboard)

    def safe_wrapper(f):
        def wrapped(*args, **kwargs):
            try:
                f(*args, **kwargs)
            except Exception as ex:
                log_sys(f"[Keyboard Error] Error running hotkey: {ex}")
        return wrapped

    def _register_disambiguated_hotkey(hk, callback):
        keyboard._listener.start_if_necessary()
        steps = keyboard.parse_hotkey_combinations(hk)
        if len(steps) == 1:
            parsed = input_sim._parse_combo_hotkey(hk)
            hk_trigger_norm = parsed[1] if parsed else input_sim._normalize_hotkey_token(hk)

            def handler(e):
                if e.event_type == keyboard.KEY_UP and e.scan_code in keyboard._logically_pressed_keys:
                    return True
                if e.event_type == keyboard.KEY_DOWN and input_sim._event_matches_hotkey_trigger(e, hk_trigger_norm):
                    return callback()
                return False

            keyboard._add_hotkey_step(handler, steps[0], False)
            return
        keyboard.add_hotkey(hk, callback, suppress=False, trigger_on_release=False)

    def add_safe_hotkey(hk_str, func):
        if not hk_str:
            return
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
            _register_disambiguated_hotkey(hk, wrapped_func)
            state._program_hotkeys[hk] = wrapped_func
            if hk in ("alt", "ctrl", "shift"):
                state._program_hotkeys[f"left {hk}"] = wrapped_func
                state._program_hotkeys[f"right {hk}"] = wrapped_func
        except Exception as e:
            log_sys(f"[Keyboard Error] Failed to assign shortcut ({hk}): {e}")

    try:
        hk = state.global_binds.get("set_region")
        if hk:
            _last_region_hk = [0.0]

            def _trigger_set_region():
                if not_locked() and not state.region_lock and not getattr(state, "_region_selecting", False):
                    now_m = time.monotonic()
                    if (now_m - _last_region_hk[0]) < 0.45:
                        return
                    _last_region_hk[0] = now_m
                    state.ui_queue.put(set_and_save_region)

            add_safe_hotkey(hk, lambda: run_in_thread(_trigger_set_region))

        hk = state.global_binds.get("toggle_region_lock")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(trigger_region_lock))

        hk = state.global_binds.get("toggle_engine")
        if hk and app_ref:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(app_ref.trigger_engine))

        hk = state.global_binds.get("toggle_ocr_engine")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_ocr_engine))

        hk = state.global_binds.get("toggle_auto_hide")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_auto_hide))

        hk = state.global_binds.get("toggle_auto")
        if hk and app_ref:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(app_ref.trigger_auto))

        def toggle_live_pause():
            state.live_subtitle_mode = not state.live_subtitle_mode
            if not state.live_subtitle_mode:
                from core.ocr_engine import reset_ocr_translation_caches
                reset_ocr_translation_caches()
            config.save_config()
            if app_ref and "livesub" in getattr(app_ref, "pages", {}) and hasattr(app_ref, "live_subtitle_cb"):
                def _update_cb():
                    app_ref.live_subtitle_cb.blockSignals(True)
                    app_ref.live_subtitle_cb.setChecked(state.live_subtitle_mode)
                    app_ref.live_subtitle_cb.blockSignals(False)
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
            if app_ref and hasattr(app_ref, "refresh_dashboard"):
                state.ui_queue.put(app_ref.refresh_dashboard)

        hk = state.global_binds.get("live_sub")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_live_pause))

        hk = state.global_binds.get("toggle_bg_clean")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(toggle_bg_clean))

        hk = state.global_binds.get("toggle_input_lock")
        if hk and app_ref:
            add_safe_hotkey(hk, lambda: run_in_thread(app_ref.trigger_input_lock))

        hk = state.global_binds.get("take_screenshot")
        if hk:
            import core.screenshot
            add_safe_hotkey(hk, lambda: run_in_thread(core.screenshot.take_dual_screenshot))

        hk = state.global_binds.get("toggle_anime4k_theater")
        if hk and app_ref:
            add_safe_hotkey(hk, lambda: run_in_thread(app_ref.launch_anime4k_scale))

        hk = state.global_binds.get("toggle_borderless_fullscreen")
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(trigger_borderless_fullscreen, None, False))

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
        if hk:
            add_safe_hotkey(hk, lambda: not_locked() and run_in_thread(translate_now))

        def _do_hide_and_purge():
            import core.ocr_engine as ocr_eng
            keep_wl = (
                getattr(state, "word_learning_enabled", False)
                or getattr(state, "in_game_word_translate", False)
            ) and not (
                getattr(state, "lunahook_connected", False)
                or getattr(state, "textractor_connected", False)
            )
            # Preserve New Text baseline across hide clicks (e.g. mouse_left advancing VN dialogue)
            ocr_eng.reset_ocr_translation_caches(
                preserve_tsuki=bool(getattr(state, "live_sub_tsuki_mode", False)),
                preserve_word_pool=keep_wl,
            )
            if state.out_instance:
                state.ui_queue.put(lambda: state.out_instance.hide_overlay())
            if getattr(state, "live_inpaint_instance", None):
                state.ui_queue.put(lambda: state.live_inpaint_instance.hide_overlay())
            if getattr(state, "luna_out_instance", None):
                state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
            if keep_wl:
                ocr_eng.wake_background_ocr(delay=0.25)

        hk = p_binds.get("hide")
        if hk:
            add_safe_hotkey(hk, lambda: can_prof() and run_in_thread(_do_hide_and_purge))

        sims = state.profiles[state.current_profile_id].get("simulations", [])
        for sim in sims:
            trig = sim.get("trigger")
            targ = sim.get("target")
            if trig and targ:
                add_safe_hotkey(trig, lambda t=targ: can_prof() and run_in_thread(input_sim.simulate_keypress, t))

    except Exception as e:
        log_sys(f"[ERROR] [Keybind] Key binding error: {e}")

    if app_ref and hasattr(app_ref, "refresh_anime4k_hotkey_labels"):
        app_ref.refresh_anime4k_hotkey_labels()
