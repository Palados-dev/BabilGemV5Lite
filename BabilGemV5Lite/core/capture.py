import mss
import numpy as np
from PIL import Image
from core.logger import log_sys
import threading
import ctypes
from ctypes import wintypes
import cv2
import time

_dxcam_sentinel = object()
dxcam = _dxcam_sentinel


def _get_dxcam():
    """Lazily imports dxcam on first fullscreen capture need."""
    global dxcam
    if dxcam is _dxcam_sentinel:
        try:
            import dxcam as _dxcam_mod
            dxcam = _dxcam_mod
        except ImportError:
            dxcam = None
    return dxcam

# ─────────────────────────────────────────────────────────────────────────────
# ─── SCREEN CAPTURE UTILITIES ───
# ─────────────────────────────────────────────────────────────────────────────
_capture_lock = threading.Lock()
_thread_local = threading.local()

_WDA_EXCLUDEFROMCAPTURE = 0x11
_QUNS_RUNNING_D3D_FULL_SCREEN = 3
_MONITOR_DEFAULTTONEAREST = 2
_SHELL_WINDOW_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd"})
_CURRENT_PID = int(ctypes.windll.kernel32.GetCurrentProcessId())

_dxgi_preferred_pids = set()
_last_capture_backend = "mss"
_diag_last_log = {}


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


def _log_capture_event(key, message, min_interval=5.0):
    """Logs diagnostic capture messages with per-key rate limiting."""
    now = time.monotonic()
    last = _diag_last_log.get(key, 0.0)
    if (now - last) >= min_interval:
        _diag_last_log[key] = now
        log_sys(message)


def get_last_capture_backend():
    """Returns the backend name used by the most recent successful capture."""
    return _last_capture_backend


def _is_frame_blank(img):
    """Returns True if the frame is None, empty, all-black, or uniform."""
    if img is None or not isinstance(img, np.ndarray) or img.size == 0:
        return True
    if img.ndim < 2 or img.shape[0] <= 0 or img.shape[1] <= 0:
        return True
    if img.shape[0] >= 8 and img.shape[1] >= 8:
        sample = img[::8, ::8]
    else:
        sample = img
    max_val = int(sample.max())
    min_val = int(sample.min())
    return max_val <= 3 or (max_val - min_val) <= 3


def _get_babil_window_hwnds():
    """Collects cached HWNDs belonging to Babil without touching Qt QWidget.winId()."""
    import state
    hwnds = set()
    for attr in ("main_window_instance", "app_instance", "out_instance", "live_inpaint_instance", "luna_out_instance", "overlay_instance"):
        inst = getattr(state, attr, None)
        if inst is not None:
            hwnd = getattr(inst, "_hwnd_cache", None)
            if hwnd:
                hwnds.add(int(hwnd))
    overlay_noti_hwnd = getattr(state, "overlay_noti_hwnd", None)
    if overlay_noti_hwnd:
        hwnds.add(int(overlay_noti_hwnd))
    for h in getattr(state, "cached_overlay_hwnds", None) or []:
        if h:
            hwnds.add(int(h))
    for h in getattr(state, "box_overlay_hwnds", None) or []:
        if h:
            hwnds.add(int(h))
    return hwnds


def _is_babil_hwnd(hwnd):
    """Returns True if hwnd belongs to Babil's backend/UI processes or cached overlay windows."""
    if not hwnd:
        return False
    h = int(hwnd)
    if h in _get_babil_window_hwnds():
        return True
    try:
        import state
        ui_pid = int(getattr(state, "ui_process_pid", 0) or 0)
        pid = wintypes.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        raw_pid = int(pid.value)
        return raw_pid == _CURRENT_PID or (ui_pid > 0 and raw_pid == ui_pid)
    except Exception:
        return False


def is_d3d_exclusive_fullscreen():
    """Returns True when Windows reports an active D3D exclusive fullscreen application."""
    try:
        q_state = wintypes.DWORD(0)
        hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(q_state))
        return hr == 0 and q_state.value == _QUNS_RUNNING_D3D_FULL_SCREEN
    except Exception:
        return False


def is_foreground_fullscreen():
    """Returns True if a non-Babil foreground window covers an entire monitor."""
    try:
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or not user32.IsWindowVisible(fg) or user32.IsIconic(fg):
            return False
        if _is_babil_hwnd(fg):
            return False

        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(fg, cls_buf, 256)
        if cls_buf.value in _SHELL_WINDOW_CLASSES:
            return False

        win_rect = RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(win_rect)):
            return False

        hmon = user32.MonitorFromWindow(fg, _MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return False
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False

        mon = mi.rcMonitor
        tol = 2
        return (
            win_rect.left <= mon.left + tol
            and win_rect.top <= mon.top + tol
            and win_rect.right >= mon.right - tol
            and win_rect.bottom >= mon.bottom - tol
        )
    except Exception:
        return False


def _get_foreground_non_babil_pid():
    """Returns the PID of the foreground window if it is not Babil or desktop shell."""
    try:
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or _is_babil_hwnd(fg):
            return 0
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(fg, cls_buf, 256)
        if cls_buf.value in _SHELL_WINDOW_CLASSES:
            return 0
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if int(pid.value) == _CURRENT_PID:
            return 0
        return int(pid.value)
    except Exception:
        return 0


def mark_foreground_needs_dxgi():
    """Records the active foreground game PID as requiring DXGI capture."""
    pid = _get_foreground_non_babil_pid()
    if pid:
        _dxgi_preferred_pids.add(pid)


def should_prefer_dxgi_for_foreground():
    """Returns True if the active foreground process previously required DXGI."""
    pid = _get_foreground_non_babil_pid()
    if not pid or pid not in _dxgi_preferred_pids:
        return False
    return is_foreground_fullscreen() or is_d3d_exclusive_fullscreen()


def _is_hwnd_wda_excluded(hwnd):
    """Returns True when WDA_EXCLUDEFROMCAPTURE (0x11) is verified on the window."""
    try:
        aff = wintypes.DWORD(0)
        ok = ctypes.windll.user32.GetWindowDisplayAffinity(int(hwnd), ctypes.byref(aff))
        return bool(ok and aff.value == _WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        return False


def _get_overlapping_overlay_hwnds(region):
    """Returns visible Babil overlay HWNDs intersecting the given region."""
    hwnds = get_active_overlay_hwnds()
    if not region or not hwnds:
        return hwnds

    rx1, ry1, rx2, ry2 = region
    user32 = ctypes.windll.user32
    overlapping = []
    for hwnd in hwnds:
        try:
            r = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                if r.left < rx2 and r.right > rx1 and r.top < ry2 and r.bottom > ry1:
                    overlapping.append(hwnd)
            else:
                overlapping.append(hwnd)
        except Exception:
            overlapping.append(hwnd)
    return overlapping


class _DXGICaptureManager:
    """Thread-safe DXGI Desktop Duplication manager using dxcam."""

    def __init__(self):
        self._cameras = {}
        self._output_bounds = {}
        self._disabled_until = 0.0
        self._consecutive_failures = 0

    def _release_all(self):
        for cam in list(self._cameras.values()):
            try:
                cam.release()
            except Exception:
                pass
        self._cameras.clear()
        self._output_bounds.clear()

    def _resolve_output_for_region(self, region):
        """Resolves (device_idx, output_idx, mon_left, mon_top, mon_w, mon_h) for a region."""
        dc_mod = _get_dxcam()
        if dc_mod is None:
            return None

        factory = getattr(dc_mod, "__factory", None)
        if factory is None:
            if hasattr(dc_mod, "create"):
                return (0, 0, 0, 0, 0, 0)
            return None
        cx = int((region[0] + region[2]) / 2) if region else None
        cy = int((region[1] + region[3]) / 2) if region else None

        primary_candidate = None
        for d_idx, outputs in enumerate(getattr(factory, "outputs", [])):
            for o_idx, out in enumerate(outputs):
                try:
                    out.update_desc()
                    if not out.attached_to_desktop:
                        continue
                    dc = out.desc.DesktopCoordinates
                    left, top, right, bottom = int(dc.left), int(dc.top), int(dc.right), int(dc.bottom)
                    w, h = right - left, bottom - top
                    if w <= 0 or h <= 0:
                        continue
                    candidate = (d_idx, o_idx, left, top, w, h)
                    meta = factory.output_metadata.get(out.devicename)
                    if meta and meta[1] and primary_candidate is None:
                        primary_candidate = candidate
                    elif primary_candidate is None:
                        primary_candidate = candidate
                    if cx is not None and left <= cx < right and top <= cy < bottom:
                        return candidate
                except Exception:
                    continue

        return primary_candidate

    def _get_or_create_camera(self, device_idx, output_idx):
        key = (device_idx, output_idx)
        cam = self._cameras.get(key)
        if cam is not None and not getattr(cam, "is_released", False):
            return cam
        dc_mod = _get_dxcam()
        if dc_mod is None:
            return None
        cam = dc_mod.create(
            device_idx=device_idx,
            output_idx=output_idx,
            output_color="RGB",
            max_buffer_len=2,
            backend="dxgi",
        )
        self._cameras[key] = cam
        return cam

    def grab(self, region=None, force_fresh=False, allow_wda_fallback=False):
        """Captures full DXGI output and slices region in NumPy."""
        if _get_dxcam() is None:
            return None
        now = time.monotonic()
        if now < self._disabled_until:
            return None

        resolved = self._resolve_output_for_region(region)
        if not resolved:
            return None

        d_idx, o_idx, mon_left, mon_top, mon_w, mon_h = resolved
        key = (d_idx, o_idx)

        try:
            cam = self._get_or_create_camera(d_idx, o_idx)
            frame = None

            if force_fresh:
                # Acquire a fresh post-hide DWM frame before ever touching cached pixels.
                for _ in range(6):
                    frame = cam.grab(region=None, new_frame_only=True)
                    if frame is not None and not _is_frame_blank(frame):
                        break
                    frame = None
                    time.sleep(0.012)
                if frame is None and allow_wda_fallback:
                    frame = cam.grab(region=None, new_frame_only=False)
            else:
                frame = cam.grab(region=None, new_frame_only=False)
                if frame is None:
                    # Cold start or post-recovery may need a few ticks for first frame.
                    for _ in range(6):
                        frame = cam.grab(region=None, new_frame_only=False)
                        if frame is not None:
                            break
                        time.sleep(0.012)

            if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
                return None

            self._consecutive_failures = 0
            fh, fw = frame.shape[:2]

            if region:
                rx1, ry1, rx2, ry2 = region
                lx1 = max(0, min(fw, rx1 - mon_left))
                ly1 = max(0, min(fh, ry1 - mon_top))
                lx2 = max(0, min(fw, rx2 - mon_left))
                ly2 = max(0, min(fh, ry2 - mon_top))
                if (lx2 - lx1) <= 5 or (ly2 - ly1) <= 5:
                    return None
                return np.ascontiguousarray(frame[ly1:ly2, lx1:lx2])

            return np.ascontiguousarray(frame)
        except Exception as e:
            self._consecutive_failures += 1
            self._release_all()
            if self._consecutive_failures >= 2:
                self._disabled_until = time.monotonic() + 2.0
            _log_capture_event(
                "dxgi_error",
                f"[WARN] [Capture] DXGI grab failed ({e}); falling back cleanly.",
            )
            return None


_dxgi_manager = _DXGICaptureManager()


# ─────────────────────────────────────────────────────────────────────────────
# ─── DIRECT TARGET WINDOW CAPTURE ENGINE ───
# ─────────────────────────────────────────────────────────────────────────────


def _is_valid_game_hwnd(hwnd, excluded, cx, cy, user32):
    """Returns True if hwnd is a visible non-shell, non-Babil window containing (cx, cy)."""
    if not hwnd or int(hwnd) in excluded or _is_babil_hwnd(hwnd):
        return False
    if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return False
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    if not (r.left <= cx <= r.right and r.top <= cy <= r.bottom):
        return False
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value not in _SHELL_WINDOW_CLASSES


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

    excluded = set(get_active_overlay_hwnds()) | _get_babil_window_hwnds()

    fg = user32.GetForegroundWindow()
    if _is_valid_game_hwnd(fg, excluded, cx, cy, user32):
        return fg

    found = [None]

    def enum_cb(h, _):
        if _is_valid_game_hwnd(h, excluded, cx, cy, user32):
            found[0] = h
            return False
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return found[0]


def _read_dib_rgb(gdi32, mem_dc, bitmap, gw, gh):
    """Reads a 32bpp top-down DIB from mem_dc and returns an RGB numpy array."""
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = gw
    bmi.biHeight = -gh  # Top-down DIB
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    buf = ctypes.create_string_buffer(gw * gh * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, gh, buf, ctypes.byref(bmi), 0)
    arr = np.frombuffer(buf, dtype=np.uint8).reshape((gh, gw, 4))
    return cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)


def capture_window_direct(hwnd, region=None, client_only=True):
    """
    Captures the target window directly from its device context (DC), excluding overlying windows.
    """
    if not hwnd:
        return None
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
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

    img_rgb = None
    try:
        # PW_RENDERFULLCONTENT = 2 (Win 8.1+)
        res = user32.PrintWindow(hwnd, mem_dc, 2)
        if res:
            img_rgb = _read_dib_rgb(gdi32, mem_dc, bitmap, gw, gh)

        if img_rgb is None or _is_frame_blank(img_rgb):
            # Fallback to direct BitBlt from hwnd_dc when PrintWindow fails or yields blank.
            gdi32.BitBlt(mem_dc, 0, 0, gw, gh, hwnd_dc, 0, 0, 0x00CC0020)
            img_rgb = _read_dib_rgb(gdi32, mem_dc, bitmap, gw, gh)
    finally:
        gdi32.SelectObject(mem_dc, old_bmp)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)

    if _is_frame_blank(img_rgb):
        return None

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
        if (lx2 - lx1) <= 5 or (ly2 - ly1) <= 5:
            return None
        cropped = img_rgb[ly1:ly2, lx1:lx2]
        return None if _is_frame_blank(cropped) else np.ascontiguousarray(cropped)

    return img_rgb


def get_active_overlay_hwnds():
    """
    Returns a list of window handles (HWNDs) for currently visible Babil overlay windows.
    Reads only cached HWNDs so worker threads never call Qt winId().
    """
    import state
    hwnds = []
    user32 = ctypes.windll.user32

    overlay_noti_hwnd = getattr(state, "overlay_noti_hwnd", None)
    if not overlay_noti_hwnd and getattr(state, "overlay_instance", None):
        overlay_noti_hwnd = getattr(state.overlay_instance, "_hwnd_cache", None)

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
        getattr(state, "luna_out_instance", None),
    ]

    for inst in instances:
        if inst is not None:
            try:
                hwnd = getattr(inst, "_hwnd_cache", None)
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


def _grab_mss(region=None):
    """Captures region or primary monitor using MSS (GDI BitBlt without CAPTUREBLT)."""
    try:
        sct = get_mss_instance()
        if region:
            monitor = {
                "left": region[0],
                "top": region[1],
                "width": region[2] - region[0],
                "height": region[3] - region[1],
            }
            sct_img = sct.grab(monitor)
        else:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            sct_img = sct.grab(mon)

        img = np.array(sct_img)
        if img.ndim == 3 and img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
        elif img.ndim == 3 and img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        return img if (isinstance(img, np.ndarray) and img.size > 0) else None
    except Exception:
        return None


def _grab_imagegrab(region=None):
    """Captures region or full screen using PIL.ImageGrab as final fallback."""
    try:
        from PIL import ImageGrab
        pil_img = ImageGrab.grab(bbox=region) if region else ImageGrab.grab()
        img = np.array(pil_img)
        if len(img.shape) == 3 and img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
        return img if (isinstance(img, np.ndarray) and img.size > 0) else None
    except Exception as e:
        _log_capture_event("imagegrab_error", f"[ERROR] [Capture] ImageGrab failed: {e}")
        return None


def _hide_hwnds(hwnds, user32, delay_s=0.025):
    """Hides visible overlay HWNDs via SW_HIDE and waits briefly for DWM composition."""
    hidden = []
    for hwnd in hwnds:
        try:
            if user32.IsWindowVisible(hwnd):
                user32.ShowWindow(hwnd, 0)  # SW_HIDE
                hidden.append(hwnd)
        except Exception:
            pass
    if hidden and delay_s > 0:
        time.sleep(delay_s)
    return hidden


def _restore_hwnds(hwnds, user32):
    """Restores previously hidden overlay HWNDs without stealing focus (SW_SHOWNA)."""
    for hwnd in hwnds:
        try:
            user32.ShowWindow(hwnd, 8)  # SW_SHOWNA
        except Exception:
            pass


def capture_screen(region=None, force_mss=False, hide_overlays=False, restore_overlays=True, prefer_dxgi=False):
    """
    Captures the screen and returns an RGB numpy array.
    Uses MSS (CAPTUREBLT=0) first on normal windows to guarantee zero overlay self-capture,
    and routes fullscreen/blank frames through DXGI -> DirectWindow -> MSS -> ImageGrab.
    """
    global _last_capture_backend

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

    user32 = ctypes.windll.user32
    hidden_hwnds = []

    with _capture_lock:
        try:
            if hide_overlays:
                hidden_hwnds.extend(_hide_hwnds(get_active_overlay_hwnds(), user32, delay_s=0.025))

            use_dxgi_first = (
                not force_mss
                and (prefer_dxgi or is_d3d_exclusive_fullscreen() or should_prefer_dxgi_for_foreground())
            )

            mss_img = None
            mss_tried = False

            if not use_dxgi_first:
                mss_tried = True
                mss_img = _grab_mss(region=region)
                if mss_img is not None and not _is_frame_blank(mss_img):
                    _last_capture_backend = "mss"
                    return mss_img
                _log_capture_event(
                    "mss_blank_fallback",
                    "[INFO] [Capture] MSS returned blank frame; escalating to DXGI/DirectWindow capture.",
                )

            # DXGI path: skip hiding overlays already protected by WDA_EXCLUDEFROMCAPTURE (0x11) to avoid flicker.
            if not hide_overlays:
                overlap_hwnds = [
                    h for h in _get_overlapping_overlay_hwnds(region)
                    if h not in hidden_hwnds and not _is_hwnd_wda_excluded(h)
                ]
                if overlap_hwnds:
                    hidden_hwnds.extend(_hide_hwnds(overlap_hwnds, user32, delay_s=0.035))
            elif hidden_hwnds:
                # Allow extra scanout flush time for DXGI after explicit hide_overlays.
                time.sleep(0.015)

            all_wda_excluded = bool(hidden_hwnds) and all(_is_hwnd_wda_excluded(h) for h in hidden_hwnds)
            dxgi_img = _dxgi_manager.grab(
                region=region,
                force_fresh=bool(hidden_hwnds),
                allow_wda_fallback=all_wda_excluded,
            )
            if dxgi_img is not None and not _is_frame_blank(dxgi_img):
                _last_capture_backend = "dxgi"
                return dxgi_img

            # Tier 2: Direct window DC capture (PrintWindow / WindowDC BitBlt)
            target_hwnd = get_target_game_hwnd(region)
            if target_hwnd:
                direct_img = capture_window_direct(target_hwnd, region=region)
                if direct_img is not None and not _is_frame_blank(direct_img):
                    _last_capture_backend = "direct_window"
                    return direct_img

            # Tier 3: MSS (if DXGI ran first and failed)
            if not mss_tried:
                mss_img = _grab_mss(region=region)
                if mss_img is not None and not _is_frame_blank(mss_img):
                    _last_capture_backend = "mss"
                    return mss_img

            # Tier 4: PIL.ImageGrab fallback
            pil_img = _grab_imagegrab(region=region)
            if pil_img is not None and not _is_frame_blank(pil_img):
                _last_capture_backend = "imagegrab"
                return pil_img

            # Return non-empty blank frame only if every backend failed to produce non-blank pixels.
            for candidate, name in ((dxgi_img, "dxgi"), (mss_img, "mss"), (pil_img, "imagegrab")):
                if candidate is not None and isinstance(candidate, np.ndarray) and candidate.size > 0:
                    _last_capture_backend = name
                    return candidate

            return None
        finally:
            if hidden_hwnds and restore_overlays:
                _restore_hwnds(hidden_hwnds, user32)
