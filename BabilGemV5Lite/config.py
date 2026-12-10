import os
import sys
import json
import state
from ui.logger import log_sys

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
                if old_prof and (not current_profiles or (len(old_prof) > len(current_profiles) and all(p.get("region") is None for p in current_profiles.values()))):
                    current_profiles = old_prof
                    state.profiles = current_profiles
                if old_data.get("global_binds") and not getattr(state, "global_binds", None):
                    state.global_binds = old_data["global_binds"]
        except Exception:
            pass

    data = {
        "global_binds": state.global_binds,
        "profiles": current_profiles,
        "last_profile": state.current_profile_id,
        "auto_hide_enabled": state.auto_hide_enabled,
        "auto_hide_delay": state.auto_hide_delay,
        "inpaint_engine": getattr(state, "inpaint_engine", "manga_aot"),
        "use_cv2_inpaint": state.use_cv2_inpaint,
        "bg_clean_enabled": state.bg_clean_enabled,
        "bg_ocr_interval": state.bg_ocr_interval,
        "cv2_cache_enabled": getattr(state, "cv2_cache_enabled", False),
        "cv2_cache_interval": getattr(state, "cv2_cache_interval", 1.0),
        "live_subtitle_mode": state.live_subtitle_mode,
        "live_inpaint_mode": state.live_inpaint_mode,
        "live_ocr_interval": getattr(state, "live_ocr_interval", 0.1),
        "word_learning_enabled": getattr(state, "word_learning_enabled", False),
        "target_word_block_keyboard": getattr(state, "target_word_block_keyboard", False),
        "target_word_excluded_keys": getattr(state, "target_word_excluded_keys", ["w", "a", "s", "d"]),
        "word_learning_interval": getattr(state, "word_learning_interval", 5.0),
        "in_game_word_translate": getattr(state, "in_game_word_translate", False),
        "word_overlay_delay": getattr(state, "word_overlay_delay", 1.5),
        "notification_overlay_delay": getattr(state, "notification_overlay_delay", 1.5),
        "target_word_debounce_delay": getattr(state, "target_word_debounce_delay", 0.4),
        "live_subtitle_keep_alive": getattr(state, "live_subtitle_keep_alive", 1.5),
        "live_subtitle_text_color": getattr(state, "live_subtitle_text_color", "Yellow"),
        "live_subtitle_bg_color": getattr(state, "live_subtitle_bg_color", "Black"),
        "live_subtitle_font_stroke": getattr(state, "live_subtitle_font_stroke", True),
        "live_sub_geom": getattr(state, "live_sub_geom", [560, 800, 800, 120]),
        "live_sub_bg_mode": getattr(state, "live_sub_bg_mode", "Semi-Transparent"),
        "live_sub_border_color": getattr(state, "live_sub_border_color", "#ffffff"),
        "live_sub_box_style": getattr(state, "live_sub_box_style", "Brackets"),
        "live_subtitle_font_size": getattr(state, "live_subtitle_font_size", 20),
        "live_sub_keep_visible": getattr(state, "live_sub_keep_visible", False),
        "live_sub_tsuki_mode": bool(getattr(state, "live_sub_tsuki_mode", False)),
        "chrome_path": getattr(state, "chrome_path", ""),
        "auto_start_chrome": getattr(state, "auto_start_chrome", False),
        "chrome_daemon_mode": getattr(state, "chrome_daemon_mode", True),
        "translation_engine": getattr(state, "translation_engine", "google_api"),
        "source_lang": getattr(state, "source_lang", "en"),
        "target_lang": getattr(state, "target_lang", "tr"),
        "app_language": getattr(state, "app_language", "tr"),
        "enable_mouse_wheel_adjust": getattr(state, "enable_mouse_wheel_adjust", False),
        "theme_branch": getattr(state, "theme_branch", "dark"),
        "theme_preset": getattr(state, "theme_preset", "default_dark"),
        "custom_dark_colors": getattr(state, "custom_dark_colors", {}),
        "custom_light_colors": getattr(state, "custom_light_colors", {}),
        "ocr_engine": getattr(state, "ocr_engine", "rapidocr"),
        "ocr_model_tier": getattr(state, "ocr_model_tier", "medium"),
        "rapidocr_fast_mode": getattr(state, "rapidocr_fast_mode", True),
        "smart_bg_filter_enabled": getattr(state, "smart_bg_filter_enabled", True),
        "filter_vertical_signs": getattr(state, "filter_vertical_signs", True),
        "placement_mode": getattr(state, "placement_mode", "Dialogue Box"),
        "custom_multiplier": getattr(state, "custom_multiplier", 0.45),
        "custom_break_ratio": getattr(state, "custom_break_ratio", 2.2),
        "trans_font_stroke": getattr(state, "trans_font_stroke", True),
        "trans_stroke_width": getattr(state, "trans_stroke_width", 1),
        "trans_stroke_color": getattr(state, "trans_stroke_color", "#0a0a0a"),
        "trans_text_color": getattr(state, "trans_text_color", "#ffffff"),
        "text_font_family": getattr(state, "text_font_family", "Default"),
        "text_font_bold": getattr(state, "text_font_bold", False),
        "text_font_size": getattr(state, "text_font_size", 28),
        "inpaint_font_size": getattr(state, "inpaint_font_size", 22),
        "inpaint_font_size_auto": getattr(state, "inpaint_font_size_auto", True),
        "text_color": getattr(state, "text_color", "#ffffff"),
        "text_outline_enabled": getattr(state, "text_outline_enabled", True),
        "text_outline_width": getattr(state, "text_outline_width", 2),
        "text_outline_color": getattr(state, "text_outline_color", "#000000"),
        "favorite_fonts": getattr(state, "favorite_fonts", []),
        "screenshot_format": getattr(state, "screenshot_format", "webp_lossy"),
        "screenshot_quality": getattr(state, "screenshot_quality", 95),
        "screenshot_cg_mode_enabled": getattr(state, "screenshot_cg_mode_enabled", True),
        "screenshot_cg_format": getattr(state, "screenshot_cg_format", "webp_lossless"),
        "screenshot_cg_quality": getattr(state, "screenshot_cg_quality", 90),
        "screenshot_cg_min_chars": getattr(state, "screenshot_cg_min_chars", 10),
        "screenshot_save_dir": getattr(state, "screenshot_save_dir", ""),
        "screenshot_raw_save_dir": getattr(state, "screenshot_raw_save_dir", ""),
        "screenshot_processed_save_dir": getattr(state, "screenshot_processed_save_dir", ""),
        "screenshot_webp_method": getattr(state, "screenshot_webp_method", 6),
        "screenshot_avif_speed": getattr(state, "screenshot_avif_speed", 8),
        "screenshot_jxl_effort": getattr(state, "screenshot_jxl_effort", 7),
        "screenshot_png_compress_level": getattr(state, "screenshot_png_compress_level", 6),
        "screenshot_cg_webp_method": getattr(state, "screenshot_cg_webp_method", 6),
        "screenshot_cg_avif_speed": getattr(state, "screenshot_cg_avif_speed", 8),
        "screenshot_cg_jxl_effort": getattr(state, "screenshot_cg_jxl_effort", 7),
        "screenshot_cg_png_compress_level": getattr(state, "screenshot_cg_png_compress_level", 6),
        "anime4k_enabled": getattr(state, "anime4k_enabled", False),
        "anime4k_mode": getattr(state, "anime4k_mode", "M"),
        "anime4k_scale_factor": getattr(state, "anime4k_scale_factor", 2.0),
        "anime4k_screenshot_upscale": getattr(state, "anime4k_screenshot_upscale", True),
        "anime4k_prefer_gpu": getattr(state, "anime4k_prefer_gpu", True),
        "anime4k_target_title": getattr(state, "anime4k_target_title", ""),
        "anime4k_model": getattr(state, "anime4k_model", "cunny2-4x24"),
        "anime4k_fill_screen": getattr(state, "anime4k_fill_screen", True),
        "anime4k_fps_limit": getattr(state, "anime4k_fps_limit", 0),
        "upscale_profile": getattr(state, "upscale_profile", "good"),
        "upscale_engine_mode": getattr(state, "upscale_engine_mode", "auto"),
        "upscale_cunny_denoise": bool(getattr(state, "upscale_cunny_denoise", False)),
        "upscale_anime4k_480p": bool(getattr(state, "upscale_anime4k_480p", False)),
        "upscale_scaleforce_2x": bool(getattr(state, "upscale_scaleforce_2x", False)),
        "upscale_resampler": getattr(state, "upscale_resampler", "lanczos"),
        "upscale_cas_enabled": bool(getattr(state, "upscale_cas_enabled", False)),
        "upscale_cas_sharpness": float(getattr(state, "upscale_cas_sharpness", 0.35)),
        "lunahook_mode": getattr(state, "lunahook_mode", False),
        "textractor_mode": getattr(state, "textractor_mode", False),
        "lunahook_saved_hooks": getattr(state, "lunahook_saved_hooks", getattr(state, "textractor_saved_hooks", {})),
        "lunahook_send_to_box": getattr(state, "lunahook_send_to_box", getattr(state, "textractor_send_to_box", True)),
        "lunahook_auto_reconnect": getattr(state, "lunahook_auto_reconnect", getattr(state, "textractor_auto_reconnect", True)),
        "lunahook_selected_process": getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", "")),
        "lunahook_selected_exe": getattr(state, "lunahook_selected_exe", getattr(state, "textractor_selected_exe", "")),
        "lunahook_flush_delay": getattr(state, "lunahook_flush_delay", 250),
        "lunahook_box_style": getattr(state, "lunahook_box_style", "Obsidian"),
        "lunahook_box_opacity": getattr(state, "lunahook_box_opacity", 78),
        "lunahook_box_accent": getattr(state, "lunahook_box_accent", "#00e5ff"),
        "lunahook_box_geom": getattr(state, "lunahook_box_geom", [560, 800, 800, 130]),
        "lunahook_box_font_size": getattr(state, "lunahook_box_font_size", 22),
        "lunahook_box_text_color": getattr(state, "lunahook_box_text_color", "White"),
        "lunahook_box_font_stroke": getattr(state, "lunahook_box_font_stroke", True),
        "active_box_type": getattr(state, "active_box_type", "luna"),
        "textractor_saved_hooks": getattr(state, "lunahook_saved_hooks", getattr(state, "textractor_saved_hooks", {})),
        "textractor_send_to_box": getattr(state, "lunahook_send_to_box", getattr(state, "textractor_send_to_box", True)),
        "textractor_auto_reconnect": getattr(state, "lunahook_auto_reconnect", getattr(state, "textractor_auto_reconnect", True)),
        "textractor_selected_process": getattr(state, "lunahook_selected_process", getattr(state, "textractor_selected_process", "")),
        "textractor_selected_exe": getattr(state, "lunahook_selected_exe", getattr(state, "textractor_selected_exe", "")),
        "lunahook_regex_enabled": getattr(state, "lunahook_regex_enabled", True),
        "lunahook_regex_filters": getattr(state, "lunahook_regex_filters", []),
        "lunahook_dual_translate_enabled": getattr(state, "lunahook_dual_translate_enabled", False),
        "lunahook_dual_mode": getattr(state, "lunahook_dual_mode", "manual"),
        "lunahook_stage1_src": getattr(state, "lunahook_stage1_src", "ja"),
        "lunahook_stage1_tgt": getattr(state, "lunahook_stage1_tgt", "en"),
        "lunahook_stage1_engine": getattr(state, "lunahook_stage1_engine", "google_api"),
        "lunahook_stage2_src": getattr(state, "lunahook_stage2_src", "en"),
        "lunahook_stage2_tgt": getattr(state, "lunahook_stage2_tgt", "tr"),
        "lunahook_stage2_engine": getattr(state, "lunahook_stage2_engine", "google_api"),
        "lunahook_render_mode": getattr(state, "lunahook_render_mode", "box"),
        "lunahook_auto_hide_on_text": getattr(state, "lunahook_auto_hide_on_text", False),
        "lunahook_inpaint_region": getattr(state, "lunahook_inpaint_region", None),
        "local_models_dir": getattr(state, "local_models_dir", ""),
        "local_active_model": getattr(state, "local_active_model", "Hy-MT3-1.8B-Q4_K_M.gguf"),
        "local_gpu_layers": getattr(state, "local_gpu_layers", -1),
        "auto_load_local_model": getattr(state, "auto_load_local_model", False),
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
        "box_overlay_dynamic_expand": bool(getattr(state, "box_overlay_dynamic_expand", True))
    }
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
                    state.target_word_excluded_keys = [k.strip().lower() for k in raw_ex.split(",") if k.strip()]
                elif isinstance(raw_ex, list):
                    state.target_word_excluded_keys = [str(k).strip().lower() for k in raw_ex if str(k).strip()]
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
                state.screenshot_format = data.get("screenshot_format", "webp_lossy")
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
