"""BabilGemV5Lite application entry point launching native C# BabilUI."""

import ctypes
import datetime
import faulthandler
import logging
import os
import shutil
import subprocess
import sys
import traceback
import warnings

logging.getLogger("ppocr").setLevel(logging.ERROR)

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _ensure_stdio_streams():
    """Ensure stdout/stderr are non-None under pythonw.exe so writes never raise AttributeError."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")


def _normalize_python_for_backend(py_exe):
    """Prefer sibling python.exe over pythonw.exe so backend subprocess stdio pipes stay valid."""
    if not py_exe:
        return py_exe
    base = os.path.basename(py_exe).lower()
    if base == "pythonw.exe":
        console_exe = os.path.join(os.path.dirname(py_exe), "python.exe")
        if os.path.isfile(console_exe):
            return console_exe
    return py_exe


def _resolve_babil_ui_entry(app_dir=_ROOT_DIR):
    """Return BabilUI.dll if present, otherwise BabilUI.exe, or None if unavailable."""
    ui_dir = os.path.join(app_dir, "tools", "babil_ui")
    dll_path = os.path.join(ui_dir, "BabilUI.dll")
    if os.path.isfile(dll_path):
        return dll_path
    exe_path = os.path.join(ui_dir, "BabilUI.exe")
    if os.path.isfile(exe_path):
        return exe_path
    return None


def _has_dotnet10_desktop(dotnet_root):
    """Return True when dotnet_root contains a .NET 10 Microsoft.WindowsDesktop.App runtime."""
    if not dotnet_root:
        return False
    desktop_dir = os.path.join(dotnet_root, "shared", "Microsoft.WindowsDesktop.App")
    if not os.path.isdir(desktop_dir):
        return False
    try:
        return any(
            entry.startswith("10.") and os.path.isdir(os.path.join(desktop_dir, entry))
            for entry in os.listdir(desktop_dir)
        )
    except OSError:
        return False


def _resolve_dotnet10_runtime(app_dir=_ROOT_DIR, env=None):
    """Locate portable, DOTNET_ROOT, system, or PATH dotnet.exe with .NET 10 Desktop runtime."""
    env_map = os.environ if env is None else env
    seen = set()
    candidates = [
        os.path.join(app_dir, "dotnet"),
        env_map.get("DOTNET_ROOT", ""),
        os.path.join(env_map.get("ProgramFiles", r"C:\Program Files"), "dotnet"),
    ]
    path_dotnet = shutil.which("dotnet")
    if path_dotnet:
        candidates.append(os.path.dirname(os.path.abspath(path_dotnet)))

    for root in candidates:
        if not root:
            continue
        norm = os.path.normcase(os.path.abspath(root))
        if norm in seen:
            continue
        seen.add(norm)
        exe = os.path.join(root, "dotnet.exe")
        if os.path.isfile(exe) and _has_dotnet10_desktop(root):
            return exe, root

    return None, None


def _hide_console_if_needed(debug_mode=False):
    """Hide the Windows console window on non-debug startup."""
    if sys.platform == "win32" and not debug_mode:
        try:
            kernel32 = ctypes.WinDLL("kernel32")
            user32 = ctypes.WinDLL("user32")
            hwnd = kernel32.GetConsoleWindow()
            if hwnd:
                user32.ShowWindow(hwnd, 0)
        except Exception:
            pass


def _show_fatal_error(message, show_dialog=True):
    """Log fatal startup error and display a native Win32 error box when interactive."""
    _append_crash_log(f"[{datetime.datetime.now()}] [Launcher] {message}\n")
    if sys.stderr is not None:
        try:
            sys.stderr.write(f"[ERROR] {message}\n")
        except Exception:
            pass
    if show_dialog and sys.platform == "win32":
        try:
            ctypes.WinDLL("user32").MessageBoxW(0, message, "Tower of Babel v5 Lite", 0x10)
        except Exception:
            pass


def _append_crash_log(text):
    """Best-effort append to crash.log inside the writable application directory."""
    try:
        from config import get_writable_dir
        crash_log_path = os.path.join(get_writable_dir(), "crash.log")
        with open(crash_log_path, "a", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass


def _install_crash_handler():
    """Configure crash.log rotation, faulthandler, and sys.excepthook."""
    from config import get_writable_dir

    crash_log_path = os.path.join(get_writable_dir(), "crash.log")
    crash_file = None
    try:
        if os.path.exists(crash_log_path) and os.path.getsize(crash_log_path) > 1024 * 1024:
            with open(crash_log_path, "rb") as f_in:
                f_in.seek(-200 * 1024, os.SEEK_END)
                tail_bytes = f_in.read()
            with open(crash_log_path, "wb") as f_out:
                f_out.write(tail_bytes)
        crash_file = open(crash_log_path, "a", encoding="utf-8")
        faulthandler.enable(file=crash_file)
    except Exception:
        crash_file = None

    def global_exception_handler(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        with open(crash_log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.datetime.now()}] UNHANDLED EXCEPTION:\n")
            traceback.print_exception(exc_type, exc_value, exc_traceback, file=f)

        try:
            from core.logger import log_sys
            log_sys(f"[CRITICAL] Fatal error: {exc_value}. Check crash.log")
        except Exception:
            pass

        sys.__excepthook__(exc_type, exc_value, exc_traceback)

    sys.excepthook = global_exception_handler
    return crash_log_path, crash_file


def _launch_native_ui(
    app_dir=_ROOT_DIR,
    debug_mode=False,
    wait_for_exit=False,
    extra_ui_args=None,
    show_error_dialog=True,
):
    """
    Launch C# BabilUI frontend. Returns process exit code (0 when running normally or
    single-instance activated), or 1 when binary/runtime is missing or crashes immediately.
    """
    ui_entry = _resolve_babil_ui_entry(app_dir)
    if not ui_entry:
        _show_fatal_error(
            "Native UI binary is missing under tools\\babil_ui\\BabilUI.dll.\n"
            "Please run run.bat (or run.bat --force-update) to restore missing files.",
            show_dialog=show_error_dialog and not debug_mode,
        )
        return 1

    dotnet_root = None
    if ui_entry.lower().endswith(".dll"):
        dotnet_exe, dotnet_root = _resolve_dotnet10_runtime(app_dir)
        if not dotnet_exe:
            _show_fatal_error(
                ".NET 10 Windows Desktop Runtime was not found for BabilUI.dll.\n"
                "Please run run.bat so the portable .NET 10 runtime can be installed.",
                show_dialog=show_error_dialog and not debug_mode,
            )
            return 1
        cmd = [dotnet_exe, ui_entry]
    else:
        cmd = [ui_entry]

    if debug_mode:
        cmd.append("--debug")
    if extra_ui_args:
        cmd.extend(extra_ui_args)

    env = os.environ.copy()
    env["BABIL_APP_DIR"] = app_dir
    env["BABIL_PYTHON_EXE"] = _normalize_python_for_backend(sys.executable)
    if dotnet_root:
        env["DOTNET_ROOT"] = dotnet_root
        env["DOTNET_ROOT_X64"] = dotnet_root
    if debug_mode:
        env["BABIL_DEBUG"] = "1"

    popen_kwargs = {
        "cwd": app_dir,
        "env": env,
    }
    if os.name == "nt" and not debug_mode:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        popen_kwargs["startupinfo"] = startupinfo
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
    except Exception as exc:
        _show_fatal_error(
            f"Failed to start BabilUI ({cmd}): {exc}",
            show_dialog=show_error_dialog and not debug_mode,
        )
        return 1

    if debug_mode or wait_for_exit:
        return proc.wait()

    try:
        rc = proc.wait(timeout=0.35)
    except subprocess.TimeoutExpired:
        return 0

    if rc == 0:
        return 0

    _show_fatal_error(
        f"Native BabilUI exited unexpectedly (code {rc}). Check crash.log for details.",
        show_dialog=show_error_dialog,
    )
    return rc


def main(argv=None):
    """Initialize environment and launch C# BabilUI."""
    _ensure_stdio_streams()
    warnings.filterwarnings("ignore")
    os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

    args = list(sys.argv[1:] if argv is None else argv)
    debug_mode = ("--debug" in args) or (os.environ.get("BABIL_DEBUG") == "1")
    smoke_test = "--smoke-test" in args
    wait_for_exit = smoke_test or ("--wait" in args)

    _hide_console_if_needed(debug_mode=debug_mode)
    _install_crash_handler()

    rc = _launch_native_ui(
        app_dir=_ROOT_DIR,
        debug_mode=debug_mode,
        wait_for_exit=wait_for_exit,
        extra_ui_args=["--smoke-test"] if smoke_test else None,
        show_error_dialog=not smoke_test,
    )
    sys.exit(rc)


if __name__ == "__main__":
    main()
