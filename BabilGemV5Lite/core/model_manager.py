import os
import sys
import time
import urllib.request
import urllib.error
from PySide6.QtCore import QThread, Signal

import state
from ui.logger import log_sys

SUPPORTED_MODELS = {
    "Hy-MT2-1.8B-UD-Q4_K_XL.gguf": {
        "title": "Hy-MT2 1.8B (UD-Q4_K_XL)",
        "family": "Hy-MT2",
        "size_str": "1.09 GB",
        "size_bytes": 1169028064,
        "vram_req": "~1.5 GB",
        "filename": "Hy-MT2-1.8B-UD-Q4_K_XL.gguf",
        "url": "https://huggingface.co/unsloth/Hy-MT2-1.8B-GGUF/resolve/main/Hy-MT2-1.8B-UD-Q4_K_XL.gguf?download=true",
        "desc_tr": "Hafif, çok hızlı ve yüksek kaliteli Unsloth dinamik yerel çeviri modeli (1.8B).",
        "desc_en": "Lightweight, ultra-fast and high-quality Unsloth dynamic local translation model (1.8B)."
    },
    "Hy-MT2-1.8B-UD-Q6_K_XL.gguf": {
        "title": "Hy-MT2 1.8B (UD-Q6_K_XL)",
        "family": "Hy-MT2",
        "size_str": "1.53 GB",
        "size_bytes": 1644419264,
        "vram_req": "~2.0 GB",
        "filename": "Hy-MT2-1.8B-UD-Q6_K_XL.gguf",
        "url": "https://huggingface.co/unsloth/Hy-MT2-1.8B-GGUF/resolve/main/Hy-MT2-1.8B-UD-Q6_K_XL.gguf?download=true",
        "desc_tr": "Yüksek kaliteli 6-bit Unsloth dinamik yerel çeviri modeli (1.8B).",
        "desc_en": "High-quality 6-bit Unsloth dynamic local translation model (1.8B)."
    },
    "Hy-MT2-1.8B-UD-Q8_K_XL.gguf": {
        "title": "Hy-MT2 1.8B (UD-Q8_K_XL)",
        "family": "Hy-MT2",
        "size_str": "2.24 GB",
        "size_bytes": 2400022464,
        "vram_req": "~2.8 GB",
        "filename": "Hy-MT2-1.8B-UD-Q8_K_XL.gguf",
        "url": "https://huggingface.co/unsloth/Hy-MT2-1.8B-GGUF/resolve/main/Hy-MT2-1.8B-UD-Q8_K_XL.gguf?download=true",
        "desc_tr": "Yüksek hassasiyetli 8-bit Unsloth dinamik yerel çeviri modeli (1.8B).",
        "desc_en": "High-precision 8-bit Unsloth dynamic local translation model (1.8B)."
    },
    "Hy-MT2-7B-UD-Q4_K_XL.gguf": {
        "title": "Hy-MT2 7B (UD-Q4_K_XL)",
        "family": "Hy-MT2",
        "size_str": "4.45 GB",
        "size_bytes": 4782001952,
        "vram_req": "~5.5 GB",
        "filename": "Hy-MT2-7B-UD-Q4_K_XL.gguf",
        "url": "https://huggingface.co/unsloth/Hy-MT2-7B-GGUF/resolve/main/Hy-MT2-7B-UD-Q4_K_XL.gguf?download=true",
        "desc_tr": "Gelişmiş çeviri doğruluğu, deyim ve bağlam anlama (Unsloth dinamik 7B).",
        "desc_en": "Advanced translation accuracy, idiom & context understanding (Unsloth dynamic 7B)."
    },
    "gemma-4-E2B-it-S-TS-Q4_K_S.gguf": {
        "title": "Gemma 4 E2B-it (Q4_K_S)",
        "family": "Gemma 4",
        "size_str": "2.40 GB",
        "size_bytes": 2577743872,
        "vram_req": "~3.0 GB",
        "filename": "gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
        "url": "https://huggingface.co/TheStageAI/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
        "desc_tr": "Google Gemma 4 mimarili genel dil ve çeviri modeli (E2B).",
        "desc_en": "Google Gemma 4 architecture general language & translation model (E2B)."
    },
    "gemma-4-E4B-it-S-TS-Q4_K_S.gguf": {
        "title": "Gemma 4 E4B-it (Q4_K_S)",
        "family": "Gemma 4",
        "size_str": "3.75 GB",
        "size_bytes": 4026531840,
        "vram_req": "~4.5 GB",
        "filename": "gemma-4-E4B-it-S-TS-Q4_K_S.gguf",
        "url": "https://huggingface.co/TheStageAI/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-S-TS-Q4_K_S.gguf",
        "desc_tr": "Google Gemma 4 yüksek akıl yürütme ve doğal çeviri modeli (E4B).",
        "desc_en": "Google Gemma 4 advanced reasoning & natural translation model (E4B)."
    }
}


def scan_local_models(directory=None):
    """
    Recursively scans the directory for .gguf model files.
    Returns list of dicts: [{'filename': ..., 'path': ..., 'size_str': ..., 'size_bytes': ...}]
    """
    target_dir = directory or getattr(state, "local_models_dir", "")
    found = []
    seen_files = set()

    search_dirs = []
    if target_dir and os.path.isdir(target_dir):
        search_dirs.append(target_dir)
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local_models_path = os.path.join(root_dir, "models")
    if os.path.isdir(local_models_path) and local_models_path not in search_dirs:
        search_dirs.append(local_models_path)
    hf_cache = r"F:\hf_cache\modules"
    if os.path.isdir(hf_cache) and hf_cache not in search_dirs:
        search_dirs.append(hf_cache)

    for sdir in search_dirs:
        for root, _, files in os.walk(sdir):
            for f in files:
                if f.lower().endswith(".gguf") and not f.endswith(".part"):
                    full_p = os.path.join(root, f)
                    try:
                        sz = os.path.getsize(full_p)
                        if sz > 10 * 1024 * 1024: # Must be > 10MB to be a real model
                            if f not in seen_files:
                                seen_files.add(f)
                                sz_gb = sz / (1024 * 1024 * 1024)
                                sz_mb = sz / (1024 * 1024)
                                sz_str = f"{sz_gb:.2f} GB" if sz_gb >= 1.0 else f"{sz_mb:.0f} MB"
                                found.append({
                                    "filename": f,
                                    "path": full_p,
                                    "size_str": sz_str,
                                    "size_bytes": sz
                                })
                    except Exception:
                        pass
    return found


def find_model_path(filename, directory=None):
    """
    Finds exact path of a model by filename in target_dir or its subdirectories.
    """
    target_dir = directory or getattr(state, "local_models_dir", "")
    if target_dir and os.path.isdir(target_dir):
        direct = os.path.join(target_dir, filename)
        if os.path.isfile(direct) and os.path.getsize(direct) > 10 * 1024 * 1024:
            return direct
        for root, _, files in os.walk(target_dir):
            for f in files:
                if f.lower() == filename.lower():
                    p = os.path.join(root, f)
                    if os.path.isfile(p) and os.path.getsize(p) > 10 * 1024 * 1024:
                        return p

    # Fallback to local models/
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fallback_p = os.path.join(root_dir, "models", filename)
    if os.path.isfile(fallback_p) and os.path.getsize(fallback_p) > 10 * 1024 * 1024:
        return fallback_p

    # Fallback to host hf_cache if present
    hf_cache = r"F:\hf_cache\modules"
    if os.path.isdir(hf_cache):
        for root, _, files in os.walk(hf_cache):
            for f in files:
                if f.lower() == filename.lower():
                    p = os.path.join(root, f)
                    if os.path.isfile(p) and os.path.getsize(p) > 10 * 1024 * 1024:
                        return p

    return None


def is_model_installed(filename, directory=None):
    """
    Returns True if model exists and has valid size.
    """
    return find_model_path(filename, directory) is not None


def delete_model_file(filename, directory=None):
    """
    Safely deletes the model file and any associated .part file.
    Unloads the model from VRAM first if currently loaded to release file lock on Windows.
    Returns (success: bool, message: str)
    """
    path = find_model_path(filename, directory)
    if not path or not os.path.exists(path):
        return False, f"Model file not found: {filename}"

    # If loaded in VRAM, unload first to release file lock
    try:
        from core.local_llm_engine import get_local_engine
        eng = get_local_engine()
        if eng.is_model_loaded():
            loaded_name = eng.get_loaded_model_name()
            if loaded_name.lower() == filename.lower() or (getattr(eng, "_current_model_path", "") and os.path.samefile(eng._current_model_path, path)):
                eng.unload_model()
                time.sleep(0.15)
                import gc
                gc.collect()
    except Exception as e:
        log_sys(f"[WARN] [ModelManager] Warning while unloading model before deletion: {e}")

    try:
        if os.path.exists(path):
            os.remove(path)
        part_p = path + ".part"
        if os.path.exists(part_p):
            try:
                os.remove(part_p)
            except Exception:
                pass
        log_sys(f"[SUCCESS] [ModelManager] {filename} successfully deleted from disk ({path}).")
        return True, path
    except Exception as e:
        log_sys(f"[ERROR] [ModelManager] Failed to delete file ({path}): {e}")
        return False, str(e)


class ModelDownloadWorker(QThread):
    """
    Threaded resumable HTTP chunked downloader with speed and progress reporting.
    Supports predefined models as well as custom Hugging Face / HTTP GGUF URLs.
    """
    progress = Signal(str, float, str, str)    # model_key, percent, speed_str, size_str
    status_changed = Signal(str, str)          # model_key, status
    finished = Signal(str, bool, str)          # model_key, success, message

    def __init__(self, model_key, destination_dir=None, custom_url=None, custom_filename=None):
        super().__init__()
        self.model_key = model_key
        self.dest_dir = destination_dir or getattr(state, "local_models_dir", "")
        self.custom_url = custom_url
        self.custom_filename = custom_filename
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def run(self):
        meta = SUPPORTED_MODELS.get(self.model_key, {})
        url = self.custom_url or meta.get("url")
        filename = self.custom_filename or meta.get("filename")
        if not filename and url:
            filename = url.split("?")[0].split("/")[-1]

        if not url or not filename:
            self.finished.emit(self.model_key, False, f"Invalid model parameters: {self.model_key}")
            return

        if not self.dest_dir:
            root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.dest_dir = os.path.join(root_dir, "models")

        os.makedirs(self.dest_dir, exist_ok=True)
        final_path = os.path.join(self.dest_dir, filename)
        part_path = final_path + ".part"

        self.status_changed.emit(self.model_key, "Connecting...")
        log_sys(f"[INFO] [Downloader] Starting download: {filename} from {url}")

        downloaded_bytes = 0
        if os.path.exists(part_path):
            try:
                downloaded_bytes = os.path.getsize(part_path)
            except Exception:
                downloaded_bytes = 0

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "BabilGemV5Lite/LocalLLMDownloader",
            }
        )
        if downloaded_bytes > 0:
            req.add_header("Range", f"bytes={downloaded_bytes}-")

        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                total_bytes = None
                content_length = response.headers.get("Content-Length")
                if content_length:
                    total_bytes = int(content_length) + (downloaded_bytes if response.status == 206 else 0)
                elif meta.get("size_bytes"):
                    total_bytes = meta["size_bytes"]

                mode = "ab" if response.status == 206 and downloaded_bytes > 0 else "wb"
                if mode == "wb":
                    downloaded_bytes = 0

                chunk_size = 1024 * 1024  # 1 MB chunk
                start_time = time.time()
                last_update_time = start_time
                bytes_since_last = 0

                with open(part_path, mode) as f:
                    while not self._is_stopped:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break

                        f.write(chunk)
                        chunk_len = len(chunk)
                        downloaded_bytes += chunk_len
                        bytes_since_last += chunk_len

                        now = time.time()
                        if now - last_update_time >= 0.5:
                            duration = now - last_update_time
                            speed_bps = bytes_since_last / duration if duration > 0 else 0
                            speed_mb = speed_bps / (1024 * 1024)
                            speed_str = f"{speed_mb:.1f} MB/s"

                            dl_gb = downloaded_bytes / (1024 * 1024 * 1024)
                            if total_bytes:
                                tot_gb = total_bytes / (1024 * 1024 * 1024)
                                pct = min(100.0, (downloaded_bytes / total_bytes) * 100.0)
                                size_str = f"{dl_gb:.2f} / {tot_gb:.2f} GB"
                            else:
                                pct = 50.0
                                size_str = f"{dl_gb:.2f} GB"

                            self.progress.emit(self.model_key, pct, speed_str, size_str)
                            last_update_time = now
                            bytes_since_last = 0

            if self._is_stopped:
                self.status_changed.emit(self.model_key, "Durduruldu")
                self.finished.emit(self.model_key, False, "İndirme kullanıcı tarafından durduruldu.")
                return

            # Rename .part to final
            if os.path.exists(final_path):
                try:
                    os.remove(final_path)
                except Exception:
                    pass
            os.rename(part_path, final_path)

            log_sys(f"[SUCCESS] [Downloader] {filename} successfully downloaded to {final_path}")
            self.progress.emit(self.model_key, 100.0, "", meta.get("size_str", ""))
            self.status_changed.emit(self.model_key, "Completed ✓")
            self.finished.emit(self.model_key, True, final_path)

        except urllib.error.HTTPError as e:
            err_msg = f"HTTP {e.code}: {e.reason}"
            log_sys(f"[ERROR] [Downloader] HTTP error downloading {filename}: {err_msg}")
            self.status_changed.emit(self.model_key, "Error")
            self.finished.emit(self.model_key, False, err_msg)
        except Exception as e:
            err_msg = str(e)
            log_sys(f"[ERROR] [Downloader] Exception downloading {filename}: {err_msg}")
            self.status_changed.emit(self.model_key, "Error")
            self.finished.emit(self.model_key, False, err_msg)
