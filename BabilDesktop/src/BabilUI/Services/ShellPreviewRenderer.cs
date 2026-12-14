using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using BabilDesktop.Shared.Ipc;
using BabilUI.Localization;
using BabilUI.Windows;

namespace BabilUI.Services;

/// <summary>
/// Renders offscreen PNG previews of SplashWindow and MainWindow states using RenderTargetBitmap.
/// </summary>
public static class ShellPreviewRenderer
{
    public static IReadOnlyList<string> RenderAll(string outputDirectory, string? overridePreset = null)
    {
        if (string.IsNullOrWhiteSpace(outputDirectory))
        {
            throw new ArgumentException("Output directory cannot be empty.", nameof(outputDirectory));
        }

        Directory.CreateDirectory(outputDirectory);
        var generated = new List<string>(5);

        string prevLang = Loc.Instance.CurrentLanguage;
        var prevPalette = ThemeService.Instance.CurrentPalette;
        try
        {
            Loc.Instance.SetLanguage("tr");

            // 1. Splash preview
            string splashPreset = string.IsNullOrWhiteSpace(overridePreset) ? "default_dark" : overridePreset;
            string splashBranch = splashPreset.Contains("light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
            ThemeService.Instance.ApplyTheme(splashBranch, splashPreset);

            using var store = new AppStateStore();
            store.ApplyBootProgress(new BootProgressPayload
            {
                Stage = "loading_models",
                Percent = 72,
                Detail = "DirectML PP-OCRv6 / LaMa / Vulkan GGUF"
            });

            var splash = new SplashWindow(store);
            string splashOut = Path.Combine(outputDirectory, "splash.png");
            RenderWindowContentToPng(splash, 460, 242, splashOut);
            splash.Close();
            generated.Add(splashOut);

            // 2. Main shell presets
            (string FileName, string Branch, string Preset, bool Collapsed, string WorkspaceId)[] specs =
            [
                ("main_default_dark.png", "dark", string.IsNullOrWhiteSpace(overridePreset) ? "default_dark" : overridePreset, false, "dashboard"),
                ("main_oled_dark.png", "dark", "oled_dark", false, "lunahook"),
                ("main_default_light.png", "light", "default_light", false, "translation"),
                ("main_collapsed.png", "dark", "default_dark", true, "overlays"),
            ];

            foreach (var spec in specs)
            {
                ThemeService.Instance.ApplyTheme(spec.Branch, spec.Preset);
                using AppStateStore mainStore = CreateRichSampleStore(inputLocked: spec.Collapsed);
                var win = new MainWindow(mainStore);
                win.ViewModel.SelectWorkspaceById(spec.WorkspaceId);
                win.ViewModel.IsSidebarCollapsed = spec.Collapsed;

                string outPath = Path.Combine(outputDirectory, spec.FileName);
                RenderWindowContentToPng(win, 1240, 780, outPath);
                generated.Add(outPath);
                win.ViewModel.Dispose();
                win.Close();
            }
        }
        finally
        {
            ThemeService.Instance.ApplyPalette(prevPalette);
            Loc.Instance.SetLanguage(prevLang);
        }

        return generated;
    }

    public static IReadOnlyList<string> RenderPhase4Previews(string outputDirectory)
    {
        if (string.IsNullOrWhiteSpace(outputDirectory))
        {
            throw new ArgumentException("Output directory cannot be empty.", nameof(outputDirectory));
        }

        Directory.CreateDirectory(outputDirectory);
        var generated = new List<string>(9);

        string prevLang = Loc.Instance.CurrentLanguage;
        var prevPalette = ThemeService.Instance.CurrentPalette;
        try
        {
            Loc.Instance.SetLanguage("tr");

            (string FileName, string Branch, string Preset, string WorkspaceId, int TabIndex)[] specs =
            [
                ("p4_dashboard_dark.png",            "dark",  "default_dark",  "dashboard",   0),
                ("p4_translation_engines_dark.png",  "dark",  "default_dark",  "translation", 0),
                ("p4_translation_local_ai_dark.png", "dark",  "default_dark",  "translation", 1),
                ("p4_translation_quick_light.png",   "light", "default_light", "translation", 2),
                ("p4_overlays_ocr_dark.png",         "dark",  "default_dark",  "overlays",    0),
                ("p4_overlays_typo_dark.png",        "dark",  "default_dark",  "overlays",    1),
                ("p4_overlays_box_dark.png",         "dark",  "default_dark",  "overlays",    2),
                ("p4_appearance_themes_dark.png",    "dark",  "default_dark",  "appearance",  0),
                ("p4_appearance_general_light.png",  "light", "default_light", "appearance",  1),
            ];

            foreach (var spec in specs)
            {
                ThemeService.Instance.ApplyTheme(spec.Branch, spec.Preset);
                AppStateStore store = CreateRichSampleStore(inputLocked: false, branch: spec.Branch, preset: spec.Preset);
                var win = new MainWindow(store);
                win.ViewModel.SelectWorkspaceById(spec.WorkspaceId);
                win.ViewModel.SelectedWorkspace.SelectedTabIndex = spec.TabIndex;

                if (spec.WorkspaceId == "translation" && spec.TabIndex == 2)
                {
                    win.ViewModel.Translation.QuickSourceText = "おはようございます！今日の天気はとてもいいですね。";
                    win.ViewModel.Translation.QuickTargetText = "Günaydın! Bugün hava gerçekten çok güzel.";
                }

                string outPath = Path.Combine(outputDirectory, spec.FileName);
                RenderWindowContentToPng(win, 1240, 780, outPath);
                generated.Add(outPath);
                win.ViewModel.Dispose();
                win.Close();
                store.Dispose();
            }
        }
        finally
        {
            ThemeService.Instance.ApplyPalette(prevPalette);
            Loc.Instance.SetLanguage(prevLang);
        }

        return generated;
    }

    public static IReadOnlyList<string> RenderPhase5Previews(string outputDirectory)
    {
        if (string.IsNullOrWhiteSpace(outputDirectory))
        {
            throw new ArgumentException("Output directory cannot be empty.", nameof(outputDirectory));
        }

        Directory.CreateDirectory(outputDirectory);
        var generated = new List<string>(9);

        string prevLang = Loc.Instance.CurrentLanguage;
        var prevPalette = ThemeService.Instance.CurrentPalette;
        try
        {
            Loc.Instance.SetLanguage("tr");

            (string FileName, string Branch, string Preset, string WorkspaceId, int TabIndex)[] specs =
            [
                ("p5_lunahook_hooks_dark.png",      "dark",  "default_dark",  "lunahook", 0),
                ("p5_lunahook_stream_dark.png",     "dark",  "default_dark",  "lunahook", 1),
                ("p5_lunahook_dual_dark.png",       "dark",  "default_dark",  "lunahook", 2),
                ("p5_lunahook_regex_dark.png",      "dark",  "default_dark",  "lunahook", 3),
                ("p5_upscale_scaler_dark.png",      "dark",  "default_dark",  "upscale",  0),
                ("p5_upscale_screenshots_light.png","light", "default_light", "upscale",  1),
                ("p5_keybinds_hotkeys_dark.png",    "dark",  "default_dark",  "keybinds", 0),
                ("p5_keybinds_vocab_light.png",     "light", "default_light", "keybinds", 1),
                ("p5_logs_history_dark.png",        "dark",  "default_dark",  "logs",     0),
            ];

            foreach (var spec in specs)
            {
                ThemeService.Instance.ApplyTheme(spec.Branch, spec.Preset);
                AppStateStore store = CreateRichSampleStore(inputLocked: false, branch: spec.Branch, preset: spec.Preset);
                SeedPhase5SampleData(store);

                var win = new MainWindow(store);
                win.ViewModel.LunaHook.SetProcesses(
                [
                    new LunaHookProcessDto { Pid = 4820, Name = "ExampleVN.exe", Title = "Steins;Gate VN", Arch = "x64", Exe = @"C:\Games\ExampleVN\ExampleVN.exe" },
                    new LunaHookProcessDto { Pid = 9104, Name = "Game.exe", Title = "Clannad Side Stories", Arch = "x86", Exe = @"C:\Games\Clannad\Game.exe" },
                ]);
                win.ViewModel.Upscale.SetTargetWindows(
                [
                    new UpscaleWindowDto { Hwnd = 0x1204A, Title = "Steins;Gate VN (1280×720)" },
                    new UpscaleWindowDto { Hwnd = 0x188B2, Title = "Clannad Side Stories" },
                ]);

                win.ViewModel.SelectWorkspaceById(spec.WorkspaceId);
                win.ViewModel.SelectedWorkspace.SelectedTabIndex = spec.TabIndex;

                string outPath = Path.Combine(outputDirectory, spec.FileName);
                RenderWindowContentToPng(win, 1240, 780, outPath);
                generated.Add(outPath);
                win.ViewModel.Dispose();
                win.Close();
                store.Dispose();
            }
        }
        finally
        {
            ThemeService.Instance.ApplyPalette(prevPalette);
            Loc.Instance.SetLanguage(prevLang);
        }

        return generated;
    }

    private static void SeedPhase5SampleData(AppStateStore store)
    {
        using JsonDocument readyPatch = JsonDocument.Parse(JsonSerializer.Serialize(new
        {
            lunahook_installed = true,
            telemetry = new
            {
                translation_engine = "local_Hy-MT3-1.8B-Q4_K_M.gguf",
                vram_status = "loaded",
                loaded_model = "Hy-MT3-1.8B-Q4_K_M.gguf",
                lunahook_connected = true,
                lunahook_selected_pid = 4820,
                lunahook_selected_process = "ExampleVN.exe",
                lunahook_target_arch = "x64",
                ocr_count = 148,
                trans_count = 146,
                current_profile_id = "1"
            }
        }, IpcJson.Options));
        store.ApplyReadySnapshot(readyPatch.RootElement);

        store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["global_binds"] = new Dictionary<string, string>
            {
                ["set_region"] = "x",
                ["toggle_region_lock"] = "+",
                ["toggle_engine"] = "*",
                ["toggle_ocr_engine"] = "f6",
                ["toggle_input_lock"] = ".",
                ["toggle_auto_hide"] = "h",
                ["live_sub"] = "f8",
                ["take_screenshot"] = "p",
                ["toggle_anime4k_theater"] = "f11",
                ["toggle_borderless_fullscreen"] = "f10",
                ["lunahook_dual_translate"] = "f9",
            },
            ["lunahook_selected_exe"] = @"C:\Games\ExampleVN\ExampleVN.exe",
            ["lunahook_selected_process"] = "ExampleVN.exe",
            ["lunahook_saved_hooks"] = new Dictionary<string, string[]>
            {
                ["ExampleVN.exe"] = ["/HSN-4@4A210:ExampleVN.exe", "/HQ@40B900"]
            },
            ["lunahook_dual_translate_enabled"] = true,
            ["lunahook_dual_mode"] = "manual",
            ["lunahook_stage1_src"] = "ja",
            ["lunahook_stage1_tgt"] = "en",
            ["lunahook_stage1_engine"] = "local_Hy-MT3-1.8B-Q4_K_M.gguf",
            ["lunahook_stage2_src"] = "en",
            ["lunahook_stage2_tgt"] = "tr",
            ["lunahook_stage2_engine"] = "google_web_rpc",
            ["lunahook_regex_enabled"] = true,
            ["lunahook_regex_filters"] = new object[]
            {
                new { pattern = @"^\[Voice_\d+\]\s*", replace = "", is_regex = true, enabled = true },
                new { pattern = "Okabe", replace = "Okarin", is_regex = false, enabled = true },
            },
            ["upscale_profile"] = "good",
            ["upscale_engine_mode"] = "cunny2",
            ["anime4k_model"] = "cunny2-4x24",
            ["anime4k_fps_limit"] = 60,
            ["word_learning_enabled"] = true,
            ["target_word_block_keyboard"] = false,
            ["target_word_excluded_keys"] = new[] { "w", "a", "s", "d" },
            ["screenshot_format"] = "webp_lossless",
            ["screenshot_quality"] = 92,
        }, sendToBackend: false);

        store.SetProfileSimulationsLocalAndSync(
        [
            new MacroSimulationDto { Trigger = "space", Target = "enter" },
            new MacroSimulationDto { Trigger = "mouse_4", Target = "ctrl" }
        ], sendToBackend: false);

        store.AddPreviewLunahookThread(new LunaHookThreadDto { Handle = "0x104", Name = "GDI_TextOutA", Code = "/HSN-4@4A210", Count = 24, LastText = "おはようございます！" });
        store.AddPreviewLunahookDialogue(new LunaHookDialoguePayload { Ts = "23:41:08", Thread = new LunaHookThreadMetaDto { Handle = "0x104", Name = "GDI" }, Raw = "クリスティーナ、今すぐラボへ来てくれ。", S1 = "Christina, please come to the lab right now.", S2 = "Christina, hemen şimdi laboratuvara gel.", IsManualS2 = true });
        store.AddPreviewLunahookDialogue(new LunaHookDialoguePayload { Ts = "23:41:12", Thread = new LunaHookThreadMetaDto { Handle = "0x104", Name = "GDI" }, Raw = "エル・プサイ・コングルゥ。", S1 = "El Psy Kongroo.", S2 = "El Psy Kongroo.", IsManualS2 = false });

        store.AddPreviewOcrLog("おはようございます！今日の天気はとてもいいですね。", "23:40:51");
        store.AddPreviewOcrLog("これは選択された領域のOCRスキャンテストです。", "23:41:03");
        store.AddPreviewTransLog("Günaydın! Bugün hava gerçekten çok güzel.", "23:40:52");
        store.AddPreviewTransLog("Bu, seçili bölgenin OCR tarama çeviri testidir.", "23:41:04");
        store.AddPreviewSysLog("[WARN] [LunaHook] Reconnecting named pipe after scene transition.", "23:41:07");
    }

    private static AppStateStore CreateRichSampleStore(
        bool inputLocked,
        string branch = "dark",
        string preset = "default_dark")
    {
        var store = new AppStateStore();
        using JsonDocument doc = JsonDocument.Parse(JsonSerializer.Serialize(new
        {
            app_language = "tr",
            theme_branch = branch,
            theme_preset = preset,
            last_profile = "1",
            translation_engine = "local_Hy-MT3-1.8B-Q4_K_M.gguf",
            source_lang = "ja",
            target_lang = "tr",
            local_models_dir = @"C:\Babil\models",
            local_active_model = "Hy-MT3-1.8B-Q4_K_M.gguf",
            ocr_model_tier = "small",
            live_subtitle_mode = true,
            live_inpaint_mode = false,
            use_cv2_inpaint = true,
            inpaint_engine = "manga_aot",
            placement_mode = "Accurate Flow",
            text_font_family = "Segoe UI",
            trans_font_stroke = true,
            trans_stroke_width = 2,
            favorite_fonts = new[] { "Segoe UI", "Consolas" },
            global_binds = new { take_screenshot = "p" },
            profiles = new Dictionary<string, object>
            {
                ["1"] = new
                {
                    name = "Steins;Gate VN",
                    region = new[] { 240, 740, 1680, 1020 },
                    binds = new { translate = "v", hide = "z", activate = "f2" },
                    simulations = Array.Empty<object>()
                },
                ["2"] = new
                {
                    name = "RPG Dialogue",
                    region = new[] { 180, 780, 1740, 1040 },
                    binds = new { translate = "t", hide = "h", activate = "" },
                    simulations = Array.Empty<object>()
                }
            }
        }, IpcJson.Options));

        store.ApplyConfigDictionary(doc.RootElement);
        store.ApplyScannedModels(
        [
            new ScannedModelDto
            {
                Filename = "Hy-MT3-1.8B-Q4_K_M.gguf",
                Path = @"C:\Babil\models\Hy-MT3-1.8B-Q4_K_M.gguf",
                SizeStr = "1.26 GB",
                SizeBytes = 1348432160
            }
        ]);
        store.ApplyTelemetry(new TelemetryPayload
        {
            TranslationEngine = "local_Hy-MT3-1.8B-Q4_K_M.gguf",
            VramStatus = "loaded",
            LoadedModel = "Hy-MT3-1.8B-Q4_K_M.gguf",
            LunahookConnected = true,
            LunahookSelectedProcess = "ExampleVN.exe",
            InputLocked = inputLocked,
            UseCv2Inpaint = true,
            InpaintEngine = "manga_aot",
            LiveSubtitleMode = true,
            OcrCount = 148,
            TransCount = 146,
            CurrentProfileId = "1",
        });

        store.AddPreviewSysLog("[SUCCESS] [LocalLLM] Hy-MT3-1.8B-Q4_K_M.gguf loaded cleanly via Vulkan.", "23:41:02");
        store.AddPreviewSysLog("[INFO] [DirectML] PP-OCRv6 small tier initialized on GPU.", "23:41:04");
        store.AddPreviewSysLog("[INFO] [Inpaint] WDA_EXCLUDEFROMCAPTURE (0x11) verified for overlay HWND.", "23:41:05");
        return store;
    }

    private static void RenderWindowContentToPng(Window window, int width, int height, string outputPath)
    {
        if (window.Content is not FrameworkElement root)
        {
            throw new InvalidOperationException($"{window.GetType().Name} has no FrameworkElement content.");
        }

        // Preserve DataContext & resources before detaching from Window for offscreen visual measurement.
        object? dc = window.DataContext;
        ResourceDictionary winResources = window.Resources;
        window.Content = null;
        root.DataContext = dc;
        if (winResources.Count > 0)
        {
            root.Resources.MergedDictionaries.Add(winResources);
        }

        root.Width = width;
        root.Height = height;
        root.Measure(new Size(width, height));
        root.Arrange(new Rect(0, 0, width, height));
        root.UpdateLayout();

        var rtb = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        rtb.Render(root);

        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(rtb));
        using var fs = new FileStream(outputPath, FileMode.Create, FileAccess.Write, FileShare.None);
        encoder.Save(fs);
    }
}
