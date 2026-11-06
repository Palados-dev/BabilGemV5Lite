import ctypes
import ctypes.wintypes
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
    If the user has alt-tabbed to a known external application (Chrome, etc.),
    this will return False so the background engine can pause.
    """
    if not region:
        return True # Default to running if no region is set

    hwnd_fg = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd_fg:
        return False
        
    fg_process = get_window_process_name(hwnd_fg)
    
    # Babil's own process
    current_pid = psutil.Process().pid
    current_process = psutil.Process(current_pid).name().lower()
    
    # If Babil itself is focused (overlay or main UI), we consider it active.
    if fg_process == current_process or fg_process == "python.exe":
        return True
        
    # Find the process located exactly at the center of the selected OCR region
    x, y, w, h = region
    center_x = x + w // 2
    center_y = y + h // 2
    
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        
    pt = POINT(center_x, center_y)
    hwnd_pt = ctypes.windll.user32.WindowFromPoint(pt)
    region_process = get_window_process_name(hwnd_pt)
    
    # If the process under the region is Babil itself (overlay is active), 
    # we can't easily see the VN process underneath via WindowFromPoint.
    # In this case, we pause ONLY if the foreground is a known blacklist app.
    if region_process == current_process or region_process == "python.exe":
        blacklist = ["explorer.exe"]
        if fg_process in blacklist:
            return False
        return True
        
    # If the foreground window perfectly matches the window under the OCR region, it's definitely the game.
    if fg_process == region_process:
        return True
        
    blacklist = ["explorer.exe"]
    if fg_process in blacklist:
        return False
        
    # If the process is unknown, we assume True to avoid accidentally breaking the OCR loop.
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
    Finds top-level HWNDs belonging to target_pid or any child/profile chrome.exe processes.
    Searches both target_pid process tree AND all Chrome processes executing under BabelChrome.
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

    # Always scan for BabelChrome or port 9222 Chrome instances as well
    try:
        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                name = (p.info.get('name') or '').lower()
                if 'chrome' in name:
                    cmdline = " ".join(p.info.get('cmdline') or [])
                    if 'BabelChrome' in cmdline or '--remote-debugging-port=9222' in cmdline:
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
    Guaranteed zero focus loss or activation.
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

