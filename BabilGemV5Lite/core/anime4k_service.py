import os
import sys
import time
import json
import ctypes
from ctypes import wintypes
import subprocess
import psutil

import state
import config
from ui.logger import log_sys
from core.pyanime4k_service import (
    upscale_image,
    get_window_list,
    get_processor
)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Virtual key codes
VK_MENU = 0x12       # Alt
VK_SHIFT = 0x10      # Shift
VK_CONTROL = 0x11    # Ctrl
VK_LWIN = 0x5B       # Win
VK_A = 0x41          # A
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

# Anime4K base shader chains in Magpie (Lossless Scaling Mode)
# Pure CNN 2x Super-Resolution WITHOUT destructive Restore or Denoise passes.
# Video denoise and aggressive line restoration destroy visual novel gradients, causing JPEG-like posterization.
ANIME4K_BASE_EFFECTS = {
    "Anime4K (Large)": [
        {"name": "Anime4K\\Anime4K_Upscale_L"}
    ],
    "Anime4K (Very Large)": [
        {"name": "Anime4K\\Anime4K_Upscale_VL"}
    ],
    "Anime4K (Ultra)": [
        {"name": "Anime4K\\Anime4K_Upscale_UL"}
    ],
    "Anime4K (Small)": [
        {"name": "Anime4K\\Anime4K_Upscale_S"}
    ],
    "Anime4K (Soft Restore)": [
        {"name": "Anime4K\\Anime4K_Restore_Soft_L"},
        {"name": "Anime4K\\Anime4K_Upscale_L"}
    ],
    # Backward compatibility aliases
    "Anime4K (L)": [
        {"name": "Anime4K\\Anime4K_Upscale_L"}
    ],
    "Anime4K (VL)": [
        {"name": "Anime4K\\Anime4K_Upscale_VL"}
    ],
    "Anime4K (UL)": [
        {"name": "Anime4K\\Anime4K_Upscale_UL"}
    ],
    "Anime4K (S)": [
        {"name": "Anime4K\\Anime4K_Upscale_S"}
    ],
    "Anime4K (M)": [
        {"name": "Anime4K\\Anime4K_Upscale_L"}
    ],
}

MODEL_TO_MAGPIE_MODE_NAME = {
    "anime4k-l": "Anime4K (Large)",
    "anime4k-vl": "Anime4K (Very Large)",
    "anime4k-ul": "Anime4K (Ultra)",
    "anime4k-s": "Anime4K (Small)",
    "anime4k-soft": "Anime4K (Soft Restore)",
    "lossless-large": "Anime4K (Large)",
    "acnet-gan": "Anime4K (Large)",
    "acnet-hdn0": "Anime4K (Large)",
    "acnet-hdn1": "Anime4K (Very Large)",
    "acnet-hdn2": "Anime4K (Ultra)",
    "acnet-hdn3": "Anime4K (Ultra)",
    "arnet-hdn": "Anime4K (Soft Restore)",
    "Anime4K (S)": "Anime4K (Small)",
    "Anime4K (M)": "Anime4K (Large)",
    "Anime4K (L)": "Anime4K (Large)",
    "Anime4K (VL)": "Anime4K (Very Large)",
    "Anime4K (UL)": "Anime4K (Ultra)",
    "Anime4K (Large)": "Anime4K (Large)",
    "Anime4K (Very Large)": "Anime4K (Very Large)",
    "Anime4K (Ultra)": "Anime4K (Ultra)",
    "Anime4K (Small)": "Anime4K (Small)",
    "Anime4K (Soft Restore)": "Anime4K (Soft Restore)",
}

# Shortcut code in Magpie: 'A' (65) + Win (256) + Alt (1024) = 1345 (Win + Alt + A)
MAGPIE_SCALE_SHORTCUT_CODE = 1345

_active_config_sig = None

def get_best_device():
    """
    Returns GPU acceleration engine for the UI badge.
    Magpie uses Direct3D 11 HLSL shaders (DirectX / DirectML GPU).
    """
    return "directx"

def get_magpie_dir():
    base_dir = config.get_writable_dir()
    cand = os.path.join(base_dir, "tools", "magpie")
    if os.path.exists(cand):
        return cand
    fallback = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "magpie")
    return fallback if os.path.exists(fallback) else cand

def get_magpie_exe():
    return os.path.join(get_magpie_dir(), "Magpie.exe")

def get_magpie_config_path():
    return os.path.expandvars(r"%LOCALAPPDATA%\Magpie\config\v4\config.json")

def is_magpie_running():
    for proc in psutil.process_iter(['name']):
        try:
            if 'magpie' in proc.info['name'].lower():
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False

def stop_magpie():
    """Stops Magpie background process."""
    stopped = False
    for proc in psutil.process_iter(['name']):
        try:
            if 'magpie' in proc.info['name'].lower():
                proc.kill()
                stopped = True
        except Exception:
            pass
    if stopped:
        log_sys("[INFO] [Magpie] Scaling engine stopped.")

def hide_magpie_window():
    """Hides any visible Magpie window so it operates completely headless."""
    try:
        hwnd = user32.FindWindowW("Magpie_Main", None)
        if hwnd and user32.IsWindow(hwnd):
            user32.ShowWindow(hwnd, 0)  # 0 = SW_HIDE
            return True
    except Exception:
        pass
    return False

def get_magpie_hotkey_hwnd():
    """Finds the message-only hotkey window registered by Magpie."""
    try:
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND
        return user32.FindWindowExW(wintypes.HWND(-3), None, "Magpie_Hotkey", None)
    except Exception:
        return None

def is_magpie_scaling():
    """Returns True if Magpie is currently upscaling a window in fullscreen."""
    try:
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        hwnd = user32.FindWindowW("Window_Magpie_967EB565-6F73-4E94-AE53-00CC42592A22", None)
        return bool(hwnd and user32.IsWindow(hwnd))
    except Exception:
        return False

def ensure_magpie_running(restart_if_needed=False):
    """Ensures Magpie is active in background in 100% headless mode."""
    if is_magpie_running():
        if not restart_if_needed:
            hide_magpie_window()
            return True
        stop_magpie()
        time.sleep(0.3)

    exe = get_magpie_exe()
    if not os.path.exists(exe):
        try:
            from core.bootstrap import check_and_download_magpie
            log_sys("[INFO] [Magpie] Magpie binary not found. Downloading...")
            check_and_download_magpie()
        except Exception as e:
            log_sys(f"[WARN] [Magpie] Auto-download failed: {e}")
    if not os.path.exists(exe):
        log_sys(f"[ERROR] [Magpie] Magpie.exe not found at: {exe}")
        return False

    try:
        # Start completely hidden without showing on taskbar or screen
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE

        flags = 0
        if hasattr(subprocess, 'CREATE_NO_WINDOW'):
            flags |= subprocess.CREATE_NO_WINDOW

        p = subprocess.Popen(
            [exe, "-t"],
            cwd=get_magpie_dir(),
            startupinfo=si,
            creationflags=flags
        )
        # Wait up to 3.5s for Magpie to compile shaders & register hotkey window
        for _ in range(35):
            time.sleep(0.1)
            if get_magpie_hotkey_hwnd():
                break

        hide_magpie_window()
        log_sys(f"[INFO] [Magpie] Started Magpie DirectX scaling engine (PID: {p.pid}, Headless)")
        return True
    except Exception as e:
        log_sys(f"[ERROR] [Magpie] Failed to start Magpie: {e}")
        return False

def configure_magpie(model_name=None, fill_screen=None, fps_limit=None):
    """
    Configures Magpie v4 config.json with Anime4K shaders,
    DirectX / DirectML GPU pipeline, Alt+Shift+A hotkey, 0-second instant scaling,
    optional frame rate limiter (FPS limit),
    and Lanczos Fill mode (scalingType: 3) to eliminate side black bars when fill_screen is True.
    """
    global _active_config_sig

    cfg_path = get_magpie_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)

    cfg = {}
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    # 1. Shortcuts: Win + Alt + A (1345)
    cfg.setdefault("shortcuts", {})
    cfg["shortcuts"]["scale"] = MAGPIE_SCALE_SHORTCUT_CODE
    cfg["shortcuts"]["windowedModeScale"] = 3153

    # 2. Instant scaling (no countdown), off-screen headless window position
    cfg["countdownSeconds"] = 0
    cfg["showNotifyIcon"] = False
    cfg["simulateExclusiveFullscreen"] = False
    cfg["allowScalingMaximized"] = True
    cfg["windowPos"] = {
        "centerX": -5000.0,
        "centerY": -5000.0,
        "width": 980.0,
        "height": 690.0,
        "maximized": False
    }

    # 3. Determine Anime4K mode name, fill setting & FPS limit
    chosen_model = model_name or getattr(state, "anime4k_model", "anime4k-l")
    target_mode_name = MODEL_TO_MAGPIE_MODE_NAME.get(chosen_model, "Anime4K (Large)")
    if fill_screen is None:
        fill_screen = getattr(state, "anime4k_fill_screen", True)
    if fps_limit is None:
        fps_limit = getattr(state, "anime4k_fps_limit", 0)

    try:
        chosen_fps = int(fps_limit)
    except Exception:
        chosen_fps = 0

    sig = (target_mode_name, fill_screen, chosen_fps)

    # 4. Configure scalingModes list in config
    if "scalingModes" not in cfg or not isinstance(cfg["scalingModes"], list):
        cfg["scalingModes"] = []

    # Map existing mode names to their index
    modes_by_name = {m.get("name"): m for m in cfg["scalingModes"] if isinstance(m, dict)}

    # Resampling filter: Catmull-Rom Spline Bicubic (paramB=0.0, paramC=0.5)
    # scalingType 3 = Fill (stretch to fill monitor with zero black bars)
    # scalingType 1 = Fit (keep aspect ratio)
    scale_type = 3 if fill_screen else 1

    # Ensure all Anime4K modes exist and have pure CNN + Catmull-Rom + CAS pipeline
    for mode_name, base_chain in ANIME4K_BASE_EFFECTS.items():
        chain = [dict(e) for e in base_chain]
        
        # Pass 2: Catmull-Rom spline Bicubic interpolation (smooth, no ringing, hardware linear filtering)
        chain.append({
            "name": "Bicubic",
            "scalingType": scale_type,
            "parameters": {
                "paramB": 0.0,
                "paramC": 0.5
            }
        })

        # Pass 3: AMD FidelityFX CAS (Contrast Adaptive Sharpening) for razor-sharp 1080p native text & outlines
        chain.append({
            "name": "CAS\\CAS",
            "parameters": {
                "sharpness": 0.35
            }
        })
        
        if mode_name in modes_by_name:
            modes_by_name[mode_name]["effects"] = chain
        else:
            new_mode = {"name": mode_name, "effects": chain}
            cfg["scalingModes"].append(new_mode)
            modes_by_name[mode_name] = new_mode

    # Find the target mode index dynamically
    target_mode_idx = 0
    for idx, m in enumerate(cfg["scalingModes"]):
        if m.get("name") == target_mode_name:
            target_mode_idx = idx
            break

    # 5. Profile settings (DirectX GPU, low latency, native cursor speed, FPS limit)
    if "profiles" not in cfg or not cfg["profiles"]:
        cfg["profiles"] = [{}]

    for profile in cfg["profiles"]:
        profile["scalingMode"] = target_mode_idx
        profile["captureMethod"] = 0        # 0 = WinRT Graphics Capture (Direct3D 11 GPU)
        profile["adjustCursorSpeed"] = True # Preserves exact mouse feel
        profile["cursorScaling"] = 2        # Auto-scale cursor to match resolution
        profile["disableDirectFlip"] = True
        profile["captureTitleBar"] = False  # Borderless clean view
        profile["3DGameMode"] = False
        profile["croppingEnabled"] = False

        # Frame Rate Limiter (Throttle render loop to save GPU power)
        if chosen_fps > 0:
            profile["frameRateLimiterEnabled"] = True
            profile["maxFrameRate"] = float(chosen_fps)
        else:
            profile["frameRateLimiterEnabled"] = False
            profile["maxFrameRate"] = 60.0

    try:
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=4)
        
        needs_restart = (_active_config_sig is None or _active_config_sig != sig)
        _active_config_sig = sig

        fill_txt = "Full Screen Stretch (No Black Bars)" if fill_screen else "Aspect Ratio Preserved"
        fps_txt = f"{chosen_fps} FPS Locked" if chosen_fps > 0 else "Unlimited FPS"
        log_sys(f"[INFO] [Magpie] Configured Anime4K: {target_mode_name} (Mode #{target_mode_idx}, {fill_txt}, {fps_txt}, Win+Alt+A)")

        if needs_restart and is_magpie_running():
            ensure_magpie_running(restart_if_needed=True)

        return True
    except Exception as e:
        log_sys(f"[ERROR] [Magpie] Failed to save config: {e}")
        return False

def force_foreground_window(hwnd):
    """Robustly brings a target window to foreground without focus lock issues."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        # Unlock Windows foreground lock timeout so the target can become foreground immediately
        user32.SystemParametersInfoW(0x2001, 0, 0, 0x0002)  # SPI_SETFOREGROUNDLOCKTIMEOUT
        user32.AllowSetForegroundWindow(-1)                 # ASFW_ANY

        cur_tid = kernel32.GetCurrentThreadId()
        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd == hwnd:
            return True

        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
        target_tid = user32.GetWindowThreadProcessId(hwnd, None)

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, True)

        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, False)

        for _ in range(8):
            if user32.GetForegroundWindow() == hwnd:
                break
            time.sleep(0.03)

        return True
    except Exception as e:
        log_sys(f"[WARN] [Magpie] force_foreground_window failed: {e}")
        return False

_last_toggle_time = 0.0

def toggle_magpie_scale(target_hwnd=None):
    """
    Triggers Anime4K fullscreen scaling on the target game window on-demand.
    - When scaling is active: Stops scaling and terminates Magpie to release all RAM (0 MB).
    - When scaling is inactive: Starts Magpie headless on-demand, focuses target window, and scales.
    Includes debouncing to prevent double-triggering.
    """
    global _last_toggle_time
    now = time.time()
    if now - _last_toggle_time < 0.7:
        return
    _last_toggle_time = now

    scaling_now = is_magpie_scaling()

    if scaling_now or (is_magpie_running() and not (target_hwnd and user32.IsWindow(target_hwnd))):
        # Exit scale (Unscale) -> Signal Magpie to stop scaling, then terminate process completely
        hwnd_hotkey = get_magpie_hotkey_hwnd()
        if hwnd_hotkey:
            user32.PostMessageW(hwnd_hotkey, 0x0312, 0, 0)
            time.sleep(0.15)
        stop_magpie()
        log_sys("[INFO] [Magpie] Anime4K scale stopped and background engine terminated (0 MB RAM).")
        return

    # Enter scale -> Start Magpie on-demand only now
    configure_magpie()
    if not ensure_magpie_running():
        log_sys("[ERROR] [Magpie] Failed to start scaling engine on demand.")
        return

    # Bring target game window to foreground
    if target_hwnd and user32.IsWindow(target_hwnd):
        force_foreground_window(target_hwnd)
        time.sleep(0.12)

    # Primary method: Direct PostMessage to Magpie's Hotkey window
    hwnd_hotkey = get_magpie_hotkey_hwnd()
    if hwnd_hotkey:
        user32.PostMessageW(hwnd_hotkey, 0x0312, 0, 0)
    else:
        # Fallback method: Synthetic Win + Alt + A (WH_KEYBOARD_LL hook)
        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_MENU, 0x38, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_SHIFT, 0x2A, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0x1D, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)

        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_MENU, 0x38, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_A, 0x1E, 0, 0)
        time.sleep(0.06)
        user32.keybd_event(VK_A, 0x1E, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_MENU, 0x38, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)

    log_sys("[INFO] [Magpie] Anime4K scale started (Scale to Fullscreen).")
