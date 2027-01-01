import atexit
import ctypes
from ctypes import wintypes
import time
import unicodedata
import keyboard
import threading
import state
from core.logger import log_sys
from locales import tr

_hook_tracker_lock = threading.Lock()
_hook_tracker_installed = False
_tracked_hhooks = []
_tracked_hook_tids = set()
_WM_QUIT = 0x0012
_WM_NULL = 0x0000


_startup_hkl = 0
_NON_CHAR_SCANCODES = frozenset({
    1, 14, 15, 28, 29, 42, 54, 56, 57, 58,
    59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70,
})
_MAPVK_VK_TO_CHAR = 2
_MAPVK_VSC_TO_VK_EX = 3
_SHORTCUT_MODIFIERS = ("ctrl", "alt", "windows")

_NON_DECOMPOSING_LATIN_MAP = str.maketrans({
    "ı": "i", "I": "i", "İ": "i",
    "ş": "s", "Ş": "s",
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u",
    "ö": "o", "Ö": "o",
    "ß": "ss", "ẞ": "ss",
    "æ": "ae", "Æ": "ae",
    "œ": "oe", "Œ": "oe",
    "ø": "o", "Ø": "o",
    "ł": "l", "Ł": "l",
    "đ": "d", "Đ": "d",
})


def _normalize_key_name(name: str) -> str:
    """Normalize key names without decomposing Turkish dotted capital I into i + U+0307."""
    if not name:
        return ""
    return str(name).replace("İ", "i").lower().replace("\u0307", "")


def _normalize_tr_chars(s: str) -> str:
    """Fold Turkish and Latin diacritics into ASCII lowercase for prefix matching."""
    if not s:
        return ""
    mapped = str(s).translate(_NON_DECOMPOSING_LATIN_MAP)
    decomposed = unicodedata.normalize("NFKD", mapped)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.lower()


def _extract_letter_char(char: str) -> str:
    """Return char when it represents a single letter (with optional combining marks), else empty string."""
    if not char:
        return ""
    base = "".join(c for c in unicodedata.normalize("NFKD", char) if not unicodedata.combining(c))
    if len(base) == 1 and base.isalpha():
        return char
    return ""


def _is_vk_physically_down(vk: int) -> bool:
    try:
        user32 = ctypes.windll.user32
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def _get_current_thread_hkl() -> int:
    try:
        user32 = ctypes.windll.user32
        fn = user32.GetKeyboardLayout
        if isinstance(fn, ctypes._CFuncPtr):
            fn.argtypes = [wintypes.DWORD]
            fn.restype = ctypes.c_void_p
        return int(fn(0) or 0)
    except Exception:
        return 0


def _get_foreground_hkl() -> int:
    try:
        user32 = ctypes.windll.user32
        get_fg = user32.GetForegroundWindow
        get_tid = user32.GetWindowThreadProcessId
        get_hkl = user32.GetKeyboardLayout
        if isinstance(get_fg, ctypes._CFuncPtr):
            get_fg.argtypes = []
            get_fg.restype = wintypes.HWND
        if isinstance(get_tid, ctypes._CFuncPtr):
            get_tid.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            get_tid.restype = wintypes.DWORD
        if isinstance(get_hkl, ctypes._CFuncPtr):
            get_hkl.argtypes = [wintypes.DWORD]
            get_hkl.restype = ctypes.c_void_p
        hwnd = get_fg()
        if not hwnd:
            return 0
        tid = get_tid(hwnd, None)
        return int(get_hkl(tid) or 0)
    except Exception:
        return 0


def _map_scancode_char(scan_code: int, hkl: int) -> str:
    try:
        user32 = ctypes.windll.user32
        map_vk = user32.MapVirtualKeyExW
        if isinstance(map_vk, ctypes._CFuncPtr):
            map_vk.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
            map_vk.restype = wintypes.UINT
        hkl_arg = ctypes.c_void_p(int(hkl)) if hkl else None
        vk = map_vk(int(scan_code), _MAPVK_VSC_TO_VK_EX, hkl_arg)
        if not vk:
            return ""
        val = map_vk(int(vk), _MAPVK_VK_TO_CHAR, hkl_arg)
        # Skip dead keys (high bit set).
        if val & 0x80000000:
            return ""
        code = val & 0xFFFF
        return chr(code) if code >= 0x20 else ""
    except Exception:
        return ""


def _resolve_live_event_char(event) -> str:
    """Resync stuck keyboard._winkeyboard modifier flags and remap across HKL changes on real events."""
    raw_name = getattr(event, "name", "") or ""
    if not isinstance(event, keyboard.KeyboardEvent):
        return raw_name

    altgr_was_stuck = False
    try:
        import keyboard._winkeyboard as winkeyboard
        if getattr(winkeyboard, "shift_is_pressed", False):
            if not (_is_vk_physically_down(0xA0) or _is_vk_physically_down(0xA1)):
                winkeyboard.shift_is_pressed = False
        if getattr(winkeyboard, "altgr_is_pressed", False):
            if not _is_vk_physically_down(0xA5):
                winkeyboard.altgr_is_pressed = False
                altgr_was_stuck = True
    except Exception:
        pass

    fg_hkl = _get_foreground_hkl()
    hkl_changed = bool(_startup_hkl and fg_hkl and fg_hkl != _startup_hkl)
    if (altgr_was_stuck or hkl_changed) and not getattr(event, "is_keypad", False):
        sc = int(getattr(event, "scan_code", 0) or 0)
        if 1 <= sc < 0x54 and sc not in _NON_CHAR_SCANCODES:
            mapped = _map_scancode_char(sc, fg_hkl or _startup_hkl)
            if mapped:
                return mapped
    return raw_name


def _has_shortcut_modifier_held(event, held_keys) -> bool:
    """Return True when Ctrl, Alt, or Windows is held, pruning stale flags on real hook events."""
    if isinstance(event, keyboard.KeyboardEvent):
        if _is_vk_physically_down(0xA2) or _is_vk_physically_down(0xA3):
            return True
        if "ctrl" in held_keys:
            held_keys.discard("ctrl")
        if "alt" in held_keys and not (_is_vk_physically_down(0xA4) or _is_vk_physically_down(0xA5)):
            held_keys.discard("alt")
        if "windows" in held_keys and not (_is_vk_physically_down(0x5B) or _is_vk_physically_down(0x5C)):
            held_keys.discard("windows")
    return any(m in held_keys for m in _SHORTCUT_MODIFIERS)


def install_managed_keyboard_hook_tracker():
    """Wrap keyboard._winkeyboard.SetWindowsHookEx to capture real HHOOK handles and hook thread IDs."""
    global _hook_tracker_installed, _startup_hkl
    with _hook_tracker_lock:
        if _hook_tracker_installed:
            return True
        if not _startup_hkl:
            _startup_hkl = _get_current_thread_hkl()
        try:
            import keyboard._winkeyboard as winkeyboard
        except Exception:
            return False

        orig_set_hook = getattr(winkeyboard, "SetWindowsHookEx", None)
        if orig_set_hook is None:
            return False
        if getattr(orig_set_hook, "_babil_managed", False) is True:
            _hook_tracker_installed = True
            return True

        def _managed_set_windows_hook_ex(id_hook, lpfn, hmod, dw_thread_id):
            hhook = orig_set_hook(id_hook, lpfn, hmod, dw_thread_id)
            if hhook:
                try:
                    tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
                except Exception:
                    tid = 0
                with _hook_tracker_lock:
                    if hhook not in _tracked_hhooks:
                        _tracked_hhooks.append(hhook)
                    if tid:
                        _tracked_hook_tids.add(tid)
            return hhook

        _managed_set_windows_hook_ex._babil_managed = True
        _managed_set_windows_hook_ex._orig_fn = orig_set_hook
        winkeyboard.SetWindowsHookEx = _managed_set_windows_hook_ex

        # Fix keyboard 0.13.5 listen() bug: it passed a NULL LPMSG() pointer and inverted GetMessage check.
        orig_listen = getattr(winkeyboard, "listen", None)
        if orig_listen is not None and getattr(orig_listen, "_babil_managed", False) is not True:
            def _managed_listen(callback):
                winkeyboard.prepare_intercept(callback)
                msg = winkeyboard.MSG()
                lpmsg = ctypes.byref(msg)
                while winkeyboard.GetMessage(lpmsg, 0, 0, 0) > 0:
                    winkeyboard.TranslateMessage(lpmsg)
                    winkeyboard.DispatchMessage(lpmsg)

            _managed_listen._babil_managed = True
            _managed_listen._orig_fn = orig_listen
            winkeyboard.listen = _managed_listen

        _hook_tracker_installed = True
        atexit.register(uninstall_keyboard_hook)
        return True


def uninstall_keyboard_hook():
    """Remove all tracked WH_KEYBOARD_LL hooks, wake their message loops, and release only blocked keys."""
    _cancel_pending_target_word()

    listener = getattr(keyboard, "_listener", None)
    if listener is not None and getattr(listener, "listening", False):
        try:
            keyboard.unhook_all()
        except Exception:
            pass
    elif listener is not None:
        # Clear hook registries directly so unhook_all() never calls start_if_necessary() on exit.
        for attr in ("blocking_keys", "nonblocking_keys", "blocking_hotkeys", "nonblocking_hotkeys"):
            tbl = getattr(listener, attr, None)
            if hasattr(tbl, "clear"):
                try:
                    tbl.clear()
                except Exception:
                    pass
        for attr in ("blocking_hooks", "handlers"):
            lst = getattr(listener, attr, None)
            if hasattr(lst, "clear"):
                try:
                    lst.clear()
                except Exception:
                    pass

    with _hook_tracker_lock:
        hhooks = list(_tracked_hhooks)
        _tracked_hhooks.clear()
        tids = set(_tracked_hook_tids)
        _tracked_hook_tids.clear()

    listening_thread = getattr(listener, "listening_thread", None) if listener is not None else None
    if listening_thread is not None and listening_thread.is_alive():
        tid = getattr(listening_thread, "native_id", None)
        if tid:
            tids.add(int(tid))

    user32 = getattr(ctypes, "windll", None)
    user32 = getattr(user32, "user32", None) if user32 is not None else None
    if user32 is not None:
        unhook_fn = getattr(user32, "UnhookWindowsHookEx", None)
        if unhook_fn is not None:
            if isinstance(unhook_fn, ctypes._CFuncPtr):
                unhook_fn.argtypes = [wintypes.HHOOK]
                unhook_fn.restype = wintypes.BOOL
            for hhook in hhooks:
                try:
                    unhook_fn(hhook)
                except Exception:
                    pass

        post_msg_fn = getattr(user32, "PostThreadMessageW", None)
        if post_msg_fn is not None:
            if isinstance(post_msg_fn, ctypes._CFuncPtr):
                post_msg_fn.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                post_msg_fn.restype = wintypes.BOOL
            for tid in tids:
                try:
                    post_msg_fn(tid, _WM_QUIT, 0, 0)
                except Exception:
                    pass

    if listening_thread is not None and listening_thread.is_alive() and listening_thread is not threading.current_thread():
        try:
            listening_thread.join(timeout=0.05)
        except Exception:
            pass

    if listener is not None and hasattr(listener, "listening"):
        try:
            listener.listening = False
        except Exception:
            pass

    blocked = list(_blocked_keys_down)
    _blocked_keys_down.clear()
    _blocked_scancodes_down.clear()
    _held_keys.clear()
    for key in blocked:
        try:
            keyboard.release(key)
        except Exception:
            pass

# ================= 0. DIRECT INPUT FOR GAMES =================
SendInput = ctypes.windll.user32.SendInput

class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong),
                ("wParamL", ctypes.c_short),
                ("wParamH", ctypes.c_ushort)]

class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput),
                ("mi", MouseInput),
                ("hi", HardwareInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong),
                ("ii", Input_I)]

# Standardized DirectInput Scan Codes
DIK_MAPPING = {
    "escape": 0x01, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B,
    "minus": 0x0C, "equals": 0x0D, "backspace": 0x0E, "tab": 0x0F, "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16, "i": 0x17, "o": 0x18, "p": 0x19, "left bracket": 0x1A, "right bracket": 0x1B, "enter": 0x1C, "left ctrl": 0x1D, "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24, "k": 0x25, "l": 0x26, "semicolon": 0x27, "apostrophe": 0x28, "grave": 0x29, "left shift": 0x2A, "backslash": 0x2B, "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32, "comma": 0x33, "period": 0x34, "slash": 0x35, "right shift": 0x36, "multiply": 0x37, "left alt": 0x38, "space": 0x39, "caps lock": 0x3A,
    "f1": 0x3B, "f2": 0x3C, "f3": 0x3D, "f4": 0x3E, "f5": 0x3F, "f6": 0x40, "f7": 0x41, "f8": 0x42, "f9": 0x43, "f10": 0x44, "num lock": 0x45, "scroll lock": 0x46,
    "up": 0xC8, "left": 0xCB, "right": 0xCD, "down": 0xD0, "insert": 0xD2, "delete": 0xD3, "home": 0xC7, "end": 0xCF, "page up": 0xC9, "page down": 0xD1, "right alt": 0xB8, "right ctrl": 0x9D, "divide": 0xB5
}

MOUSE_KEYS = {
    0x01: "mouse_left",
    0x02: "mouse_right",
    0x04: "mouse_mid",
    0x05: "mouse_x1",
    0x06: "mouse_x2"
}

def PressKey(hexKeyCode):
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.ki = KeyBdInput(0, hexKeyCode, 0x0008, 0, ctypes.pointer(extra))
    x = Input(ctypes.c_ulong(1), ii_)
    SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))

def ReleaseKey(hexKeyCode):
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.ki = KeyBdInput(0, hexKeyCode, 0x0008 | 0x0002, 0, ctypes.pointer(extra))
    x = Input(ctypes.c_ulong(1), ii_)
    SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))

def PressMouse(dwFlags, mouseData=0):
    try:
        extra = ctypes.c_ulong(0)
        ii_ = Input_I()
        ii_.mi = MouseInput(0, 0, mouseData, dwFlags, 0, ctypes.pointer(extra))
        x = Input(ctypes.c_ulong(0), ii_)
        res = SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))
        if res == 0:
            ctypes.windll.user32.mouse_event(dwFlags, 0, 0, mouseData, 0)
    except Exception:
        try:
            ctypes.windll.user32.mouse_event(dwFlags, 0, 0, mouseData, 0)
        except Exception:
            pass

def ReleaseMouse(dwFlags, mouseData=0):
    try:
        extra = ctypes.c_ulong(0)
        ii_ = Input_I()
        ii_.mi = MouseInput(0, 0, mouseData, dwFlags, 0, ctypes.pointer(extra))
        x = Input(ctypes.c_ulong(0), ii_)
        res = SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))
        if res == 0:
            ctypes.windll.user32.mouse_event(dwFlags, 0, 0, mouseData, 0)
    except Exception:
        try:
            ctypes.windll.user32.mouse_event(dwFlags, 0, 0, mouseData, 0)
        except Exception:
            pass

MOUSE_CLICK_MAPPINGS = {
    # Left click
    "mouse_left": (0x0002, 0x0004, 0),
    "left_click": (0x0002, 0x0004, 0),
    "leftclick": (0x0002, 0x0004, 0),
    "mouse1": (0x0002, 0x0004, 0),
    "mouse_1": (0x0002, 0x0004, 0),
    
    # Right click
    "mouse_right": (0x0008, 0x0010, 0),
    "right_click": (0x0008, 0x0010, 0),
    "rightclick": (0x0008, 0x0010, 0),
    "mouse2": (0x0008, 0x0010, 0),
    "mouse_2": (0x0008, 0x0010, 0),
    
    # Middle click
    "mouse_mid": (0x0020, 0x0040, 0),
    "mouse_middle": (0x0020, 0x0040, 0),
    "middle_click": (0x0020, 0x0040, 0),
    "mid_click": (0x0020, 0x0040, 0),
    "mouse3": (0x0020, 0x0040, 0),
    "mouse_3": (0x0020, 0x0040, 0),
    
    # X1 (Thumb Back)
    "mouse_x1": (0x0080, 0x0100, 1),
    "xbutton1": (0x0080, 0x0100, 1),
    "mouse4": (0x0080, 0x0100, 1),
    "mouse_4": (0x0080, 0x0100, 1),
    
    # X2 (Thumb Forward)
    "mouse_x2": (0x0080, 0x0100, 2),
    "xbutton2": (0x0080, 0x0100, 2),
    "mouse5": (0x0080, 0x0100, 2),
    "mouse_5": (0x0080, 0x0100, 2),
}

def simulate_mouse_click(button_name):
    btn = str(button_name).lower().replace(" ", "_").strip()
    if btn not in MOUSE_CLICK_MAPPINGS:
        return False
        
    down_flag, up_flag, mouse_data = MOUSE_CLICK_MAPPINGS[btn]
    state._is_simulating = True
    try:
        PressMouse(down_flag, mouse_data)
        time.sleep(0.05)
        ReleaseMouse(up_flag, mouse_data)
    except Exception as ex:
        log_sys(f"[Mouse Sim Error] Failed to simulate mouse click for {btn}: {ex}")
    finally:
        state._is_simulating = False
    return True

def game_keypress(key_name):
    """Custom key press function for games, matching the string sent from UI."""
    key_name_str = str(key_name).strip()
    clean_name = key_name_str.lower().replace(" ", "_")
    
    # 1. Mouse click simulation
    if simulate_mouse_click(clean_name):
        return
        
    # 2. Scan code
    if clean_name.startswith("sc:"):
        state._is_simulating = True
        try:
            sc = int(clean_name.split(":")[1])
            keyboard.send(sc)
        except Exception as ex:
            log_sys(f"[Key Sim Error] Failed to send scan code {clean_name}: {ex}")
        finally:
            state._is_simulating = False
        return
            
    # 3. DirectInput Scan Code mapping
    hex_code = DIK_MAPPING.get(clean_name) or DIK_MAPPING.get(key_name_str.lower())
    if hex_code:
        state._is_simulating = True
        try:
            PressKey(hex_code)
            time.sleep(0.05) # Keystroke duration delay.
            ReleaseKey(hex_code)
        except Exception as ex:
            log_sys(f"[Key Sim Error] Failed to send DirectInput key {key_name_str}: {ex}")
        finally:
            state._is_simulating = False
        return

    # 4. Fallback to standard keyboard.send
    state._is_simulating = True
    try:
        keyboard.send(key_name_str)
    except Exception as ex:
        log_sys(f"[Key Sim Error] Failed to send key {key_name_str}: {ex}")
    finally:
        state._is_simulating = False

def simulate_keypress(key_name):
    game_keypress(key_name)

def mouse_listener():
    user32 = ctypes.windll.user32
    try:
        import win32gui
    except Exception:
        win32gui = None
    state_dict = {}
    last_left_state = False
    click_times = []
    
    while not state.shutdown_event.is_set():
        if not state.input_locked:
            simulating = getattr(state, "_is_simulating", False)
            # 1. Hotkeys and custom mouse bindings
            try:
                selecting_region = getattr(state, "_region_selecting", False)
                for vk, cb in list(state.current_mouse_binds.items()):
                    is_pressed = (user32.GetAsyncKeyState(vk) & 0x8000) != 0
                    was_pressed = state_dict.get(vk, False)
                    if is_pressed and not was_pressed and not simulating and not selecting_region:
                        # Dispatch binding asynchronously so heavy callbacks never stall polling.
                        threading.Thread(target=cb, daemon=True).start()
                    state_dict[vk] = is_pressed
            except Exception:
                pass
                
            # Legacy live subtitle triple-click edit mode is disabled when C# BabilBoxOverlay handles box controls directly.
            try:
                if getattr(state, "live_subtitle_mode", False) and not getattr(state, "box_overlay_enabled", True) and win32gui is not None:
                    # Check left mouse button (0x01)
                    left_pressed = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0
                    if left_pressed and not last_left_state and not simulating:
                        # Left mouse button down event.
                        cursor_pos = win32gui.GetCursorPos()
                        geom = getattr(state, "live_sub_geom", None)
                        if geom:
                            x, y, w, h = geom
                            if x <= cursor_pos[0] <= x + w and y <= cursor_pos[1] <= y + h:
                                now = time.time()
                                click_times.append(now)
                                # Keep only clicks within last 0.5s
                                click_times = [t for t in click_times if now - t <= 0.5]
                                if len(click_times) >= 3:
                                    # Triple click detected inside region.
                                    state.region_lock = not state.region_lock
                                    import config
                                    config.save_config()
                                    if state.out_instance:
                                        if not state.region_lock:
                                            state.ui_queue.put(lambda: state.out_instance.enable_edit_mode())
                                        else:
                                            state.ui_queue.put(lambda: state.out_instance.auto_lock())
                                    click_times = []
                    last_left_state = left_pressed
            except Exception:
                pass
                
        if state.shutdown_event.wait(0.02):
            break

_word_translate_cache = {}
_word_translate_cache_lock = threading.Lock()
_WORD_CACHE_MAX = 512
_word_translate_seq = 0
_word_seq_lock = threading.Lock()
_tail_absorb_remaining = ""
_tail_absorb_until = 0.0
_last_ocr_wake_time = 0.0


def _do_word_translate(word, req_seq=None):
    from core.translation import google_js_translate, translate_lunahook_step, translate_fast_api
    try:
        word_map = getattr(state, "word_map", {})
        query_word = word_map.get(word, word) if isinstance(word_map, dict) else word

        from core.lunahook_service import LunaHookService
        ls = LunaHookService.get_instance()
        attached_pid = getattr(ls, "attached_pid", None)
        ls_attached = bool(attached_pid is not None and int(attached_pid) > 0)
        luna_active = getattr(state, "lunahook_connected", False) or getattr(state, "textractor_connected", False) or ls_attached
        dual_active = getattr(state, "lunahook_dual_translate_enabled", False)

        # 1. Determine active engine, language pair, and pipeline stage based on current user mode
        if luna_active and dual_active:
            # In dual translation mode, route target word to Stage 2 engine.
            active_eng = getattr(state, "lunahook_stage2_engine", None) or getattr(state, "translation_engine", "google_api")
            s_src = getattr(state, "lunahook_stage2_src", None) or "en"
            s_tgt = getattr(state, "lunahook_stage2_tgt", None) or "tr"
            stage_idx = 2
        elif luna_active:
            # In single translation mode, route target word to Stage 1 engine.
            active_eng = getattr(state, "lunahook_stage1_engine", None) or getattr(state, "translation_engine", "google_api")
            s_src = getattr(state, "lunahook_stage1_src", None) or getattr(state, "source_lang", "ja")
            s_tgt = getattr(state, "lunahook_stage1_tgt", None) or getattr(state, "target_lang", "tr")
            stage_idx = 1
        else:
            # Standard OCR Mode: routes to primary translation engine
            active_eng = getattr(state, "translation_engine", "google_api")
            s_src = getattr(state, "source_lang", "auto")
            s_tgt = getattr(state, "target_lang", "tr")
            stage_idx = 1

        # Enforce English-to-target language pair when query word is ASCII (e.g. game dialogue vocabulary)
        if query_word.isascii():
            s_src = "en"
            if s_tgt == "en":
                s_tgt = "tr"

        active_str = str(active_eng).strip().lower()
        is_local_engine = (
            active_str.startswith("quickmt_") or
            active_str.startswith("local_") or
            active_str == "local_llm" or
            active_str.endswith(".gguf")
        )
        cache_key = (query_word.strip().lower(), str(s_src).lower(), str(s_tgt).lower(), active_str)

        with _word_translate_cache_lock:
            translated = _word_translate_cache.get(cache_key)

        delay = getattr(state, "word_overlay_delay", 1.8)
        overlay = getattr(state, "overlay_instance", None)

        if not translated:
            if overlay is not None:
                stale = False
                if req_seq is not None:
                    with _word_seq_lock:
                        stale = (req_seq != _word_translate_seq)
                if not stale:
                    state.ui_queue.put(lambda q=query_word, d=delay: overlay.show_message(f"[{q}] -> ...", d))

            if is_local_engine:
                try:
                    translated = translate_lunahook_step(query_word, engine=active_eng, src_lang=s_src, target_lang=s_tgt, stage=stage_idx)
                except Exception as ex:
                    log_sys(f"[WARN] [LunaHook TargetWord] Local Stage {stage_idx} translation error for '{query_word}': {ex}")
                    translated = None
            elif active_str == "google_api":
                try:
                    translated = translate_fast_api(query_word, src_lang=s_src, target_lang=s_tgt)
                except Exception as ex:
                    log_sys(f"[DEBUG] [TargetWord] Fast API translation failed: {ex}")
                    translated = None

                if not translated or translated.startswith("[System]") or translated.startswith("[Sistem]") or translated.strip().lower() == query_word.strip().lower():
                    try:
                        translated = translate_lunahook_step(query_word, engine="google_api", src_lang=s_src, target_lang=s_tgt, stage=stage_idx)
                    except Exception as ex:
                        log_sys(f"[WARN] [LunaHook TargetWord] Stage {stage_idx} translation error for '{query_word}': {ex}")
                        translated = None
            else:
                # Route to the user's currently active engine (Chrome JS, Web RPC, Translators, etc.).
                try:
                    translated = translate_lunahook_step(query_word, engine=active_eng, src_lang=s_src, target_lang=s_tgt, stage=stage_idx)
                except Exception as ex:
                    log_sys(f"[WARN] [LunaHook TargetWord] Engine '{active_eng}' translation error for '{query_word}': {ex}")
                    translated = None

                if not translated or translated.startswith("[System]") or translated.startswith("[Sistem]") or translated.strip().lower() == query_word.strip().lower():
                    try:
                        translated = translate_fast_api(query_word, src_lang=s_src, target_lang=s_tgt)
                    except Exception:
                        translated = google_js_translate(query_word)

            if translated and not translated.startswith("[System]") and not translated.startswith("[Sistem]"):
                with _word_translate_cache_lock:
                    if len(_word_translate_cache) >= _WORD_CACHE_MAX:
                        _word_translate_cache.pop(next(iter(_word_translate_cache)))
                    _word_translate_cache[cache_key] = translated

        if translated and not translated.startswith("[System]") and not translated.startswith("[Sistem]"):
            if req_seq is not None:
                with _word_seq_lock:
                    if req_seq != _word_translate_seq:
                        return
            try:
                from core.logger import log_trans
                log_trans(f"[Target Word] [{query_word}] -> {translated}")
            except Exception:
                pass
            if overlay is not None:
                state.ui_queue.put(lambda q=query_word, t=translated, d=delay: overlay.show_message(f"[{q}] -> {t}", d))
    except Exception as e:
        log_sys(f"[ERROR] [WordTranslate] Target word not found/translated: {e}")

_pending_word = None
_pending_timer = None
_pending_lock = threading.RLock()
_pending_gen = 0

def _trigger_target_word(word, matched_prefix="", expected_gen=None):
    global _pending_word, _pending_timer, _pending_gen, _word_translate_seq, _tail_absorb_remaining, _tail_absorb_until
    with _pending_lock:
        if expected_gen is not None and expected_gen != _pending_gen:
            return
        _pending_gen += 1
        if _pending_timer is not None:
            _pending_timer.cancel()
            _pending_timer = None
        _pending_word = None
        state.typing_buffer = ""
        if matched_prefix:
            norm_w = "".join(c for c in _normalize_tr_chars(word) if c.isalpha())
            norm_p = _normalize_tr_chars(matched_prefix)
            if norm_w.startswith(norm_p) and len(norm_w) > len(norm_p):
                _tail_absorb_remaining = norm_w[len(norm_p):]
                _tail_absorb_until = time.time() + 0.35
            else:
                _tail_absorb_remaining = ""
                _tail_absorb_until = 0.0
        else:
            _tail_absorb_remaining = ""
            _tail_absorb_until = 0.0
    with _word_seq_lock:
        _word_translate_seq += 1
        seq = _word_translate_seq
    if getattr(state, "in_game_word_translate", False) or getattr(state, "word_learning_enabled", False):
        threading.Thread(target=_do_word_translate, args=(word, seq), daemon=True).start()

def _cancel_pending_target_word():
    global _pending_word, _pending_timer, _pending_gen
    with _pending_lock:
        _pending_gen += 1
        if _pending_timer is not None:
            _pending_timer.cancel()
            _pending_timer = None
        _pending_word = None

def _schedule_pending_target_word(word, delay=None):
    global _pending_word, _pending_timer, _pending_gen
    if delay is None:
        delay = getattr(state, "target_word_debounce_delay", 0.4)
    with _pending_lock:
        if _pending_timer is not None:
            _pending_timer.cancel()
        _pending_gen += 1
        gen = _pending_gen
        _pending_word = word
        _pending_timer = threading.Timer(delay, _trigger_target_word, args=(word,), kwargs={"expected_gen": gen})
        _pending_timer.daemon = True
        _pending_timer.start()

def sync_typing_buffer_for_word_pool(new_unique, new_map):
    """Synchronize typing_buffer and pending match state under lock when word_pool updates."""
    global _tail_absorb_remaining, _tail_absorb_until
    with _pending_lock:
        active_buf = getattr(state, "typing_buffer", "")
        is_actively_typing = bool(active_buf) and (time.time() - getattr(state, "last_typing_time", 0.0)) < 1.2
        if new_unique and is_actively_typing:
            status, target_word, prefix, _ = _find_best_word_match(active_buf, new_unique, new_map)
            if status == 'unique':
                if len(prefix) >= 2:
                    _trigger_target_word(target_word, matched_prefix=prefix)
            elif status == 'pending_exact':
                _schedule_pending_target_word(target_word)
            elif status == 'ambiguous':
                pass
            else:
                _cancel_pending_target_word()
                state.typing_buffer = ""
                _tail_absorb_remaining = ""
                _tail_absorb_until = 0.0
        else:
            _cancel_pending_target_word()
            state.typing_buffer = ""
            _tail_absorb_remaining = ""
            _tail_absorb_until = 0.0

KEY_COORDS = {
    'q': (1, 0.0), 'w': (1, 1.0), 'e': (1, 2.0), 'r': (1, 3.0), 't': (1, 4.0),
    'y': (1, 5.0), 'u': (1, 6.0), 'i': (1, 7.0), 'o': (1, 8.0), 'p': (1, 9.0),
    'a': (2, 0.3), 's': (2, 1.3), 'd': (2, 2.3), 'f': (2, 3.3), 'g': (2, 4.3),
    'h': (2, 5.3), 'j': (2, 6.3), 'k': (2, 7.3), 'l': (2, 8.3),
    'z': (3, 0.8), 'x': (3, 1.8), 'c': (3, 2.8), 'v': (3, 3.8), 'b': (3, 4.8),
    'n': (3, 5.8), 'm': (3, 6.8)
}

def _key_dist(c1, c2):
    if c1 == c2:
        return 0.0
    if c1 not in KEY_COORDS or c2 not in KEY_COORDS:
        return 4.0
    import math
    p1 = KEY_COORDS[c1]
    p2 = KEY_COORDS[c2]
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

def _prefix_fuzzy_score(typed, target_prefix):
    """Scores keyboard-proximity substitutions or single adjacent transpositions for 3+ char prefixes."""
    if len(typed) != len(target_prefix) or len(typed) < 3:
        return 999.0
    for i in range(len(typed) - 1):
        if typed[i] != target_prefix[i] and typed[i] == target_prefix[i + 1] and typed[i + 1] == target_prefix[i]:
            if typed[:i] == target_prefix[:i] and typed[i + 2:] == target_prefix[i + 2:]:
                return 1.1
    total_dist = 0.0
    mismatches = 0
    for c1, c2 in zip(typed, target_prefix):
        if c1 == c2:
            continue
        mismatches += 1
        d = _key_dist(c1, c2)
        if d > 1.25:
            return 999.0
        total_dist += d
    if mismatches > 1:
        return 999.0
    return total_dist

def _find_best_word_match(buf, word_pool, word_map=None):
    """
    Evaluates buf against word_pool by testing suffixes from longest down to 1 character.
    Deduplicates candidates by canonical word_map target so inflection/accent variants
    do not falsely block unique prefix triggers.
    Returns: (status, target_word, prefix, matches)
      - status: 'unique', 'pending_exact', 'ambiguous', or 'none'
    """
    if not word_pool or not buf:
        return ('none', None, '', [])

    norm_buf = _normalize_tr_chars(buf)
    norm_pool = [(_normalize_tr_chars(w), w) for w in word_pool]

    def _canon_key(orig):
        if isinstance(word_map, dict) and orig in word_map:
            return _normalize_tr_chars(str(word_map[orig]))
        return _normalize_tr_chars(orig)

    # Exact suffix prefix matching down to 1 character
    for k in range(len(norm_buf), 0, -1):
        prefix = norm_buf[-k:]
        matches = [orig for norm, orig in norm_pool if norm.startswith(prefix)]
        if not matches:
            continue

        unique_canons = {_canon_key(orig) for orig in matches}
        if len(unique_canons) == 1:
            return ('unique', matches[0], prefix, matches)

        exact_matches = [orig for norm, orig in norm_pool if norm == prefix]
        if exact_matches:
            return ('pending_exact', exact_matches[0], prefix, matches)
        else:
            return ('ambiguous', matches[0], prefix, matches)

    # Keyboard proximity / typo fallback for buffers with 3 or more characters
    if len(norm_buf) >= 3:
        for k in range(len(norm_buf), 2, -1):
            prefix = norm_buf[-k:]
            candidates = []
            for norm, orig in norm_pool:
                if len(norm) < k:
                    continue
                score = _prefix_fuzzy_score(prefix, norm[:k])
                if score < 900.0:
                    candidates.append((score, orig))
            if candidates:
                candidates.sort(key=lambda x: x[0])
                best_score = candidates[0][0]
                best = [w for s, w in candidates if s <= best_score + 0.1]
                best_canons = {_canon_key(w) for w in best}
                if len(best_canons) == 1:
                    return ('unique', best[0], prefix, best)
                else:
                    return ('ambiguous', best[0], prefix, best)

    return ('none', None, '', [])

def _normalize_hotkey_token(token: str) -> str:
    """Normalizes key and modifier names into canonical hotkey tokens."""
    t = _normalize_key_name(str(token).strip())
    if not t:
        return ""
    if "ctrl" in t:
        return "ctrl"
    if "shift" in t:
        return "shift"
    if "alt" in t:
        return "alt"
    if t in ("windows", "left windows", "right windows", "win", "left win", "right win"):
        return "windows"
    if t == "plus":
        return "+"
    return t


def _parse_combo_hotkey(hk: str):
    """Parses a '+'-separated combo hotkey into (modifiers, trigger) or None."""
    if not isinstance(hk, str):
        return None
    raw = hk.strip().lower()
    if not raw or "+" not in raw or raw in ("+", "plus"):
        return None

    if raw.endswith("++"):
        mod_parts = raw[:-2].split("+")
        trigger_raw = "+"
    else:
        parts = raw.split("+")
        mod_parts = parts[:-1]
        trigger_raw = parts[-1]

    mods = [_normalize_hotkey_token(m) for m in mod_parts if m.strip()]
    trigger_norm = _normalize_hotkey_token(trigger_raw)
    if not mods or not trigger_norm:
        return None
    return (mods, trigger_norm)


# Scan codes shared on Windows between numpad digits/operators and navigation/punctuation keys.
_AMBIGUOUS_SCANCODES = {53, 71, 72, 73, 75, 77, 79, 80, 81, 82, 83}
_KEY_NAME_ALIASES = {
    "del": "delete",
    "ins": "insert",
    "pgup": "page up",
    "pgdn": "page down",
    **{f"num {d}": str(d) for d in range(10)},
}


def _canonical_trigger_name(name: str) -> str:
    """Normalizes a key name and resolves common aliases into canonical trigger form."""
    tok = _normalize_hotkey_token(name)
    return _KEY_NAME_ALIASES.get(tok, tok)


def _event_matches_hotkey_trigger(event, hk_trigger_norm: str) -> bool:
    """Disambiguates keys sharing Windows scan codes by comparing canonical event names."""
    if getattr(event, "scan_code", None) not in _AMBIGUOUS_SCANCODES:
        return True
    ev_name = _canonical_trigger_name(getattr(event, "name", "") or "")
    if not ev_name:
        return True
    return ev_name == _canonical_trigger_name(hk_trigger_norm)


def _resolve_manual_hotkey_dispatch(
    hotkeys, char_lower, norm_char, scan_code, held_keys, blocked_keys_down, block_it
):
    """Resolves whether a program hotkey must be dispatched manually due to hook suppression.

    Returns (func, is_combo_match).
    """
    if not hotkeys:
        return (None, False)

    held_norm = {_normalize_hotkey_token(k) for k in held_keys}
    blocked_norm = {_normalize_hotkey_token(k) for k in blocked_keys_down}
    trigger_norm = _normalize_hotkey_token(char_lower)

    # Check multi-key combos first so e.g. ctrl+v takes precedence over single-key v.
    best_mods = None
    best_func = None
    for hk, f in hotkeys.items():
        parsed = _parse_combo_hotkey(hk)
        if not parsed:
            continue
        mods, hk_trigger = parsed
        if hk_trigger in (trigger_norm, char_lower, norm_char) and all(m in held_norm for m in mods):
            if best_mods is None or len(mods) > len(best_mods):
                best_mods = mods
                best_func = f

    if best_func is not None:
        # Dispatch manually only if at least one key in the combo was suppressed from keyboard.add_hotkey.
        combo_suppressed = bool(block_it or any(m in blocked_norm for m in best_mods))
        return (best_func if combo_suppressed else None, True)

    if not block_it:
        return (None, False)

    func = hotkeys.get(char_lower)
    if not func and norm_char in hotkeys:
        func = hotkeys.get(norm_char)
    if not func and trigger_norm in hotkeys:
        func = hotkeys.get(trigger_norm)
    if not func and trigger_norm == "+":
        func = hotkeys.get("plus")
    if not func:
        func = hotkeys.get(scan_code)
    return (func, False)


# Keys to block from OS/game (besides alphabet); keep Ctrl unblocked for OS/app shortcuts.
_EXTRA_BLOCK_KEYS = {"left", "right", "up", "down"}
_blocked_keys_down = set()
_blocked_scancodes_down = {}
_held_keys = set()


def _is_ui_foreground_window() -> bool:
    """Return True when the registered UI process owns the foreground window (or no UI PID is set)."""
    ui_pid = int(getattr(state, "ui_process_pid", 0) or 0)
    if ui_pid <= 0:
        return True
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        fg_pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(fg_pid))
        return int(fg_pid.value) == ui_pid
    except Exception:
        return False


def is_target_word_block_paused() -> bool:
    """Return whether Target Word blocking is paused for UI input, auto-clearing if UI lost foreground."""
    if not getattr(state, "target_word_block_paused", False):
        return False
    if not _is_ui_foreground_window():
        state.target_word_block_paused = False
        return False
    return True


def set_target_word_block_paused(paused: bool) -> bool:
    """Temporarily suspend or resume Target Word keyboard blocking without changing persisted settings."""
    global _tail_absorb_remaining, _tail_absorb_until
    is_paused = bool(paused)
    state.target_word_block_paused = is_paused
    if is_paused:
        with _pending_lock:
            _cancel_pending_target_word()
            state.typing_buffer = ""
            _tail_absorb_remaining = ""
            _tail_absorb_until = 0.0
        blocked = list(_blocked_keys_down)
        _blocked_keys_down.clear()
        _blocked_scancodes_down.clear()
        for key in blocked:
            try:
                keyboard.release(key)
            except Exception:
                pass
    return is_paused

def typing_tracker_loop():
    global _startup_hkl
    if not _startup_hkl:
        _startup_hkl = _get_current_thread_hkl()
    cached_excluded_raw = None
    cached_excluded_set = set()

    def on_key(e):
        global _blocked_keys_down, _blocked_scancodes_down, _held_keys, _tail_absorb_remaining, _tail_absorb_until, _last_ocr_wake_time
        nonlocal cached_excluded_raw, cached_excluded_set
        try:
            if getattr(state, "_is_simulating", False) or getattr(state, "is_assigning_hotkey", False):
                return True
                
            char = _resolve_live_event_char(e)
            if not char:
                return True
            char_lower = _normalize_key_name(char)
            sc = getattr(e, "scan_code", None)
            
            # Normalize modifiers for tracking
            norm_char = char_lower
            if "ctrl" in char_lower: norm_char = "ctrl"
            elif "shift" in char_lower: norm_char = "shift"
            elif "alt" in char_lower: norm_char = "alt"
            elif "win" in char_lower: norm_char = "windows"

            if e.event_type == keyboard.KEY_DOWN:
                _held_keys.add(norm_char)
            elif e.event_type == keyboard.KEY_UP:
                _held_keys.discard(norm_char)

            # Pass key-up event if matching key-down was not suppressed.
            if e.event_type == keyboard.KEY_UP:
                sc_blocked = sc is not None and sc in _blocked_scancodes_down
                if char_lower in _blocked_keys_down or sc_blocked:
                    _blocked_keys_down.discard(char_lower)
                    if sc_blocked:
                        prev_name = _blocked_scancodes_down.pop(sc)
                        _blocked_keys_down.discard(prev_name)
                    stale_scs = [k for k, v in _blocked_scancodes_down.items() if v == char_lower]
                    for stale_sc in stale_scs:
                        _blocked_scancodes_down.pop(stale_sc, None)
                    return False  # Suppress key-up to match suppressed key-down.
                return True  # Pass unsuppressed key-up event.
            
            # From here on, it is a KEY_DOWN event.
            if state.input_locked:
                return True
            if is_target_word_block_paused():
                return True
            if not (getattr(state, "word_learning_enabled", False) or getattr(state, "in_game_word_translate", False)):
                return True

            # Resolve exclusion and blocking status before hotkey dispatch to avoid double firing.
            excluded_raw = getattr(state, "target_word_excluded_keys", ["w", "a", "s", "d"])
            raw_sig = tuple(excluded_raw) if isinstance(excluded_raw, (list, set)) else excluded_raw
            if raw_sig != cached_excluded_raw:
                if isinstance(excluded_raw, str):
                    cached_excluded_set = {_normalize_key_name(k.strip()) for k in excluded_raw.split(",") if k.strip()}
                elif isinstance(excluded_raw, (list, tuple, set)):
                    cached_excluded_set = {_normalize_key_name(str(k).strip()) for k in excluded_raw if str(k).strip()}
                else:
                    cached_excluded_set = set()
                cached_excluded_raw = raw_sig
            excluded_set = cached_excluded_set

            letter_char = _extract_letter_char(char)
            shortcut_mod_held = _has_shortcut_modifier_held(e, _held_keys)
            is_excluded = (char_lower in excluded_set or norm_char in excluded_set or char in excluded_set)
            is_blocked_key = bool(letter_char) or char_lower in _EXTRA_BLOCK_KEYS
            block_it = bool(
                is_blocked_key
                and getattr(state, "target_word_block_keyboard", False)
                and not is_excluded
                and not shortcut_mod_held
            )

            func, is_combo_match = _resolve_manual_hotkey_dispatch(
                getattr(state, "_program_hotkeys", {}),
                char_lower,
                norm_char,
                sc,
                _held_keys,
                _blocked_keys_down,
                block_it,
            )
            if func:
                threading.Thread(target=func, daemon=True).start()

            if is_blocked_key:
                if block_it:
                    # Track both key name and scan code so KEY_UP matches across Shift/Caps changes.
                    _blocked_keys_down.add(char_lower)
                    if sc is not None:
                        _blocked_scancodes_down[sc] = char_lower
                
                # Update typing buffer for letter keys unless part of a shortcut chord.
                if letter_char and not is_combo_match and not shortcut_mod_held:
                    norm_c = _normalize_tr_chars(letter_char) or char_lower
                    now_ts = time.time()
                    word_pool = []
                    status = 'none'

                    with _pending_lock:
                        _cancel_pending_target_word()
                        # Absorb immediate follow-through letters of an already-triggered word.
                        if _tail_absorb_remaining and now_ts <= _tail_absorb_until and _tail_absorb_remaining.startswith(norm_c):
                            _tail_absorb_remaining = _tail_absorb_remaining[len(norm_c):]
                            _tail_absorb_until = now_ts + 0.25 if _tail_absorb_remaining else 0.0
                        else:
                            _tail_absorb_remaining = ""
                            _tail_absorb_until = 0.0

                            state.typing_buffer += norm_c
                            state.last_typing_time = now_ts
                            if len(state.typing_buffer) > 20:
                                state.typing_buffer = state.typing_buffer[-20:]

                            buf = state.typing_buffer
                            word_pool = getattr(state, "word_pool", [])
                            word_map = getattr(state, "word_map", None)

                            status, target_word, prefix, matches = _find_best_word_match(buf, word_pool, word_map)
                            if status == 'unique':
                                if len(prefix) >= 2:
                                    _trigger_target_word(target_word, matched_prefix=prefix)
                            elif status == 'pending_exact':
                                _schedule_pending_target_word(target_word)
                            elif status == 'ambiguous':
                                pass
                            elif status == 'none':
                                pass

                    if (not word_pool or status == 'none') and not (
                        getattr(state, "lunahook_connected", False) or getattr(state, "textractor_connected", False)
                    ):
                        if now_ts - _last_ocr_wake_time >= 0.6:
                            _last_ocr_wake_time = now_ts
                            try:
                                from core.ocr_engine import wake_background_ocr
                                wake_background_ocr(delay=0.0)
                            except Exception:
                                pass
                
                if block_it:
                    return False  # Block KEY_DOWN from OS/game
                else:
                    return True  # Pass KEY_DOWN to OS/game

            if char_lower == "backspace":
                with _pending_lock:
                    _tail_absorb_remaining = ""
                    _tail_absorb_until = 0.0
                    if state.typing_buffer:
                        _cancel_pending_target_word()
                        state.typing_buffer = state.typing_buffer[:-1]
                        state.last_typing_time = time.time()
                        buf = state.typing_buffer
                        word_pool = getattr(state, "word_pool", [])
                        word_map = getattr(state, "word_map", None)
                        status, target_word, prefix, matches = _find_best_word_match(buf, word_pool, word_map)
                        if status == 'unique':
                            if len(prefix) >= 2:
                                _trigger_target_word(target_word, matched_prefix=prefix)
                        elif status == 'pending_exact':
                            _schedule_pending_target_word(target_word)
                        elif status == 'ambiguous':
                            pass
            elif char_lower in ["space", "enter"]:
                with _pending_lock:
                    _tail_absorb_remaining = ""
                    _tail_absorb_until = 0.0
                    confirmed_word = _pending_word
                    if not confirmed_word and state.typing_buffer:
                        word_pool = getattr(state, "word_pool", [])
                        word_map = getattr(state, "word_map", None)
                        _, cand_word, _, _ = _find_best_word_match(state.typing_buffer, word_pool, word_map)
                        confirmed_word = cand_word
                    if confirmed_word:
                        _trigger_target_word(confirmed_word)
                    else:
                        _cancel_pending_target_word()
                        state.typing_buffer = ""
            elif char_lower in ["tab", "escape"]:
                with _pending_lock:
                    _tail_absorb_remaining = ""
                    _tail_absorb_until = 0.0
                    _cancel_pending_target_word()
                    state.typing_buffer = ""
            
            return True  # pass everything else through
        except Exception as ex:
            log_sys(f"[Keyboard Hook Error] Error in on_key: {ex}")
            return True

    # Track real Win32 HHOOK handles before keyboard installs the low-level hook.
    install_managed_keyboard_hook_tracker()
    # Store hook reference so it can be re-registered after keyboard.unhook_all().
    state._typing_hook_fn = on_key
    keyboard.hook(on_key, suppress=True)

    # Use THREAD_PRIORITY_ABOVE_NORMAL (1) so the hook stays responsive without starving OS input/DWM threads.
    try:
        keyboard._listener.start_if_necessary()
        thread = keyboard._listener.listening_thread
        if thread and hasattr(thread, 'native_id'):
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenThread(0x0020, False, thread.native_id)
            if handle:
                kernel32.SetThreadPriority(handle, 1)  # THREAD_PRIORITY_ABOVE_NORMAL
                kernel32.CloseHandle(handle)
    except Exception as ex:
        log_sys(f"[Keyboard] Could not set thread priority: {ex}")
    
    while not state.shutdown_event.is_set():
        if getattr(state, "word_learning_enabled", False) or getattr(state, "in_game_word_translate", False):
            inactivity_timeout = max(1.5, float(getattr(state, "target_word_debounce_delay", 0.4)) + 0.5)
            with _pending_lock:
                if state.typing_buffer and (time.time() - state.last_typing_time) > inactivity_timeout:
                    _cancel_pending_target_word()
                    state.typing_buffer = ""
                    _tail_absorb_remaining = ""
                    _tail_absorb_until = 0.0
        if state.shutdown_event.wait(0.3):
            break

