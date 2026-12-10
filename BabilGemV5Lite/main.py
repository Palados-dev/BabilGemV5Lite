import logging
logging.getLogger("ppocr").setLevel(logging.ERROR)

import os
import sys
import ctypes

# Guard None streams under pythonw.exe so print/stdout writes never raise AttributeError
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")

# Hide console window on boot unless running in explicit debug mode
if sys.platform == "win32" and os.environ.get("BABIL_DEBUG") != "1":
    kernel32 = ctypes.WinDLL('kernel32')
    user32 = ctypes.WinDLL('user32')
    hWnd = kernel32.GetConsoleWindow()
    if hWnd:
        user32.ShowWindow(hWnd, 0) # 0 = SW_HIDE

import warnings
import time
import threading
import queue
import traceback
import datetime
import faulthandler

warnings.filterwarnings("ignore")
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["QT_QPA_PLATFORM"] = "windows:nodirectwrite"

# --- Global Crash Handler ---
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
        from ui.logger import log_sys
        log_sys(f"[CRITICAL] Fatal error: {exc_value}. Check crash.log")
    except:
        pass
        
    sys.__excepthook__(exc_type, exc_value, exc_traceback)

sys.excepthook = global_exception_handler
# -----------------------------

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, Qt, QObject, Signal, Slot

# Keep pre-splash imports minimal so BabilSplashScreen appears immediately on launch
import state
import config
from ui.splash import BabilSplashScreen

class QueueProcessor(QObject):
    def __init__(self):
        super().__init__()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.process_ui_queue)
        self.timer.start(50)  # poll the queue every 50ms on the main thread

    @Slot()
    def process_ui_queue(self):
        try:
            max_tasks = 15
            max_duration = 0.012  # up to 12ms per tick to prevent UI freeze
            t_start = time.perf_counter()
            processed = 0

            while not state.ui_queue.empty() and processed < max_tasks:
                if (time.perf_counter() - t_start) >= max_duration:
                    break
                try:
                    fn = state.ui_queue.get_nowait()
                except queue.Empty:
                    break
                processed += 1
                try:
                    fn()
                except Exception as e:
                    with open(crash_log_path, "a", encoding="utf-8") as f:
                        f.write(f"\n[{datetime.datetime.now()}] UI QUEUE EXCEPTION:\n")
                        traceback.print_exc(file=f)

            if not state.ui_queue.empty():
                try:
                    QTimer.singleShot(0, self.process_ui_queue)
                except Exception:
                    pass
        except Exception:
            pass

def main():
    # 1. Load active user configuration
    config.load_config()

    # 2. Create QApplication and present splash immediately before heavy imports
    app = QApplication(sys.argv)
    splash = BabilSplashScreen()
    splash.show()
    splash.set_status("splash_starting", 8)

    # 3. Load heavy backend, OCR, and UI modules with real step progress
    splash.set_status("splash_loading_core", 22, "PySide6 / OpenCV / DirectML / RapidOCR")
    import core.input_sim as input_sim
    import core.ocr_engine as ocr_engine
    from ui.app import BabilApp
    from ui.overlays import Output, OverlayNotification, LiveInpaintOutput
    from ui.logger import log_sys

    # 4. Initialize UI and Queue Processor
    splash.set_status("splash_loading_ui", 50, "Dashboard & Logs")
    processor = QueueProcessor()
    state.processor = processor
    state.app_instance = BabilApp()

    splash.set_status("splash_loading_overlays", 72, "HUD & Subtitle Layers")
    state.out_instance = Output()
    # Legacy LunaHookOutput is retired; box outputs route to C# BabilBoxOverlay.
    state.luna_out_instance = None
    state.live_inpaint_instance = LiveInpaintOutput()
    state.overlay_instance = OverlayNotification()

    state.cached_overlay_hwnds = [
        int(state.out_instance.winId()),
        int(state.live_inpaint_instance.winId()),
        int(state.overlay_instance.winId())
    ]
    state.out_instance._hwnd_cache = state.cached_overlay_hwnds[0]
    state.live_inpaint_instance._hwnd_cache = state.cached_overlay_hwnds[1]
    state.overlay_instance._hwnd_cache = state.cached_overlay_hwnds[2]
    state.overlay_noti_hwnd = state.cached_overlay_hwnds[2]

    # 5. Initialize background workers & AI engine pre-warming
    splash.set_status("splash_loading_workers", 84, "Hotkeys & Background Pipeline")
    threading.Thread(target=input_sim.mouse_listener, daemon=True).start()
    threading.Thread(target=input_sim.typing_tracker_loop, daemon=True).start()
    threading.Thread(target=ocr_engine.background_worker_loop, daemon=True).start()

    inpaint_active = bool(getattr(state, "use_cv2_inpaint", True)) and not (
        getattr(state, "lunahook_mode", False) and getattr(state, "lunahook_render_mode", "box") == "box"
    )
    if inpaint_active and getattr(state, "inpaint_engine", "") == "manga_aot":
        splash.set_status("splash_loading_models", 90, "AOT-GAN DirectML")
        import core.manga_aot_utils as manga_aot_utils
        manga_aot_utils.load_manga_aot()
    elif inpaint_active and getattr(state, "inpaint_engine", "") == "lama":
        splash.set_status("splash_loading_models", 90, "LaMa DirectML")
        import core.lama_utils as lama_utils
        lama_utils.load_lama()

    if getattr(state, "auto_load_local_model", False) and (
        getattr(state, "translation_engine", "").startswith("local_")
        or getattr(state, "translation_engine", "") == "local_llm"
    ):
        def _bg_load_local_model():
            try:
                from core.local_llm_engine import get_local_engine
                m_name = getattr(state, "local_active_model", "")
                get_local_engine().load_model(m_name)
                if getattr(state, "app_instance", None):
                    state.ui_queue.put(state.app_instance.refresh_dashboard)
                    state.ui_queue.put(state.app_instance._update_vram_status_ui)
            except Exception as e:
                log_sys(f"[WARN] Auto load local model on launch failed: {e}")
        threading.Thread(target=_bg_load_local_model, daemon=True).start()

    # Prepare Magpie config on disk (Magpie process will start on-demand only when scaling is activated)
    def _prepare_magpie_config():
        try:
            import core.anime4k_service as a4k
            a4k.configure_magpie()
        except Exception:
            pass
    threading.Thread(target=_prepare_magpie_config, daemon=True).start()

    # 6. Close splash screen and present main window first
    splash.finish(state.app_instance)

    # Defer background Chrome startup slightly after UI display so first paint & clicks stay snappy
    import core.translation as trans_mod
    if getattr(state, "auto_start_chrome", False) and trans_mod.is_chrome_needed():
        def _delayed_chrome_start():
            if getattr(state, "auto_start_chrome", False) and trans_mod.is_chrome_needed():
                threading.Thread(target=trans_mod.start_google, daemon=True).start()
        QTimer.singleShot(1400, _delayed_chrome_start)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
