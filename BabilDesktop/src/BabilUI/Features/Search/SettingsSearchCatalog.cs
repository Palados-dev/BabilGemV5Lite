namespace BabilUI.Features.Search;

/// <summary>
/// Metadata entry describing one searchable setting card across the application workspaces.
/// </summary>
public sealed record SettingsSearchEntry(
    string CardId,
    string WorkspaceId,
    int TabIndex,
    string IconResourceKey,
    string TitleKey,
    string WorkspaceTitleKey,
    string? TabTitleKey,
    string[] LabelKeys,
    string[] ExtraKeywords);

/// <summary>
/// Central catalog of every searchable setting card across all workspaces, referencing real
/// localization keys so both Turkish and English queries resolve accurately.
/// </summary>
public static class SettingsSearchCatalog
{
    public static IReadOnlyList<SettingsSearchEntry> Entries { get; } =
    [
        // ─── Home / Dashboard ───
        new(
            CardId: "dashboard.quick_controls",
            WorkspaceId: "dashboard",
            TabIndex: 0,
            IconResourceKey: "IconDashboard",
            TitleKey: "card_quick_ctrl",
            WorkspaceTitleKey: "nav_dashboard",
            TabTitleKey: null,
            LabelKeys:
            [
                "mode_cv2_inpaint", "mode_cv2_inpaint_desc",
                "mode_manga_aot", "mode_manga_aot_desc",
                "mode_lama_inpaint", "mode_lama_inpaint_desc",
                "mode_box_translate", "mode_box_translate_desc",
                "mode_live_inpaint", "mode_live_inpaint_desc",
                "mode_live_sub", "mode_live_sub_desc",
                "mode_tsuki_mod", "mode_tsuki_mod_desc",
                "mode_target_word", "mode_target_word_desc",
            ],
            ExtraKeywords:
            [
                "inpaint", "opencv", "cv2", "telea", "aot", "aot-gan", "lama", "box translate",
                "live inpaint", "live subtitle", "canli", "altyazi", "tsuki", "hedef kelime",
                "target word", "hizli kontrol", "quick controls", "mod", "mode",
            ]),
        new(
            CardId: "dashboard.profile_mgmt",
            WorkspaceId: "dashboard",
            TabIndex: 0,
            IconResourceKey: "IconDashboard",
            TitleKey: "card_prof_mgmt",
            WorkspaceTitleKey: "nav_dashboard",
            TabTitleKey: null,
            LabelKeys:
            [
                "tt_profile_select", "tt_profile_add", "tt_profile_rename",
                "tt_profile_del", "btn_select_region_quick", "card_profile",
            ],
            ExtraKeywords:
            [
                "profile", "profil", "region", "bolge", "alan", "sec", "ekle", "sil", "yeniden adlandir",
            ]),

        // ─── Translation & AI ───
        new(
            CardId: "translation.engines",
            WorkspaceId: "translation",
            TabIndex: 0,
            IconResourceKey: "IconTranslate",
            TitleKey: "card_chrome",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_engines_langs",
            LabelKeys:
            [
                "lbl_active_engine", "tt_engine_select",
                "btn_select_chrome", "tt_btn_chrome",
                "btn_clear_chrome_cache", "tt_clear_chrome_cache",
                "cb_auto_start_chrome", "tt_auto_chrome",
                "cb_chrome_daemon_mode", "tt_chrome_daemon_mode",
                "cb_auto_load_local_model", "tt_auto_load_local_model",
            ],
            ExtraKeywords:
            [
                "translation", "ceviri", "engine", "motor", "google", "yandex", "bing",
                "chrome", "js", "rpc", "api", "daemon", "cache", "onbellek", "local", "yerel",
            ]),
        new(
            CardId: "translation.languages",
            WorkspaceId: "translation",
            TabIndex: 0,
            IconResourceKey: "IconTranslate",
            TitleKey: "card_lang_settings",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_engines_langs",
            LabelKeys:
            [
                "lbl_src_lang", "tt_src_lang",
                "lbl_target_lang", "tt_target_lang",
                "btn_quick_swap",
            ],
            ExtraKeywords:
            [
                "language", "dil", "kaynak", "hedef", "source", "target",
                "japanese", "japonca", "english", "ingilizce", "turkish", "turkce", "chinese", "korean",
            ]),
        new(
            CardId: "translation.local_ai",
            WorkspaceId: "translation",
            TabIndex: 1,
            IconResourceKey: "IconTranslate",
            TitleKey: "card_local_ai",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_local_ai",
            LabelKeys:
            [
                "lbl_local_models_folder", "btn_browse_models_folder", "tt_browse_models_folder",
                "btn_rescan_models", "lbl_active_local_model", "tt_active_local_model",
                "btn_delete_active_model", "btn_purge_local_vram", "tt_purge_local_vram",
                "engine_local_llm", "engine_desc_local_llm",
            ],
            ExtraKeywords:
            [
                "local ai", "yerel ai", "gguf", "llm", "vulkan", "vram", "gpu",
                "offline", "internetsiz", "model", "klasor", "folder", "purge", "unload", "bosalt",
            ]),
        new(
            CardId: "translation.quickmt",
            WorkspaceId: "translation",
            TabIndex: 1,
            IconResourceKey: "IconTranslate",
            TitleKey: "card_quickmt_title",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_local_ai",
            LabelKeys:
            [
                "desc_quickmt_card", "btn_quickmt_open_panel", "lbl_quickmt_from",
                "lbl_quickmt_to", "lbl_quickmt_installed_list", "engine_desc_quickmt",
            ],
            ExtraKeywords:
            [
                "quickmt", "ctranslate2", "sentencepiece", "cpu", "0 vram", "offline", "internetsiz",
                "nmt", "small", "kucuk model", "dil cifti", "language pair", "en-tr", "tr-en", "ja-en",
            ]),
        new(
            CardId: "translation.model_downloads",
            WorkspaceId: "translation",
            TabIndex: 1,
            IconResourceKey: "IconTranslate",
            TitleKey: "lbl_available_downloads",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_local_ai",
            LabelKeys:
            [
                "btn_delete_model", "tt_delete_model", "lbl_model_installed_badge",
            ],
            ExtraKeywords:
            [
                "download", "indir", "catalog", "katalog", "hy-mt", "hymt", "gemma", "plamo", "qwen", "gguf", "model",
            ]),
        new(
            CardId: "translation.custom_download",
            WorkspaceId: "translation",
            TabIndex: 1,
            IconResourceKey: "IconTranslate",
            TitleKey: "lbl_custom_download_title",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_local_ai",
            LabelKeys:
            [
                "ph_custom_download_url", "tt_custom_download",
            ],
            ExtraKeywords:
            [
                "url", "link", "huggingface", "custom model", "ozel model", "gguf", "indir", "download",
            ]),
        new(
            CardId: "translation.quick_translate",
            WorkspaceId: "translation",
            TabIndex: 2,
            IconResourceKey: "IconTranslate",
            TitleKey: "card_quick_translate",
            WorkspaceTitleKey: "nav_translation_ai",
            TabTitleKey: "tab_quick_translate",
            LabelKeys:
            [
                "btn_quick_translate", "btn_quick_swap", "btn_quick_clear", "btn_quick_copy",
                "ph_quick_translate_src", "ph_quick_translate_tgt",
            ],
            ExtraKeywords:
            [
                "quick translate", "hizli ceviri", "metin cevir", "text translate", "test",
            ]),

        // ─── Overlays & OCR ───
        new(
            CardId: "overlays.ocr_model",
            WorkspaceId: "overlays",
            TabIndex: 0,
            IconResourceKey: "IconLayers",
            TitleKey: "card_ocr_model",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_ocr_live",
            LabelKeys:
            [
                "lbl_active_ocr", "tt_ocr_model",
                "cb_rapid_fast", "tt_rapid_fast",
                "cb_smart_bg_filter", "tt_smart_bg_filter",
                "cb_vertical_sign_filter", "tt_vertical_sign_filter",
                "ocr_tier_desc_tiny", "ocr_tier_desc_small", "ocr_tier_desc_medium",
            ],
            ExtraKeywords:
            [
                "ocr", "ppocr", "pp-ocr", "rapidocr", "tiny", "small", "medium",
                "fast mode", "hizli mod", "background filter", "arka plan filtresi", "vertical", "dikey", "directml",
            ]),
        new(
            CardId: "overlays.live_mode",
            WorkspaceId: "overlays",
            TabIndex: 0,
            IconResourceKey: "IconLayers",
            TitleKey: "card_mode_capture",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_ocr_live",
            LabelKeys:
            [
                "cb_live_subtitle", "tt_live_toggle",
                "cb_live_inpaint", "tt_live_inpaint",
                "cb_tsuki_mode", "tt_tsuki_mode",
                "lbl_ocr_interval",
            ],
            ExtraKeywords:
            [
                "live", "canli", "subtitle", "altyazi", "inpaint", "tsuki",
                "interval", "tarama hizi", "scan", "realtime", "gercek zamanli",
            ]),
        new(
            CardId: "overlays.auto_hide",
            WorkspaceId: "overlays",
            TabIndex: 0,
            IconResourceKey: "IconLayers",
            TitleKey: "cb_auto_hide",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_ocr_live",
            LabelKeys:
            [
                "tt_auto_hide", "lbl_auto_hide_desc", "lbl_hide_delay",
            ],
            ExtraKeywords:
            [
                "auto hide", "otomatik gizle", "delay", "gecikme", "sure", "overlay", "katman",
            ]),
        new(
            CardId: "overlays.inpaint_typography",
            WorkspaceId: "overlays",
            TabIndex: 1,
            IconResourceKey: "IconLayers",
            TitleKey: "card_text_styling",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_inpaint_typo",
            LabelKeys:
            [
                "lbl_font", "tt_font", "lbl_font_favorite_tt",
                "cb_bold", "cb_enable_outline", "tt_text_stroke", "lbl_thickness",
                "lbl_text_color_btn", "lbl_outline_color_btn",
                "cb_inpaint_font_auto", "tt_inpaint_font_size", "lbl_live_preview",
            ],
            ExtraKeywords:
            [
                "font", "yazi tipi", "typography", "tipografi", "inpaint", "bold", "kalin",
                "outline", "stroke", "kontur", "cerceve", "kalinlik", "thickness",
                "renk", "color", "boyut", "size", "text", "metin", "favori", "preview",
            ]),
        new(
            CardId: "overlays.placement_mode",
            WorkspaceId: "overlays",
            TabIndex: 1,
            IconResourceKey: "IconLayers",
            TitleKey: "lbl_placement_mode",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_inpaint_typo",
            LabelKeys:
            [
                "tt_placement_mode", "pm_dialogue_box", "pm_accurate_flow", "pm_accurate",
            ],
            ExtraKeywords:
            [
                "placement", "yerlesim", "layout", "dialogue", "diyalog", "accurate flow", "akici", "satir",
            ]),
        new(
            CardId: "overlays.box_overlay",
            WorkspaceId: "overlays",
            TabIndex: 2,
            IconResourceKey: "IconLayers",
            TitleKey: "box_overlay_section_title",
            WorkspaceTitleKey: "nav_overlays_ocr",
            TabTitleKey: "tab_box_overlay",
            LabelKeys:
            [
                "box_overlay_section_hint", "box_overlay_layout_lbl", "box_overlay_vis_lbl",
                "box_overlay_hide_delay_lbl", "box_overlay_bg_opacity_lbl", "box_overlay_text_opacity_lbl",
                "lbl_font_family", "box_overlay_font_size_lbl", "box_overlay_text_align_lbl",
                "box_overlay_bold_cb", "box_overlay_stroke_cb", "box_overlay_locked_cb",
                "box_overlay_dynamic_expand_cb", "box_overlay_text_color_lbl", "box_overlay_stroke_color_lbl",
                "box_overlay_btn_preview", "box_overlay_btn_reset",
            ],
            ExtraKeywords:
            [
                "box", "kutu", "overlay", "subtitle", "altyazi", "opacity", "opaklik", "saydamlik",
                "seffaflik", "bar", "serit", "peek", "align", "hizalama", "font", "yazi tipi",
                "boyut", "size", "kilit", "lock", "expand", "genisleme", "reset", "sifirla", "preview", "onizleme",
            ]),

        // ─── LunaHook Studio ───
        new(
            CardId: "lunahook.game_hooks",
            WorkspaceId: "lunahook",
            TabIndex: 0,
            IconResourceKey: "IconHook",
            TitleKey: "lunahook_card_proc_hooks",
            WorkspaceTitleKey: "nav_lunahook_studio",
            TabTitleKey: "tab_game_hooks",
            LabelKeys:
            [
                "lunahook_btn_browse_exe", "lunahook_btn_launch_game", "lunahook_lbl_running_procs",
                "lunahook_attach", "lunahook_detach", "lunahook_cb_auto_reconnect",
                "lunahook_active_stream", "lunahook_send_hook", "lunahook_flush_delay",
                "lunahook_delay_hint", "dropzone_hint",
            ],
            ExtraKeywords:
            [
                "lunahook", "hook", "kanca", "textractor", "process", "surec", "oyun", "game",
                "exe", "attach", "baglan", "detach", "ayir", "reconnect", "flush", "delay", "gecikme", "stream",
            ]),
        new(
            CardId: "lunahook.render_mode",
            WorkspaceId: "lunahook",
            TabIndex: 0,
            IconResourceKey: "IconHook",
            TitleKey: "lunahook_card_render_inpaint",
            WorkspaceTitleKey: "nav_lunahook_studio",
            TabTitleKey: "tab_game_hooks",
            LabelKeys:
            [
                "lunahook_mode_box", "lunahook_mode_box_desc",
                "lunahook_mode_inpaint", "lunahook_mode_inpaint_desc",
                "lunahook_cb_send_to_box", "lunahook_auto_hide",
                "lunahook_inpaint_model_title", "lunahook_inpaint_fast_clean",
                "lunahook_inpaint_deep_ai", "lunahook_inpaint_lama", "lunahook_btn_select_region",
            ],
            ExtraKeywords:
            [
                "lunahook", "render", "inpaint", "opencv", "cv2", "aot", "lama", "box", "kutu",
                "bolge", "region", "auto hide", "gizle",
            ]),
        new(
            CardId: "lunahook.live_stream",
            WorkspaceId: "lunahook",
            TabIndex: 1,
            IconResourceKey: "IconHook",
            TitleKey: "tab_live_stream",
            WorkspaceTitleKey: "nav_lunahook_studio",
            TabTitleKey: "tab_live_stream",
            LabelKeys:
            [
                "lunahook_log_search_ph", "lunahook_cb_autoscroll", "lbl_lunahook_trigger_s2_now",
                "lunahook_col_raw_title", "lunahook_btn_copy_latest", "lunahook_btn_copy_all",
            ],
            ExtraKeywords:
            [
                "lunahook", "stream", "akis", "diyalog", "dialogue", "autoscroll", "otomatik kaydir", "canli",
            ]),
        new(
            CardId: "lunahook.dual_pipeline",
            WorkspaceId: "lunahook",
            TabIndex: 2,
            IconResourceKey: "IconHook",
            TitleKey: "lunahook_dual_title",
            WorkspaceTitleKey: "nav_lunahook_studio",
            TabTitleKey: "tab_dual_pipeline",
            LabelKeys:
            [
                "lunahook_dual_enable", "lunahook_dual_mode_manual", "lunahook_dual_mode_auto",
                "lunahook_target_word", "lunahook_stage1_title", "lunahook_stage2_title",
                "lunahook_dual_shortcut_lbl", "lunahook_dual_shortcut_hint",
            ],
            ExtraKeywords:
            [
                "dual", "cift", "ceviri", "stage 1", "stage 2", "asama", "pipeline", "lunahook", "kisayol", "hotkey",
            ]),
        new(
            CardId: "lunahook.regex_filters",
            WorkspaceId: "lunahook",
            TabIndex: 3,
            IconResourceKey: "IconHook",
            TitleKey: "lunahook_regex_title",
            WorkspaceTitleKey: "nav_lunahook_studio",
            TabTitleKey: "tab_regex_filters",
            LabelKeys:
            [
                "lunahook_regex_enable", "lunahook_regex_desc", "lunahook_regex_quick_add",
                "lunahook_col_pattern", "lunahook_col_replace", "lunahook_regex_btn_add",
            ],
            ExtraKeywords:
            [
                "regex", "filtre", "filter", "replace", "degistir", "pattern", "desen", "temizle", "lunahook",
            ]),

        // ─── Upscale & Capture ───
        new(
            CardId: "upscale.magpie_pipeline",
            WorkspaceId: "upscale",
            TabIndex: 0,
            IconResourceKey: "IconUpscale",
            TitleKey: "anime4k_title",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_realtime_upscaler",
            LabelKeys:
            [
                "anime4k_subtitle", "anime4k_target_window", "upscale_profile_label",
                "upscale_engine_label", "upscale_cunny_denoise_cb", "upscale_anime4k_480p_cb",
                "lbl_upscale_manual_section", "anime4k_mode_label", "upscale_resampler_label",
                "upscale_cas_enable", "anime4k_fps_label", "anime4k_fill_screen",
            ],
            ExtraKeywords:
            [
                "upscale", "olcekleme", "magpie", "anime4k", "cunny", "cunny2", "fsrcnnx",
                "scaleforce", "shader", "cas", "keskinlestirme", "sharpen", "resampler",
                "lanczos", "jinc", "bicubic", "fps", "limit", "fill screen", "tam ekran", "denoise", "480p",
            ]),
        new(
            CardId: "upscale.borderless",
            WorkspaceId: "upscale",
            TabIndex: 0,
            IconResourceKey: "IconUpscale",
            TitleKey: "borderless_card_title",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_realtime_upscaler",
            LabelKeys:
            [
                "borderless_desc", "borderless_shortcut_lbl", "action_toggle_borderless_fullscreen_desc",
            ],
            ExtraKeywords:
            [
                "borderless", "cercevesiz", "fullscreen", "tam ekran", "pencere", "window", "kisayol", "hotkey",
            ]),
        new(
            CardId: "upscale.ss_upscale",
            WorkspaceId: "upscale",
            TabIndex: 0,
            IconResourceKey: "IconUpscale",
            TitleKey: "anime4k_ss_upscale",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_realtime_upscaler",
            LabelKeys:
            [
                "anime4k_ss_upscale_desc",
            ],
            ExtraKeywords:
            [
                "screenshot", "ekran goruntusu", "upscale", "anime4k", "ai", "ss",
            ]),
        new(
            CardId: "upscale.ss_format",
            WorkspaceId: "upscale",
            TabIndex: 1,
            IconResourceKey: "IconUpscale",
            TitleKey: "lbl_screenshot_standard_section",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_screenshot_pipeline",
            LabelKeys:
            [
                "lbl_screenshot_take_now", "lbl_screenshot_format", "tt_screenshot_format",
                "lbl_screenshot_quality", "tt_screenshot_quality", "lbl_screenshot_lossless_note",
            ],
            ExtraKeywords:
            [
                "screenshot", "ekran goruntusu", "ss", "format", "webp", "avif", "jxl",
                "png", "jpg", "jpeg", "lossless", "kayipsiz", "quality", "kalite", "effort", "speed",
            ]),
        new(
            CardId: "upscale.ss_paths",
            WorkspaceId: "upscale",
            TabIndex: 1,
            IconResourceKey: "IconUpscale",
            TitleKey: "lbl_screenshot_paths_section",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_screenshot_pipeline",
            LabelKeys:
            [
                "lbl_screenshot_raw_dir", "tt_screenshot_raw_dir",
                "lbl_screenshot_processed_dir", "tt_screenshot_processed_dir",
                "btn_screenshot_browse", "btn_screenshot_open",
            ],
            ExtraKeywords:
            [
                "screenshot", "ekran goruntusu", "folder", "klasor", "dizin", "path", "yol", "raw", "ham", "processed", "islenmis", "kayit",
            ]),
        new(
            CardId: "upscale.ss_cg",
            WorkspaceId: "upscale",
            TabIndex: 1,
            IconResourceKey: "IconUpscale",
            TitleKey: "lbl_screenshot_cg_section",
            WorkspaceTitleKey: "nav_upscale_screenshots",
            TabTitleKey: "tab_screenshot_pipeline",
            LabelKeys:
            [
                "cb_screenshot_cg_mode", "tt_screenshot_cg_mode", "lbl_screenshot_cg_format",
            ],
            ExtraKeywords:
            [
                "cg", "smart cg", "akilli cg", "koruma", "protection", "screenshot", "ekran goruntusu", "webp", "avif", "jxl", "png",
            ]),

        // ─── Keybinds & Vocabulary ───
        new(
            CardId: "keybinds.global",
            WorkspaceId: "keybinds",
            TabIndex: 0,
            IconResourceKey: "IconKeyboard",
            TitleKey: "card_global_binds",
            WorkspaceTitleKey: "nav_keybinds_vocab",
            TabTitleKey: "tab_hotkeys_macros",
            LabelKeys:
            [
                "action_set_region", "action_toggle_region_lock", "action_toggle_engine",
                "action_toggle_ocr_engine", "action_toggle_auto_hide", "action_live_sub",
                "action_toggle_input_lock", "action_take_screenshot",
                "action_toggle_anime4k_theater", "action_toggle_borderless_fullscreen",
                "action_lunahook_dual_translate",
            ],
            ExtraKeywords:
            [
                "hotkey", "shortcut", "keybind", "kisayol", "tus", "global", "genel",
                "kilit", "lock", "screenshot", "bolge", "region", "fare", "mouse",
            ]),
        new(
            CardId: "keybinds.profile",
            WorkspaceId: "keybinds",
            TabIndex: 0,
            IconResourceKey: "IconKeyboard",
            TitleKey: "shell_active_profile_binds",
            WorkspaceTitleKey: "nav_keybinds_vocab",
            TabTitleKey: "tab_hotkeys_macros",
            LabelKeys:
            [
                "action_translate", "action_hide", "action_activate",
            ],
            ExtraKeywords:
            [
                "profile", "profil", "hotkey", "keybind", "kisayol", "tus", "cevir", "translate", "gizle", "hide",
            ]),
        new(
            CardId: "keybinds.macros",
            WorkspaceId: "keybinds",
            TabIndex: 0,
            IconResourceKey: "IconKeyboard",
            TitleKey: "btn_add_macro",
            WorkspaceTitleKey: "nav_keybinds_vocab",
            TabTitleKey: "tab_hotkeys_macros",
            LabelKeys:
            [
                "lbl_keybinds_macros_empty",
            ],
            ExtraKeywords:
            [
                "macro", "makro", "simulasyon", "simulation", "oyun", "game", "tus atama", "remap",
            ]),
        new(
            CardId: "keybinds.target_word",
            WorkspaceId: "keybinds",
            TabIndex: 1,
            IconResourceKey: "IconKeyboard",
            TitleKey: "card_target_word",
            WorkspaceTitleKey: "nav_keybinds_vocab",
            TabTitleKey: "tab_target_word",
            LabelKeys:
            [
                "target_word_desc", "cb_target_word", "tt_target_word",
                "cb_block_keyboard", "tt_block_keyboard",
                "lbl_wl_speed", "lbl_popup_duration",
            ],
            ExtraKeywords:
            [
                "target word", "hedef kelime", "vocab", "kelime", "ogrenme", "learning",
                "klavye engelle", "block keyboard", "popup", "sozluk", "dictionary",
            ]),
        new(
            CardId: "keybinds.excluded_keys",
            WorkspaceId: "keybinds",
            TabIndex: 1,
            IconResourceKey: "IconKeyboard",
            TitleKey: "lbl_excluded_keys",
            WorkspaceTitleKey: "nav_keybinds_vocab",
            TabTitleKey: "tab_target_word",
            LabelKeys:
            [
                "desc_excluded_keys", "btn_add_excluded_key", "lbl_no_excluded_keys",
            ],
            ExtraKeywords:
            [
                "excluded", "haric", "wasd", "tus", "key", "klavye", "engelleme", "whitelist",
            ]),

        // ─── Appearance & Settings ───
        new(
            CardId: "appearance.theme_branch",
            WorkspaceId: "appearance",
            TabIndex: 0,
            IconResourceKey: "IconPalette",
            TitleKey: "card_theme_branch",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_themes_colors",
            LabelKeys:
            [
                "branch_dark", "branch_light", "shell_theme_toggle",
            ],
            ExtraKeywords:
            [
                "theme", "tema", "dark", "light", "koyu", "karanlik", "acik", "aydinlik", "mode", "mod",
            ]),
        new(
            CardId: "appearance.theme_presets",
            WorkspaceId: "appearance",
            TabIndex: 0,
            IconResourceKey: "IconPalette",
            TitleKey: "card_theme_presets",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_themes_colors",
            LabelKeys:
            [
                "lbl_active_preset_badge",
            ],
            ExtraKeywords:
            [
                "preset", "tema", "theme", "palet", "palette", "oled", "rose", "emerald", "amber", "purple", "renk",
            ]),
        new(
            CardId: "appearance.saved_themes",
            WorkspaceId: "appearance",
            TabIndex: 0,
            IconResourceKey: "IconPalette",
            TitleKey: "card_saved_custom_themes",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_themes_colors",
            LabelKeys:
            [
                "desc_saved_custom_themes", "btn_saved_theme_save", "ph_saved_theme_name",
            ],
            ExtraKeywords:
            [
                "saved theme", "kayitli tema", "ozel tema", "custom theme", "kaydet", "save",
            ]),
        new(
            CardId: "appearance.gradient_studio",
            WorkspaceId: "appearance",
            TabIndex: 0,
            IconResourceKey: "IconPalette",
            TitleKey: "grad_studio_title",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_themes_colors",
            LabelKeys:
            [
                "grad_studio_desc", "grad_studio_mode_lbl", "grad_studio_angle_lbl",
                "grad_studio_start_lbl", "grad_studio_mid_lbl", "grad_studio_end_lbl",
                "grad_studio_handle_lbl", "grad_studio_curated_lbl",
            ],
            ExtraKeywords:
            [
                "gradient", "gecis", "renk gecisi", "slider", "tutamac", "aci", "angle", "2stop", "3stop", "studio",
            ]),
        new(
            CardId: "appearance.color_customizer",
            WorkspaceId: "appearance",
            TabIndex: 0,
            IconResourceKey: "IconPalette",
            TitleKey: "card_theme_customizer",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_themes_colors",
            LabelKeys:
            [
                "theme_customizer_desc", "cb_theme_auto_harmony", "desc_theme_auto_harmony",
                "btn_reset_theme_colors", "btn_reset_all_theme",
            ],
            ExtraKeywords:
            [
                "color", "renk", "token", "accent", "vurgu", "background", "arka plan",
                "harmony", "uyum", "sifirla", "reset", "customizer", "ozellestir",
            ]),
        new(
            CardId: "appearance.ui_language",
            WorkspaceId: "appearance",
            TabIndex: 1,
            IconResourceKey: "IconPalette",
            TitleKey: "card_ui_language",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_general_settings",
            LabelKeys:
            [
                "tt_ui_language",
            ],
            ExtraKeywords:
            [
                "language", "dil", "arayuz", "interface", "turkce", "turkish", "english", "ingilizce", "tr", "en",
            ]),
        new(
            CardId: "appearance.interaction",
            WorkspaceId: "appearance",
            TabIndex: 1,
            IconResourceKey: "IconPalette",
            TitleKey: "lbl_general_interaction",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_general_settings",
            LabelKeys:
            [
                "cb_mouse_wheel_adjust", "desc_mouse_wheel_adjust", "tt_mouse_wheel_adjust",
            ],
            ExtraKeywords:
            [
                "mouse", "fare", "wheel", "tekerlek", "scroll", "kaydirma", "slider", "etkilesim", "interaction",
            ]),
        new(
            CardId: "appearance.notifications",
            WorkspaceId: "appearance",
            TabIndex: 1,
            IconResourceKey: "IconPalette",
            TitleKey: "lbl_general_notifications",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_general_settings",
            LabelKeys:
            [
                "lbl_notif_duration", "tt_notif_duration", "desc_notif_duration", "btn_test_toast",
            ],
            ExtraKeywords:
            [
                "toast", "notification", "bildirim", "sure", "duration", "popup", "delay", "test",
            ]),
        new(
            CardId: "appearance.diagnostics",
            WorkspaceId: "appearance",
            TabIndex: 1,
            IconResourceKey: "IconPalette",
            TitleKey: "lbl_system_diagnostics",
            WorkspaceTitleKey: "nav_appearance_settings",
            TabTitleKey: "tab_general_settings",
            LabelKeys:
            [
                "lbl_app_version_info", "lbl_backend_status", "btn_sidebar_purge_vram", "btn_restart_backend",
            ],
            ExtraKeywords:
            [
                "system", "sistem", "diagnostics", "tanilama", "version", "surum",
                "backend", "arka uc", "restart", "yeniden baslat", "vram", "purge", "temizle",
            ]),

        // ─── Logs & History ───
        new(
            CardId: "logs.workspace",
            WorkspaceId: "logs",
            TabIndex: 0,
            IconResourceKey: "IconLogs",
            TitleKey: "logs_title",
            WorkspaceTitleKey: "nav_logs_history",
            TabTitleKey: null,
            LabelKeys:
            [
                "lbl_logs_search_ph", "lbl_logs_open_history", "lbl_sys_logs", "search_card_logs_desc",
            ],
            ExtraKeywords:
            [
                "logs", "log", "kayit", "kayitlar", "history", "gecmis", "ocr", "ceviri", "error", "hata", "sistem",
            ]),
    ];
}
