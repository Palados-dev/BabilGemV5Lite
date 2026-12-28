import os
import sys
import gc
import re
import threading
import time
from collections import OrderedDict

import state
from core.logger import log_sys

# Language map for prompt formatting
LANG_MAP = {
    "tr": "Turkish",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ru": "Russian",
    "it": "Italian",
    "pt": "Portuguese"
}

LANG_MAP_ZH = {
    "tr": "土耳其语",
    "en": "英语",
    "ja": "日语",
    "ko": "韩语",
    "zh": "中文",
    "zh-cn": "中文",
    "zh-tw": "繁体中文",
    "es": "西班牙语",
    "fr": "法语",
    "de": "德语",
    "ru": "俄语",
    "it": "意大利语",
    "pt": "葡萄牙语",
}


def _notify_vram_status_changed():
    """Push updated local VRAM telemetry to the active UI proxy or legacy queue."""
    shutdown_ev = getattr(state, "shutdown_event", None)
    if shutdown_ev is not None and shutdown_ev.is_set():
        return
    app_inst = getattr(state, "app_instance", None)
    if app_inst is None:
        return
    if hasattr(app_inst, "emit_telemetry"):
        try:
            app_inst.emit_telemetry(force=True)
        except Exception:
            pass
        return
    ui_q = getattr(state, "ui_queue", None)
    if ui_q is None:
        return
    try:
        if hasattr(app_inst, "_update_vram_status_ui"):
            ui_q.put(app_inst._update_vram_status_ui)
        if hasattr(app_inst, "refresh_dashboard"):
            ui_q.put(app_inst.refresh_dashboard)
    except Exception:
        pass


def _has_numbered_bracket_tags(text: str) -> bool:
    """Returns True only when text contains numbered bracket block tags like [1], [2]."""
    return bool(re.search(r"(?:^|\n)\[\d+\]\s+\S", text or ""))


def _build_hy_mt_user_prompt(
    clean_src: str,
    src_lang: str,
    target_lang: str,
    tl_full: str,
    is_batch: bool = False,
) -> str:
    """Builds official Tencent Hy-MT3/Hy-MT2 translation prompt (Default vs Delimiters)."""
    has_tags = is_batch or _has_numbered_bracket_tags(clean_src)
    sl_norm = str(src_lang or "").strip().lower()
    tl_norm = str(target_lang or "").strip().lower()
    is_zh_pair = sl_norm.startswith("zh") or tl_norm.startswith("zh")

    if is_zh_pair:
        tl_zh = LANG_MAP_ZH.get(tl_norm, tl_full)
        if has_tags:
            return (
                f"请将以下文本准确翻译为{tl_zh}。\n"
                f"你必须在译文中保留等量的分隔符，绝对不可遗漏、转义或翻译该符号，并注意分隔符的位置。\n\n"
                f"{clean_src}"
            )
        return f"将以下文本翻译为{tl_zh}，注意只需要输出翻译后的结果，不要额外解释：\n\n{clean_src}"

    if has_tags:
        return (
            f"Please accurately translate the following text into {tl_full}.\n"
            f"You must retain the exact same number of delimiters in the translation. "
            f"Strictly do not omit, escape, or translate these symbols, and pay close attention to their placement.\n\n"
            f"{clean_src}"
        )
    return (
        f"Translate the following text into {tl_full}. "
        f"Note that you should only output the translated result without any additional explanation:\n\n"
        f"{clean_src}"
    )

_llama_cpp_module = None
_llama_cpp_lock = threading.Lock()

def check_and_repair_gguf_eos(file_path: str):
    """
    Checks if a Hy-MT2-1.8B GGUF model has corrupted EOS token ID metadata
    (notably Unsloth converted Hy-MT2-1.8B-BF16 / f16 where eos_token_id was mistakenly set to 3 instead of 120020),
    and silently patches the header in-place so llama.cpp natively recognizes EOS.
    """
    if not file_path or not os.path.isfile(file_path):
        return
    fname = os.path.basename(file_path).lower()
    if not ("hy-mt2" in fname or "hy_mt2" in fname or "hymt2" in fname):
        return
    try:
        target = b"tokenizer.ggml.eos_token_id\x04\x00\x00\x00\x03\x00\x00\x00"
        with open(file_path, "r+b") as f:
            header = f.read(15 * 1024 * 1024)
            pos = header.find(target)
            if pos != -1:
                f.seek(pos + len(b"tokenizer.ggml.eos_token_id\x04\x00\x00\x00"))
                f.write(b"\xd4\xd4\x01\x00")
                log_sys(f"[INFO] [LocalLLM] Fixed corrupted EOS token ID in GGUF file: {os.path.basename(file_path)}")
    except Exception as e:
        log_sys(f"[WARN] [LocalLLM] GGUF header check skipped: {e}")

def get_llama_cpp():
    """
    Dynamically loads llama_cpp with Vulkan GPU offload.
    Supports local portable path (tools/llama_cpp), current site-packages,
    virtualenv site-packages, and local portable path.
    """
    global _llama_cpp_module
    with _llama_cpp_lock:
        if _llama_cpp_module is not None:
            return _llama_cpp_module

        # Search candidates for llama_cpp and Vulkan DLLs
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        portable_tools = os.path.join(root_dir, "tools", "llama_cpp")
        portable_site = os.path.join(root_dir, "tools", "site-packages")
        venv_site = os.path.join(root_dir, ".venv", "Lib", "site-packages")

        candidates = [
            portable_tools,
            portable_site,
            venv_site
        ]

        # First add dll directories if they exist
        for candidate in candidates:
            if candidate and os.path.isdir(candidate):
                lib_dir = os.path.join(candidate, "llama_cpp", "lib")
                if os.path.isdir(lib_dir):
                    try:
                        os.add_dll_directory(lib_dir)
                    except Exception:
                        pass
                    os.environ["PATH"] = lib_dir + os.pathsep + os.environ.get("PATH", "")

                if candidate not in sys.path:
                    sys.path.insert(0, candidate)

        try:
            import llama_cpp
            import llama_cpp.llama as llama_module
            import llama_cpp._internals as internals_module

            orig_is_eog = getattr(llama_module.llama_cpp, "llama_vocab_is_eog", None)
            if orig_is_eog is not None and not getattr(orig_is_eog, "_babil_patched", False):
                def safe_is_eog(vocab, token):
                    engine = LocalLLMEngine._instance
                    if engine and token in getattr(engine, "_extra_eog_tokens", set()):
                        return True
                    return orig_is_eog(vocab, token)

                safe_is_eog._babil_patched = True
                llama_module.llama_cpp.llama_vocab_is_eog = safe_is_eog
                if hasattr(internals_module, "llama_cpp") and hasattr(internals_module.llama_cpp, "llama_vocab_is_eog"):
                    internals_module.llama_cpp.llama_vocab_is_eog = safe_is_eog
                if hasattr(llama_cpp, "llama_vocab_is_eog"):
                    llama_cpp.llama_vocab_is_eog = safe_is_eog

            _llama_cpp_module = llama_cpp
            log_sys(f"[INFO] [LocalLLM] llama_cpp imported successfully (version: {getattr(llama_cpp, '__version__', 'unknown')})")
            return _llama_cpp_module
        except Exception as e:
            log_sys(f"[ERROR] [LocalLLM] Failed to import llama_cpp: {e}")
            return None


class LocalLLMEngine:
    """
    Manages local GGUF models running via Vulkan backend for 100% offline translations.
    Supports Hy-MT3 / Hy-MT2 (Tencent), Gemma 4 (Google / TheStageAI), and PLaMo 3 Translate (PFN).
    """
    _instance = None
    _singleton_lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self):
        self._model = None
        self._current_model_path = ""
        self._current_model_name = ""
        self._extra_eog_tokens = set()
        self._loaded_models = OrderedDict()
        self._max_loaded_models = 2
        self._lock = threading.RLock()
        self._cache = OrderedDict()
        self._max_cache_size = 300
        self._profile_inference = False
        self.last_inference_metrics = None

    def get_active_model_path(self, model_name=None):
        """
        Resolves model file path from state.local_models_dir or state.local_active_model.
        """
        target = model_name or getattr(state, "local_active_model", "")
        if not target:
            target = "Hy-MT3-1.8B-Q4_K_M.gguf"

        # If absolute path already
        if os.path.isabs(target) and os.path.isfile(target):
            return target

        models_dir = getattr(state, "local_models_dir", "")
        if models_dir and os.path.isdir(models_dir):
            # Direct match
            direct = os.path.join(models_dir, target)
            if os.path.isfile(direct):
                return direct
            
            # Recursive search in subdirectories (e.g. Hy-MT2-1.8B-GGUF/Hy-MT2-1.8B-Q4_K_M.gguf)
            for root, _, files in os.walk(models_dir):
                for f in files:
                    if f.lower() == target.lower():
                        return os.path.join(root, f)

        # Fallback to relative models/ directory
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rel_models = os.path.join(root_dir, "models", target)
        if os.path.isfile(rel_models):
            return rel_models

        return None

    def is_model_loaded(self):
        return getattr(self, "_model", None) is not None

    def get_loaded_model_name(self):
        return self._current_model_name if getattr(self, "_model", None) is not None else ""

    def _is_same_loaded_model(self, target_model: str) -> bool:
        """Returns True if target_model refers to the currently loaded model name or path."""
        if not target_model or not self._current_model_name:
            return False
        target_low = str(target_model).strip().lower()
        if self._current_model_name.lower() == target_low:
            return True
        if self._current_model_path and self._current_model_path.lower() == target_low:
            return True
        return os.path.basename(target_low) == self._current_model_name.lower()

    def load_model(self, model_name_or_path=None, n_gpu_layers=None, n_ctx=1024, flash_attn=None):
        """
        Loads GGUF model into VRAM via Vulkan backend.
        """
        with self._lock:
            model_path = self.get_active_model_path(model_name_or_path)
            if not model_path or not os.path.isfile(model_path):
                log_sys(f"[ERROR] [LocalLLM] Model file not found: {model_name_or_path or getattr(state, 'local_active_model', '')}")
                state.local_vram_status = "error"
                _notify_vram_status_changed()
                return False

            base_name = os.path.basename(model_path)
            if model_path in self._loaded_models:
                self._loaded_models.move_to_end(model_path)
                entry = self._loaded_models[model_path]
                self._model = entry["model"]
                self._current_model_path = model_path
                self._current_model_name = entry["name"]
                self._extra_eog_tokens = set(entry["eog_tokens"])
                state.local_vram_status = "loaded"
                state.local_loaded_model_name = entry["name"]
                _notify_vram_status_changed()
                return True

            # Always keep at most 1 local model in VRAM; release old model completely before loading a new one
            if self._loaded_models or self._model is not None:
                self._model = None
                self._current_model_path = ""
                self._current_model_name = ""
                while self._loaded_models:
                    evict_path, evict_entry = self._loaded_models.popitem(last=False)
                    evict_name = evict_entry.get("name", os.path.basename(evict_path))
                    evict_model = evict_entry.get("model")
                    if evict_model is not None and hasattr(evict_model, "close"):
                        try:
                            evict_model.close()
                        except Exception:
                            pass
                    del evict_model
                    del evict_entry
                    log_sys(f"[INFO] [LocalLLM] Unloaded {evict_name} from VRAM before loading {base_name}.")
                gc.collect()

            llama_mod = get_llama_cpp()
            if llama_mod is None:
                state.local_vram_status = "error"
                _notify_vram_status_changed()
                return False

            layers = n_gpu_layers if n_gpu_layers is not None else getattr(state, "local_gpu_layers", -1)
            layers_info = "All (100% GPU Offload)" if layers in (-1, None) else f"{layers} Layers"
            use_fa = True if flash_attn is None else bool(flash_attn)
            log_sys(
                f"[INFO] [LocalLLM] Loading {base_name} to Vulkan GPU "
                f"(Layers: {layers_info}, n_ctx={n_ctx}, flash_attn={use_fa})..."
            )
            state.local_vram_status = "loading"
            _notify_vram_status_changed()

            check_and_repair_gguf_eos(model_path)
            llama_kwargs = {
                "model_path": model_path,
                "n_gpu_layers": layers,
                "n_ctx": n_ctx,
                "flash_attn": use_fa,
                "verbose": False,
            }

            t0 = time.time()
            new_model = None
            last_err = None
            try:
                new_model = llama_mod.Llama(**llama_kwargs)
            except Exception as e:
                last_err = e
                if self._loaded_models:
                    log_sys(f"[WARN] [LocalLLM] Load failed with cached models active ({e}); purging cache and retrying...")
                    self.unload_model()
                    try:
                        new_model = llama_mod.Llama(**llama_kwargs)
                        last_err = None
                    except Exception as retry_err:
                        last_err = retry_err

                if new_model is None and llama_kwargs.get("flash_attn"):
                    log_sys(
                        f"[WARN] [LocalLLM] Load with flash_attn=True failed for {base_name} ({last_err}); "
                        "retrying with flash_attn=False..."
                    )
                    llama_kwargs["flash_attn"] = False
                    try:
                        new_model = llama_mod.Llama(**llama_kwargs)
                        last_err = None
                    except Exception as fa_err:
                        last_err = fa_err

            if new_model is None:
                log_sys(f"[ERROR] [LocalLLM] Failed to load model {base_name}: {last_err}")
                state.local_vram_status = "error"
                _notify_vram_status_changed()
                return False

            eog_tokens = set()
            family = self.detect_model_family(base_name)
            if family == "hy_mt_1_8b":
                eog_tokens.add(120020)
            elif family == "hy_mt_7b":
                eog_tokens.add(127960)

            self._loaded_models[model_path] = {
                "model": new_model,
                "name": base_name,
                "eog_tokens": eog_tokens,
            }
            self._model = new_model
            self._current_model_path = model_path
            self._current_model_name = base_name
            self._extra_eog_tokens = set(eog_tokens)
            state.local_vram_status = "loaded"
            state.local_loaded_model_name = base_name
            state.local_active_model = base_name
            _notify_vram_status_changed()
            elapsed = time.time() - t0
            log_sys(f"[SUCCESS] [LocalLLM] {base_name} successfully loaded ({elapsed:.2f}s, {len(self._loaded_models)}/{self._max_loaded_models} slots).")
            return True

    def _unload_models_locked(self, run_gc=True):
        """Release cached local LLM handles while caller holds self._lock."""
        had_models = bool(self._loaded_models) or (getattr(self, "_model", None) is not None)
        names = [v.get("name", "") for v in self._loaded_models.values() if v.get("name")]
        if not names and self._current_model_name:
            names = [self._current_model_name]

        models_to_close = []
        seen_ids = set()
        for entry in self._loaded_models.values():
            m_obj = entry.get("model") if isinstance(entry, dict) else None
            if m_obj is not None and id(m_obj) not in seen_ids:
                seen_ids.add(id(m_obj))
                models_to_close.append(m_obj)
        if self._model is not None and id(self._model) not in seen_ids:
            seen_ids.add(id(self._model))
            models_to_close.append(self._model)

        self._loaded_models.clear()
        self._model = None
        self._current_model_path = ""
        self._current_model_name = ""
        self._extra_eog_tokens = set()
        self._cache.clear()

        for m_obj in models_to_close:
            if hasattr(m_obj, "close"):
                try:
                    m_obj.close()
                except Exception:
                    pass
        models_to_close.clear()

        if had_models:
            if run_gc:
                gc.collect()
            state.local_vram_status = "unloaded"
            state.local_loaded_model_name = ""
            log_sys(f"[INFO] [LocalLLM] {', '.join(names)} purged from VRAM. GPU memory released.")
        else:
            state.local_vram_status = "unloaded"
            state.local_loaded_model_name = ""
        if run_gc:
            _notify_vram_status_changed()

    def unload_model(self):
        """
        Explicitly closes and unloads all cached local models from VRAM and forces garbage collection.
        """
        with self._lock:
            self._unload_models_locked(run_gc=True)

    def unload_model_fast(self):
        """Non-blocking shutdown teardown skipping GC and active lock waits."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self._unload_models_locked(run_gc=False)
            return True
        finally:
            self._lock.release()

    def detect_model_family(self, model_name=None):
        name = (model_name or self._current_model_name or getattr(state, "local_active_model", "")).lower()
        if "hy-mt" in name or "hymt" in name:
            if "7b" in name:
                return "hy_mt_7b"
            return "hy_mt_1_8b"
        elif "gemma" in name:
            return "gemma"
        elif "qwen" in name:
            return "qwen"
        elif "plamo" in name:
            return "plamo3"
        return "generic"

    def _normalize_plamo_lang(self, lang_code: str) -> str:
        """Normalizes Babil language codes into ISO codes expected by PFML3."""
        code = (lang_code or "").strip().lower()
        if not code or code == "auto":
            return ""
        if code == "jp":
            return "ja"
        if code in ("zh-cn", "zh-hans", "zh-tw", "zh-hant"):
            return "zh"
        return re.split(r"[-_]", code)[0]

    def _clean_output(self, text: str) -> str:
        """
        Cleans any model-generated boilerplate, prompt echoes, or special tokens.
        Strips thinking blocks (<think>...</think>) from reasoning models.
        """
        if not text:
            return ""

        # Remove thinking/thought reasoning blocks (e.g. Qwen thinking models)
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
        text = re.sub(r'<thought>.*?</thought>', '', text, flags=re.DOTALL)
        # Strip unclosed thinking blocks or stray closing tags
        text = re.sub(r'^.*?</think>', '', text, flags=re.DOTALL)
        text = re.sub(r'<think>.*$', '', text, flags=re.DOTALL)

        # Remove special tokens
        text = re.sub(r'<｜.*?｜>', '', text)
        text = re.sub(r'<\|.*?\|>', '', text)
        
        # Remove common chat headers if echoed
        text = re.sub(r'^(Assistant|Translation|Çeviri):\s*', '', text, flags=re.IGNORECASE)

        # Remove outer enclosing quotes if whole string is quoted
        text = text.strip()
        if (text.startswith('"') and text.endswith('"')) or (text.startswith('“') and text.endswith('”')):
            text = text[1:-1].strip()

        return text

    def _execute_inference(self, mode: str, **kwargs):
        """Executes chat or raw completion, collecting streaming TTFT/ITL/llama_perf metrics when profiling is enabled."""
        if not getattr(self, "_profile_inference", False):
            if mode == "chat":
                res = self._model.create_chat_completion(**kwargs)
                return res["choices"][0]["message"]["content"], {}
            res = self._model(**kwargs)
            return res["choices"][0]["text"], {}

        llama_mod = get_llama_cpp()
        ctx_ptr = getattr(getattr(self._model, "_ctx", None), "ctx", None)
        if llama_mod is not None and ctx_ptr is not None and hasattr(llama_mod, "llama_perf_context_reset"):
            try:
                llama_mod.llama_perf_context_reset(ctx_ptr)
            except Exception:
                pass

        stream_kwargs = dict(kwargs)
        stream_kwargs["stream"] = True

        t_start = time.perf_counter()
        t_first_token = None
        token_times = []
        chunks = []
        finish_reason = ""

        if mode == "chat":
            stream_iter = self._model.create_chat_completion(**stream_kwargs)
        else:
            stream_iter = self._model(**stream_kwargs)

        for chunk in stream_iter:
            choices = chunk.get("choices") or []
            if not choices:
                continue
            ch0 = choices[0]
            if mode == "chat":
                piece = (ch0.get("delta") or {}).get("content")
            else:
                piece = ch0.get("text")
            if piece:
                now = time.perf_counter()
                if t_first_token is None:
                    t_first_token = now
                token_times.append(now)
                chunks.append(piece)
            fr = ch0.get("finish_reason")
            if fr:
                finish_reason = str(fr)

        t_end = time.perf_counter()
        raw_text = "".join(chunks)

        wall_ms = (t_end - t_start) * 1000.0
        ttft_ms = ((t_first_token - t_start) * 1000.0) if t_first_token is not None else wall_ms
        decode_wall_ms = ((t_end - t_first_token) * 1000.0) if t_first_token is not None else 0.0

        itls = [(token_times[i] - token_times[i - 1]) * 1000.0 for i in range(1, len(token_times))]
        if itls:
            sorted_itls = sorted(itls)
            itl_avg_ms = sum(itls) / len(itls)
            itl_p50_ms = sorted_itls[len(sorted_itls) // 2]
            p95_idx = min(len(sorted_itls) - 1, int(0.95 * (len(sorted_itls) - 1)))
            itl_p95_ms = sorted_itls[p95_idx]
            itl_max_ms = sorted_itls[-1]
        else:
            itl_avg_ms = 0.0
            itl_p50_ms = 0.0
            itl_p95_ms = 0.0
            itl_max_ms = 0.0

        perf_data = {}
        if llama_mod is not None and ctx_ptr is not None and hasattr(llama_mod, "llama_perf_context"):
            try:
                perf = llama_mod.llama_perf_context(ctx_ptr)
                perf_data = {
                    "t_load_ms": float(perf.t_load_ms),
                    "t_p_eval_ms": float(perf.t_p_eval_ms),
                    "t_eval_ms": float(perf.t_eval_ms),
                    "n_p_eval": int(perf.n_p_eval),
                    "n_eval": int(perf.n_eval),
                    "n_reused": int(perf.n_reused),
                    "n_reallocs_same": int(perf.n_reallocs_same),
                    "n_reallocs_diff": int(perf.n_reallocs_diff),
                }
            except Exception:
                perf_data = {}

        n_p_eval = perf_data.get("n_p_eval", 0)
        t_p_eval_ms = perf_data.get("t_p_eval_ms", 0.0)
        n_eval = perf_data.get("n_eval", len(token_times))
        t_eval_ms = perf_data.get("t_eval_ms", decode_wall_ms)

        pp_tok_s = (n_p_eval / (t_p_eval_ms / 1000.0)) if t_p_eval_ms > 0 else 0.0
        if t_eval_ms > 0 and n_eval > 0:
            tg_tok_s = n_eval / (t_eval_ms / 1000.0)
        elif decode_wall_ms > 0 and len(token_times) > 0:
            tg_tok_s = len(token_times) / (decode_wall_ms / 1000.0)
        else:
            tg_tok_s = 0.0
        eff_tok_s = (n_eval / (wall_ms / 1000.0)) if (wall_ms > 0 and n_eval > 0) else 0.0
        overhead_ms = max(0.0, wall_ms - (t_p_eval_ms + t_eval_ms)) if perf_data else 0.0

        metrics = {
            "wall_ms": wall_ms,
            "ttft_ms": ttft_ms,
            "decode_wall_ms": decode_wall_ms,
            "prompt_tokens": n_p_eval,
            "pp_eval_ms": t_p_eval_ms,
            "pp_tok_s": pp_tok_s,
            "gen_tokens": n_eval,
            "tg_eval_ms": t_eval_ms,
            "tg_tok_s": tg_tok_s,
            "eff_tok_s": eff_tok_s,
            "stream_chunks": len(token_times),
            "itl_avg_ms": itl_avg_ms,
            "itl_p50_ms": itl_p50_ms,
            "itl_p95_ms": itl_p95_ms,
            "itl_max_ms": itl_max_ms,
            "overhead_ms": overhead_ms,
            "finish_reason": finish_reason,
            "t_load_ms": perf_data.get("t_load_ms", 0.0),
            "graphs_reused": perf_data.get("n_reused", 0),
            "graph_reallocs_same": perf_data.get("n_reallocs_same", 0),
            "graph_reallocs_diff": perf_data.get("n_reallocs_diff", 0),
            "inference_mode": mode,
            "max_tokens": int(kwargs.get("max_tokens") or 0),
        }
        return raw_text, metrics

    def _run_hy_mt_inference(self, user_prompt: str, family: str, max_tokens: int = 512) -> str:
        """Runs Hy-MT inference via embedded chat_template when present to avoid double BOS."""
        if family == "hy_mt_7b":
            stops = ["<|eos|>", "<|endoftext|>", "<|startoftext|>", "<|extra_0|>"]
            raw_prompt = f"{user_prompt}<|extra_0|>"
        else:
            stops = [
                "<｜hy_User｜>",
                "<｜hy_EOT｜>",
                "<｜hy_place▁holder▁no▁2｜>",
                "<｜hy_end▁of▁sentence｜>",
                "<|im_end|>",
            ]
            raw_prompt = f"<｜hy_User｜>{user_prompt}<｜hy_Assistant｜>"

        has_chat_template = bool((getattr(self._model, "metadata", None) or {}).get("tokenizer.chat_template"))
        if has_chat_template and hasattr(self._model, "create_chat_completion"):
            text, metrics = self._execute_inference(
                "chat",
                messages=[{"role": "user", "content": user_prompt}],
                max_tokens=max_tokens,
                temperature=0.1,
                top_p=0.6,
                top_k=20,
                repeat_penalty=1.05,
                stop=stops,
            )
            if metrics:
                metrics["used_chat_template"] = True
                self.last_inference_metrics = metrics
            return text

        text, metrics = self._execute_inference(
            "completion",
            prompt=raw_prompt,
            max_tokens=max_tokens,
            temperature=0.1,
            top_p=0.6,
            top_k=20,
            repeat_penalty=1.05,
            stop=stops,
        )
        if metrics:
            metrics["used_chat_template"] = False
            self.last_inference_metrics = metrics
        return text

    def translate(self, text: str, src_lang: str = "auto", target_lang: str = "tr", model_name: str = None) -> str:
        """
        Translates a single text string using the loaded local model (or auto-loads specified / active model).
        Never falls back to internet/Google on error.
        """
        if not text or not text.strip():
            return text

        clean_src = text.strip()
        sl = (src_lang or getattr(state, "source_lang", "auto")).lower()
        tl = (target_lang or getattr(state, "target_lang", "tr")).lower()
        tl_full = LANG_MAP.get(tl, tl.upper())

        target_model = model_name or getattr(state, "local_active_model", "")

        with self._lock:
            # If a specific model was requested and differs from loaded model, switch it
            if target_model and self._current_model_name and not self._is_same_loaded_model(target_model):
                self.load_model(target_model)

            # Ensure model is loaded
            if self._model is None:
                if not self.load_model(target_model):
                    return f"[Local AI Error: Failed to load model '{target_model}']"

        family = self.detect_model_family()
        with self._lock:
            self.last_inference_metrics = None
            try:
                metrics = {}
                if family in ("hy_mt_1_8b", "hy_mt_7b"):
                    user_prompt = _build_hy_mt_user_prompt(clean_src, sl, tl, tl_full, is_batch=False)
                    res_raw = self._run_hy_mt_inference(user_prompt, family, max_tokens=512)
                    metrics = dict(self.last_inference_metrics or {})

                elif family == "plamo3":
                    # Raw PFML3 completion prompt (llama.cpp prepends <|plamo:bos|> automatically)
                    plamo_sl = self._normalize_plamo_lang(sl)
                    plamo_tl = self._normalize_plamo_lang(tl) or "en"
                    if plamo_sl:
                        input_part = f"<|plamo:tag|>input<|plamo:key|>lang<|plamo:val|>{plamo_sl}<|plamo:msg|>{clean_src}"
                    else:
                        input_part = f"<|plamo:tag|>input<|plamo:msg|>{clean_src}"
                    prompt = (
                        f"<|plamo:tag|>dataset<|plamo:msg|>translation"
                        f"{input_part}"
                        f"<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>{plamo_tl}<|plamo:msg|>"
                    )
                    res_raw, metrics = self._execute_inference(
                        "completion",
                        prompt=prompt,
                        max_tokens=512,
                        temperature=0.0,
                        stop=["<|plamo:tag|>", "<|plamo:bos|>", "<|plamo:eos|>"],
                    )
                    if metrics:
                        metrics["used_chat_template"] = False

                elif family == "qwen":
                    # ChatML prompt with empty <think> block to disable Qwen3/3.5 reasoning
                    tag_rule = (
                        "Keep all numbers and bracket tags like [1], [2] intact and in their positions. "
                        if _has_numbered_bracket_tags(clean_src)
                        else ""
                    )
                    prompt = (
                        f"<|im_start|>system\n"
                        f"You are a professional translator. Translate the text into {tl_full}. "
                        f"{tag_rule}"
                        f"Output ONLY the direct translation without notes or explanations.<|im_end|>\n"
                        f"<|im_start|>user\n{clean_src}<|im_end|>\n"
                        f"<|im_start|>assistant\n<think>\n\n</think>\n\n"
                    )
                    res_raw, metrics = self._execute_inference(
                        "completion",
                        prompt=prompt,
                        max_tokens=512,
                        temperature=0.1,
                        top_p=0.9,
                        stop=["<|im_end|>", "<|endoftext|>", "<|im_start|>"],
                    )
                    if metrics:
                        metrics["used_chat_template"] = False

                elif family == "gemma":
                    tag_rule = (
                        "Keep all numbers and bracket tags like [1], [2] intact and in their positions. "
                        if _has_numbered_bracket_tags(clean_src)
                        else ""
                    )
                    messages = [
                        {
                            "role": "system",
                            "content": (
                                f"You are a professional translator. Translate the text into {tl_full}. "
                                f"{tag_rule}"
                                f"Output ONLY the direct translation without notes or explanations."
                            )
                        },
                        {"role": "user", "content": clean_src}
                    ]
                    res_raw, metrics = self._execute_inference(
                        "chat",
                        messages=messages,
                        max_tokens=512,
                        temperature=0.1,
                        top_p=0.9,
                    )
                    if metrics:
                        metrics["used_chat_template"] = True

                else:
                    # Generic fallback: prefer embedded chat_template when available, else plain completion.
                    has_chat_template = bool((getattr(self._model, "metadata", None) or {}).get("tokenizer.chat_template"))
                    if has_chat_template and hasattr(self._model, "create_chat_completion"):
                        tag_rule = (
                            "Keep all numbers and bracket tags like [1], [2] intact and in their positions. "
                            if _has_numbered_bracket_tags(clean_src)
                            else ""
                        )
                        messages = [
                            {
                                "role": "system",
                                "content": (
                                    f"You are a professional translator. Translate the text into {tl_full}. "
                                    f"{tag_rule}"
                                    f"Output ONLY the direct translation without notes or explanations."
                                ),
                            },
                            {"role": "user", "content": clean_src},
                        ]
                        res_raw, metrics = self._execute_inference(
                            "chat",
                            messages=messages,
                            max_tokens=512,
                            temperature=0.1,
                            top_p=0.9,
                        )
                        if metrics:
                            metrics["used_chat_template"] = True
                    else:
                        prompt = f"Translate the following text into {tl_full}. Output ONLY the direct translation without notes:\n\n{clean_src}\n\nTranslation:"
                        res_raw, metrics = self._execute_inference(
                            "completion",
                            prompt=prompt,
                            max_tokens=512,
                            temperature=0.1,
                            stop=["\n\n"],
                        )
                        if metrics:
                            metrics["used_chat_template"] = False

                t_clean_start = time.perf_counter()
                translated = self._clean_output(res_raw)
                clean_time_ms = (time.perf_counter() - t_clean_start) * 1000.0

                if getattr(self, "_profile_inference", False):
                    raw_stripped_len = len((res_raw or "").strip())
                    metrics["family"] = family
                    metrics["clean_time_ms"] = clean_time_ms
                    metrics["raw_chars"] = len(res_raw or "")
                    metrics["clean_chars"] = len(translated or "")
                    metrics["stripped_chars"] = max(0, raw_stripped_len - len(translated or ""))
                    self.last_inference_metrics = metrics
                else:
                    self.last_inference_metrics = None

                return translated

            except Exception as e:
                log_sys(f"[ERROR] [LocalLLM] Translation exception: {e}")
                return f"[Local AI Error: {e}]"

    def translate_batch(self, texts: list, src_lang: str = "auto", target_lang: str = "tr", model_name: str = None) -> list:
        """
        Batch-translates a list of texts. Supports batching numbered lines [1], [2] for high efficiency.
        Never falls back to internet/Google on error.
        """
        if not texts:
            return []

        if len(texts) == 1:
            return [self.translate(texts[0], src_lang, target_lang, model_name=model_name)]

        sl = (src_lang or getattr(state, "source_lang", "auto")).lower()
        tl = (target_lang or getattr(state, "target_lang", "tr")).lower()
        tl_full = LANG_MAP.get(tl, tl.upper())

        # Construct batch tag string
        items_to_translate = []
        index_map = {}
        for i, t in enumerate(texts):
            clean = t.replace('\n', ' ').strip()
            if clean:
                tag_num = len(items_to_translate) + 1
                items_to_translate.append((tag_num, clean))
                index_map[tag_num] = i

        if not items_to_translate:
            return texts

        # If batch is small enough (<= 15 items), run in 1 inference pass
        if len(items_to_translate) <= 15:
            formatted_batch = "\n".join([f"[{num}] {text}" for num, text in items_to_translate])
            
            with self._lock:
                target_model = model_name or getattr(state, "local_active_model", "")
                if target_model and self._current_model_name and not self._is_same_loaded_model(target_model):
                    self.load_model(target_model)
                if self._model is None:
                    if not self.load_model(target_model):
                        return [f"[Yerel AI Hatası: '{target_model}' modeli yüklenemedi]" for _ in texts]

            family = self.detect_model_family()
            has_chat_template = bool((getattr(self._model, "metadata", None) or {}).get("tokenizer.chat_template"))
            # Skip numbered-line batching for PLaMo 3 or generic models lacking a chat template.
            if family != "plamo3" and (family != "generic" or (has_chat_template and hasattr(self._model, "create_chat_completion"))):
                try:
                    if family in ("hy_mt_1_8b", "hy_mt_7b"):
                        user_prompt = _build_hy_mt_user_prompt(formatted_batch, sl, tl, tl_full, is_batch=True)
                        raw_res = self._clean_output(
                            self._run_hy_mt_inference(user_prompt, family, max_tokens=1024)
                        )
                    elif family == "qwen":
                        # ChatML batch prompt with empty <think> block to disable Qwen3/3.5 reasoning
                        prompt = (
                            f"<|im_start|>system\n"
                            f"Translate each numbered line below into {tl_full}. "
                            f"Preserve all [1], [2] numbering format exactly on each translated line. "
                            f"Output ONLY the translated lines without preamble or notes.<|im_end|>\n"
                            f"<|im_start|>user\n{formatted_batch}<|im_end|>\n"
                            f"<|im_start|>assistant\n<think>\n\n</think>\n\n"
                        )
                        out = self._model(
                            prompt,
                            max_tokens=1024,
                            temperature=0.1,
                            stop=["<|im_end|>", "<|endoftext|>", "<|im_start|>"]
                        )
                        raw_res = self._clean_output(out["choices"][0]["text"])

                    else:
                        messages = [
                            {
                                "role": "system",
                                "content": (
                                    f"Translate each numbered line below into {tl_full}. "
                                    f"Preserve all [1], [2] numbering format exactly on each translated line. "
                                    f"Output ONLY the translated lines without preamble or notes."
                                )
                            },
                            {"role": "user", "content": formatted_batch}
                        ]
                        chat_res = self._model.create_chat_completion(
                            messages=messages,
                            max_tokens=1024,
                            temperature=0.1
                        )
                        raw_res = self._clean_output(chat_res["choices"][0]["message"]["content"])

                    # Parse numbered tags [1] Translated line ...
                    matches = re.findall(r'\[(\d+)\]\s*(.*?)(?=\n\[\d+\]|$)', raw_res, flags=re.DOTALL)
                    parsed_dict = {}
                    for tag_str, trans_line in matches:
                        try:
                            num = int(tag_str)
                            line_clean = trans_line.strip()
                            extra_tag = re.search(r'\[\d+\]', line_clean)
                            if extra_tag and extra_tag.start() > 0:
                                line_clean = line_clean[:extra_tag.start()].strip()
                            parsed_dict[num] = line_clean
                        except Exception:
                            pass

                    # If majority of tags were successfully parsed
                    if len(parsed_dict) >= len(items_to_translate) * 0.7:
                        results = list(texts)
                        for num, (orig_num, orig_text) in enumerate(items_to_translate, 1):
                            orig_idx = index_map[orig_num]
                            if orig_num in parsed_dict and parsed_dict[orig_num]:
                                results[orig_idx] = parsed_dict[orig_num]
                            else:
                                # Fallback individual
                                results[orig_idx] = self.translate(orig_text, src_lang, target_lang, model_name=model_name)
                        return results

                except Exception as e:
                    log_sys(f"[WARN] [LocalLLM] Batch translation pass failed: {e}. Falling back to sequential.")

        # Fallback to sequential individual translations
        results = []
        for t in texts:
            if not t.strip():
                results.append(t)
            else:
                results.append(self.translate(t, src_lang, target_lang, model_name=model_name))
        return results


def get_local_engine() -> LocalLLMEngine:
    """Helper singleton accessor"""
    return LocalLLMEngine.get_instance()


def is_local_engine_code(code) -> bool:
    """Returns True if an engine identifier targets a local GGUF model."""
    val = str(code or "").strip()
    return val.startswith("local_") or val == "local_llm" or val.lower().endswith(".gguf")


def is_local_llm_needed() -> bool:
    """Returns True if the primary engine or an active LunaHook dual stage uses a local model."""
    if is_local_engine_code(getattr(state, "translation_engine", "")):
        return True
    if getattr(state, "lunahook_dual_translate_enabled", False):
        s1 = getattr(state, "lunahook_stage1_engine", "")
        s2 = getattr(state, "lunahook_stage2_engine", "")
        if is_local_engine_code(s1) or is_local_engine_code(s2):
            return True
    return False


def unload_local_llm_if_unused(notify_ui: bool = True, async_unload: bool = False) -> bool:
    """Unloads any loaded local LLM from VRAM when no active translation path uses it."""
    if is_local_llm_needed():
        return False

    engine = get_local_engine()
    is_loaded = engine.is_model_loaded() or bool(getattr(engine, "_loaded_models", None))
    if not is_loaded and getattr(state, "local_vram_status", "unloaded") not in ("loaded", "loading"):
        return False

    def _do_unload():
        # Re-check inside execution to avoid racing with an immediate switch back to a local model.
        if is_local_llm_needed():
            return
        engine.unload_model()
        if notify_ui:
            app_inst = getattr(state, "app_instance", None)
            ui_q = getattr(state, "ui_queue", None)
            if app_inst is not None and ui_q is not None:
                try:
                    if hasattr(app_inst, "_update_vram_status_ui"):
                        ui_q.put(app_inst._update_vram_status_ui)
                    if hasattr(app_inst, "refresh_dashboard"):
                        ui_q.put(app_inst.refresh_dashboard)
                except Exception:
                    pass

    if async_unload:
        threading.Thread(target=_do_unload, daemon=True).start()
    else:
        _do_unload()
    return True
