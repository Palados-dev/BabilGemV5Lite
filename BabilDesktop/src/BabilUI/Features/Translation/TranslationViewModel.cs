using System.Collections.ObjectModel;
using System.Collections.Specialized;
using System.ComponentModel;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Threading;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Dialogs;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;
using Microsoft.Win32;

namespace BabilUI.Features.Translation;

/// <summary>
/// Row ViewModel for a predefined HuggingFace GGUF model download card.
/// </summary>
public sealed class LocalModelCardItem : ObservableObject
{
    private bool _isInstalled;
    private bool _isDownloading;
    private double _downloadPercent;
    private string _statusText = string.Empty;
    private string _description = string.Empty;
    private string _actionButtonText = string.Empty;

    public LocalModelCardItem(
        SupportedModelDto metadata,
        AsyncRelayCommand<LocalModelCardItem> downloadOrCancelCommand,
        AsyncRelayCommand<LocalModelCardItem> deleteCommand)
    {
        Metadata = metadata;
        DownloadOrCancelCommand = downloadOrCancelCommand;
        DeleteCommand = deleteCommand;
        RefreshLocalization();
    }

    public SupportedModelDto Metadata { get; }
    public AsyncRelayCommand<LocalModelCardItem> DownloadOrCancelCommand { get; }
    public AsyncRelayCommand<LocalModelCardItem> DeleteCommand { get; }

    public string Title => Metadata.Title;
    public string SizeBadge => Metadata.SizeStr;
    public string VramBadge => $"VRAM: {Metadata.VramReq}";
    public string Filename => Metadata.Filename;
    public string Key => Metadata.Key;

    public string Description
    {
        get => _description;
        private set => SetProperty(ref _description, value);
    }

    public bool IsInstalled
    {
        get => _isInstalled;
        set
        {
            if (SetProperty(ref _isInstalled, value))
            {
                RefreshLocalization();
                OnPropertyChanged(nameof(CanDownload));
            }
        }
    }

    public bool IsDownloading
    {
        get => _isDownloading;
        set
        {
            if (SetProperty(ref _isDownloading, value))
            {
                RefreshLocalization();
                OnPropertyChanged(nameof(CanDownload));
            }
        }
    }

    public bool CanDownload => !IsInstalled || IsDownloading;

    public double DownloadPercent
    {
        get => _downloadPercent;
        set => SetProperty(ref _downloadPercent, Math.Clamp(value, 0, 100));
    }

    public string StatusText
    {
        get => _statusText;
        set => SetProperty(ref _statusText, value);
    }

    public string ActionButtonText
    {
        get => _actionButtonText;
        private set => SetProperty(ref _actionButtonText, value);
    }

    public void RefreshLocalization()
    {
        Description = !string.IsNullOrWhiteSpace(Metadata.DescKey)
            ? Loc.Instance[Metadata.DescKey]
            : (Loc.Instance.CurrentLanguage == "en" ? Metadata.DescEn : Metadata.DescTr);

        if (IsDownloading)
        {
            ActionButtonText = Loc.Instance["btn_cancel_download"];
        }
        else if (IsInstalled)
        {
            ActionButtonText = Loc.Instance.Format("btn_downloaded_model", ("size", Metadata.SizeStr));
        }
        else
        {
            ActionButtonText = Loc.Instance.Format("btn_download_model", ("size", Metadata.SizeStr));
        }
    }
}

/// <summary>
/// ViewModel for the Translation & AI workspace (Engines & Languages, Local AI GGUF, Quick Translate).
/// </summary>
public sealed class TranslationViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private readonly DispatcherTimer _quickDebounceTimer;
    private readonly DispatcherTimer _copiedResetTimer;
    private OverlayManager? _overlayManager;

    private bool _isSyncing;
    private bool _hasScannedOnReady;
    private bool _userChangedQuickLangs;
    private bool _quickLangsSyncedFromStore;
    private long _quickTranslateSeq;
    private string? _activeCustomDownloadKey;

    private string _selectedEngineCode = "google_api";
    private string _selectedSourceLangCode = "en";
    private string _selectedTargetLangCode = "tr";
    private string _engineDescription = string.Empty;
    private string _chromePathDisplay = string.Empty;
    private bool _autoStartChrome;
    private bool _chromeDaemonMode = true;
    private bool _autoLoadLocalModel;
    private bool _isDualPipelineVisible;
    private string _dualPipelineSummary = string.Empty;
    private bool _isClearingChromeCache;

    private string _modelsDirectoryDisplay = "models";
    private string _selectedLocalModelFilename = string.Empty;
    private string _vramStatusDisplay = string.Empty;
    private string _vramStatusTone = "muted";
    private bool _isVramLoaded;
    private bool _isLocalVramLoading;
    private string _localVramButtonText = string.Empty;

    private string _customDownloadUrl = string.Empty;
    private bool _isCustomDownloading;
    private double _customDownloadPercent;
    private string _customDownloadStatus = string.Empty;

    private string _quickSourceLangCode = "auto";
    private string _quickTargetLangCode = "tr";
    private string _quickSourceText = string.Empty;
    private string _quickTargetText = string.Empty;
    private string _quickStatusText = string.Empty;
    private string _quickCharCountText = string.Empty;
    private string _quickEngineDisplay = string.Empty;
    private string _quickElapsedText = string.Empty;

    public TranslationViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        _quickDebounceTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        _quickDebounceTimer.Tick += (_, _) =>
        {
            _quickDebounceTimer.Stop();
            _ = RunQuickTranslateAsync();
        };

        _copiedResetTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
        _copiedResetTimer.Tick += (_, _) =>
        {
            _copiedResetTimer.Stop();
            QuickStatusText = Loc.Instance["quick_trans_ready"];
        };

        SelectChromeExeCommand = new AsyncRelayCommand(SelectChromeExeAsync);
        ClearChromeCacheCommand = new AsyncRelayCommand(ClearChromeCacheAsync);
        SwapMainLanguagesCommand = new RelayCommand(SwapMainLanguages);
        BrowseModelsFolderCommand = new AsyncRelayCommand(BrowseModelsFolderAsync);
        RescanModelsCommand = new AsyncRelayCommand(ScanModelsAsync);
        ToggleActiveModelVramCommand = new AsyncRelayCommand(ToggleActiveModelVramAsync);
        PurgeLocalVramCommand = new AsyncRelayCommand(PurgeLocalVramAsync);
        DeleteActiveModelCommand = new AsyncRelayCommand(DeleteActiveModelAsync);
        DownloadOrCancelCatalogModelCommand = new AsyncRelayCommand<LocalModelCardItem>(DownloadOrCancelCatalogModelAsync);
        DeleteCatalogModelCommand = new AsyncRelayCommand<LocalModelCardItem>(DeleteCatalogModelAsync);
        DownloadOrCancelCustomUrlCommand = new AsyncRelayCommand(DownloadOrCancelCustomUrlAsync);

        RunQuickTranslateCommand = new AsyncRelayCommand(RunQuickTranslateAsync);
        QuickSwapCommand = new RelayCommand(SwapQuickLanguages);
        QuickClearCommand = new RelayCommand(ClearQuickTranslate);
        QuickCopyCommand = new RelayCommand(CopyQuickTranslate);

        SourceLanguageOptions = TranslationLanguageCatalog.SourceLanguages;
        TargetLanguageOptions = TranslationLanguageCatalog.TargetLanguages;

        Store.PropertyChanged += OnStorePropertyChanged;
        Store.ConfigSynced += OnStoreConfigSynced;
        Store.ModelDownloadProgress += OnModelDownloadProgress;
        Store.ModelDownloadStatus += OnModelDownloadStatus;
        Store.ModelDownloadFinished += OnModelDownloadFinished;
        ((INotifyCollectionChanged)Store.ScannedModels).CollectionChanged += OnScannedModelsChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RebuildCatalogCards();
        SyncFromStore();

        if (Store.IsBackendReady && _host is { IsRunning: true })
        {
            _hasScannedOnReady = true;
            _ = ScanModelsAsync();
        }
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public IReadOnlyList<SelectOption> SourceLanguageOptions { get; }
    public IReadOnlyList<SelectOption> TargetLanguageOptions { get; }
    public ObservableCollection<SelectOption> EngineOptions { get; } = [];
    public ObservableCollection<SelectOption> LocalModelChoices { get; } = [];
    public ObservableCollection<LocalModelCardItem> CatalogModels { get; } = [];

    public AsyncRelayCommand SelectChromeExeCommand { get; }
    public AsyncRelayCommand ClearChromeCacheCommand { get; }
    public RelayCommand SwapMainLanguagesCommand { get; }
    public AsyncRelayCommand BrowseModelsFolderCommand { get; }
    public AsyncRelayCommand RescanModelsCommand { get; }
    public AsyncRelayCommand ToggleActiveModelVramCommand { get; }
    public AsyncRelayCommand PurgeLocalVramCommand { get; }
    public AsyncRelayCommand DeleteActiveModelCommand { get; }
    public AsyncRelayCommand<LocalModelCardItem> DownloadOrCancelCatalogModelCommand { get; }
    public AsyncRelayCommand<LocalModelCardItem> DeleteCatalogModelCommand { get; }
    public AsyncRelayCommand DownloadOrCancelCustomUrlCommand { get; }

    public AsyncRelayCommand RunQuickTranslateCommand { get; }
    public RelayCommand QuickSwapCommand { get; }
    public RelayCommand QuickClearCommand { get; }
    public RelayCommand QuickCopyCommand { get; }

    public string SelectedEngineCode
    {
        get => _selectedEngineCode;
        set
        {
            if (SetProperty(ref _selectedEngineCode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                OnEngineChangedByUser(value);
            }
        }
    }

    public string SelectedSourceLangCode
    {
        get => _selectedSourceLangCode;
        set
        {
            if (SetProperty(ref _selectedSourceLangCode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["source_lang"] = value });
            }
        }
    }

    public string SelectedTargetLangCode
    {
        get => _selectedTargetLangCode;
        set
        {
            if (SetProperty(ref _selectedTargetLangCode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["target_lang"] = value });
            }
        }
    }

    public string EngineDescription
    {
        get => _engineDescription;
        private set => SetProperty(ref _engineDescription, value);
    }

    public string ChromePathDisplay
    {
        get => _chromePathDisplay;
        private set => SetProperty(ref _chromePathDisplay, value);
    }

    public bool AutoStartChrome
    {
        get => _autoStartChrome;
        set
        {
            if (SetProperty(ref _autoStartChrome, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["auto_start_chrome"] = value });
            }
        }
    }

    public bool ChromeDaemonMode
    {
        get => _chromeDaemonMode;
        set
        {
            if (SetProperty(ref _chromeDaemonMode, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["chrome_daemon_mode"] = value });
            }
        }
    }

    public bool AutoLoadLocalModel
    {
        get => _autoLoadLocalModel;
        set
        {
            if (SetProperty(ref _autoLoadLocalModel, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["auto_load_local_model"] = value });
            }
        }
    }

    public bool IsDualPipelineVisible
    {
        get => _isDualPipelineVisible;
        private set => SetProperty(ref _isDualPipelineVisible, value);
    }

    public string DualPipelineSummary
    {
        get => _dualPipelineSummary;
        private set => SetProperty(ref _dualPipelineSummary, value);
    }

    public bool IsClearingChromeCache
    {
        get => _isClearingChromeCache;
        private set
        {
            if (SetProperty(ref _isClearingChromeCache, value))
            {
                OnPropertyChanged(nameof(CanClearChromeCache));
            }
        }
    }

    public bool CanClearChromeCache => !_isClearingChromeCache;

    public string ModelsDirectoryDisplay
    {
        get => _modelsDirectoryDisplay;
        private set => SetProperty(ref _modelsDirectoryDisplay, value);
    }

    public string SelectedLocalModelFilename
    {
        get => _selectedLocalModelFilename;
        set
        {
            if (SetProperty(ref _selectedLocalModelFilename, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                OnLocalModelChangedByUser(value);
            }
        }
    }

    public bool HasScannedModels => Store.ScannedModels.Count > 0;

    public string VramStatusDisplay
    {
        get => _vramStatusDisplay;
        private set => SetProperty(ref _vramStatusDisplay, value);
    }

    public string VramStatusTone
    {
        get => _vramStatusTone;
        private set => SetProperty(ref _vramStatusTone, value);
    }

    public bool IsVramLoaded
    {
        get => _isVramLoaded;
        private set => SetProperty(ref _isVramLoaded, value);
    }

    public bool IsLocalVramLoading
    {
        get => _isLocalVramLoading;
        private set => SetProperty(ref _isLocalVramLoading, value);
    }

    public string LocalVramButtonText
    {
        get => _localVramButtonText;
        private set => SetProperty(ref _localVramButtonText, value);
    }

    public string CustomDownloadUrl
    {
        get => _customDownloadUrl;
        set => SetProperty(ref _customDownloadUrl, value);
    }

    public bool IsCustomDownloading
    {
        get => _isCustomDownloading;
        private set
        {
            if (SetProperty(ref _isCustomDownloading, value))
            {
                OnPropertyChanged(nameof(CustomDownloadButtonText));
            }
        }
    }

    public double CustomDownloadPercent
    {
        get => _customDownloadPercent;
        private set => SetProperty(ref _customDownloadPercent, Math.Clamp(value, 0, 100));
    }

    public string CustomDownloadStatus
    {
        get => _customDownloadStatus;
        private set => SetProperty(ref _customDownloadStatus, value);
    }

    public string CustomDownloadButtonText =>
        Loc.Instance[IsCustomDownloading ? "btn_cancel_download" : "btn_custom_download"];

    public string QuickSourceLangCode
    {
        get => _quickSourceLangCode;
        set
        {
            if (SetProperty(ref _quickSourceLangCode, value) && !_isSyncing)
            {
                _userChangedQuickLangs = true;
                if (!string.IsNullOrWhiteSpace(QuickSourceText))
                {
                    _quickDebounceTimer.Stop();
                    _quickDebounceTimer.Start();
                }
            }
        }
    }

    public string QuickTargetLangCode
    {
        get => _quickTargetLangCode;
        set
        {
            if (SetProperty(ref _quickTargetLangCode, value) && !_isSyncing)
            {
                _userChangedQuickLangs = true;
                if (!string.IsNullOrWhiteSpace(QuickSourceText))
                {
                    _quickDebounceTimer.Stop();
                    _quickDebounceTimer.Start();
                }
            }
        }
    }

    public string QuickSourceText
    {
        get => _quickSourceText;
        set
        {
            if (SetProperty(ref _quickSourceText, value))
            {
                UpdateQuickCharCount();
                if (!_isSyncing)
                {
                    if (string.IsNullOrWhiteSpace(value))
                    {
                        _quickDebounceTimer.Stop();
                        QuickTargetText = string.Empty;
                        QuickElapsedText = string.Empty;
                        QuickStatusText = Loc.Instance["quick_trans_ready"];
                    }
                    else
                    {
                        QuickStatusText = "...";
                        _quickDebounceTimer.Stop();
                        _quickDebounceTimer.Start();
                    }
                }
            }
        }
    }

    public string QuickTargetText
    {
        get => _quickTargetText;
        set => SetProperty(ref _quickTargetText, value);
    }

    public string QuickStatusText
    {
        get => _quickStatusText;
        private set => SetProperty(ref _quickStatusText, value);
    }

    public string QuickCharCountText
    {
        get => _quickCharCountText;
        private set => SetProperty(ref _quickCharCountText, value);
    }

    public string QuickEngineDisplay
    {
        get => _quickEngineDisplay;
        private set => SetProperty(ref _quickEngineDisplay, value);
    }

    public string QuickElapsedText
    {
        get => _quickElapsedText;
        private set => SetProperty(ref _quickElapsedText, value);
    }

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public static bool TryValidateCustomGgufUrl(string? url, out string filename)
    {
        filename = string.Empty;
        string trimmed = (url ?? string.Empty).Trim();
        if (string.IsNullOrWhiteSpace(trimmed))
        {
            return false;
        }

        string clean = trimmed.Split('?', 2)[0].TrimEnd('/');
        int slashIdx = clean.LastIndexOf('/');
        filename = slashIdx >= 0 ? clean[(slashIdx + 1)..] : clean;
        return filename.EndsWith(".gguf", StringComparison.OrdinalIgnoreCase);
    }

    public void SyncFromStore()
    {
        _isSyncing = true;
        try
        {
            RebuildEngineOptions();
            RebuildLocalModelChoices();

            SelectedEngineCode = ResolveEffectiveEngineSelection(Store.ActiveEngine);
            SelectedSourceLangCode = string.IsNullOrWhiteSpace(Store.SourceLang) ? "en" : Store.SourceLang;
            SelectedTargetLangCode = string.IsNullOrWhiteSpace(Store.TargetLang) ? "tr" : Store.TargetLang;
            if (!_userChangedQuickLangs && !_quickLangsSyncedFromStore && Store.IsBackendReady)
            {
                if (!string.IsNullOrWhiteSpace(Store.SourceLang) &&
                    SourceLanguageOptions.Any(l => string.Equals(l.Code, Store.SourceLang, StringComparison.OrdinalIgnoreCase)))
                {
                    QuickSourceLangCode = Store.SourceLang;
                }

                if (!string.IsNullOrWhiteSpace(Store.TargetLang) &&
                    TargetLanguageOptions.Any(l => string.Equals(l.Code, Store.TargetLang, StringComparison.OrdinalIgnoreCase)))
                {
                    QuickTargetLangCode = Store.TargetLang;
                }

                _quickLangsSyncedFromStore = true;
            }
            AutoStartChrome = Store.AutoStartChrome;
            ChromeDaemonMode = Store.ChromeDaemonMode;
            AutoLoadLocalModel = Store.AutoLoadLocalModel;

            ChromePathDisplay = string.IsNullOrWhiteSpace(Store.ChromePath)
                ? Loc.Instance["lbl_chrome_path_auto"]
                : Loc.Instance.Format("lbl_chrome_path", ("path", Store.ChromePath));

            ModelsDirectoryDisplay = string.IsNullOrWhiteSpace(Store.LocalModelsDir) ? "models" : Store.LocalModelsDir;
            RefreshEngineDescription();
            RefreshVramStatus();
            RefreshCatalogInstalledStates();
            UpdateQuickCharCount();
            QuickEngineDisplay = Loc.Instance.Format("quick_trans_engine_info", ("engine", AppStateStore.FormatEngineName(Store.ActiveEngine)));
            if (string.IsNullOrWhiteSpace(QuickStatusText))
            {
                QuickStatusText = Loc.Instance["quick_trans_ready"];
            }
        }
        finally
        {
            _isSyncing = false;
        }
    }

    private void RebuildEngineOptions()
    {
        EngineOptions.Clear();
        EngineOptions.Add(new("google_web_rpc", Loc.Instance["engine_google_web_rpc"]));
        EngineOptions.Add(new("google_api", Loc.Instance["engine_google_api"]));
        EngineOptions.Add(new("ts_google", Loc.Instance["engine_ts_google"]));
        EngineOptions.Add(new("ts_bing", Loc.Instance["engine_ts_bing"]));
        EngineOptions.Add(new("ts_yandex", Loc.Instance["engine_ts_yandex"]));
        EngineOptions.Add(new("google", Loc.Instance["engine_google_chrome"]));
        EngineOptions.Add(new("yandex_chrome", Loc.Instance["engine_yandex_chrome"]));

        foreach (ScannedModelDto m in Store.ScannedModels)
        {
            string title = Store.SupportedModels.TryGetValue(m.Filename, out SupportedModelDto? meta) ? meta.Title : m.Filename;
            EngineOptions.Add(new($"local_{m.Filename}", $"{title} (Vulkan / Offline)"));
        }
    }

    private void RebuildLocalModelChoices()
    {
        LocalModelChoices.Clear();
        if (Store.ScannedModels.Count == 0)
        {
            LocalModelChoices.Add(new(string.Empty, Loc.Instance["lbl_models_not_found"]));
            SelectedLocalModelFilename = string.Empty;
        }
        else
        {
            foreach (ScannedModelDto m in Store.ScannedModels)
            {
                string title = Store.SupportedModels.TryGetValue(m.Filename, out SupportedModelDto? meta) ? meta.Title : m.Filename;
                LocalModelChoices.Add(new(m.Filename, $"{title} ({m.SizeStr})"));
            }

            string target = Store.LocalActiveModel;
            SelectOption? match = LocalModelChoices.FirstOrDefault(o =>
                string.Equals(o.Code, target, StringComparison.OrdinalIgnoreCase));
            SelectedLocalModelFilename = (match ?? LocalModelChoices[0]).Code;
        }

        OnPropertyChanged(nameof(HasScannedModels));
    }

    private void RebuildCatalogCards()
    {
        CatalogModels.Clear();
        foreach (SupportedModelDto meta in Store.SupportedModels.Values)
        {
            CatalogModels.Add(new LocalModelCardItem(meta, DownloadOrCancelCatalogModelCommand, DeleteCatalogModelCommand));
        }

        RefreshCatalogInstalledStates();
    }

    private void RefreshCatalogInstalledStates()
    {
        var installedSet = new HashSet<string>(
            Store.ScannedModels.Select(m => m.Filename),
            StringComparer.OrdinalIgnoreCase);

        foreach (LocalModelCardItem card in CatalogModels)
        {
            card.IsInstalled = installedSet.Contains(card.Filename);
            card.RefreshLocalization();
        }
    }

    private string ResolveEffectiveEngineSelection(string engineCode)
    {
        if (EngineOptions.Any(o => string.Equals(o.Code, engineCode, StringComparison.OrdinalIgnoreCase)))
        {
            return engineCode;
        }

        if (engineCode is "fast_google" or "translate_a")
        {
            return "google_api";
        }

        if (engineCode == "local_llm" || engineCode.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
        {
            string preferred = $"local_{Store.LocalActiveModel}";
            if (EngineOptions.Any(o => string.Equals(o.Code, preferred, StringComparison.OrdinalIgnoreCase)))
            {
                return preferred;
            }

            SelectOption? firstLocal = EngineOptions.FirstOrDefault(o => o.Code.StartsWith("local_", StringComparison.OrdinalIgnoreCase));
            if (firstLocal is not null)
            {
                return firstLocal.Code;
            }
        }

        return "google_api";
    }

    private void RefreshEngineDescription()
    {
        string code = Store.ActiveEngine;
        EngineDescription = code switch
        {
            "google_web_rpc" => Loc.Instance["engine_desc_google_web_rpc"],
            "google_api" or "fast_google" or "translate_a" => Loc.Instance["engine_desc_google_api"],
            "ts_google" or "translators" => Loc.Instance["engine_desc_ts_google"],
            "ts_bing" => Loc.Instance["engine_desc_ts_bing"],
            "ts_yandex" => Loc.Instance["engine_desc_ts_yandex"],
            "google" or "google2" => Loc.Instance["engine_desc_google_chrome"],
            "yandex_chrome" => Loc.Instance["engine_desc_yandex_chrome"],
            _ when code == "local_llm" || code.StartsWith("local_", StringComparison.OrdinalIgnoreCase) =>
                $"{Loc.Instance["engine_desc_local_llm"]} [{Store.LocalActiveModel}]",
            _ => Loc.Instance["engine_desc_google_api"],
        };

        IsDualPipelineVisible = Store.LunahookDualTranslateEnabled;
        if (IsDualPipelineVisible)
        {
            string s1 = AppStateStore.FormatEngineName(Store.LunahookStage1Engine);
            string s2 = AppStateStore.FormatEngineName(Store.LunahookStage2Engine);
            DualPipelineSummary = Loc.Instance.Format("lbl_dual_pipeline_active", ("s1", s1), ("s2", s2));
        }
        else
        {
            DualPipelineSummary = string.Empty;
        }
    }

    private void RefreshVramStatus()
    {
        string vs = (Store.VramStatus ?? "unloaded").Trim().ToLowerInvariant();
        if (vs == "loaded" && !string.IsNullOrWhiteSpace(Store.LoadedModelName))
        {
            VramStatusDisplay = Loc.Instance.Format("vram_status_loaded", ("model", Store.LoadedModelName));
            VramStatusTone = "green";
            IsVramLoaded = true;
            IsLocalVramLoading = false;
            LocalVramButtonText = Loc.Instance["dash_btn_unload_model"];
        }
        else if (vs == "loading")
        {
            VramStatusDisplay = Loc.Instance["vram_status_loading"];
            VramStatusTone = "accent";
            IsVramLoaded = false;
            IsLocalVramLoading = true;
            LocalVramButtonText = Loc.Instance["dash_status_loading"];
        }
        else if (vs == "error")
        {
            VramStatusDisplay = Loc.Instance["vram_status_error"];
            VramStatusTone = "red";
            IsVramLoaded = false;
            IsLocalVramLoading = false;
            LocalVramButtonText = Loc.Instance["dash_btn_load_model"];
        }
        else
        {
            VramStatusDisplay = Loc.Instance["vram_status_unloaded"];
            VramStatusTone = "muted";
            IsVramLoaded = false;
            IsLocalVramLoading = false;
            LocalVramButtonText = Loc.Instance["dash_btn_load_model"];
        }
    }

    private void OnEngineChangedByUser(string engineCode)
    {
        var patch = new Dictionary<string, object?> { ["translation_engine"] = engineCode };
        if (engineCode.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
        {
            patch["local_active_model"] = engineCode["local_".Length..];
        }

        Store.ApplyLocalConfigPatch(patch);
        _overlayManager?.ShowToast(
            Loc.Instance.Format("lbl_engine_switched", ("engine", AppStateStore.FormatEngineName(engineCode))),
            Store.NotificationOverlayDelay);
    }

    private void OnLocalModelChangedByUser(string filename)
    {
        var patch = new Dictionary<string, object?> { ["local_active_model"] = filename };
        if (Store.ActiveEngine == "local_llm" || Store.ActiveEngine.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
        {
            patch["translation_engine"] = $"local_{filename}";
        }

        Store.ApplyLocalConfigPatch(patch);
    }

    private async Task SelectChromeExeAsync()
    {
        var dlg = new OpenFileDialog
        {
            Title = Loc.Instance["btn_select_chrome"],
            Filter = "Chrome Executable (*.exe)|*.exe",
            CheckFileExists = true
        };
        if (dlg.ShowDialog() != true || string.IsNullOrWhiteSpace(dlg.FileName))
        {
            return;
        }

        if (_host is not null && _host.IsRunning)
        {
            try
            {
                await _host.SendRequestAsync("translation.set_chrome_path", new { path = dlg.FileName, restart = true });
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["chrome_path"] = dlg.FileName }, sendToBackend: false);
            }
            catch
            {
                // Ignore transient IPC error while updating chrome path.
            }
        }
        else
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["chrome_path"] = dlg.FileName }, sendToBackend: false);
        }
    }

    private async Task ClearChromeCacheAsync()
    {
        if (_host is null || !_host.IsRunning || IsClearingChromeCache)
        {
            return;
        }

        IsClearingChromeCache = true;
        try
        {
            JsonElement d = await _host.SendRequestAsync("translation.clear_chrome_cache", new { stop_running = true }, timeoutMs: 15000);
            int removed = 0;
            if (d.ValueKind == JsonValueKind.Object && d.TryGetProperty("removed", out JsonElement rem))
            {
                removed = rem.GetInt32();
            }

            _overlayManager?.ShowToast(Loc.Instance.Format("msg_chrome_cache_cleared", ("count", removed)), Store.NotificationOverlayDelay);
        }
        catch
        {
            // Ignore transient cache clear failure.
        }
        finally
        {
            IsClearingChromeCache = false;
        }
    }

    private void SwapMainLanguages()
    {
        if (string.Equals(SelectedSourceLangCode, "auto", StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        string oldSrc = SelectedSourceLangCode;
        string oldTgt = SelectedTargetLangCode;
        if (SourceLanguageOptions.Any(l => l.Code == oldTgt) && TargetLanguageOptions.Any(l => l.Code == oldSrc))
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
            {
                ["source_lang"] = oldTgt,
                ["target_lang"] = oldSrc
            });
        }
    }

    private async Task BrowseModelsFolderAsync()
    {
        var dlg = new OpenFolderDialog
        {
            Title = Loc.Instance["tt_browse_models_folder"],
            InitialDirectory = Directory.Exists(Store.LocalModelsDir) ? Store.LocalModelsDir : Environment.CurrentDirectory
        };
        if (dlg.ShowDialog() != true || string.IsNullOrWhiteSpace(dlg.FolderName))
        {
            return;
        }

        Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["local_models_dir"] = dlg.FolderName });
        await ScanModelsAsync(dlg.FolderName);
    }

    public Task ScanModelsAsync() => ScanModelsAsync(null);

    private async Task ScanModelsAsync(string? overrideDir)
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement data = await _host.SendRequestAsync("models.scan", new
            {
                directory = string.IsNullOrWhiteSpace(overrideDir) ? Store.LocalModelsDir : overrideDir
            }, timeoutMs: 10000);

            if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("models", out JsonElement modelsElem))
            {
                List<ScannedModelDto>? list = modelsElem.Deserialize<List<ScannedModelDto>>(IpcJson.Options);
                Store.ApplyScannedModels(list ?? []);
            }
        }
        catch
        {
            // Ignore transient model scan error.
        }
    }

    private async Task ToggleActiveModelVramAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        await _host.SendRequestAsync("vram.toggle_local_llm", new { model_name = Store.LocalActiveModel });
    }

    private async Task PurgeLocalVramAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("vram.unload_local_llm");
        }

        _overlayManager?.ShowToast(Loc.Instance["msg_vram_purged"], Store.NotificationOverlayDelay);
    }

    private Task DeleteActiveModelAsync()
    {
        if (string.IsNullOrWhiteSpace(SelectedLocalModelFilename))
        {
            return Task.CompletedTask;
        }

        ScannedModelDto? match = Store.ScannedModels.FirstOrDefault(m =>
            string.Equals(m.Filename, SelectedLocalModelFilename, StringComparison.OrdinalIgnoreCase));
        if (match is null)
        {
            return Task.CompletedTask;
        }

        return ConfirmAndDeleteModelAsync(match.Filename, match.Path, match.SizeStr);
    }

    private Task DeleteCatalogModelAsync(LocalModelCardItem? item)
    {
        if (item is null)
        {
            return Task.CompletedTask;
        }

        ScannedModelDto? scanned = Store.ScannedModels.FirstOrDefault(m =>
            string.Equals(m.Filename, item.Filename, StringComparison.OrdinalIgnoreCase));
        string path = scanned?.Path ?? Path.Combine(string.IsNullOrWhiteSpace(Store.LocalModelsDir) ? "models" : Store.LocalModelsDir, item.Filename);
        string sizeStr = scanned?.SizeStr ?? item.SizeBadge;
        return ConfirmAndDeleteModelAsync(item.Filename, path, sizeStr);
    }

    private async Task ConfirmAndDeleteModelAsync(string filename, string filepath, string filesizeStr)
    {
        var dlg = new ModelDeleteConfirmDialog(filename, filepath, filesizeStr);
        if (Application.Current?.MainWindow is { IsVisible: true } owner)
        {
            dlg.Owner = owner;
        }

        if (dlg.ShowDialog() != true)
        {
            return;
        }

        if (_host is not null && _host.IsRunning)
        {
            try
            {
                JsonElement d = await _host.SendRequestAsync("models.delete", new { filename, directory = Store.LocalModelsDir });
                if (d.ValueKind == JsonValueKind.Object && d.TryGetProperty("deleted", out JsonElement delProp) && delProp.GetBoolean())
                {
                    await ScanModelsAsync();
                    _overlayManager?.ShowToast($"{filename} ✓", 2.0);
                }
            }
            catch
            {
                // Ignore transient model delete error.
            }
        }
    }

    private async Task DownloadOrCancelCatalogModelAsync(LocalModelCardItem? item)
    {
        if (item is null || _host is null || !_host.IsRunning)
        {
            return;
        }

        if (item.IsDownloading)
        {
            await _host.SendRequestAsync("models.download_cancel", new { model_key = item.Key });
            item.IsDownloading = false;
            return;
        }

        item.IsDownloading = true;
        item.DownloadPercent = 0;
        item.StatusText = Loc.Instance["lbl_connecting"];

        try
        {
            await _host.SendRequestAsync("models.download_start", new
            {
                model_key = item.Key,
                destination_dir = Store.LocalModelsDir
            });
        }
        catch (Exception ex)
        {
            item.IsDownloading = false;
            item.StatusText = ex.Message;
        }
    }

    private async Task DownloadOrCancelCustomUrlAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        if (IsCustomDownloading && _activeCustomDownloadKey is not null)
        {
            await _host.SendRequestAsync("models.download_cancel", new { model_key = _activeCustomDownloadKey });
            IsCustomDownloading = false;
            return;
        }

        if (!TryValidateCustomGgufUrl(CustomDownloadUrl, out string filename))
        {
            CustomDownloadStatus = Loc.Instance["lbl_err_invalid_gguf_url"];
            return;
        }

        _activeCustomDownloadKey = filename;
        IsCustomDownloading = true;
        CustomDownloadPercent = 0;
        CustomDownloadStatus = Loc.Instance["lbl_connecting"];

        try
        {
            await _host.SendRequestAsync("models.download_start", new
            {
                model_key = filename,
                destination_dir = Store.LocalModelsDir,
                custom_url = CustomDownloadUrl.Trim(),
                custom_filename = filename
            });
        }
        catch (Exception ex)
        {
            IsCustomDownloading = false;
            CustomDownloadStatus = ex.Message;
        }
    }

    public async Task RunQuickTranslateAsync()
    {
        _quickDebounceTimer.Stop();
        string text = (QuickSourceText ?? string.Empty).Trim();
        if (text.Length == 0)
        {
            QuickTargetText = string.Empty;
            QuickElapsedText = string.Empty;
            QuickStatusText = Loc.Instance["quick_trans_ready"];
            return;
        }

        long seq = ++_quickTranslateSeq;
        QuickStatusText = Loc.Instance["quick_trans_translating"];

        if (_host is null || !_host.IsRunning)
        {
            if (seq == _quickTranslateSeq)
            {
                QuickStatusText = Loc.Instance["quick_trans_ready"];
            }

            return;
        }

        try
        {
            JsonElement data = await _host.SendRequestAsync("translation.quick_translate", new
            {
                text,
                src_lang = QuickSourceLangCode,
                tgt_lang = QuickTargetLangCode,
                engine = Store.ActiveEngine
            }, timeoutMs: 30000);

            if (seq != _quickTranslateSeq)
            {
                return;
            }

            QuickTranslateResponse? dto = data.ValueKind == JsonValueKind.Object
                ? data.Deserialize<QuickTranslateResponse>(IpcJson.Options)
                : null;
            QuickTargetText = dto?.Translated ?? string.Empty;
            QuickElapsedText = dto is not null
                ? Loc.Instance.Format("lbl_quick_elapsed", ("sec", dto.ElapsedS.ToString("0.00")))
                : string.Empty;
            QuickStatusText = $"✓ {Loc.Instance["quick_trans_ready"]}";
        }
        catch (Exception ex)
        {
            if (seq == _quickTranslateSeq)
            {
                QuickTargetText = $"[{Loc.Instance["lbl_error_status"]}: {ex.Message}]";
                QuickStatusText = Loc.Instance["lbl_error_status"];
            }
        }
    }

    public void SwapQuickLanguages()
    {
        _userChangedQuickLangs = true;
        bool prevSync = _isSyncing;
        _isSyncing = true;
        try
        {
            if (!string.Equals(QuickSourceLangCode, "auto", StringComparison.OrdinalIgnoreCase))
            {
                string oldSrc = QuickSourceLangCode;
                string oldTgt = QuickTargetLangCode;
                if (TargetLanguageOptions.Any(l => l.Code == oldSrc))
                {
                    QuickTargetLangCode = oldSrc;
                }

                if (SourceLanguageOptions.Any(l => l.Code == oldTgt))
                {
                    QuickSourceLangCode = oldTgt;
                }
            }

            string prevSrcText = QuickSourceText;
            string prevTgtText = QuickTargetText;
            QuickSourceText = prevTgtText;
            QuickTargetText = prevSrcText;
        }
        finally
        {
            _isSyncing = prevSync;
        }

        if (!string.IsNullOrWhiteSpace(QuickSourceText))
        {
            _ = RunQuickTranslateAsync();
        }
    }

    private void ClearQuickTranslate()
    {
        _quickDebounceTimer.Stop();
        _quickTranslateSeq++;
        QuickSourceText = string.Empty;
        QuickTargetText = string.Empty;
        QuickElapsedText = string.Empty;
        QuickStatusText = Loc.Instance["quick_trans_ready"];
    }

    private void CopyQuickTranslate()
    {
        if (string.IsNullOrEmpty(QuickTargetText))
        {
            return;
        }

        Clipboard.SetText(QuickTargetText);
        QuickStatusText = Loc.Instance["quick_trans_copied"];
        _copiedResetTimer.Stop();
        _copiedResetTimer.Start();
    }

    private void UpdateQuickCharCount()
    {
        QuickCharCountText = Loc.Instance.Format("quick_trans_char_count", ("count", QuickSourceText?.Length ?? 0));
    }

    private void OnModelDownloadProgress(object? sender, ModelDownloadProgressPayload e)
    {
        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c => string.Equals(c.Key, e.ModelKey, StringComparison.Ordinal));
        if (card is not null)
        {
            card.DownloadPercent = e.Percent;
            card.StatusText = string.IsNullOrWhiteSpace(e.Speed) ? e.Size : $"{e.Size} ({e.Speed})";
            return;
        }

        if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.Ordinal))
        {
            CustomDownloadPercent = e.Percent;
            CustomDownloadStatus = string.IsNullOrWhiteSpace(e.Speed) ? e.Size : $"{e.Size} ({e.Speed})";
        }
    }

    private void OnModelDownloadStatus(object? sender, ModelDownloadStatusPayload e)
    {
        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c => string.Equals(c.Key, e.ModelKey, StringComparison.Ordinal));
        if (card is not null)
        {
            card.StatusText = e.Status;
            return;
        }

        if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.Ordinal))
        {
            CustomDownloadStatus = e.Status;
        }
    }

    private void OnModelDownloadFinished(object? sender, ModelDownloadFinishedPayload e)
    {
        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c => string.Equals(c.Key, e.ModelKey, StringComparison.Ordinal));
        if (card is not null)
        {
            card.IsDownloading = false;
            card.StatusText = e.Success
                ? Loc.Instance["lbl_completed_check"]
                : Loc.Instance.Format("lbl_error_with_msg", ("msg", e.Message));
        }
        else if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.Ordinal))
        {
            IsCustomDownloading = false;
            CustomDownloadStatus = e.Success
                ? Loc.Instance["lbl_completed_check"]
                : Loc.Instance.Format("lbl_error_with_msg", ("msg", e.Message));
            if (e.Success)
            {
                CustomDownloadUrl = string.Empty;
            }
        }

        if (e.Success)
        {
            _ = ScanModelsAsync();
        }
    }

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        DispatchUi(() =>
        {
            if (e.PropertyName == nameof(AppStateStore.IsBackendReady) && Store.IsBackendReady && !_hasScannedOnReady)
            {
                _hasScannedOnReady = true;
                RebuildCatalogCards();
                _ = ScanModelsAsync();
            }

            if (e.PropertyName is nameof(AppStateStore.ActiveEngine) or nameof(AppStateStore.VramStatus) or nameof(AppStateStore.LoadedModelName) or nameof(AppStateStore.LocalActiveModel))
            {
                SyncFromStore();
            }
        });
    }

    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(SyncFromStore);
    private void OnScannedModelsChanged(object? sender, NotifyCollectionChangedEventArgs e) => DispatchUi(SyncFromStore);
    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(SyncFromStore);

    private static void DispatchUi(Action action)
    {
        Dispatcher? dispatcher = Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
            return;
        }

        action();
    }

    public void Dispose()
    {
        _quickDebounceTimer.Stop();
        _copiedResetTimer.Stop();
        Store.PropertyChanged -= OnStorePropertyChanged;
        Store.ConfigSynced -= OnStoreConfigSynced;
        Store.ModelDownloadProgress -= OnModelDownloadProgress;
        Store.ModelDownloadStatus -= OnModelDownloadStatus;
        Store.ModelDownloadFinished -= OnModelDownloadFinished;
        ((INotifyCollectionChanged)Store.ScannedModels).CollectionChanged -= OnScannedModelsChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
