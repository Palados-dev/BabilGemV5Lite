import gc
import sys
import threading
import time
import numpy as np
import cv2
from core.logger import log_sys

_processor_cache = {}
_processor_cache_lock = threading.Lock()
_cached_device = None
_pyanime4k = None      # lazy-loaded module reference
_import_failed = False  # True if pyanime4k cannot be loaded at all

def _ensure_imported():
    """Lazy-import pyanime4k safely with temporary faulthandler suspension."""
    global _pyanime4k, _import_failed
    if _pyanime4k is not None:
        return True
    if _import_failed:
        return False

    fh_was_enabled = False
    crash_file = None
    try:
        import faulthandler
        fh_was_enabled = faulthandler.is_enabled()
        if fh_was_enabled:
            main_mod = sys.modules.get("__main__")
            crash_file = getattr(main_mod, "crash_file", None)
            faulthandler.disable()
    except Exception:
        fh_was_enabled = False

    try:
        import pyanime4k
        _pyanime4k = pyanime4k
        return True
    except Exception as e:
        _import_failed = True
        log_sys(f"[ERROR] [pyanime4k] Failed to import pyanime4k: {e}")
        return False
    finally:
        if fh_was_enabled:
            try:
                import faulthandler
                if crash_file is not None and not getattr(crash_file, "closed", True):
                    faulthandler.enable(file=crash_file)
                elif sys.stderr is not None:
                    faulthandler.enable()
            except Exception:
                pass

def preload():
    """
    Call this ONCE from the main thread BEFORE any background threads start.
    Ensures the pyanime4k native DLL is loaded safely without conflicting
    with onnxruntime or other native modules running on other threads.
    """
    if _ensure_imported():
        log_sys("[INFO] [pyanime4k] Native module pre-loaded successfully.")
    else:
        log_sys("[WARN] [pyanime4k] Native module NOT available — Anime4K upscaling disabled.")

def get_best_device():
    global _cached_device
    if _cached_device is not None:
        return _cached_device
    if not _ensure_imported():
        _cached_device = 'cpu'
        return 'cpu'

    # Check OpenCL first (DirectML / DirectX compatible GPU)
    try:
        p = _pyanime4k.Processor('opencl', 0, 'acnet-gan')
        ok = p.ok()
        del p
        if ok:
            _cached_device = 'opencl'
            log_sys("[INFO] [pyanime4k] Acceleration: OpenCL GPU (DirectML Compatible)")
            return 'opencl'
    except Exception:
        pass

    # Check CUDA second
    try:
        p = _pyanime4k.Processor('cuda', 0, 'acnet-gan')
        ok = p.ok()
        del p
        if ok:
            _cached_device = 'cuda'
            return 'cuda'
    except Exception:
        pass

    _cached_device = 'cpu'
    log_sys("[INFO] [pyanime4k] Acceleration: CPU")
    return 'cpu'

PYANIME4K_MODEL_MAP = {
    "anime4k-s": "acnet-hdn0",
    "anime4k-soft": "acnet-hdn0",
    "anime4k-l": "acnet-hdn0",
    "anime4k-vl": "acnet-hdn1",
    "anime4k-ul": "acnet-hdn2",
    "anime4k-gan-s": "acnet-hdn0",
    "anime4k-gan-m": "acnet-hdn1",
    "anime4k-gan-l": "acnet-hdn2",
    "anime4k-denoise-l": "acnet-hdn0",
    "anime4k-denoise-vl": "acnet-hdn1",
    "cunny2-veryfast": "acnet-hdn0",
    "cunny2-faster": "acnet-hdn0",
    "cunny2-fast": "acnet-hdn0",
    "cunny2-3x12": "acnet-hdn0",
    "cunny2-4x12": "acnet-hdn1",
    "cunny2-4x16": "acnet-hdn1",
    "cunny2-4x24": "acnet-hdn1",
    "cunny2-4x32": "acnet-hdn2",
    "cunny2-8x32": "acnet-hdn2",
    "cunny-4x8": "acnet-hdn0",
    "cunny-4x16": "acnet-hdn1",
    "cunny-8x8": "acnet-hdn1",
    "cunny-8x16": "acnet-hdn1",
    "cunny-16x16": "acnet-hdn2",
    "cunny-4x8-dn": "acnet-hdn0",
    "cunny-4x16-dn": "acnet-hdn1",
    "cunny-8x8-dn": "acnet-hdn1",
    "cunny-8x16-dn": "acnet-hdn1",
    "cunny-16x16-dn": "acnet-hdn2",
    "fsrcnnx": "acnet-hdn0",
    "fsrcnnx-lineart": "acnet-hdn0",
    "lossless-large": "acnet-hdn0",
}

def get_processor(model="anime4k-l"):
    global _processor_cache
    if not _ensure_imported():
        return None
    actual_model = PYANIME4K_MODEL_MAP.get(model)
    if actual_model is None:
        raw_name = str(model or "").strip().lower()
        actual_model = model if raw_name.startswith(("acnet", "arnet")) else "acnet-hdn0"
    dev = get_best_device()
    key = (dev, actual_model)
    with _processor_cache_lock:
        if key not in _processor_cache:
            try:
                proc = _pyanime4k.Processor(dev, 0, actual_model)
                if not proc.ok():
                    raise RuntimeError(proc.error())
                _processor_cache[key] = proc
            except Exception as e:
                log_sys(f"[WARN] [pyanime4k] Failed to create {actual_model} on {dev}, falling back to CPU: {e}")
                proc = _pyanime4k.Processor('cpu', 0, 'acnet-hdn0')
                _processor_cache[key] = proc
        return _processor_cache[key]


def unload_pyanime4k():
    """Clears cached pyanime4k GPU processors and releases GPU memory."""
    global _processor_cache
    with _processor_cache_lock:
        if _processor_cache:
            _processor_cache.clear()
            gc.collect()

def upscale_image(img_np, target_w=1920, target_h=1080, model="acnet-gan", fill_screen=True):
    """
    Upscales image to target resolution using ScaleForce or official pyanime4k.Processor.
    If fill_screen is True: fills target resolution with no black bars.
    If fill_screen is False: preserves aspect ratio.
    """
    if img_np is None or img_np.size == 0:
        return None

    model_low = str(model or "").strip().lower()
    if model_low in ("scaleforce", "scaleforce-cas"):
        import state
        from core.scaleforce import upscale_scaleforce

        cas_s = float(getattr(state, "upscale_cas_sharpness", 0.35)) if model_low == "scaleforce-cas" else 0.0
        return upscale_scaleforce(
            img_np,
            target_w=target_w,
            target_h=target_h,
            fill_screen=fill_screen,
            cas_sharpness=cas_s,
        )

    nh, nw = img_np.shape[:2]
    if nw == target_w and nh == target_h:
        return img_np

    proc = get_processor(model)
    if proc is None:
        # Fallback: simple Lanczos resize when pyanime4k is unavailable
        return cv2.resize(img_np, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)

    if fill_screen:
        # Scale to full monitor resolution with zero black columns
        half_w = target_w // 2
        half_h = target_h // 2
        if nw != half_w or nh != half_h:
            pre = cv2.resize(img_np, (half_w, half_h), interpolation=cv2.INTER_LANCZOS4)
        else:
            pre = img_np
        out = proc(pre, 2.0)
        # Guarantee exact target dimensions
        if out.shape[1] != target_w or out.shape[0] != target_h:
            out = cv2.resize(out, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
        return out
    else:
        # Fit with aspect ratio
        scale = min(target_w / nw, target_h / nh)
        factor = max(1.0, scale)
        out = proc(img_np, factor)
        return out

def get_window_list():
    """
    Returns a list of tuples: (hwnd, title) of visible application windows.
    Excludes system and tool windows.
    """
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    windows = []
    ignore_classes = {
        'Progman', 'WorkerW', 'Shell_TrayWnd', 'Windows.UI.Core.CoreWindow',
        'ApplicationFrameWindow', 'EdgeUiInputTopWndClass', 'DV2ControlHost'
    }

    def cb(h, _):
        if user32.IsWindowVisible(h) and not user32.IsIconic(h):
            l = user32.GetWindowTextLengthW(h)
            if l > 1:
                b = ctypes.create_unicode_buffer(l + 1)
                user32.GetWindowTextW(h, b, l + 1)
                t = b.value.strip()
                if t:
                    cb_cls = ctypes.create_unicode_buffer(256)
                    user32.GetClassNameW(h, cb_cls, 256)
                    cls_name = cb_cls.value
                    if cls_name not in ignore_classes and not cls_name.startswith('GDI'):
                        t_low = t.lower()
                        if not any(x in t_low for x in ['babil', 'default ime', 'msctls_statusbar32']):
                            windows.append((h, t))
        return True

    W = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    h_default = user32.OpenDesktopW('default', 0, False, 0x0100 | 0x0040 | 0x0001)
    if h_default:
        user32.EnumDesktopWindows(h_default, W(cb), 0)
        user32.CloseDesktop(h_default)
    else:
        user32.EnumWindows(W(cb), 0)

    return windows
