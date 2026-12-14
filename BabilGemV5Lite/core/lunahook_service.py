import os
import sys
import re
import time
import ctypes
from ctypes import (
    CDLL,
    CFUNCTYPE,
    Structure,
    c_bool,
    c_int,
    c_char_p,
    c_wchar_p,
    c_uint64,
    c_void_p,
    c_uint,
    c_uint32,
    c_uint8,
    c_float,
    c_char,
    create_unicode_buffer,
)
from ctypes.wintypes import DWORD, LPCWSTR
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
import urllib.request
import struct
import zlib
import psutil

import state
import config
from core.logger import log_sys, log_trans

LUNA_RELEASE_ZIP_URL = "https://github.com/HIllya51/LunaTranslator/releases/download/v12.1.2.12/LunaTranslator_x64.zip"


def get_lunahook_dir():
    """Returns absolute path to tools/lunahook directory."""
    base_dir = config.get_writable_dir()
    cand = os.path.join(base_dir, "tools", "lunahook")
    if os.path.exists(cand):
        return cand
    fallback = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "lunahook")
    return fallback if os.path.exists(fallback) else cand


def is_lunahook_installed():
    """Verifies that all required LunaHook DLLs and helper executables exist."""
    l_dir = get_lunahook_dir()
    required = [
        "LunaHost64.dll",
        "LunaHook32.dll",
        "LunaHook64.dll",
        "LunaSubprocess32.exe",
        "LunaSubprocess64.exe",
    ]
    return all(os.path.exists(os.path.join(l_dir, f)) for f in required)


def is_only_dots(text: str) -> bool:
    """
    Checks if game dialogue consists purely of dots, ellipses, silence leaders, or symbols,
    even when preceded by speaker tags or enclosed in quotes/brackets.
    """
    if not text:
        return True
    t = text.strip()
    if not t:
        return True

    # Strip quotes, enclosing brackets, and whitespace from raw text
    raw_clean = re.sub(r'[「」『』\(\)（）\"\'\“\”\‘\’\〈\〉\《\》\【\】\〔\〕\[\]\{\}\s]', '', t)
    if not raw_clean:
        # Dialogue was only empty quotes or whitespace (e.g. "", "   ", "「」")
        return True

    # Pattern covering Japanese and ASCII silence leaders: dots, ellipses, dashes, middle dots, silence symbols
    dot_pattern = r'^[\.\…\‥\・\･\。\．\·\─\―\—\ー\~\～\*\_\-]+$'

    # If the clean text without any speaker stripping is already purely dots, return True immediately
    if re.match(dot_pattern, raw_clean):
        return True

    # Strip speaker prefix when followed by dialogue text:
    # 1. Bracketed speaker tag: [Ayase] "...", 【拓巳】..., （綾瀬）...
    m = re.match(r'^[【\[\(\<（][^】\]\)\>）]{1,20}[】\]\)\>）]\s*(.+)$', t, re.DOTALL)
    if m:
        t = m.group(1).strip()
    else:
        # 2. Speaker before colon or newline: '拓巳: ...', '拓巳：...', '綾瀬\n...'
        m = re.match(r'^[^\s「『（【\[\n\r:：]{1,15}[：:\n\r]+\s*(.+)$', t, re.DOTALL)
        if m:
            t = m.group(1).strip()
        else:
            # 3. Speaker immediately followed by opening quote: e.g. '拓巳「……」' or '『拓巳』「……」'
            m = re.match(r'^(?:[^\s「『（【\[\n\r:：]{1,15}|[『「][^』」]{1,15}[』」])(?=[「『（【])\s*(.+)$', t, re.DOTALL)
            if m:
                t = m.group(1).strip()

    # Strip quotes, enclosing brackets, and whitespace from remaining dialogue
    t_clean = re.sub(r'[「」『』\(\)（）\"\'\“\”\‘\’\〈\〉\《\》\【\】\〔\〕\[\]\{\}\s]', '', t)

    if not t_clean:
        # Dialogue after speaker tag was empty quotes or whitespace (e.g. 拓巳「」)
        return True

    return bool(re.match(dot_pattern, t_clean))


def resolve_lnk(lnk_path):
    """Resolves Windows shortcut (.lnk) to its target executable path."""
    if not lnk_path or not lnk_path.lower().endswith(".lnk") or not os.path.exists(lnk_path):
        return lnk_path

    # Method 1: NativeUtils.dll
    l_dir = get_lunahook_dir()
    native_dll_path = os.path.join(l_dir, "NativeUtils.dll")
    if os.path.exists(native_dll_path):
        try:
            nu = CDLL(native_dll_path)
            buf_path = create_unicode_buffer(512)
            buf_tgt = create_unicode_buffer(512)
            buf_icon = create_unicode_buffer(512)
            buf_dir = create_unicode_buffer(512)
            nu.GetLnkTargetPath(c_wchar_p(lnk_path), buf_path, buf_tgt, buf_icon, buf_dir)
            if buf_path.value and os.path.exists(buf_path.value):
                return buf_path.value
            if buf_tgt.value and os.path.exists(buf_tgt.value):
                return buf_tgt.value
        except Exception:
            pass

    # Method 2: PowerShell WScript.Shell fallback
    try:
        cmd = f"(New-Object -COM WScript.Shell).CreateShortcut('{lnk_path}').TargetPath"
        res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=3)
        tgt = res.stdout.strip()
        if tgt and os.path.exists(tgt):
            return tgt
    except Exception:
        pass

    return lnk_path


def get_pe_architecture(exe_path):
    """
    Reads machine architecture directly from the executable PE header on disk.
    0x014C -> x86 (32-bit)
    0x8664 / 0xAA64 -> x64 (64-bit)
    """
    if not exe_path or not os.path.exists(exe_path):
        return None
    try:
        with open(exe_path, "rb") as f:
            hdr = f.read(1024)
            if len(hdr) < 64 or hdr[:2] != b"MZ":
                return None
            pe_off = int.from_bytes(hdr[0x3C:0x40], "little")
            if pe_off + 6 > len(hdr):
                f.seek(pe_off)
                pe_sig = f.read(6)
            else:
                pe_sig = hdr[pe_off:pe_off + 6]
            if pe_sig[:4] != b"PE\x00\x00":
                return None
            machine = int.from_bytes(pe_sig[4:6], "little")
            if machine == 0x014C:
                return "x86"
            elif machine in (0x8664, 0xAA64, 0x0200):
                return "x64"
    except Exception:
        pass
    return None


def get_process_architecture(pid, exe_path=None):
    """
    Determines whether target process PID is 32-bit (x86) or 64-bit (x64).
    1. Reads PE header from exe_path if provided.
    2. Reads PE header from proc.exe() via psutil.
    3. Fallback to kernel32 IsWow64Process API.
    4. Defaults to x64 on 64-bit Windows.
    """
    # 1. Check given exe_path
    if exe_path:
        arch = get_pe_architecture(exe_path)
        if arch:
            return arch

    # 2. Try obtaining exe_path from psutil and reading its PE header
    try:
        proc = psutil.Process(pid)
        p_exe = proc.exe()
        if p_exe and os.path.exists(p_exe):
            arch = get_pe_architecture(p_exe)
            if arch:
                return arch
    except Exception:
        pass

    # 3. Fallback to Windows IsWow64Process
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                handle = kernel32.OpenProcess(0x0400, False, pid)
            if handle:
                try:
                    from ctypes import wintypes
                    is_wow64 = wintypes.BOOL()
                    if kernel32.IsWow64Process(handle, ctypes.byref(is_wow64)):
                        # If IsWow64 is TRUE, 32-bit process running under WOW64
                        return "x86" if is_wow64.value else "x64"
                finally:
                    kernel32.CloseHandle(handle)
        except Exception:
            pass

    return "x64"


def list_game_processes():
    """
    Enumerates running desktop processes with windows, filtering out system background processes.
    Returns list of dicts: [{'pid': int, 'name': str, 'title': str, 'arch': str, 'exe': str}]
    """
    results = []
    seen_pids = set()

    hwnds_by_pid = {}
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        from ctypes import wintypes
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def _enum_proc(hwnd, lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    title = buff.value.strip()
                    if title:
                        pid = wintypes.DWORD()
                        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                        if pid.value and pid.value not in hwnds_by_pid:
                            hwnds_by_pid[pid.value] = title
            return True

        user32.EnumWindows(WNDENUMPROC(_enum_proc), 0)

    my_pid = os.getpid()
    ignore_names = {
        "explorer.exe", "svchost.exe", "system", "registry", "taskmgr.exe",
        "dwm.exe", "cmd.exe", "powershell.exe", "conhost.exe", "python.exe",
        "lunasubprocess32.exe", "lunasubprocess64.exe", "phoneexperiencehost.exe",
        "phonehost.exe", "runtimebroker.exe", "shellexperiencehost.exe",
        "searchhost.exe", "startmenuexperiencehost.exe", "textinputhost.exe",
        "applicationframehost.exe", "gamebar.exe", "gamebarftserver.exe",
        "ctfmon.exe", "securityhealthsystray.exe", "smartscreen.exe",
        "searchindexer.exe", "sihost.exe", "spoolsv.exe"
    }

    # Universal Windows system/store prefixes (resolved via env vars to avoid hardcoded drive/user paths)
    system_root = os.path.normcase(os.path.abspath(os.environ.get("SystemRoot") or r"C:\Windows"))
    if not system_root.endswith(os.sep):
        system_root += os.sep
    program_files = os.path.normcase(os.path.abspath(os.environ.get("ProgramFiles") or r"C:\Program Files"))
    ms_windows_apps_prefix = os.path.join(program_files, "windowsapps", "microsoft.")

    for proc in psutil.process_iter(['pid', 'name', 'exe']):
        try:
            pid = proc.info['pid']
            if pid == my_pid or pid in seen_pids:
                continue
            pname = (proc.info['name'] or '').strip()
            if not pname or pname.lower() in ignore_names:
                continue

            exe = proc.info.get('exe') or ""
            if exe:
                norm_exe = os.path.normcase(os.path.abspath(exe))
                if norm_exe.startswith(system_root) or norm_exe.startswith(ms_windows_apps_prefix):
                    continue

            title = hwnds_by_pid.get(pid, "")
            arch = get_process_architecture(pid, exe_path=exe)

            results.append({
                "pid": pid,
                "name": pname,
                "title": title if title else pname,
                "arch": arch,
                "exe": exe,
                "path": exe
            })
            seen_pids.add(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    results.sort(key=lambda x: (0 if x['title'] != x['name'] else 1, x['name'].lower()))
    return results


def download_and_extract_lunahook(progress_cb=None):
    """
    Downloads and extracts LunaHook binaries from LunaTranslator release zip via HTTP Range requests.
    Directly extracts the required DLLs and helper EXEs without downloading unneeded files.
    """
    l_dir = get_lunahook_dir()
    os.makedirs(l_dir, exist_ok=True)

    try:
        log_sys(f"[INFO] [LunaHook] Fetching release metadata from: {LUNA_RELEASE_ZIP_URL}")
        req = urllib.request.Request(LUNA_RELEASE_ZIP_URL, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=15)
        size = int(resp.headers.get("Content-Length", 0))

        # Fetch tail to parse ZIP central directory
        req = urllib.request.Request(
            LUNA_RELEASE_ZIP_URL,
            headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={max(0, size - 131072)}-{size - 1}"}
        )
        tail = urllib.request.urlopen(req, timeout=15).read()

        cd_start = None
        cd_size = None
        for i in range(len(tail) - 22, -1, -1):
            if tail[i:i + 4] == b"PK\x05\x06":
                disk_no, cd_disk, disk_entries, total_entries, cd_size, cd_start = struct.unpack("<HHHHII", tail[i + 4:i + 20])
                break

        if cd_start is None or cd_size is None:
            raise ValueError("Could not locate central directory in release zip")

        req = urllib.request.Request(
            LUNA_RELEASE_ZIP_URL,
            headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={cd_start}-{cd_start + cd_size - 1}"}
        )
        cd_data = urllib.request.urlopen(req, timeout=15).read()

        targets = [
            "LunaHook32.dll", "LunaHook64.dll", "LunaHost64.dll",
            "LunaTmpFontLoader.dll", "LunaSubprocess32.exe", "LunaSubprocess64.exe",
            "NativeUtils.dll"
        ]
        files_to_get = []
        pos = 0
        while pos < len(cd_data):
            if cd_data[pos:pos + 4] != b"PK\x01\x02":
                break
            method = int.from_bytes(cd_data[pos + 10:pos + 12], "little")
            comp_size = int.from_bytes(cd_data[pos + 20:pos + 24], "little")
            uncomp_size = int.from_bytes(cd_data[pos + 24:pos + 28], "little")
            fn_len = int.from_bytes(cd_data[pos + 28:pos + 30], "little")
            extra_len = int.from_bytes(cd_data[pos + 30:pos + 32], "little")
            comment_len = int.from_bytes(cd_data[pos + 32:pos + 34], "little")
            local_offset = int.from_bytes(cd_data[pos + 42:pos + 46], "little")
            fn = cd_data[pos + 46:pos + 46 + fn_len].decode("utf-8", errors="ignore")

            for t in targets:
                if fn.endswith(t):
                    files_to_get.append((t, comp_size, uncomp_size, local_offset, method))
            pos += 46 + fn_len + extra_len + comment_len

        total_files = len(files_to_get)
        for idx, (filename, comp_size, uncomp_size, local_offset, method) in enumerate(files_to_get):
            req = urllib.request.Request(
                LUNA_RELEASE_ZIP_URL,
                headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={local_offset}-{local_offset + 30 + 256}"}
            )
            hdr = urllib.request.urlopen(req, timeout=15).read()
            loc_fn_len = int.from_bytes(hdr[26:28], "little")
            loc_extra_len = int.from_bytes(hdr[28:30], "little")
            data_start = local_offset + 30 + loc_fn_len + loc_extra_len
            data_end = data_start + comp_size - 1

            req = urllib.request.Request(
                LUNA_RELEASE_ZIP_URL,
                headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={data_start}-{data_end}"}
            )
            comp_data = urllib.request.urlopen(req, timeout=15).read()
            if method == 8:
                data = zlib.decompress(comp_data, -15)
            elif method == 0:
                data = comp_data
            else:
                continue

            out_path = os.path.join(l_dir, filename)
            with open(out_path, "wb") as f:
                f.write(data)

            if progress_cb:
                pct = int((idx + 1) * 100 / total_files)
                progress_cb(pct)

        log_sys("[INFO] [LunaHook] All LunaHook binaries successfully extracted.")
        return True, "Success"
    except Exception as e:
        log_sys(f"[ERROR] [LunaHook] Installation error: {e}")
        return False, str(e)


# =========================================================================
# CTYPES STRUCTURES & CALLBACK PROTOTYPES FOR LUNAHOST64.DLL
# =========================================================================

class ThreadParam(Structure):
    _fields_ = [
        ("processId", c_uint),
        ("addr", c_uint64),
        ("ctx", c_uint64),
        ("ctx2", c_uint64),
    ]

    def __hash__(self):
        return hash((self.processId, self.addr, self.ctx, self.ctx2))

    def __eq__(self, other):
        return (self.processId, self.addr, self.ctx, self.ctx2) == (
            other.processId, other.addr, other.ctx, other.ctx2
        )


ProcessEvent = CFUNCTYPE(None, DWORD)
ThreadEvent_maybeEmbed = CFUNCTYPE(None, c_wchar_p, c_char_p, ThreadParam, c_bool)
ThreadEvent = CFUNCTYPE(None, c_wchar_p, c_char_p, ThreadParam)
OutputCallback = CFUNCTYPE(None, c_wchar_p, c_char_p, ThreadParam, c_wchar_p)
HostInfoHandler = CFUNCTYPE(None, c_int, c_wchar_p)
HookInsertHandler = CFUNCTYPE(None, DWORD, c_uint64, c_wchar_p)
EmbedCallback = CFUNCTYPE(None, c_wchar_p, ThreadParam)
I18NQueryCallback = CFUNCTYPE(c_void_p, c_wchar_p)
EmuGameInfoCallback = CFUNCTYPE(None, c_wchar_p, c_wchar_p, c_wchar_p)



def apply_lunahook_filters(text: str) -> str:
    """
    Applies user-defined Regex and substring replacement rules to raw hooked text
    before passing it to the translation engine.
    """
    if not text:
        return text
    if not getattr(state, "lunahook_regex_enabled", True):
        return text
    rules = getattr(state, "lunahook_regex_filters", [])
    if not rules:
        return text

    res = text
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        pat = rule.get("pattern", "")
        rep = rule.get("replace", "")
        if not pat:
            continue
        is_rgx = rule.get("is_regex", False)
        try:
            if is_rgx:
                res = re.sub(pat, rep, res)
            else:
                res = res.replace(pat, rep)
        except Exception as e:
            pass
    return res


class LunaHookService:
    """
    Manages process hooking via LunaHost64.dll and cross-bitness LunaHook32/64 DLLs.
    Replaces legacy Textractor with modern MinHook-based inline hooking and VEH support.
    """
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = LunaHookService()
        return cls._instance

    @staticmethod
    def _fmt_engine(e_code):
        if not e_code:
            return "Google Quick"
        if e_code.startswith("local_"):
            fname = e_code[len("local_"):]
            try:
                from core.model_manager import SUPPORTED_MODELS
                meta = SUPPORTED_MODELS.get(fname)
                title = meta["title"] if meta else fname.replace(".gguf", "")
                return f"Local AI ({title})"
            except Exception:
                return f"Local AI ({fname})"
        elif e_code in ("google_api", "fast_google"):
            return "Google Quick"
        elif e_code == "google_web_rpc":
            return "Google Web RPC"
        elif e_code in ("google", "google2"):
            return "Google Chrome JS"
        elif e_code == "yandex_chrome":
            return "Yandex Chrome JS"
        elif e_code in ("ts_google", "translators"):
            return "Translators (Google)"
        elif e_code == "ts_bing":
            return "Translators (Bing)"
        elif e_code == "ts_yandex":
            return "Translators (Yandex)"
        return e_code

    def __init__(self):
        self.lock = threading.RLock()
        self.dll_loaded = False
        self.LunaHost = None

        self.attached_pid = None
        self.attached_pname = None
        self.attached_arch = "x64"
        self.attached_exe = None

        # Threads: { handle_str: { 'handle': str, 'name': str, 'code': str, 'tp': ThreadParam, 'count': int, 'last_text': str } }
        self.threads = {}
        self.active_handle = "all"

        # UI listeners
        self.thread_callbacks = []
        self.text_callbacks = []
        self.status_callbacks = []

        # Keep ctypes callbacks alive in memory to prevent Python GC collection
        self._keepref = []

        # Stream debouncer & Single-Flight Concurrency Controls
        self.debounce_lock = threading.RLock()
        self._trans_lock = threading.Lock()
        self._current_sequence_id = 0
        state.lunahook_current_sequence_id = 0
        self._is_translating = False
        self._is_stage2_translating = False
        self.last_sent_text = ""
        self.debounce_timer = None
        self.pending_text = ""
        self.pending_thread = None

        # Background worker pool for parallel inpaint preparation during translation
        self._inpaint_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="LunaInpaint")

        self._init_lunahost()

    def _init_lunahost(self):
        """Loads LunaHost64.dll and registers C callbacks via Luna_Start."""
        if not is_lunahook_installed():
            log_sys("[WARN] [LunaHook] LunaHook binaries not fully installed yet.")
            return

        l_dir = get_lunahook_dir()
        host_dll = os.path.join(l_dir, "LunaHost64.dll")
        if not os.path.exists(host_dll):
            return

        try:
            self.LunaHost = CDLL(host_dll)

            self.LunaHost.Luna_Start.argtypes = (
                ProcessEvent,
                ProcessEvent,
                ThreadEvent_maybeEmbed,
                ThreadEvent,
                OutputCallback,
                HostInfoHandler,
                HookInsertHandler,
                EmbedCallback,
                I18NQueryCallback,
                EmuGameInfoCallback,
            )
            self.LunaHost.Luna_ConnectProcess.argtypes = (DWORD,)
            self.LunaHost.Luna_CheckIfNeedInject.argtypes = (DWORD,)
            self.LunaHost.Luna_CheckIfNeedInject.restype = c_bool
            self.LunaHost.Luna_InsertHookCode.argtypes = (DWORD, LPCWSTR)
            self.LunaHost.Luna_RemoveHook.argtypes = (DWORD, c_uint64)
            self.LunaHost.Luna_DetachProcess.argtypes = (DWORD,)
            self.LunaHost.Luna_Settings.argtypes = (c_int, c_int, c_int, c_int, c_bool)
            self.LunaHost.Luna_SettingsEx.argtypes = (
                DWORD,
                c_uint32,
                c_uint8,
                c_bool,
                c_wchar_p,
                c_uint32,
                c_bool,
                c_bool,
                c_bool,
                c_float,
                c_bool,
                c_wchar_p,
            )
            self.LunaHost.Luna_ResetLang.argtypes = ()

            # Register callbacks
            cb_procs = [
                ProcessEvent(self._on_proc_connect),
                ProcessEvent(self._on_proc_remove),
                ThreadEvent_maybeEmbed(self._on_new_hook),
                ThreadEvent(self._on_remove_hook),
                OutputCallback(self._on_output),
                HostInfoHandler(self._on_host_info),
                HookInsertHandler(self._on_hook_insert),
                EmbedCallback(self._on_embed_dummy),
                I18NQueryCallback(self._on_i18n_dummy),
                EmuGameInfoCallback(self._on_emu_dummy),
            ]
            self._keepref = cb_procs
            self.LunaHost.Luna_Start(*cb_procs)

            # Apply standard settings with configured flush delay: codepage=932 (Japanese Shift-JIS/UTF-8), maxBuffer=3000, maxHistory=1000000
            flush_delay = getattr(state, "lunahook_flush_delay", 250)
            self.LunaHost.Luna_Settings(flush_delay, 932, 3000, 1000000, False)
            self.LunaHost.Luna_ResetLang()

            self.dll_loaded = True
            log_sys("[INFO] [LunaHook] LunaHost64.dll initialized successfully.")
        except Exception as e:
            log_sys(f"[ERROR] [LunaHook] Failed to initialize LunaHost64.dll: {e}")
            self.dll_loaded = False

    def register_thread_callback(self, cb):
        if cb not in self.thread_callbacks:
            self.thread_callbacks.append(cb)

    def register_text_callback(self, cb):
        if cb not in self.text_callbacks:
            self.text_callbacks.append(cb)

    def apply_settings(self, flush_delay=None):
        if not self.dll_loaded or not self.LunaHost:
            return
        if flush_delay is None:
            flush_delay = getattr(state, "lunahook_flush_delay", 250)
        try:
            flush_delay = int(flush_delay)
            self.LunaHost.Luna_Settings(flush_delay, 932, 3000, 1000000, False)
            if self.attached_pid:
                self.LunaHost.Luna_SettingsEx(
                    self.attached_pid,
                    flush_delay,
                    2,
                    False,
                    "",
                    0,
                    True,
                    False,
                    False,
                    1.0,
                    True,
                    ""
                )
            log_sys(f"[INFO] [LunaHook] Applied sentence flush delay: {flush_delay}ms")
        except Exception as e:
            log_sys(f"[WARN] [LunaHook] Failed to apply settings: {e}")

    def register_status_callback(self, cb):
        if cb not in self.status_callbacks:
            self.status_callbacks.append(cb)

    def notify_status(self, connected, msg=""):
        for cb in self.status_callbacks:
            try:
                cb(connected, msg)
            except Exception:
                pass

    def launch_and_attach(self, exe_path):
        """
        Launches game executable from path and attaches LunaHook to the created process.
        """
        if not exe_path or not os.path.exists(exe_path):
            return False, "Executable does not exist"

        try:
            exe_dir = os.path.dirname(exe_path)
            log_sys(f"[INFO] [LunaHook] Launching game executable: {exe_path}")
            proc = subprocess.Popen([exe_path], cwd=exe_dir)
            time.sleep(0.8)

            pname = os.path.basename(exe_path)
            return self.attach_process(proc.pid, pname, exe_path=exe_path)
        except Exception as e:
            log_sys(f"[ERROR] [LunaHook] Failed to launch game: {e}")
            return False, str(e)

    def attach_process(self, pid, proc_name=None, exe_path=None):
        """
        Attaches LunaHook to target process PID.
        Determines architecture, prepares pipe, and injects LunaHook32/64.dll safely.
        """
        with self.lock:
            if not self.dll_loaded:
                self._init_lunahost()
                if not self.dll_loaded:
                    return False, "LunaHost64.dll is not loaded."

            import psutil
            if not psutil.pid_exists(pid):
                log_sys(f"[ERROR] [LunaHook] Process PID {pid} is not running.")
                return False, f"Process PID {pid} is not running."

            self.detach_process()

            arch = get_process_architecture(pid, exe_path=exe_path)
            self.attached_arch = arch
            self.attached_exe = exe_path
            state.lunahook_target_arch = arch
            state.textractor_target_arch = arch

            l_dir = get_lunahook_dir()
            bit_suffix = "64" if arch == "x64" else "32"
            dll_path = os.path.join(l_dir, f"LunaHook{bit_suffix}.dll")
            injector_exe = os.path.join(l_dir, f"LunaSubprocess{bit_suffix}.exe")

            if not os.path.exists(dll_path) or not os.path.exists(injector_exe):
                return False, f"Missing LunaHook binaries for {arch} ({dll_path})"

            self.attached_pid = pid
            self.attached_pname = proc_name or f"PID_{pid}"
            state.lunahook_selected_pid = pid
            state.lunahook_selected_process = self.attached_pname
            state.textractor_selected_pid = pid
            state.textractor_selected_process = self.attached_pname
            self.threads.clear()

            log_sys(f"[INFO] [LunaHook] Connecting to PID {pid} ({self.attached_pname}, {arch})...")

            try:
                # 1. Register connection intent in host DLL
                self.LunaHost.Luna_ConnectProcess(pid)

                # 2. Check if injection is required and perform injection
                if self.LunaHost.Luna_CheckIfNeedInject(pid):
                    log_sys(f"[INFO] [LunaHook] Injecting {os.path.basename(dll_path)} into PID {pid} ({arch})...")
                    CREATE_NO_WINDOW = 0x08000000
                    res = subprocess.run(
                        [injector_exe, "dllinject", str(pid), dll_path],
                        creationflags=CREATE_NO_WINDOW,
                        timeout=10
                    )
                    # LunaSubprocess dllinject returns 1 on success, 0 on failure/permission denied
                    if res.returncode != 1:
                        log_sys(f"[WARN] [LunaHook] Standard injection returned {res.returncode}. Attempting elevated injection...")
                        shell32 = ctypes.windll.shell32
                        ret = shell32.ShellExecuteW(
                            0,
                            "runas",
                            injector_exe,
                            f'dllinject {pid} "{dll_path}"',
                            None,
                            0  # SW_HIDE
                        )
                        if ret <= 32:
                            log_sys(f"[ERROR] [LunaHook] Elevated injection failed or cancelled (code: {ret}).")
                            return False, f"Injection failed (elevation required or cancelled, code {ret})"
                        time.sleep(0.5)

                state.lunahook_connected = True
                state.textractor_connected = True
                state.lunahook_mode = True
                state.textractor_mode = True

                # Reset sequence ID, timers, and inpaint caches for fresh session
                with self.debounce_lock:
                    self._current_sequence_id = 0
                    state.lunahook_current_sequence_id = 0
                    self.last_sent_text = ""
                    self.pending_text = ""
                    self.pending_raw = ""
                    self.pending_thread = None
                    if self.debounce_timer:
                        try:
                            self.debounce_timer.cancel()
                        except Exception:
                            pass
                        self.debounce_timer = None
                    self._is_translating = False
                    self._is_stage2_translating = False

                state.lunahook_clean_bg = None
                state.lunahook_clean_bg_seq_id = 0
                state.lunahook_last_text_groups = []
                state.lunahook_last_geom = None
                state.lunahook_last_rendered_seq_id = 0
                state.accumulated_inpaint_canvas = None
                state.accumulated_envelopes = []
                state.last_rendered_envelopes = []
                state.last_turkish_translation = ""
                state.last_translated_text = ""
                state.last_lunahook_stage1_text = ""
                state.last_lunahook_stage2_text = ""
                state.lunahook_inpaint_visible = False
                state.lunahook_box_visible = False

                # Purge OCR & Inpaint models from VRAM when in Hook mode (unless in Inpaint mode)
                if getattr(state, "lunahook_render_mode", "box") != "inpaint":
                    import core.ocr_engine as ocr_eng
                    ocr_eng.release_ocr_and_inpaint_vram()

                # Auto-reconnect saved hooks for this game
                auto_reconn = getattr(state, "lunahook_auto_reconnect", True) or getattr(state, "textractor_auto_reconnect", True)
                if auto_reconn:
                    saved = getattr(state, "lunahook_saved_hooks", {}).get(self.attached_pname, [])
                    if not saved:
                        saved = getattr(state, "textractor_saved_hooks", {}).get(self.attached_pname, [])
                    if saved:
                        log_sys(f"[INFO] [LunaHook] Auto-reconnecting {len(saved)} saved hook(s) for {self.attached_pname}")
                        def _delay_inject():
                            time.sleep(1.0)
                            for hk in saved:
                                self.insert_hook_code(hk, save=False)
                        threading.Thread(target=_delay_inject, daemon=True).start()

                is_emu = any(e in self.attached_pname.lower() for e in ["eden", "ppsspp", "rpcs3", "pcsx2", "vita3k", "yuzu", "citron", "suyu"])
                status_msg = f"Connected to {self.attached_pname} ({arch})"
                if is_emu:
                    status_msg += " (Restart/Reset game in emulator if needed)"
                self.notify_status(True, status_msg)
                return True, "Connected"
            except Exception as e:
                log_sys(f"[ERROR] [LunaHook] Attach error: {e}")
                self.notify_status(False, str(e))
                return False, str(e)

    def detach_process(self, from_proc_remove=False):
        """Detaches LunaHook from the target process and flushes runtime overlay states."""
        with self.lock:
            if not from_proc_remove and self.attached_pid and self.dll_loaded:
                try:
                    self.LunaHost.Luna_DetachProcess(self.attached_pid)
                except Exception as e:
                    log_sys(f"[WARN] [LunaHook] Detach error: {e}")

            self.attached_pid = None
            self.attached_pname = None
            self.attached_exe = None
            state.lunahook_connected = False
            state.textractor_connected = False
            state.lunahook_mode = False
            state.textractor_mode = False

            if self.debounce_timer:
                try:
                    self.debounce_timer.cancel()
                except Exception:
                    pass
                self.debounce_timer = None

            with self.debounce_lock:
                self.pending_text = ""
                self.pending_raw = ""
                self.pending_thread = None
                self.last_sent_text = ""
                self._is_translating = False
                self._is_stage2_translating = False
                self._current_sequence_id = 0
                state.lunahook_current_sequence_id = 0

            state.lunahook_clean_bg = None
            state.lunahook_clean_bg_seq_id = 0
            state.lunahook_last_text_groups = []
            state.lunahook_last_geom = None
            state.lunahook_last_rendered_seq_id = 0
            state.accumulated_inpaint_canvas = None
            state.accumulated_envelopes = []
            state.last_rendered_envelopes = []
            state.last_turkish_translation = ""
            state.last_translated_text = ""
            state.last_lunahook_stage1_text = ""
            state.last_lunahook_stage2_text = ""
            state.lunahook_inpaint_visible = False
            state.lunahook_box_visible = False

            import core.ocr_engine as ocr_eng
            state.ui_queue.put(lambda: ocr_eng._route_hide_overlay())

            self.notify_status(False, "Disconnected")

    def insert_hook_code(self, hook_code, save=True):
        """
        Injects a hook code into the hooked game via Luna_InsertHookCode.
        Optionally persists the hook code in ocr_config.json for automatic reconnect.
        """
        code = hook_code.strip()
        if not code:
            return False, "Empty hook code"

        if not self.attached_pid or not self.dll_loaded:
            return False, "Not connected to any process"

        try:
            self.LunaHost.Luna_InsertHookCode(self.attached_pid, code)
            log_sys(f"[INFO] [LunaHook] Injected hook code: {code} for PID {self.attached_pid}")

            if save and self.attached_pname:
                hooks_map = getattr(state, "lunahook_saved_hooks", {})
                proc_hooks = hooks_map.setdefault(self.attached_pname, [])
                if code not in proc_hooks:
                    proc_hooks.append(code)

                t_map = getattr(state, "textractor_saved_hooks", {})
                t_proc = t_map.setdefault(self.attached_pname, [])
                if code not in t_proc:
                    t_proc.append(code)

                config.save_config()

            return True, "Hook sent"
        except Exception as e:
            log_sys(f"[ERROR] [LunaHook] Failed to insert hook code: {e}")
            return False, str(e)

    def remove_saved_hook(self, hook_code):
        """Removes a saved hook code for current process."""
        code = hook_code.strip()
        if self.attached_pname:
            hooks_map = getattr(state, "lunahook_saved_hooks", {})
            proc_hooks = hooks_map.get(self.attached_pname, [])
            if code in proc_hooks:
                proc_hooks.remove(code)

            t_map = getattr(state, "textractor_saved_hooks", {})
            t_proc = t_map.get(self.attached_pname, [])
            if code in t_proc:
                t_proc.remove(code)

            config.save_config()
            return True
        return False

    # =========================================================================
    # LUNAHOOK HOST CALLBACK HANDLERS
    # =========================================================================

    def _on_proc_connect(self, pid):
        log_sys(f"[INFO] [LunaHook] Process {pid} connected to hook pipe.")
        state.lunahook_connected = True
        state.textractor_connected = True
        state.lunahook_mode = True
        state.textractor_mode = True

        # Initialize SettingsEx safely in background thread to avoid any callback pipe re-entrancy
        def _apply_delayed_settings():
            try:
                time.sleep(0.2)
                flush_delay = getattr(state, "lunahook_flush_delay", 250)
                self.LunaHost.Luna_SettingsEx(
                    pid,
                    flush_delay,   # timeout ms
                    2,      # charset
                    False,  # changecharset
                    "",     # font
                    0,      # displaymode
                    True,   # hook
                    False,  # clearText
                    False,  # changefontsize_use
                    1.0,    # changefontsize
                    True,   # is_hook
                    ""      # unityfontdir
                )
            except Exception as e:
                log_sys(f"[WARN] [LunaHook] Delayed SettingsEx call: {e}")

        threading.Thread(target=_apply_delayed_settings, daemon=True).start()
        self.notify_status(True, f"Connected to PID {pid}")

    def _on_proc_remove(self, pid):
        log_sys(f"[INFO] [LunaHook] Process {pid} disconnected.")
        if self.attached_pid == pid:
            self.detach_process(from_proc_remove=True)

    def _on_new_hook(self, hc, hn_bytes, tp, isembedable):
        try:
            name = hn_bytes.decode("utf-8", errors="replace") if hn_bytes else "Hook"
        except Exception:
            name = str(hn_bytes)

        code = str(hc) if hc else ""
        handle = f"{tp.addr:X}_{tp.ctx:X}"

        is_new = handle not in self.threads
        t_entry = self.threads.setdefault(handle, {
            "handle": handle,
            "name": name,
            "code": code,
            "tp": tp,
            "count": 0,
            "last_text": "",
        })

        if is_new:
            log_sys(f"[INFO] [LunaHook] Detected hook: [{name}] Code: {code} Addr: 0x{tp.addr:X}")
            for cb in self.thread_callbacks:
                try:
                    cb(t_entry)
                except Exception:
                    pass

    def _on_remove_hook(self, hc, hn_bytes, tp):
        handle = f"{tp.addr:X}_{tp.ctx:X}"
        if handle in self.threads:
            del self.threads[handle]

    def _on_output(self, hc, hn_bytes, tp, output_wstr):
        if not output_wstr:
            return
        text = str(output_wstr).strip()
        if not text:
            return

        handle = f"{tp.addr:X}_{tp.ctx:X}"
        name = hn_bytes.decode("utf-8", errors="replace") if hn_bytes else "Hook"
        code = str(hc) if hc else ""

        is_new = handle not in self.threads
        t_entry = self.threads.setdefault(handle, {
            "handle": handle,
            "name": name,
            "code": code,
            "tp": tp,
            "count": 0,
            "last_text": "",
        })
        t_entry["count"] += 1
        t_entry["last_text"] = text

        if is_new:
            for cb in self.thread_callbacks:
                try:
                    cb(t_entry)
                except Exception:
                    pass

        # Check filter
        active = getattr(state, "lunahook_active_hook", "all")
        if not active:
            active = getattr(state, "textractor_active_hook", "all")

        if active and active != "all" and active != handle and active != code and active != name:
            return

        # Debounce and translate
        self._debounce_and_dispatch(t_entry, text)

    def _on_host_info(self, info_type, text):
        if text:
            log_sys(f"[INFO] [LunaHook Host] ({info_type}): {text}")
            if info_type == 3:  # HOSTINFO.EmuConnected
                emu_msg = f"🎮 Emulator attached: {text}. Note: Attach before game starts or Restart/Reset inside emulator."
                log_sys(f"[INFO] [LunaHook] {emu_msg}")
                self.notify_status(True, emu_msg)
            elif info_type == 2:  # HOSTINFO.EmuWarning
                log_sys(f"[WARN] [LunaHook Emulator] {text}")
                self.notify_status(True, f"⚠️ Emulator: {text}")

    def _on_hook_insert(self, pid, addr, hc):
        log_sys(f"[INFO] [LunaHook] Hook code inserted at 0x{addr:X}: {hc}")

    def _on_embed_dummy(self, text, tp):
        pass

    def _on_i18n_dummy(self, text):
        return None

    def _on_emu_dummy(self, emu_id, title, ver):
        game_desc = f"{emu_id} - {title} ({ver})"
        log_sys(f"[INFO] [LunaHook] 🎮 In-Emulator Game Detected: {game_desc}")
        self.notify_status(True, f"🎮 Game Detected: {title or emu_id}")

    def _debounce_and_dispatch(self, thread_info, text):
        clean = " ".join(text.split())
        if not clean:
            return

        # Apply Regex / Character replacement filters
        filtered = apply_lunahook_filters(clean)
        if not filtered or filtered == self.last_sent_text:
            return

        # Immediately clear stale Target Word pool and keystroke buffer on new dialogue arrival
        try:
            import core.ocr_engine as ocr_eng
            ocr_eng._process_words_for_learning("", force=True)
        except Exception:
            pass

        with self.debounce_lock:
            self._current_sequence_id += 1
            state.lunahook_current_sequence_id = self._current_sequence_id
            my_seq = self._current_sequence_id
            self.pending_text = filtered
            self.pending_raw = clean
            self.pending_thread = thread_info
            # Reset stale stage texts synchronously on arrival so async UI clear callbacks cannot wipe new Stage 1 output
            state.last_lunahook_stage1_text = ""
            state.last_lunahook_stage2_text = ""
            if self.debounce_timer:
                self.debounce_timer.cancel()
            self.debounce_timer = threading.Timer(0.15, self._perform_translation, args=[my_seq])
            self.debounce_timer.daemon = True
            self.debounce_timer.start()

        # Auto-Hide or Clear: Immediately clear/hide previous overlay on new text detection
        render_mode = getattr(state, "lunahook_render_mode", "box")
        if render_mode == "inpaint":
            # Coalesce: Only queue _clear_inpaint if inpaint or box overlay is currently marked visible
            if getattr(state, "lunahook_inpaint_visible", False) or getattr(state, "lunahook_box_visible", False):
                state.lunahook_inpaint_visible = False
                state.lunahook_box_visible = False
                clear_target_seq = my_seq
                def _clear_inpaint(seq=clear_target_seq):
                    # Guard: Do not wipe cache or hide overlay if target sequence has already rendered
                    if getattr(state, "lunahook_last_rendered_seq_id", 0) < seq:
                        state.lunahook_inpaint_visible = False
                        state.lunahook_box_visible = False
                        import core.ocr_engine as ocr_eng
                        ocr_eng._route_hide_overlay()
                        try:
                            from core.live_inpaint_engine import clear_live_inpaint_cache
                            clear_live_inpaint_cache()
                        except Exception:
                            pass
                        state.lunahook_clean_bg = None
                        state.lunahook_clean_bg_seq_id = 0
                        state.lunahook_last_text_groups = []
                        state.lunahook_last_geom = None
                        state.accumulated_inpaint_canvas = None
                        state.accumulated_envelopes = []
                        state.last_rendered_envelopes = []
                        if getattr(state, "out_instance", None):
                            try:
                                state.out_instance.hide()
                            except Exception:
                                pass
                        if getattr(state, "luna_out_instance", None):
                            try:
                                state.luna_out_instance.hide_overlay()
                            except Exception:
                                pass
                state.ui_queue.put(_clear_inpaint)
        else:
            # Box mode coalesce: Only queue _clear_box if box is currently marked visible or has text
            has_box_text = getattr(state, "luna_out_instance", None) and getattr(state.luna_out_instance, "current_text", "")
            if getattr(state, "lunahook_box_visible", False) or has_box_text:
                state.lunahook_box_visible = False
                def _clear_box():
                    state.lunahook_box_visible = False
                    if getattr(state, "luna_out_instance", None):
                        state.luna_out_instance.current_text = ""
                        try:
                            state.luna_out_instance.update()
                        except Exception:
                            pass
                        if getattr(state, "lunahook_auto_hide_on_text", False):
                            state.luna_out_instance.hide_overlay()
                state.ui_queue.put(_clear_box)

            if getattr(state, "lunahook_auto_hide_on_text", False) and getattr(state, "lunahook_inpaint_visible", False):
                state.lunahook_inpaint_visible = False
                import core.ocr_engine as ocr_eng
                state.ui_queue.put(lambda: ocr_eng._route_hide_overlay())

    def _dispatch_output_to_screen(self, text, seq_id=None, is_stage2=False, inpaint_ctx=None, is_only_dots=False):
        if seq_id is not None and seq_id != self._current_sequence_id:
            return

        send_to_box = getattr(state, "lunahook_send_to_box", True) or getattr(state, "textractor_send_to_box", True)
        if not send_to_box:
            return

        render_mode = getattr(state, "lunahook_render_mode", "box")
        import core.ocr_engine as ocr_eng
        if render_mode == "inpaint":
            if is_only_dots:
                ocr_eng.render_lunahook_inpaint("", is_stage2=False, seq_id=seq_id, is_only_dots=True)
                return
            if inpaint_ctx is not None:
                ocr_eng.finish_lunahook_inpaint_render(text, inpaint_ctx, seq_id=seq_id, is_only_dots=is_only_dots)
            elif is_stage2:
                ocr_eng.render_lunahook_inpaint(text, is_stage2=True, seq_id=seq_id, is_only_dots=is_only_dots)
            else:
                ocr_eng.render_lunahook_inpaint(text, is_stage2=False, seq_id=seq_id)
        else:
            if is_only_dots:
                if getattr(state, "luna_out_instance", None):
                    state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
            else:
                ocr_eng.render_text_to_luna_box(text, seq_id=seq_id)

    def _perform_translation(self, seq_id=None):
        if seq_id is not None and seq_id != self._current_sequence_id:
            return

        with self._trans_lock:
            if seq_id is not None and seq_id != self._current_sequence_id:
                return

            with self.debounce_lock:
                final_text = self.pending_text
                t_info = self.pending_thread
                if not final_text:
                    return
                self.last_sent_text = final_text

            self._is_translating = True
            try:
                import time
                from core.translation import translate_lunahook_step
                dual_enabled = getattr(state, "lunahook_dual_translate_enabled", False)
                dual_mode = getattr(state, "lunahook_dual_mode", "manual")
                send_to_box = getattr(state, "lunahook_send_to_box", True) or getattr(state, "textractor_send_to_box", True)
                render_mode = getattr(state, "lunahook_render_mode", "box")

                state.last_lunahook_orig_text = final_text
                state.last_lunahook_thread_info = t_info
                # Clear previous canvas envelopes for new translation pass
                state.accumulated_inpaint_canvas = None
                state.accumulated_envelopes = []
                state.last_rendered_envelopes = []
                # Clear vocabulary and typing buffer at the start of translation
                try:
                    import core.ocr_engine as ocr_eng
                    ocr_eng._process_words_for_learning("", force=True)
                except Exception:
                    pass

                if is_only_dots(final_text):
                    log_sys(f"[INFO] [LunaHook] Pure dots/silence detected in dialogue. Skipping translation APIs.")
                    state.last_lunahook_stage1_text = ""
                    state.last_lunahook_stage2_text = ""
                    state.last_turkish_translation = ""
                    state.last_translated_text = ""

                    import core.ocr_engine as ocr_eng
                    ocr_eng._process_words_for_learning("", force=True)
                    state.ui_queue.put(lambda: ocr_eng._route_hide_overlay())
                    if getattr(state, "luna_out_instance", None):
                        state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

                    timing_info = {
                        "s1_elapsed": 0.0,
                        "s2_elapsed": 0.0,
                        "total_elapsed": 0.0,
                        "engine": "Silence (Skipped)",
                        "src_lang": getattr(state, "source_lang", "ja"),
                        "tgt_lang": getattr(state, "target_lang", "tr")
                    }
                    for cb in self.text_callbacks:
                        try:
                            cb(t_info, final_text, "", "", False, timing_info)
                        except TypeError:
                            try:
                                cb(t_info, final_text, "", "", False)
                            except TypeError:
                                try:
                                    cb(t_info, final_text, "")
                                except Exception:
                                    pass
                    return

                # Concurrently prepare inpaint background, box detection, and mask during translation
                inpaint_future = None
                if render_mode == "inpaint" and send_to_box:
                    import core.ocr_engine as ocr_eng
                    inpaint_future = self._inpaint_pool.submit(ocr_eng.prepare_lunahook_inpaint_context, seq_id)

                if dual_enabled:
                    # ================= 1. STAGE 1 (Ja -> En) =================
                    if seq_id is not None and seq_id != self._current_sequence_id:
                        return

                    s1_src = getattr(state, "lunahook_stage1_src", "ja")
                    s1_tgt = getattr(state, "lunahook_stage1_tgt", "en")
                    s1_eng = getattr(state, "lunahook_stage1_engine", "google_api")
                    s1_name = self._fmt_engine(s1_eng)

                    log_sys(f"[INFO] [LunaHook Dual] Running Stage 1 ({s1_name}: {s1_src} -> {s1_tgt})...")
                    t_s1_start = time.time()
                    stage1_out = translate_lunahook_step(final_text, engine=s1_eng, src_lang=s1_src, target_lang=s1_tgt, stage=1)
                    t_s1_elapsed = time.time() - t_s1_start

                    if seq_id is not None and seq_id != self._current_sequence_id:
                        return

                    if not stage1_out or stage1_out.startswith("[System]") or stage1_out.startswith("[Sistem]"):
                        log_sys(f"[WARN] [LunaHook Dual] Stage 1 returned empty or error in {t_s1_elapsed:.2f}s.")
                        return

                    log_sys(f"[INFO] [LunaHook Dual] Stage 1 completed in {t_s1_elapsed:.2f}s.")
                    state.last_lunahook_stage1_text = stage1_out

                    # Update Target Word vocabulary from Stage 1 intermediate translation
                    try:
                        from core.ocr_engine import _process_words_for_learning
                        _process_words_for_learning(stage1_out, force=True)
                    except Exception:
                        pass

                    if dual_mode == "auto":
                        # ================= 2. STAGE 2 AUTOMATIC (En -> Tr) =================
                        if seq_id is not None and seq_id != self._current_sequence_id:
                            return

                        s2_src = getattr(state, "lunahook_stage2_src", "en")
                        s2_tgt = getattr(state, "lunahook_stage2_tgt", "tr")
                        s2_eng = getattr(state, "lunahook_stage2_engine", "google_api")
                        s2_name = self._fmt_engine(s2_eng)

                        log_sys(f"[INFO] [LunaHook Dual] Running Stage 2 ({s2_name}: {s2_src} -> {s2_tgt})...")
                        self._is_stage2_translating = True
                        try:
                            t_s2_start = time.time()
                            stage2_out = translate_lunahook_step(stage1_out, engine=s2_eng, src_lang=s2_src, target_lang=s2_tgt, stage=2)
                            t_s2_elapsed = time.time() - t_s2_start
                            total_elapsed = t_s1_elapsed + t_s2_elapsed

                            if seq_id is not None and seq_id != self._current_sequence_id:
                                return

                            if not stage2_out or stage2_out.startswith("[System]") or stage2_out.startswith("[Sistem]"):
                                stage2_out = stage1_out

                            log_sys(f"[INFO] [LunaHook Dual] Stage 2 completed in {t_s2_elapsed:.2f}s (Total: {total_elapsed:.2f}s).")
                            state.last_lunahook_stage2_text = stage2_out
                            state.last_turkish_translation = stage2_out
                            state.last_translated_text = stage2_out
                            log_trans(stage2_out)

                            inpaint_ctx = None
                            if inpaint_future is not None:
                                try:
                                    inpaint_ctx = inpaint_future.result(timeout=12.0)
                                except Exception as e:
                                    log_sys(f"[WARN] [LunaHook Parallel] Inpaint context wait failed: {e}")

                            self._dispatch_output_to_screen(stage2_out, seq_id=seq_id, is_stage2=True, inpaint_ctx=inpaint_ctx)
                        finally:
                            self._is_stage2_translating = False

                        timing_info = {
                            "s1_elapsed": t_s1_elapsed,
                            "s2_elapsed": t_s2_elapsed,
                            "total_elapsed": total_elapsed,
                            "s1_engine": s1_name,
                            "s2_engine": s2_name,
                            "s1_src": s1_src,
                            "s1_tgt": s1_tgt,
                            "s2_src": s2_src,
                            "s2_tgt": s2_tgt
                        }

                        for cb in self.text_callbacks:
                            try:
                                cb(t_info, final_text, stage1_out, stage2_out, False, timing_info)
                            except TypeError:
                                try:
                                    cb(t_info, final_text, stage1_out, stage2_out, False)
                                except TypeError:
                                    try:
                                        cb(t_info, final_text, stage2_out)
                                    except Exception:
                                        pass
                    else:
                        # ================= 2. STAGE 2 MANUAL (Wait for Hotkey) =================
                        if seq_id is not None and seq_id != self._current_sequence_id:
                            return

                        state.last_lunahook_stage2_text = ""
                        state.last_turkish_translation = stage1_out
                        state.last_translated_text = stage1_out
                        log_trans(stage1_out)

                        inpaint_ctx = None
                        if inpaint_future is not None:
                            try:
                                inpaint_ctx = inpaint_future.result(timeout=12.0)
                            except Exception as e:
                                log_sys(f"[WARN] [LunaHook Parallel] Inpaint context wait failed: {e}")

                        self._dispatch_output_to_screen(stage1_out, seq_id=seq_id, is_stage2=False, inpaint_ctx=inpaint_ctx)

                        timing_info = {
                            "s1_elapsed": t_s1_elapsed,
                            "s2_elapsed": 0.0,
                            "total_elapsed": t_s1_elapsed,
                            "s1_engine": s1_name,
                            "s2_engine": None,
                            "s1_src": s1_src,
                            "s1_tgt": s1_tgt,
                            "s2_src": getattr(state, "lunahook_stage2_src", "en"),
                            "s2_tgt": getattr(state, "lunahook_stage2_tgt", "tr")
                        }

                        for cb in self.text_callbacks:
                            try:
                                cb(t_info, final_text, stage1_out, None, False, timing_info)
                            except TypeError:
                                try:
                                    cb(t_info, final_text, stage1_out, None, False)
                                except TypeError:
                                    try:
                                        cb(t_info, final_text, stage1_out)
                                    except Exception:
                                        pass
                else:
                    # Standard Single Translation
                    if seq_id is not None and seq_id != self._current_sequence_id:
                        return

                    src_lang = getattr(state, "source_lang", "ja")
                    tgt_lang = getattr(state, "target_lang", "tr")
                    engine = getattr(state, "translation_engine", "google_api")
                    eng_name = self._fmt_engine(engine)

                    log_sys(f"[INFO] [LunaHook] Running translation ({eng_name}: {src_lang} -> {tgt_lang})...")
                    t_start = time.time()
                    tr_out = translate_lunahook_step(final_text, engine=engine, src_lang=src_lang, target_lang=tgt_lang, stage=1)
                    t_elapsed = time.time() - t_start

                    if seq_id is not None and seq_id != self._current_sequence_id:
                        return

                    if not tr_out or tr_out.startswith("[System]") or tr_out.startswith("[Sistem]"):
                        log_sys(f"[WARN] [LunaHook] Translation returned empty or error in {t_elapsed:.2f}s.")
                        return

                    log_sys(f"[INFO] [LunaHook] Translation completed in {t_elapsed:.2f}s.")
                    state.last_lunahook_stage1_text = tr_out
                    state.last_lunahook_stage2_text = ""
                    state.last_turkish_translation = tr_out
                    state.last_translated_text = tr_out
                    log_trans(tr_out)

                    if getattr(state, "word_learning_enabled", False) or getattr(state, "in_game_word_translate", False):
                        try:
                            from core.ocr_engine import _process_words_for_learning
                            learning_src = tr_out if src_lang in ("ja", "zh", "ko", "japanese", "chinese", "korean") else final_text
                            _process_words_for_learning(learning_src, force=True)
                        except Exception:
                            pass

                    inpaint_ctx = None
                    if inpaint_future is not None:
                        try:
                            inpaint_ctx = inpaint_future.result(timeout=12.0)
                        except Exception as e:
                            log_sys(f"[WARN] [LunaHook Parallel] Inpaint context wait failed: {e}")

                    self._dispatch_output_to_screen(tr_out, seq_id=seq_id, is_stage2=False, inpaint_ctx=inpaint_ctx)

                    timing_info = {
                        "s1_elapsed": t_elapsed,
                        "s2_elapsed": 0.0,
                        "total_elapsed": t_elapsed,
                        "s1_engine": eng_name,
                        "s2_engine": None,
                        "engine": eng_name,
                        "src_lang": src_lang,
                        "tgt_lang": tgt_lang,
                        "s1_src": src_lang,
                        "s1_tgt": tgt_lang,
                    }

                    for cb in self.text_callbacks:
                        try:
                            cb(t_info, final_text, tr_out, None, False, timing_info)
                        except TypeError:
                            try:
                                cb(t_info, final_text, tr_out, None, False)
                            except TypeError:
                                try:
                                    cb(t_info, final_text, tr_out)
                                except Exception:
                                    pass

            except Exception as e:
                log_sys(f"[ERROR] [LunaHook] Translation dispatch failed: {e}")
            finally:
                self._is_translating = False

    def trigger_stage2_translation(self):
        """Translates the active Stage 1 sentence to Stage 2 on manual trigger."""
        with self.debounce_lock:
            if self._is_translating:
                log_sys("[WARN] [LunaHook Dual] Stage 1 translation in progress. Ignoring Stage 2 trigger.")
                return False, "Stage 1 in progress"
            if self._is_stage2_translating:
                log_sys("[WARN] [LunaHook Dual] Stage 2 translation already in progress. Ignoring duplicate trigger.")
                return False, "Stage 2 in progress"
            self._is_stage2_translating = True
            current_seq = self._current_sequence_id

        try:
            s1_text = getattr(state, "last_lunahook_stage1_text", "")
            if not s1_text or s1_text.startswith("[System]") or s1_text.startswith("[Sistem]"):
                log_sys("[WARN] [LunaHook] Stage 2 triggered but no Stage 1 text available.")
                return False, "No stage 1 text"

            if is_only_dots(s1_text):
                log_sys("[INFO] [LunaHook] Stage 1 text is pure dots/silence. Stage 2 translation skipped.")
                return False, "Silence skipped"

            if current_seq != self._current_sequence_id:
                return False, "Outdated sequence"

            import time
            from core.translation import translate_lunahook_step
            s2_src = getattr(state, "lunahook_stage2_src", "en")
            s2_tgt = getattr(state, "lunahook_stage2_tgt", "tr")
            s2_eng = getattr(state, "lunahook_stage2_engine", "google_api")
            s2_name = self._fmt_engine(s2_eng)

            log_sys(f"[INFO] [LunaHook Dual] Running manual Stage 2 ({s2_name}: {s2_src} -> {s2_tgt})...")
            t_s2_start = time.time()
            stage2_out = translate_lunahook_step(s1_text, engine=s2_eng, src_lang=s2_src, target_lang=s2_tgt, stage=2)
            t_s2_elapsed = time.time() - t_s2_start

            if current_seq != self._current_sequence_id:
                return False, "Outdated sequence"

            if not stage2_out or stage2_out.startswith("[System]") or stage2_out.startswith("[Sistem]"):
                log_sys(f"[WARN] [LunaHook Dual] Manual Stage 2 translation failed in {t_s2_elapsed:.2f}s.")
                return False, "Stage 2 translation failed"

            log_sys(f"[INFO] [LunaHook Dual] Manual Stage 2 completed in {t_s2_elapsed:.2f}s.")
            state.last_lunahook_stage2_text = stage2_out
            state.last_turkish_translation = stage2_out
            state.last_translated_text = stage2_out
            log_trans(stage2_out)

            self._dispatch_output_to_screen(stage2_out, seq_id=current_seq, is_stage2=True)

            t_info = getattr(state, "last_lunahook_thread_info", {})
            orig_text = getattr(state, "last_lunahook_orig_text", "")

            timing_info = {
                "s1_elapsed": 0.0,
                "s2_elapsed": t_s2_elapsed,
                "total_elapsed": t_s2_elapsed,
                "s1_engine": self._fmt_engine(getattr(state, "lunahook_stage1_engine", "google_api")),
                "s2_engine": s2_name,
                "s1_src": getattr(state, "lunahook_stage1_src", "ja"),
                "s1_tgt": getattr(state, "lunahook_stage1_tgt", "en"),
                "s2_src": s2_src,
                "s2_tgt": s2_tgt
            }

            for cb in self.text_callbacks:
                try:
                    cb(t_info, orig_text, s1_text, stage2_out, True, timing_info)
                except TypeError:
                    try:
                        cb(t_info, orig_text, s1_text, stage2_out, True)
                    except TypeError:
                        try:
                            cb(t_info, orig_text, stage2_out)
                        except Exception:
                            pass
                except Exception:
                    pass

            return True, stage2_out
        except Exception as e:
            log_sys(f"[ERROR] [LunaHook] Manual Stage 2 translation failed: {e}")
            return False, str(e)
        finally:
            with self.debounce_lock:
                self._is_stage2_translating = False
