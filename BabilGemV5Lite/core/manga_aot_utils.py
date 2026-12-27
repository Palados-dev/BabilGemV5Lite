import hashlib
import os
import threading
import state
from core.manga_aot_onnx import MangaAotONNX
from core.logger import log_sys

AOT_MODEL_FILENAME = "aot.onnx"
AOT_MIN_BYTES = 10 * 1024 * 1024


def _sha256_file(path):
    """Computes SHA-256 hex digest of a file in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_aot_model_path():
    """Returns candidate path for aot.onnx inside writable or project models directory."""
    from config import get_writable_dir

    writable_path = os.path.join(get_writable_dir(), "models", AOT_MODEL_FILENAME)
    if os.path.exists(writable_path) and os.path.getsize(writable_path) >= AOT_MIN_BYTES:
        return writable_path
    proj_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", AOT_MODEL_FILENAME)
    if os.path.exists(proj_path) and os.path.getsize(proj_path) >= AOT_MIN_BYTES:
        return proj_path
    return writable_path


def ensure_aot_model(models_dir=None):
    """Ensures models/aot.onnx exists on disk, fetching from primary HF repo or public mirror."""
    target_path = (
        os.path.join(models_dir, AOT_MODEL_FILENAME)
        if models_dir
        else resolve_aot_model_path()
    )
    if os.path.exists(target_path) and os.path.getsize(target_path) >= AOT_MIN_BYTES:
        return target_path

    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    from core.bootstrap import (
        AOT_EXPECTED_SHA256,
        AOT_PUBLIC_FALLBACK_URL,
        HF_BASE_URL,
        download_file_with_progress,
    )

    primary_url = f"{HF_BASE_URL}/{AOT_MODEL_FILENAME}?download=true"
    log_sys("[INFO] [AOT-GAN] Downloading aot.onnx from primary model repository...")
    if download_file_with_progress(
        primary_url,
        target_path,
        AOT_MODEL_FILENAME,
        log_cb=log_sys,
        min_bytes=AOT_MIN_BYTES,
    ):
        if os.path.exists(target_path) and os.path.getsize(target_path) >= AOT_MIN_BYTES:
            return target_path

    log_sys("[WARN] [AOT-GAN] Primary download failed; trying public Hugging Face mirror (ogkalu/aot-inpainting)...")
    if download_file_with_progress(
        AOT_PUBLIC_FALLBACK_URL,
        target_path,
        "ogkalu/aot-inpainting (aot.onnx)",
        log_cb=log_sys,
        min_bytes=AOT_MIN_BYTES,
    ):
        actual_sha = _sha256_file(target_path)
        if actual_sha.lower() != AOT_EXPECTED_SHA256:
            try:
                os.remove(target_path)
            except Exception:
                pass
            raise RuntimeError(f"SHA-256 mismatch for aot.onnx: {actual_sha}")
        return target_path

    raise RuntimeError("Failed to download aot.onnx from primary and fallback repositories")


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
            aot_path = ensure_aot_model()
            with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
                model = MangaAotONNX(aot_path)
                if model.enabled:
                    state.manga_aot = model
                    log_sys("[INFO] [AOT-GAN] Model ready.")
        except Exception as e:
            log_sys(f"[ERROR] [AOT-GAN] Failed to load model: {e}")
        finally:
            state.manga_aot_loading = False

    threading.Thread(target=_worker, daemon=True).start()
