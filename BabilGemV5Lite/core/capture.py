import dxcam
import mss
import numpy as np
from PIL import Image
from ui.logger import log_sys
import traceback
import threading
import ctypes
import cv2
import time

# ─────────────────────────────────────────────────────────────────────────────
# ─── SCREEN CAPTURE UTILITIES ───
# ─────────────────────────────────────────────────────────────────────────────
_capture_lock = threading.Lock()
_thread_local = threading.local()

from ctypes import wintypes

class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

class POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ('biSize', ctypes.c_uint32),
        ('biWidth', ctypes.c_int32),
        ('biHeight', ctypes.c_int32),
        ('biPlanes', ctypes.c_uint16),
        ('biBitCount', ctypes.c_uint16),
        ('biCompression', ctypes.c_uint32),
        ('biSizeImage', ctypes.c_uint32),
        ('biXPelsPerMeter', ctypes.c_int32),
        ('biYPelsPerMeter', ctypes.c_int32),
        ('biClrUsed', ctypes.c_uint32),
        ('biClrImportant', ctypes.c_uint32)
    ]

# ─────────────────────────────────────────────────────────────────────────────
# ─── DIRECT TARGET WINDOW CAPTURE ENGINE ───
# ─────────────────────────────────────────────────────────────────────────────

def get_target_game_hwnd(region=None):
    """
    Finds the underlying target game window HWND under the OCR region,
    skipping all of Babil's overlay and tool windows.
    """
    user32 = ctypes.windll.user32
    if region:
        cx = int((region[0] + region[2]) / 2)
        cy = int((region[1] + region[3]) / 2)
    else:
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        cx, cy = pt.x, pt.y

    excluded = set(get_active_overlay_hwnds())
    import state
    if getattr(state, "main_window_instance", None):
        try: excluded.add(int(state.main_window_instance.winId()))
        except Exception: pass

    found = [None]
    def enum_cb(h, _):
        if h not in excluded and user32.IsWindowVisible(h) and not user32.IsIconic(h):
            r = RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            if r.left <= cx <= r.right and r.top <= cy <= r.bottom:
                # Make sure it is not the desktop shell / Progman
                buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(h, buf, 256)
                cls_name = buf.value
                if cls_name not in ["Progman", "WorkerW", "Shell_TrayWnd"]:
                    found[0] = h
                    return False
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return found[0]

def capture_window_direct(hwnd, region=None, client_only=True):
    """
    Captures the target window directly from its device context (DC), excluding overlying windows.
    """
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    gw = rect.right - rect.left
    gh = rect.bottom - rect.top
    if gw <= 10 or gh <= 10:
        return None

    hwnd_dc = user32.GetDC(hwnd)
    if not hwnd_dc:
        return None
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bitmap = gdi32.CreateCompatibleBitmap(hwnd_dc, gw, gh)
    old_bmp = gdi32.SelectObject(mem_dc, bitmap)

    # PW_RENDERFULLCONTENT = 2 (Win 8.1+)
    res = user32.PrintWindow(hwnd, mem_dc, 2)
    if not res:
        # Fallback to direct BitBlt from hwnd_dc
        gdi32.BitBlt(mem_dc, 0, 0, gw, gh, hwnd_dc, 0, 0, 0x00CC0020)

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = gw
    bmi.biHeight = -gh  # Top-down DIB
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    buf = ctypes.create_string_buffer(gw * gh * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, gh, buf, ctypes.byref(bmi), 0)

    gdi32.SelectObject(mem_dc, old_bmp)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)

    arr = np.frombuffer(buf, dtype=np.uint8).reshape((gh, gw, 4))
    img_rgb = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)

    # Strip title bar & window borders if client_only is requested
    if client_only:
        crect = RECT()
        user32.GetClientRect(hwnd, ctypes.byref(crect))
        pt = POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        off_x = pt.x - rect.left
        off_y = pt.y - rect.top
        cw = crect.right - crect.left
        ch = crect.bottom - crect.top
        if off_x >= 0 and off_y >= 0 and off_x + cw <= gw and off_y + ch <= gh and cw > 10 and ch > 10:
            img_rgb = img_rgb[off_y:off_y + ch, off_x:off_x + cw]
            gw, gh = cw, ch
            rect.left = pt.x
            rect.top = pt.y
            rect.right = pt.x + cw
            rect.bottom = pt.y + ch

    if region:
        rx1, ry1, rx2, ry2 = region
        lx1 = max(0, min(gw, rx1 - rect.left))
        ly1 = max(0, min(gh, ry1 - rect.top))
        lx2 = max(0, min(gw, rx2 - rect.left))
        ly2 = max(0, min(gh, ry2 - rect.top))
        if lx2 > lx1 and ly2 > ly1:
            return img_rgb[ly1:ly2, lx1:lx2]

    return img_rgb

def get_active_overlay_hwnds():
    """
    Returns a list of window handles (HWNDs) for currently visible Babil overlay windows.
    """
    import state
    hwnds = []
    user32 = ctypes.windll.user32
    
    overlay_noti_hwnd = None
    if getattr(state, "overlay_instance", None) and hasattr(state.overlay_instance, "winId"):
        try:
            overlay_noti_hwnd = int(state.overlay_instance.winId())
        except Exception:
            pass

    cached = getattr(state, "cached_overlay_hwnds", None)
    extra_hwnds = getattr(state, "box_overlay_hwnds", None) or []
    combined = list(cached or []) + [h for h in extra_hwnds if h not in (cached or [])]
    if combined:
        for hwnd in combined:
            try:
                # Never include Target Word toast notification in screen hide list
                if overlay_noti_hwnd and hwnd == overlay_noti_hwnd:
                    continue
                if hwnd and user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd):
                    hwnds.append(hwnd)
            except Exception:
                pass
        return hwnds
    
    instances = [
        getattr(state, "out_instance", None),
        getattr(state, "live_inpaint_instance", None),
        getattr(state, "luna_out_instance", None)
    ]
    
    for inst in instances:
        if inst is not None:
            try:
                hwnd = getattr(inst, "_hwnd_cache", None)
                if not hwnd and hasattr(inst, "winId"):
                    hwnd = int(inst.winId())
                    inst._hwnd_cache = hwnd
                if hwnd and user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd):
                    hwnds.append(hwnd)
            except Exception:
                pass
    return hwnds

def get_mss_instance():
    if not hasattr(_thread_local, "sct"):
        try:
            import mss.windows
            mss.windows.CAPTUREBLT = 0
            try:
                import mss.windows.gdi
                mss.windows.gdi.CAPTUREBLT = 0
            except Exception:
                pass
        except Exception:
            pass
        _thread_local.sct = mss.mss()
    return _thread_local.sct

def capture_screen(region=None, force_mss=False, hide_overlays=False, restore_overlays=True):
    """
    Captures the screen and returns a numpy array representing an RGB image.
    Uses direct window capture when available, falling back to MSS.
    """
    # Region validation
    if region:
        try:
            x1, y1, x2, y2 = int(region[0]), int(region[1]), int(region[2]), int(region[3])
            w = x2 - x1
            h = y2 - y1
            if w <= 5 or h <= 5:
                log_sys(f"[WARN] [Capture] Selected region is invalid or too small ({w}x{h} px). Please select the region (X) again.")
                return None
            region = (x1, y1, x2, y2)
        except Exception as e:
            log_sys(f"[ERROR] [Capture] Region coordinate error: {e}")
            return None

    # Screen capture using MSS with CAPTUREBLT disabled.
    user32 = ctypes.windll.user32
    hidden_hwnds = []

    with _capture_lock:
        if hide_overlays:
            visible_hwnds = get_active_overlay_hwnds()
            for hwnd in visible_hwnds:
                try:
                    user32.ShowWindow(hwnd, 0) # SW_HIDE (0)
                    hidden_hwnds.append(hwnd)
                except Exception:
                    pass
            if hidden_hwnds:
                time.sleep(0.025)

        img = None
        try:
            sct = get_mss_instance()
            if region:
                monitor = {"left": region[0], "top": region[1], "width": region[2] - region[0], "height": region[3] - region[1]}
                sct_img = sct.grab(monitor)
            else:
                mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                sct_img = sct.grab(mon)
                
            img = np.array(sct_img)
            if img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
            elif img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        except Exception:
            try:
                from PIL import ImageGrab
                pil_img = ImageGrab.grab(bbox=region) if region else ImageGrab.grab()
                img = np.array(pil_img)
                if len(img.shape) == 3 and img.shape[2] == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
            except Exception as e:
                log_sys(f"[ERROR] [Capture] Screen capture failed: {e}")
        finally:
            if hidden_hwnds and restore_overlays:
                for hwnd in hidden_hwnds:
                    try:
                        user32.ShowWindow(hwnd, 8) # SW_SHOWNA
                    except Exception:
                        pass

        if img is not None and isinstance(img, np.ndarray) and img.size > 0:
            return img
            
        return None
