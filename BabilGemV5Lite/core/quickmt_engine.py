"""Lightweight QuickMT (CTranslate2 + SentencePiece) offline neural MT engine."""

from collections import OrderedDict
import gc
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request

from core.logger import log_sys
import state

QUICKMT_LANGUAGES = {
    "en": {"en": "English", "tr": "İngilizce"},
    "tr": {"en": "Turkish", "tr": "Türkçe"},
    "ja": {"en": "Japanese", "tr": "Japonca"},
    "zh": {"en": "Chinese", "tr": "Çince"},
    "ko": {"en": "Korean", "tr": "Korece"},
    "de": {"en": "German", "tr": "Almanca"},
    "fr": {"en": "French", "tr": "Fransızca"},
    "es": {"en": "Spanish", "tr": "İspanyolca"},
    "ru": {"en": "Russian", "tr": "Rusça"},
    "it": {"en": "Italian", "tr": "İtalyanca"},
    "pt": {"en": "Portuguese", "tr": "Portekizce"},
    "ar": {"en": "Arabic", "tr": "Arapça"},
    "pl": {"en": "Polish", "tr": "Lehçe"},
    "uk": {"en": "Ukrainian", "tr": "Ukraynaca"},
    "hi": {"en": "Hindi", "tr": "Hintçe"},
    "id": {"en": "Indonesian", "tr": "Endonezce"},
    "vi": {"en": "Vietnamese", "tr": "Vietnamca"},
    "th": {"en": "Thai", "tr": "Tayca"},
    "fa": {"en": "Persian", "tr": "Farsça"},
    "hu": {"en": "Hungarian", "tr": "Macarca"},
    "el": {"en": "Greek", "tr": "Yunanca"},
    "cs": {"en": "Czech", "tr": "Çekçe"},
    "ro": {"en": "Romanian", "tr": "Rumence"},
    "he": {"en": "Hebrew", "tr": "İbranice"},
    "da": {"en": "Danish", "tr": "Danca"},
    "sv": {"en": "Swedish", "tr": "İsveççe"},
    "lv": {"en": "Latvian", "tr": "Letonca"},
    "bn": {"en": "Bengali", "tr": "Bengalce"},
    "ur": {"en": "Urdu", "tr": "Urduca"},
    "is": {"en": "Icelandic", "tr": "İzlandaca"},
}

# All 29 non-English languages in the official quickmt/quickmt-models collection (58 en<->X pairs).
QUICKMT_PAIRED_CODES = [
    "tr", "ja", "zh", "ko", "de", "fr", "es", "ru", "it", "pt",
    "ar", "bn", "cs", "da", "el", "fa", "he", "hi", "hu", "id",
    "is", "lv", "pl", "ro", "sv", "th", "uk", "ur", "vi",
]

_FALLBACK_MODEL_FILES = [
    "config.json",
    "source_vocabulary.json",
    "target_vocabulary.json",
    "src.spm.model",
    "tgt.spm.model",
    "model.bin",
]

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+")


def _build_catalog():
    catalog = {}
    for code in QUICKMT_PAIRED_CODES:
        lang_en = QUICKMT_LANGUAGES[code]["en"]
        for src, tgt, title in (
            ("en", code, f"English → {lang_en}"),
            (code, "en", f"{lang_en} → English"),
        ):
            pair_id = f"{src}-{tgt}"
            catalog[pair_id] = {
                "pair_id": pair_id,
                "src": src,
                "tgt": tgt,
                "repo_id": f"quickmt/quickmt-{pair_id}",
                "title": title,
                "approx_size_str": "~385 MB",
            }
    return catalog


QUICKMT_CATALOG = _build_catalog()


def is_quickmt_engine_code(code) -> bool:
    """Return True when an engine identifier targets a QuickMT language-pair model."""
    return str(code or "").strip().lower().startswith("quickmt_")


def extract_quickmt_pair_id(code) -> str:
    """Extract normalized pair id (e.g. 'en-tr') from a 'quickmt_<pair>' engine code."""
    val = str(code or "").strip().lower()
    if val.startswith("quickmt_"):
        return val[len("quickmt_"):].strip()
    return val


def get_quickmt_catalog_payload() -> dict:
    """Return JSON-serializable catalog metadata with pairs and localized language names."""
    return {
        "pairs": list(QUICKMT_CATALOG.values()),
        "languages": [
            {"code": code, "name_en": meta["en"], "name_tr": meta["tr"]}
            for code, meta in QUICKMT_LANGUAGES.items()
        ],
    }


def get_valid_target_languages(src_code: str) -> list:
    """Return only target language codes that have an official QuickMT model from src_code."""
    norm = str(src_code or "").strip().lower()
    if not norm:
        return []
    return [entry["tgt"] for entry in QUICKMT_CATALOG.values() if entry["src"] == norm]


def _format_size(size_bytes: int) -> str:
    sz = max(0, int(size_bytes or 0))
    if sz <= 0:
        return ""
    gb = sz / (1024 * 1024 * 1024)
    if gb >= 1.0:
        return f"{gb:.2f} GB"
    return f"{sz / (1024 * 1024):.0f} MB"


def get_quickmt_root_dir(directory=None) -> str:
    """Return the primary QuickMT storage folder under local_models_dir or app models/."""
    target_dir = str(directory or getattr(state, "local_models_dir", "") or "").strip()
    if target_dir:
        return os.path.join(target_dir, "quickmt")
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root_dir, "models", "quickmt")


def _candidate_quickmt_roots(directory=None) -> list:
    roots = []
    primary = get_quickmt_root_dir(directory)
    if primary:
        roots.append(primary)
    app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fallback_app = os.path.join(app_root, "models", "quickmt")
    if fallback_app not in roots:
        roots.append(fallback_app)
    hf_cache = os.path.join(r"F:\hf_cache\modules", "quickmt")
    if os.path.isdir(hf_cache) and hf_cache not in roots:
        roots.append(hf_cache)
    return roots


def _is_valid_quickmt_dir(folder: str) -> bool:
    if not folder or not os.path.isdir(folder):
        return False
    model_bin = os.path.join(folder, "model.bin")
    cfg_json = os.path.join(folder, "config.json")
    if not os.path.isfile(model_bin) or not os.path.isfile(cfg_json):
        return False
    try:
        if os.path.getsize(model_bin) < 10 * 1024 * 1024:
            return False
    except OSError:
        return False
    joint_spm = os.path.join(folder, "joint.spm.model")
    src_spm = os.path.join(folder, "src.spm.model")
    tgt_spm = os.path.join(folder, "tgt.spm.model")
    return os.path.isfile(joint_spm) or (os.path.isfile(src_spm) and os.path.isfile(tgt_spm))


def _dir_size_bytes(folder: str) -> int:
    total = 0
    for root, _, files in os.walk(folder):
        for fname in files:
            if fname.endswith(".part"):
                continue
            try:
                total += os.path.getsize(os.path.join(root, fname))
            except OSError:
                pass
    return total


def find_quickmt_model_dir(pair_id: str, directory=None):
    """Find an installed QuickMT model folder by pair_id (e.g. 'en-tr')."""
    pid = extract_quickmt_pair_id(pair_id)
    if not pid:
        return None
    folder_name = f"quickmt-{pid}"
    for root in _candidate_quickmt_roots(directory):
        cand = os.path.join(root, folder_name)
        if _is_valid_quickmt_dir(cand):
            return cand
    return None


def scan_quickmt_models(directory=None) -> list:
    """Scan candidate QuickMT folders and return installed valid model metadata entries."""
    found = []
    seen = set()
    for root in _candidate_quickmt_roots(directory):
        if not os.path.isdir(root):
            continue
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in entries:
            low = entry.lower()
            if not low.startswith("quickmt-"):
                continue
            pair_id = low[len("quickmt-"):]
            if pair_id in seen:
                continue
            full_dir = os.path.join(root, entry)
            if not _is_valid_quickmt_dir(full_dir):
                continue
            seen.add(pair_id)
            meta = QUICKMT_CATALOG.get(pair_id)
            if meta is None:
                parts = pair_id.split("-", 1)
                if len(parts) != 2:
                    continue
                src, tgt = parts
                src_name = QUICKMT_LANGUAGES.get(src, {}).get("en", src.upper())
                tgt_name = QUICKMT_LANGUAGES.get(tgt, {}).get("en", tgt.upper())
                meta = {
                    "pair_id": pair_id,
                    "src": src,
                    "tgt": tgt,
                    "repo_id": f"quickmt/{entry}",
                    "title": f"{src_name} → {tgt_name}",
                }
            sz = _dir_size_bytes(full_dir)
            found.append({
                "pair_id": meta["pair_id"],
                "src": meta["src"],
                "tgt": meta["tgt"],
                "repo_id": meta["repo_id"],
                "title": meta["title"],
                "path": full_dir,
                "size_bytes": sz,
                "size_str": _format_size(sz),
            })
    return found


def delete_quickmt_model(pair_id: str, directory=None):
    """Unload a QuickMT model pair from RAM if active and delete its directory from disk."""
    pid = extract_quickmt_pair_id(pair_id)
    folder = find_quickmt_model_dir(pid, directory=directory)
    if not folder:
        return False, f"QuickMT model not found: {pid}"

    try:
        eng = QuickMtEngine._instance
        if eng is not None:
            eng.unload_pair(pid)
            gc.collect()
    except Exception as exc:
        log_sys(f"[WARN] [QuickMT] Error unloading '{pid}' before deletion: {exc}")

    try:
        shutil.rmtree(folder)
        log_sys(f"[SUCCESS] [QuickMT] Deleted '{pid}' from {folder}.")
        return True, folder
    except Exception as exc:
        log_sys(f"[ERROR] [QuickMT] Failed deleting '{pid}' ({folder}): {exc}")
        return False, str(exc)


def _is_inference_filename(name: str) -> bool:
    low = os.path.basename(str(name or "")).lower()
    if not low or low.startswith("."):
        return False
    if low in ("model.bin", "config.json"):
        return True
    if low.endswith("vocabulary.json") or low.endswith(".spm.model"):
        return True
    return False


def _resolve_repo_inference_files(repo_id: str):
    """Query Hugging Face tree API for required inference files and their byte sizes."""
    tree_url = f"https://huggingface.co/api/models/{repo_id}/tree/main"
    try:
        req = urllib.request.Request(tree_url, headers={"User-Agent": "BabilGemV5Lite/QuickMTDownloader"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            tree = json.loads(resp.read().decode("utf-8"))
        files = []
        for item in tree:
            if item.get("type") != "file":
                continue
            path = str(item.get("path") or "")
            if "/" in path or not _is_inference_filename(path):
                continue
            sz = int(item.get("size") or 0)
            files.append((path, max(0, sz)))
        if any(name == "model.bin" for name, _ in files):
            return files
    except Exception as exc:
        log_sys(f"[WARN] [QuickMT] HF tree lookup failed for {repo_id} ({exc}); using fallback file list.")
    return [(fname, 0) for fname in _FALLBACK_MODEL_FILES]


class QuickMtDownloadTask(threading.Thread):
    """Threaded resumable downloader for QuickMT CTranslate2 inference files only."""

    def __init__(
        self,
        pair_id: str,
        destination_dir=None,
        on_progress=None,
        on_status=None,
        on_finished=None,
    ):
        pid = extract_quickmt_pair_id(pair_id)
        super().__init__(name=f"BabilQuickMtDl-{pid}", daemon=True)
        self.pair_id = pid
        self.destination_dir = destination_dir
        self._on_progress = on_progress
        self._on_status = on_status
        self._on_finished = on_finished
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def _emit_progress(self, pct: float, speed_str: str, size_str: str):
        if callable(self._on_progress):
            self._on_progress(self.pair_id, pct, speed_str, size_str)

    def _emit_status(self, status: str):
        if callable(self._on_status):
            self._on_status(self.pair_id, status)

    def _emit_finished(self, success: bool, message: str):
        if callable(self._on_finished):
            self._on_finished(self.pair_id, success, message)

    def run(self):
        meta = QUICKMT_CATALOG.get(self.pair_id)
        if not meta:
            self._emit_finished(False, f"Unsupported QuickMT pair: {self.pair_id}")
            return

        repo_id = meta["repo_id"]
        target_dir = os.path.join(get_quickmt_root_dir(self.destination_dir), f"quickmt-{self.pair_id}")
        os.makedirs(target_dir, exist_ok=True)

        self._emit_status("Connecting...")
        log_sys(f"[INFO] [QuickMT] Starting download for {repo_id} -> {target_dir}")

        files = _resolve_repo_inference_files(repo_id)
        total_expected = sum(sz for _, sz in files)
        # Keep small files downloaded quickly before model.bin.
        files.sort(key=lambda item: (1 if item[0] == "model.bin" else 0, item[1], item[0]))

        completed_bytes = 0
        last_update = time.time()
        bytes_since_last = 0

        try:
            for fname, expected_sz in files:
                if self._is_stopped:
                    self._emit_status("Cancelled")
                    self._emit_finished(False, "Download stopped by user.")
                    return

                final_path = os.path.join(target_dir, fname)
                if os.path.isfile(final_path) and os.path.getsize(final_path) > 0:
                    completed_bytes += os.path.getsize(final_path)
                    continue

                part_path = final_path + ".part"
                existing_part = os.path.getsize(part_path) if os.path.isfile(part_path) else 0
                url = f"https://huggingface.co/{repo_id}/resolve/main/{fname}?download=true"
                req = urllib.request.Request(url, headers={"User-Agent": "BabilGemV5Lite/QuickMTDownloader"})
                if existing_part > 0:
                    req.add_header("Range", f"bytes={existing_part}-")

                with urllib.request.urlopen(req, timeout=30) as resp:
                    if resp.status == 206 and existing_part > 0:
                        mode = "ab"
                        file_downloaded = existing_part
                    else:
                        mode = "wb"
                        file_downloaded = 0

                    content_len = resp.headers.get("Content-Length")
                    if content_len and expected_sz <= 0:
                        total_expected += int(content_len) + (file_downloaded if mode == "ab" else 0)

                    with open(part_path, mode) as out_f:
                        while not self._is_stopped:
                            chunk = resp.read(512 * 1024)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            chunk_len = len(chunk)
                            file_downloaded += chunk_len
                            bytes_since_last += chunk_len

                            now = time.time()
                            if now - last_update >= 0.4:
                                elapsed = max(0.001, now - last_update)
                                speed_mb = (bytes_since_last / elapsed) / (1024 * 1024)
                                speed_str = f"{speed_mb:.1f} MB/s"
                                cur_total = completed_bytes + file_downloaded
                                if total_expected > 0:
                                    pct = min(100.0, (cur_total / total_expected) * 100.0)
                                    size_str = f"{cur_total / (1024 * 1024):.0f} / {total_expected / (1024 * 1024):.0f} MB"
                                else:
                                    pct = 50.0
                                    size_str = f"{cur_total / (1024 * 1024):.0f} MB"
                                self._emit_progress(pct, speed_str, size_str)
                                last_update = now
                                bytes_since_last = 0

                if self._is_stopped:
                    self._emit_status("Cancelled")
                    self._emit_finished(False, "Download stopped by user.")
                    return

                os.replace(part_path, final_path)
                completed_bytes += os.path.getsize(final_path)

            if not _is_valid_quickmt_dir(target_dir):
                raise RuntimeError("Downloaded QuickMT folder is incomplete or invalid.")

            final_size = _dir_size_bytes(target_dir)
            log_sys(f"[SUCCESS] [QuickMT] Downloaded {repo_id} ({_format_size(final_size)}).")
            self._emit_progress(100.0, "", _format_size(final_size))
            self._emit_status("Completed ✓")
            self._emit_finished(True, target_dir)
        except urllib.error.HTTPError as exc:
            err = f"HTTP {exc.code}: {exc.reason}"
            log_sys(f"[ERROR] [QuickMT] HTTP error downloading {repo_id}: {err}")
            self._emit_status("Error")
            self._emit_finished(False, err)
        except Exception as exc:
            log_sys(f"[ERROR] [QuickMT] Error downloading {repo_id}: {exc}")
            self._emit_status("Error")
            self._emit_finished(False, str(exc))


def _split_paragraphs_and_sentences(texts: list):
    """Split input strings into sentence chunks while preserving paragraph boundaries."""
    input_ids = []
    para_ids = []
    sentences = []
    for idx, raw in enumerate(texts):
        lines = str(raw or "").splitlines()
        for p_idx, line in enumerate(lines):
            stripped_line = line.strip()
            if not stripped_line:
                continue
            parts = _SENT_SPLIT_RE.split(stripped_line) if len(stripped_line) > 120 else [stripped_line]
            for part in parts:
                s = part.strip()
                if s:
                    input_ids.append(idx)
                    para_ids.append(p_idx)
                    sentences.append(s)
    return input_ids, para_ids, sentences


def _rejoin_paragraphs_and_sentences(input_ids, para_ids, translated, total_len: int) -> list:
    out = [""] * total_len
    last_para = {}
    for idx, p_idx, piece in zip(input_ids, para_ids, translated):
        if not out[idx]:
            out[idx] = piece
        elif last_para.get(idx) == p_idx:
            out[idx] += " " + piece
        else:
            out[idx] += "\n" + piece
        last_para[idx] = p_idx
    return out


class QuickMtEngine:
    """Thread-safe LRU cache of up to 2 CPU CTranslate2 QuickMT translators (0 VRAM)."""

    _instance = None
    _singleton_lock = threading.Lock()
    _MAX_LOADED = 2

    @classmethod
    def get_instance(cls):
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self):
        self._lock = threading.RLock()
        self._loaded = OrderedDict()
        self.last_inference_metrics = None

    def load_pair(self, pair_id: str):
        """Publicly load a QuickMT language-pair model into the CPU cache."""
        with self._lock:
            entry, err = self._load_pair_locked(pair_id)
            return (entry is not None and err is None), (err or "")

    def _load_pair_locked(self, pair_id: str):
        pid = extract_quickmt_pair_id(pair_id)
        if pid in self._loaded:
            self._loaded.move_to_end(pid)
            return self._loaded[pid], None

        model_dir = find_quickmt_model_dir(pid)
        if not model_dir:
            return None, f"[QuickMT Error: Model '{pid}' is not installed]"

        try:
            import ctranslate2
            import sentencepiece
        except ImportError as exc:
            return None, f"[QuickMT Error: Missing dependency ({exc}). Run run.bat to install ctranslate2 & sentencepiece]"

        threads = max(1, min(4, os.cpu_count() or 2))
        try:
            translator = ctranslate2.Translator(
                model_dir,
                device="cpu",
                compute_type="int8",
                inter_threads=1,
                intra_threads=threads,
            )
        except Exception:
            try:
                translator = ctranslate2.Translator(
                    model_dir,
                    device="cpu",
                    compute_type="default",
                    inter_threads=1,
                    intra_threads=threads,
                )
            except Exception as exc:
                return None, f"[QuickMT Error: Failed to load '{pid}' ({exc})]"

        joint_spm = os.path.join(model_dir, "joint.spm.model")
        if os.path.isfile(joint_spm):
            src_sp = sentencepiece.SentencePieceProcessor(model_file=joint_spm)
            tgt_sp = src_sp
        else:
            src_sp = sentencepiece.SentencePieceProcessor(model_file=os.path.join(model_dir, "src.spm.model"))
            tgt_sp = sentencepiece.SentencePieceProcessor(model_file=os.path.join(model_dir, "tgt.spm.model"))

        while len(self._loaded) >= self._MAX_LOADED:
            old_pid, _old_entry = self._loaded.popitem(last=False)
            log_sys(f"[INFO] [QuickMT] Evicted '{old_pid}' from RAM cache.")

        entry = {
            "translator": translator,
            "src_sp": src_sp,
            "tgt_sp": tgt_sp,
            "dir": model_dir,
        }
        self._loaded[pid] = entry
        log_sys(f"[INFO] [QuickMT] Loaded '{pid}' on CPU (int8, {threads} threads, 0 VRAM).")
        return entry, None

    def translate(self, text: str, pair_id: str) -> str:
        if not text or not str(text).strip():
            return text
        res = self.translate_batch([str(text)], pair_id=pair_id)
        return res[0] if res else text

    def translate_batch(self, texts: list, pair_id: str) -> list:
        if not texts:
            return []
        pid = extract_quickmt_pair_id(pair_id)
        with self._lock:
            entry, err = self._load_pair_locked(pid)
            if err:
                log_sys(f"[ERROR] {err}")
                return [err for _ in texts]

            input_ids, para_ids, sentences = _split_paragraphs_and_sentences(texts)
            if not sentences:
                return list(texts)

            try:
                src_sp = entry["src_sp"]
                tgt_sp = entry["tgt_sp"]
                translator = entry["translator"]

                tokens = [toks + ["</s>"] for toks in src_sp.encode(sentences, out_type=str)]
                t_start = time.perf_counter()
                outputs = translator.translate_batch(
                    tokens,
                    beam_size=2,
                    patience=1,
                    max_decoding_length=256,
                    max_batch_size=32,
                    disable_unk=True,
                )
                elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                hyp_tokens = [out.hypotheses[0] if out.hypotheses else [] for out in outputs]
                gen_tokens = sum(len(h) for h in hyp_tokens)
                tg_tok_s = (gen_tokens / (elapsed_ms / 1000.0)) if elapsed_ms > 0 and gen_tokens > 0 else 0.0
                self.last_inference_metrics = {
                    "gen_tokens": gen_tokens,
                    "tg_eval_ms": elapsed_ms,
                    "tg_tok_s": tg_tok_s,
                }
                decoded = tgt_sp.decode(hyp_tokens)
                merged = _rejoin_paragraphs_and_sentences(input_ids, para_ids, decoded, len(texts))
                return [merged[i] if str(texts[i] or "").strip() else texts[i] for i in range(len(texts))]
            except Exception as exc:
                log_sys(f"[ERROR] [QuickMT] Translation failed for '{pid}': {exc}")
                return [f"[QuickMT Error: {exc}]" for _ in texts]

    def unload_pair(self, pair_id: str):
        pid = extract_quickmt_pair_id(pair_id)
        with self._lock:
            self._loaded.pop(pid, None)

    def unload_all(self):
        with self._lock:
            self._loaded.clear()

    def unload_all_fast(self):
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self._loaded.clear()
            return True
        finally:
            self._lock.release()


def get_quickmt_engine() -> QuickMtEngine:
    return QuickMtEngine.get_instance()
