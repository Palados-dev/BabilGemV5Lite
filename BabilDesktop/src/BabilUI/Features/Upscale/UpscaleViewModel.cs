using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Threading;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;
using Microsoft.Win32;

namespace BabilUI.Features.Upscale;

/// <summary>
/// ViewModel for Upscale & Screenshots workspace (Magpie shader pipeline, borderless mode, dual-screenshot encoder).
/// </summary>
public sealed class UpscaleViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;
    private bool _hasAttemptedInitialWindowLoad;
    private string _lastLocaleCode = string.Empty;
    private string _pendingCaptureToken = string.Empty;

    private UpscaleWindowDto? _selectedWindow;
    private string _upscaleProfile = "good";
    private string _upscaleEngineMode = "auto";
    private bool _cunnyDenoise;
    private bool _anime4k480p;
    private string _anime4kModel = "cunny2-4x24";
    private string _upscaleResampler = "lanczos";
    private bool _casEnabled;
    private int _casSharpnessPercent = 35;
    private bool _scaleforce2x;
    private int _fpsSliderValue = 145;
    private bool _fillScreen = true;
    private bool _screenshotUpscale = true;
    private bool _isScalingActive;
    private string _pipelineSummaryText = string.Empty;
    private string _borderlessHotkeyDisplay = "F10";
    private bool _isCapturingBorderlessHotkey;

    private string _screenshotFormat = "webp_lossless";
    private int _screenshotQuality = 95;
    private int _screenshotSpeedValue = 6;
    private string _screenshotRawDir = string.Empty;
    private string _screenshotProcessedDir = string.Empty;
    private string _rawDirStatusText = string.Empty;
    private bool _isRawDirInvalid;
    private string _processedDirStatusText = string.Empty;
    private bool _isProcessedDirInvalid;
    private bool _cgModeEnabled = true;
    private string _cgFormat = "webp_lossless";
    private int _cgQuality = 90;
    private int _cgSpeedValue = 6;

    public UpscaleViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        RefreshWindowsCommand = new AsyncRelayCommand(RefreshWindowsAsync);
        ToggleScaleCommand = new AsyncRelayCommand(ToggleScaleAsync);
        CaptureBorderlessHotkeyCommand = new AsyncRelayCommand(CaptureBorderlessHotkeyAsync);
        CancelBorderlessCaptureCommand = new AsyncRelayCommand(CancelBorderlessCaptureAsync);
        ClearBorderlessHotkeyCommand = new RelayCommand(ClearBorderlessHotkey);
        ToggleBorderlessCommand = new AsyncRelayCommand(ToggleBorderlessAsync);
        BrowseRawDirCommand = new RelayCommand(BrowseRawDirectory);
        ClearRawDirCommand = new RelayCommand(ClearRawDirectory);
        OpenRawDirCommand = new RelayCommand(OpenRawDirectory);
        BrowseProcessedDirCommand = new RelayCommand(BrowseProcessedDirectory);
        ClearProcessedDirCommand = new RelayCommand(ClearProcessedDirectory);
        OpenProcessedDirCommand = new RelayCommand(OpenProcessedDirectory);
        TakeScreenshotNowCommand = new AsyncRelayCommand(TakeScreenshotNowAsync);

        Store.ConfigSynced += OnStoreConfigSynced;
        Store.KeybindCaptured += OnKeybindCaptured;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public ObservableCollection<UpscaleWindowDto> TargetWindows { get; } = [];
    public ObservableCollection<SelectOption> ProfileOptions { get; } = [];
    public ObservableCollection<SelectOption> EngineModeOptions { get; } = [];
    public ObservableCollection<SelectOption> ModelVariantOptions { get; } = [];
    public ObservableCollection<SelectOption> ResamplerOptions { get; } = [];
    public ObservableCollection<SelectOption> StandardFormatOptions { get; } = [];
    public ObservableCollection<SelectOption> CgFormatOptions { get; } = [];

    public AsyncRelayCommand RefreshWindowsCommand { get; }
    public AsyncRelayCommand ToggleScaleCommand { get; }
    public AsyncRelayCommand CaptureBorderlessHotkeyCommand { get; }
    public AsyncRelayCommand CancelBorderlessCaptureCommand { get; }
    public RelayCommand ClearBorderlessHotkeyCommand { get; }
    public AsyncRelayCommand ToggleBorderlessCommand { get; }
    public RelayCommand BrowseRawDirCommand { get; }
    public RelayCommand ClearRawDirCommand { get; }
    public RelayCommand OpenRawDirCommand { get; }
    public RelayCommand BrowseProcessedDirCommand { get; }
    public RelayCommand ClearProcessedDirCommand { get; }
    public RelayCommand OpenProcessedDirCommand { get; }
    public AsyncRelayCommand TakeScreenshotNowCommand { get; }

    public UpscaleWindowDto? SelectedWindow
    {
        get => _selectedWindow;
        set
        {
            if (SetProperty(ref _selectedWindow, value) && !_isSyncing && value is not null)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["anime4k_target_title"] = value.Title });
            }
        }
    }

    public string UpscaleProfile
    {
        get => _upscaleProfile;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string norm = value.Trim().ToLowerInvariant();
            if (SetProperty(ref _upscaleProfile, norm))
            {
                OnPropertyChanged(nameof(IsManualProfile));
                OnPropertyChanged(nameof(ShowCunnyDenoiseOption));
                OnPropertyChanged(nameof(ShowAnime4k480pOption));
                OnPropertyChanged(nameof(ShowPresetOptsBox));
                RebuildEngineModeOptions();

                if (norm == "manual" && string.Equals(_upscaleEngineMode, "auto", StringComparison.OrdinalIgnoreCase))
                {
                    _upscaleEngineMode = UpscaleCatalog.GetFamilyForModel(_anime4kModel);
                    OnPropertyChanged(nameof(UpscaleEngineMode));
                }

                ApplyPresetAndSync(save: true);
            }
        }
    }

    public string UpscaleEngineMode
    {
        get => _upscaleEngineMode;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string norm = value.Trim().ToLowerInvariant();
            if (SetProperty(ref _upscaleEngineMode, norm))
            {
                OnPropertyChanged(nameof(ShowCunnyDenoiseOption));
                OnPropertyChanged(nameof(ShowAnime4k480pOption));
                OnPropertyChanged(nameof(ShowPresetOptsBox));
                RebuildModelVariantOptions();

                if (IsManualProfile)
                {
                    _anime4kModel = UpscaleCatalog.GetDefaultModelForFamily(norm);
                    OnPropertyChanged(nameof(Anime4kModel));
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                    {
                        ["upscale_engine_mode"] = norm,
                        ["anime4k_model"] = _anime4kModel
                    });
                    RefreshManualModelFlags();
                    RefreshPipelineSummary();
                }
                else
                {
                    ApplyPresetAndSync(save: true);
                }
            }
        }
    }

    public bool CunnyDenoise
    {
        get => _cunnyDenoise;
        set
        {
            if (SetProperty(ref _cunnyDenoise, value) && !_isSyncing)
            {
                ApplyPresetAndSync(save: true);
            }
        }
    }

    public bool Anime4k480p
    {
        get => _anime4k480p;
        set
        {
            if (SetProperty(ref _anime4k480p, value) && !_isSyncing)
            {
                ApplyPresetAndSync(save: true);
            }
        }
    }

    public string Anime4kModel
    {
        get => _anime4kModel;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string canonical = UpscaleCatalog.NormalizeModelKey(value);
            if (SetProperty(ref _anime4kModel, canonical))
            {
                RefreshManualModelFlags();
                RefreshPipelineSummary();
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["anime4k_model"] = canonical });
            }
        }
    }

    public string UpscaleResampler
    {
        get => _upscaleResampler;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string norm = value.Trim().ToLowerInvariant();
            if (SetProperty(ref _upscaleResampler, norm))
            {
                RefreshPipelineSummary();
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["upscale_resampler"] = norm });
            }
        }
    }

    public bool CasEnabled
    {
        get => _casEnabled;
        set
        {
            if (SetProperty(ref _casEnabled, value))
            {
                OnPropertyChanged(nameof(IsCasSharpnessEnabled));
                RefreshPipelineSummary();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["upscale_cas_enabled"] = value });
                }
            }
        }
    }

    public int CasSharpnessPercent
    {
        get => _casSharpnessPercent;
        set
        {
            int clamped = Math.Clamp(value, 0, 100);
            if (SetProperty(ref _casSharpnessPercent, clamped))
            {
                OnPropertyChanged(nameof(CasSharpnessDisplay));
                RefreshPipelineSummary();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["upscale_cas_sharpness"] = clamped / 100.0 });
                }
            }
        }
    }

    public string CasSharpnessDisplay => $"{CasSharpnessPercent}%";
    public bool IsManualProfile => string.Equals(_upscaleProfile, "manual", StringComparison.OrdinalIgnoreCase);
    public bool ShowCunnyDenoiseOption => !IsManualProfile && string.Equals(_upscaleEngineMode, "cunny", StringComparison.OrdinalIgnoreCase);
    public bool ShowAnime4k480pOption => !IsManualProfile && string.Equals(_upscaleEngineMode, "anime4k", StringComparison.OrdinalIgnoreCase);
    public bool ShowPresetOptsBox => ShowCunnyDenoiseOption || ShowAnime4k480pOption;

    public bool IsResamplerEnabled => !UpscaleCatalog.GetModelEntry(_anime4kModel).DirectScale;
    public bool IsCasToggleEnabled => !UpscaleCatalog.GetModelEntry(_anime4kModel).DirectScale;
    public bool IsCasSharpnessEnabled =>
        UpscaleCatalog.GetModelEntry(_anime4kModel).DirectScale
            ? UpscaleCatalog.GetModelEntry(_anime4kModel).ForceCas
            : CasEnabled;

    public string PipelineSummaryText
    {
        get => _pipelineSummaryText;
        private set => SetProperty(ref _pipelineSummaryText, value);
    }

    public int FpsSliderValue
    {
        get => _fpsSliderValue;
        set
        {
            int clamped = Math.Clamp(value, 20, 145);
            if (SetProperty(ref _fpsSliderValue, clamped))
            {
                OnPropertyChanged(nameof(FpsDisplay));
                if (!_isSyncing)
                {
                    int stored = clamped > 144 ? 0 : clamped;
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["anime4k_fps_limit"] = stored });
                }
            }
        }
    }

    public string FpsDisplay =>
        FpsSliderValue > 144 ? Loc.Instance["anime4k_fps_unlimited_short"] : $"{FpsSliderValue} FPS";

    public bool FillScreen
    {
        get => _fillScreen;
        set
        {
            if (SetProperty(ref _fillScreen, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["anime4k_fill_screen"] = value });
            }
        }
    }

    public bool IsScalingActive
    {
        get => _isScalingActive;
        private set
        {
            if (SetProperty(ref _isScalingActive, value))
            {
                OnPropertyChanged(nameof(ScaleButtonText));
            }
        }
    }

    public string ScaleButtonText
    {
        get
        {
            string hk = Store.GetGlobalBind("toggle_anime4k_theater");
            string hkDisp = string.IsNullOrWhiteSpace(hk) ? "F11" : hk.ToUpperInvariant();
            string baseText = Loc.Instance[IsScalingActive ? "anime4k_stop_scale" : "anime4k_launch_scale"];
            return $"{baseText}  [{hkDisp}]";
        }
    }

    public string BorderlessHotkeyDisplay
    {
        get => _borderlessHotkeyDisplay;
        private set
        {
            if (SetProperty(ref _borderlessHotkeyDisplay, value))
            {
                OnPropertyChanged(nameof(BorderlessButtonText));
            }
        }
    }

    public bool IsCapturingBorderlessHotkey
    {
        get => _isCapturingBorderlessHotkey;
        private set => SetProperty(ref _isCapturingBorderlessHotkey, value);
    }

    public string BorderlessButtonText =>
        string.IsNullOrWhiteSpace(Store.GetGlobalBind("toggle_borderless_fullscreen"))
            ? Loc.Instance["borderless_btn_toggle"]
            : $"{Loc.Instance["borderless_btn_toggle"]}  [{BorderlessHotkeyDisplay}]";

    public bool ScreenshotUpscale
    {
        get => _screenshotUpscale;
        set
        {
            if (SetProperty(ref _screenshotUpscale, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["anime4k_screenshot_upscale"] = value });
            }
        }
    }

    public string ScreenshotUpscaleInfoText
    {
        get
        {
            string ss = Store.GetGlobalBind("take_screenshot");
            string disp = string.IsNullOrWhiteSpace(ss) ? Loc.Instance["not_bound"] : ss.ToUpperInvariant();
            return Loc.Instance.Format("anime4k_ss_info", ("key", disp))
                .Replace("<b>", string.Empty, StringComparison.OrdinalIgnoreCase)
                .Replace("</b>", string.Empty, StringComparison.OrdinalIgnoreCase);
        }
    }

    // Tab 1: Screenshot Pipeline Properties
    public string ScreenshotFormat
    {
        get => _screenshotFormat;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string norm = value.Trim().ToLowerInvariant();
            if (SetProperty(ref _screenshotFormat, norm))
            {
                RefreshScreenshotStandardUi();
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_format"] = norm });
            }
        }
    }

    public bool IsStandardLossless => ScreenshotFormatCatalog.IsLossless(_screenshotFormat);

    public string StandardFormatDescription
    {
        get
        {
            var match = ScreenshotFormatCatalog.StandardFormats.FirstOrDefault(f => string.Equals(f.Code, _screenshotFormat, StringComparison.OrdinalIgnoreCase));
            return string.IsNullOrEmpty(match.DescKey) ? string.Empty : Loc.Instance[match.DescKey];
        }
    }

    public int ScreenshotQuality
    {
        get => _screenshotQuality;
        set
        {
            int clamped = Math.Clamp(value, 50, 100);
            if (SetProperty(ref _screenshotQuality, clamped))
            {
                OnPropertyChanged(nameof(ScreenshotQualityDisplay));
                OnPropertyChanged(nameof(IsStandardQualityRecommended));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_quality"] = clamped });
                }
            }
        }
    }

    public bool IsStandardQualityRecommended => ScreenshotQuality is >= 80 and <= 95;
    public bool IsStandardSpeedRecommended => ScreenshotSpeedValue >= StandardSpeedSafeMin && ScreenshotSpeedValue <= StandardSpeedSafeMax;
    public bool IsCgQualityRecommended => CgQuality is >= 80 and <= 95;
    public bool IsCgSpeedRecommended => CgSpeedValue >= CgSpeedSafeMin && CgSpeedValue <= CgSpeedSafeMax;

    public string ScreenshotQualityDisplay =>
        IsStandardQualityRecommended
            ? $"{ScreenshotQuality}% ({Loc.Instance["lbl_slider_recommended_badge"]})"
            : $"{ScreenshotQuality}%";

    public ScreenshotSpeedSpec StandardSpeedSpec => ScreenshotFormatCatalog.GetSpeedSpec(_screenshotFormat);
    public bool ShowStandardSpeedSlider => StandardSpeedSpec.Supported;
    public int StandardSpeedMin => StandardSpeedSpec.Min;
    public int StandardSpeedMax => StandardSpeedSpec.Max;
    public int StandardSpeedSafeMin => StandardSpeedSpec.SafeMin;
    public int StandardSpeedSafeMax => StandardSpeedSpec.SafeMax;
    public string StandardSpeedTitle => string.IsNullOrEmpty(StandardSpeedSpec.TitleKey) ? string.Empty : Loc.Instance[StandardSpeedSpec.TitleKey];
    public string StandardSpeedDescription => string.IsNullOrEmpty(StandardSpeedSpec.DescKey) ? string.Empty : Loc.Instance[StandardSpeedSpec.DescKey];
    public string StandardSpeedTooltip => string.IsNullOrEmpty(StandardSpeedSpec.TooltipKey) ? string.Empty : Loc.Instance[StandardSpeedSpec.TooltipKey];
    public string StandardSpeedValueDisplay =>
        IsStandardSpeedRecommended
            ? $"{ScreenshotSpeedValue} ({Loc.Instance["lbl_slider_recommended_badge"]})"
            : $"{ScreenshotSpeedValue}";

    public int ScreenshotSpeedValue
    {
        get => _screenshotSpeedValue;
        set
        {
            ScreenshotSpeedSpec spec = StandardSpeedSpec;
            int clamped = Math.Clamp(value, spec.Min, spec.Max);
            if (SetProperty(ref _screenshotSpeedValue, clamped))
            {
                OnPropertyChanged(nameof(StandardSpeedValueDisplay));
                OnPropertyChanged(nameof(IsStandardSpeedRecommended));
                if (!_isSyncing && !string.IsNullOrEmpty(spec.ConfigKey))
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { [spec.ConfigKey] = clamped });
                }
            }
        }
    }

    public string ScreenshotRawDir
    {
        get => _screenshotRawDir;
        set
        {
            if (SetProperty(ref _screenshotRawDir, value ?? string.Empty))
            {
                RefreshDirectoryStatuses();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_raw_save_dir"] = (value ?? string.Empty).Trim() });
                }
            }
        }
    }

    public string ScreenshotProcessedDir
    {
        get => _screenshotProcessedDir;
        set
        {
            if (SetProperty(ref _screenshotProcessedDir, value ?? string.Empty))
            {
                RefreshDirectoryStatuses();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_processed_save_dir"] = (value ?? string.Empty).Trim() });
                }
            }
        }
    }

    public string RawDirStatusText
    {
        get => _rawDirStatusText;
        private set => SetProperty(ref _rawDirStatusText, value);
    }

    public bool IsRawDirInvalid
    {
        get => _isRawDirInvalid;
        private set => SetProperty(ref _isRawDirInvalid, value);
    }

    public string ProcessedDirStatusText
    {
        get => _processedDirStatusText;
        private set => SetProperty(ref _processedDirStatusText, value);
    }

    public bool IsProcessedDirInvalid
    {
        get => _isProcessedDirInvalid;
        private set => SetProperty(ref _isProcessedDirInvalid, value);
    }

    public bool CgModeEnabled
    {
        get => _cgModeEnabled;
        set
        {
            if (SetProperty(ref _cgModeEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_cg_mode_enabled"] = value });
            }
        }
    }

    public string CgFormat
    {
        get => _cgFormat;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            string norm = value.Trim().ToLowerInvariant();
            if (SetProperty(ref _cgFormat, norm))
            {
                RefreshScreenshotCgUi();
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_cg_format"] = norm });
            }
        }
    }

    public bool IsCgLossless => ScreenshotFormatCatalog.IsLossless(_cgFormat);

    public int CgQuality
    {
        get => _cgQuality;
        set
        {
            int clamped = Math.Clamp(value, 50, 100);
            if (SetProperty(ref _cgQuality, clamped))
            {
                OnPropertyChanged(nameof(CgQualityDisplay));
                OnPropertyChanged(nameof(IsCgQualityRecommended));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["screenshot_cg_quality"] = clamped });
                }
            }
        }
    }

    public string CgQualityDisplay =>
        IsCgQualityRecommended
            ? $"{CgQuality}% ({Loc.Instance["lbl_slider_recommended_badge"]})"
            : $"{CgQuality}%";

    public ScreenshotSpeedSpec CgSpeedSpec => ScreenshotFormatCatalog.GetSpeedSpec(_cgFormat);
    public bool ShowCgSpeedSlider => CgSpeedSpec.Supported;
    public int CgSpeedMin => CgSpeedSpec.Min;
    public int CgSpeedMax => CgSpeedSpec.Max;
    public int CgSpeedSafeMin => CgSpeedSpec.SafeMin;
    public int CgSpeedSafeMax => CgSpeedSpec.SafeMax;
    public string CgSpeedTitle => string.IsNullOrEmpty(CgSpeedSpec.CgTitleKey) ? string.Empty : Loc.Instance[CgSpeedSpec.CgTitleKey];
    public string CgSpeedDescription => string.IsNullOrEmpty(CgSpeedSpec.DescKey) ? string.Empty : Loc.Instance[CgSpeedSpec.DescKey];
    public string CgSpeedTooltip => string.IsNullOrEmpty(CgSpeedSpec.TooltipKey) ? string.Empty : Loc.Instance[CgSpeedSpec.TooltipKey];
    public string CgSpeedValueDisplay =>
        IsCgSpeedRecommended
            ? $"{CgSpeedValue} ({Loc.Instance["lbl_slider_recommended_badge"]})"
            : $"{CgSpeedValue}";

    public int CgSpeedValue
    {
        get => _cgSpeedValue;
        set
        {
            ScreenshotSpeedSpec spec = CgSpeedSpec;
            int clamped = Math.Clamp(value, spec.Min, spec.Max);
            if (SetProperty(ref _cgSpeedValue, clamped))
            {
                OnPropertyChanged(nameof(CgSpeedValueDisplay));
                OnPropertyChanged(nameof(IsCgSpeedRecommended));
                if (!_isSyncing && !string.IsNullOrEmpty(spec.CgConfigKey))
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { [spec.CgConfigKey] = clamped });
                }
            }
        }
    }

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void SetTargetWindows(IEnumerable<UpscaleWindowDto> windows)
    {
        TargetWindows.Clear();
        foreach (UpscaleWindowDto w in windows)
        {
            TargetWindows.Add(w);
        }

        if (TargetWindows.Count > 0)
        {
            UpscaleWindowDto? match = !string.IsNullOrWhiteSpace(Store.Anime4kTargetTitle)
                ? TargetWindows.FirstOrDefault(w => string.Equals(w.Title, Store.Anime4kTargetTitle, StringComparison.OrdinalIgnoreCase))
                : null;
            SelectedWindow = match ?? TargetWindows[0];
        }
    }

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            string currentLang = Loc.Instance.CurrentLanguage;
            bool localeChanged = !string.Equals(_lastLocaleCode, currentLang, StringComparison.OrdinalIgnoreCase);

            if (ProfileOptions.Count == 0 || localeChanged)
            {
                RebuildStaticOptions();
                _lastLocaleCode = currentLang;
            }

            // Update backing values and dependent option collections BEFORE raising ComboBox selection notifications.
            _upscaleProfile = Store.UpscaleProfile;
            _upscaleEngineMode = Store.UpscaleEngineMode;
            _anime4kModel = UpscaleCatalog.NormalizeModelKey(Store.Anime4kModel);
            if (IsManualProfile && string.Equals(_upscaleEngineMode, "auto", StringComparison.OrdinalIgnoreCase))
            {
                _upscaleEngineMode = UpscaleCatalog.GetFamilyForModel(_anime4kModel);
            }

            RebuildEngineModeOptions(force: localeChanged);
            RebuildModelVariantOptions(force: localeChanged);

            SyncFromStore();
            RefreshManualModelFlags();
            RefreshPipelineSummary();
            RefreshScreenshotStandardUi();
            RefreshScreenshotCgUi();
            RefreshDirectoryStatuses();
        }
        finally
        {
            _isSyncing = false;
        }
    }

    public void SyncFromStore()
    {
        _upscaleProfile = Store.UpscaleProfile;
        OnPropertyChanged(nameof(UpscaleProfile));
        OnPropertyChanged(nameof(IsManualProfile));

        _upscaleEngineMode = Store.UpscaleEngineMode;
        if (IsManualProfile && string.Equals(_upscaleEngineMode, "auto", StringComparison.OrdinalIgnoreCase))
        {
            _upscaleEngineMode = UpscaleCatalog.GetFamilyForModel(Store.Anime4kModel);
        }

        OnPropertyChanged(nameof(UpscaleEngineMode));
        OnPropertyChanged(nameof(ShowCunnyDenoiseOption));
        OnPropertyChanged(nameof(ShowAnime4k480pOption));
        OnPropertyChanged(nameof(ShowPresetOptsBox));

        _cunnyDenoise = Store.UpscaleCunnyDenoise;
        _anime4k480p = Store.UpscaleAnime4k480p;
        _anime4kModel = UpscaleCatalog.NormalizeModelKey(Store.Anime4kModel);
        _upscaleResampler = Store.UpscaleResampler;
        _casEnabled = Store.UpscaleCasEnabled;
        _casSharpnessPercent = (int)Math.Round(Store.UpscaleCasSharpness * 100.0);
        _scaleforce2x = Store.UpscaleScaleforce2x;
        _fpsSliderValue = Store.Anime4kFpsLimit is <= 0 or > 144 ? 145 : Math.Clamp(Store.Anime4kFpsLimit, 20, 144);
        _fillScreen = Store.Anime4kFillScreen;
        _screenshotUpscale = Store.Anime4kScreenshotUpscale;

        OnPropertyChanged(nameof(CunnyDenoise));
        OnPropertyChanged(nameof(Anime4k480p));
        OnPropertyChanged(nameof(Anime4kModel));
        OnPropertyChanged(nameof(UpscaleResampler));
        OnPropertyChanged(nameof(CasEnabled));
        OnPropertyChanged(nameof(CasSharpnessPercent));
        OnPropertyChanged(nameof(CasSharpnessDisplay));
        OnPropertyChanged(nameof(FpsSliderValue));
        OnPropertyChanged(nameof(FpsDisplay));
        OnPropertyChanged(nameof(FillScreen));
        OnPropertyChanged(nameof(ScreenshotUpscale));
        OnPropertyChanged(nameof(ScaleButtonText));
        OnPropertyChanged(nameof(ScreenshotUpscaleInfoText));

        string blHk = Store.GetGlobalBind("toggle_borderless_fullscreen");
        BorderlessHotkeyDisplay = Loc.Instance.FormatKeyDisplayName(blHk);

        _screenshotFormat = Store.ScreenshotFormat;
        _screenshotQuality = Store.ScreenshotQuality;
        _screenshotRawDir = Store.ScreenshotRawSaveDir;
        _screenshotProcessedDir = Store.ScreenshotProcessedSaveDir;
        _cgModeEnabled = Store.ScreenshotCgModeEnabled;
        _cgFormat = Store.ScreenshotCgFormat;
        _cgQuality = Store.ScreenshotCgQuality;

        OnPropertyChanged(nameof(ScreenshotFormat));
        OnPropertyChanged(nameof(ScreenshotQuality));
        OnPropertyChanged(nameof(ScreenshotQualityDisplay));
        OnPropertyChanged(nameof(IsStandardQualityRecommended));
        OnPropertyChanged(nameof(IsStandardSpeedRecommended));
        OnPropertyChanged(nameof(ScreenshotRawDir));
        OnPropertyChanged(nameof(ScreenshotProcessedDir));
        OnPropertyChanged(nameof(CgModeEnabled));
        OnPropertyChanged(nameof(CgFormat));
        OnPropertyChanged(nameof(CgQuality));
        OnPropertyChanged(nameof(CgQualityDisplay));
        OnPropertyChanged(nameof(IsCgQualityRecommended));
        OnPropertyChanged(nameof(IsCgSpeedRecommended));
    }

    private void RebuildStaticOptions()
    {
        ProfileOptions.Clear();
        foreach (string p in UpscaleCatalog.Profiles)
        {
            ProfileOptions.Add(new SelectOption(p, Loc.Instance[$"upscale_profile_{p}"], Loc.Instance[$"tt_upscale_profile_{p}"]));
        }

        ResamplerOptions.Clear();
        foreach (string r in UpscaleCatalog.Resamplers)
        {
            ResamplerOptions.Add(new SelectOption(r, Loc.Instance[$"upscale_resampler_{r}"], Loc.Instance[$"tt_upscale_resampler_{r}"]));
        }

        StandardFormatOptions.Clear();
        foreach ((string code, string locKey, string descKey) in ScreenshotFormatCatalog.StandardFormats)
        {
            StandardFormatOptions.Add(new SelectOption(code, Loc.Instance[locKey], Loc.Instance[descKey], ResolveFormatTone(code)));
        }

        CgFormatOptions.Clear();
        foreach ((string code, string locKey) in ScreenshotFormatCatalog.CgFormats)
        {
            CgFormatOptions.Add(new SelectOption(code, Loc.Instance[locKey], null, ResolveFormatTone(code)));
        }
    }

    public static string ResolveFormatTone(string? formatCode) => (formatCode ?? string.Empty).Trim().ToLowerInvariant() switch
    {
        "jpg" => "fmt_jpg",
        "avif_lossless" or "avif_lossy" => "fmt_avif",
        "png" => "fmt_png",
        "jxl_lossless" or "jxl_lossy" => "fmt_jxl",
        "webp_lossless" or "webp_lossy" => "fmt_webp",
        _ => string.Empty,
    };

    private void RebuildEngineModeOptions(bool force = false)
    {
        List<string> targetModes = (IsManualProfile ? UpscaleCatalog.Families : UpscaleCatalog.EngineModes).ToList();
        if (!force && EngineModeOptions.Select(o => o.Code).SequenceEqual(targetModes, StringComparer.OrdinalIgnoreCase))
        {
            return;
        }

        EngineModeOptions.Clear();
        foreach (string m in targetModes)
        {
            EngineModeOptions.Add(new SelectOption(m, Loc.Instance[$"upscale_family_{m}"], Loc.Instance[$"tt_upscale_family_{m}"]));
        }
    }

    private void RebuildModelVariantOptions(bool force = false)
    {
        string family = string.Equals(_upscaleEngineMode, "auto", StringComparison.OrdinalIgnoreCase)
            ? UpscaleCatalog.GetFamilyForModel(_anime4kModel)
            : _upscaleEngineMode;

        IReadOnlyList<UpscaleModelEntryDto> entries = UpscaleCatalog.GetModelsForFamily(family);
        if (!force && ModelVariantOptions.Select(o => o.Code).SequenceEqual(entries.Select(e => e.Key), StringComparer.OrdinalIgnoreCase))
        {
            return;
        }

        ModelVariantOptions.Clear();
        foreach (UpscaleModelEntryDto entry in entries)
        {
            ModelVariantOptions.Add(new SelectOption(entry.Key, Loc.Instance[entry.LocaleKey], Loc.Instance[$"tt_{entry.LocaleKey}"]));
        }
    }

    private void ApplyPresetAndSync(bool save)
    {
        UpscalePresetDto? preset = UpscaleCatalog.ResolvePreset(_upscaleProfile, _upscaleEngineMode, _cunnyDenoise, _anime4k480p);
        var patch = new Dictionary<string, object?>
        {
            ["upscale_profile"] = _upscaleProfile,
            ["upscale_engine_mode"] = _upscaleEngineMode,
            ["upscale_cunny_denoise"] = _cunnyDenoise,
            ["upscale_anime4k_480p"] = _anime4k480p,
        };

        if (preset is not null)
        {
            _anime4kModel = preset.Model;
            _upscaleResampler = preset.Resampler;
            _casEnabled = preset.CasEnabled;
            _casSharpnessPercent = (int)Math.Round(preset.CasSharpness * 100.0);
            _scaleforce2x = preset.Use2xScaleForce;

            OnPropertyChanged(nameof(Anime4kModel));
            OnPropertyChanged(nameof(UpscaleResampler));
            OnPropertyChanged(nameof(CasEnabled));
            OnPropertyChanged(nameof(CasSharpnessPercent));
            OnPropertyChanged(nameof(CasSharpnessDisplay));

            patch["anime4k_model"] = preset.Model;
            patch["upscale_resampler"] = preset.Resampler;
            patch["upscale_cas_enabled"] = preset.CasEnabled;
            patch["upscale_cas_sharpness"] = preset.CasSharpness;
            patch["upscale_scaleforce_2x"] = preset.Use2xScaleForce;
        }
        else
        {
            _scaleforce2x = false;
            patch["upscale_scaleforce_2x"] = false;
        }

        RefreshManualModelFlags();
        RefreshPipelineSummary();

        if (save)
        {
            Store.ApplyLocalConfigPatch(patch);
        }
    }

    private void RefreshManualModelFlags()
    {
        OnPropertyChanged(nameof(IsResamplerEnabled));
        OnPropertyChanged(nameof(IsCasToggleEnabled));
        OnPropertyChanged(nameof(IsCasSharpnessEnabled));
    }

    private void RefreshPipelineSummary()
    {
        UpscaleModelEntryDto entry = UpscaleCatalog.GetModelEntry(_anime4kModel);
        string chain = UpscaleCatalog.BuildPipelineSummary(
            _anime4kModel,
            _upscaleResampler,
            _casEnabled,
            _casSharpnessPercent / 100.0,
            _scaleforce2x);
        string gpuLabel = Loc.Instance[$"upscale_gpu_{entry.GpuTier}"];
        PipelineSummaryText = $"{Loc.Instance["upscale_pipeline_prefix"]}: {chain}  •  {gpuLabel}";
    }

    private void RefreshScreenshotStandardUi()
    {
        OnPropertyChanged(nameof(IsStandardLossless));
        OnPropertyChanged(nameof(StandardFormatDescription));
        OnPropertyChanged(nameof(StandardSpeedSpec));
        OnPropertyChanged(nameof(ShowStandardSpeedSlider));
        OnPropertyChanged(nameof(StandardSpeedMin));
        OnPropertyChanged(nameof(StandardSpeedMax));
        OnPropertyChanged(nameof(StandardSpeedSafeMin));
        OnPropertyChanged(nameof(StandardSpeedSafeMax));
        OnPropertyChanged(nameof(StandardSpeedTitle));
        OnPropertyChanged(nameof(StandardSpeedDescription));
        OnPropertyChanged(nameof(StandardSpeedTooltip));

        ScreenshotSpeedSpec spec = StandardSpeedSpec;
        if (spec.Supported)
        {
            _screenshotSpeedValue = spec.ConfigKey switch
            {
                "screenshot_webp_method" => Store.ScreenshotWebpMethod,
                "screenshot_avif_speed" => Store.ScreenshotAvifSpeed,
                "screenshot_jxl_effort" => Store.ScreenshotJxlEffort,
                "screenshot_png_compress_level" => Store.ScreenshotPngCompressLevel,
                _ => spec.SafeMin
            };
            OnPropertyChanged(nameof(ScreenshotSpeedValue));
            OnPropertyChanged(nameof(StandardSpeedValueDisplay));
        }

        OnPropertyChanged(nameof(IsStandardSpeedRecommended));
    }

    private void RefreshScreenshotCgUi()
    {
        OnPropertyChanged(nameof(IsCgLossless));
        OnPropertyChanged(nameof(CgSpeedSpec));
        OnPropertyChanged(nameof(ShowCgSpeedSlider));
        OnPropertyChanged(nameof(CgSpeedMin));
        OnPropertyChanged(nameof(CgSpeedMax));
        OnPropertyChanged(nameof(CgSpeedSafeMin));
        OnPropertyChanged(nameof(CgSpeedSafeMax));
        OnPropertyChanged(nameof(CgSpeedTitle));
        OnPropertyChanged(nameof(CgSpeedDescription));
        OnPropertyChanged(nameof(CgSpeedTooltip));

        ScreenshotSpeedSpec spec = CgSpeedSpec;
        if (spec.Supported)
        {
            _cgSpeedValue = spec.CgConfigKey switch
            {
                "screenshot_cg_webp_method" => Store.ScreenshotCgWebpMethod,
                "screenshot_cg_avif_speed" => Store.ScreenshotCgAvifSpeed,
                "screenshot_cg_jxl_effort" => Store.ScreenshotCgJxlEffort,
                "screenshot_cg_png_compress_level" => Store.ScreenshotCgPngCompressLevel,
                _ => spec.SafeMin
            };
            OnPropertyChanged(nameof(CgSpeedValue));
            OnPropertyChanged(nameof(CgSpeedValueDisplay));
        }

        OnPropertyChanged(nameof(IsCgSpeedRecommended));
    }

    private void RefreshDirectoryStatuses()
    {
        (RawDirStatusText, IsRawDirInvalid) = EvaluateDirectoryStatus(ScreenshotRawDir, "lbl_screenshot_custom_raw_active");
        (ProcessedDirStatusText, IsProcessedDirInvalid) = EvaluateDirectoryStatus(ScreenshotProcessedDir, "lbl_screenshot_custom_proc_active");
    }

    private static (string Text, bool Invalid) EvaluateDirectoryStatus(string rawPath, string customActiveKey)
    {
        string trimmed = (rawPath ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(trimmed))
        {
            return (Loc.Instance["lbl_screenshot_default_path_active"], false);
        }

        try
        {
            string full = Path.GetFullPath(trimmed);
            bool looksLikeDriveOrUnc = Path.IsPathRooted(full);
            if (!looksLikeDriveOrUnc)
            {
                return (Loc.Instance["lbl_screenshot_path_invalid"], true);
            }

            return (Loc.Instance.Format(customActiveKey, ("path", full)), false);
        }
        catch
        {
            return (Loc.Instance["lbl_screenshot_path_invalid"], true);
        }
    }

    public async Task EnsureWindowsLoadedAsync()
    {
        if (_hasAttemptedInitialWindowLoad && TargetWindows.Count > 0)
        {
            return;
        }

        _hasAttemptedInitialWindowLoad = true;
        await RefreshWindowsAsync();
    }

    private async Task RefreshWindowsAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement res = await _host.SendRequestAsync("upscale.list_windows", timeoutMs: 8000);
            if (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("windows", out JsonElement winElem))
            {
                List<UpscaleWindowDto>? list = winElem.Deserialize<List<UpscaleWindowDto>>(IpcJson.Options);
                SetTargetWindows(list ?? []);
            }
        }
        catch
        {
            // Keep existing window list on transient IPC errors.
        }
    }

    private async Task ToggleScaleAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            IsScalingActive = !IsScalingActive;
            return;
        }

        JsonElement res = await _host.SendRequestAsync("upscale.toggle_scale", new
        {
            hwnd = SelectedWindow?.Hwnd
        });
        if (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("scaling", out JsonElement sc))
        {
            IsScalingActive = sc.GetBoolean();
        }
    }

    private async Task CaptureBorderlessHotkeyAsync()
    {
        if (IsCapturingBorderlessHotkey)
        {
            return;
        }

        _pendingCaptureToken = "global:toggle_borderless_fullscreen";
        IsCapturingBorderlessHotkey = true;
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("keybind.start_capture", new { token = _pendingCaptureToken });
        }
    }

    private async Task CancelBorderlessCaptureAsync()
    {
        IsCapturingBorderlessHotkey = false;
        _pendingCaptureToken = string.Empty;
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                await _host.SendRequestAsync("keybind.cancel_capture");
            }
            catch
            {
                // Ignore transient IPC errors.
            }
        }
    }

    private void ClearBorderlessHotkey()
    {
        Store.SetGlobalBindLocalAndSync("toggle_borderless_fullscreen", string.Empty);
    }

    private async Task ToggleBorderlessAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("upscale.toggle_borderless", new
            {
                hwnd = SelectedWindow?.Hwnd
            });
        }
    }

    private void BrowseRawDirectory()
    {
        var dlg = new OpenFolderDialog
        {
            Title = Loc.Instance["dialog_select_screenshot_raw_dir"],
            InitialDirectory = Directory.Exists(ScreenshotRawDir) ? ScreenshotRawDir : string.Empty
        };
        if (dlg.ShowDialog() == true)
        {
            ScreenshotRawDir = dlg.FolderName;
        }
    }

    private void ClearRawDirectory() => ScreenshotRawDir = string.Empty;

    private void OpenRawDirectory() => OpenFolderInExplorer(ScreenshotRawDir);

    private void BrowseProcessedDirectory()
    {
        var dlg = new OpenFolderDialog
        {
            Title = Loc.Instance["dialog_select_screenshot_proc_dir"],
            InitialDirectory = Directory.Exists(ScreenshotProcessedDir) ? ScreenshotProcessedDir : string.Empty
        };
        if (dlg.ShowDialog() == true)
        {
            ScreenshotProcessedDir = dlg.FolderName;
        }
    }

    private void ClearProcessedDirectory() => ScreenshotProcessedDir = string.Empty;

    private void OpenProcessedDirectory() => OpenFolderInExplorer(ScreenshotProcessedDir);

    private static void OpenFolderInExplorer(string customDir)
    {
        string target;
        if (!string.IsNullOrWhiteSpace(customDir) && Directory.Exists(customDir))
        {
            target = customDir;
        }
        else
        {
            string? appDir = BackendProcessHost.FindBabilAppDir();
            string defaultSs = Path.Combine(appDir ?? AppContext.BaseDirectory, "Screenshots");
            try
            {
                Directory.CreateDirectory(defaultSs);
            }
            catch
            {
                // Fall back to appDir if creation fails.
            }

            target = Directory.Exists(defaultSs) ? defaultSs : (appDir ?? AppContext.BaseDirectory);
        }

        try
        {
            Process.Start(new ProcessStartInfo { FileName = target, UseShellExecute = true });
        }
        catch
        {
            // Ignore shell open failure in test or restricted hosts.
        }
    }

    private async Task TakeScreenshotNowAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("screenshot.take");
        }
    }

    private void OnKeybindCaptured(object? sender, KeybindCapturedPayload payload)
    {
        DispatchUi(() =>
        {
            if (!string.Equals(payload.Token, _pendingCaptureToken, StringComparison.Ordinal))
            {
                return;
            }

            IsCapturingBorderlessHotkey = false;
            _pendingCaptureToken = string.Empty;
            if (!payload.Cancelled && !string.IsNullOrWhiteSpace(payload.Key))
            {
                Store.SetGlobalBindLocalAndSync("toggle_borderless_fullscreen", payload.Key);
            }
        });
    }

    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(RefreshAll);
    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RefreshAll);

    private static void DispatchUi(Action action)
    {
        Dispatcher? dispatcher = Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
        }
        else
        {
            action();
        }
    }

    public void Dispose()
    {
        Store.ConfigSynced -= OnStoreConfigSynced;
        Store.KeybindCaptured -= OnKeybindCaptured;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
