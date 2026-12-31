"""Headless NDJSON IPC backend server decoupling Babil AI/OCR/Hook engines from UI."""

import argparse
import datetime
import faulthandler
import json
import os
import sys
import threading
import time
import traceback

# Ensure BabilGemV5Lite root directory is importable regardless of working directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_THIS_DIR)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import config
from core import actions_service
from core.backend_events import (
    EventBus,
    HeadlessAppProxy,
    HeadlessBoxOverlayProxy,
    HeadlessInpaintOverlayProxy,
    HeadlessToastOverlayProxy,
    HeadlessUiQueueConsumer,
    InpaintMmapTransport,
    LogBatcher,
)
from core.logger import clear_log_sink, log_sys, set_log_sink
import state
import theme


def _disable_opencv_opencl():
    """Disable OpenCV OpenCL globally to avoid ICD conflicts with DirectML/Vulkan."""
    try:
        import cv2
        cv2.ocl.setUseOpenCL(False)
    except Exception:
        pass


def _json_default(obj):
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


class BackendServer:
    """Bidirectional UTF-8 NDJSON IPC server hosting all Babil backend engines."""

    _ASYNC_COMMANDS = {
        "ocr.translate_now",
        "translation.toggle_service",
        "translation.quick_translate",
        "translation.clear_chrome_cache",
        "models.scan",
        "models.delete",
        "models.load_active",
        "quickmt.scan",
        "quickmt.delete",
        "vram.purge_all",
        "vram.unload_local_llm",
        "vram.toggle_local_llm",
        "lunahook.install",
        "lunahook.list_processes",
        "lunahook.launch_and_attach",
        "lunahook.attach",
        "lunahook.detach",
        "lunahook.trigger_stage2",
        "upscale.list_windows",
        "upscale.configure",
        "upscale.toggle_scale",
        "upscale.toggle_borderless",
        "screenshot.take",
        "fonts.catalog",
        "fonts.download_google",
        "fonts.delete_google",
        "fonts.model_download",
    }

    def __init__(
        self,
        input_stream=None,
        output_stream=None,
        start_workers=True,
        prewarm_models=True,
        enable_qt_offscreen=True,
    ):
        self._in = input_stream if input_stream is not None else sys.stdin
        self._out = output_stream if output_stream is not None else sys.stdout
        self._start_workers = bool(start_workers)
        self._prewarm_models = bool(prewarm_models)
        self._enable_qt_offscreen = bool(enable_qt_offscreen)

        self._write_lock = threading.Lock()
        self._shutdown_lock = threading.Lock()
        self._download_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._booted = False
        self._shutdown_done = False

        self.bus = EventBus()
        self.log_batcher = LogBatcher(self.bus)
        self.inpaint_transport = InpaintMmapTransport(self.bus)
        self.app_proxy = HeadlessAppProxy(self.bus, enable_keybindings=self._start_workers)
        self.inpaint_proxy = HeadlessInpaintOverlayProxy(self.bus, self.inpaint_transport)
        self.toast_proxy = HeadlessToastOverlayProxy(self.bus)
        self.box_proxy = HeadlessBoxOverlayProxy(self.bus, self.app_proxy)
        self.ui_queue_consumer = HeadlessUiQueueConsumer()

        self._download_tasks = {}
        self._hotkey_capture = None
        self._lunahook_cb_registered = False
        self._pending_worker_threads = set()
        self._worker_lock = threading.Lock()

    def _write_envelope(self, payload):
        line = json.dumps(payload, ensure_ascii=False, default=_json_default)
        with self._write_lock:
            if self._out is None:
                return
            try:
                self._out.write(line)
                self._out.write("\n")
                self._out.flush()
            except (OSError, ValueError):
                pass

    def emit(self, event_name, data=None):
        self.bus.emit(event_name, data if data is not None else {})

    def _on_bus_event(self, event_name, data):
        self._write_envelope({
            "kind": "evt",
            "event": event_name,
            "data": data if data is not None else {},
        })

    def _send_response(self, req_id, ok, data=None, error=None):
        if req_id is None:
            return
        self._write_envelope({
            "kind": "res",
            "id": req_id,
            "ok": bool(ok),
            "data": data if ok else None,
            "error": error if not ok else None,
        })

    def boot(self):
        """Initialize configuration, proxies, workers, and emit backend.ready."""
        if self._booted:
            return

        state.shutdown_event.clear()
        state.target_word_block_paused = False
        _disable_opencv_opencl()

        self.bus.subscribe(self._on_bus_event)
        set_log_sink(self.log_batcher.push)
        self.log_batcher.start()

        self.emit("boot.progress", {"stage": "loading_config", "percent": 15, "detail": "Configuration"})
        config.load_config()

        self.emit("boot.progress", {"stage": "loading_core", "percent": 45, "detail": "Core Services"})
        state.app_instance = self.app_proxy
        state.out_instance = self.inpaint_proxy
        state.live_inpaint_instance = None
        state.luna_out_instance = None
        state.overlay_instance = self.toast_proxy
        state.box_overlay_instance = self.box_proxy
        state.chrome_path_requester = lambda: self.emit("ui.request_chrome_path", {})
        state.region_selector_requester = lambda purpose="profile", target_id="": self.emit(
            "ui.request_region",
            {"purpose": str(purpose), "target_id": str(target_id)},
        )
        self.ui_queue_consumer.start()

        from core import font_classify_service
        font_classify_service.set_event_emitter(self._on_font_service_event)

        if self._start_workers:
            self.emit("boot.progress", {"stage": "starting_workers", "percent": 75, "detail": "Hotkeys & Pipeline"})
            import core.input_sim as input_sim
            import core.ocr_engine as ocr_engine

            input_sim.install_managed_keyboard_hook_tracker()
            self._register_lunahook_callbacks()
            threading.Thread(target=input_sim.mouse_listener, name="BabilMouseListener", daemon=True).start()
            threading.Thread(target=input_sim.typing_tracker_loop, name="BabilTypingTracker", daemon=True).start()
            threading.Thread(target=ocr_engine.background_worker_loop, name="BabilOcrWorker", daemon=True).start()
            actions_service.apply_configured_keybindings(self.app_proxy)

        if self._prewarm_models:
            self.emit("boot.progress", {"stage": "loading_models", "percent": 90, "detail": "Prewarming Engines"})
            threading.Thread(target=self._prewarm_async, name="BabilPrewarm", daemon=True).start()

        snapshot = self._build_ready_snapshot()
        self._booted = True
        self.emit("boot.progress", {"stage": "ready", "percent": 100, "detail": "Ready"})
        self.emit("backend.ready", snapshot)

    def _prewarm_async(self):
        try:
            inpaint_active = bool(getattr(state, "use_cv2_inpaint", True)) and not (
                getattr(state, "lunahook_mode", False) and getattr(state, "lunahook_render_mode", "box") == "box"
            )
            if inpaint_active and getattr(state, "inpaint_engine", "") == "manga_aot":
                import core.manga_aot_utils as manga_aot_utils
                manga_aot_utils.load_manga_aot()
            elif inpaint_active and getattr(state, "inpaint_engine", "") == "lama":
                import core.lama_utils as lama_utils
                lama_utils.load_lama()
        except Exception as exc:
            log_sys(f"[WARN] [Prewarm] Inpaint prewarm failed: {exc}")

        if getattr(state, "auto_load_local_model", False) and (
            getattr(state, "translation_engine", "").startswith("local_")
            or getattr(state, "translation_engine", "") == "local_llm"
        ):
            try:
                from core.local_llm_engine import get_local_engine
                m_name = getattr(state, "local_active_model", "")
                get_local_engine().load_model(m_name)
                self.app_proxy.emit_telemetry(force=True)
            except Exception as exc:
                log_sys(f"[WARN] [Prewarm] Auto-load local model failed: {exc}")

        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie()
        except Exception:
            pass

        try:
            import core.translation as trans_mod
            if getattr(state, "auto_start_chrome", False) and trans_mod.is_chrome_needed():
                def _delayed_chrome():
                    time.sleep(1.2)
                    if not self._stop_event.is_set() and getattr(state, "auto_start_chrome", False) and trans_mod.is_chrome_needed():
                        trans_mod.start_google()
                        self.app_proxy.emit_telemetry(force=True)
                threading.Thread(target=_delayed_chrome, name="BabilDelayedChrome", daemon=True).start()
        except Exception:
            pass

        self.app_proxy.emit_telemetry(force=True)

    def _register_lunahook_callbacks(self):
        if self._lunahook_cb_registered:
            return
        try:
            from core.lunahook_service import LunaHookService
            ls = LunaHookService.get_instance()

            def _on_thread(t_entry):
                safe = {
                    "handle": str(t_entry.get("handle", "")),
                    "name": str(t_entry.get("name", "Hook")),
                    "code": str(t_entry.get("code", "")),
                    "count": int(t_entry.get("count", 0)),
                    "last_text": str(t_entry.get("last_text", "")),
                }
                self.emit("lunahook.thread", safe)

            def _on_text(t_info, orig, stage1, stage2=None, is_manual_s2=False, timing_info=None):
                t_meta = None
                if isinstance(t_info, dict):
                    t_meta = {
                        "handle": str(t_info.get("handle", "")),
                        "name": str(t_info.get("name", "")),
                        "code": str(t_info.get("code", "")),
                    }
                self.emit("lunahook.dialogue", {
                    "ts": datetime.datetime.now().strftime("%H:%M:%S"),
                    "thread": t_meta,
                    "raw": str(orig or ""),
                    "s1": str(stage1 or ""),
                    "s2": str(stage2) if stage2 is not None else None,
                    "is_manual_s2": bool(is_manual_s2),
                    "timing": timing_info if isinstance(timing_info, dict) else {},
                })
                self.app_proxy.emit_telemetry(force=False)

            def _on_status(connected, msg=""):
                self.emit("lunahook.status", {
                    "connected": bool(connected),
                    "message": str(msg or ""),
                    "pid": int(getattr(state, "lunahook_selected_pid", 0) or 0),
                    "process": str(getattr(state, "lunahook_selected_process", "") or ""),
                    "arch": str(getattr(state, "lunahook_target_arch", "x64") or "x64"),
                })
                self.app_proxy.emit_telemetry(force=True)

            ls.register_thread_callback(_on_thread)
            ls.register_text_callback(_on_text)
            ls.register_status_callback(_on_status)
            self._lunahook_cb_registered = True
        except Exception as exc:
            log_sys(f"[WARN] [LunaHook] Callback registration error: {exc}")

    def _build_ready_snapshot(self):
        from core.model_manager import SUPPORTED_MODELS

        version_info = {}
        ver_path = os.path.join(_ROOT_DIR, "version.json")
        if os.path.isfile(ver_path):
            try:
                with open(ver_path, "r", encoding="utf-8") as vf:
                    version_info = json.load(vf)
            except Exception:
                version_info = {}

        upscale_catalog = {}
        try:
            import core.anime4k_service as a4k
            upscale_catalog = {
                "families": list(a4k.get_upscale_families()),
                "profiles": list(a4k.get_upscale_profiles()),
                "engine_modes": list(a4k.get_upscale_engine_modes(True)),
                "models": a4k.UPSCALE_MODEL_CATALOG,
            }
        except Exception:
            pass

        lunahook_installed = False
        try:
            from core.lunahook_service import is_lunahook_installed
            lunahook_installed = bool(is_lunahook_installed())
        except Exception:
            pass

        quickmt_catalog = {}
        quickmt_installed = []
        try:
            from core.quickmt_engine import get_quickmt_catalog_payload, scan_quickmt_models
            quickmt_catalog = get_quickmt_catalog_payload()
            quickmt_installed = scan_quickmt_models()
        except Exception:
            pass

        return {
            "pid": os.getpid(),
            "config": config.build_config_dict(),
            "telemetry": self.app_proxy.build_telemetry_payload(),
            "supported_models": SUPPORTED_MODELS,
            "quickmt_catalog": quickmt_catalog,
            "quickmt_installed": quickmt_installed,
            "theme_presets": theme.THEME_PRESETS,
            "theme_tokens": list(theme.TOKEN_KEYS),
            "upscale_catalog": upscale_catalog,
            "lunahook_installed": lunahook_installed,
            "version": version_info,
        }

    def run(self):
        """Read and dispatch NDJSON lines from input stream until shutdown or EOF."""
        self.boot()
        while not self._stop_event.is_set():
            try:
                raw = self._in.readline()
            except (OSError, ValueError):
                break
            if not raw:
                break
            if not self.process_line(raw):
                break
        self.shutdown()

    def process_line(self, raw_line):
        """Parse and dispatch one NDJSON line. Returns False when shutdown is requested."""
        line = str(raw_line or "").strip().lstrip("\ufeff")
        if not line:
            return True

        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            self.emit("backend.error", {"code": "INVALID_JSON", "message": str(exc)})
            return True

        if not isinstance(msg, dict):
            self.emit("backend.error", {"code": "INVALID_ENVELOPE", "message": "Envelope must be a JSON object."})
            return True

        req_id = msg.get("id")
        cmd = str(msg.get("cmd") or msg.get("type") or "").strip()
        params = msg.get("params")
        if params is None:
            params = {}
        if not cmd:
            self._send_response(req_id, False, error={"code": "MISSING_CMD", "message": "Missing 'cmd' field."})
            return True
        if not isinstance(params, dict):
            self._send_response(req_id, False, error={"code": "INVALID_PARAMS", "message": "'params' must be an object."})
            return True

        if cmd == "system.shutdown":
            self.shutdown(save=bool(params.get("save", True)))
            self._send_response(req_id, True, data={"shutdown": True})
            self._stop_event.set()
            return False

        if cmd in self._ASYNC_COMMANDS:
            def _run_async():
                try:
                    data = self._dispatch_command(cmd, params)
                    self._send_response(req_id, True, data=data)
                except Exception as exc:
                    self._send_response(req_id, False, error={"code": "CMD_ERROR", "message": str(exc)})
                finally:
                    with self._worker_lock:
                        self._pending_worker_threads.discard(threading.current_thread())

            t = threading.Thread(target=_run_async, name=f"BabilCmd-{cmd}", daemon=True)
            with self._worker_lock:
                self._pending_worker_threads.add(t)
            t.start()
            return True

        try:
            data = self._dispatch_command(cmd, params)
            self._send_response(req_id, True, data=data)
        except Exception as exc:
            self._send_response(req_id, False, error={"code": "CMD_ERROR", "message": str(exc)})
        return True

    def _dispatch_command(self, cmd, params):
        handler = {
            "ping": self._cmd_ping,
            "config.get_snapshot": self._cmd_config_get_snapshot,
            "config.patch": self._cmd_config_patch,
            "config.reset_theme": self._cmd_config_reset_theme,
            "overlay.register_hwnds": self._cmd_overlay_register_hwnds,
            "box_overlay.state_changed": self._cmd_box_overlay_state_changed,
            "box_overlay.geometry_changed": self._cmd_box_overlay_geometry_changed,
            "box_overlay.backlog_selected": self._cmd_box_overlay_backlog_selected,
            "box_overlay.preview": self._cmd_box_overlay_preview,
            "box_overlay.reset_geometry": self._cmd_box_overlay_reset_geometry,
            "vram.purge_all": self._cmd_vram_purge_all,
            "vram.unload_local_llm": self._cmd_vram_unload_local_llm,
            "vram.toggle_local_llm": self._cmd_vram_toggle_local_llm,
            "profile.switch": self._cmd_profile_switch,
            "profile.create": self._cmd_profile_create,
            "profile.rename": self._cmd_profile_rename,
            "profile.delete": self._cmd_profile_delete,
            "profile.set_region": self._cmd_profile_set_region,
            "keybind.apply": self._cmd_keybind_apply,
            "keybind.start_capture": self._cmd_keybind_start_capture,
            "keybind.cancel_capture": self._cmd_keybind_cancel_capture,
            "input.toggle_lock": self._cmd_input_toggle_lock,
            "input.set_target_word_pause": self._cmd_input_set_target_word_pause,
            "ocr.translate_now": self._cmd_ocr_translate_now,
            "ocr.hide_overlay": self._cmd_ocr_hide_overlay,
            "ocr.toggle_tier": self._cmd_ocr_toggle_tier,
            "ocr.redraw_live": self._cmd_ocr_redraw_live,
            "translation.toggle_service": self._cmd_translation_toggle_service,
            "translation.quick_translate": self._cmd_translation_quick_translate,
            "translation.clear_chrome_cache": self._cmd_translation_clear_chrome_cache,
            "translation.set_chrome_path": self._cmd_translation_set_chrome_path,
            "models.scan": self._cmd_models_scan,
            "models.download_start": self._cmd_models_download_start,
            "models.download_cancel": self._cmd_models_download_cancel,
            "models.delete": self._cmd_models_delete,
            "models.remove_custom": self._cmd_models_remove_custom,
            "models.load_active": self._cmd_models_load_active,
            "quickmt.catalog": self._cmd_quickmt_catalog,
            "quickmt.scan": self._cmd_quickmt_scan,
            "quickmt.download_start": self._cmd_quickmt_download_start,
            "quickmt.download_cancel": self._cmd_quickmt_download_cancel,
            "quickmt.delete": self._cmd_quickmt_delete,
            "lunahook.install": self._cmd_lunahook_install,
            "lunahook.list_processes": self._cmd_lunahook_list_processes,
            "lunahook.launch_and_attach": self._cmd_lunahook_launch_and_attach,
            "lunahook.attach": self._cmd_lunahook_attach,
            "lunahook.detach": self._cmd_lunahook_detach,
            "lunahook.select_stream": self._cmd_lunahook_select_stream,
            "lunahook.insert_hook": self._cmd_lunahook_insert_hook,
            "lunahook.remove_saved_hook": self._cmd_lunahook_remove_saved_hook,
            "lunahook.trigger_stage2": self._cmd_lunahook_trigger_stage2,
            "lunahook.resolve_shortcut": self._cmd_lunahook_resolve_shortcut,
            "upscale.list_windows": self._cmd_upscale_list_windows,
            "upscale.configure": self._cmd_upscale_configure,
            "upscale.toggle_scale": self._cmd_upscale_toggle_scale,
            "upscale.toggle_borderless": self._cmd_upscale_toggle_borderless,
            "upscale.get_pipeline_summary": self._cmd_upscale_get_pipeline_summary,
            "screenshot.validate_dir": self._cmd_screenshot_validate_dir,
            "screenshot.take": self._cmd_screenshot_take,
            "logs.clear": self._cmd_logs_clear,
            "history.get": self._cmd_history_get,
            "fonts.list_google_installed": self._cmd_fonts_list_google_installed,
            "fonts.catalog": self._cmd_fonts_catalog,
            "fonts.download_google": self._cmd_fonts_download_google,
            "fonts.delete_google": self._cmd_fonts_delete_google,
            "fonts.auto_arm": self._cmd_fonts_auto_arm,
            "fonts.auto_cancel": self._cmd_fonts_auto_cancel,
            "fonts.model_status": self._cmd_fonts_model_status,
            "fonts.model_download": self._cmd_fonts_model_download,
        }.get(cmd)

        if handler is None:
            raise ValueError(f"Unsupported command '{cmd}'.")
        return handler(params)

    # ------------------------------------------------------------------
    # Command Handlers
    # ------------------------------------------------------------------

    def _cmd_ping(self, params):
        return {"pong": True, "ts": time.time(), "echo": params.get("echo")}

    def _cmd_config_get_snapshot(self, _params):
        return {
            "config": config.build_config_dict(),
            "telemetry": self.app_proxy.build_telemetry_payload(),
        }

    def _cmd_config_patch(self, params):
        patch = params.get("patch") if isinstance(params.get("patch"), dict) else params
        save = bool(params.get("save", True)) if "patch" in params else True
        applied = config.apply_config_patch(patch, save=save)
        if applied:
            self._apply_patch_side_effects(applied)
        return {"applied": applied, "config": config.build_config_dict()}

    def _cmd_config_reset_theme(self, params):
        scope = str(params.get("scope", "branch")).lower()
        if scope == "all":
            state.theme_branch = "dark"
            state.theme_preset = "default_dark"
            state.custom_dark_colors = {}
            state.custom_light_colors = {}
        else:
            branch = str(params.get("branch") or getattr(state, "theme_branch", "dark")).lower()
            if branch == "light":
                state.custom_light_colors = {}
                state.theme_preset = "default_light"
            else:
                state.custom_dark_colors = {}
                state.theme_preset = "default_dark"
        config.save_config()
        self.box_proxy.sync_theme()
        return {"config": config.build_config_dict()}

    def _apply_patch_side_effects(self, applied):
        keys = set(applied.keys())

        engine_keys = {
            "translation_engine",
            "lunahook_stage1_engine",
            "lunahook_stage2_engine",
            "lunahook_dual_translate_enabled",
        }
        local_model_switched = (
            "local_active_model" in keys
            and getattr(state, "translation_engine", "") == "local_llm"
        )
        if (keys & engine_keys) or local_model_switched:
            if "translation_engine" in keys and "lunahook_stage1_engine" not in keys:
                state.lunahook_stage1_engine = state.translation_engine
            elif "lunahook_stage1_engine" in keys and "translation_engine" not in keys:
                state.translation_engine = state.lunahook_stage1_engine
            try:
                import core.ocr_engine as ocr_eng
                ocr_eng.reset_ocr_translation_caches()
            except Exception:
                pass
            try:
                from core.local_llm_engine import unload_local_llm_if_unused, get_local_engine, is_local_engine_code
                import core.translation as trans_mod
                trans_mod.stop_google()
                unload_local_llm_if_unused(notify_ui=True, async_unload=True)
                if trans_mod.is_chrome_needed():
                    threading.Thread(target=trans_mod.start_google, daemon=True).start()

                target_local_eng = None
                eng = getattr(state, "translation_engine", "google_api")
                if is_local_engine_code(eng):
                    target_local_eng = eng
                elif getattr(state, "lunahook_dual_translate_enabled", False):
                    s2_eng = getattr(state, "lunahook_stage2_engine", "")
                    if is_local_engine_code(s2_eng):
                        target_local_eng = s2_eng

                if target_local_eng:
                    m_name = (
                        target_local_eng[len("local_"):]
                        if target_local_eng.startswith("local_")
                        else getattr(state, "local_active_model", "")
                    )
                    if m_name:
                        state.local_active_model = m_name
                        threading.Thread(
                            target=lambda m=m_name: get_local_engine().load_model(m),
                            daemon=True,
                        ).start()
            except Exception:
                pass

        if keys & {"source_lang", "target_lang", "lunahook_stage1_src", "lunahook_stage1_tgt"}:
            if "source_lang" in keys and "lunahook_stage1_src" not in keys:
                state.lunahook_stage1_src = state.source_lang
            elif "lunahook_stage1_src" in keys and "source_lang" not in keys:
                state.source_lang = state.lunahook_stage1_src
            if "target_lang" in keys and "lunahook_stage1_tgt" not in keys:
                state.lunahook_stage1_tgt = state.target_lang
                state.lunahook_stage2_src = state.target_lang
            elif "lunahook_stage1_tgt" in keys and "target_lang" not in keys:
                state.target_lang = state.lunahook_stage1_tgt
            try:
                import core.translation as trans_mod
                trans_mod.sync_google_js_languages()
            except Exception:
                pass

        if "ocr_model_tier" in keys:
            try:
                import core.ocr_engine as ocr_eng
                ocr_eng._release_rapidocr_instance()
            except Exception:
                pass

        if keys & {"use_cv2_inpaint", "inpaint_engine", "lunahook_render_mode"}:
            use_inpaint = bool(getattr(state, "use_cv2_inpaint", True))
            eng = getattr(state, "inpaint_engine", "manga_aot")
            if not use_inpaint or eng == "cv2":
                def _unload_inp():
                    try:
                        import core.ocr_engine as ocr_eng
                        ocr_eng.unload_inpaint_models_only()
                    except Exception:
                        pass
                threading.Thread(target=_unload_inp, daemon=True).start()
            elif eng == "manga_aot":
                def _load_aot():
                    try:
                        import core.lama_utils as lama_utils
                        import core.manga_aot_utils as manga_aot_utils
                        lama_utils.unload_lama()
                        manga_aot_utils.load_manga_aot()
                        self.app_proxy.emit_telemetry(force=True)
                    except Exception:
                        pass
                threading.Thread(target=_load_aot, daemon=True).start()
            elif eng == "lama":
                def _load_lama():
                    try:
                        import core.manga_aot_utils as manga_aot_utils
                        import core.lama_utils as lama_utils
                        manga_aot_utils.unload_manga_aot()
                        lama_utils.load_lama()
                        self.app_proxy.emit_telemetry(force=True)
                    except Exception:
                        pass
                threading.Thread(target=_load_lama, daemon=True).start()

        if "live_sub_tsuki_mode" in keys:
            state.tsuki_buffer = []
            state.tsuki_n = ""
            state.tsuki_tr = ""

        if keys & {"live_subtitle_mode", "live_inpaint_mode"}:
            if not getattr(state, "live_subtitle_mode", False) and not getattr(state, "live_inpaint_mode", False):
                try:
                    import core.ocr_engine as ocr_eng
                    ocr_eng.reset_ocr_translation_caches()
                except Exception:
                    pass
                self.inpaint_proxy.hide()
                self.box_proxy.hide()

        if keys & {"theme_branch", "theme_preset", "custom_dark_colors", "custom_light_colors", "saved_custom_themes"}:
            self.box_proxy.sync_theme()

        if keys & {
            "app_language", "box_overlay_enabled", "box_overlay_mode", "box_overlay_geom",
            "box_overlay_locked", "box_overlay_bg_opacity", "box_overlay_text_opacity",
            "box_overlay_font_family", "box_overlay_font_size", "box_overlay_bar_visibility",
            "box_overlay_bar_hide_delay_ms", "box_overlay_font_bold", "box_overlay_font_stroke",
            "box_overlay_text_align", "box_overlay_text_color", "box_overlay_stroke_color",
            "box_overlay_dynamic_expand", "text_font_family", "text_font_bold",
        }:
            self.box_proxy.sync_config()

        if keys & {
            "live_sub_tsuki_mode", "trans_stroke_width", "trans_font_stroke",
            "trans_stroke_color", "trans_text_color", "text_font_family", "text_font_bold",
        } and getattr(state, "live_subtitle_mode", False):
            try:
                import core.ocr_engine as ocr_eng
                ocr_eng.trigger_live_sub_redraw()
            except Exception:
                pass

        if "chrome_daemon_mode" in keys:
            try:
                import core.translation as trans_mod
                trans_mod.set_chrome_daemon_mode(bool(state.chrome_daemon_mode))
            except Exception:
                pass

        if "lunahook_flush_delay" in keys:
            try:
                from core.lunahook_service import LunaHookService
                LunaHookService.get_instance().apply_settings(state.lunahook_flush_delay)
            except Exception:
                pass

        if any(k.startswith("upscale_") or k.startswith("anime4k_") for k in keys):
            threading.Thread(target=self._safe_configure_magpie, daemon=True).start()

        if keys & {"global_binds", "profiles"}:
            self.app_proxy.apply_keybindings()

        self.app_proxy.emit_telemetry(force=False)

    def _safe_configure_magpie(self):
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie()
        except Exception:
            pass

    def _cmd_overlay_register_hwnds(self, params):
        hwnds = [int(h) for h in (params.get("hwnds") or []) if h]
        bar_hwnd = int(params.get("bar_hwnd", 0) or 0)
        surface_hwnd = int(params.get("surface_hwnd", 0) or 0)
        noti_hwnd = int(params.get("notification_hwnd", 0) or 0)
        main_hwnd = int(params.get("main_window_hwnd", 0) or 0)
        ui_pid = int(params.get("ui_pid", 0) or 0)
        wda_verified = bool(params.get("wda_verified", False))

        self.box_proxy.register_hwnds(
            params.get("box_hwnds") or hwnds,
            bar_hwnd=bar_hwnd,
            surface_hwnd=surface_hwnd,
            wda_verified=wda_verified,
        )
        state.cached_overlay_hwnds = list(hwnds)
        if main_hwnd:
            self.app_proxy._hwnd_cache = main_hwnd
        if ui_pid > 0:
            state.ui_process_pid = ui_pid
        if noti_hwnd:
            state.overlay_noti_hwnd = noti_hwnd
            self.toast_proxy._hwnd_cache = noti_hwnd
        inpaint_hwnd = int(params.get("inpaint_hwnd", 0) or 0)
        if inpaint_hwnd:
            self.inpaint_proxy._hwnd_cache = inpaint_hwnd
        return {"registered": len(hwnds), "main_window_hwnd": main_hwnd, "ui_pid": ui_pid}

    def _cmd_box_overlay_state_changed(self, params):
        patch = {}
        mapping = {
            "mode": "box_overlay_mode",
            "locked": "box_overlay_locked",
            "bg_opacity": "box_overlay_bg_opacity",
            "text_opacity": "box_overlay_text_opacity",
            "font_family": "box_overlay_font_family",
            "font_size": "box_overlay_font_size",
            "font_bold": "box_overlay_font_bold",
            "font_stroke": "box_overlay_font_stroke",
            "bar_visibility": "box_overlay_bar_visibility",
            "bar_hide_delay_ms": "box_overlay_bar_hide_delay_ms",
            "text_align": "box_overlay_text_align",
            "text_color": "box_overlay_text_color",
            "stroke_color": "box_overlay_stroke_color",
            "dynamic_expand": "box_overlay_dynamic_expand",
        }
        for src_k, cfg_k in mapping.items():
            if src_k in params and params[src_k] is not None:
                patch[cfg_k] = params[src_k]
        applied = config.apply_config_patch(patch, save=True)
        self.box_proxy._last_config = self.box_proxy._build_config_payload()
        return {"applied": applied}

    def _cmd_box_overlay_geometry_changed(self, params):
        geom = [
            int(params.get("x", 560)),
            int(params.get("y", 760)),
            int(params.get("width", 800)),
            int(params.get("height", 160)),
        ]
        state.box_overlay_geom = geom
        if isinstance(self.box_proxy._last_config, dict):
            self.box_proxy._last_config["geometry"] = {
                "x": geom[0], "y": geom[1], "width": geom[2], "height": geom[3],
            }
        config.save_config()
        return {"box_overlay_geom": geom}

    def _cmd_box_overlay_backlog_selected(self, params):
        sel_text = str(params.get("text", "") or "")
        if sel_text:
            self.box_proxy._last_shown_text = sel_text
            state.last_turkish_translation = sel_text
        return {"selected": bool(sel_text)}

    def _cmd_box_overlay_preview(self, params):
        visible = params.get("visible", True)
        if visible is False:
            self.box_proxy.hide()
            return {"shown": False}
        text = str(params.get("text", "") or "")
        self.box_proxy.show_preview(text=text)
        return {"shown": True}

    def _cmd_box_overlay_reset_geometry(self, _params):
        self.box_proxy.reset_geometry()
        return {"box_overlay_geom": list(state.box_overlay_geom)}

    def _cmd_vram_purge_all(self, _params):
        actions_service.purge_all_vram()
        self.app_proxy.emit_telemetry(force=True)
        return {"purged": True}

    def _cmd_vram_unload_local_llm(self, _params):
        from core.local_llm_engine import get_local_engine
        get_local_engine().unload_model()
        self.app_proxy.emit_telemetry(force=True)
        return {"vram_status": getattr(state, "local_vram_status", "unloaded")}

    def _cmd_vram_toggle_local_llm(self, params):
        from core.local_llm_engine import get_local_engine
        eng = get_local_engine()
        if eng.is_model_loaded():
            eng.unload_model()
            loaded = False
        else:
            model_name = str(params.get("model_name") or getattr(state, "local_active_model", "") or "")
            loaded = bool(eng.load_model(model_name))
        self.app_proxy.emit_telemetry(force=True)
        return {"loaded": loaded, "vram_status": getattr(state, "local_vram_status", "unloaded")}

    def _cmd_profile_switch(self, params):
        pid = str(params.get("profile_id", ""))
        ok = actions_service.switch_profile_by_id(pid)
        return {"switched": ok, "current_profile_id": state.current_profile_id}

    def _cmd_profile_create(self, params):
        name = str(params.get("name", "")).strip()
        if not name:
            raise ValueError("Profile name cannot be empty.")
        existing_names = {str(p.get("name", "")).strip().lower() for p in state.profiles.values()}
        if name.lower() in existing_names:
            raise ValueError(f"Profile '{name}' already exists.")

        existing_ints = [int(k) for k in state.profiles.keys() if str(k).isdigit()]
        new_id = str(max(existing_ints, default=0) + 1)
        state.profiles[new_id] = {
            "name": name,
            "region": None,
            "binds": {"translate": "", "hide": "", "activate": ""},
            "simulations": [],
        }
        state.current_profile_id = new_id
        config.save_config()
        self.app_proxy.apply_keybindings()
        self.app_proxy.emit_telemetry(force=True)
        return {"profile_id": new_id, "profiles": state.profiles, "current_profile_id": new_id}

    def _cmd_profile_rename(self, params):
        pid = str(params.get("profile_id") or state.current_profile_id)
        new_name = str(params.get("name", "")).strip()
        if pid not in state.profiles:
            raise ValueError(f"Unknown profile '{pid}'.")
        if not new_name:
            raise ValueError("Profile name cannot be empty.")
        for k, p in state.profiles.items():
            if k != pid and str(p.get("name", "")).strip().lower() == new_name.lower():
                raise ValueError(f"Profile '{new_name}' already exists.")
        state.profiles[pid]["name"] = new_name
        config.save_config()
        self.app_proxy.emit_telemetry(force=True)
        return {"profile_id": pid, "profiles": state.profiles}

    def _cmd_profile_delete(self, params):
        pid = str(params.get("profile_id") or state.current_profile_id)
        if len(state.profiles) <= 1:
            raise ValueError("Cannot delete the last remaining profile.")
        if pid not in state.profiles:
            raise ValueError(f"Unknown profile '{pid}'.")
        del state.profiles[pid]
        if state.current_profile_id == pid:
            state.current_profile_id = next(iter(state.profiles.keys()))
        config.save_config()
        self.app_proxy.apply_keybindings()
        self.app_proxy.emit_telemetry(force=True)
        return {"current_profile_id": state.current_profile_id, "profiles": state.profiles}

    def _cmd_profile_set_region(self, params):
        purpose = str(params.get("purpose", "profile")).strip().lower()
        rect = params.get("region")
        if not isinstance(rect, (list, tuple)) or len(rect) != 4:
            raise ValueError("'region' must be a 4-element [x1, y1, x2, y2] list.")
        clean_rect = [int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])]
        if clean_rect[2] <= clean_rect[0] or clean_rect[3] <= clean_rect[1]:
            raise ValueError("Invalid region bounds.")

        if purpose == "lunahook_inpaint":
            state.lunahook_inpaint_region = clean_rect
        else:
            pid = str(params.get("profile_id") or state.current_profile_id)
            if pid not in state.profiles:
                raise ValueError(f"Unknown profile '{pid}'.")
            state.profiles[pid]["region"] = clean_rect

        try:
            import core.ocr_engine as ocr_eng
            ocr_eng.reset_ocr_translation_caches()
        except Exception:
            pass
        config.save_config()
        self.bus.emit("config.synced", config.build_config_dict())
        self.app_proxy.emit_telemetry(force=True)
        return {
            "purpose": purpose,
            "region": clean_rect,
            "profiles": state.profiles,
            "current_profile_id": state.current_profile_id,
            "lunahook_inpaint_region": state.lunahook_inpaint_region,
        }

    def _cmd_keybind_apply(self, _params):
        self.app_proxy.apply_keybindings()
        return {"applied": True}

    def _cmd_keybind_start_capture(self, params):
        token = str(params.get("token", ""))
        if self._hotkey_capture is None:
            self._hotkey_capture = actions_service.HotkeyCaptureSession()

        def _on_done(key, cancelled):
            self.emit("keybind.captured", {"token": token, "key": key, "cancelled": bool(cancelled)})

        started = self._hotkey_capture.start(_on_done)
        return {"started": started, "token": token}

    def _cmd_keybind_cancel_capture(self, _params):
        if self._hotkey_capture is not None:
            self._hotkey_capture.cancel()
        return {"cancelled": True}

    def _cmd_input_toggle_lock(self, _params):
        locked = actions_service.toggle_input_lock()
        return {"input_locked": bool(locked)}

    def _cmd_input_set_target_word_pause(self, params):
        import core.input_sim as input_sim

        paused = input_sim.set_target_word_block_paused(bool(params.get("paused", False)))
        return {
            "paused": paused,
            "target_word_block_keyboard": bool(getattr(state, "target_word_block_keyboard", False)),
        }

    def _cmd_ocr_translate_now(self, _params):
        import core.ocr_engine as ocr_eng
        ocr_eng.translate_now()
        return {"triggered": True}

    def _cmd_ocr_hide_overlay(self, _params):
        actions_service.hide_and_purge_overlays()
        return {"hidden": True}

    def _cmd_ocr_toggle_tier(self, _params):
        import core.ocr_engine as ocr_eng
        ocr_eng.toggle_ocr_engine()
        return {"ocr_model_tier": state.ocr_model_tier}

    def _cmd_ocr_redraw_live(self, _params):
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()
        return {"redrawn": True}

    def _cmd_translation_toggle_service(self, _params):
        import core.translation as trans_mod
        if trans_mod.is_chrome_needed():
            if trans_mod.google_ready or trans_mod.google_starting:
                trans_mod.stop_google(force=True)
                running = False
            else:
                trans_mod.start_google()
                running = True
            self.app_proxy.emit_telemetry(force=True)
            return {"chrome_running": running}
        next_eng = actions_service.toggle_translation_engine()
        return {"translation_engine": next_eng}

    def _cmd_translation_quick_translate(self, params):
        from core.translation import translate_lunahook_step
        text = str(params.get("text", "") or "")
        src = str(params.get("src_lang") or getattr(state, "source_lang", "auto"))
        tgt = str(params.get("tgt_lang") or getattr(state, "target_lang", "tr"))
        eng = str(params.get("engine") or getattr(state, "translation_engine", "google_api"))
        t0 = time.perf_counter()
        result = translate_lunahook_step(text, engine=eng, src_lang=src, target_lang=tgt, stage=1)
        return {"translated": str(result or ""), "elapsed_s": round(time.perf_counter() - t0, 3), "engine": eng}

    def _cmd_translation_clear_chrome_cache(self, params):
        import core.translation as trans_mod
        removed = trans_mod.clear_chrome_shader_caches(stop_running=bool(params.get("stop_running", True)))
        return {"removed": int(removed)}

    def _cmd_translation_set_chrome_path(self, params):
        path = str(params.get("path", "") or "").strip()
        if path and not os.path.isfile(path):
            raise ValueError(f"Chrome executable not found: {path}")
        state.chrome_path = path
        config.save_config()
        if params.get("restart", False) and path:
            import core.translation as trans_mod
            threading.Thread(target=trans_mod.start_google, daemon=True).start()
        return {"chrome_path": state.chrome_path}

    def _cmd_models_scan(self, params):
        from core.model_manager import scan_local_models, SUPPORTED_MODELS
        directory = params.get("directory") or getattr(state, "local_models_dir", "")
        found = scan_local_models(directory=directory)
        return {
            "models": found,
            "supported": SUPPORTED_MODELS,
            "custom_models": list(getattr(state, "custom_local_models", [])),
        }

    def _cmd_models_download_start(self, params):
        from core.model_manager import (
            ModelDownloadTask,
            SUPPORTED_MODELS,
            find_custom_model_url,
            find_model_path,
            is_builtin_model,
            upsert_custom_local_model,
        )
        model_key = str(params.get("model_key", "")).strip()
        if not model_key:
            raise ValueError("Missing 'model_key'.")
        dest_dir = params.get("destination_dir") or getattr(state, "local_models_dir", "")
        custom_url = str(params.get("custom_url") or "").strip() or None
        custom_filename = str(params.get("custom_filename") or "").strip() or None

        is_custom = model_key not in SUPPORTED_MODELS and not is_builtin_model(custom_filename or model_key)
        resolved_url = custom_url
        if is_custom and not resolved_url:
            resolved_url = find_custom_model_url(custom_filename or model_key) or None
        resolved_filename = custom_filename or (
            resolved_url.split("?")[0].split("/")[-1] if is_custom and resolved_url else model_key
        )

        if is_custom and resolved_url and resolved_filename.lower().endswith(".gguf"):
            upsert_custom_local_model(resolved_filename, url=resolved_url)
            config.save_config()
            self.bus.emit("config.synced", config.build_config_dict())

        with self._download_lock:
            existing = self._download_tasks.get(model_key)
            if existing is not None and existing.is_alive():
                return {"started": False, "already_running": True, "model_key": model_key}

            def _on_progress(key, pct, speed_str, size_str):
                self.emit("model.download.progress", {
                    "model_key": key,
                    "percent": float(pct),
                    "speed": speed_str,
                    "size": size_str,
                })

            def _on_status(key, status):
                self.emit("model.download.status", {"model_key": key, "status": status})

            def _on_finished(key, success, message):
                with self._download_lock:
                    self._download_tasks.pop(key, None)
                if success and is_custom and resolved_filename.lower().endswith(".gguf"):
                    actual_size = 0
                    found_p = find_model_path(resolved_filename, directory=dest_dir)
                    if found_p and os.path.isfile(found_p):
                        try:
                            actual_size = os.path.getsize(found_p)
                        except OSError:
                            actual_size = 0
                    upsert_custom_local_model(resolved_filename, url=resolved_url or "", size_bytes=actual_size)
                    config.save_config()
                    self.bus.emit("config.synced", config.build_config_dict())
                self.emit("model.download.finished", {
                    "model_key": key,
                    "success": bool(success),
                    "message": str(message or ""),
                })

            task = ModelDownloadTask(
                model_key=model_key,
                destination_dir=dest_dir,
                custom_url=resolved_url,
                custom_filename=custom_filename or (resolved_filename if is_custom else None),
                on_progress=_on_progress,
                on_status=_on_status,
                on_finished=_on_finished,
            )
            self._download_tasks[model_key] = task
            task.start()

        return {"started": True, "model_key": model_key}

    def _cmd_models_download_cancel(self, params):
        model_key = str(params.get("model_key", "")).strip()
        with self._download_lock:
            task = self._download_tasks.get(model_key)
        if task is None:
            return {"cancelled": False}
        task.stop()
        return {"cancelled": True, "model_key": model_key}

    def _cmd_models_delete(self, params):
        from core.model_manager import delete_model_file
        filename = str(params.get("filename", "")).strip()
        directory = params.get("directory") or getattr(state, "local_models_dir", "")
        ok, msg = delete_model_file(filename, directory=directory)
        self.app_proxy.emit_telemetry(force=True)
        return {"deleted": bool(ok), "message": msg}

    def _cmd_models_remove_custom(self, params):
        from core.model_manager import remove_custom_local_model
        filename = str(params.get("filename", "")).strip()
        if not filename:
            raise ValueError("Missing 'filename'.")
        removed = remove_custom_local_model(filename)
        if removed:
            config.save_config()
            self.bus.emit("config.synced", config.build_config_dict())
        return {
            "removed": bool(removed),
            "custom_models": list(getattr(state, "custom_local_models", [])),
        }

    def _cmd_models_load_active(self, params):
        from core.local_llm_engine import get_local_engine
        model_name = str(params.get("model_name") or getattr(state, "local_active_model", "") or "")
        if model_name:
            state.local_active_model = model_name
        ok = bool(get_local_engine().load_model(model_name))
        self.app_proxy.emit_telemetry(force=True)
        return {"loaded": ok, "vram_status": getattr(state, "local_vram_status", "unloaded")}

    def _cmd_quickmt_catalog(self, params):
        from core.quickmt_engine import get_quickmt_catalog_payload, scan_quickmt_models
        directory = params.get("directory") or getattr(state, "local_models_dir", "")
        return {
            "catalog": get_quickmt_catalog_payload(),
            "installed": scan_quickmt_models(directory=directory),
        }

    def _cmd_quickmt_scan(self, params):
        from core.quickmt_engine import get_quickmt_catalog_payload, scan_quickmt_models
        directory = params.get("directory") or getattr(state, "local_models_dir", "")
        return {
            "models": scan_quickmt_models(directory=directory),
            "catalog": get_quickmt_catalog_payload(),
        }

    def _cmd_quickmt_download_start(self, params):
        from core.quickmt_engine import QuickMtDownloadTask, QUICKMT_CATALOG, extract_quickmt_pair_id
        pair_id = extract_quickmt_pair_id(params.get("pair_id", ""))
        if not pair_id or pair_id not in QUICKMT_CATALOG:
            raise ValueError(f"Unsupported QuickMT pair '{pair_id}'.")
        dest_dir = params.get("destination_dir") or getattr(state, "local_models_dir", "")
        task_key = f"quickmt:{pair_id}"

        with self._download_lock:
            existing = self._download_tasks.get(task_key)
            if existing is not None and existing.is_alive():
                return {"started": False, "already_running": True, "pair_id": pair_id}

            def _on_progress(pid, pct, speed_str, size_str):
                self.emit("quickmt.download.progress", {
                    "pair_id": pid,
                    "percent": float(pct),
                    "speed": speed_str,
                    "size": size_str,
                })

            def _on_status(pid, status):
                self.emit("quickmt.download.status", {"pair_id": pid, "status": status})

            def _on_finished(pid, success, message):
                with self._download_lock:
                    self._download_tasks.pop(task_key, None)
                self.emit("quickmt.download.finished", {
                    "pair_id": pid,
                    "success": bool(success),
                    "message": str(message or ""),
                })

            task = QuickMtDownloadTask(
                pair_id=pair_id,
                destination_dir=dest_dir,
                on_progress=_on_progress,
                on_status=_on_status,
                on_finished=_on_finished,
            )
            self._download_tasks[task_key] = task
            task.start()

        return {"started": True, "pair_id": pair_id}

    def _cmd_quickmt_download_cancel(self, params):
        from core.quickmt_engine import extract_quickmt_pair_id
        pair_id = extract_quickmt_pair_id(params.get("pair_id", ""))
        task_key = f"quickmt:{pair_id}"
        with self._download_lock:
            task = self._download_tasks.get(task_key)
        if task is None:
            return {"cancelled": False}
        task.stop()
        return {"cancelled": True, "pair_id": pair_id}

    def _cmd_quickmt_delete(self, params):
        from core.quickmt_engine import delete_quickmt_model, extract_quickmt_pair_id, scan_quickmt_models
        pair_id = extract_quickmt_pair_id(params.get("pair_id", ""))
        directory = params.get("directory") or getattr(state, "local_models_dir", "")
        ok, msg = delete_quickmt_model(pair_id, directory=directory)
        self.app_proxy.emit_telemetry(force=True)
        return {
            "deleted": bool(ok),
            "message": msg,
            "models": scan_quickmt_models(directory=directory),
        }

    def _cmd_lunahook_install(self, _params):
        from core.lunahook_service import download_and_extract_lunahook, is_lunahook_installed
        ok, msg = download_and_extract_lunahook(
            progress_cb=lambda pct: self.emit("lunahook.install_progress", {"percent": int(pct)})
        )
        return {"installed": bool(ok and is_lunahook_installed()), "message": msg}

    def _cmd_lunahook_list_processes(self, _params):
        from core.lunahook_service import list_game_processes
        return {"processes": list_game_processes()}

    def _cmd_lunahook_launch_and_attach(self, params):
        from core.lunahook_service import LunaHookService, resolve_lnk
        self._register_lunahook_callbacks()
        exe_path = str(params.get("exe_path", "")).strip()
        if exe_path.lower().endswith(".lnk"):
            exe_path = resolve_lnk(exe_path)
        ok, msg = LunaHookService.get_instance().launch_and_attach(exe_path)
        self.app_proxy.emit_telemetry(force=True)
        return {"ok": bool(ok), "message": msg}

    def _cmd_lunahook_attach(self, params):
        from core.lunahook_service import LunaHookService
        self._register_lunahook_callbacks()
        pid = int(params.get("pid", 0))
        pname = params.get("proc_name")
        exe_path = params.get("exe_path")
        ok, msg = LunaHookService.get_instance().attach_process(pid, proc_name=pname, exe_path=exe_path)
        self.app_proxy.emit_telemetry(force=True)
        return {"ok": bool(ok), "message": msg}

    def _cmd_lunahook_detach(self, _params):
        from core.lunahook_service import LunaHookService
        LunaHookService.get_instance().detach_process()
        self.app_proxy.emit_telemetry(force=True)
        return {"detached": True}

    def _cmd_lunahook_select_stream(self, params):
        handle = str(params.get("handle", "all") or "all")
        state.lunahook_active_hook = handle
        state.textractor_active_hook = handle
        return {"active_handle": handle}

    def _cmd_lunahook_insert_hook(self, params):
        from core.lunahook_service import LunaHookService
        code = str(params.get("hook_code", "") or "").strip()
        save = bool(params.get("save", True))
        ok, msg = LunaHookService.get_instance().insert_hook_code(code, save=save)
        return {"ok": bool(ok), "message": msg, "saved_hooks": state.lunahook_saved_hooks}

    def _cmd_lunahook_remove_saved_hook(self, params):
        from core.lunahook_service import LunaHookService
        code = str(params.get("hook_code", "") or "").strip()
        ok = LunaHookService.get_instance().remove_saved_hook(code)
        return {"removed": bool(ok), "saved_hooks": state.lunahook_saved_hooks}

    def _cmd_lunahook_trigger_stage2(self, _params):
        from core.lunahook_service import LunaHookService
        ok, msg = LunaHookService.get_instance().trigger_stage2_translation()
        return {"ok": bool(ok), "message": msg}

    def _cmd_lunahook_resolve_shortcut(self, params):
        from core.lunahook_service import get_pe_architecture, resolve_lnk
        raw_path = str(params.get("path", "") or "").strip()
        resolved = resolve_lnk(raw_path) if raw_path.lower().endswith(".lnk") else raw_path
        arch = get_pe_architecture(resolved) or "x64"
        return {"path": resolved, "arch": arch}

    def _cmd_upscale_list_windows(self, _params):
        from core.pyanime4k_service import get_window_list
        windows = [{"hwnd": int(h), "title": str(t)} for h, t in get_window_list()]
        return {"windows": windows}

    def _cmd_upscale_configure(self, _params):
        import core.anime4k_service as a4k
        a4k.configure_magpie()
        return {"configured": True}

    def _cmd_upscale_toggle_scale(self, params):
        import core.anime4k_service as a4k
        hwnd = params.get("hwnd")
        if hwnd is not None:
            state.anime4k_target_hwnd = int(hwnd) if hwnd else None
        a4k.toggle_magpie_scale(getattr(state, "anime4k_target_hwnd", None))
        self.app_proxy.emit_telemetry(force=True)
        return {"scaling": a4k.is_magpie_scaling()}

    def _cmd_upscale_toggle_borderless(self, params):
        hwnd = params.get("hwnd")
        preferred = int(hwnd) if hwnd else getattr(state, "anime4k_target_hwnd", None)
        status, title = actions_service.trigger_borderless_fullscreen(preferred_hwnd=preferred, from_ui_button=True)
        return {"status": status, "title": title}

    def _cmd_upscale_get_pipeline_summary(self, params):
        import core.anime4k_service as a4k
        profile = params.get("profile", getattr(state, "upscale_profile", "good"))
        engine_mode = params.get("engine_mode", getattr(state, "upscale_engine_mode", "auto"))
        cunny_denoise = bool(params.get("cunny_denoise", getattr(state, "upscale_cunny_denoise", False)))
        anime4k_480p = bool(params.get("anime4k_480p", getattr(state, "upscale_anime4k_480p", False)))
        scaleforce_2x = bool(params.get("scaleforce_2x", getattr(state, "upscale_scaleforce_2x", False)))
        resampler = str(params.get("resampler", getattr(state, "upscale_resampler", "lanczos")))
        cas_enabled = bool(params.get("cas_enabled", getattr(state, "upscale_cas_enabled", False)))
        cas_sharpness = float(params.get("cas_sharpness", getattr(state, "upscale_cas_sharpness", 0.35)))
        model_key = str(params.get("model", getattr(state, "anime4k_model", "cunny2-4x24")))

        preset = a4k.resolve_upscale_preset(profile, engine_mode, cunny_denoise=cunny_denoise, anime4k_480p=anime4k_480p)
        if preset is not None:
            model_key = preset["model"]
            resampler = preset["resampler"]
            cas_enabled = preset["cas_enabled"]
            cas_sharpness = preset["cas_sharpness"]
            scaleforce_2x = preset.get("use_2x_scaleforce", False)

        summary = a4k.get_model_pipeline_summary(
            model_key,
            resampler=resampler,
            cas_enabled=cas_enabled,
            cas_sharpness=cas_sharpness,
            scaleforce_2x=scaleforce_2x,
        )
        entry = a4k.get_model_entry(model_key)
        return {
            "summary": summary,
            "resolved_model": model_key,
            "gpu_tier": entry.get("gpu_tier", "medium"),
            "family": entry.get("family", ""),
        }

    def _cmd_screenshot_validate_dir(self, params):
        from core.screenshot import validate_directory_path
        ok, code, clean = validate_directory_path(str(params.get("path", "") or ""))
        return {"valid": bool(ok), "code": code, "clean_path": clean}

    def _cmd_screenshot_take(self, _params):
        import core.screenshot as ss_mod
        ss_mod.take_dual_screenshot()
        return {"triggered": True}

    def _cmd_logs_clear(self, params):
        channel = str(params.get("channel", "all")).lower()
        if channel in ("ocr", "all"):
            state.ocr_history.clear()
            state.ocr_counter = 0
        if channel in ("trans", "all"):
            state.trans_history.clear()
            state.trans_counter = 0
        self.app_proxy.emit_telemetry(force=True)
        return {"cleared": channel}

    def _on_font_service_event(self, event_name, payload):
        if event_name == "fonts.config_changed":
            self.bus.emit("config.synced", config.build_config_dict())
            return
        self.emit(event_name, payload)

    def _cmd_fonts_list_google_installed(self, _params):
        from core import font_classify_service
        return {"fonts": font_classify_service.list_installed_google_fonts()}

    def _cmd_fonts_catalog(self, params):
        from core import font_classify_service
        force = bool(params.get("force_refresh", False))
        return {"catalog": font_classify_service.get_google_fonts_catalog(force_refresh=force)}

    def _cmd_fonts_download_google(self, params):
        from core import font_classify_service
        family = str(params.get("family", "") or "").strip()
        source = str(params.get("source", "manual") or "manual").strip().lower()
        verify_lang = params.get("verify_lang")
        return font_classify_service.download_google_font(
            family,
            source=source,
            verify_lang=str(verify_lang).strip() if verify_lang else None,
        )

    def _cmd_fonts_delete_google(self, params):
        from core import font_classify_service
        family = str(params.get("family", "") or "").strip()
        return font_classify_service.delete_google_font(family)

    def _cmd_fonts_auto_arm(self, params):
        from core import font_classify_service
        target = str(params.get("target", "inpaint") or "inpaint").strip().lower()
        return font_classify_service.arm_auto_detect(target=target)

    def _cmd_fonts_auto_cancel(self, _params):
        from core import font_classify_service
        return font_classify_service.cancel_auto_detect()

    def _cmd_fonts_model_status(self, _params):
        from core import font_classify_service
        return font_classify_service.get_classifier_model_status()

    def _cmd_fonts_model_download(self, _params):
        from core import font_classify_service
        return font_classify_service.download_classifier_model_with_progress()

    def _cmd_history_get(self, params):
        channel = str(params.get("channel", "trans")).lower()
        limit = max(1, min(2000, int(params.get("limit", 2000))))
        if channel == "ocr":
            items = list(getattr(state, "ocr_history", []))
        elif channel == "lunahook":
            items = list(getattr(state, "lunahook_log_history", []))
        else:
            items = list(getattr(state, "trans_history", []))
        return {"channel": channel, "items": items[-limit:]}

    def shutdown(self, save=True):
        """Deterministically tear down workers, hotkeys, browsers, VRAM, and transports."""
        with self._shutdown_lock:
            if self._shutdown_done:
                return
            self._shutdown_done = True

        self._stop_event.set()
        state.shutdown_event.set()
        state.target_word_block_paused = False
        if "core.ocr_engine" in sys.modules:
            try:
                sys.modules["core.ocr_engine"].wake_background_ocr(0.0)
            except Exception:
                pass

        # Remove Win32 low-level keyboard hooks first so OS input never lags during teardown.
        if self._start_workers or "core.input_sim" in sys.modules:
            try:
                import core.input_sim as input_sim
                input_sim.uninstall_keyboard_hook()
            except Exception:
                pass

        self.app_proxy.dispose()

        if self._hotkey_capture is not None:
            try:
                self._hotkey_capture.cancel()
            except Exception:
                pass

        with self._download_lock:
            for task in list(self._download_tasks.values()):
                try:
                    task.stop()
                except Exception:
                    pass

        if save:
            try:
                config.save_config()
            except Exception:
                pass

        if self._start_workers:
            if "core.translation" in sys.modules:
                try:
                    trans_mod = sys.modules["core.translation"]
                    has_tracked = bool(
                        trans_mod.browser_service_s1.chrome_proc is not None
                        or trans_mod.browser_service_s1.node_proc is not None
                        or trans_mod.browser_service_s2.chrome_proc is not None
                        or trans_mod.browser_service_s2.node_proc is not None
                        or trans_mod.google_ready
                        or trans_mod.google_starting
                    )
                    if has_tracked or getattr(trans_mod, "_browser_launched_in_session", False):
                        trans_mod.stop_google(force=True, skip_maintenance=True)
                    trans_mod._shutdown_completed = True
                except Exception:
                    pass

            if "core.anime4k_service" in sys.modules:
                try:
                    sys.modules["core.anime4k_service"].stop_magpie()
                except Exception:
                    pass
            else:
                try:
                    import ctypes
                    if ctypes.windll.user32.FindWindowW("Magpie_Main", None):
                        import core.anime4k_service as a4k
                        a4k.stop_magpie()
                except Exception:
                    pass

            # Perform non-blocking VRAM cleanup so shutdown never stalls on active DirectML/Vulkan locks.
            if "core.local_llm_engine" in sys.modules:
                try:
                    llm_mod = sys.modules["core.local_llm_engine"]
                    inst = getattr(llm_mod.LocalLLMEngine, "_instance", None)
                    if inst is not None and inst.is_model_loaded():
                        inst.unload_model_fast()
                except Exception:
                    pass

            if "core.quickmt_engine" in sys.modules:
                try:
                    qmt_mod = sys.modules["core.quickmt_engine"]
                    q_inst = getattr(qmt_mod.QuickMtEngine, "_instance", None)
                    if q_inst is not None:
                        q_inst.unload_all_fast()
                except Exception:
                    pass

            if "core.ocr_engine" in sys.modules:
                try:
                    ocr_mod = sys.modules["core.ocr_engine"]
                    has_models = (
                        getattr(ocr_mod, "_ocr_instance", None) is not None
                        or getattr(state, "manga_aot", None) is not None
                        or getattr(state, "lama_inpaint", None) is not None
                    )
                    if has_models:
                        ocr_mod.release_ocr_and_inpaint_vram_fast()
                except Exception:
                    pass

            if "core.pyanime4k_service" in sys.modules:
                try:
                    py4k_mod = sys.modules["core.pyanime4k_service"]
                    cache = getattr(py4k_mod, "_processor_cache", None)
                    cache_lock = getattr(py4k_mod, "_processor_cache_lock", None)
                    if cache and cache_lock is not None and cache_lock.acquire(blocking=False):
                        try:
                            cache.clear()
                        finally:
                            cache_lock.release()
                except Exception:
                    pass

        try:
            self.box_proxy.stop()
        except Exception:
            pass

        clear_log_sink()
        try:
            self.log_batcher.stop()
        except Exception:
            pass
        try:
            self.ui_queue_consumer.stop()
        except Exception:
            pass
        try:
            self.inpaint_transport.close()
        except Exception:
            pass
        self.bus.unsubscribe(self._on_bus_event)


def _setup_crash_logging():
    crash_log_path = os.path.join(config.get_writable_dir(), "crash.log")
    try:
        if os.path.exists(crash_log_path) and os.path.getsize(crash_log_path) > 1024 * 1024:
            with open(crash_log_path, "rb") as f_in:
                f_in.seek(-200 * 1024, os.SEEK_END)
                tail_bytes = f_in.read()
            with open(crash_log_path, "wb") as f_out:
                f_out.write(tail_bytes)
        crash_file = open(crash_log_path, "a", encoding="utf-8")
        faulthandler.enable(file=crash_file, all_threads=True)
    except Exception:
        crash_file = None

    def _excepthook(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        try:
            with open(crash_log_path, "a", encoding="utf-8") as f:
                f.write(f"\n[{datetime.datetime.now()}] BACKEND UNHANDLED EXCEPTION:\n")
                traceback.print_exception(exc_type, exc_value, exc_traceback, file=f)
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_traceback)

    sys.excepthook = _excepthook
    return crash_file


def _isolate_ipc_stdout():
    """Reserve OS fd 1 for UTF-8 NDJSON output and redirect stdout writes to stderr."""
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")

    if sys.stdout is None:
        return open(os.devnull, "w", encoding="utf-8", errors="replace")

    try:
        orig_fd = sys.stdout.fileno()
        ipc_fd = os.dup(orig_fd)
        ipc_out = os.fdopen(ipc_fd, "w", encoding="utf-8", errors="replace", buffering=1)
        try:
            err_fd = sys.stderr.fileno()
            os.dup2(err_fd, orig_fd)
        except Exception:
            pass
        sys.stdout = sys.stderr
        return ipc_out
    except Exception:
        return sys.stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description="BabilGemV5Lite headless backend IPC server")
    parser.add_argument("--no-workers", action="store_true", help="Skip background hotkey and OCR worker startup")
    parser.add_argument("--no-prewarm", action="store_true", help="Skip background model/Magpie/Chrome prewarm")
    parser.add_argument("--no-qt", action="store_true", help="Skip offscreen QGuiApplication initialization")
    args = parser.parse_args(argv)

    os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    _disable_opencv_opencl()
    ipc_out = _isolate_ipc_stdout()
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r", encoding="utf-8", errors="replace")

    _setup_crash_logging()

    server = BackendServer(
        input_stream=sys.stdin,
        output_stream=ipc_out,
        start_workers=not args.no_workers,
        prewarm_models=not args.no_prewarm,
        enable_qt_offscreen=not args.no_qt,
    )
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
