using System.Collections.ObjectModel;
using System.Text.Json;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Localization;

namespace BabilUI.Services;

/// <summary>
/// Central reactive state store synchronized with Python backend config snapshots and telemetry events.
/// </summary>
public sealed class AppStateStore : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private readonly DebouncedConfigWriter _configWriter;
    private readonly Dictionary<string, JsonElement> _rawConfig = new(StringComparer.Ordinal);

    private bool _isBackendReady;
    private bool _isBackendRecovering;
    private bool _backendRecoveryFailed;
    private string _bootStageText = string.Empty;
    private string _bootDetail = string.Empty;
    private int _bootPercent = 5;
    private string _appLanguage = "tr";
    private string _themeBranch = "dark";
    private string _themePreset = "default_dark";
    private bool _themeAutoHarmony = true;
    private List<BabilDesktop.Shared.Theme.SavedCustomTheme> _savedCustomThemes = [];
    private string _activeProfileId = "1";
    private string _activeProfileName = "Profile 1";
    private int[]? _activeProfileRegion;
    private string _translateKeyDisplay = "V";
    private string _hideKeyDisplay = "Z";
    private string _screenshotKeyDisplay = "P";
    private string _activeEngine = "google_api";
    private bool _inputLocked;
    private bool _regionLock = true;
    private int _ocrCount;
    private int _transCount;
    private string _vramStatus = "unloaded";
    private string _loadedModelName = string.Empty;
    private bool _chromeReady;
    private bool _chromeStarting;
    private bool _aotLoaded;
    private bool _lamaLoaded;
    private bool _ocrLoaded;
    private string _versionText = "v5.0 Lite";
    private bool _lunahookConnected;
    private string _lunahookProcessName = string.Empty;
    private string _lunahookArch = "x64";
    private bool _enableMouseWheelAdjust;
    private bool _lunahookInstalled;

    // Mode toggles & translation/OCR/overlay typed properties.
    private bool _useCv2Inpaint = true;
    private string _inpaintEngine = "manga_aot";
    private bool _liveSubtitleMode;
    private bool _liveInpaintMode;
    private bool _liveSubTsukiMode;
    private bool _wordLearningEnabled;
    private bool _inGameWordTranslate;

    private string _sourceLang = "en";
    private string _targetLang = "tr";
    private string _chromePath = string.Empty;
    private bool _autoStartChrome;
    private bool _chromeDaemonMode = true;
    private bool _autoLoadLocalModel;
    private string _localModelsDir = string.Empty;
    private string _localActiveModel = "Hy-MT3-1.8B-Q4_K_M.gguf";
    private bool _lunahookDualTranslateEnabled;
    private string _lunahookStage1Engine = "google_api";
    private string _lunahookStage2Engine = "google_api";

    private string _ocrModelTier = "medium";
    private bool _rapidOcrFastMode = true;
    private bool _smartBgFilterEnabled = true;
    private bool _filterVerticalSigns = true;
    private double _liveOcrInterval = 0.1;
    private bool _autoHideEnabled;
    private double _autoHideDelay = 1.5;
    private double _notificationOverlayDelay = 1.5;

    private string _placementMode = "Dialogue Box";
    private double _customMultiplier = 0.45;
    private double _customBreakRatio = 2.2;
    private string _textFontFamily = "Default";
    private bool _textFontBold;
    private bool _transFontStroke = true;
    private int _transStrokeWidth = 1;
    private string _transTextColor = "#ffffff";
    private string _transStrokeColor = "#0a0a0a";
    private bool _inpaintFontSizeAuto = true;
    private int _inpaintFontSize = 22;
    private IReadOnlyList<string> _favoriteFonts = [];
    private IReadOnlyList<InstalledGoogleFontDto> _installedGoogleFonts = [];
    private bool _isAutoFontArmed;
    private string _autoFontArmedTarget = string.Empty;
    private bool _isAutoFontBusy;
    private string _autoFontStatusText = string.Empty;
    private int _autoFontDownloadPercent;

    private bool _boxOverlayEnabled = true;
    private string _boxOverlayMode = "bar_bottom";
    private string _boxOverlayBarVisibility = "peek_line";
    private int _boxOverlayBarHideDelayMs = 350;
    private double _boxOverlayBgOpacity = 0.78;
    private double _boxOverlayTextOpacity = 1.0;
    private string _boxOverlayFontFamily = "Segoe UI";
    private int _boxOverlayFontSize = 22;
    private string _boxOverlayTextAlign = "center";
    private bool _boxOverlayFontBold;
    private bool _boxOverlayFontStroke = true;
    private bool _boxOverlayLocked;
    private bool _boxOverlayDynamicExpand = true;
    private string _boxOverlayTextColor = string.Empty;
    private string _boxOverlayStrokeColor = string.Empty;
    private int[] _boxOverlayGeom = [560, 760, 800, 160];

    // Phase 5: LunaHook, Upscale, Screenshot, Keybind & Target Word state.
    private IReadOnlyDictionary<string, string> _globalBinds = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    private string _lunahookSelectedExe = string.Empty;
    private int _lunahookSelectedPid;
    private string _lunahookActiveHook = "all";
    private int _lunahookFlushDelay = 250;
    private bool _lunahookSendToBox = true;
    private bool _lunahookAutoReconnect = true;
    private string _lunahookRenderMode = "box";
    private bool _lunahookAutoHideOnText;
    private int[]? _lunahookInpaintRegion;
    private IReadOnlyDictionary<string, List<string>> _lunahookSavedHooks = new Dictionary<string, List<string>>(StringComparer.OrdinalIgnoreCase);
    private string _lunahookDualMode = "manual";
    private string _lunahookStage1Src = "ja";
    private string _lunahookStage1Tgt = "en";
    private string _lunahookStage2Src = "en";
    private string _lunahookStage2Tgt = "tr";
    private bool _lunahookRegexEnabled = true;
    private IReadOnlyList<LunaHookRegexRuleDto> _lunahookRegexFilters = [];

    private string _upscaleProfile = "good";
    private string _upscaleEngineMode = "auto";
    private bool _upscaleCunnyDenoise;
    private bool _upscaleAnime4k480p;
    private bool _upscaleScaleforce2x;
    private string _upscaleResampler = "lanczos";
    private bool _upscaleCasEnabled;
    private double _upscaleCasSharpness = 0.35;
    private string _anime4kModel = "cunny2-4x24";
    private int _anime4kFpsLimit;
    private bool _anime4kFillScreen = true;
    private bool _anime4kScreenshotUpscale = true;
    private string _anime4kTargetTitle = string.Empty;

    private string _screenshotFormat = "webp_lossless";
    private int _screenshotQuality = 95;
    private int _screenshotWebpMethod = 6;
    private int _screenshotAvifSpeed = 8;
    private int _screenshotJxlEffort = 7;
    private int _screenshotPngCompressLevel = 6;
    private string _screenshotRawSaveDir = string.Empty;
    private string _screenshotProcessedSaveDir = string.Empty;
    private bool _screenshotCgModeEnabled = true;
    private string _screenshotCgFormat = "webp_lossless";
    private int _screenshotCgQuality = 90;
    private int _screenshotCgWebpMethod = 6;
    private int _screenshotCgAvifSpeed = 8;
    private int _screenshotCgJxlEffort = 7;
    private int _screenshotCgPngCompressLevel = 6;

    private bool _targetWordBlockKeyboard;
    private IReadOnlyList<string> _targetWordExcludedKeys = ["w", "a", "s", "d"];
    private double _wordLearningInterval = 5.0;
    private double _wordOverlayDelay = 1.5;

    private IReadOnlyDictionary<string, SupportedModelDto> _supportedModels =
        TranslationLanguageCatalog.DefaultSupportedModels;
    private IReadOnlyList<CustomLocalModelDto> _customLocalModels = [];
    private QuickMtCatalogPayload _quickMtCatalog = TranslationLanguageCatalog.DefaultQuickMtCatalog;

    public AppStateStore(BackendProcessHost? host = null)
    {
        _host = host;
        _configWriter = new DebouncedConfigWriter(FlushPatchAsync);
        _bootStageText = Loc.Instance["splash_starting"];

        Profiles.Add(new ProfileDto { Id = "1", Name = "Profile 1" });

        if (_host is not null)
        {
            _host.EventReceived += OnBackendEvent;
        }

        _installedGoogleFonts = PortableFontLoader.GetInstalledFonts();
    }

    public event EventHandler? ConfigSynced;
    public event EventHandler<ModelDownloadProgressPayload>? ModelDownloadProgress;
    public event EventHandler<ModelDownloadStatusPayload>? ModelDownloadStatus;
    public event EventHandler<ModelDownloadFinishedPayload>? ModelDownloadFinished;
    public event EventHandler<QuickMtDownloadProgressPayload>? QuickMtDownloadProgress;
    public event EventHandler<QuickMtDownloadStatusPayload>? QuickMtDownloadStatus;
    public event EventHandler<QuickMtDownloadFinishedPayload>? QuickMtDownloadFinished;
    public event EventHandler? ChromePathRequested;
    public event EventHandler<KeybindCapturedPayload>? KeybindCaptured;
    public event EventHandler<int>? LunahookInstallProgress;
    public event EventHandler<LunaHookStatusPayload>? LunahookStatusChanged;

    public ObservableCollection<LogEntryDto> RecentSysLogs { get; } = [];
    public ObservableCollection<LogEntryDto> OcrLogs { get; } = [];
    public ObservableCollection<LogEntryDto> TransLogs { get; } = [];
    public ObservableCollection<LunaHookThreadDto> LunahookThreads { get; } = [];
    public ObservableCollection<LunaHookDialoguePayload> LunahookDialogues { get; } = [];
    public ObservableCollection<ProfileDto> Profiles { get; } = [];
    public ObservableCollection<ScannedModelDto> ScannedModels { get; } = [];
    public ObservableCollection<QuickMtInstalledModelDto> QuickMtInstalledModels { get; } = [];
    public IReadOnlyDictionary<string, JsonElement> RawConfig => _rawConfig;
    public IReadOnlyDictionary<string, SupportedModelDto> SupportedModels => _supportedModels;
    public QuickMtCatalogPayload QuickMtCatalog
    {
        get => _quickMtCatalog;
        private set => SetProperty(ref _quickMtCatalog, value);
    }
    public IReadOnlyList<CustomLocalModelDto> CustomLocalModels
    {
        get => _customLocalModels;
        private set => SetProperty(ref _customLocalModels, value);
    }

    public ProfileDto? ActiveProfile =>
        Profiles.FirstOrDefault(p => string.Equals(p.Id, _activeProfileId, StringComparison.Ordinal))
        ?? Profiles.FirstOrDefault();

    public bool IsBackendReady
    {
        get => _isBackendReady;
        private set => SetProperty(ref _isBackendReady, value);
    }

    public bool IsBackendRecovering
    {
        get => _isBackendRecovering;
        private set => SetProperty(ref _isBackendRecovering, value);
    }

    public bool BackendRecoveryFailed
    {
        get => _backendRecoveryFailed;
        private set => SetProperty(ref _backendRecoveryFailed, value);
    }

    /// <summary>
    /// Updates backend connection and crash-recovery flags from the process supervisor.
    /// </summary>
    public void SetBackendState(bool isReady, bool isRecovering = false, bool recoveryFailed = false)
    {
        void Apply()
        {
            IsBackendReady = isReady;
            IsBackendRecovering = isRecovering;
            BackendRecoveryFailed = recoveryFailed;
        }

        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(Apply);
            return;
        }

        Apply();
    }

    public string BootStageText
    {
        get => _bootStageText;
        private set => SetProperty(ref _bootStageText, value);
    }

    public string BootDetail
    {
        get => _bootDetail;
        private set => SetProperty(ref _bootDetail, value);
    }

    public int BootPercent
    {
        get => _bootPercent;
        private set => SetProperty(ref _bootPercent, value);
    }

    public string AppLanguage
    {
        get => _appLanguage;
        private set => SetProperty(ref _appLanguage, value);
    }

    public string ThemeBranch
    {
        get => _themeBranch;
        private set => SetProperty(ref _themeBranch, value);
    }

    public string ThemePreset
    {
        get => _themePreset;
        private set => SetProperty(ref _themePreset, value);
    }

    public bool ThemeAutoHarmony
    {
        get => _themeAutoHarmony;
        set => SetProperty(ref _themeAutoHarmony, value);
    }

    public IReadOnlyList<BabilDesktop.Shared.Theme.SavedCustomTheme> SavedCustomThemes => _savedCustomThemes;

    public string ActiveProfileId
    {
        get => _activeProfileId;
        private set
        {
            if (SetProperty(ref _activeProfileId, value))
            {
                OnPropertyChanged(nameof(ActiveProfile));
            }
        }
    }

    public string ActiveProfileName
    {
        get => _activeProfileName;
        private set => SetProperty(ref _activeProfileName, value);
    }

    public int[]? ActiveProfileRegion
    {
        get => _activeProfileRegion;
        private set => SetProperty(ref _activeProfileRegion, value);
    }

    public string TranslateKeyDisplay
    {
        get => _translateKeyDisplay;
        private set => SetProperty(ref _translateKeyDisplay, value);
    }

    public string HideKeyDisplay
    {
        get => _hideKeyDisplay;
        private set => SetProperty(ref _hideKeyDisplay, value);
    }

    public string ScreenshotKeyDisplay
    {
        get => _screenshotKeyDisplay;
        private set => SetProperty(ref _screenshotKeyDisplay, value);
    }

    public string ActiveEngine
    {
        get => _activeEngine;
        private set
        {
            if (SetProperty(ref _activeEngine, value))
            {
                OnPropertyChanged(nameof(ActiveEngineDisplay));
            }
        }
    }

    public string ActiveEngineDisplay => FormatEngineName(_activeEngine);

    public bool InputLocked
    {
        get => _inputLocked;
        private set => SetProperty(ref _inputLocked, value);
    }

    public bool RegionLock
    {
        get => _regionLock;
        private set => SetProperty(ref _regionLock, value);
    }

    public int OcrCount
    {
        get => _ocrCount;
        private set => SetProperty(ref _ocrCount, value);
    }

    public int TransCount
    {
        get => _transCount;
        private set => SetProperty(ref _transCount, value);
    }

    public string VramStatus
    {
        get => _vramStatus;
        private set => SetProperty(ref _vramStatus, value);
    }

    public string LoadedModelName
    {
        get => _loadedModelName;
        private set => SetProperty(ref _loadedModelName, value);
    }

    public bool ChromeReady
    {
        get => _chromeReady;
        private set => SetProperty(ref _chromeReady, value);
    }

    public bool ChromeStarting
    {
        get => _chromeStarting;
        private set => SetProperty(ref _chromeStarting, value);
    }

    public bool AotLoaded
    {
        get => _aotLoaded;
        private set => SetProperty(ref _aotLoaded, value);
    }

    public bool LamaLoaded
    {
        get => _lamaLoaded;
        private set => SetProperty(ref _lamaLoaded, value);
    }

    public bool OcrLoaded
    {
        get => _ocrLoaded;
        private set => SetProperty(ref _ocrLoaded, value);
    }

    public string VersionText
    {
        get => _versionText;
        private set => SetProperty(ref _versionText, value);
    }

    public bool LunahookConnected
    {
        get => _lunahookConnected;
        private set => SetProperty(ref _lunahookConnected, value);
    }

    public string LunahookProcessName
    {
        get => _lunahookProcessName;
        private set => SetProperty(ref _lunahookProcessName, value);
    }

    public string LunahookArch
    {
        get => _lunahookArch;
        private set => SetProperty(ref _lunahookArch, value);
    }

    public bool EnableMouseWheelAdjust
    {
        get => _enableMouseWheelAdjust;
        set => SetProperty(ref _enableMouseWheelAdjust, value);
    }

    public bool LunahookInstalled
    {
        get => _lunahookInstalled;
        private set => SetProperty(ref _lunahookInstalled, value);
    }

    public bool UseCv2Inpaint
    {
        get => _useCv2Inpaint;
        private set => SetProperty(ref _useCv2Inpaint, value);
    }

    public string InpaintEngine
    {
        get => _inpaintEngine;
        private set => SetProperty(ref _inpaintEngine, value);
    }

    public bool LiveSubtitleMode
    {
        get => _liveSubtitleMode;
        private set => SetProperty(ref _liveSubtitleMode, value);
    }

    public bool LiveInpaintMode
    {
        get => _liveInpaintMode;
        private set => SetProperty(ref _liveInpaintMode, value);
    }

    public bool LiveSubTsukiMode
    {
        get => _liveSubTsukiMode;
        private set => SetProperty(ref _liveSubTsukiMode, value);
    }

    public bool WordLearningEnabled
    {
        get => _wordLearningEnabled;
        private set => SetProperty(ref _wordLearningEnabled, value);
    }

    public bool InGameWordTranslate
    {
        get => _inGameWordTranslate;
        private set => SetProperty(ref _inGameWordTranslate, value);
    }

    public string SourceLang
    {
        get => _sourceLang;
        private set => SetProperty(ref _sourceLang, value);
    }

    public string TargetLang
    {
        get => _targetLang;
        private set => SetProperty(ref _targetLang, value);
    }

    public string ChromePath
    {
        get => _chromePath;
        private set => SetProperty(ref _chromePath, value);
    }

    public bool AutoStartChrome
    {
        get => _autoStartChrome;
        private set => SetProperty(ref _autoStartChrome, value);
    }

    public bool ChromeDaemonMode
    {
        get => _chromeDaemonMode;
        private set => SetProperty(ref _chromeDaemonMode, value);
    }

    public bool AutoLoadLocalModel
    {
        get => _autoLoadLocalModel;
        private set => SetProperty(ref _autoLoadLocalModel, value);
    }

    public string LocalModelsDir
    {
        get => _localModelsDir;
        private set => SetProperty(ref _localModelsDir, value);
    }

    public string LocalActiveModel
    {
        get => _localActiveModel;
        private set => SetProperty(ref _localActiveModel, value);
    }

    public bool LunahookDualTranslateEnabled
    {
        get => _lunahookDualTranslateEnabled;
        private set => SetProperty(ref _lunahookDualTranslateEnabled, value);
    }

    public string LunahookStage1Engine
    {
        get => _lunahookStage1Engine;
        private set => SetProperty(ref _lunahookStage1Engine, value);
    }

    public string LunahookStage2Engine
    {
        get => _lunahookStage2Engine;
        private set => SetProperty(ref _lunahookStage2Engine, value);
    }

    public string OcrModelTier
    {
        get => _ocrModelTier;
        private set => SetProperty(ref _ocrModelTier, value);
    }

    public bool RapidOcrFastMode
    {
        get => _rapidOcrFastMode;
        private set => SetProperty(ref _rapidOcrFastMode, value);
    }

    public bool SmartBgFilterEnabled
    {
        get => _smartBgFilterEnabled;
        private set => SetProperty(ref _smartBgFilterEnabled, value);
    }

    public bool FilterVerticalSigns
    {
        get => _filterVerticalSigns;
        private set => SetProperty(ref _filterVerticalSigns, value);
    }

    public double LiveOcrInterval
    {
        get => _liveOcrInterval;
        private set => SetProperty(ref _liveOcrInterval, value);
    }

    public bool AutoHideEnabled
    {
        get => _autoHideEnabled;
        private set => SetProperty(ref _autoHideEnabled, value);
    }

    public double AutoHideDelay
    {
        get => _autoHideDelay;
        private set => SetProperty(ref _autoHideDelay, value);
    }

    public double NotificationOverlayDelay
    {
        get => _notificationOverlayDelay;
        private set => SetProperty(ref _notificationOverlayDelay, value);
    }

    public string PlacementMode
    {
        get => _placementMode;
        private set => SetProperty(ref _placementMode, value);
    }

    public double CustomMultiplier
    {
        get => _customMultiplier;
        private set => SetProperty(ref _customMultiplier, value);
    }

    public double CustomBreakRatio
    {
        get => _customBreakRatio;
        private set => SetProperty(ref _customBreakRatio, value);
    }

    public string TextFontFamily
    {
        get => _textFontFamily;
        private set => SetProperty(ref _textFontFamily, value);
    }

    public bool TextFontBold
    {
        get => _textFontBold;
        private set => SetProperty(ref _textFontBold, value);
    }

    public bool TransFontStroke
    {
        get => _transFontStroke;
        private set => SetProperty(ref _transFontStroke, value);
    }

    public int TransStrokeWidth
    {
        get => _transStrokeWidth;
        private set => SetProperty(ref _transStrokeWidth, value);
    }

    public string TransTextColor
    {
        get => _transTextColor;
        private set => SetProperty(ref _transTextColor, value);
    }

    public string TransStrokeColor
    {
        get => _transStrokeColor;
        private set => SetProperty(ref _transStrokeColor, value);
    }

    public bool InpaintFontSizeAuto
    {
        get => _inpaintFontSizeAuto;
        private set => SetProperty(ref _inpaintFontSizeAuto, value);
    }

    public int InpaintFontSize
    {
        get => _inpaintFontSize;
        private set => SetProperty(ref _inpaintFontSize, value);
    }

    public IReadOnlyList<string> FavoriteFonts
    {
        get => _favoriteFonts;
        private set => SetProperty(ref _favoriteFonts, value);
    }

    public IReadOnlyList<InstalledGoogleFontDto> InstalledGoogleFonts
    {
        get => _installedGoogleFonts;
        private set => SetProperty(ref _installedGoogleFonts, value);
    }

    public bool IsAutoFontArmed
    {
        get => _isAutoFontArmed;
        private set => SetProperty(ref _isAutoFontArmed, value);
    }

    public string AutoFontArmedTarget
    {
        get => _autoFontArmedTarget;
        private set => SetProperty(ref _autoFontArmedTarget, value);
    }

    public bool IsAutoFontBusy
    {
        get => _isAutoFontBusy;
        private set => SetProperty(ref _isAutoFontBusy, value);
    }

    public string AutoFontStatusText
    {
        get => _autoFontStatusText;
        private set => SetProperty(ref _autoFontStatusText, value);
    }

    public int AutoFontDownloadPercent
    {
        get => _autoFontDownloadPercent;
        private set => SetProperty(ref _autoFontDownloadPercent, value);
    }

    public void UpdateInstalledGoogleFonts(IReadOnlyList<InstalledGoogleFontDto> fonts)
    {
        PortableFontLoader.SyncInstalledFonts(fonts);
        InstalledGoogleFonts = fonts;
    }

    public bool BoxOverlayEnabled
    {
        get => _boxOverlayEnabled;
        private set => SetProperty(ref _boxOverlayEnabled, value);
    }

    public string BoxOverlayMode
    {
        get => _boxOverlayMode;
        private set => SetProperty(ref _boxOverlayMode, value);
    }

    public string BoxOverlayBarVisibility
    {
        get => _boxOverlayBarVisibility;
        private set => SetProperty(ref _boxOverlayBarVisibility, value);
    }

    public int BoxOverlayBarHideDelayMs
    {
        get => _boxOverlayBarHideDelayMs;
        private set => SetProperty(ref _boxOverlayBarHideDelayMs, value);
    }

    public double BoxOverlayBgOpacity
    {
        get => _boxOverlayBgOpacity;
        private set => SetProperty(ref _boxOverlayBgOpacity, value);
    }

    public double BoxOverlayTextOpacity
    {
        get => _boxOverlayTextOpacity;
        private set => SetProperty(ref _boxOverlayTextOpacity, value);
    }

    public string BoxOverlayFontFamily
    {
        get => _boxOverlayFontFamily;
        private set => SetProperty(ref _boxOverlayFontFamily, value);
    }

    public int BoxOverlayFontSize
    {
        get => _boxOverlayFontSize;
        private set => SetProperty(ref _boxOverlayFontSize, value);
    }

    public string BoxOverlayTextAlign
    {
        get => _boxOverlayTextAlign;
        private set => SetProperty(ref _boxOverlayTextAlign, value);
    }

    public bool BoxOverlayFontBold
    {
        get => _boxOverlayFontBold;
        private set => SetProperty(ref _boxOverlayFontBold, value);
    }

    public bool BoxOverlayFontStroke
    {
        get => _boxOverlayFontStroke;
        private set => SetProperty(ref _boxOverlayFontStroke, value);
    }

    public bool BoxOverlayLocked
    {
        get => _boxOverlayLocked;
        private set => SetProperty(ref _boxOverlayLocked, value);
    }

    public bool BoxOverlayDynamicExpand
    {
        get => _boxOverlayDynamicExpand;
        private set => SetProperty(ref _boxOverlayDynamicExpand, value);
    }

    public string BoxOverlayTextColor
    {
        get => _boxOverlayTextColor;
        private set => SetProperty(ref _boxOverlayTextColor, value);
    }

    public string BoxOverlayStrokeColor
    {
        get => _boxOverlayStrokeColor;
        private set => SetProperty(ref _boxOverlayStrokeColor, value);
    }

    public int[] BoxOverlayGeom
    {
        get => _boxOverlayGeom;
        private set => SetProperty(ref _boxOverlayGeom, value);
    }

    public IReadOnlyDictionary<string, string> GlobalBinds
    {
        get => _globalBinds;
        private set => SetProperty(ref _globalBinds, value);
    }

    public string LunahookSelectedExe
    {
        get => _lunahookSelectedExe;
        private set => SetProperty(ref _lunahookSelectedExe, value);
    }

    public int LunahookSelectedPid
    {
        get => _lunahookSelectedPid;
        private set => SetProperty(ref _lunahookSelectedPid, value);
    }

    public string LunahookActiveHook
    {
        get => _lunahookActiveHook;
        private set => SetProperty(ref _lunahookActiveHook, value);
    }

    public int LunahookFlushDelay
    {
        get => _lunahookFlushDelay;
        private set => SetProperty(ref _lunahookFlushDelay, value);
    }

    public bool LunahookSendToBox
    {
        get => _lunahookSendToBox;
        private set => SetProperty(ref _lunahookSendToBox, value);
    }

    public bool LunahookAutoReconnect
    {
        get => _lunahookAutoReconnect;
        private set => SetProperty(ref _lunahookAutoReconnect, value);
    }

    public string LunahookRenderMode
    {
        get => _lunahookRenderMode;
        private set => SetProperty(ref _lunahookRenderMode, value);
    }

    public bool LunahookAutoHideOnText
    {
        get => _lunahookAutoHideOnText;
        private set => SetProperty(ref _lunahookAutoHideOnText, value);
    }

    public int[]? LunahookInpaintRegion
    {
        get => _lunahookInpaintRegion;
        private set => SetProperty(ref _lunahookInpaintRegion, value);
    }

    public IReadOnlyDictionary<string, List<string>> LunahookSavedHooks
    {
        get => _lunahookSavedHooks;
        private set => SetProperty(ref _lunahookSavedHooks, value);
    }

    public string LunahookDualMode
    {
        get => _lunahookDualMode;
        private set => SetProperty(ref _lunahookDualMode, value);
    }

    public string LunahookStage1Src
    {
        get => _lunahookStage1Src;
        private set => SetProperty(ref _lunahookStage1Src, value);
    }

    public string LunahookStage1Tgt
    {
        get => _lunahookStage1Tgt;
        private set => SetProperty(ref _lunahookStage1Tgt, value);
    }

    public string LunahookStage2Src
    {
        get => _lunahookStage2Src;
        private set => SetProperty(ref _lunahookStage2Src, value);
    }

    public string LunahookStage2Tgt
    {
        get => _lunahookStage2Tgt;
        private set => SetProperty(ref _lunahookStage2Tgt, value);
    }

    public bool LunahookRegexEnabled
    {
        get => _lunahookRegexEnabled;
        private set => SetProperty(ref _lunahookRegexEnabled, value);
    }

    public IReadOnlyList<LunaHookRegexRuleDto> LunahookRegexFilters
    {
        get => _lunahookRegexFilters;
        private set => SetProperty(ref _lunahookRegexFilters, value);
    }

    public string UpscaleProfile
    {
        get => _upscaleProfile;
        private set => SetProperty(ref _upscaleProfile, value);
    }

    public string UpscaleEngineMode
    {
        get => _upscaleEngineMode;
        private set => SetProperty(ref _upscaleEngineMode, value);
    }

    public bool UpscaleCunnyDenoise
    {
        get => _upscaleCunnyDenoise;
        private set => SetProperty(ref _upscaleCunnyDenoise, value);
    }

    public bool UpscaleAnime4k480p
    {
        get => _upscaleAnime4k480p;
        private set => SetProperty(ref _upscaleAnime4k480p, value);
    }

    public bool UpscaleScaleforce2x
    {
        get => _upscaleScaleforce2x;
        private set => SetProperty(ref _upscaleScaleforce2x, value);
    }

    public string UpscaleResampler
    {
        get => _upscaleResampler;
        private set => SetProperty(ref _upscaleResampler, value);
    }

    public bool UpscaleCasEnabled
    {
        get => _upscaleCasEnabled;
        private set => SetProperty(ref _upscaleCasEnabled, value);
    }

    public double UpscaleCasSharpness
    {
        get => _upscaleCasSharpness;
        private set => SetProperty(ref _upscaleCasSharpness, value);
    }

    public string Anime4kModel
    {
        get => _anime4kModel;
        private set => SetProperty(ref _anime4kModel, value);
    }

    public int Anime4kFpsLimit
    {
        get => _anime4kFpsLimit;
        private set => SetProperty(ref _anime4kFpsLimit, value);
    }

    public bool Anime4kFillScreen
    {
        get => _anime4kFillScreen;
        private set => SetProperty(ref _anime4kFillScreen, value);
    }

    public bool Anime4kScreenshotUpscale
    {
        get => _anime4kScreenshotUpscale;
        private set => SetProperty(ref _anime4kScreenshotUpscale, value);
    }

    public string Anime4kTargetTitle
    {
        get => _anime4kTargetTitle;
        private set => SetProperty(ref _anime4kTargetTitle, value);
    }

    public string ScreenshotFormat
    {
        get => _screenshotFormat;
        private set => SetProperty(ref _screenshotFormat, value);
    }

    public int ScreenshotQuality
    {
        get => _screenshotQuality;
        private set => SetProperty(ref _screenshotQuality, value);
    }

    public int ScreenshotWebpMethod
    {
        get => _screenshotWebpMethod;
        private set => SetProperty(ref _screenshotWebpMethod, value);
    }

    public int ScreenshotAvifSpeed
    {
        get => _screenshotAvifSpeed;
        private set => SetProperty(ref _screenshotAvifSpeed, value);
    }

    public int ScreenshotJxlEffort
    {
        get => _screenshotJxlEffort;
        private set => SetProperty(ref _screenshotJxlEffort, value);
    }

    public int ScreenshotPngCompressLevel
    {
        get => _screenshotPngCompressLevel;
        private set => SetProperty(ref _screenshotPngCompressLevel, value);
    }

    public string ScreenshotRawSaveDir
    {
        get => _screenshotRawSaveDir;
        private set => SetProperty(ref _screenshotRawSaveDir, value);
    }

    public string ScreenshotProcessedSaveDir
    {
        get => _screenshotProcessedSaveDir;
        private set => SetProperty(ref _screenshotProcessedSaveDir, value);
    }

    public bool ScreenshotCgModeEnabled
    {
        get => _screenshotCgModeEnabled;
        private set => SetProperty(ref _screenshotCgModeEnabled, value);
    }

    public string ScreenshotCgFormat
    {
        get => _screenshotCgFormat;
        private set => SetProperty(ref _screenshotCgFormat, value);
    }

    public int ScreenshotCgQuality
    {
        get => _screenshotCgQuality;
        private set => SetProperty(ref _screenshotCgQuality, value);
    }

    public int ScreenshotCgWebpMethod
    {
        get => _screenshotCgWebpMethod;
        private set => SetProperty(ref _screenshotCgWebpMethod, value);
    }

    public int ScreenshotCgAvifSpeed
    {
        get => _screenshotCgAvifSpeed;
        private set => SetProperty(ref _screenshotCgAvifSpeed, value);
    }

    public int ScreenshotCgJxlEffort
    {
        get => _screenshotCgJxlEffort;
        private set => SetProperty(ref _screenshotCgJxlEffort, value);
    }

    public int ScreenshotCgPngCompressLevel
    {
        get => _screenshotCgPngCompressLevel;
        private set => SetProperty(ref _screenshotCgPngCompressLevel, value);
    }

    public bool TargetWordBlockKeyboard
    {
        get => _targetWordBlockKeyboard;
        private set => SetProperty(ref _targetWordBlockKeyboard, value);
    }

    public IReadOnlyList<string> TargetWordExcludedKeys
    {
        get => _targetWordExcludedKeys;
        private set => SetProperty(ref _targetWordExcludedKeys, value);
    }

    public double WordLearningInterval
    {
        get => _wordLearningInterval;
        private set => SetProperty(ref _wordLearningInterval, value);
    }

    public double WordOverlayDelay
    {
        get => _wordOverlayDelay;
        private set => SetProperty(ref _wordOverlayDelay, value);
    }

    public void ApplyBootProgress(BootProgressPayload progress)
    {
        BootPercent = Math.Clamp(progress.Percent, 0, 100);
        BootDetail = progress.Detail ?? string.Empty;
        string stageKey = progress.Stage switch
        {
            "loading_config" => "splash_starting",
            "loading_core" => "splash_loading_core",
            "starting_workers" => "splash_loading_workers",
            "loading_models" => "splash_loading_models",
            "ready" => "splash_ready",
            _ => "splash_starting"
        };
        BootStageText = Loc.Instance[stageKey];
    }

    public void ApplyReadySnapshot(JsonElement root)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        if (root.TryGetProperty("supported_models", out JsonElement smElem) &&
            smElem.ValueKind == JsonValueKind.Object)
        {
            var dict = new Dictionary<string, SupportedModelDto>(StringComparer.Ordinal);
            foreach (JsonProperty prop in smElem.EnumerateObject())
            {
                SupportedModelDto? dto = prop.Value.Deserialize<SupportedModelDto>(IpcJson.Options);
                if (dto is not null)
                {
                    dto.Key = prop.Name;
                    dict[prop.Name] = dto;
                }
            }

            if (dict.Count > 0)
            {
                _supportedModels = dict;
                OnPropertyChanged(nameof(SupportedModels));
            }
        }

        if (root.TryGetProperty("quickmt_catalog", out JsonElement qmCatElem) &&
            qmCatElem.ValueKind == JsonValueKind.Object)
        {
            QuickMtCatalogPayload? qmCat = qmCatElem.Deserialize<QuickMtCatalogPayload>(IpcJson.Options);
            if (qmCat is { Pairs.Count: > 0, Languages.Count: > 0 })
            {
                QuickMtCatalog = qmCat;
            }
        }

        if (root.TryGetProperty("quickmt_installed", out JsonElement qmInstElem) &&
            qmInstElem.ValueKind == JsonValueKind.Array)
        {
            List<QuickMtInstalledModelDto>? qmList = qmInstElem.Deserialize<List<QuickMtInstalledModelDto>>(IpcJson.Options);
            ApplyQuickMtInstalledModels(qmList ?? []);
        }

        if (root.TryGetProperty("version", out JsonElement verElem) &&
            verElem.ValueKind == JsonValueKind.Object &&
            verElem.TryGetProperty("version", out JsonElement verStr) &&
            verStr.ValueKind == JsonValueKind.String &&
            !string.IsNullOrWhiteSpace(verStr.GetString()))
        {
            VersionText = verStr.GetString()!;
        }

        if (root.TryGetProperty("config", out JsonElement cfg))
        {
            ApplyConfigDictionary(cfg);
        }

        if (root.TryGetProperty("telemetry", out JsonElement tel))
        {
            TelemetryPayload? payload = tel.Deserialize<TelemetryPayload>(IpcJson.Options);
            if (payload is not null)
            {
                ApplyTelemetry(payload);
            }
        }

        if (root.TryGetProperty("lunahook_installed", out JsonElement lhProp) &&
            (lhProp.ValueKind == JsonValueKind.True || lhProp.ValueKind == JsonValueKind.False))
        {
            LunahookInstalled = lhProp.GetBoolean();
        }

        IsBackendReady = true;
        IsBackendRecovering = false;
        BackendRecoveryFailed = false;
    }

    public void ApplyConfigDictionary(JsonElement cfg)
    {
        if (cfg.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        foreach (JsonProperty prop in cfg.EnumerateObject())
        {
            _rawConfig[prop.Name] = prop.Value.Clone();
        }

        HydrateTypedPropertiesFromRawConfig(applyThemeAndLocale: true);
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void ApplyLocalConfigPatch(IReadOnlyDictionary<string, object?> patch, bool sendToBackend = true)
    {
        if (patch.Count == 0)
        {
            return;
        }

        foreach (KeyValuePair<string, object?> kv in patch)
        {
            if (string.IsNullOrWhiteSpace(kv.Key))
            {
                continue;
            }

            _rawConfig[kv.Key] = JsonSerializer.SerializeToElement(kv.Value, IpcJson.Options);
        }

        bool themeOrLocaleChanged = patch.Keys.Any(k =>
            k is "app_language" or "theme_branch" or "theme_preset" or "custom_dark_colors" or "custom_light_colors" or "saved_custom_themes");

        HydrateTypedPropertiesFromRawConfig(applyThemeAndLocale: themeOrLocaleChanged);

        if (sendToBackend)
        {
            QueueConfigPatch(patch);
        }

        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void ApplyProfilesMutation(JsonElement profilesElement, string? currentProfileId = null)
    {
        if (profilesElement.ValueKind == JsonValueKind.Object)
        {
            _rawConfig["profiles"] = profilesElement.Clone();
        }

        if (!string.IsNullOrWhiteSpace(currentProfileId))
        {
            _rawConfig["last_profile"] = JsonSerializer.SerializeToElement(currentProfileId, IpcJson.Options);
            ActiveProfileId = currentProfileId;
        }

        RebuildProfilesFromRawConfig();
        RefreshKeybindDisplayFromRawConfig();
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    /// <summary>
    /// Immediately applies a newly selected capture region for either the active profile
    /// or LunaHook inpaint so Dashboard and LunaHook views update without profile switching.
    /// </summary>
    public void ApplyRegionUpdated(
        string purpose,
        string? profileId,
        int[] region,
        JsonElement? profilesElement = null)
    {
        if (region is not { Length: 4 })
        {
            return;
        }

        int[] copy = (int[])region.Clone();
        JsonElement? clonedProfiles = profilesElement is { ValueKind: JsonValueKind.Object } pe
            ? pe.Clone()
            : null;

        void Apply()
        {
            string normPurpose = string.IsNullOrWhiteSpace(purpose)
                ? "profile"
                : purpose.Trim().ToLowerInvariant();

            if (normPurpose == "lunahook_inpaint")
            {
                _rawConfig["lunahook_inpaint_region"] = JsonSerializer.SerializeToElement(copy, IpcJson.Options);
                LunahookInpaintRegion = copy;
                ConfigSynced?.Invoke(this, EventArgs.Empty);
                return;
            }

            if (clonedProfiles.HasValue)
            {
                _rawConfig["profiles"] = clonedProfiles.Value;
                RebuildProfilesFromRawConfig();
            }
            else
            {
                string targetId = string.IsNullOrWhiteSpace(profileId) ? ActiveProfileId : profileId;
                ProfileDto? target = Profiles.FirstOrDefault(p => string.Equals(p.Id, targetId, StringComparison.Ordinal))
                    ?? ActiveProfile;
                if (target is not null)
                {
                    target.Region = copy;
                    var map = new Dictionary<string, ProfileDto>(StringComparer.Ordinal);
                    foreach (ProfileDto p in Profiles)
                    {
                        map[p.Id] = p;
                    }

                    _rawConfig["profiles"] = JsonSerializer.SerializeToElement(map, IpcJson.Options);
                }
            }

            RefreshKeybindDisplayFromRawConfig();
            ConfigSynced?.Invoke(this, EventArgs.Empty);
        }

        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(Apply);
            return;
        }

        Apply();
    }

    public void ApplyScannedModels(IEnumerable<ScannedModelDto> models)
    {
        ScannedModels.Clear();
        foreach (ScannedModelDto m in models)
        {
            ScannedModels.Add(m);
        }
    }

    public void ApplyCustomLocalModels(IEnumerable<CustomLocalModelDto> models)
    {
        List<CustomLocalModelDto> list = models.ToList();
        _rawConfig["custom_local_models"] = JsonSerializer.SerializeToElement(list, IpcJson.Options);
        CustomLocalModels = list;
    }

    public void ApplyQuickMtInstalledModels(IEnumerable<QuickMtInstalledModelDto> models)
    {
        QuickMtInstalledModels.Clear();
        foreach (QuickMtInstalledModelDto m in models)
        {
            QuickMtInstalledModels.Add(m);
        }
    }

    public void AddPreviewSysLog(string formatted, string ts = "")
    {
        RecentSysLogs.Add(new LogEntryDto
        {
            Ts = string.IsNullOrWhiteSpace(ts) ? DateTime.Now.ToString("HH:mm:ss") : ts,
            Text = formatted,
            Formatted = formatted
        });
    }

    public void AddPreviewOcrLog(string text, string ts = "")
    {
        OcrLogs.Add(new LogEntryDto
        {
            Ts = string.IsNullOrWhiteSpace(ts) ? DateTime.Now.ToString("HH:mm:ss") : ts,
            Text = text,
            Formatted = text
        });
    }

    public void AddPreviewTransLog(string text, string ts = "")
    {
        TransLogs.Add(new LogEntryDto
        {
            Ts = string.IsNullOrWhiteSpace(ts) ? DateTime.Now.ToString("HH:mm:ss") : ts,
            Text = text,
            Formatted = text
        });
    }

    public void AddPreviewLunahookThread(LunaHookThreadDto thread)
    {
        if (thread is null || string.IsNullOrWhiteSpace(thread.Handle))
        {
            return;
        }

        if (!LunahookThreads.Any(t => string.Equals(t.Handle, thread.Handle, StringComparison.OrdinalIgnoreCase)))
        {
            LunahookThreads.Add(thread);
        }
    }

    public void AddPreviewLunahookDialogue(LunaHookDialoguePayload item)
    {
        if (item is null)
        {
            return;
        }

        LunahookDialogues.Add(item);
        while (LunahookDialogues.Count > 500)
        {
            LunahookDialogues.RemoveAt(0);
        }
    }

    public void ClearChannelLogsLocal(string channel)
    {
        string ch = (channel ?? "all").Trim().ToLowerInvariant();
        if (ch is "sys" or "all")
        {
            RecentSysLogs.Clear();
        }

        if (ch is "ocr" or "all")
        {
            OcrLogs.Clear();
            OcrCount = 0;
        }

        if (ch is "trans" or "all")
        {
            TransLogs.Clear();
            TransCount = 0;
        }
    }

    public string GetGlobalBind(string action) =>
        _globalBinds.TryGetValue(action, out string? key) ? key : string.Empty;

    public void SetGlobalBindLocalAndSync(string action, string key, bool sendToBackend = true)
    {
        if (string.IsNullOrWhiteSpace(action))
        {
            return;
        }

        var next = new Dictionary<string, string>(_globalBinds, StringComparer.OrdinalIgnoreCase)
        {
            [action] = (key ?? string.Empty).Trim().ToLowerInvariant()
        };
        GlobalBinds = next;
        _rawConfig["global_binds"] = JsonSerializer.SerializeToElement(next, IpcJson.Options);
        RefreshKeybindDisplayFromRawConfig();

        if (sendToBackend)
        {
            QueueConfigPatch("global_binds", next);
        }

        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void SetProfileBindLocalAndSync(string action, string key, bool sendToBackend = true)
    {
        ProfileDto? prof = ActiveProfile;
        if (prof is null || string.IsNullOrWhiteSpace(action))
        {
            return;
        }

        prof.Binds[action] = (key ?? string.Empty).Trim().ToLowerInvariant();
        SyncProfilesToRawAndQueue(sendToBackend);
    }

    public void SetProfileSimulationsLocalAndSync(IReadOnlyList<MacroSimulationDto> simulations, bool sendToBackend = true)
    {
        ProfileDto? prof = ActiveProfile;
        if (prof is null)
        {
            return;
        }

        prof.Simulations = simulations.ToList();
        SyncProfilesToRawAndQueue(sendToBackend);
    }

    private void SyncProfilesToRawAndQueue(bool sendToBackend)
    {
        var map = new Dictionary<string, ProfileDto>(StringComparer.Ordinal);
        foreach (ProfileDto p in Profiles)
        {
            map[p.Id] = p;
        }

        JsonElement profElem = JsonSerializer.SerializeToElement(map, IpcJson.Options);
        _rawConfig["profiles"] = profElem;
        RefreshKeybindDisplayFromRawConfig();

        if (sendToBackend)
        {
            QueueConfigPatch("profiles", map);
        }

        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void ApplyLunahookSavedHooks(JsonElement savedHooksElem)
    {
        if (savedHooksElem.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        _rawConfig["lunahook_saved_hooks"] = savedHooksElem.Clone();
        _rawConfig["textractor_saved_hooks"] = savedHooksElem.Clone();
        LunahookSavedHooks = ReadSavedHooksMap("lunahook_saved_hooks");
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void ApplyModelDownloadProgress(ModelDownloadProgressPayload progress) =>
        ModelDownloadProgress?.Invoke(this, progress);

    public void ApplyModelDownloadStatus(ModelDownloadStatusPayload status) =>
        ModelDownloadStatus?.Invoke(this, status);

    public void ApplyModelDownloadFinished(ModelDownloadFinishedPayload finished) =>
        ModelDownloadFinished?.Invoke(this, finished);

    public void ApplyTelemetry(TelemetryPayload t)
    {
        OcrCount = t.OcrCount;
        TransCount = t.TransCount;
        InputLocked = t.InputLocked;
        RegionLock = t.RegionLock;
        VramStatus = t.VramStatus;
        LoadedModelName = t.LoadedModel;
        AotLoaded = t.AotLoaded;
        LamaLoaded = t.LamaLoaded;
        OcrLoaded = t.OcrLoaded;
        LunahookConnected = t.LunahookConnected;
        LunahookSelectedPid = t.LunahookSelectedPid;
        LunahookProcessName = t.LunahookSelectedProcess;
        LunahookArch = t.LunahookTargetArch;
        UseCv2Inpaint = t.UseCv2Inpaint;
        InpaintEngine = t.InpaintEngine;
        LiveSubtitleMode = t.LiveSubtitleMode;
        LiveInpaintMode = t.LiveInpaintMode;
        LiveSubTsukiMode = t.LiveSubTsukiMode;
        WordLearningEnabled = t.WordLearningEnabled;

        if (t.ChromeStatus is { } cs)
        {
            ChromeReady = cs.GoogleReady || cs.S1Ready || cs.S2Ready;
            ChromeStarting = cs.GoogleStarting || cs.S1Starting || cs.S2Starting;
        }

        if (!string.IsNullOrWhiteSpace(t.CurrentProfileId))
        {
            ActiveProfileId = t.CurrentProfileId;
            RefreshKeybindDisplayFromRawConfig();
        }

        if (!string.IsNullOrWhiteSpace(t.TranslationEngine))
        {
            ActiveEngine = t.TranslationEngine;
        }
    }

    public void ApplyKeybindsUpdated(JsonElement data)
    {
        if (data.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        if (data.TryGetProperty("global_binds", out JsonElement gb))
        {
            _rawConfig["global_binds"] = gb.Clone();
        }

        if (data.TryGetProperty("profiles", out JsonElement profs))
        {
            _rawConfig["profiles"] = profs.Clone();
        }

        if (data.TryGetProperty("current_profile_id", out JsonElement pid) && pid.ValueKind == JsonValueKind.String)
        {
            ActiveProfileId = pid.GetString() ?? ActiveProfileId;
        }

        RebuildProfilesFromRawConfig();
        RefreshKeybindDisplayFromRawConfig();
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void ApplyLogBatch(LogBatchPayload batch)
    {
        string channel = (batch.Channel ?? string.Empty).Trim().ToLowerInvariant();
        ObservableCollection<LogEntryDto>? target = channel switch
        {
            "sys" => RecentSysLogs,
            "ocr" => OcrLogs,
            "trans" => TransLogs,
            _ => null
        };

        if (target is null)
        {
            return;
        }

        foreach (LogEntryDto entry in batch.Entries)
        {
            target.Add(entry);
        }

        while (target.Count > 400)
        {
            target.RemoveAt(0);
        }
    }

    public void AppendLocalSysLog(string formattedMessage)
    {
        if (string.IsNullOrWhiteSpace(formattedMessage))
        {
            return;
        }

        void Add()
        {
            RecentSysLogs.Add(new LogEntryDto
            {
                Ts = DateTime.Now.ToString("HH:mm:ss"),
                Text = formattedMessage,
                Formatted = formattedMessage,
            });
            while (RecentSysLogs.Count > 400)
            {
                RecentSysLogs.RemoveAt(0);
            }
        }

        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(Add);
        }
        else
        {
            Add();
        }
    }

    public void QueueConfigPatch(string key, object? value)
    {
        _configWriter.QueuePatch(key, value);
    }

    public void QueueConfigPatch(IReadOnlyDictionary<string, object?> patch)
    {
        _configWriter.QueuePatch(patch);
    }

    public Task FlushPendingConfigAsync() => _configWriter.FlushAsync();

    public void SetLanguageLocalAndSync(string language)
    {
        string normalized = string.Equals(language, "en", StringComparison.OrdinalIgnoreCase) ? "en" : "tr";
        AppLanguage = normalized;
        Loc.Instance.SetLanguage(normalized);
        _rawConfig["app_language"] = JsonSerializer.SerializeToElement(normalized, IpcJson.Options);
        RefreshKeybindDisplayFromRawConfig();
        QueueConfigPatch("app_language", normalized);
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void SetThemeLocalAndSync(string branch, string presetId)
    {
        string effectiveBranch = branch;
        if (ThemeService.Instance.FindSavedTheme(presetId) is { } saved)
        {
            effectiveBranch = string.Equals(saved.Branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
        }

        ThemeBranch = effectiveBranch;
        ThemePreset = presetId;
        ThemeService.Instance.ApplyTheme(effectiveBranch, presetId);
        _rawConfig["theme_branch"] = JsonSerializer.SerializeToElement(effectiveBranch, IpcJson.Options);
        _rawConfig["theme_preset"] = JsonSerializer.SerializeToElement(presetId, IpcJson.Options);
        QueueConfigPatch(new Dictionary<string, object?>
        {
            ["theme_branch"] = effectiveBranch,
            ["theme_preset"] = presetId
        });
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    public void SaveCustomThemesLocalAndSync(
        IEnumerable<BabilDesktop.Shared.Theme.SavedCustomTheme> themes,
        string? activeBranch = null,
        string? activePresetId = null)
    {
        List<BabilDesktop.Shared.Theme.SavedCustomTheme> copy = themes.Select(t => t.Clone()).ToList();
        _savedCustomThemes = copy;
        ThemeService.Instance.SetSavedThemes(copy);
        OnPropertyChanged(nameof(SavedCustomThemes));

        var patch = new Dictionary<string, object?>
        {
            ["saved_custom_themes"] = copy,
        };
        _rawConfig["saved_custom_themes"] = JsonSerializer.SerializeToElement(copy, IpcJson.Options);

        if (!string.IsNullOrWhiteSpace(activeBranch) && !string.IsNullOrWhiteSpace(activePresetId))
        {
            string b = string.Equals(activeBranch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
            ThemeBranch = b;
            ThemePreset = activePresetId;
            _rawConfig["theme_branch"] = JsonSerializer.SerializeToElement(b, IpcJson.Options);
            _rawConfig["theme_preset"] = JsonSerializer.SerializeToElement(activePresetId, IpcJson.Options);
            patch["theme_branch"] = b;
            patch["theme_preset"] = activePresetId;
            ThemeService.Instance.ApplyTheme(b, activePresetId);
        }

        QueueConfigPatch(patch);
        ConfigSynced?.Invoke(this, EventArgs.Empty);
    }

    private void HydrateTypedPropertiesFromRawConfig(bool applyThemeAndLocale)
    {
        if (TryGetString("app_language", out string lang))
        {
            AppLanguage = lang;
            if (applyThemeAndLocale && !string.Equals(Loc.Instance.CurrentLanguage, lang, StringComparison.OrdinalIgnoreCase))
            {
                Loc.Instance.SetLanguage(lang);
            }
        }

        if (TryGetString("theme_branch", out string branch))
        {
            ThemeBranch = branch;
        }

        if (TryGetString("theme_preset", out string preset))
        {
            ThemePreset = preset;
        }

        if (TryGetString("last_profile", out string profId) && !string.IsNullOrWhiteSpace(profId))
        {
            ActiveProfileId = profId;
        }

        if (TryGetString("translation_engine", out string engine) && !string.IsNullOrWhiteSpace(engine))
        {
            ActiveEngine = engine;
        }

        EnableMouseWheelAdjust = GetBool("enable_mouse_wheel_adjust", _enableMouseWheelAdjust);
        UseCv2Inpaint = GetBool("use_cv2_inpaint", _useCv2Inpaint);
        InpaintEngine = GetStringOr("inpaint_engine", _inpaintEngine);
        LiveSubtitleMode = GetBool("live_subtitle_mode", _liveSubtitleMode);
        LiveInpaintMode = GetBool("live_inpaint_mode", _liveInpaintMode);
        LiveSubTsukiMode = GetBool("live_sub_tsuki_mode", _liveSubTsukiMode);
        WordLearningEnabled = GetBool("word_learning_enabled", _wordLearningEnabled);
        InGameWordTranslate = GetBool("in_game_word_translate", _inGameWordTranslate);

        SourceLang = GetStringOr("source_lang", _sourceLang);
        TargetLang = GetStringOr("target_lang", _targetLang);
        ChromePath = GetStringOr("chrome_path", _chromePath, allowEmpty: true);
        AutoStartChrome = GetBool("auto_start_chrome", _autoStartChrome);
        ChromeDaemonMode = GetBool("chrome_daemon_mode", _chromeDaemonMode);
        AutoLoadLocalModel = GetBool("auto_load_local_model", _autoLoadLocalModel);
        LocalModelsDir = GetStringOr("local_models_dir", _localModelsDir, allowEmpty: true);
        LocalActiveModel = GetStringOr("local_active_model", _localActiveModel);
        if (_rawConfig.TryGetValue("custom_local_models", out JsonElement customElem) && customElem.ValueKind == JsonValueKind.Array)
        {
            CustomLocalModels = customElem.Deserialize<List<CustomLocalModelDto>>(IpcJson.Options) ?? [];
        }
        LunahookDualTranslateEnabled = GetBool("lunahook_dual_translate_enabled", _lunahookDualTranslateEnabled);
        LunahookStage1Engine = GetStringOr("lunahook_stage1_engine", _lunahookStage1Engine);
        LunahookStage2Engine = GetStringOr("lunahook_stage2_engine", _lunahookStage2Engine);

        OcrModelTier = GetStringOr("ocr_model_tier", _ocrModelTier);
        RapidOcrFastMode = GetBool("rapidocr_fast_mode", _rapidOcrFastMode);
        SmartBgFilterEnabled = GetBool("smart_bg_filter_enabled", _smartBgFilterEnabled);
        FilterVerticalSigns = GetBool("filter_vertical_signs", _filterVerticalSigns);
        LiveOcrInterval = GetDouble("live_ocr_interval", _liveOcrInterval);
        AutoHideEnabled = GetBool("auto_hide_enabled", _autoHideEnabled);
        AutoHideDelay = GetDouble("auto_hide_delay", _autoHideDelay);
        NotificationOverlayDelay = GetDouble("notification_overlay_delay", _notificationOverlayDelay);

        PlacementMode = GetStringOr("placement_mode", _placementMode);
        CustomMultiplier = GetDouble("custom_multiplier", _customMultiplier);
        CustomBreakRatio = GetDouble("custom_break_ratio", _customBreakRatio);
        TextFontFamily = GetStringOr("text_font_family", _textFontFamily);
        TextFontBold = GetBool("text_font_bold", _textFontBold);
        TransFontStroke = GetBool("trans_font_stroke", _transFontStroke);
        TransStrokeWidth = GetInt("trans_stroke_width", _transStrokeWidth);
        TransTextColor = GetStringOr("trans_text_color", _transTextColor);
        TransStrokeColor = GetStringOr("trans_stroke_color", _transStrokeColor);
        InpaintFontSizeAuto = GetBool("inpaint_font_size_auto", _inpaintFontSizeAuto);
        InpaintFontSize = GetInt("inpaint_font_size", _inpaintFontSize);
        FavoriteFonts = ReadStringList("favorite_fonts") ?? _favoriteFonts;

        BoxOverlayEnabled = GetBool("box_overlay_enabled", _boxOverlayEnabled);
        BoxOverlayMode = GetStringOr("box_overlay_mode", _boxOverlayMode);
        BoxOverlayBarVisibility = GetStringOr("box_overlay_bar_visibility", _boxOverlayBarVisibility);
        BoxOverlayBarHideDelayMs = GetInt("box_overlay_bar_hide_delay_ms", _boxOverlayBarHideDelayMs);
        BoxOverlayBgOpacity = GetDouble("box_overlay_bg_opacity", _boxOverlayBgOpacity);
        BoxOverlayTextOpacity = GetDouble("box_overlay_text_opacity", _boxOverlayTextOpacity);
        BoxOverlayFontFamily = GetStringOr("box_overlay_font_family", _boxOverlayFontFamily);
        BoxOverlayFontSize = GetInt("box_overlay_font_size", _boxOverlayFontSize);
        BoxOverlayTextAlign = GetStringOr("box_overlay_text_align", _boxOverlayTextAlign);
        BoxOverlayFontBold = GetBool("box_overlay_font_bold", _boxOverlayFontBold);
        BoxOverlayFontStroke = GetBool("box_overlay_font_stroke", _boxOverlayFontStroke);
        BoxOverlayLocked = GetBool("box_overlay_locked", _boxOverlayLocked);
        BoxOverlayDynamicExpand = GetBool("box_overlay_dynamic_expand", _boxOverlayDynamicExpand);
        BoxOverlayTextColor = GetStringOr("box_overlay_text_color", _boxOverlayTextColor, allowEmpty: true);
        BoxOverlayStrokeColor = GetStringOr("box_overlay_stroke_color", _boxOverlayStrokeColor, allowEmpty: true);
        if (ReadIntArray("box_overlay_geom", 4) is { } geom)
        {
            BoxOverlayGeom = geom;
        }

        // Phase 5 properties.
        GlobalBinds = ReadStringMap("global_binds") ?? _globalBinds;
        LunahookSelectedExe = GetStringOr("lunahook_selected_exe", _lunahookSelectedExe, allowEmpty: true);
        LunahookFlushDelay = GetInt("lunahook_flush_delay", _lunahookFlushDelay);
        LunahookSendToBox = GetBool("lunahook_send_to_box", _lunahookSendToBox);
        LunahookAutoReconnect = GetBool("lunahook_auto_reconnect", _lunahookAutoReconnect);
        LunahookRenderMode = GetStringOr("lunahook_render_mode", _lunahookRenderMode);
        LunahookAutoHideOnText = GetBool("lunahook_auto_hide_on_text", _lunahookAutoHideOnText);
        if (_rawConfig.TryGetValue("lunahook_inpaint_region", out JsonElement lhReg) && lhReg.ValueKind == JsonValueKind.Null)
        {
            LunahookInpaintRegion = null;
        }
        else if (ReadIntArray("lunahook_inpaint_region", 4) is { } lhRegArr)
        {
            LunahookInpaintRegion = lhRegArr;
        }

        Dictionary<string, List<string>> savedHooks = ReadSavedHooksMap("lunahook_saved_hooks");
        if (savedHooks.Count == 0)
        {
            savedHooks = ReadSavedHooksMap("textractor_saved_hooks");
        }

        LunahookSavedHooks = savedHooks;
        LunahookDualMode = GetStringOr("lunahook_dual_mode", _lunahookDualMode);
        LunahookStage1Src = GetStringOr("lunahook_stage1_src", _lunahookStage1Src);
        LunahookStage1Tgt = GetStringOr("lunahook_stage1_tgt", _lunahookStage1Tgt);
        LunahookStage2Src = GetStringOr("lunahook_stage2_src", _lunahookStage2Src);
        LunahookStage2Tgt = GetStringOr("lunahook_stage2_tgt", _lunahookStage2Tgt);
        LunahookRegexEnabled = GetBool("lunahook_regex_enabled", _lunahookRegexEnabled);
        LunahookRegexFilters = ReadRegexRules("lunahook_regex_filters") ?? _lunahookRegexFilters;

        UpscaleProfile = GetStringOr("upscale_profile", _upscaleProfile);
        UpscaleEngineMode = GetStringOr("upscale_engine_mode", _upscaleEngineMode);
        UpscaleCunnyDenoise = GetBool("upscale_cunny_denoise", _upscaleCunnyDenoise);
        UpscaleAnime4k480p = GetBool("upscale_anime4k_480p", _upscaleAnime4k480p);
        UpscaleScaleforce2x = GetBool("upscale_scaleforce_2x", _upscaleScaleforce2x);
        UpscaleResampler = GetStringOr("upscale_resampler", _upscaleResampler);
        UpscaleCasEnabled = GetBool("upscale_cas_enabled", _upscaleCasEnabled);
        UpscaleCasSharpness = GetDouble("upscale_cas_sharpness", _upscaleCasSharpness);
        Anime4kModel = UpscaleCatalog.NormalizeModelKey(GetStringOr("anime4k_model", _anime4kModel));
        Anime4kFpsLimit = GetInt("anime4k_fps_limit", _anime4kFpsLimit);
        Anime4kFillScreen = GetBool("anime4k_fill_screen", _anime4kFillScreen);
        Anime4kScreenshotUpscale = GetBool("anime4k_screenshot_upscale", _anime4kScreenshotUpscale);
        Anime4kTargetTitle = GetStringOr("anime4k_target_title", _anime4kTargetTitle, allowEmpty: true);

        ScreenshotFormat = GetStringOr("screenshot_format", _screenshotFormat);
        ScreenshotQuality = GetInt("screenshot_quality", _screenshotQuality);
        ScreenshotWebpMethod = GetInt("screenshot_webp_method", _screenshotWebpMethod);
        ScreenshotAvifSpeed = GetInt("screenshot_avif_speed", _screenshotAvifSpeed);
        ScreenshotJxlEffort = GetInt("screenshot_jxl_effort", _screenshotJxlEffort);
        ScreenshotPngCompressLevel = GetInt("screenshot_png_compress_level", _screenshotPngCompressLevel);
        ScreenshotRawSaveDir = GetStringOr("screenshot_raw_save_dir", _screenshotRawSaveDir, allowEmpty: true);
        ScreenshotProcessedSaveDir = GetStringOr("screenshot_processed_save_dir", _screenshotProcessedSaveDir, allowEmpty: true);
        ScreenshotCgModeEnabled = GetBool("screenshot_cg_mode_enabled", _screenshotCgModeEnabled);
        ScreenshotCgFormat = GetStringOr("screenshot_cg_format", _screenshotCgFormat);
        ScreenshotCgQuality = GetInt("screenshot_cg_quality", _screenshotCgQuality);
        ScreenshotCgWebpMethod = GetInt("screenshot_cg_webp_method", _screenshotCgWebpMethod);
        ScreenshotCgAvifSpeed = GetInt("screenshot_cg_avif_speed", _screenshotCgAvifSpeed);
        ScreenshotCgJxlEffort = GetInt("screenshot_cg_jxl_effort", _screenshotCgJxlEffort);
        ScreenshotCgPngCompressLevel = GetInt("screenshot_cg_png_compress_level", _screenshotCgPngCompressLevel);

        TargetWordBlockKeyboard = GetBool("target_word_block_keyboard", _targetWordBlockKeyboard);
        TargetWordExcludedKeys = ReadStringList("target_word_excluded_keys") ?? _targetWordExcludedKeys;
        WordLearningInterval = GetDouble("word_learning_interval", _wordLearningInterval);
        WordOverlayDelay = GetDouble("word_overlay_delay", _wordOverlayDelay);
        ThemeAutoHarmony = GetBool("theme_auto_harmony", _themeAutoHarmony);

        var loadedSaved = ReadSavedCustomThemes();
        if (loadedSaved is not null)
        {
            _savedCustomThemes = loadedSaved;
            ThemeService.Instance.SetSavedThemes(_savedCustomThemes);
            OnPropertyChanged(nameof(SavedCustomThemes));
        }

        if (applyThemeAndLocale)
        {
            Dictionary<string, string>? customDark = ReadStringMap("custom_dark_colors");
            Dictionary<string, string>? customLight = ReadStringMap("custom_light_colors");
            var targetPalette = ThemeService.Instance.ResolveEffectivePalette(
                ThemeBranch,
                ThemePreset,
                customDark,
                customLight);
            if (!targetPalette.EqualsVisual(ThemeService.Instance.CurrentPalette))
            {
                ThemeService.Instance.ApplyTheme(ThemeBranch, ThemePreset, customDark, customLight);
            }
            else
            {
                if (customDark is not null)
                {
                    ThemeService.Instance.RestoreCustomColorsSnapshot("dark", customDark);
                }

                if (customLight is not null)
                {
                    ThemeService.Instance.RestoreCustomColorsSnapshot("light", customLight);
                }
            }
        }

        RebuildProfilesFromRawConfig();
        RefreshKeybindDisplayFromRawConfig();
    }

    private List<BabilDesktop.Shared.Theme.SavedCustomTheme>? ReadSavedCustomThemes()
    {
        if (!_rawConfig.TryGetValue("saved_custom_themes", out JsonElement elem) || elem.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        return BabilDesktop.Shared.Theme.SavedCustomTheme.ParseList(elem);
    }

    private void RebuildProfilesFromRawConfig()
    {
        if (!_rawConfig.TryGetValue("profiles", out JsonElement profs) || profs.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        var parsed = new List<ProfileDto>();
        foreach (JsonProperty prop in profs.EnumerateObject())
        {
            ProfileDto? dto = prop.Value.Deserialize<ProfileDto>(IpcJson.Options);
            if (dto is null)
            {
                continue;
            }

            dto.Id = prop.Name;
            parsed.Add(dto);
        }

        if (parsed.Count == 0)
        {
            return;
        }

        Profiles.Clear();
        foreach (ProfileDto p in parsed)
        {
            Profiles.Add(p);
        }

        OnPropertyChanged(nameof(ActiveProfile));
    }

    private void RefreshKeybindDisplayFromRawConfig()
    {
        if (_rawConfig.TryGetValue("global_binds", out JsonElement gb) &&
            gb.ValueKind == JsonValueKind.Object &&
            gb.TryGetProperty("take_screenshot", out JsonElement ssProp))
        {
            ScreenshotKeyDisplay = Loc.Instance.FormatKeyDisplayName(ssProp.GetString());
        }

        ProfileDto? active = ActiveProfile;
        if (active is not null)
        {
            ActiveProfileName = string.IsNullOrWhiteSpace(active.Name) ? active.Id : active.Name;
            ActiveProfileRegion = active.Region is { Length: 4 } ? (int[])active.Region.Clone() : null;
            active.Binds.TryGetValue("translate", out string? trKey);
            active.Binds.TryGetValue("hide", out string? hideKey);
            TranslateKeyDisplay = Loc.Instance.FormatKeyDisplayName(trKey);
            HideKeyDisplay = Loc.Instance.FormatKeyDisplayName(hideKey);
            return;
        }

        if (_rawConfig.TryGetValue("profiles", out JsonElement profs) &&
            profs.ValueKind == JsonValueKind.Object &&
            profs.TryGetProperty(ActiveProfileId, out JsonElement activeProf) &&
            activeProf.ValueKind == JsonValueKind.Object)
        {
            if (activeProf.TryGetProperty("name", out JsonElement nameProp) &&
                nameProp.ValueKind == JsonValueKind.String)
            {
                ActiveProfileName = nameProp.GetString() ?? ActiveProfileId;
            }

            if (activeProf.TryGetProperty("binds", out JsonElement binds) &&
                binds.ValueKind == JsonValueKind.Object)
            {
                string? trKey = binds.TryGetProperty("translate", out JsonElement tk) ? tk.GetString() : null;
                string? hideKey = binds.TryGetProperty("hide", out JsonElement hk) ? hk.GetString() : null;
                TranslateKeyDisplay = Loc.Instance.FormatKeyDisplayName(trKey);
                HideKeyDisplay = Loc.Instance.FormatKeyDisplayName(hideKey);
            }
        }
    }

    private bool TryGetString(string key, out string value)
    {
        value = string.Empty;
        if (_rawConfig.TryGetValue(key, out JsonElement elem) && elem.ValueKind == JsonValueKind.String)
        {
            value = elem.GetString() ?? string.Empty;
            return true;
        }

        return false;
    }

    private string GetStringOr(string key, string fallback, bool allowEmpty = false)
    {
        if (TryGetString(key, out string val))
        {
            return allowEmpty || !string.IsNullOrWhiteSpace(val) ? val : fallback;
        }

        return fallback;
    }

    private bool GetBool(string key, bool fallback)
    {
        if (_rawConfig.TryGetValue(key, out JsonElement elem))
        {
            if (elem.ValueKind == JsonValueKind.True) return true;
            if (elem.ValueKind == JsonValueKind.False) return false;
        }

        return fallback;
    }

    private int GetInt(string key, int fallback)
    {
        if (_rawConfig.TryGetValue(key, out JsonElement elem) && elem.ValueKind == JsonValueKind.Number)
        {
            if (elem.TryGetInt32(out int iv)) return iv;
            if (elem.TryGetDouble(out double dv)) return (int)Math.Round(dv);
        }

        return fallback;
    }

    private double GetDouble(string key, double fallback)
    {
        if (_rawConfig.TryGetValue(key, out JsonElement elem) && elem.ValueKind == JsonValueKind.Number &&
            elem.TryGetDouble(out double dv))
        {
            return dv;
        }

        return fallback;
    }

    private int[]? ReadIntArray(string key, int requiredLen)
    {
        if (!_rawConfig.TryGetValue(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        if (elem.GetArrayLength() != requiredLen)
        {
            return null;
        }

        var arr = new int[requiredLen];
        int i = 0;
        foreach (JsonElement item in elem.EnumerateArray())
        {
            if (!item.TryGetInt32(out int val))
            {
                return null;
            }

            arr[i++] = val;
        }

        return arr;
    }

    private List<string>? ReadStringList(string key)
    {
        if (!_rawConfig.TryGetValue(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        var list = new List<string>();
        foreach (JsonElement item in elem.EnumerateArray())
        {
            if (item.ValueKind == JsonValueKind.String && item.GetString() is { } s && !string.IsNullOrWhiteSpace(s))
            {
                list.Add(s);
            }
        }

        return list;
    }

    private Dictionary<string, string>? ReadStringMap(string key)
    {
        if (!_rawConfig.TryGetValue(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Object)
        {
            return null;
        }

        var map = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (JsonProperty prop in elem.EnumerateObject())
        {
            if (prop.Value.ValueKind == JsonValueKind.String && prop.Value.GetString() is { } s)
            {
                map[prop.Name] = s;
            }
        }

        return map;
    }

    private Dictionary<string, List<string>> ReadSavedHooksMap(string key)
    {
        var map = new Dictionary<string, List<string>>(StringComparer.OrdinalIgnoreCase);
        if (!_rawConfig.TryGetValue(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Object)
        {
            return map;
        }

        foreach (JsonProperty prop in elem.EnumerateObject())
        {
            if (prop.Value.ValueKind != JsonValueKind.Array)
            {
                continue;
            }

            var codes = new List<string>();
            foreach (JsonElement item in prop.Value.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.String && item.GetString() is { } code && !string.IsNullOrWhiteSpace(code))
                {
                    codes.Add(code);
                }
            }

            map[prop.Name] = codes;
        }

        return map;
    }

    private List<LunaHookRegexRuleDto>? ReadRegexRules(string key)
    {
        if (!_rawConfig.TryGetValue(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        return elem.Deserialize<List<LunaHookRegexRuleDto>>(IpcJson.Options) ?? [];
    }

    public static string FormatEngineName(string? engine) => engine switch
    {
        "google_api" or "fast_google" or "translate_a" => "Google Quick",
        "google_web_rpc" => "Google Web RPC",
        "ts_google" or "translators" => "Translators (Google)",
        "ts_bing" => "Translators (Bing)",
        "ts_yandex" => "Translators (Yandex)",
        "google" or "google2" => "Google Chrome JS",
        "yandex_chrome" => "Yandex Chrome JS",
        null or "" => "Google Quick",
        _ when engine.StartsWith("quickmt_", StringComparison.OrdinalIgnoreCase) =>
            $"QuickMT ({engine["quickmt_".Length..].Replace("-", " → ").ToUpperInvariant()})",
        _ when engine.StartsWith("local_", StringComparison.OrdinalIgnoreCase) => engine[6..],
        _ => engine
    };

    private void OnBackendEvent(string eventName, JsonElement data)
    {
        void Apply()
        {
            try
            {
                ApplyEventCore(eventName, data);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"[BabilUI] Failed applying backend event '{eventName}': {ex.Message}");
            }
        }

        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null)
        {
            if (dispatcher.HasShutdownStarted)
            {
                return;
            }

            if (!dispatcher.CheckAccess())
            {
                dispatcher.BeginInvoke(Apply);
                return;
            }
        }

        Apply();
    }

    private void ApplyEventCore(string eventName, JsonElement data)
    {
        {
            switch (eventName)
            {
                case "boot.progress":
                {
                    BootProgressPayload? prog = data.Deserialize<BootProgressPayload>(IpcJson.Options);
                    if (prog is not null)
                    {
                        ApplyBootProgress(prog);
                    }

                    break;
                }
                case "backend.ready":
                    ApplyReadySnapshot(data);
                    break;
                case "status.telemetry":
                {
                    TelemetryPayload? tel = data.Deserialize<TelemetryPayload>(IpcJson.Options);
                    if (tel is not null)
                    {
                        ApplyTelemetry(tel);
                    }

                    break;
                }
                case "config.synced":
                    ApplyConfigDictionary(data);
                    break;
                case "keybinds.updated":
                    ApplyKeybindsUpdated(data);
                    break;
                case "ocr.count":
                    if (data.TryGetProperty("count", out JsonElement oc) && oc.TryGetInt32(out int oCnt))
                    {
                        OcrCount = oCnt;
                    }

                    break;
                case "trans.count":
                    if (data.TryGetProperty("count", out JsonElement tc) && tc.TryGetInt32(out int tCnt))
                    {
                        TransCount = tCnt;
                    }

                    break;
                case "inpaint.font_size_changed":
                    if (data.TryGetProperty("font_size", out JsonElement fsElem) && fsElem.TryGetInt32(out int fs))
                    {
                        InpaintFontSize = Math.Clamp(fs, 12, 60);
                        _rawConfig["inpaint_font_size"] = fsElem.Clone();
                        ConfigSynced?.Invoke(this, EventArgs.Empty);
                    }

                    break;
                case "model.download.progress":
                {
                    ModelDownloadProgressPayload? p = data.Deserialize<ModelDownloadProgressPayload>(IpcJson.Options);
                    if (p is not null)
                    {
                        ApplyModelDownloadProgress(p);
                    }

                    break;
                }
                case "model.download.status":
                {
                    ModelDownloadStatusPayload? s = data.Deserialize<ModelDownloadStatusPayload>(IpcJson.Options);
                    if (s is not null)
                    {
                        ApplyModelDownloadStatus(s);
                    }

                    break;
                }
                case "model.download.finished":
                {
                    ModelDownloadFinishedPayload? f = data.Deserialize<ModelDownloadFinishedPayload>(IpcJson.Options);
                    if (f is not null)
                    {
                        ApplyModelDownloadFinished(f);
                    }

                    break;
                }
                case "quickmt.download.progress":
                {
                    QuickMtDownloadProgressPayload? p = data.Deserialize<QuickMtDownloadProgressPayload>(IpcJson.Options);
                    if (p is not null)
                    {
                        QuickMtDownloadProgress?.Invoke(this, p);
                    }

                    break;
                }
                case "quickmt.download.status":
                {
                    QuickMtDownloadStatusPayload? s = data.Deserialize<QuickMtDownloadStatusPayload>(IpcJson.Options);
                    if (s is not null)
                    {
                        QuickMtDownloadStatus?.Invoke(this, s);
                    }

                    break;
                }
                case "quickmt.download.finished":
                {
                    QuickMtDownloadFinishedPayload? f = data.Deserialize<QuickMtDownloadFinishedPayload>(IpcJson.Options);
                    if (f is not null)
                    {
                        QuickMtDownloadFinished?.Invoke(this, f);
                    }

                    break;
                }
                case "fonts.installed_changed":
                {
                    if (data.TryGetProperty("fonts", out JsonElement fontsEl) && fontsEl.ValueKind == JsonValueKind.Array)
                    {
                        List<InstalledGoogleFontDto>? list = fontsEl.Deserialize<List<InstalledGoogleFontDto>>(IpcJson.Options);
                        if (list is not null)
                        {
                            PortableFontLoader.SyncInstalledFonts(list);
                            InstalledGoogleFonts = list;
                        }
                    }

                    break;
                }
                case "fonts.auto_status":
                {
                    FontAutoStatusPayload? st = data.Deserialize<FontAutoStatusPayload>(IpcJson.Options);
                    if (st is not null)
                    {
                        string phase = (st.Phase ?? "idle").Trim().ToLowerInvariant();
                        IsAutoFontArmed = st.Armed || phase == "armed";
                        AutoFontArmedTarget = IsAutoFontArmed ? (st.Target ?? string.Empty) : string.Empty;
                        IsAutoFontBusy = phase is "downloading_model" or "analyzing" or "downloading_font";
                        AutoFontStatusText = st.Message ?? string.Empty;
                        AutoFontDownloadPercent = Math.Clamp(st.Percent, 0, 100);
                    }

                    break;
                }
                case "ui.request_chrome_path":
                    ChromePathRequested?.Invoke(this, EventArgs.Empty);
                    break;
                case "log.batch":
                {
                    LogBatchPayload? batch = data.Deserialize<LogBatchPayload>(IpcJson.Options);
                    if (batch is not null)
                    {
                        ApplyLogBatch(batch);
                    }

                    break;
                }
                case "lunahook.thread":
                {
                    LunaHookThreadDto? thread = data.Deserialize<LunaHookThreadDto>(IpcJson.Options);
                    if (thread is not null)
                    {
                        LunaHookThreadDto? existing = LunahookThreads.FirstOrDefault(
                            t => string.Equals(t.Handle, thread.Handle, StringComparison.OrdinalIgnoreCase));
                        if (existing is not null)
                        {
                            existing.Count = thread.Count;
                            existing.LastText = thread.LastText;
                            if (!string.IsNullOrWhiteSpace(thread.Name))
                            {
                                existing.Name = thread.Name;
                            }
                        }
                        else
                        {
                            LunahookThreads.Add(thread);
                        }
                    }

                    break;
                }
                case "lunahook.dialogue":
                {
                    LunaHookDialoguePayload? item = data.Deserialize<LunaHookDialoguePayload>(IpcJson.Options);
                    if (item is not null)
                    {
                        AddPreviewLunahookDialogue(item);
                    }

                    break;
                }
                case "lunahook.status":
                {
                    LunaHookStatusPayload? st = data.Deserialize<LunaHookStatusPayload>(IpcJson.Options);
                    if (st is not null)
                    {
                        LunahookConnected = st.Connected;
                        LunahookSelectedPid = st.Pid;
                        if (!string.IsNullOrWhiteSpace(st.Process))
                        {
                            LunahookProcessName = st.Process;
                        }

                        if (!string.IsNullOrWhiteSpace(st.Arch))
                        {
                            LunahookArch = st.Arch;
                        }

                        LunahookStatusChanged?.Invoke(this, st);
                    }

                    break;
                }
                case "lunahook.install_progress":
                    if (data.TryGetProperty("percent", out JsonElement pctElem) && pctElem.TryGetInt32(out int pct))
                    {
                        LunahookInstallProgress?.Invoke(this, Math.Clamp(pct, 0, 100));
                    }

                    break;
                case "keybind.captured":
                {
                    KeybindCapturedPayload? kc = data.Deserialize<KeybindCapturedPayload>(IpcJson.Options);
                    if (kc is not null)
                    {
                        KeybindCaptured?.Invoke(this, kc);
                    }

                    break;
                }
            }
        }
    }

    private async Task FlushPatchAsync(Dictionary<string, object?> patch)
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        await _host.SendRequestAsync("config.patch", new { patch, save = true }).ConfigureAwait(false);
    }

    public void Dispose()
    {
        if (_host is not null)
        {
            _host.EventReceived -= OnBackendEvent;
        }

        _configWriter.Dispose();
    }
}
