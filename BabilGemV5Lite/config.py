import os
import sys
import json
import state
from core.logger import log_sys

def get_writable_dir():
    """
    Returns the portable application base directory (where the .exe or project resides).
    Ensures 100% self-contained portable execution without touching AppData.
    """
    if getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS"):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(get_writable_dir(), "ocr_config.json")
_VIRTUAL_TEST_CONFIG_FILE = None


def _normalize_excluded_key_token(k) -> str:
    """Normalize excluded key names without decomposing Turkish dotted capital I."""
    return str(k).strip().replace("İ", "i").lower().replace("\u0307", "")


def _resolve_active_config_file():
    """Returns a virtual temp config path when running under test runners to protect user settings."""
    override = os.environ.get("BABIL_TEST_CONFIG")
    if override:
        return override
    if "unittest" in sys.modules or "pytest" in sys.modules:
        global _VIRTUAL_TEST_CONFIG_FILE
        if _VIRTUAL_TEST_CONFIG_FILE is None:
            import tempfile
            import shutil
            import atexit
            tmp_dir = tempfile.mkdtemp(prefix="babil_virtual_cfg_")
            virt_path = os.path.join(tmp_dir, "ocr_config.json")
            for candidate in (CONFIG_FILE, os.path.join(get_writable_dir(), "default_ocr_config.json")):
                if os.path.exists(candidate):
                    try:
                        shutil.copy2(candidate, virt_path)
                        break
                    except Exception:
                        pass
            _VIRTUAL_TEST_CONFIG_FILE = virt_path
            atexit.register(shutil.rmtree, tmp_dir, ignore_errors=True)
        return _VIRTUAL_TEST_CONFIG_FILE
    return CONFIG_FILE


def build_config_dict():
    """Return the complete serializable configuration snapshot derived from state."""
    current_profiles = getattr(state, "profiles", {})
    saved_hooks = getattr(state, "lunahook_saved_hooks", getattr(state, "textractor_saved_hooks", {}))
    send_to_box = getattr(state, "lunahook_send_to_box", getattr(state, "textractor_send_to_box", True))
    auto_reconnect = getattr(state, "lunahook_auto_reconnect", getattr(state, "textractor_auto_reconnect", True))
    selected_proc = getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", ""))
    selected_exe = getattr(state, "lunahook_selected_exe", getattr(state, "textractor_selected_exe", ""))

    return {
        "global_binds": dict(getattr(state, "global_binds", {})),
        "profiles": current_profiles,
        "last_profile": getattr(state, "current_profile_id", "1"),
        "auto_hide_enabled": bool(getattr(state, "auto_hide_enabled", False)),
        "auto_hide_delay": float(getattr(state, "auto_hide_delay", 1.5)),
        "inpaint_engine": getattr(state, "inpaint_engine", "manga_aot"),
        "use_cv2_inpaint": bool(getattr(state, "use_cv2_inpaint", True)),
        "bg_clean_enabled": bool(getattr(state, "bg_clean_enabled", False)),
        "bg_ocr_interval": float(getattr(state, "bg_ocr_interval", 1.0)),
        "cv2_cache_enabled": bool(getattr(state, "cv2_cache_enabled", False)),
        "cv2_cache_interval": float(getattr(state, "cv2_cache_interval", 1.0)),
        "live_subtitle_mode": bool(getattr(state, "live_subtitle_mode", False)),
        "live_inpaint_mode": bool(getattr(state, "live_inpaint_mode", False)),
        "live_ocr_interval": float(getattr(state, "live_ocr_interval", 0.1)),
        "word_learning_enabled": bool(getattr(state, "word_learning_enabled", False)),
        "target_word_block_keyboard": bool(getattr(state, "target_word_block_keyboard", False)),
        "target_word_excluded_keys": list(getattr(state, "target_word_excluded_keys", ["w", "a", "s", "d"])),
        "word_learning_interval": float(getattr(state, "word_learning_interval", 5.0)),
        "in_game_word_translate": bool(getattr(state, "in_game_word_translate", False)),
        "word_overlay_delay": float(getattr(state, "word_overlay_delay", 1.5)),
        "notification_overlay_delay": float(getattr(state, "notification_overlay_delay", 1.5)),
        "target_word_debounce_delay": float(getattr(state, "target_word_debounce_delay", 0.4)),
        "live_subtitle_keep_alive": float(getattr(state, "live_subtitle_keep_alive", 1.5)),
        "live_subtitle_text_color": getattr(state, "live_subtitle_text_color", "Yellow"),
        "live_subtitle_bg_color": getattr(state, "live_subtitle_bg_color", "Black"),
        "live_subtitle_font_stroke": bool(getattr(state, "live_subtitle_font_stroke", True)),
        "live_sub_geom": list(getattr(state, "live_sub_geom", [560, 800, 800, 120])),
        "live_sub_bg_mode": getattr(state, "live_sub_bg_mode", "Semi-Transparent"),
        "live_sub_border_color": getattr(state, "live_sub_border_color", "#ffffff"),
        "live_sub_box_style": getattr(state, "live_sub_box_style", "Brackets"),
        "live_subtitle_font_size": int(getattr(state, "live_subtitle_font_size", 20)),
        "live_sub_keep_visible": bool(getattr(state, "live_sub_keep_visible", False)),
        "live_sub_tsuki_mode": bool(getattr(state, "live_sub_tsuki_mode", False)),
        "chrome_path": getattr(state, "chrome_path", ""),
        "auto_start_chrome": bool(getattr(state, "auto_start_chrome", False)),
        "chrome_daemon_mode": bool(getattr(state, "chrome_daemon_mode", True)),
        "translation_engine": getattr(state, "translation_engine", "google_api"),
        "source_lang": getattr(state, "source_lang", "en"),
        "target_lang": getattr(state, "target_lang", "tr"),
        "app_language": getattr(state, "app_language", "tr"),
        "enable_mouse_wheel_adjust": bool(getattr(state, "enable_mouse_wheel_adjust", False)),
        "theme_branch": getattr(state, "theme_branch", "dark"),
        "theme_preset": getattr(state, "theme_preset", "default_dark"),
        "custom_dark_colors": dict(getattr(state, "custom_dark_colors", {})),
        "custom_light_colors": dict(getattr(state, "custom_light_colors", {})),
        "saved_custom_themes": list(getattr(state, "saved_custom_themes", [])),
        "theme_auto_harmony": bool(getattr(state, "theme_auto_harmony", True)),
        "ocr_engine": getattr(state, "ocr_engine", "rapidocr"),
        "ocr_model_tier": getattr(state, "ocr_model_tier", "medium"),
        "rapidocr_fast_mode": bool(getattr(state, "rapidocr_fast_mode", True)),
        "smart_bg_filter_enabled": bool(getattr(state, "smart_bg_filter_enabled", True)),
        "filter_vertical_signs": bool(getattr(state, "filter_vertical_signs", True)),
        "placement_mode": getattr(state, "placement_mode", "Dialogue Box"),
        "custom_multiplier": float(getattr(state, "custom_multiplier", 0.45)),
        "custom_break_ratio": float(getattr(state, "custom_break_ratio", 2.2)),
        "trans_font_stroke": bool(getattr(state, "trans_font_stroke", True)),
        "trans_stroke_width": int(getattr(state, "trans_stroke_width", 1)),
        "trans_stroke_color": getattr(state, "trans_stroke_color", "#0a0a0a"),
        "trans_text_color": getattr(state, "trans_text_color", "#ffffff"),
        "text_font_family": getattr(state, "text_font_family", "Default"),
        "text_font_bold": bool(getattr(state, "text_font_bold", False)),
        "text_font_size": int(getattr(state, "text_font_size", 28)),
        "inpaint_font_size": int(getattr(state, "inpaint_font_size", 22)),
        "inpaint_font_size_auto": bool(getattr(state, "inpaint_font_size_auto", True)),
        "text_color": getattr(state, "text_color", "#ffffff"),
        "text_outline_enabled": bool(getattr(state, "text_outline_enabled", True)),
        "text_outline_width": int(getattr(state, "text_outline_width", 2)),
        "text_outline_color": getattr(state, "text_outline_color", "#000000"),
        "favorite_fonts": list(getattr(state, "favorite_fonts", [])),
        "screenshot_format": getattr(state, "screenshot_format", "webp_lossless"),
        "screenshot_quality": int(getattr(state, "screenshot_quality", 95)),
        "screenshot_cg_mode_enabled": bool(getattr(state, "screenshot_cg_mode_enabled", True)),
        "screenshot_cg_format": getattr(state, "screenshot_cg_format", "webp_lossless"),
        "screenshot_cg_quality": int(getattr(state, "screenshot_cg_quality", 90)),
        "screenshot_cg_min_chars": int(getattr(state, "screenshot_cg_min_chars", 10)),
        "screenshot_save_dir": getattr(state, "screenshot_save_dir", ""),
        "screenshot_raw_save_dir": getattr(state, "screenshot_raw_save_dir", ""),
        "screenshot_processed_save_dir": getattr(state, "screenshot_processed_save_dir", ""),
        "screenshot_webp_method": int(getattr(state, "screenshot_webp_method", 6)),
        "screenshot_avif_speed": int(getattr(state, "screenshot_avif_speed", 8)),
        "screenshot_jxl_effort": int(getattr(state, "screenshot_jxl_effort", 7)),
        "screenshot_png_compress_level": int(getattr(state, "screenshot_png_compress_level", 6)),
        "screenshot_cg_webp_method": int(getattr(state, "screenshot_cg_webp_method", 6)),
        "screenshot_cg_avif_speed": int(getattr(state, "screenshot_cg_avif_speed", 8)),
        "screenshot_cg_jxl_effort": int(getattr(state, "screenshot_cg_jxl_effort", 7)),
        "screenshot_cg_png_compress_level": int(getattr(state, "screenshot_cg_png_compress_level", 6)),
        "anime4k_enabled": bool(getattr(state, "anime4k_enabled", False)),
        "anime4k_mode": getattr(state, "anime4k_mode", "M"),
        "anime4k_scale_factor": float(getattr(state, "anime4k_scale_factor", 2.0)),
        "anime4k_screenshot_upscale": bool(getattr(state, "anime4k_screenshot_upscale", True)),
        "anime4k_prefer_gpu": bool(getattr(state, "anime4k_prefer_gpu", True)),
        "anime4k_target_title": getattr(state, "anime4k_target_title", ""),
        "anime4k_model": getattr(state, "anime4k_model", "cunny2-4x24"),
        "anime4k_fill_screen": bool(getattr(state, "anime4k_fill_screen", True)),
        "anime4k_fps_limit": int(getattr(state, "anime4k_fps_limit", 0)),
        "upscale_profile": getattr(state, "upscale_profile", "good"),
        "upscale_engine_mode": getattr(state, "upscale_engine_mode", "auto"),
        "upscale_cunny_denoise": bool(getattr(state, "upscale_cunny_denoise", False)),
        "upscale_anime4k_480p": bool(getattr(state, "upscale_anime4k_480p", False)),
        "upscale_scaleforce_2x": bool(getattr(state, "upscale_scaleforce_2x", False)),
        "upscale_resampler": getattr(state, "upscale_resampler", "lanczos"),
        "upscale_cas_enabled": bool(getattr(state, "upscale_cas_enabled", False)),
        "upscale_cas_sharpness": float(getattr(state, "upscale_cas_sharpness", 0.35)),
        "lunahook_mode": bool(getattr(state, "lunahook_mode", False)),
        "textractor_mode": bool(getattr(state, "textractor_mode", False)),
        "lunahook_saved_hooks": saved_hooks,
        "lunahook_send_to_box": bool(send_to_box),
        "lunahook_auto_reconnect": bool(auto_reconnect),
        "lunahook_selected_process": selected_proc,
        "lunahook_selected_exe": selected_exe,
        "lunahook_flush_delay": int(getattr(state, "lunahook_flush_delay", 250)),
        "lunahook_box_style": getattr(state, "lunahook_box_style", "Obsidian"),
        "lunahook_box_opacity": int(getattr(state, "lunahook_box_opacity", 78)),
        "lunahook_box_accent": getattr(state, "lunahook_box_accent", "#00e5ff"),
        "lunahook_box_geom": list(getattr(state, "lunahook_box_geom", [560, 800, 800, 130])),
        "lunahook_box_font_size": int(getattr(state, "lunahook_box_font_size", 22)),
        "lunahook_box_text_color": getattr(state, "lunahook_box_text_color", "White"),
        "lunahook_box_font_stroke": bool(getattr(state, "lunahook_box_font_stroke", True)),
        "active_box_type": getattr(state, "active_box_type", "luna"),
        "textractor_saved_hooks": saved_hooks,
        "textractor_send_to_box": bool(send_to_box),
        "textractor_auto_reconnect": bool(auto_reconnect),
        "textractor_selected_process": selected_proc,
        "textractor_selected_exe": selected_exe,
        "lunahook_regex_enabled": bool(getattr(state, "lunahook_regex_enabled", True)),
        "lunahook_regex_filters": list(getattr(state, "lunahook_regex_filters", [])),
        "lunahook_dual_translate_enabled": bool(getattr(state, "lunahook_dual_translate_enabled", False)),
        "lunahook_dual_mode": getattr(state, "lunahook_dual_mode", "manual"),
        "lunahook_stage1_src": getattr(state, "lunahook_stage1_src", "ja"),
        "lunahook_stage1_tgt": getattr(state, "lunahook_stage1_tgt", "en"),
        "lunahook_stage1_engine": getattr(state, "lunahook_stage1_engine", "google_api"),
        "lunahook_stage2_src": getattr(state, "lunahook_stage2_src", "en"),
        "lunahook_stage2_tgt": getattr(state, "lunahook_stage2_tgt", "tr"),
        "lunahook_stage2_engine": getattr(state, "lunahook_stage2_engine", "google_api"),
        "lunahook_render_mode": getattr(state, "lunahook_render_mode", "box"),
        "lunahook_auto_hide_on_text": bool(getattr(state, "lunahook_auto_hide_on_text", False)),
        "lunahook_inpaint_region": getattr(state, "lunahook_inpaint_region", None),
        "local_models_dir": getattr(state, "local_models_dir", ""),
        "local_active_model": getattr(state, "local_active_model", "Hy-MT3-1.8B-Q4_K_M.gguf"),
        "local_gpu_layers": int(getattr(state, "local_gpu_layers", -1)),
        "auto_load_local_model": bool(getattr(state, "auto_load_local_model", False)),
        "custom_local_models": list(getattr(state, "custom_local_models", [])),
        "box_overlay_enabled": bool(getattr(state, "box_overlay_enabled", True)),
        "box_overlay_mode": getattr(state, "box_overlay_mode", "bar_bottom"),
        "box_overlay_geom": list(getattr(state, "box_overlay_geom", [560, 760, 800, 160])),
        "box_overlay_locked": bool(getattr(state, "box_overlay_locked", False)),
        "box_overlay_bg_opacity": float(getattr(state, "box_overlay_bg_opacity", 0.78)),
        "box_overlay_text_opacity": float(getattr(state, "box_overlay_text_opacity", 1.0)),
        "box_overlay_font_family": getattr(state, "box_overlay_font_family", "Segoe UI"),
        "box_overlay_font_size": int(getattr(state, "box_overlay_font_size", 22)),
        "box_overlay_bar_visibility": getattr(state, "box_overlay_bar_visibility", "peek_line"),
        "box_overlay_bar_hide_delay_ms": int(getattr(state, "box_overlay_bar_hide_delay_ms", 350)),
        "box_overlay_font_bold": bool(getattr(state, "box_overlay_font_bold", False)),
        "box_overlay_font_stroke": bool(getattr(state, "box_overlay_font_stroke", True)),
        "box_overlay_text_align": getattr(state, "box_overlay_text_align", "center"),
        "box_overlay_text_color": getattr(state, "box_overlay_text_color", ""),
        "box_overlay_stroke_color": getattr(state, "box_overlay_stroke_color", ""),
        "box_overlay_dynamic_expand": bool(getattr(state, "box_overlay_dynamic_expand", True)),
    }


def _coerce_bool(val, default):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    return bool(default)


def _coerce_int(val, lo, hi, default):
    try:
        iv = int(round(float(val)))
        return max(lo, min(hi, iv))
    except (TypeError, ValueError):
        return default


def _coerce_float(val, lo, hi, default):
    try:
        fv = float(val)
        return max(lo, min(hi, fv))
    except (TypeError, ValueError):
        return default


def _coerce_rect4(val, default):
    if isinstance(val, (list, tuple)) and len(val) == 4:
        try:
            return [int(val[0]), int(val[1]), int(val[2]), int(val[3])]
        except (TypeError, ValueError):
            pass
    return list(default) if default is not None else None


def _sanitize_saved_custom_themes(raw_list):
    """Sanitize persisted custom theme records without losing user color tokens."""
    if not isinstance(raw_list, list):
        return []
    out = []
    seen_ids = set()
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        tid = str(item.get("id") or "").strip()
        name = str(item.get("name") or "").strip()
        if not tid or not name or tid in seen_ids:
            continue
        seen_ids.add(tid)
        branch = "light" if str(item.get("branch") or "").strip().lower() == "light" else "dark"
        raw_colors = item.get("colors")
        colors = {}
        if isinstance(raw_colors, dict):
            for k, v in raw_colors.items():
                if isinstance(k, str) and v is not None:
                    colors[str(k)] = str(v)
        out.append({
            "id": tid,
            "name": name,
            "branch": branch,
            "colors": colors,
        })
    return out


_BOOL_FIELDS = {
    "auto_hide_enabled", "use_cv2_inpaint", "bg_clean_enabled", "cv2_cache_enabled",
    "live_subtitle_mode", "live_inpaint_mode", "word_learning_enabled",
    "target_word_block_keyboard", "in_game_word_translate", "live_subtitle_font_stroke",
    "live_sub_keep_visible", "live_sub_tsuki_mode", "auto_start_chrome",
    "chrome_daemon_mode", "enable_mouse_wheel_adjust", "rapidocr_fast_mode",
    "smart_bg_filter_enabled", "filter_vertical_signs", "trans_font_stroke",
    "text_font_bold", "inpaint_font_size_auto", "text_outline_enabled",
    "screenshot_cg_mode_enabled", "anime4k_enabled", "anime4k_screenshot_upscale",
    "anime4k_prefer_gpu", "anime4k_fill_screen", "upscale_cunny_denoise",
    "upscale_anime4k_480p", "upscale_scaleforce_2x", "upscale_cas_enabled",
    "lunahook_mode", "textractor_mode", "lunahook_send_to_box",
    "lunahook_auto_reconnect", "lunahook_box_font_stroke", "textractor_send_to_box",
    "textractor_auto_reconnect", "lunahook_regex_enabled",
    "lunahook_dual_translate_enabled", "lunahook_auto_hide_on_text",
    "auto_load_local_model", "box_overlay_enabled", "box_overlay_locked",
    "box_overlay_font_bold", "box_overlay_font_stroke", "box_overlay_dynamic_expand",
    "theme_auto_harmony",
}

_INT_BOUNDS = {
    "live_subtitle_font_size": (8, 96),
    "trans_stroke_width": (0, 12),
    "text_font_size": (8, 120),
    "inpaint_font_size": (10, 96),
    "text_outline_width": (0, 12),
    "screenshot_quality": (1, 100),
    "screenshot_cg_quality": (1, 100),
    "screenshot_cg_min_chars": (0, 500),
    "screenshot_webp_method": (0, 6),
    "screenshot_avif_speed": (0, 10),
    "screenshot_jxl_effort": (1, 9),
    "screenshot_png_compress_level": (0, 9),
    "screenshot_cg_webp_method": (0, 6),
    "screenshot_cg_avif_speed": (0, 10),
    "screenshot_cg_jxl_effort": (1, 9),
    "screenshot_cg_png_compress_level": (0, 9),
    "anime4k_fps_limit": (0, 240),
    "lunahook_flush_delay": (20, 5000),
    "lunahook_box_opacity": (0, 100),
    "lunahook_box_font_size": (8, 96),
    "local_gpu_layers": (-1, 512),
    "box_overlay_font_size": (10, 72),
    "box_overlay_bar_hide_delay_ms": (100, 3000),
}

_FLOAT_BOUNDS = {
    "auto_hide_delay": (0.1, 30.0),
    "bg_ocr_interval": (0.05, 30.0),
    "cv2_cache_interval": (0.05, 30.0),
    "live_ocr_interval": (0.01, 10.0),
    "word_learning_interval": (0.5, 60.0),
    "word_overlay_delay": (0.1, 30.0),
    "notification_overlay_delay": (0.1, 30.0),
    "target_word_debounce_delay": (0.0, 5.0),
    "live_subtitle_keep_alive": (0.1, 30.0),
    "custom_multiplier": (0.05, 5.0),
    "custom_break_ratio": (0.5, 10.0),
    "anime4k_scale_factor": (1.0, 8.0),
    "upscale_cas_sharpness": (0.0, 1.0),
    "box_overlay_bg_opacity": (0.0, 1.0),
    "box_overlay_text_opacity": (0.05, 1.0),
}

_ENUM_SETS = {
    "inpaint_engine": ("manga_aot", "lama", "cv2"),
    "theme_branch": ("dark", "light"),
    "app_language": ("tr", "en"),
    "ocr_model_tier": ("medium", "small", "tiny"),
    "upscale_profile": ("best", "good", "medium", "low", "manual"),
    "upscale_engine_mode": ("auto", "cunny2", "cunny", "anime4k", "fsrcnnx", "scaleforce"),
    "upscale_resampler": ("bicubic", "lanczos", "jinc", "bilinear"),
    "lunahook_dual_mode": ("manual", "auto"),
    "lunahook_render_mode": ("box", "inpaint"),
    "box_overlay_mode": ("bar_top", "bar_bottom", "box"),
    "box_overlay_bar_visibility": ("always", "peek_line", "auto_hide"),
    "box_overlay_text_align": ("center", "left"),
}

_LUNA_TEXTRACTOR_ALIASES = {
    "lunahook_mode": "textractor_mode",
    "lunahook_saved_hooks": "textractor_saved_hooks",
    "lunahook_send_to_box": "textractor_send_to_box",
    "lunahook_auto_reconnect": "textractor_auto_reconnect",
    "lunahook_selected_process": "textractor_selected_process",
    "lunahook_selected_exe": "textractor_selected_exe",
}


def apply_config_patch(patch, save=True):
    """
    Validate, coerce, and apply a partial configuration dict onto state.
    Unknown keys are ignored safely; returns the dict of applied key/value pairs.
    """
    if not isinstance(patch, dict) or not patch:
        return {}

    valid_keys = set(build_config_dict().keys())
    applied = {}

    for key, raw_val in patch.items():
        if key not in valid_keys:
            continue

        if key in _BOOL_FIELDS:
            val = _coerce_bool(raw_val, getattr(state, key, False))
        elif key in _INT_BOUNDS:
            lo, hi = _INT_BOUNDS[key]
            val = _coerce_int(raw_val, lo, hi, int(getattr(state, key, lo)))
        elif key in _FLOAT_BOUNDS:
            lo, hi = _FLOAT_BOUNDS[key]
            val = _coerce_float(raw_val, lo, hi, float(getattr(state, key, lo)))
        elif key in _ENUM_SETS:
            allowed = _ENUM_SETS[key]
            cand = str(raw_val or "").strip().lower()
            val = cand if cand in allowed else getattr(state, key, allowed[0])
        elif key == "translation_engine":
            raw_eng = str(raw_val or "google_api").strip()
            if raw_eng == "deep_google":
                raw_eng = "google_api"
            elif raw_eng == "google_headless":
                raw_eng = "google"
            elif raw_eng == "yandex_headless":
                raw_eng = "yandex_chrome"
            val = raw_eng
        elif key == "placement_mode":
            raw_pm = str(raw_val or "Dialogue Box").strip()
            if raw_pm in ("Precise Mode", "Wide Mode", "Custom", "Precise"):
                raw_pm = "Dialogue Box"
            val = raw_pm
        elif key == "target_word_excluded_keys":
            if isinstance(raw_val, str):
                val = [n for n in (_normalize_excluded_key_token(k) for k in raw_val.split(",")) if n]
            elif isinstance(raw_val, (list, tuple)):
                val = [n for n in (_normalize_excluded_key_token(k) for k in raw_val) if n]
            else:
                val = list(getattr(state, "target_word_excluded_keys", ["w", "a", "s", "d"]))
        elif key in ("box_overlay_geom", "live_sub_geom", "lunahook_box_geom"):
            val = _coerce_rect4(raw_val, getattr(state, key, [560, 760, 800, 160]))
        elif key == "lunahook_inpaint_region":
            val = None if raw_val is None else _coerce_rect4(raw_val, getattr(state, key, None))
        elif key == "favorite_fonts":
            val = [str(x) for x in raw_val if str(x).strip()] if isinstance(raw_val, (list, tuple)) else list(getattr(state, key, []))
        elif key == "lunahook_regex_filters":
            val = [dict(x) for x in raw_val if isinstance(x, dict)] if isinstance(raw_val, list) else list(getattr(state, key, []))
        elif key in ("custom_dark_colors", "custom_light_colors", "lunahook_saved_hooks", "textractor_saved_hooks"):
            val = dict(raw_val) if isinstance(raw_val, dict) else dict(getattr(state, key, {}))
        elif key == "saved_custom_themes":
            val = _sanitize_saved_custom_themes(raw_val) if isinstance(raw_val, list) else list(getattr(state, "saved_custom_themes", []))
        elif key == "custom_local_models":
            from core.model_manager import sanitize_custom_local_models
            val = sanitize_custom_local_models(raw_val) if isinstance(raw_val, list) else list(getattr(state, "custom_local_models", []))
        elif key == "global_binds":
            if isinstance(raw_val, dict):
                gb = dict(getattr(state, "global_binds", {}))
                for bk, bv in raw_val.items():
                    if bk in gb:
                        gb[bk] = str(bv or "")
                val = gb
            else:
                continue
        elif key == "profiles":
            if isinstance(raw_val, dict) and raw_val:
                val = raw_val
            else:
                continue
        elif key == "last_profile":
            pid = str(raw_val or "")
            if pid in getattr(state, "profiles", {}):
                state.current_profile_id = pid
                applied["last_profile"] = pid
            continue
        elif key == "box_overlay_font_family":
            val = str(raw_val or "Segoe UI").strip() or "Segoe UI"
        else:
            val = str(raw_val) if raw_val is not None else ""

        setattr(state, key, val)
        applied[key] = val

        # Keep Textractor/LunaHook compatibility aliases synchronized.
        if key in _LUNA_TEXTRACTOR_ALIASES:
            alias_key = _LUNA_TEXTRACTOR_ALIASES[key]
            setattr(state, alias_key, val)
            applied[alias_key] = val
        elif key == "textractor_mode":
            state.lunahook_mode = val
            applied["lunahook_mode"] = val
        elif key == "textractor_saved_hooks":
            state.lunahook_saved_hooks = val
            applied["lunahook_saved_hooks"] = val

        # Keep Stage 2 source language locked to Stage 1 target language.
        if key == "lunahook_stage1_tgt":
            state.lunahook_stage2_src = val
            applied["lunahook_stage2_src"] = val

    if save and applied:
        save_config()

    return applied


def save_config():
    target_file = _resolve_active_config_file()
    if not getattr(state, "config_loaded", False) and os.path.exists(target_file):
        load_config()
    current_profiles = getattr(state, "profiles", {})
    if os.path.exists(target_file):
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                old_data = json.load(f)
                old_prof = old_data.get("profiles", {})
                if old_prof and (
                    not current_profiles
                    or (
                        not getattr(state, "config_loaded", False)
                        and len(old_prof) > len(current_profiles)
                        and all(p.get("region") is None for p in current_profiles.values())
                    )
                ):
                    current_profiles = old_prof
                    state.profiles = current_profiles
                if old_data.get("global_binds") and not getattr(state, "global_binds", None):
                    state.global_binds = old_data["global_binds"]
        except Exception:
            pass

    data = build_config_dict()
    try:
        with open(target_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        safe_backup = os.path.join(os.path.dirname(target_file), "ocr_config_backup_safe.json")
        with open(safe_backup, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        log_sys(f"[ERROR] [Config] Failed to save configuration: {e}")

def load_config():
    target_file = _resolve_active_config_file()
    if not os.path.exists(target_file):
        default_file = os.path.join(get_writable_dir(), "default_ocr_config.json")
        if os.path.exists(default_file):
            import shutil
            try:
                shutil.copy2(default_file, target_file)
                log_sys("[INFO] [Config] Initialized fresh config from default_ocr_config.json")
            except Exception as e:
                log_sys(f"[WARN] [Config] Failed to copy default config: {e}")

    if os.path.exists(target_file):
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                state.config_loaded = True
                
                state.auto_hide_enabled = data.get("auto_hide_enabled", False)
                state.auto_hide_delay = data.get("auto_hide_delay", 1.5)
                state.chrome_path = data.get("chrome_path", "")
                state.auto_start_chrome = data.get("auto_start_chrome", False)
                state.chrome_daemon_mode = data.get("chrome_daemon_mode", True)
                raw_engine = data.get("translation_engine", "google_api")
                if raw_engine == "deep_google":
                    raw_engine = "google_api"
                elif raw_engine == "google_headless":
                    raw_engine = "google"
                elif raw_engine == "yandex_headless":
                    raw_engine = "yandex_chrome"
                state.translation_engine = raw_engine
                state.source_lang = data.get("source_lang", "en")
                state.target_lang = data.get("target_lang", "tr")
                state.app_language = data.get("app_language", "tr")
                state.enable_mouse_wheel_adjust = data.get("enable_mouse_wheel_adjust", False)
                state.theme_branch = data.get("theme_branch", "dark")
                state.theme_preset = data.get("theme_preset", "default_dark")
                state.custom_dark_colors = data.get("custom_dark_colors", {})
                state.custom_light_colors = data.get("custom_light_colors", {})
                state.saved_custom_themes = _sanitize_saved_custom_themes(data.get("saved_custom_themes", []))
                state.theme_auto_harmony = _coerce_bool(data.get("theme_auto_harmony", True), True)
                state.ocr_engine = data.get("ocr_engine", "rapidocr")
                state.ocr_model_tier = data.get("ocr_model_tier", "medium")
                state.rapidocr_fast_mode = data.get("rapidocr_fast_mode", True)
                state.smart_bg_filter_enabled = data.get("smart_bg_filter_enabled", True)
                state.filter_vertical_signs = data.get("filter_vertical_signs", True)
                state.inpaint_engine = data.get("inpaint_engine", "manga_aot")
                state.use_cv2_inpaint = data.get("use_cv2_inpaint", False)
                state.bg_clean_enabled = data.get("bg_clean_enabled", False)
                state.bg_ocr_interval = data.get("bg_ocr_interval", 1.0)
                state.cv2_cache_enabled = data.get("cv2_cache_enabled", False)
                state.cv2_cache_interval = data.get("cv2_cache_interval", 1.0)
                state.live_subtitle_mode = data.get("live_subtitle_mode", False)
                state.live_inpaint_mode = data.get("live_inpaint_mode", False)
                state.live_ocr_interval = data.get("live_ocr_interval", 0.1)
                state.word_learning_enabled = data.get("word_learning_enabled", False)
                state.target_word_block_keyboard = data.get("target_word_block_keyboard", False)
                raw_ex = data.get("target_word_excluded_keys", ["w", "a", "s", "d"])
                if isinstance(raw_ex, str):
                    state.target_word_excluded_keys = [n for n in (_normalize_excluded_key_token(k) for k in raw_ex.split(",")) if n]
                elif isinstance(raw_ex, list):
                    state.target_word_excluded_keys = [n for n in (_normalize_excluded_key_token(k) for k in raw_ex) if n]
                else:
                    state.target_word_excluded_keys = ["w", "a", "s", "d"]
                state.word_learning_interval = data.get("word_learning_interval", 5.0)
                state.in_game_word_translate = data.get("in_game_word_translate", False)
                state.word_overlay_delay = data.get("word_overlay_delay", 1.5)
                state.notification_overlay_delay = float(data.get("notification_overlay_delay", 1.5))
                state.target_word_debounce_delay = data.get("target_word_debounce_delay", 0.4)
                state.live_subtitle_keep_alive = data.get("live_subtitle_keep_alive", 1.5)
                state.live_subtitle_text_color = data.get("live_subtitle_text_color", "Yellow")
                state.live_subtitle_bg_color = data.get("live_subtitle_bg_color", "Black")
                state.live_subtitle_font_stroke = data.get("live_subtitle_font_stroke", True)
                state.live_sub_geom = data.get("live_sub_geom", [560, 800, 800, 120])
                state.live_sub_bg_mode = data.get("live_sub_bg_mode", "Solid")
                state.live_sub_border_color = data.get("live_sub_border_color", "#ffffff")
                state.live_sub_box_style = data.get("live_sub_box_style", "Brackets")
                state.live_subtitle_font_size = data.get("live_subtitle_font_size", 20)
                state.live_sub_keep_visible = data.get("live_sub_keep_visible", False)
                raw_pm = data.get("placement_mode", "Dialogue Box")
                if raw_pm in ["Precise Mode", "Wide Mode", "Custom", "Precise"]:
                    raw_pm = "Dialogue Box"
                state.placement_mode = raw_pm
                state.custom_multiplier = data.get("custom_multiplier", 0.45)
                state.custom_break_ratio = data.get("custom_break_ratio", 2.2)
                state.trans_font_stroke = data.get("trans_font_stroke", True)
                state.trans_stroke_width = data.get("trans_stroke_width", 1)
                state.trans_stroke_color = data.get("trans_stroke_color", "#0a0a0a")
                state.trans_text_color = data.get("trans_text_color", "#ffffff")
                
                state.text_font_family = data.get("text_font_family", "Default")
                state.text_font_bold = data.get("text_font_bold", False)
                state.text_font_size = data.get("text_font_size", 28)
                state.inpaint_font_size = data.get("inpaint_font_size", 22)
                state.inpaint_font_size_auto = data.get("inpaint_font_size_auto", True)
                state.text_color = data.get("text_color", "#ffffff")
                state.text_outline_enabled = data.get("text_outline_enabled", True)
                state.text_outline_width = data.get("text_outline_width", 2)
                state.text_outline_color = data.get("text_outline_color", "#000000")
                state.favorite_fonts = data.get("favorite_fonts", [])
                state.screenshot_format = data.get("screenshot_format", "webp_lossless")
                state.screenshot_quality = data.get("screenshot_quality", 95)
                state.screenshot_cg_mode_enabled = data.get("screenshot_cg_mode_enabled", True)
                state.screenshot_cg_format = data.get("screenshot_cg_format", "webp_lossless")
                state.screenshot_cg_quality = data.get("screenshot_cg_quality", 90)
                state.screenshot_cg_min_chars = data.get("screenshot_cg_min_chars", 10)
                legacy_dir = data.get("screenshot_save_dir", "")
                state.screenshot_save_dir = legacy_dir
                state.screenshot_raw_save_dir = data.get("screenshot_raw_save_dir", legacy_dir)
                state.screenshot_processed_save_dir = data.get("screenshot_processed_save_dir", legacy_dir)
                state.screenshot_webp_method = data.get("screenshot_webp_method", 6)
                state.screenshot_avif_speed = data.get("screenshot_avif_speed", 8)
                state.screenshot_jxl_effort = data.get("screenshot_jxl_effort", 7)
                state.screenshot_png_compress_level = data.get("screenshot_png_compress_level", 6)
                state.screenshot_cg_webp_method = data.get("screenshot_cg_webp_method", 6)
                state.screenshot_cg_avif_speed = data.get("screenshot_cg_avif_speed", 8)
                state.screenshot_cg_jxl_effort = data.get("screenshot_cg_jxl_effort", 7)
                state.screenshot_cg_png_compress_level = data.get("screenshot_cg_png_compress_level", 6)

                state.anime4k_enabled = data.get("anime4k_enabled", False)
                state.anime4k_mode = data.get("anime4k_mode", "M")
                state.anime4k_scale_factor = data.get("anime4k_scale_factor", 2.0)
                state.anime4k_screenshot_upscale = data.get("anime4k_screenshot_upscale", True)
                state.anime4k_prefer_gpu = data.get("anime4k_prefer_gpu", True)
                state.anime4k_target_title = data.get("anime4k_target_title", "")
                saved_model = data.get("anime4k_model", "cunny2-4x24")
                if saved_model in ("acnet-gan", "acnet-hdn0"):
                    saved_model = "anime4k-l"
                elif saved_model == "acnet-hdn1":
                    saved_model = "anime4k-vl"
                elif saved_model in ("acnet-hdn2", "acnet-hdn3"):
                    saved_model = "anime4k-ul"
                elif saved_model == "arnet-hdn":
                    saved_model = "anime4k-soft"
                state.anime4k_model = saved_model
                state.anime4k_fill_screen = data.get("anime4k_fill_screen", True)
                state.anime4k_fps_limit = data.get("anime4k_fps_limit", 0)
                raw_profile = str(data.get("upscale_profile", "good") or "good").strip().lower()
                state.upscale_profile = raw_profile if raw_profile in ("best", "good", "medium", "low", "manual") else "good"
                raw_eng = str(data.get("upscale_engine_mode", "auto") or "auto").strip().lower()
                state.upscale_engine_mode = raw_eng if raw_eng in ("auto", "cunny2", "cunny", "anime4k", "fsrcnnx", "scaleforce") else "auto"
                state.upscale_cunny_denoise = bool(data.get("upscale_cunny_denoise", False))
                state.upscale_anime4k_480p = bool(data.get("upscale_anime4k_480p", False))
                state.upscale_scaleforce_2x = bool(data.get("upscale_scaleforce_2x", False))
                raw_resampler = str(data.get("upscale_resampler", "lanczos") or "lanczos").strip().lower()
                state.upscale_resampler = raw_resampler if raw_resampler in ("bicubic", "lanczos", "jinc", "bilinear") else "lanczos"
                state.upscale_cas_enabled = bool(data.get("upscale_cas_enabled", False))
                try:
                    state.upscale_cas_sharpness = max(0.0, min(1.0, float(data.get("upscale_cas_sharpness", 0.35))))
                except Exception:
                    state.upscale_cas_sharpness = 0.35
                state.anime4k_theater_active = False

                # Ensure modes are off by default on startup
                state.live_subtitle_mode = False
                state.live_inpaint_mode = False
                state.auto_mode = False
                state.live_sub_tsuki_mode = bool(data.get("live_sub_tsuki_mode", False))
                state.bg_clean_enabled = False
                state.cv2_cache_enabled = False
                saved_hooks = data.get("lunahook_saved_hooks", data.get("textractor_saved_hooks", {}))
                send_to_box = data.get("lunahook_send_to_box", data.get("textractor_send_to_box", True))
                auto_reconnect = data.get("lunahook_auto_reconnect", data.get("textractor_auto_reconnect", True))
                selected_proc = data.get("lunahook_selected_process", data.get("textractor_selected_process", ""))
                selected_exe = data.get("lunahook_selected_exe", data.get("textractor_selected_exe", ""))

                state.lunahook_mode = data.get("lunahook_mode", False)
                state.lunahook_connected = False
                state.lunahook_saved_hooks = saved_hooks
                state.lunahook_send_to_box = send_to_box
                state.lunahook_auto_reconnect = auto_reconnect
                state.lunahook_selected_process = selected_proc
                state.lunahook_selected_exe = selected_exe
                state.lunahook_flush_delay = data.get("lunahook_flush_delay", 250)
                state.lunahook_box_style = data.get("lunahook_box_style", "Obsidian")
                state.lunahook_box_opacity = data.get("lunahook_box_opacity", 78)
                state.lunahook_box_accent = data.get("lunahook_box_accent", "#00e5ff")
                state.lunahook_box_geom = data.get("lunahook_box_geom", [560, 800, 800, 130])
                state.lunahook_box_font_size = data.get("lunahook_box_font_size", 22)
                state.lunahook_box_text_color = data.get("lunahook_box_text_color", "White")
                state.lunahook_box_font_stroke = data.get("lunahook_box_font_stroke", True)
                state.active_box_type = data.get("active_box_type", "luna")

                state.textractor_mode = data.get("lunahook_mode", data.get("textractor_mode", False))
                state.textractor_connected = False
                state.textractor_saved_hooks = saved_hooks
                state.textractor_send_to_box = send_to_box
                state.textractor_auto_reconnect = auto_reconnect
                state.textractor_selected_process = selected_proc
                state.textractor_selected_exe = selected_exe
                state.lunahook_regex_enabled = data.get("lunahook_regex_enabled", True)
                state.lunahook_regex_filters = data.get("lunahook_regex_filters", [])
                state.lunahook_dual_translate_enabled = data.get("lunahook_dual_translate_enabled", False)
                state.lunahook_dual_mode = data.get("lunahook_dual_mode", "manual")
                state.lunahook_stage1_src = data.get("lunahook_stage1_src", "ja")
                state.lunahook_stage1_tgt = data.get("lunahook_stage1_tgt", "en")
                state.lunahook_stage1_engine = data.get("lunahook_stage1_engine", "google_api")
                state.lunahook_stage2_src = data.get("lunahook_stage2_src", "en")
                state.lunahook_stage2_tgt = data.get("lunahook_stage2_tgt", "tr")
                state.lunahook_stage2_engine = data.get("lunahook_stage2_engine", "google_api")
                state.lunahook_stage2_src = state.lunahook_stage1_tgt
                state.lunahook_render_mode = data.get("lunahook_render_mode", "box")
                state.lunahook_auto_hide_on_text = data.get("lunahook_auto_hide_on_text", False)
                state.lunahook_inpaint_region = data.get("lunahook_inpaint_region", None)
                state.local_models_dir = data.get("local_models_dir", getattr(state, "local_models_dir", ""))
                state.local_active_model = data.get("local_active_model", "Hy-MT3-1.8B-Q4_K_M.gguf")
                state.local_gpu_layers = data.get("local_gpu_layers", -1)
                state.local_vram_status = "unloaded"
                state.local_loaded_model_name = ""
                state.auto_load_local_model = data.get("auto_load_local_model", False)
                from core.model_manager import sanitize_custom_local_models
                state.custom_local_models = sanitize_custom_local_models(data.get("custom_local_models", []))

                state.box_overlay_enabled = bool(data.get("box_overlay_enabled", True))
                raw_box_mode = str(data.get("box_overlay_mode", "bar_bottom")).strip().lower()
                state.box_overlay_mode = raw_box_mode if raw_box_mode in ("bar_top", "bar_bottom", "box") else "bar_bottom"
                raw_box_geom = data.get("box_overlay_geom", [560, 760, 800, 160])
                if isinstance(raw_box_geom, (list, tuple)) and len(raw_box_geom) == 4:
                    state.box_overlay_geom = [int(raw_box_geom[0]), int(raw_box_geom[1]), int(raw_box_geom[2]), int(raw_box_geom[3])]
                else:
                    state.box_overlay_geom = [560, 760, 800, 160]
                state.box_overlay_locked = bool(data.get("box_overlay_locked", False))
                state.box_overlay_bg_opacity = max(0.0, min(1.0, float(data.get("box_overlay_bg_opacity", 0.78))))
                state.box_overlay_text_opacity = max(0.05, min(1.0, float(data.get("box_overlay_text_opacity", 1.0))))
                state.box_overlay_font_family = str(data.get("box_overlay_font_family", "Segoe UI") or "Segoe UI")
                state.box_overlay_font_size = max(10, min(72, int(data.get("box_overlay_font_size", 22))))
                raw_bar_vis = str(data.get("box_overlay_bar_visibility", "peek_line")).strip().lower()
                state.box_overlay_bar_visibility = raw_bar_vis if raw_bar_vis in ("always", "peek_line", "auto_hide") else "peek_line"
                state.box_overlay_bar_hide_delay_ms = max(100, min(3000, int(data.get("box_overlay_bar_hide_delay_ms", 350))))
                state.box_overlay_font_bold = bool(data.get("box_overlay_font_bold", False))
                state.box_overlay_font_stroke = bool(data.get("box_overlay_font_stroke", True))
                raw_align = str(data.get("box_overlay_text_align", "center")).strip().lower()
                state.box_overlay_text_align = raw_align if raw_align in ("center", "left") else "center"
                state.box_overlay_text_color = str(data.get("box_overlay_text_color", "") or "")
                state.box_overlay_stroke_color = str(data.get("box_overlay_stroke_color", "") or "")
                state.box_overlay_dynamic_expand = bool(data.get("box_overlay_dynamic_expand", True))

                
                if "global_binds" in data:
                    gb_data = data["global_binds"]
                    for rm_key in ["profile_1", "profile_2", "profile_3", "toggle_original_color", "toggle_auto", "toggle_bg_clean", "color_picker"]:
                        gb_data.pop(rm_key, None)
                    
                    # Only update keys that still exist in the default global_binds dict
                    for k, v in gb_data.items():
                        if k in state.global_binds:
                            state.global_binds[k] = v
                
                if "profiles" in data:
                    state.profiles = data["profiles"]
                    for pid, pdata in state.profiles.items():
                        if "activate" not in pdata.get("binds", {}):
                            pdata.setdefault("binds", {})["activate"] = str(pid) if str(pid) in ["1", "2", "3"] else ""
                else:
                    if "regions" in data:
                        for k, v in data["regions"].items():
                            if k in state.profiles:
                                state.profiles[k]["region"] = tuple(v) if v else None
                                
                    if "keybinds" in data:
                        old = data["keybinds"]
                        state.profiles["1"]["binds"]["translate"] = old.get("prof1_translate", "v")
                        state.profiles["1"]["binds"]["hide"] = old.get("prof1_hide", "z")
                        state.profiles["2"]["binds"]["translate"] = old.get("prof2_translate", "right")
                        state.profiles["2"]["binds"]["hide"] = old.get("prof2_hide", "left")

                state.current_profile_id = str(data.get("last_profile", "1"))
                if state.current_profile_id not in state.profiles:
                    state.current_profile_id = list(state.profiles.keys())[0]
                    
                log_sys(f"Profile '{state.profiles[state.current_profile_id]['name']}' loaded.")
        except Exception as e:
            log_sys(f"Config loading error: {e}")
