import ctypes
import ctypes.wintypes
import threading
import psutil

def get_window_process_name(hwnd):
    """Returns the process name of a given window handle."""
    if not hwnd:
        return ""
    pid = ctypes.wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except Exception:
        return ""

def is_vn_active(region):
    """
    Checks if the Visual Novel (or the Babil overlay) is currently active.
    Returns False if a non-target foreground application is active, pausing background processing.
    """
    if not region:
        return True # Default to running if no region is set

    from core.capture import _is_babil_hwnd

    hwnd_fg = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd_fg:
        return False

    # If Babil itself (Python backend or native C# BabilUI process) is focused, consider it active.
    if _is_babil_hwnd(hwnd_fg):
        return True

    fg_process = get_window_process_name(hwnd_fg)

    # Babil's own process
    current_pid = psutil.Process().pid
    current_process = psutil.Process(current_pid).name().lower()

    if fg_process == current_process or fg_process == "python.exe":
        return True

    # Find the process located exactly at the center of the selected OCR region (x1, y1, x2, y2).
    x1, y1, x2, y2 = region
    center_x = (int(x1) + int(x2)) // 2
    center_y = (int(y1) + int(y2)) // 2

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    pt = POINT(center_x, center_y)
    hwnd_pt = ctypes.windll.user32.WindowFromPoint(pt)
    region_process = get_window_process_name(hwnd_pt)

    # When the region process is Babil, pause only if the foreground process is blacklisted.
    if _is_babil_hwnd(hwnd_pt) or region_process == current_process or region_process == "python.exe":
        blacklist = ["explorer.exe"]
        if fg_process in blacklist:
            return False
        return True

    # Foreground window matches target OCR region window.
    if fg_process == region_process:
        return True

    blacklist = ["explorer.exe"]
    if fg_process in blacklist:
        return False

    # Default to active if process resolution is indeterminate.
    return True


# ================= WIN32 CHROME DAEMON & WINDOW UTILS =================
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

if hasattr(user32, 'GetWindowLongPtrW'):
    _get_long_ptr = user32.GetWindowLongPtrW
    _set_long_ptr = user32.SetWindowLongPtrW
else:
    _get_long_ptr = user32.GetWindowLongW
    _set_long_ptr = user32.SetWindowLongW

_get_long_ptr.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
_get_long_ptr.restype = ctypes.c_size_t
_set_long_ptr.argtypes = [ctypes.wintypes.HWND, ctypes.c_int, ctypes.c_size_t]
_set_long_ptr.restype = ctypes.c_size_t

user32.SetWindowPos.argtypes = [
    ctypes.wintypes.HWND, ctypes.wintypes.HWND,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.wintypes.UINT
]
user32.SetWindowPos.restype = ctypes.wintypes.BOOL

PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.wintypes.DWORD),
        ("ControlMask", ctypes.wintypes.DWORD),
        ("StateMask", ctypes.wintypes.DWORD),
    ]

def disable_process_eco_qos(proc_handle):
    """
    Disables Windows 11 EcoQoS (Efficiency Mode / Power Throttling) and
    elevates process priority to NORMAL / ABOVE_NORMAL to prevent thread parking.
    """
    if not proc_handle:
        return False
    try:
        # 1. Normal priority class
        kernel32.SetPriorityClass.argtypes = [ctypes.wintypes.HANDLE, ctypes.wintypes.DWORD]
        kernel32.SetPriorityClass.restype = ctypes.wintypes.BOOL
        kernel32.SetPriorityClass(proc_handle, 0x00000020) # NORMAL_PRIORITY_CLASS

        # 2. Disable EcoQoS
        p_state = PROCESS_POWER_THROTTLING_STATE()
        p_state.Version = PROCESS_POWER_THROTTLING_CURRENT_VERSION
        p_state.ControlMask = PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        p_state.StateMask = 0

        kernel32.SetProcessInformation.argtypes = [
            ctypes.wintypes.HANDLE, ctypes.wintypes.DWORD, ctypes.c_void_p, ctypes.wintypes.DWORD
        ]
        kernel32.SetProcessInformation.restype = ctypes.wintypes.BOOL
        return bool(kernel32.SetProcessInformation(proc_handle, 4, ctypes.byref(p_state), ctypes.sizeof(p_state)))
    except Exception:
        return False

def find_chrome_hwnds(target_pid=None):
    """
    Finds top-level HWNDs belonging to target_pid or BabelChrome processes.
    When target_pid is supplied, inspects only its process subtree instead of scanning all OS processes.
    """
    pids = set()
    if target_pid:
        pids.add(target_pid)
        try:
            parent = psutil.Process(target_pid)
            for ch in parent.children(recursive=True):
                pids.add(ch.pid)
        except Exception:
            pass
    else:
        # Full-system scan is used only when no specific PID was provided (e.g. global toggle/shutdown).
        try:
            for p in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    name = (p.info.get('name') or '').lower()
                    if 'chrome' in name:
                        cmdline = " ".join(p.info.get('cmdline') or [])
                        if (
                            'BabelChrome' in cmdline
                            or '--remote-debugging-port=9222' in cmdline
                            or '--remote-debugging-port=9223' in cmdline
                        ):
                            pids.add(p.info['pid'])
                except Exception:
                    pass
        except Exception:
            pass

    if not pids:
        return []

    found_hwnds = []
    def enum_cb(hwnd, lParam):
        if not user32.IsWindow(hwnd):
            return True
        # Only top-level root windows (no child controls)
        if user32.GetParent(hwnd) != 0:
            return True
        pid = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            found_hwnds.append(hwnd)
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    cb = WNDENUMPROC(enum_cb)
    user32.EnumWindows(cb, 0)

    # Fallback to interactive Default desktop enumeration if thread desktop is isolated
    if not found_hwnds:
        try:
            h_desk = user32.OpenDesktopW('Default', 0, False, 0x01FF)
            if h_desk:
                try:
                    user32.EnumDesktopWindows(h_desk, cb, 0)
                finally:
                    user32.CloseDesktop(h_desk)
        except Exception:
            pass

    return found_hwnds

def _get_taskbar_methods():
    """
    Obtains the Windows Shell ITaskbarList COM interface.
    Provides AddTab and DeleteTab methods to directly and reliably control
    window presence on the Windows Taskbar without relying solely on window styles.
    """
    try:
        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)

        class GUID(ctypes.Structure):
            _fields_ = [
                ('Data1', ctypes.c_ulong),
                ('Data2', ctypes.c_ushort),
                ('Data3', ctypes.c_ushort),
                ('Data4', ctypes.c_ubyte * 8)
            ]

        clsid_tb = GUID()
        iid_tb = GUID()
        ole32.CLSIDFromString('{56FDF344-FD6D-11d0-958A-006097C9A090}', ctypes.byref(clsid_tb))
        ole32.CLSIDFromString('{56FDF342-FD6D-11d0-958A-006097C9A090}', ctypes.byref(iid_tb))

        p_taskbar = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid_tb), None, 1,
            ctypes.byref(iid_tb), ctypes.byref(p_taskbar)
        )
        if hr == 0 and p_taskbar:
            vtable = ctypes.cast(p_taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            add_tab_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.wintypes.HWND)(vtable[4])
            del_tab_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.wintypes.HWND)(vtable[5])
            return (p_taskbar, add_tab_fn, del_tab_fn)
    except Exception:
        pass
    return (None, None, None)

def hide_window_from_taskbar(hwnd):
    """
    Completely removes the given window from the Windows Taskbar and Alt+Tab
    by setting WS_EX_TOOLWINDOW and removing WS_EX_APPWINDOW, and explicitly
    deleting its tab from the Windows Shell Taskbar via ITaskbarList::DeleteTab.
    Does not alter focus or window activation.
    """
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        ex_style = _get_long_ptr(hwnd, GWL_EXSTYLE)
        if ex_style != 0:
            new_style = (ex_style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
            if new_style != ex_style:
                _set_long_ptr(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            )
        # Directly instruct Windows Shell Explorer to delete the taskbar tab
        if user32.IsWindow(hwnd):
            p_taskbar, _, del_tab_fn = _get_taskbar_methods()
            if p_taskbar and del_tab_fn:
                try:
                    del_tab_fn(p_taskbar, hwnd)
                except Exception:
                    pass
        return True
    except Exception:
        return False

def restore_window_to_taskbar(hwnd):
    """
    Restores the window to the Windows Taskbar by clearing WS_EX_TOOLWINDOW,
    restoring WS_EX_APPWINDOW, and explicitly adding its tab via ITaskbarList::AddTab.
    """
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        ex_style = _get_long_ptr(hwnd, GWL_EXSTYLE)
        if ex_style != 0:
            new_style = (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            if new_style != ex_style:
                _set_long_ptr(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            )
        # Directly instruct Windows Shell Explorer to add the taskbar tab
        if user32.IsWindow(hwnd):
            p_taskbar, add_tab_fn, _ = _get_taskbar_methods()
            if p_taskbar and add_tab_fn:
                try:
                    add_tab_fn(p_taskbar, hwnd)
                except Exception:
                    pass
        return True
    except Exception:
        return False

def apply_daemon_mode_to_chrome(chrome_pid=None, daemon_mode=True):
    """
    Applies or removes taskbar daemon mode for Chrome windows.
    If daemon_mode is True, strips taskbar icon while keeping Chrome running.
    """
    hwnds = find_chrome_hwnds(chrome_pid)
    for hwnd in hwnds:
        if daemon_mode:
            hide_window_from_taskbar(hwnd)
        else:
            restore_window_to_taskbar(hwnd)
    return len(hwnds)


# ================= BORDERLESS FULLSCREEN ENGINE =================
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000
WS_BORDER = 0x00800000
WS_DLGFRAME = 0x00400000
WS_MAXIMIZE = 0x01000000

_BORDERLESS_STRIP_STYLE = (
    WS_CAPTION
    | WS_THICKFRAME
    | WS_MINIMIZEBOX
    | WS_MAXIMIZEBOX
    | WS_SYSMENU
    | WS_BORDER
    | WS_DLGFRAME
)
_BORDERLESS_STRIP_EXSTYLE = 0x00000001 | 0x00000100 | 0x00000200 | 0x00020000

HWND_NOTOPMOST = ctypes.wintypes.HWND(-2)
SW_MAXIMIZE = 3
SW_RESTORE = 9
MONITOR_DEFAULTTONEAREST = 2
_BORDERLESS_SHELL_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd"})


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", ctypes.wintypes.DWORD),
    ]


_borderless_lock = threading.Lock()
_borderless_saved_state = {}


def is_window_borderless(hwnd):
    """Returns True if the given HWND currently has saved borderless state."""
    if not hwnd:
        return False
    with _borderless_lock:
        return int(hwnd) in _borderless_saved_state


def _get_window_title_text(hwnd):
    try:
        length = user32.GetWindowTextLengthW(int(hwnd))
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(int(hwnd), buf, length + 1)
        return buf.value.strip()
    except Exception:
        return ""


def _is_valid_borderless_target(hwnd):
    """Returns True if hwnd is a visible non-Babil, non-shell top-level window."""
    if not hwnd:
        return False
    h = int(hwnd)
    if not user32.IsWindow(h) or not user32.IsWindowVisible(h) or user32.IsIconic(h):
        return False
    from core.capture import _is_babil_hwnd
    if _is_babil_hwnd(h):
        return False
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, buf, 256)
    return buf.value not in _BORDERLESS_SHELL_CLASSES


def _get_monitor_rect_for_window(hwnd):
    """Returns monitor (x, y, width, height) for the display containing hwnd."""
    try:
        hmon = user32.MonitorFromWindow(int(hwnd), MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                mon = mi.rcMonitor
                mw = int(mon.right - mon.left)
                mh = int(mon.bottom - mon.top)
                if mw > 0 and mh > 0:
                    return (int(mon.left), int(mon.top), mw, mh)
    except Exception:
        pass
    return (0, 0, int(user32.GetSystemMetrics(0) or 1920), int(user32.GetSystemMetrics(1) or 1080))


def toggle_borderless_fullscreen(hwnd=None, fallback_hwnd=None):
    """
    Toggles borderless fullscreen mode on the target window without changing game files.
    Returns a tuple (status, title) where status is one of:
    'enabled', 'disabled', 'need_windowed', or 'no_window'.
    """
    from core.capture import is_d3d_exclusive_fullscreen

    with _borderless_lock:
        for dead_h in [h for h in list(_borderless_saved_state.keys()) if not user32.IsWindow(h)]:
            _borderless_saved_state.pop(dead_h, None)

        target_hwnd = 0
        if hwnd and _is_valid_borderless_target(hwnd):
            target_hwnd = int(hwnd)
        else:
            fg = int(user32.GetForegroundWindow() or 0)
            if _is_valid_borderless_target(fg):
                target_hwnd = fg
            elif fallback_hwnd and _is_valid_borderless_target(fallback_hwnd):
                target_hwnd = int(fallback_hwnd)

        if not target_hwnd:
            return ("no_window", "")

        title = _get_window_title_text(target_hwnd)

        if target_hwnd in _borderless_saved_state:
            saved = _borderless_saved_state.pop(target_hwnd)
            _set_long_ptr(target_hwnd, GWL_STYLE, saved["style"])
            _set_long_ptr(target_hwnd, GWL_EXSTYLE, saved["exstyle"])
            ox, oy, ow, oh = saved["rect"]
            user32.SetWindowPos(
                target_hwnd,
                HWND_NOTOPMOST,
                ox,
                oy,
                ow,
                oh,
                SWP_FRAMECHANGED | SWP_SHOWWINDOW | SWP_NOZORDER,
            )
            if saved.get("maximized"):
                user32.ShowWindow(target_hwnd, SW_MAXIMIZE)
            return ("disabled", title)

        fg_now = int(user32.GetForegroundWindow() or 0)
        if target_hwnd == fg_now and is_d3d_exclusive_fullscreen():
            return ("need_windowed", title)

        was_maximized = bool(user32.IsZoomed(target_hwnd))
        if was_maximized:
            user32.ShowWindow(target_hwnd, SW_RESTORE)

        orig_style = _get_long_ptr(target_hwnd, GWL_STYLE) & ~WS_MAXIMIZE
        orig_exstyle = _get_long_ptr(target_hwnd, GWL_EXSTYLE)

        r = _RECT()
        if user32.GetWindowRect(target_hwnd, ctypes.byref(r)):
            orig_rect = (
                int(r.left),
                int(r.top),
                max(100, int(r.right - r.left)),
                max(100, int(r.bottom - r.top)),
            )
        else:
            orig_rect = (0, 0, 1280, 720)

        mon_x, mon_y, mon_w, mon_h = _get_monitor_rect_for_window(target_hwnd)

        _borderless_saved_state[target_hwnd] = {
            "style": orig_style,
            "exstyle": orig_exstyle,
            "rect": orig_rect,
            "maximized": was_maximized,
        }

        new_style = (orig_style & ~_BORDERLESS_STRIP_STYLE) & ~WS_MAXIMIZE
        new_exstyle = orig_exstyle & ~_BORDERLESS_STRIP_EXSTYLE
        _set_long_ptr(target_hwnd, GWL_STYLE, new_style)
        _set_long_ptr(target_hwnd, GWL_EXSTYLE, new_exstyle)

        # Keep game HWND_NOTOPMOST so Babil topmost overlays remain visible above it.
        user32.SetWindowPos(
            target_hwnd,
            HWND_NOTOPMOST,
            mon_x,
            mon_y,
            mon_w,
            mon_h,
            SWP_FRAMECHANGED | SWP_SHOWWINDOW,
        )
        if int(user32.GetForegroundWindow() or 0) != target_hwnd:
            try:
                user32.SetForegroundWindow(target_hwnd)
            except Exception:
                pass

        return ("enabled", title)

