import os
import sys
import threading
import time
import urllib.request
import urllib.error

import state
from core.logger import log_sys

SUPPORTED_MODELS = {
    "Hy-MT3-1.8B-Q4_K_M.gguf": {
        "title": "Hy-MT3 1.8B (Q4_K_M)",
        "family": "Hy-MT3",
        "size_str": "1.26 GB",
        "size_bytes": 1348432160,
        "vram_req": "~1.8 GB",
        "filename": "Hy-MT3-1.8B-Q4_K_M.gguf",
        "url": "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/main/Hy-MT3-1.8B-Q4_K_M.gguf?download=true",
        "desc_key": "model_desc_hymt3_1_8b_q4",
        "desc_tr": "Hafif, çok hızlı ve 102 dil destekli yeni nesil yerel çeviri modeli (Hy-MT3 1.8B Q4).",
        "desc_en": "Lightweight, ultra-fast next-gen local translation model supporting 102 languages (Hy-MT3 1.8B Q4)."
    },
    "Hy-MT3-1.8B-Q8_0.gguf": {
        "title": "Hy-MT3 1.8B (Q8_0)",
        "family": "Hy-MT3",
        "size_str": "1.78 GB",
        "size_bytes": 1908528448,
        "vram_req": "~2.4 GB",
        "filename": "Hy-MT3-1.8B-Q8_0.gguf",
        "url": "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/main/Hy-MT3-1.8B-Q8_0.gguf?download=true",
        "desc_key": "model_desc_hymt3_1_8b_q8",
        "desc_tr": "Yüksek hassasiyetli 8-bit 102 dil destekli yerel çeviri modeli (Hy-MT3 1.8B Q8).",
        "desc_en": "High-precision 8-bit local translation model supporting 102 languages (Hy-MT3 1.8B Q8)."
    },
    "Hy-MT3-7B-Q4_K_M.gguf": {
        "title": "Hy-MT3 7B (Q4_K_M)",
        "family": "Hy-MT3",
        "size_str": "4.79 GB",
        "size_bytes": 5145531232,
        "vram_req": "~5.8 GB",
        "filename": "Hy-MT3-7B-Q4_K_M.gguf",
        "url": "https://huggingface.co/tencent/Hy-MT3-7B-GGUF/resolve/main/Hy-MT3-7B-Q4_K_M.gguf?download=true",
        "desc_key": "model_desc_hymt3_7b_q4",
        "desc_tr": "Gelişmiş çeviri doğruluğu, oyun yerelleştirme ve bağlam anlama (Hy-MT3 7B Q4).",
        "desc_en": "Advanced translation accuracy, game localization & context understanding (Hy-MT3 7B Q4)."
    },
    "gemma-4-E2B-it-S-TS-Q4_K_S.gguf": {
        "title": "Gemma 4 E2B-it (Q4_K_S)",
        "family": "Gemma 4",
        "size_str": "2.40 GB",
        "size_bytes": 2577743872,
        "vram_req": "~3.0 GB",
        "filename": "gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
        "url": "https://huggingface.co/TheStageAI/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
        "desc_key": "model_desc_gemma4_e2b",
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
        "desc_key": "model_desc_gemma4_e4b",
        "desc_tr": "Google Gemma 4 yüksek akıl yürütme ve doğal çeviri modeli (E4B).",
        "desc_en": "Google Gemma 4 advanced reasoning & natural translation model (E4B)."
    },
    "plamo-3-translate-0.8b-Q4_K_M.gguf": {
        "title": "PLaMo 3 Translate 0.8B (Q4_K_M)",
        "family": "PLaMo 3",
        "size_str": "547 MB",
        "size_bytes": 573126848,
        "vram_req": "~1.0 GB",
        "filename": "plamo-3-translate-0.8b-Q4_K_M.gguf",
        "url": "https://huggingface.co/pfnet/plamo-3-translate-0.8b-GGUF/resolve/main/plamo-3-translate-0.8b-Q4_K_M.gguf?download=true",
        "desc_key": "model_desc_plamo3_0_8b_q4",
        "desc_tr": "Ultra hafif, çok hızlı ve JA↔EN odaklı yerel çeviri modeli (PLaMo 3 Translate 0.8B).",
        "desc_en": "Ultra-lightweight, fast JA↔EN focused local translation model (PLaMo 3 Translate 0.8B)."
    },
    "plamo-3-translate-2b-Q4_K_M.gguf": {
        "title": "PLaMo 3 Translate 2B (Q4_K_M)",
        "family": "PLaMo 3",
        "size_str": "1.68 GB",
        "size_bytes": 1807203040,
        "vram_req": "~2.3 GB",
        "filename": "plamo-3-translate-2b-Q4_K_M.gguf",
        "url": "https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF/resolve/main/plamo-3-translate-2b-Q4_K_M.gguf?download=true",
        "desc_key": "model_desc_plamo3_2b_q4",
        "desc_tr": "Gelişmiş JA↔EN ve çok dilli yüksek kaliteli yerel çeviri modeli (PLaMo 3 Translate 2B).",
        "desc_en": "Advanced high-quality JA↔EN and multilingual local translation model (PLaMo 3 Translate 2B)."
    }
}


def format_model_size(size_bytes: int) -> str:
    """Format byte size into human-readable GB or MB text."""
    try:
        sz = int(size_bytes or 0)
    except (TypeError, ValueError):
        sz = 0
    if sz <= 0:
        return ""
    sz_gb = sz / (1024 * 1024 * 1024)
    if sz_gb >= 1.0:
        return f"{sz_gb:.2f} GB"
    return f"{sz / (1024 * 1024):.0f} MB"


def estimate_model_vram(size_bytes: int) -> str:
    """Estimate approximate VRAM footprint from GGUF file size."""
    try:
        sz = int(size_bytes or 0)
    except (TypeError, ValueError):
        sz = 0
    if sz <= 0:
        return ""
    gb = sz / (1024 * 1024 * 1024)
    return f"~{max(0.6, gb * 1.25 + 0.3):.1f} GB"


def derive_model_title(filename: str) -> str:
    """Derive a readable display title from a GGUF filename."""
    clean = os.path.basename(str(filename or "").strip())
    if clean.lower().endswith(".gguf"):
        clean = clean[:-5]
    return clean.replace("_", " ").strip() or filename


def is_builtin_model(filename: str) -> bool:
    """Return True if filename matches one of the predefined SUPPORTED_MODELS entries."""
    low = os.path.basename(str(filename or "").strip()).lower()
    if not low:
        return False
    for key, meta in SUPPORTED_MODELS.items():
        if key.lower() == low or str(meta.get("filename", "")).lower() == low:
            return True
    return False


def sanitize_custom_local_models(raw_list) -> list:
    """Sanitize persisted custom GGUF model metadata entries."""
    if not isinstance(raw_list, list):
        return []
    out = []
    seen = set()
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        filename = os.path.basename(str(item.get("filename", "") or "").strip())
        if not filename or not filename.lower().endswith(".gguf"):
            continue
        low = filename.lower()
        if low in seen or is_builtin_model(filename):
            continue
        seen.add(low)
        url = str(item.get("url", "") or "").strip()
        try:
            size_bytes = max(0, int(item.get("size_bytes", 0) or 0))
        except (TypeError, ValueError):
            size_bytes = 0
        size_str = str(item.get("size_str", "") or "").strip() or format_model_size(size_bytes)
        vram_req = str(item.get("vram_req", "") or "").strip() or estimate_model_vram(size_bytes)
        title = str(item.get("title", "") or "").strip() or derive_model_title(filename)
        out.append({
            "filename": filename,
            "title": title,
            "url": url,
            "size_str": size_str,
            "size_bytes": size_bytes,
            "vram_req": vram_req,
        })
    return out


def upsert_custom_local_model(filename: str, url: str = "", size_bytes: int = 0, title: str = ""):
    """Insert or update a remembered custom GGUF model entry in state.custom_local_models."""
    clean_name = os.path.basename(str(filename or "").strip())
    if not clean_name or not clean_name.lower().endswith(".gguf") or is_builtin_model(clean_name):
        return None

    clean_url = str(url or "").strip()
    try:
        sz = max(0, int(size_bytes or 0))
    except (TypeError, ValueError):
        sz = 0
    clean_title = str(title or "").strip()

    items = sanitize_custom_local_models(getattr(state, "custom_local_models", []))
    target = None
    for entry in items:
        if entry["filename"].lower() == clean_name.lower():
            target = entry
            break

    if target is None:
        target = {
            "filename": clean_name,
            "title": clean_title or derive_model_title(clean_name),
            "url": clean_url,
            "size_bytes": sz,
            "size_str": format_model_size(sz),
            "vram_req": estimate_model_vram(sz),
        }
        items.append(target)
    else:
        if clean_title:
            target["title"] = clean_title
        if clean_url:
            target["url"] = clean_url
        if sz > 0:
            target["size_bytes"] = sz
            target["size_str"] = format_model_size(sz)
            target["vram_req"] = estimate_model_vram(sz)

    state.custom_local_models = items
    return dict(target)


def remove_custom_local_model(filename: str) -> bool:
    """Remove a custom model entry by filename (case-insensitive) from state.custom_local_models."""
    low = os.path.basename(str(filename or "").strip()).lower()
    if not low:
        return False
    items = sanitize_custom_local_models(getattr(state, "custom_local_models", []))
    remaining = [e for e in items if e["filename"].lower() != low]
    removed = len(remaining) != len(items)
    state.custom_local_models = remaining
    return removed


def find_custom_model_url(filename: str) -> str:
    """Look up a remembered download URL for a custom GGUF model."""
    low = os.path.basename(str(filename or "").strip()).lower()
    if not low:
        return ""
    for entry in sanitize_custom_local_models(getattr(state, "custom_local_models", [])):
        if entry["filename"].lower() == low and entry.get("url"):
            return entry["url"]
    return ""


def scan_local_models(directory=None):
    """
    Recursively scans the directory for .gguf model files.
    Returns list of dicts: [{'filename': ..., 'path': ..., 'size_str': ..., 'size_bytes': ..., 'vram_req': ...}]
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
                        f_key = f.lower()
                        if sz > 10 * 1024 * 1024: # Must be > 10MB to be a real model
                            if f_key not in seen_files:
                                seen_files.add(f_key)
                                found.append({
                                    "filename": f,
                                    "path": full_p,
                                    "size_str": format_model_size(sz),
                                    "size_bytes": sz,
                                    "vram_req": estimate_model_vram(sz),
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


class ModelDownloadTask(threading.Thread):
    """
    Threaded resumable HTTP chunked downloader with speed and progress reporting.
    Supports predefined models as well as custom Hugging Face / HTTP GGUF URLs.
    """

    def __init__(
        self,
        model_key,
        destination_dir=None,
        custom_url=None,
        custom_filename=None,
        on_progress=None,
        on_status=None,
        on_finished=None,
    ):
        super().__init__(name=f"BabilModelDl-{model_key}", daemon=True)
        self.model_key = model_key
        self.dest_dir = destination_dir or getattr(state, "local_models_dir", "")
        self.custom_url = custom_url
        self.custom_filename = custom_filename
        self._on_progress = on_progress
        self._on_status = on_status
        self._on_finished = on_finished
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def _emit_progress(self, pct, speed_str, size_str):
        if callable(self._on_progress):
            self._on_progress(self.model_key, pct, speed_str, size_str)

    def _emit_status(self, status):
        if callable(self._on_status):
            self._on_status(self.model_key, status)

    def _emit_finished(self, success, message):
        if callable(self._on_finished):
            self._on_finished(self.model_key, success, message)

    def run(self):
        meta = SUPPORTED_MODELS.get(self.model_key, {})
        url = self.custom_url or meta.get("url") or find_custom_model_url(self.custom_filename or self.model_key)
        filename = self.custom_filename or meta.get("filename")
        if not filename and url:
            filename = url.split("?")[0].split("/")[-1]

        if not url or not filename:
            self._emit_finished(False, f"Invalid model parameters: {self.model_key}")
            return

        if not self.dest_dir:
            root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.dest_dir = os.path.join(root_dir, "models")

        os.makedirs(self.dest_dir, exist_ok=True)
        final_path = os.path.join(self.dest_dir, filename)
        part_path = final_path + ".part"

        self._emit_status("Connecting...")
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
            },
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

                chunk_size = 1024 * 1024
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

                            self._emit_progress(pct, speed_str, size_str)
                            last_update_time = now
                            bytes_since_last = 0

            if self._is_stopped:
                self._emit_status("Cancelled")
                self._emit_finished(False, "Download stopped by user.")
                return

            if os.path.exists(final_path):
                try:
                    os.remove(final_path)
                except Exception:
                    pass
            os.rename(part_path, final_path)

            log_sys(f"[SUCCESS] [Downloader] {filename} successfully downloaded to {final_path}")
            self._emit_progress(100.0, "", meta.get("size_str", ""))
            self._emit_status("Completed ✓")
            self._emit_finished(True, final_path)

        except urllib.error.HTTPError as e:
            err_msg = f"HTTP {e.code}: {e.reason}"
            log_sys(f"[ERROR] [Downloader] HTTP error downloading {filename}: {err_msg}")
            self._emit_status("Error")
            self._emit_finished(False, err_msg)
        except Exception as e:
            err_msg = str(e)
            log_sys(f"[ERROR] [Downloader] Exception downloading {filename}: {err_msg}")
            self._emit_status("Error")
            self._emit_finished(False, err_msg)
