import os
import threading
import state
from core.manga_aot_onnx import MangaAotONNX
from ui.logger import log_sys

def unload_manga_aot():
    """Releases only the AOT-GAN ONNX session from RAM/VRAM without unloading OCR."""
    import gc

    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        inst = getattr(state, "manga_aot", None)
        if inst is not None:
            try:
                if hasattr(inst, "sess"):
                    inst.sess = None
                if hasattr(inst, "enabled"):
                    inst.enabled = False
            except Exception:
                pass
            state.manga_aot = None
        state.manga_aot_loading = False
        gc.collect()


def load_manga_aot():
    if getattr(state, "manga_aot", None) is not None or getattr(state, "manga_aot_loading", False):
        return

    state.manga_aot_loading = True

    def _worker():
        try:
            from config import get_writable_dir
            with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
                aot_path = os.path.join(get_writable_dir(), "models", "aot.onnx")
                if not os.path.exists(aot_path):
                    aot_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "aot.onnx")
                if not os.path.exists(aot_path):
                    log_sys("[INFO] [AOT-GAN] aot.onnx not found. Downloading from Hugging Face...")
                    from core.bootstrap import check_and_download_models
                    check_and_download_models()

                model = MangaAotONNX(aot_path)
            if model.enabled:
                state.manga_aot = model
                log_sys("[INFO] [AOT-GAN] Model ready.")
        except Exception as e:
            log_sys(f"[ERROR] [AOT-GAN] Failed to load model: {e}")
        finally:
            state.manga_aot_loading = False

    threading.Thread(target=_worker, daemon=True).start()
