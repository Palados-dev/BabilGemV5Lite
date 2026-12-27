import queue
import threading

ui_queue = queue.Queue()
onnx_lock = threading.RLock()
shutdown_event = threading.Event()


def reset_shutdown_event():
    """Clear the global shutdown signal for fresh server or test lifecycles."""
    shutdown_event.clear()
app_instance = None
out_instance = None
overlay_instance = None
live_inpaint_instance = None
ui_process_pid = 0

region_lock = True
input_locked = False
auto_mode = False
latest_img_np = None
latest_ocr_raw = None
translation_engine = "google_api"
source_lang = "en"
target_lang = "tr"
app_language = "tr"
enable_mouse_wheel_adjust = False
theme_branch = "dark"
theme_preset = "default_dark"
custom_dark_colors = {}
custom_light_colors = {}
saved_custom_themes = []
theme_auto_harmony = True
ocr_engine = "rapidocr"  # Always rapidocr / PP-OCR
ocr_model_tier = "medium"  # "medium", "small", "tiny"
last_translate_time = 0.0
chrome_path = ""
auto_start_chrome = False
chrome_daemon_mode = True

auto_hide_enabled = False
auto_hide_delay = 1.5
inpaint_engine = "manga_aot" # "manga_aot", "lama", or "cv2"
use_cv2_inpaint = True # True = Inpaint on Screen, False = BoxTranslate (Subtitle Box)
manga_aot = None
manga_aot_loading = False
lama_inpaint = None
lama_loading = False
box_refresh_active = False
box_refresh_blocks = []
live_subtitle_mode = False
live_inpaint_mode = False
live_inpaint_empty_ticks = 0
live_subtitle_paused = False
live_sub_keep_visible = False
live_ocr_interval = 0.1
live_subtitle_keep_alive = 1.5
live_subtitle_text_color = "Yellow"
live_subtitle_bg_color = "Black"
live_subtitle_font_stroke = True
live_sub_geom = [560, 800, 800, 120]
live_sub_bg_mode = "Solid"
live_sub_border_color = "#ffffff"
live_subtitle_font_size = 20
placement_mode = "Dialogue Box"
custom_multiplier = 0.45
custom_break_ratio = 2.2

trans_font_stroke = True
trans_stroke_width = 1
trans_stroke_color = "#0a0a0a"
trans_text_color = "#ffffff"

text_font_family = "Default"
text_font_bold = False
text_font_size = 28
inpaint_font_size = 22
inpaint_font_size_auto = True
text_color = "#ffffff"
text_outline_enabled = True
text_outline_width = 2
text_outline_color = "#000000"
favorite_fonts = []


word_learning_enabled = False
target_word_block_keyboard = False
target_word_block_paused = False
target_word_excluded_keys = ["w", "a", "s", "d"]
word_learning_interval = 5.0
in_game_word_translate = False
word_overlay_delay = 1.5
notification_overlay_delay = 1.5
target_word_debounce_delay = 0.4
word_pool = []
word_map = {}
typing_buffer = ""
last_typing_time = 0.0
last_learned_text = ""

bg_clean_enabled = False
bg_ocr_interval = 1.0
cv2_cache_enabled = False
cv2_cache_interval = 1.0
bg_clean_lock = threading.Lock()
acc_clean_bg = None
acc_mask = None

last_auto_text = ""
stable_ticks = 0
last_translated_text = ""

current_profile_id = "1"
ocr_counter = 0
ocr_history = []
trans_counter = 0
trans_history = []



rapidocr_fast_mode = True
smart_bg_filter_enabled = True
filter_vertical_signs = True

screenshot_format = "webp_lossless"
screenshot_quality = 95
screenshot_cg_mode_enabled = True
screenshot_cg_format = "webp_lossless"
screenshot_cg_quality = 90
screenshot_cg_min_chars = 10
screenshot_save_dir = ""
screenshot_raw_save_dir = ""
screenshot_processed_save_dir = ""
screenshot_webp_method = 6
screenshot_avif_speed = 8
screenshot_jxl_effort = 7
screenshot_png_compress_level = 6
screenshot_cg_webp_method = 6
screenshot_cg_avif_speed = 8
screenshot_cg_jxl_effort = 7
screenshot_cg_png_compress_level = 6

# Anime4K & Theater Mode Configuration
anime4k_enabled = False
anime4k_mode = "M"  # "S", "M", "L", "VL", "UL"
anime4k_model = "cunny2-4x24"
anime4k_fill_screen = True
anime4k_scale_factor = 2.0
anime4k_theater_active = False
anime4k_theater_window = None
anime4k_screenshot_upscale = True
anime4k_prefer_gpu = True
anime4k_target_title = ""
anime4k_target_hwnd = None
anime4k_fps_limit = 0  # 0 = Unlimited, 20..144 = FPS cap
upscale_profile = "good"
upscale_engine_mode = "auto"
upscale_cunny_denoise = False
upscale_anime4k_480p = False
upscale_scaleforce_2x = False
upscale_resampler = "lanczos"
upscale_cas_enabled = False
upscale_cas_sharpness = 0.35

current_mouse_binds = {}
global_binds = {
    "set_region": "x",
    "toggle_region_lock": "+",
    "toggle_engine": "*",
    "toggle_ocr_engine": "f6",
    "toggle_input_lock": ".",
    "toggle_auto_hide": "h",
    "live_sub": "f8",
    "take_screenshot": "p",
    "toggle_anime4k_theater": "f11",
    "toggle_borderless_fullscreen": "f10",
    "lunahook_dual_translate": "f9"
}

profiles = {
    "1": {"name": "Profile 1", "region": None, "binds": {"translate": "v", "hide": "z", "activate": "1"}, "simulations": []},
    "2": {"name": "Profile 2", "region": None, "binds": {"translate": "right", "hide": "left", "activate": "2"}, "simulations": [{"trigger": "down", "target": "space"}, {"trigger": "up", "target": "delete"}, {"trigger": "9", "target": "8"}]},
    "3": {"name": "Profile 3", "region": None, "binds": {"translate": "", "hide": "", "activate": "3"}, "simulations": []}
}

hide_timer_thread = None

# LunaHook (Memory Hooker) Configuration & State
lunahook_mode = False
lunahook_selected_process = ""
lunahook_selected_exe = ""
lunahook_selected_pid = 0
lunahook_active_hook = ""
lunahook_send_to_box = True
lunahook_auto_reconnect = True
lunahook_saved_hooks = {}
lunahook_connected = False
lunahook_target_arch = "x64"
lunahook_flush_delay = 250  # Sentence flush delay / timeout in milliseconds (default: 250ms)

# LunaHook Dedicated Semi-Transparent Box Configuration
lunahook_box_style = "Obsidian"
lunahook_box_opacity = 78
lunahook_box_accent = "#00e5ff"
lunahook_box_geom = [560, 800, 800, 130]
lunahook_box_font_size = 22
lunahook_box_text_color = "White"
lunahook_box_font_stroke = True
lunahook_region_lock = True
active_box_type = "luna" # "luna" (Translucent LunaHook Box) or "ocr" (Classic Opaque Box)
luna_out_instance = None

# C# BoxTranslate Overlay Panel Configuration (decoupled from OCR region_lock)
box_overlay_enabled = True
box_overlay_mode = "bar_bottom"        # "bar_top", "bar_bottom", or "box"
box_overlay_geom = [560, 760, 800, 160]
box_overlay_locked = False             # Independent from state.region_lock
box_overlay_bg_opacity = 0.78          # 0.0 - 1.0 (independent from text opacity)
box_overlay_text_opacity = 1.0         # 0.05 - 1.0 (independent from bg opacity)
box_overlay_font_family = "Segoe UI"
box_overlay_font_size = 22
box_overlay_bar_visibility = "peek_line"  # "always", "peek_line", or "auto_hide"
box_overlay_bar_hide_delay_ms = 350    # 100 - 3000 ms
box_overlay_font_bold = False
box_overlay_font_stroke = True
box_overlay_text_align = "center"      # "center" or "left"
box_overlay_text_color = ""            # Optional #RRGGBB override; empty uses theme text
box_overlay_stroke_color = ""          # Optional #RRGGBB override; empty uses auto contrast
box_overlay_dynamic_expand = True      # Auto-expand overlay height to fit text at configured font size
box_overlay_instance = None
box_overlay_hwnds = []

# Backward-compatibility aliases for Textractor
textractor_mode = False
textractor_selected_process = ""
textractor_selected_exe = ""
textractor_selected_pid = 0
textractor_active_hook = ""
textractor_send_to_box = True
textractor_auto_reconnect = True
textractor_saved_hooks = {}
textractor_connected = False
textractor_target_arch = "x64"

# LunaHook Regex / Character Replacement Filter
lunahook_regex_enabled = True
lunahook_regex_filters = []  # list of dicts: [{"pattern": "text", "replace": "sub", "is_regex": False, "enabled": True}]

# LunaHook Dual Translation
lunahook_dual_translate_enabled = False
lunahook_dual_mode = "manual"  # "manual" (hotkey on demand) or "auto" (full pipeline)
lunahook_stage1_src = "ja"
lunahook_stage1_tgt = "en"
lunahook_stage1_engine = "google_api"  # "google_api", "google", "translators"
lunahook_stage2_src = "en"
lunahook_stage2_tgt = "tr"
lunahook_stage2_engine = "google_api"  # "google_api", "google2", "translators"
last_lunahook_orig_text = ""
last_lunahook_stage1_text = ""
last_lunahook_stage2_text = ""
last_lunahook_thread_info = None
lunahook_log_history = []

# LunaHook Rendering & Display Settings (Box vs Inpaint)
lunahook_render_mode = "box"          # "box" (Semi-Transparent Subtitle Box) or "inpaint" (Direct In-Game Inpaint)
lunahook_auto_hide_on_text = False    # Instantly hide overlay when new dialogue is detected until translation is ready
lunahook_inpaint_region = None        # Dedicated Region [x1, y1, x2, y2] for LunaHook Inpaint (independent of profiles)
last_detected_char_h = 24             # Cache of verified character height in active session
lunahook_inpaint_visible = False      # Track visibility of LunaHook Inpaint overlay to coalesce clear calls
lunahook_box_visible = False          # Track visibility of LunaHook Subtitle Box to coalesce clear calls
lunahook_current_sequence_id = 0      # Global sequence ID to cleanly drop outdated render passes
lunahook_clean_bg = None              # Cache of inpainted background for instant Stage 2 envelope reuse
lunahook_clean_bg_seq_id = 0          # Sequence ID corresponding to lunahook_clean_bg
lunahook_last_text_groups = []        # Cache of detected dialogue text groups for Stage 2
lunahook_last_geom = None             # Cache of region geometry for Stage 2

accumulated_inpaint_canvas = None     # Cached PIL RGBA image of the active inpaint canvas
accumulated_envelopes = []            # Cached bounding envelopes for accumulated inpaint
last_rendered_envelopes = []          # Most recently rendered text envelope list
last_turkish_translation = ""         # Latest translated Turkish string cache
last_live_translation_data = None     # Cached (ocr_data, translated_blocks) for live overlay refresh
live_sub_tsuki_mode = False           # Flag for live subtitle incremental translation mode
tsuki_buffer = []                     # Buffer for incremental new text detection
tsuki_n = ""                          # Last raw text segment in incremental mode
tsuki_tr = ""                         # Last translated text segment in incremental mode
lunahook_last_rendered_seq_id = 0     # Highest sequence ID that completed inpaint rendering

# General Runtime & Background Worker States
processor = None                      # Global UI QueueProcessor instance
main_window_instance = None           # Active main window reference
cached_overlay_hwnds = []             # List of overlay HWNDs excluded from screen capture
config_loaded = False                 # Flag indicating config.json has been loaded
is_box_translate = False              # Flag indicating subtitle box translation mode is active
live_translation_success = False      # Status flag of the most recent translation pass
empty_ticks = 0                       # Consecutive frames with no detected text
last_raw_ocr_text = ""                # Raw uncleaned OCR output of previous pass
last_seen_text_clean = ""             # Normalized OCR string from previous pass
live_sub_box_style = "Brackets"       # Visual style preset for the subtitle box frame
tsuki_layout = None                   # Layout cache for Tsuki incremental text detection
_is_simulating = False                # Guard flag for programmatic input events
_program_hotkeys = {}                 # Active application-level global keybindings
_typing_hook_fn = None                # Keyboard hook handler reference
is_assigning_hotkey = False           # UI modal flag when listening for key combination



# Local AI (GGUF / Vulcan) Translation Engine
import os
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
_default_models_dir = r"F:\hf_cache\modules" if os.path.isdir(r"F:\hf_cache\modules") else os.path.join(ROOT_DIR, "models")

local_models_dir = _default_models_dir
local_active_model = "Hy-MT3-1.8B-Q4_K_M.gguf"
local_gpu_layers = -1
local_vram_status = "unloaded"        # "unloaded", "loading", "loaded", "error"
local_loaded_model_name = ""
custom_local_models = []              # Persisted user-added custom GGUF metadata dicts
auto_load_local_model = False
