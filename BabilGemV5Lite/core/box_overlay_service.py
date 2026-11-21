"""Subprocess NDJSON IPC manager for the C# WPF BoxTranslate overlay."""

import json
import os
import subprocess
import threading
import time

import config
import state
import theme
from ui.logger import log_sys


def _resolve_overlay_exe():
    """Return the absolute path to BabilBoxOverlay.exe."""
    base_dir = getattr(state, "ROOT_DIR", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base_dir, "tools", "box_overlay", "BabilBoxOverlay.exe")


class BoxOverlayService:
    """Manages the out-of-process C# BabilBoxOverlay.exe lifecycle and NDJSON IPC."""

    def __init__(self, exe_path=None):
        self.exe_path = exe_path or _resolve_overlay_exe()
        self._proc = None
        self._reader_thread = None
        self._write_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._ready_event = threading.Event()
        self._ready_payload = None
        self._stopping = False
        self.hwnds = []
        self.bar_hwnd = 0
        self.surface_hwnd = 0
        self.wda_verified = False

    def is_running(self):
        return self._proc is not None and self._proc.poll() is None

    def start(self, timeout=8.0):
        """Start BabilBoxOverlay.exe --ipc and wait for the ready handshake."""
        with self._lifecycle_lock:
            if self.is_running() and self._ready_event.is_set():
                return True

            if not os.path.isfile(self.exe_path):
                log_sys(f"[WARN] [BoxOverlay] Executable not found: {self.exe_path}")
                return False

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
                    [self.exe_path, "--ipc"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    startupinfo=startupinfo,
                    creationflags=creationflags,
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
            self.sync_config()
            self.sync_backlog()
            return True

    def stop(self):
        """Gracefully shut down the C# overlay process and unregister its HWNDs."""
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
                    self._proc = None

            self._unregister_hwnds()
            self._ready_event.clear()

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

    def sync_config(self):
        """Push persisted BoxOverlay settings to the C# overlay."""
        geom = getattr(state, "box_overlay_geom", [560, 760, 800, 160])
        if not isinstance(geom, (list, tuple)) or len(geom) != 4:
            geom = [560, 760, 800, 160]
        font_family = getattr(state, "box_overlay_font_family", None) or getattr(
            state, "text_font_family", "Segoe UI"
        )
        if font_family == "Default":
            font_family = "Segoe UI"
        return self._send_raw(
            {
                "type": "set_config",
                "mode": getattr(state, "box_overlay_mode", "bar_top"),
                "locked": bool(getattr(state, "box_overlay_locked", False)),
                "bg_opacity": float(getattr(state, "box_overlay_bg_opacity", 0.78)),
                "text_opacity": float(getattr(state, "box_overlay_text_opacity", 1.0)),
                "font_family": str(font_family),
                "font_size": int(getattr(state, "box_overlay_font_size", 22)),
                "font_bold": bool(getattr(state, "text_font_bold", False)),
                "geometry": {
                    "x": int(geom[0]),
                    "y": int(geom[1]),
                    "width": int(geom[2]),
                    "height": int(geom[3]),
                },
            }
        )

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

    def show_text(self, text, source_text="", entry_id=0, timestamp=""):
        """Display translated text on the C# overlay."""
        if not self._ensure_started():
            return False
        if not timestamp:
            timestamp = time.strftime("%H:%M:%S")
        return self._send_raw(
            {
                "type": "show_text",
                "text": str(text or ""),
                "source_text": str(source_text or ""),
                "id": int(entry_id),
                "timestamp": str(timestamp),
            }
        )

    def hide(self):
        """Hide the C# overlay windows."""
        if not self.is_running():
            return False
        return self._send_raw({"type": "hide"})

    def set_lock(self, locked):
        """Set the overlay lock state independently of OCR region_lock."""
        state.box_overlay_locked = bool(locked)
        if not self.is_running():
            return False
        return self._send_raw({"type": "set_lock", "locked": bool(locked)})

    def set_mode(self, mode):
        """Switch between bar_top, bar_bottom, and box modes."""
        state.box_overlay_mode = str(mode)
        if not self.is_running():
            return False
        return self._send_raw({"type": "set_mode", "mode": str(mode)})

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
            try:
                config.save_config()
            except Exception:
                pass
        elif ev_type == "geometry_changed":
            try:
                state.box_overlay_geom = [
                    int(msg.get("x", 560)),
                    int(msg.get("y", 760)),
                    int(msg.get("width", 800)),
                    int(msg.get("height", 160)),
                ]
                config.save_config()
            except Exception:
                pass
        elif ev_type == "error":
            log_sys(f"[WARN] [BoxOverlay] {msg.get('code', 'ERR')}: {msg.get('message', '')}")


def get_box_overlay_service():
    """Return the singleton BoxOverlayService stored on state."""
    inst = getattr(state, "box_overlay_instance", None)
    if inst is None:
        inst = BoxOverlayService()
        state.box_overlay_instance = inst
    return inst
