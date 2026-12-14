"""Subprocess NDJSON IPC manager for the C# WPF BoxTranslate overlay."""

import json
import os
import shutil
import subprocess
import threading
import time

import config
import state
import theme
from core.logger import log_sys


def _get_base_dir():
    """Return the BabilGemV5Lite application root directory."""
    return getattr(state, "ROOT_DIR", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )


def _resolve_overlay_exe():
    """Return BabilBoxOverlay.dll path if present, otherwise BabilBoxOverlay.exe."""
    box_dir = os.path.join(_get_base_dir(), "tools", "box_overlay")
    dll_path = os.path.join(box_dir, "BabilBoxOverlay.dll")
    exe_path = os.path.join(box_dir, "BabilBoxOverlay.exe")
    return dll_path if os.path.isfile(dll_path) or not os.path.isfile(exe_path) else exe_path


def _has_dotnet10_desktop(dotnet_root):
    """Return True when dotnet_root contains a 10.x Microsoft.WindowsDesktop.App runtime."""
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


def _resolve_dotnet_runtime():
    """Locate portable or system .NET 10 dotnet.exe and its root directory."""
    portable_root = os.path.join(_get_base_dir(), "dotnet")
    portable_exe = os.path.join(portable_root, "dotnet.exe")
    if os.path.isfile(portable_exe) and _has_dotnet10_desktop(portable_root):
        return portable_exe, portable_root

    system_root = os.path.join(
        os.environ.get("ProgramFiles", r"C:\Program Files"), "dotnet"
    )
    system_exe = os.path.join(system_root, "dotnet.exe")
    if os.path.isfile(system_exe) and _has_dotnet10_desktop(system_root):
        return system_exe, system_root

    path_exe = shutil.which("dotnet")
    if path_exe and os.path.isfile(path_exe):
        path_root = os.path.dirname(os.path.abspath(path_exe))
        return path_exe, path_root if _has_dotnet10_desktop(path_root) else None

    return None, None


def _build_overlay_env(dotnet_root=None):
    """Return subprocess environment with DOTNET_ROOT configured when resolved."""
    env = os.environ.copy()
    if dotnet_root:
        env["DOTNET_ROOT"] = dotnet_root
        env["DOTNET_ROOT_X64"] = dotnet_root
    return env


class BoxOverlayService:
    """Manages the out-of-process C# BabilBoxOverlay.exe lifecycle and NDJSON IPC."""

    def __init__(self, exe_path=None, app_instance=None):
        self.exe_path = exe_path or _resolve_overlay_exe()
        self._app_instance = app_instance
        self._proc = None
        self._reader_thread = None
        self._write_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._timer_lock = threading.Lock()
        self._auto_hide_timer = None
        self._ready_event = threading.Event()
        self._ready_payload = None
        self._stopping = False
        self._last_shown_text = ""
        self._last_config = {}
        self.hwnds = []
        self.bar_hwnd = 0
        self.surface_hwnd = 0
        self.wda_verified = False

    def is_running(self):
        return self._proc is not None and self._proc.poll() is None

    def get_hwnds(self):
        """Return active visible overlay HWNDs (bar + surface) with full registration fallback."""
        main_hwnds = [int(h) for h in (self.bar_hwnd, self.surface_hwnd) if h]
        return main_hwnds if main_hwnds else list(self.hwnds)

    def get_current_config(self):
        """Return the latest overlay configuration dictionary synced with the C# host."""
        if self._last_config:
            return dict(self._last_config)
        return self._build_config_payload()

    def get_last_shown_text(self):
        """Return the most recent text dispatched to or selected on the overlay."""
        return self._last_shown_text

    def start(self, timeout=8.0, start_visible=False):
        """Start BabilBoxOverlay.exe --ipc and wait for the ready handshake."""
        with self._lifecycle_lock:
            if self.is_running() and self._ready_event.is_set():
                return True

            if not os.path.isfile(self.exe_path):
                log_sys(f"[WARN] [BoxOverlay] Overlay binary not found: {self.exe_path}")
                return False

            dotnet_exe, dotnet_root = _resolve_dotnet_runtime()
            if self.exe_path.lower().endswith(".dll"):
                if not dotnet_exe:
                    log_sys(
                        "[ERROR] [BoxOverlay] .NET 10 runtime (dotnet.exe) not found for BabilBoxOverlay.dll; run run.bat."
                    )
                    return False
                launch_cmd = [dotnet_exe, self.exe_path, "--ipc"]
            else:
                launch_cmd = [self.exe_path, "--ipc"]

            self._stopping = False
            self._ready_event.clear()
            self._ready_payload = None

            startupinfo = None
            creationflags = 0
            if os.name == "nt":
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0

            try:
                self._proc = subprocess.Popen(
                    launch_cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    startupinfo=startupinfo,
                    creationflags=creationflags,
                    env=_build_overlay_env(dotnet_root),
                )
            except Exception as exc:
                log_sys(f"[ERROR] [BoxOverlay] Failed to launch overlay: {exc}")
                self._proc = None
                return False

            self._reader_thread = threading.Thread(
                target=self._read_loop, name="BoxOverlayIpcReader", daemon=True
            )
            self._reader_thread.start()

            if not self._ready_event.wait(timeout=timeout):
                log_sys("[ERROR] [BoxOverlay] Timed out waiting for ready handshake.")
                self.stop()
                return False

            self.sync_theme()
            self.sync_config(visible=start_visible)
            self.sync_backlog()
            state.box_overlay_instance = self
            return True

    def stop(self):
        """Gracefully shut down the C# overlay process and unregister its HWNDs."""
        self._cancel_auto_hide_timer()
        with self._lifecycle_lock:
            self._stopping = True
            proc = self._proc
            if proc is not None:
                try:
                    if proc.poll() is None:
                        self._send_raw({"type": "shutdown"})
                        try:
                            if proc.stdin:
                                proc.stdin.close()
                        except Exception:
                            pass
                        proc.wait(timeout=1.5)
                except Exception:
                    try:
                        proc.terminate()
                        proc.wait(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                finally:
                    for pipe in (proc.stdin, proc.stdout, proc.stderr):
                        if pipe is not None:
                            try:
                                pipe.close()
                            except Exception:
                                pass
                    self._proc = None

            self._unregister_hwnds()
            self._ready_event.clear()
            if getattr(state, "box_overlay_instance", None) is self:
                state.box_overlay_instance = None

    def _send_raw(self, payload):
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        try:
            line = json.dumps(payload, ensure_ascii=False) + "\n"
            with self._write_lock:
                proc.stdin.write(line)
                proc.stdin.flush()
            return True
        except Exception:
            return False

    def _ensure_started(self):
        if self.is_running():
            return True
        return self.start()

    def _cancel_auto_hide_timer(self):
        with self._timer_lock:
            timer = self._auto_hide_timer
            self._auto_hide_timer = None
            if timer is not None:
                try:
                    timer.cancel()
                except Exception:
                    pass

    def _build_config_payload(self, visible=None):
        geom = getattr(state, "box_overlay_geom", [560, 760, 800, 160])
        if not isinstance(geom, (list, tuple)) or len(geom) != 4:
            geom = [560, 760, 800, 160]
        font_family = getattr(state, "box_overlay_font_family", None) or getattr(
            state, "text_font_family", "Segoe UI"
        )
        if font_family == "Default":
            font_family = "Segoe UI"

        payload = {
            "type": "set_config",
            "mode": str(getattr(state, "box_overlay_mode", "bar_bottom")),
            "locked": bool(getattr(state, "box_overlay_locked", False)),
            "bg_opacity": float(getattr(state, "box_overlay_bg_opacity", 0.78)),
            "text_opacity": float(getattr(state, "box_overlay_text_opacity", 1.0)),
            "font_family": str(font_family),
            "font_size": int(getattr(state, "box_overlay_font_size", 22)),
            "font_bold": bool(getattr(state, "box_overlay_font_bold", getattr(state, "text_font_bold", False))),
            "font_stroke": bool(getattr(state, "box_overlay_font_stroke", True)),
            "bar_visibility": str(getattr(state, "box_overlay_bar_visibility", "peek_line")),
            "bar_hide_delay_ms": int(getattr(state, "box_overlay_bar_hide_delay_ms", 350)),
            "text_align": str(getattr(state, "box_overlay_text_align", "center")),
            "text_color": str(getattr(state, "box_overlay_text_color", "") or ""),
            "stroke_color": str(getattr(state, "box_overlay_stroke_color", "") or ""),
            "dynamic_expand": bool(getattr(state, "box_overlay_dynamic_expand", True)),
            "language": str(getattr(state, "app_language", "tr") or "tr"),
            "geometry": {
                "x": int(geom[0]),
                "y": int(geom[1]),
                "width": int(geom[2]),
                "height": int(geom[3]),
            },
        }
        if visible is not None:
            payload["visible"] = bool(visible)
        return payload

    def sync_theme(self):
        """Push the active 16-token theme palette from theme.py to the C# overlay."""
        try:
            colors = theme.get_colors()
            branch = getattr(state, "theme_branch", "dark")
            preset = getattr(state, "theme_preset", "oled_dark")
            return self._send_raw(
                {
                    "type": "set_theme",
                    "branch": branch,
                    "preset": preset,
                    "colors": colors,
                }
            )
        except Exception:
            return False

    def sync_theme_from_state(self):
        """Alias for sync_theme expected by external callers and E2E harnesses."""
        return self.sync_theme()

    def sync_config(self, visible=None):
        """Push persisted BoxOverlay settings to the C# overlay."""
        payload = self._build_config_payload(visible=visible)
        self._last_config = dict(payload)
        if not self.is_running():
            return False
        return self._send_raw(payload)

    def sync_backlog(self):
        """Push recent translation history entries to the C# overlay."""
        history = list(getattr(state, "trans_history", []) or [])
        entries = []
        for idx, item in enumerate(history[-50:], start=1):
            if isinstance(item, dict):
                entries.append(
                    {
                        "id": int(item.get("id", idx)),
                        "timestamp": str(item.get("time", item.get("timestamp", ""))),
                        "text": str(item.get("text", "")),
                    }
                )
        return self._send_raw({"type": "push_backlog", "entries": entries})

    def show_text(self, text, source_text="", entry_id=0, timestamp="", _is_preview=False):
        """Display translated text on the C# overlay."""
        self._cancel_auto_hide_timer()
        if not self._ensure_started():
            return False
        clean_text = str(text or "")
        self._last_shown_text = clean_text
        if not timestamp:
            timestamp = time.strftime("%H:%M:%S")
        ok = self._send_raw(
            {
                "type": "show_text",
                "text": clean_text,
                "source_text": str(source_text or ""),
                "id": int(entry_id),
                "timestamp": str(timestamp),
            }
        )
        if (
            ok
            and clean_text.strip()
            and not _is_preview
            and getattr(state, "auto_hide_enabled", False)
            and not (getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False))
        ):
            delay_s = max(0.2, float(getattr(state, "auto_hide_delay", 1.5)))
            with self._timer_lock:
                timer = threading.Timer(delay_s, self.hide)
                timer.daemon = True
                self._auto_hide_timer = timer
                timer.start()
        return ok

    def show_preview(self, text=""):
        """Reveal the overlay with a sample preview line for interactive placement and styling."""
        if not self._ensure_started():
            return False
        self.sync_theme()
        self.sync_config(visible=True)
        sample = text or (
            "BabilBoxOverlay önizleme: Fareyi şeritten çekince gizlenir, üzerine gelince açılır (ğ, ü, ş, ı, İ, ö, ç)."
            if getattr(state, "app_language", "tr") == "tr"
            else "BabilBoxOverlay preview: Move cursor away to collapse, hover back to expand."
        )
        return self.show_text(sample, entry_id=0, _is_preview=True)

    def reset_geometry(self):
        """Reset overlay position and size to factory defaults."""
        state.box_overlay_geom = [560, 760, 800, 160]
        try:
            config.save_config()
        except Exception:
            pass
        if self.is_running():
            return self.sync_config()
        return True

    def hide(self):
        """Hide the C# overlay windows."""
        self._cancel_auto_hide_timer()
        if not self.is_running():
            return False
        return self._send_raw({"type": "hide"})

    def set_lock(self, locked):
        """Set the overlay lock state independently of OCR region_lock."""
        state.box_overlay_locked = bool(locked)
        if isinstance(self._last_config, dict):
            self._last_config["locked"] = bool(locked)
        if not self.is_running():
            return False
        return self._send_raw({"type": "set_lock", "locked": bool(locked)})

    def set_mode(self, mode):
        """Switch between bar_top, bar_bottom, and box modes."""
        state.box_overlay_mode = str(mode)
        if isinstance(self._last_config, dict):
            self._last_config["mode"] = str(mode)
        if not self.is_running():
            return False
        return self._send_raw({"type": "set_mode", "mode": str(mode)})

    def set_bar_visibility(self, bar_visibility):
        """Switch control strip visibility between always, peek_line, and auto_hide."""
        state.box_overlay_bar_visibility = str(bar_visibility)
        if isinstance(self._last_config, dict):
            self._last_config["bar_visibility"] = str(bar_visibility)
        if not self.is_running():
            return False
        return self._send_raw({"type": "set_bar_visibility", "bar_visibility": str(bar_visibility)})

    def _register_hwnds(self, hwnds):
        clean = [int(h) for h in (hwnds or []) if h]
        self.hwnds = clean
        state.box_overlay_hwnds = list(clean)
        cached = list(getattr(state, "cached_overlay_hwnds", []) or [])
        for h in clean:
            if h not in cached:
                cached.append(h)
        state.cached_overlay_hwnds = cached

    def _unregister_hwnds(self):
        old = set(self.hwnds)
        self.hwnds = []
        state.box_overlay_hwnds = []
        if old:
            cached = list(getattr(state, "cached_overlay_hwnds", []) or [])
            state.cached_overlay_hwnds = [h for h in cached if h not in old]

    def _read_loop(self):
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                self._handle_event(msg)
        except Exception:
            pass

    def _handle_event(self, msg):
        ev_type = msg.get("type")
        if ev_type == "ready":
            self._ready_payload = msg
            self.bar_hwnd = int(msg.get("bar_hwnd", 0) or 0)
            self.surface_hwnd = int(msg.get("surface_hwnd", 0) or 0)
            self.wda_verified = bool(msg.get("wda_verified", False))
            self._register_hwnds(msg.get("hwnds", []))
            self._ready_event.set()
        elif ev_type == "state_changed":
            if "mode" in msg:
                state.box_overlay_mode = str(msg["mode"])
            if "locked" in msg:
                state.box_overlay_locked = bool(msg["locked"])
            if "bg_opacity" in msg:
                state.box_overlay_bg_opacity = float(msg["bg_opacity"])
            if "text_opacity" in msg:
                state.box_overlay_text_opacity = float(msg["text_opacity"])
            if "font_family" in msg:
                state.box_overlay_font_family = str(msg["font_family"])
            if "font_size" in msg:
                state.box_overlay_font_size = int(msg["font_size"])
            if "font_bold" in msg and msg["font_bold"] is not None:
                state.box_overlay_font_bold = bool(msg["font_bold"])
            if "font_stroke" in msg and msg["font_stroke"] is not None:
                state.box_overlay_font_stroke = bool(msg["font_stroke"])
            if "bar_visibility" in msg and msg["bar_visibility"] is not None:
                state.box_overlay_bar_visibility = str(msg["bar_visibility"])
            if "text_align" in msg and msg["text_align"] is not None:
                state.box_overlay_text_align = str(msg["text_align"])
            if "text_color" in msg and msg["text_color"] is not None:
                state.box_overlay_text_color = str(msg["text_color"])
            if "stroke_color" in msg and msg["stroke_color"] is not None:
                state.box_overlay_stroke_color = str(msg["stroke_color"])
            if "dynamic_expand" in msg and msg["dynamic_expand"] is not None:
                state.box_overlay_dynamic_expand = bool(msg["dynamic_expand"])
            self._last_config = self._build_config_payload()
            try:
                config.save_config()
            except Exception:
                pass
            app_inst = self._app_instance or getattr(state, "app_instance", None)
            if app_inst is not None and hasattr(app_inst, "sync_box_overlay_ui"):
                try:
                    state.ui_queue.put(app_inst.sync_box_overlay_ui)
                except Exception:
                    pass
        elif ev_type == "geometry_changed":
            try:
                geom = [
                    int(msg.get("x", 560)),
                    int(msg.get("y", 760)),
                    int(msg.get("width", 800)),
                    int(msg.get("height", 160)),
                ]
                state.box_overlay_geom = geom
                if isinstance(self._last_config, dict):
                    self._last_config["geometry"] = {
                        "x": geom[0],
                        "y": geom[1],
                        "width": geom[2],
                        "height": geom[3],
                    }
                config.save_config()
            except Exception:
                pass
        elif ev_type == "backlog_selected":
            sel_text = str(msg.get("text", "") or "")
            if sel_text:
                self._last_shown_text = sel_text
                state.last_turkish_translation = sel_text
        elif ev_type == "error":
            log_sys(f"[WARN] [BoxOverlay] {msg.get('code', 'ERR')}: {msg.get('message', '')}")


def get_box_overlay_service():
    """Return the singleton BoxOverlayService stored on state."""
    inst = getattr(state, "box_overlay_instance", None)
    if inst is None:
        inst = BoxOverlayService()
        state.box_overlay_instance = inst
    return inst
