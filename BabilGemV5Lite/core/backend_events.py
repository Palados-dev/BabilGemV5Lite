"""Headless event bus, log batcher, shared-memory frame transport, and state proxies."""

from collections import deque
import mmap
import os
import queue
import sys
import threading
import time

import numpy as np

import config
import state
import theme


def _parse_hex_rgb(hex_str):
    """Parse #RRGGBB or #RGB hex string into an (R, G, B) tuple, or return None."""
    if not hex_str or not isinstance(hex_str, str):
        return None
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None


def pil_to_premultiplied_bgra(img_pil, trans_color="#fe01fe"):
    """Convert a PIL image into premultiplied BGRA32 bytes and return (bytes, width, height)."""
    if img_pil is None:
        return b"", 0, 0

    w, h = img_pil.size
    if w <= 0 or h <= 0:
        return b"", 0, 0

    if img_pil.mode == "RGBA":
        arr = np.asarray(img_pil, dtype=np.uint8)
        alpha = arr[:, :, 3:4]
        rgb_pm = ((arr[:, :, :3].astype(np.uint16) * alpha + 127) // 255).astype(np.uint8)
        bgra = np.empty((h, w, 4), dtype=np.uint8)
        bgra[:, :, 0] = rgb_pm[:, :, 2]
        bgra[:, :, 1] = rgb_pm[:, :, 1]
        bgra[:, :, 2] = rgb_pm[:, :, 0]
        bgra[:, :, 3] = arr[:, :, 3]
        return bgra.tobytes(), int(w), int(h)

    rgb_img = img_pil if img_pil.mode == "RGB" else img_pil.convert("RGB")
    rgb = np.asarray(rgb_img, dtype=np.uint8)
    bgra = np.empty((h, w, 4), dtype=np.uint8)
    bgra[:, :, 0] = rgb[:, :, 2]
    bgra[:, :, 1] = rgb[:, :, 1]
    bgra[:, :, 2] = rgb[:, :, 0]
    bgra[:, :, 3] = 255

    key_rgb = _parse_hex_rgb(trans_color)
    if key_rgb is not None:
        kr, kg, kb = key_rgb
        mask = (rgb[:, :, 0] == kr) & (rgb[:, :, 1] == kg) & (rgb[:, :, 2] == kb)
        bgra[mask] = 0

    return bgra.tobytes(), int(w), int(h)


class EventBus:
    """Thread-safe publish/subscribe bus decoupling core services from the UI layer."""

    def __init__(self):
        self._lock = threading.Lock()
        self._subscribers = []

    def subscribe(self, callback):
        if not callable(callback):
            return
        with self._lock:
            if callback not in self._subscribers:
                self._subscribers.append(callback)

    def unsubscribe(self, callback):
        with self._lock:
            try:
                self._subscribers.remove(callback)
            except ValueError:
                pass

    def emit(self, event_name, data=None):
        with self._lock:
            subs = list(self._subscribers)
        payload = data if data is not None else {}
        for cb in subs:
            try:
                cb(event_name, payload)
            except Exception as exc:
                try:
                    sys.stderr.write(f"[EventBus] Subscriber error on '{event_name}': {exc}\n")
                except Exception:
                    pass


class LogBatcher:
    """Coalesces log entries across channels and flushes batches every 50ms."""

    MAX_BATCH = 50
    FLUSH_INTERVAL_SEC = 0.05

    def __init__(self, event_bus):
        self._bus = event_bus
        self._lock = threading.Lock()
        self._buffers = {
            "sys": deque(),
            "ocr": deque(),
            "trans": deque(),
        }
        self._last_ocr_count = getattr(state, "ocr_counter", 0)
        self._last_trans_count = getattr(state, "trans_counter", 0)
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="BabilLogBatcher", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        self._wake_event.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=0.5)
        self.flush()

    def push(self, channel, entry_dict):
        if channel not in self._buffers:
            return
        with self._lock:
            self._buffers[channel].append(dict(entry_dict))
        self._wake_event.set()

    def _run(self):
        while not self._stop_event.is_set():
            self._wake_event.wait(timeout=self.FLUSH_INTERVAL_SEC)
            self._wake_event.clear()
            if self._stop_event.is_set():
                break
            if self._stop_event.wait(timeout=self.FLUSH_INTERVAL_SEC):
                break
            self.flush()

    def flush(self):
        while True:
            batches = []
            ocr_count_emit = None
            trans_count_emit = None

            with self._lock:
                for ch, buf in self._buffers.items():
                    if not buf:
                        continue
                    items = []
                    while buf and len(items) < self.MAX_BATCH:
                        items.append(buf.popleft())
                    if items:
                        batches.append((ch, items))
                        if ch == "ocr":
                            cnt = items[-1].get("count")
                            if isinstance(cnt, int) and cnt != self._last_ocr_count:
                                self._last_ocr_count = cnt
                                ocr_count_emit = cnt
                        elif ch == "trans":
                            cnt = items[-1].get("count")
                            if isinstance(cnt, int) and cnt != self._last_trans_count:
                                self._last_trans_count = cnt
                                trans_count_emit = cnt

            if not batches:
                break

            for ch, items in batches:
                self._bus.emit("log.batch", {"channel": ch, "entries": items})
            if ocr_count_emit is not None:
                self._bus.emit("ocr.count", {"count": ocr_count_emit})
            if trans_count_emit is not None:
                self._bus.emit("trans.count", {"count": trans_count_emit})


class InpaintMmapTransport:
    """Double-buffered named shared memory transport for premultiplied BGRA32 inpaint frames."""

    INITIAL_SLOT_CAPACITY = 16 * 1024 * 1024
    GROWTH_ALIGN_BYTES = 4 * 1024 * 1024

    def __init__(self, event_bus):
        self._bus = event_bus
        self._lock = threading.Lock()
        self._slots = [None, None]
        self._capacities = [0, 0]
        self._gens = [0, 0]
        self._names = ["", ""]
        self._active_slot = 0
        self._seq = 0
        self._pid = os.getpid()

    def _ensure_slot(self, slot, needed_bytes):
        cur_mm = self._slots[slot]
        cur_cap = self._capacities[slot]
        if cur_mm is not None and needed_bytes <= cur_cap:
            return cur_mm, self._names[slot]

        if cur_mm is not None:
            try:
                cur_mm.close()
            except Exception:
                pass
            self._slots[slot] = None

        target_cap = max(self.INITIAL_SLOT_CAPACITY, needed_bytes)
        rem = target_cap % self.GROWTH_ALIGN_BYTES
        if rem:
            target_cap += self.GROWTH_ALIGN_BYTES - rem

        self._gens[slot] += 1
        shm_name = f"Local\\BabilInpaintBuf_{self._pid}_{slot}_{self._gens[slot]}"
        mm = mmap.mmap(-1, target_cap, tagname=shm_name)
        self._slots[slot] = mm
        self._capacities[slot] = target_cap
        self._names[slot] = shm_name
        return mm, shm_name

    def present(self, img_pil, x, y, w, h, trans_color="#fe01fe", auto_hide_s=None):
        raw, img_w, img_h = pil_to_premultiplied_bgra(img_pil, trans_color=trans_color)
        if not raw or img_w <= 0 or img_h <= 0:
            return False

        byte_len = len(raw)
        with self._lock:
            slot = self._active_slot
            self._active_slot = 1 - self._active_slot
            mm, shm_name = self._ensure_slot(slot, byte_len)
            mm.seek(0)
            mm.write(raw)
            self._seq += 1
            seq = self._seq

        self._bus.emit("inpaint.present", {
            "shm_name": shm_name,
            "slot": slot,
            "seq": seq,
            "x": int(x),
            "y": int(y),
            "w": int(img_w),
            "h": int(img_h),
            "display_w": int(w) if w else int(img_w),
            "display_h": int(h) if h else int(img_h),
            "stride": int(img_w * 4),
            "byte_len": int(byte_len),
            "auto_hide_s": float(auto_hide_s) if auto_hide_s is not None else None,
        })
        return True

    def hide(self):
        self._bus.emit("inpaint.hide", {})

    def close(self):
        with self._lock:
            for idx in (0, 1):
                mm = self._slots[idx]
                if mm is not None:
                    try:
                        mm.close()
                    except Exception:
                        pass
                    self._slots[idx] = None
                self._capacities[idx] = 0
                self._names[idx] = ""


class HeadlessAppProxy:
    """Replaces BabilApp on state.app_instance when running under the C# frontend."""

    TELEMETRY_COALESCE_SEC = 0.1

    def __init__(self, event_bus, enable_keybindings=True):
        self._bus = event_bus
        self._enable_keybindings = bool(enable_keybindings)
        self._hwnd_cache = 0
        self._telemetry_lock = threading.Lock()
        self._last_telemetry_ts = 0.0
        self._pending_timer = None

    def build_telemetry_payload(self):
        chrome_status = {"s1_ready": False, "s1_starting": False, "s2_ready": False, "s2_starting": False, "google_ready": False, "google_starting": False}
        try:
            import core.translation as trans_mod
            if hasattr(trans_mod, "get_browser_service_status"):
                chrome_status = trans_mod.get_browser_service_status()
        except Exception:
            pass

        magpie_scaling = False
        try:
            import core.anime4k_service as a4k
            magpie_scaling = bool(a4k.is_magpie_scaling())
        except Exception:
            pass

        ocr_loaded = False
        try:
            import core.ocr_engine as ocr_eng
            ocr_loaded = getattr(ocr_eng, "_ocr_instance", None) is not None
        except Exception:
            pass

        return {
            "vram_status": getattr(state, "local_vram_status", "unloaded"),
            "loaded_model": getattr(state, "local_loaded_model_name", ""),
            "ocr_count": int(getattr(state, "ocr_counter", 0)),
            "trans_count": int(getattr(state, "trans_counter", 0)),
            "chrome_status": chrome_status,
            "input_locked": bool(getattr(state, "input_locked", False)),
            "region_lock": bool(getattr(state, "region_lock", True)),
            "current_profile_id": str(getattr(state, "current_profile_id", "1")),
            "translation_engine": getattr(state, "translation_engine", "google_api"),
            "inpaint_engine": getattr(state, "inpaint_engine", "manga_aot"),
            "use_cv2_inpaint": bool(getattr(state, "use_cv2_inpaint", True)),
            "live_subtitle_mode": bool(getattr(state, "live_subtitle_mode", False)),
            "live_inpaint_mode": bool(getattr(state, "live_inpaint_mode", False)),
            "live_sub_tsuki_mode": bool(getattr(state, "live_sub_tsuki_mode", False)),
            "word_learning_enabled": bool(getattr(state, "word_learning_enabled", False)),
            "lunahook_connected": bool(getattr(state, "lunahook_connected", False)),
            "lunahook_selected_process": getattr(state, "lunahook_selected_process", ""),
            "lunahook_selected_pid": int(getattr(state, "lunahook_selected_pid", 0) or 0),
            "lunahook_target_arch": getattr(state, "lunahook_target_arch", "x64"),
            "magpie_scaling": magpie_scaling,
            "aot_loaded": getattr(state, "manga_aot", None) is not None,
            "lama_loaded": getattr(state, "lama_inpaint", None) is not None,
            "ocr_loaded": ocr_loaded,
        }

    def emit_telemetry(self, force=False):
        with self._telemetry_lock:
            now = time.monotonic()
            elapsed = now - self._last_telemetry_ts
            if not force and elapsed < self.TELEMETRY_COALESCE_SEC:
                if self._pending_timer is None:
                    delay = max(0.02, self.TELEMETRY_COALESCE_SEC - elapsed)
                    t = threading.Timer(delay, self._flush_pending_telemetry)
                    t.daemon = True
                    self._pending_timer = t
                    t.start()
                return
            if self._pending_timer is not None:
                self._pending_timer.cancel()
                self._pending_timer = None
            self._last_telemetry_ts = now

        self._bus.emit("status.telemetry", self.build_telemetry_payload())

    def _flush_pending_telemetry(self):
        with self._telemetry_lock:
            self._pending_timer = None
        self.emit_telemetry(force=True)

    def refresh_dashboard(self):
        self.emit_telemetry(force=False)

    def _update_vram_status_ui(self):
        self.emit_telemetry(force=True)

    def update_status(self):
        self._bus.emit("config.synced", config.build_config_dict())
        self.emit_telemetry(force=True)

    def refresh_ocr_engine_ui(self):
        self._bus.emit("config.synced", config.build_config_dict())
        self.emit_telemetry(force=False)

    def sync_box_overlay_ui(self):
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and hasattr(box_svc, "get_current_config"):
            self._bus.emit("box_overlay.config", box_svc.get_current_config())
        self._bus.emit("config.synced", config.build_config_dict())

    def populate_keybinds(self):
        self._bus.emit("keybinds.updated", {
            "global_binds": dict(getattr(state, "global_binds", {})),
            "profiles": getattr(state, "profiles", {}),
            "current_profile_id": getattr(state, "current_profile_id", "1"),
        })

    def apply_keybindings(self):
        if not self._enable_keybindings:
            self.populate_keybinds()
            return
        import core.actions_service as actions_svc
        actions_svc.apply_configured_keybindings(self)

    def refresh_anime4k_hotkey_labels(self):
        self._bus.emit("keybinds.updated", {
            "global_binds": dict(getattr(state, "global_binds", {})),
            "current_profile_id": getattr(state, "current_profile_id", "1"),
        })

    def notify_inpaint_font_size(self, size_px):
        self._bus.emit("inpaint.font_size_changed", {"font_size": int(size_px)})

    def trigger_engine(self):
        import core.actions_service as actions_svc
        actions_svc.toggle_translation_engine()

    def trigger_auto(self):
        import core.actions_service as actions_svc
        actions_svc.toggle_auto_mode()

    def trigger_input_lock(self):
        import core.actions_service as actions_svc
        actions_svc.toggle_input_lock()

    def launch_anime4k_scale(self):
        import core.actions_service as actions_svc
        actions_svc.toggle_anime4k_scale()

    def dispose(self):
        with self._telemetry_lock:
            if self._pending_timer is not None:
                self._pending_timer.cancel()
                self._pending_timer = None


class HeadlessInpaintOverlayProxy:
    """Replaces PySide6 Output overlay on state.out_instance, routing PIL frames via mmap."""

    def __init__(self, event_bus, transport):
        self._bus = event_bus
        self._transport = transport
        self._hwnd_cache = 0

    def _resolve_geometry(self, img_pil, force_box=False, custom_geom=None):
        if isinstance(custom_geom, (list, tuple)) and len(custom_geom) == 4:
            return int(custom_geom[0]), int(custom_geom[1]), int(custom_geom[2]), int(custom_geom[3])

        if force_box or not getattr(state, "use_cv2_inpaint", True):
            geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
            if isinstance(geom, (list, tuple)) and len(geom) == 4:
                return int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3])

        prof = getattr(state, "profiles", {}).get(getattr(state, "current_profile_id", "1"), {})
        reg = prof.get("region")
        if isinstance(reg, (list, tuple)) and len(reg) == 4:
            x1, y1, x2, y2 = int(reg[0]), int(reg[1]), int(reg[2]), int(reg[3])
            return x1, y1, max(1, x2 - x1), max(1, y2 - y1)

        w, h = img_pil.size if img_pil is not None else (1, 1)
        return 0, 0, int(w), int(h)

    def show(self, img_pil, force_box=False, trans_color="#fe01fe", custom_geom=None):
        if img_pil is None:
            return
        x, y, w, h = self._resolve_geometry(img_pil, force_box=force_box, custom_geom=custom_geom)
        auto_hide_s = None
        if (
            getattr(state, "auto_hide_enabled", False)
            and not getattr(state, "live_subtitle_mode", False)
            and not getattr(state, "live_inpaint_mode", False)
        ):
            auto_hide_s = max(0.2, float(getattr(state, "auto_hide_delay", 1.5)))
        self._transport.present(
            img_pil,
            x,
            y,
            w,
            h,
            trans_color=trans_color,
            auto_hide_s=auto_hide_s,
        )

    def show_img(self, img_pil, force_box=False, trans_color="#fe01fe", custom_geom=None):
        self.show(img_pil, force_box=force_box, trans_color=trans_color, custom_geom=custom_geom)

    def hide(self):
        self._transport.hide()

    def hide_overlay(self):
        self._transport.hide()

    def show_placeholder(self):
        self._bus.emit("box_overlay.preview", {"visible": True})

    def enable_edit_mode(self):
        self._bus.emit("overlay.flags_changed", {
            "region_lock": bool(getattr(state, "region_lock", True)),
            "live_subtitle_mode": bool(getattr(state, "live_subtitle_mode", False)),
        })

    def auto_lock(self):
        self._bus.emit("overlay.flags_changed", {
            "region_lock": bool(getattr(state, "region_lock", True)),
            "live_subtitle_mode": bool(getattr(state, "live_subtitle_mode", False)),
        })

    def update_window_flags(self):
        self._bus.emit("overlay.flags_changed", {
            "region_lock": bool(getattr(state, "region_lock", True)),
            "live_subtitle_mode": bool(getattr(state, "live_subtitle_mode", False)),
        })


class HeadlessToastOverlayProxy:
    """Replaces OverlayNotification on state.overlay_instance."""

    def __init__(self, event_bus):
        self._bus = event_bus
        self._hwnd_cache = 0

    def show_message(self, message, duration_s=None):
        dur = duration_s if duration_s is not None else float(getattr(state, "notification_overlay_delay", 1.5))
        self._bus.emit("toast.show", {
            "message": str(message or ""),
            "duration_s": max(0.2, float(dur)),
        })


class HeadlessBoxOverlayProxy:
    """Direct IPC replacement for BoxOverlayService inside the unified C# host."""

    def __init__(self, event_bus, app_proxy=None):
        self._bus = event_bus
        self._app_proxy = app_proxy
        self._timer_lock = threading.Lock()
        self._auto_hide_timer = None
        self._last_shown_text = ""
        self._last_config = {}
        self.hwnds = []
        self.bar_hwnd = 0
        self.surface_hwnd = 0
        self.wda_verified = False

    def is_running(self):
        return True

    def start(self, timeout=8.0, start_visible=False):
        self.sync_theme()
        self.sync_config(visible=start_visible)
        self.sync_backlog()
        return True

    def stop(self):
        self._cancel_auto_hide_timer()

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
        font_family = getattr(state, "box_overlay_font_family", None) or getattr(state, "text_font_family", "Segoe UI")
        if font_family == "Default":
            font_family = "Segoe UI"

        payload = {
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

    def get_hwnds(self):
        main_hwnds = [int(h) for h in (self.bar_hwnd, self.surface_hwnd) if h]
        return main_hwnds if main_hwnds else list(self.hwnds)

    def get_current_config(self):
        if self._last_config:
            return dict(self._last_config)
        return self._build_config_payload()

    def get_last_shown_text(self):
        return self._last_shown_text

    def sync_theme(self):
        colors = theme.get_colors()
        self._bus.emit("box_overlay.theme", {
            "branch": getattr(state, "theme_branch", "dark"),
            "preset": getattr(state, "theme_preset", "default_dark"),
            "colors": colors,
        })
        return True

    def sync_theme_from_state(self):
        return self.sync_theme()

    def sync_config(self, visible=None):
        payload = self._build_config_payload(visible=visible)
        self._last_config = dict(payload)
        self._bus.emit("box_overlay.config", payload)
        return True

    def sync_backlog(self):
        history = list(getattr(state, "trans_history", []) or [])
        entries = []
        for idx, item in enumerate(history[-50:], start=1):
            if isinstance(item, dict):
                entries.append({
                    "id": int(item.get("id", idx)),
                    "timestamp": str(item.get("time", item.get("timestamp", ""))),
                    "text": str(item.get("text", "")),
                })
        self._bus.emit("box_overlay.backlog", {"entries": entries})
        return True

    def show_text(self, text, source_text="", entry_id=0, timestamp="", _is_preview=False):
        self._cancel_auto_hide_timer()
        clean_text = str(text or "")
        self._last_shown_text = clean_text
        if not timestamp:
            timestamp = time.strftime("%H:%M:%S")
        self._bus.emit("box_overlay.show_text", {
            "text": clean_text,
            "source_text": str(source_text or ""),
            "id": int(entry_id),
            "timestamp": str(timestamp),
        })
        if (
            clean_text.strip()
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
        return True

    def show_preview(self, text=""):
        self.sync_theme()
        self.sync_config(visible=True)
        sample = text or (
            "BabilBoxOverlay önizleme: Fareyi şeritten çekince gizlenir, üzerine gelince açılır (ğ, ü, ş, ı, İ, ö, ç)."
            if getattr(state, "app_language", "tr") == "tr"
            else "BabilBoxOverlay preview: Move cursor away to collapse, hover back to expand."
        )
        return self.show_text(sample, entry_id=0, _is_preview=True)

    def reset_geometry(self):
        state.box_overlay_geom = [560, 760, 800, 160]
        try:
            config.save_config()
        except Exception:
            pass
        return self.sync_config()

    def hide(self):
        self._cancel_auto_hide_timer()
        self._bus.emit("box_overlay.hide", {})
        return True

    def set_lock(self, locked):
        state.box_overlay_locked = bool(locked)
        if isinstance(self._last_config, dict):
            self._last_config["locked"] = bool(locked)
        self._bus.emit("box_overlay.lock", {"locked": bool(locked)})
        return True

    def set_mode(self, mode):
        state.box_overlay_mode = str(mode)
        if isinstance(self._last_config, dict):
            self._last_config["mode"] = str(mode)
        self._bus.emit("box_overlay.mode", {"mode": str(mode)})
        return True

    def set_bar_visibility(self, bar_visibility):
        state.box_overlay_bar_visibility = str(bar_visibility)
        if isinstance(self._last_config, dict):
            self._last_config["bar_visibility"] = str(bar_visibility)
        self._bus.emit("box_overlay.bar_visibility", {"bar_visibility": str(bar_visibility)})
        return True

    def register_hwnds(self, hwnds, bar_hwnd=0, surface_hwnd=0, wda_verified=False):
        clean = [int(h) for h in (hwnds or []) if h]
        self.hwnds = clean
        self.bar_hwnd = int(bar_hwnd or 0)
        self.surface_hwnd = int(surface_hwnd or 0)
        self.wda_verified = bool(wda_verified)
        state.box_overlay_hwnds = list(clean)


class HeadlessUiQueueConsumer:
    """Drains state.ui_queue via blocking wait with zero idle CPU polling."""

    _STOP_SENTINEL = object()

    def __init__(self, target_queue=None):
        self._queue = target_queue if target_queue is not None else state.ui_queue
        self._running = False
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, name="BabilUiQueueConsumer", daemon=True)
        self._thread.start()

    def stop(self, timeout=1.0):
        self._running = False
        try:
            self._queue.put(self._STOP_SENTINEL)
        except Exception:
            pass
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=timeout)

    def _run(self):
        while self._running:
            try:
                fn = self._queue.get()
            except Exception:
                break
            if fn is self._STOP_SENTINEL:
                break
            if callable(fn):
                try:
                    fn()
                except Exception as exc:
                    try:
                        sys.stderr.write(f"[UiQueueConsumer] Task error: {exc}\n")
                    except Exception:
                        pass
