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
/// Row ViewModel for a built-in, custom URL, or discovered local GGUF model card.
/// </summary>
public sealed class LocalModelCardItem : ObservableObject
{
    private bool _isInstalled;
    private bool _isDownloading;
    private double _downloadPercent;
    private string _statusText = string.Empty;
    private string _description = string.Empty;
    private string _actionButtonText = string.Empty;
    private string _sizeBadge = string.Empty;
    private string _vramBadge = string.Empty;

    public LocalModelCardItem(
        SupportedModelDto metadata,
        AsyncRelayCommand<LocalModelCardItem> downloadOrCancelCommand,
        AsyncRelayCommand<LocalModelCardItem> deleteCommand,
        AsyncRelayCommand<LocalModelCardItem>? removeFromListCommand = null,
        bool isCustom = false,
        bool hasDownloadUrl = true,
        bool canRemoveFromList = false)
    {
        Metadata = metadata;
        DownloadOrCancelCommand = downloadOrCancelCommand;
        DeleteCommand = deleteCommand;
        RemoveFromListCommand = removeFromListCommand;
        IsCustom = isCustom;
        HasDownloadUrl = hasDownloadUrl;
        CanRemoveFromList = canRemoveFromList;
        _sizeBadge = metadata.SizeStr ?? string.Empty;
        _vramBadge = string.IsNullOrWhiteSpace(metadata.VramReq) ? string.Empty : $"VRAM: {metadata.VramReq}";
        RefreshLocalization();
    }

    public SupportedModelDto Metadata { get; }
    public AsyncRelayCommand<LocalModelCardItem> DownloadOrCancelCommand { get; }
    public AsyncRelayCommand<LocalModelCardItem> DeleteCommand { get; }
    public AsyncRelayCommand<LocalModelCardItem>? RemoveFromListCommand { get; }
    public bool IsCustom { get; }
    public bool HasDownloadUrl { get; }
    public bool CanRemoveFromList { get; }

    public string Title => Metadata.Title;
    public string SizeBadge
    {
        get => _sizeBadge;
        private set
        {
            if (SetProperty(ref _sizeBadge, value))
            {
                OnPropertyChanged(nameof(HasSizeBadge));
            }
        }
    }

    public string VramBadge
    {
        get => _vramBadge;
        private set
        {
            if (SetProperty(ref _vramBadge, value))
            {
                OnPropertyChanged(nameof(HasVramBadge));
            }
        }
    }

    public bool HasSizeBadge => !string.IsNullOrWhiteSpace(_sizeBadge);
    public bool HasVramBadge => !string.IsNullOrWhiteSpace(_vramBadge);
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
                OnPropertyChanged(nameof(ShowActionButton));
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
                OnPropertyChanged(nameof(ShowActionButton));
            }
        }
    }

    public bool CanDownload => (!IsInstalled && HasDownloadUrl) || IsDownloading;
    public bool ShowActionButton => IsInstalled || HasDownloadUrl || IsDownloading;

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

    public void UpdateSizeInfo(string? sizeStr, string? vramReq)
    {
        if (!string.IsNullOrWhiteSpace(sizeStr))
        {
            SizeBadge = sizeStr;
        }

        if (!string.IsNullOrWhiteSpace(vramReq))
        {
            VramBadge = vramReq.StartsWith("VRAM:", StringComparison.OrdinalIgnoreCase)
                ? vramReq
                : $"VRAM: {vramReq}";
        }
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
            ActionButtonText = Loc.Instance.Format("btn_downloaded_model", ("size", SizeBadge));
        }
        else if (string.IsNullOrWhiteSpace(SizeBadge))
        {
            ActionButtonText = Loc.Instance["btn_download_model_no_size"];
        }
        else
        {
            ActionButtonText = Loc.Instance.Format("btn_download_model", ("size", SizeBadge));
        }
    }
}

/// <summary>
/// Row ViewModel for an installed QuickMT CTranslate2 language-pair model.
/// </summary>
public sealed class QuickMtInstalledItem : ObservableObject
{
    private bool _isActiveEngine;

    public QuickMtInstalledItem(
        QuickMtInstalledModelDto model,
        RelayCommand<QuickMtInstalledItem> useCommand,
        AsyncRelayCommand<QuickMtInstalledItem> deleteCommand)
    {
        Model = model;
        UseCommand = useCommand;
        DeleteCommand = deleteCommand;
    }

    public QuickMtInstalledModelDto Model { get; }
    public RelayCommand<QuickMtInstalledItem> UseCommand { get; }
    public AsyncRelayCommand<QuickMtInstalledItem> DeleteCommand { get; }

    public string PairId => Model.PairId;
    public string Title => Model.Title;
    public string RepoId => Model.RepoId;
    public string SizeStr => Model.SizeStr;

    public bool IsActiveEngine
    {
        get => _isActiveEngine;
        set
        {
            if (SetProperty(ref _isActiveEngine, value))
            {
                OnPropertyChanged(nameof(UseButtonText));
                OnPropertyChanged(nameof(CanUse));
            }
        }
    }

    public bool CanUse => !IsActiveEngine;
    public string UseButtonText => Loc.Instance[IsActiveEngine ? "lbl_quickmt_active" : "btn_quickmt_use"];

    public void RefreshLocalization()
    {
        OnPropertyChanged(nameof(UseButtonText));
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
    private readonly DispatcherTimer _folderWatchDebounceTimer;
    private FileSystemWatcher? _modelsWatcher;
    private string _watchedModelsDir = string.Empty;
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

    private bool _isQuickMtSyncing;
    private bool _isQuickMtPanelOpen;
    private string _quickMtSourceLangCode = "en";
    private string _quickMtTargetLangCode = "tr";
    private readonly Dictionary<string, (double Percent, string Status)> _quickMtActiveDownloads =
        new(StringComparer.OrdinalIgnoreCase);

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

        _folderWatchDebounceTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(650) };
        _folderWatchDebounceTimer.Tick += (_, _) =>
        {
            _folderWatchDebounceTimer.Stop();
            _ = ScanModelsAsync();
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
        RemoveCustomCatalogModelCommand = new AsyncRelayCommand<LocalModelCardItem>(RemoveCustomCatalogModelAsync);
        DownloadOrCancelCustomUrlCommand = new AsyncRelayCommand(DownloadOrCancelCustomUrlAsync);

        ToggleQuickMtPanelCommand = new RelayCommand(ToggleQuickMtPanel);
        SwapQuickMtLanguagesCommand = new RelayCommand(SwapQuickMtLanguages);
        DownloadOrCancelQuickMtCommand = new AsyncRelayCommand(DownloadOrCancelQuickMtAsync);
        DeleteSelectedQuickMtCommand = new AsyncRelayCommand(DeleteSelectedQuickMtAsync);
        DeleteQuickMtItemCommand = new AsyncRelayCommand<QuickMtInstalledItem>(DeleteQuickMtItemAsync);
        UseQuickMtItemCommand = new RelayCommand<QuickMtInstalledItem>(UseQuickMtItem);
        ScanQuickMtModelsCommand = new AsyncRelayCommand(ScanQuickMtModelsAsync);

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
        Store.QuickMtDownloadProgress += OnQuickMtDownloadProgress;
        Store.QuickMtDownloadStatus += OnQuickMtDownloadStatus;
        Store.QuickMtDownloadFinished += OnQuickMtDownloadFinished;
        ((INotifyCollectionChanged)Store.ScannedModels).CollectionChanged += OnScannedModelsChanged;
        ((INotifyCollectionChanged)Store.QuickMtInstalledModels).CollectionChanged += OnQuickMtInstalledChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RebuildQuickMtOptions();
        RebuildQuickMtInstalledItems();
        RebuildCatalogCards();
        SyncFromStore();

        if (Store.IsBackendReady && _host is { IsRunning: true })
        {
            _hasScannedOnReady = true;
            _ = ScanModelsAsync();
            _ = ScanQuickMtModelsAsync();
        }
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public IReadOnlyList<SelectOption> SourceLanguageOptions { get; }
    public IReadOnlyList<SelectOption> TargetLanguageOptions { get; }
    public ObservableCollection<SelectOption> EngineOptions { get; } = [];
    public ObservableCollection<SelectOption> LocalModelChoices { get; } = [];
    public ObservableCollection<LocalModelCardItem> CatalogModels { get; } = [];
    public ObservableCollection<SelectOption> QuickMtSourceOptions { get; } = [];
    public ObservableCollection<SelectOption> QuickMtTargetOptions { get; } = [];
    public ObservableCollection<QuickMtInstalledItem> QuickMtInstalledItems { get; } = [];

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
    public AsyncRelayCommand<LocalModelCardItem> RemoveCustomCatalogModelCommand { get; }
    public AsyncRelayCommand DownloadOrCancelCustomUrlCommand { get; }

    public RelayCommand ToggleQuickMtPanelCommand { get; }
    public RelayCommand SwapQuickMtLanguagesCommand { get; }
    public AsyncRelayCommand DownloadOrCancelQuickMtCommand { get; }
    public AsyncRelayCommand DeleteSelectedQuickMtCommand { get; }
    public AsyncRelayCommand<QuickMtInstalledItem> DeleteQuickMtItemCommand { get; }
    public RelayCommand<QuickMtInstalledItem> UseQuickMtItemCommand { get; }
    public AsyncRelayCommand ScanQuickMtModelsCommand { get; }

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

    public bool IsQuickMtPanelOpen
    {
        get => _isQuickMtPanelOpen;
        set
        {
            if (SetProperty(ref _isQuickMtPanelOpen, value))
            {
                OnPropertyChanged(nameof(QuickMtToggleButtonText));
                if (value && _host is { IsRunning: true })
                {
                    _ = ScanQuickMtModelsAsync();
                }
            }
        }
    }

    public string QuickMtToggleButtonText =>
        Loc.Instance[IsQuickMtPanelOpen ? "btn_quickmt_close_panel" : "btn_quickmt_open_panel"];

    public string QuickMtSourceLangCode
    {
        get => _quickMtSourceLangCode;
        set
        {
            string norm = (value ?? string.Empty).Trim().ToLowerInvariant();
            if (SetProperty(ref _quickMtSourceLangCode, norm) && !_isQuickMtSyncing)
            {
                RebuildQuickMtTargetOptions();
                NotifyQuickMtSelectionState();
            }
        }
    }

    public string QuickMtTargetLangCode
    {
        get => _quickMtTargetLangCode;
        set
        {
            string norm = (value ?? string.Empty).Trim().ToLowerInvariant();
            if (SetProperty(ref _quickMtTargetLangCode, norm) && !_isQuickMtSyncing)
            {
                NotifyQuickMtSelectionState();
            }
        }
    }

    public string SelectedQuickMtPairId =>
        !string.IsNullOrWhiteSpace(_quickMtSourceLangCode) && !string.IsNullOrWhiteSpace(_quickMtTargetLangCode)
            ? $"{_quickMtSourceLangCode}-{_quickMtTargetLangCode}"
            : string.Empty;

    public QuickMtCatalogPairDto? SelectedQuickMtPair =>
        Store.QuickMtCatalog.Pairs.FirstOrDefault(p =>
            string.Equals(p.PairId, SelectedQuickMtPairId, StringComparison.OrdinalIgnoreCase));

    public string SelectedQuickMtRepoId => SelectedQuickMtPair?.RepoId ?? string.Empty;
    public string SelectedQuickMtSizeBadge
    {
        get
        {
            QuickMtInstalledModelDto? inst = Store.QuickMtInstalledModels.FirstOrDefault(m =>
                string.Equals(m.PairId, SelectedQuickMtPairId, StringComparison.OrdinalIgnoreCase));
            return inst is not null && !string.IsNullOrWhiteSpace(inst.SizeStr)
                ? inst.SizeStr
                : (SelectedQuickMtPair?.ApproxSizeStr ?? "~385 MB");
        }
    }

    public bool IsSelectedQuickMtInstalled =>
        Store.QuickMtInstalledModels.Any(m =>
            string.Equals(m.PairId, SelectedQuickMtPairId, StringComparison.OrdinalIgnoreCase));

    public bool IsSelectedQuickMtDownloading =>
        _quickMtActiveDownloads.ContainsKey(SelectedQuickMtPairId);

    public bool CanDownloadSelectedQuickMt =>
        SelectedQuickMtPair is not null && (!IsSelectedQuickMtInstalled || IsSelectedQuickMtDownloading);

    public double SelectedQuickMtDownloadPercent =>
        _quickMtActiveDownloads.TryGetValue(SelectedQuickMtPairId, out var st) ? st.Percent : 0;

    public string SelectedQuickMtDownloadStatus =>
        _quickMtActiveDownloads.TryGetValue(SelectedQuickMtPairId, out var st) ? st.Status : string.Empty;

    public string QuickMtActionButtonText
    {
        get
        {
            if (IsSelectedQuickMtDownloading)
            {
                return Loc.Instance["btn_cancel_download"];
            }

            if (IsSelectedQuickMtInstalled)
            {
                return Loc.Instance.Format("btn_downloaded_model", ("size", SelectedQuickMtSizeBadge));
            }

            return Loc.Instance.Format("btn_download_model", ("size", SelectedQuickMtSizeBadge));
        }
    }

    public bool HasQuickMtInstalledModels => QuickMtInstalledItems.Count > 0;
    public string QuickMtInstalledCountBadge =>
        Loc.Instance.Format("lbl_quickmt_count_badge", ("count", QuickMtInstalledItems.Count));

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
            ConfigureModelsWatcher(Store.LocalModelsDir);
            RefreshEngineDescription();
            RefreshVramStatus();
            RebuildQuickMtOptions();
            RebuildQuickMtInstalledItems();
            RebuildCatalogCards();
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

        foreach (QuickMtInstalledModelDto qm in Store.QuickMtInstalledModels)
        {
            EngineOptions.Add(new($"quickmt_{qm.PairId}", $"QuickMT: {qm.Title} (CPU / 0 VRAM)"));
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

    private static string DeriveModelTitle(string filename)
    {
        string clean = Path.GetFileName(filename ?? string.Empty);
        if (clean.EndsWith(".gguf", StringComparison.OrdinalIgnoreCase))
        {
            clean = clean[..^5];
        }

        return clean.Replace('_', ' ').Trim();
    }

    private void RebuildCatalogCards()
    {
        // Preserve in-flight download state across dynamic list refreshes.
        var activeStates = CatalogModels
            .Where(c => c.IsDownloading)
            .ToDictionary(
                c => c.Filename,
                c => (c.IsDownloading, c.DownloadPercent, c.StatusText),
                StringComparer.OrdinalIgnoreCase);

        var installedByName = new Dictionary<string, ScannedModelDto>(StringComparer.OrdinalIgnoreCase);
        foreach (ScannedModelDto sm in Store.ScannedModels)
        {
            if (!string.IsNullOrWhiteSpace(sm.Filename) && !installedByName.ContainsKey(sm.Filename))
            {
                installedByName[sm.Filename] = sm;
            }
        }

        var seenFilenames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        CatalogModels.Clear();

        void AddCard(LocalModelCardItem card)
        {
            if (!seenFilenames.Add(card.Filename))
            {
                return;
            }

            if (installedByName.TryGetValue(card.Filename, out ScannedModelDto? scanned))
            {
                card.UpdateSizeInfo(scanned.SizeStr, scanned.VramReq);
                card.IsInstalled = true;
            }

            if (activeStates.TryGetValue(card.Filename, out var dlState))
            {
                card.IsDownloading = dlState.IsDownloading;
                card.DownloadPercent = dlState.DownloadPercent;
                card.StatusText = dlState.StatusText;
            }

            card.RefreshLocalization();
            CatalogModels.Add(card);
        }

        // 1. Built-in Hugging Face catalog models.
        foreach (SupportedModelDto meta in Store.SupportedModels.Values)
        {
            AddCard(new LocalModelCardItem(
                meta,
                DownloadOrCancelCatalogModelCommand,
                DeleteCatalogModelCommand,
                RemoveCustomCatalogModelCommand,
                isCustom: false,
                hasDownloadUrl: !string.IsNullOrWhiteSpace(meta.Url),
                canRemoveFromList: false));
        }

        // 2. Persisted custom models (remember URL even after deletion from disk).
        foreach (CustomLocalModelDto cm in Store.CustomLocalModels)
        {
            if (string.IsNullOrWhiteSpace(cm.Filename) || seenFilenames.Contains(cm.Filename))
            {
                continue;
            }

            bool hasUrl = !string.IsNullOrWhiteSpace(cm.Url);
            var dto = new SupportedModelDto
            {
                Key = cm.Filename,
                Title = string.IsNullOrWhiteSpace(cm.Title) ? DeriveModelTitle(cm.Filename) : cm.Title,
                Family = "Custom",
                SizeStr = cm.SizeStr ?? string.Empty,
                SizeBytes = cm.SizeBytes,
                VramReq = cm.VramReq ?? string.Empty,
                Filename = cm.Filename,
                Url = cm.Url ?? string.Empty,
                DescKey = hasUrl ? "desc_custom_url_model" : "desc_custom_local_model",
            };
            AddCard(new LocalModelCardItem(
                dto,
                DownloadOrCancelCatalogModelCommand,
                DeleteCatalogModelCommand,
                RemoveCustomCatalogModelCommand,
                isCustom: true,
                hasDownloadUrl: hasUrl,
                canRemoveFromList: true));
        }

        // 3. Any additional .gguf files dropped into the connected models folder.
        foreach (ScannedModelDto sm in Store.ScannedModels)
        {
            if (string.IsNullOrWhiteSpace(sm.Filename) || seenFilenames.Contains(sm.Filename))
            {
                continue;
            }

            var dto = new SupportedModelDto
            {
                Key = sm.Filename,
                Title = DeriveModelTitle(sm.Filename),
                Family = "Custom",
                SizeStr = sm.SizeStr ?? string.Empty,
                SizeBytes = sm.SizeBytes,
                VramReq = sm.VramReq ?? string.Empty,
                Filename = sm.Filename,
                Url = string.Empty,
                DescKey = "desc_custom_local_model",
            };
            AddCard(new LocalModelCardItem(
                dto,
                DownloadOrCancelCatalogModelCommand,
                DeleteCatalogModelCommand,
                RemoveCustomCatalogModelCommand,
                isCustom: true,
                hasDownloadUrl: false,
                canRemoveFromList: false));
        }
    }

    private void RefreshCatalogInstalledStates()
    {
        var installedByName = new Dictionary<string, ScannedModelDto>(StringComparer.OrdinalIgnoreCase);
        foreach (ScannedModelDto sm in Store.ScannedModels)
        {
            if (!string.IsNullOrWhiteSpace(sm.Filename) && !installedByName.ContainsKey(sm.Filename))
            {
                installedByName[sm.Filename] = sm;
            }
        }

        foreach (LocalModelCardItem card in CatalogModels)
        {
            if (installedByName.TryGetValue(card.Filename, out ScannedModelDto? scanned))
            {
                card.UpdateSizeInfo(scanned.SizeStr, scanned.VramReq);
                card.IsInstalled = true;
            }
            else
            {
                card.IsInstalled = false;
            }

            card.RefreshLocalization();
        }
    }

    private void ConfigureModelsWatcher(string? directory)
    {
        string normalized = (directory ?? string.Empty).Trim();
        if (string.Equals(_watchedModelsDir, normalized, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        DisposeModelsWatcher();
        _watchedModelsDir = normalized;

        if (string.IsNullOrWhiteSpace(normalized) || !Directory.Exists(normalized))
        {
            return;
        }

        try
        {
            var watcher = new FileSystemWatcher(normalized, "*.gguf")
            {
                IncludeSubdirectories = true,
                NotifyFilter = NotifyFilters.FileName | NotifyFilters.Size | NotifyFilters.LastWrite,
                EnableRaisingEvents = true,
            };
            watcher.Created += OnModelsFolderChanged;
            watcher.Deleted += OnModelsFolderChanged;
            watcher.Renamed += OnModelsFolderChanged;
            _modelsWatcher = watcher;
        }
        catch
        {
            // Ignore watcher errors on unsupported or transient directories.
        }
    }

    private void OnModelsFolderChanged(object sender, FileSystemEventArgs e)
    {
        DispatchUi(() =>
        {
            _folderWatchDebounceTimer.Stop();
            _folderWatchDebounceTimer.Start();
        });
    }

    private void DisposeModelsWatcher()
    {
        if (_modelsWatcher is null)
        {
            return;
        }

        try
        {
            _modelsWatcher.EnableRaisingEvents = false;
            _modelsWatcher.Created -= OnModelsFolderChanged;
            _modelsWatcher.Deleted -= OnModelsFolderChanged;
            _modelsWatcher.Renamed -= OnModelsFolderChanged;
            _modelsWatcher.Dispose();
        }
        catch
        {
            // Ignore teardown errors.
        }
        finally
        {
            _modelsWatcher = null;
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
            _ when code.StartsWith("quickmt_", StringComparison.OrdinalIgnoreCase) =>
                $"{Loc.Instance["engine_desc_quickmt"]} [{code["quickmt_".Length..].ToUpperInvariant()}]",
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

            if (data.ValueKind == JsonValueKind.Object)
            {
                if (data.TryGetProperty("custom_models", out JsonElement customElem) && customElem.ValueKind == JsonValueKind.Array)
                {
                    List<CustomLocalModelDto>? customList = customElem.Deserialize<List<CustomLocalModelDto>>(IpcJson.Options);
                    Store.ApplyCustomLocalModels(customList ?? []);
                }

                if (data.TryGetProperty("models", out JsonElement modelsElem))
                {
                    List<ScannedModelDto>? list = modelsElem.Deserialize<List<ScannedModelDto>>(IpcJson.Options);
                    Store.ApplyScannedModels(list ?? []);
                }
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

        if (!item.HasDownloadUrl)
        {
            return;
        }

        item.IsDownloading = true;
        item.DownloadPercent = 0;
        item.StatusText = Loc.Instance["lbl_connecting"];

        try
        {
            object payload = item.IsCustom
                ? new
                {
                    model_key = item.Key,
                    destination_dir = Store.LocalModelsDir,
                    custom_url = item.Metadata.Url,
                    custom_filename = item.Filename,
                }
                : new
                {
                    model_key = item.Key,
                    destination_dir = Store.LocalModelsDir,
                };
            await _host.SendRequestAsync("models.download_start", payload);
        }
        catch (Exception ex)
        {
            item.IsDownloading = false;
            item.StatusText = ex.Message;
        }
    }

    private async Task RemoveCustomCatalogModelAsync(LocalModelCardItem? item)
    {
        if (item is null || !item.CanRemoveFromList)
        {
            return;
        }

        if (item.IsDownloading && _host is { IsRunning: true })
        {
            try
            {
                await _host.SendRequestAsync("models.download_cancel", new { model_key = item.Key });
            }
            catch
            {
                // Ignore transient cancel failure.
            }

            item.IsDownloading = false;
        }

        if (_host is { IsRunning: true })
        {
            try
            {
                JsonElement d = await _host.SendRequestAsync("models.remove_custom", new { filename = item.Filename });
                if (d.ValueKind == JsonValueKind.Object && d.TryGetProperty("custom_models", out JsonElement listElem) && listElem.ValueKind == JsonValueKind.Array)
                {
                    List<CustomLocalModelDto>? updated = listElem.Deserialize<List<CustomLocalModelDto>>(IpcJson.Options);
                    Store.ApplyCustomLocalModels(updated ?? []);
                }
                else
                {
                    RemoveCustomModelLocal(item.Filename);
                }
            }
            catch
            {
                // Ignore transient remove failure.
            }
        }
        else
        {
            RemoveCustomModelLocal(item.Filename);
        }

        RebuildCatalogCards();
    }

    private void RemoveCustomModelLocal(string filename)
    {
        List<CustomLocalModelDto> remaining = Store.CustomLocalModels
            .Where(m => !string.Equals(m.Filename, filename, StringComparison.OrdinalIgnoreCase))
            .ToList();
        Store.ApplyCustomLocalModels(remaining);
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
        string text = string.IsNullOrWhiteSpace(e.Speed) ? e.Size : $"{e.Size} ({e.Speed})";
        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c =>
            string.Equals(c.Key, e.ModelKey, StringComparison.OrdinalIgnoreCase) ||
            string.Equals(c.Filename, e.ModelKey, StringComparison.OrdinalIgnoreCase));
        if (card is not null)
        {
            card.DownloadPercent = e.Percent;
            card.StatusText = text;
        }

        if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.OrdinalIgnoreCase))
        {
            CustomDownloadPercent = e.Percent;
            CustomDownloadStatus = text;
        }
    }

    private void OnModelDownloadStatus(object? sender, ModelDownloadStatusPayload e)
    {
        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c =>
            string.Equals(c.Key, e.ModelKey, StringComparison.OrdinalIgnoreCase) ||
            string.Equals(c.Filename, e.ModelKey, StringComparison.OrdinalIgnoreCase));
        if (card is not null)
        {
            card.StatusText = e.Status;
        }

        if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.OrdinalIgnoreCase))
        {
            CustomDownloadStatus = e.Status;
        }
    }

    private void OnModelDownloadFinished(object? sender, ModelDownloadFinishedPayload e)
    {
        string text = e.Success
            ? Loc.Instance["lbl_completed_check"]
            : Loc.Instance.Format("lbl_error_with_msg", ("msg", e.Message));

        LocalModelCardItem? card = CatalogModels.FirstOrDefault(c =>
            string.Equals(c.Key, e.ModelKey, StringComparison.OrdinalIgnoreCase) ||
            string.Equals(c.Filename, e.ModelKey, StringComparison.OrdinalIgnoreCase));
        if (card is not null)
        {
            card.IsDownloading = false;
            card.StatusText = text;
        }

        if (string.Equals(_activeCustomDownloadKey, e.ModelKey, StringComparison.OrdinalIgnoreCase))
        {
            IsCustomDownloading = false;
            CustomDownloadStatus = text;
            if (e.Success)
            {
                CustomDownloadUrl = string.Empty;
                _activeCustomDownloadKey = null;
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

            if (e.PropertyName is nameof(AppStateStore.ActiveEngine) or nameof(AppStateStore.VramStatus) or nameof(AppStateStore.LoadedModelName) or nameof(AppStateStore.LocalActiveModel) or nameof(AppStateStore.CustomLocalModels) or nameof(AppStateStore.LocalModelsDir))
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
        _folderWatchDebounceTimer.Stop();
        DisposeModelsWatcher();
        Store.PropertyChanged -= OnStorePropertyChanged;
        Store.ConfigSynced -= OnStoreConfigSynced;
        Store.ModelDownloadProgress -= OnModelDownloadProgress;
        Store.ModelDownloadStatus -= OnModelDownloadStatus;
        Store.ModelDownloadFinished -= OnModelDownloadFinished;
        Store.QuickMtDownloadProgress -= OnQuickMtDownloadProgress;
        Store.QuickMtDownloadStatus -= OnQuickMtDownloadStatus;
        Store.QuickMtDownloadFinished -= OnQuickMtDownloadFinished;
        ((INotifyCollectionChanged)Store.ScannedModels).CollectionChanged -= OnScannedModelsChanged;
        ((INotifyCollectionChanged)Store.QuickMtInstalledModels).CollectionChanged -= OnQuickMtInstalledChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }

    private void ToggleQuickMtPanel() => IsQuickMtPanelOpen = !IsQuickMtPanelOpen;

    private string FormatQuickMtLanguageLabel(string code)
    {
        QuickMtLanguageDto? meta = Store.QuickMtCatalog.Languages.FirstOrDefault(l =>
            string.Equals(l.Code, code, StringComparison.OrdinalIgnoreCase));
        if (meta is null)
        {
            return code.ToUpperInvariant();
        }

        string name = string.Equals(Loc.Instance.CurrentLanguage, "tr", StringComparison.OrdinalIgnoreCase)
            ? meta.NameTr
            : meta.NameEn;
        return $"{name} ({meta.Code.ToUpperInvariant()})";
    }

    private void RebuildQuickMtOptions()
    {
        _isQuickMtSyncing = true;
        try
        {
            var availableSources = Store.QuickMtCatalog.Pairs
                .Select(p => p.Src)
                .Distinct(StringComparer.OrdinalIgnoreCase)
                .ToList();

            QuickMtSourceOptions.Clear();
            foreach (string code in availableSources)
            {
                QuickMtSourceOptions.Add(new(code, FormatQuickMtLanguageLabel(code)));
            }

            if (!availableSources.Any(c => string.Equals(c, _quickMtSourceLangCode, StringComparison.OrdinalIgnoreCase)))
            {
                _quickMtSourceLangCode = availableSources.FirstOrDefault() ?? "en";
                OnPropertyChanged(nameof(QuickMtSourceLangCode));
            }

            RebuildQuickMtTargetOptionsCore();
        }
        finally
        {
            _isQuickMtSyncing = false;
        }

        NotifyQuickMtSelectionState();
    }

    private void RebuildQuickMtTargetOptions()
    {
        _isQuickMtSyncing = true;
        try
        {
            RebuildQuickMtTargetOptionsCore();
        }
        finally
        {
            _isQuickMtSyncing = false;
        }
    }

    private void RebuildQuickMtTargetOptionsCore()
    {
        var validTargets = Store.QuickMtCatalog.Pairs
            .Where(p => string.Equals(p.Src, _quickMtSourceLangCode, StringComparison.OrdinalIgnoreCase))
            .Select(p => p.Tgt)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToList();

        QuickMtTargetOptions.Clear();
        foreach (string code in validTargets)
        {
            QuickMtTargetOptions.Add(new(code, FormatQuickMtLanguageLabel(code)));
        }

        if (!validTargets.Any(c => string.Equals(c, _quickMtTargetLangCode, StringComparison.OrdinalIgnoreCase)))
        {
            string preferred = validTargets.FirstOrDefault(c => string.Equals(c, "tr", StringComparison.OrdinalIgnoreCase))
                ?? validTargets.FirstOrDefault()
                ?? string.Empty;
            _quickMtTargetLangCode = preferred;
            OnPropertyChanged(nameof(QuickMtTargetLangCode));
        }
    }

    private void SwapQuickMtLanguages()
    {
        string reversePairId = $"{_quickMtTargetLangCode}-{_quickMtSourceLangCode}";
        bool reverseExists = Store.QuickMtCatalog.Pairs.Any(p =>
            string.Equals(p.PairId, reversePairId, StringComparison.OrdinalIgnoreCase));
        if (!reverseExists)
        {
            return;
        }

        string oldSrc = _quickMtSourceLangCode;
        string oldTgt = _quickMtTargetLangCode;
        _isQuickMtSyncing = true;
        try
        {
            _quickMtSourceLangCode = oldTgt;
            OnPropertyChanged(nameof(QuickMtSourceLangCode));
            RebuildQuickMtTargetOptionsCore();
            _quickMtTargetLangCode = oldSrc;
            OnPropertyChanged(nameof(QuickMtTargetLangCode));
        }
        finally
        {
            _isQuickMtSyncing = false;
        }

        NotifyQuickMtSelectionState();
    }

    private void RebuildQuickMtInstalledItems()
    {
        QuickMtInstalledItems.Clear();
        string activeEngine = Store.ActiveEngine ?? string.Empty;
        foreach (QuickMtInstalledModelDto model in Store.QuickMtInstalledModels)
        {
            var item = new QuickMtInstalledItem(model, UseQuickMtItemCommand, DeleteQuickMtItemCommand)
            {
                IsActiveEngine = string.Equals(activeEngine, $"quickmt_{model.PairId}", StringComparison.OrdinalIgnoreCase),
            };
            QuickMtInstalledItems.Add(item);
        }

        OnPropertyChanged(nameof(HasQuickMtInstalledModels));
        OnPropertyChanged(nameof(QuickMtInstalledCountBadge));
        OnPropertyChanged(nameof(QuickMtToggleButtonText));
        NotifyQuickMtSelectionState();
    }

    private void NotifyQuickMtSelectionState()
    {
        OnPropertyChanged(nameof(SelectedQuickMtPairId));
        OnPropertyChanged(nameof(SelectedQuickMtPair));
        OnPropertyChanged(nameof(SelectedQuickMtRepoId));
        OnPropertyChanged(nameof(SelectedQuickMtSizeBadge));
        OnPropertyChanged(nameof(IsSelectedQuickMtInstalled));
        OnPropertyChanged(nameof(IsSelectedQuickMtDownloading));
        OnPropertyChanged(nameof(CanDownloadSelectedQuickMt));
        OnPropertyChanged(nameof(SelectedQuickMtDownloadPercent));
        OnPropertyChanged(nameof(SelectedQuickMtDownloadStatus));
        OnPropertyChanged(nameof(QuickMtActionButtonText));
        OnPropertyChanged(nameof(QuickMtToggleButtonText));
    }

    private async Task ScanQuickMtModelsAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement data = await _host.SendRequestAsync("quickmt.scan", new
            {
                directory = Store.LocalModelsDir,
            }, timeoutMs: 10000);
            if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("models", out JsonElement listElem))
            {
                List<QuickMtInstalledModelDto>? list = listElem.Deserialize<List<QuickMtInstalledModelDto>>(IpcJson.Options);
                Store.ApplyQuickMtInstalledModels(list ?? []);
            }
        }
        catch
        {
            // Ignore transient QuickMT scan error.
        }
    }

    private async Task DownloadOrCancelQuickMtAsync()
    {
        string pairId = SelectedQuickMtPairId;
        if (string.IsNullOrWhiteSpace(pairId) || _host is null || !_host.IsRunning)
        {
            return;
        }

        if (_quickMtActiveDownloads.ContainsKey(pairId))
        {
            await _host.SendRequestAsync("quickmt.download_cancel", new { pair_id = pairId });
            _quickMtActiveDownloads.Remove(pairId);
            NotifyQuickMtSelectionState();
            return;
        }

        if (IsSelectedQuickMtInstalled || SelectedQuickMtPair is null)
        {
            return;
        }

        _quickMtActiveDownloads[pairId] = (0, Loc.Instance["lbl_connecting"]);
        NotifyQuickMtSelectionState();

        try
        {
            await _host.SendRequestAsync("quickmt.download_start", new
            {
                pair_id = pairId,
                destination_dir = Store.LocalModelsDir,
            });
        }
        catch (Exception ex)
        {
            _quickMtActiveDownloads.Remove(pairId);
            NotifyQuickMtSelectionState();
            _overlayManager?.ShowToast(ex.Message, 3.0);
        }
    }

    private Task DeleteSelectedQuickMtAsync()
    {
        QuickMtInstalledItem? item = QuickMtInstalledItems.FirstOrDefault(i =>
            string.Equals(i.PairId, SelectedQuickMtPairId, StringComparison.OrdinalIgnoreCase));
        return item is not null ? DeleteQuickMtItemAsync(item) : Task.CompletedTask;
    }

    private async Task DeleteQuickMtItemAsync(QuickMtInstalledItem? item)
    {
        if (item is null)
        {
            return;
        }

        var dlg = new ModelDeleteConfirmDialog(
            $"quickmt-{item.PairId}",
            item.Model.Path,
            item.SizeStr);
        if (Application.Current?.MainWindow is { IsVisible: true } owner)
        {
            dlg.Owner = owner;
        }

        if (dlg.ShowDialog() != true)
        {
            return;
        }

        if (_host is { IsRunning: true })
        {
            try
            {
                JsonElement d = await _host.SendRequestAsync("quickmt.delete", new
                {
                    pair_id = item.PairId,
                    directory = Store.LocalModelsDir,
                });
                if (d.ValueKind == JsonValueKind.Object && d.TryGetProperty("models", out JsonElement listElem))
                {
                    List<QuickMtInstalledModelDto>? list = listElem.Deserialize<List<QuickMtInstalledModelDto>>(IpcJson.Options);
                    Store.ApplyQuickMtInstalledModels(list ?? []);
                }
                else
                {
                    await ScanQuickMtModelsAsync();
                }

                if (string.Equals(Store.ActiveEngine, $"quickmt_{item.PairId}", StringComparison.OrdinalIgnoreCase))
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["translation_engine"] = "google_api" });
                }

                _overlayManager?.ShowToast($"QuickMT ({item.PairId.ToUpperInvariant()}) ✓", 2.0);
            }
            catch
            {
                // Ignore transient QuickMT delete error.
            }
        }
    }

    private void UseQuickMtItem(QuickMtInstalledItem? item)
    {
        if (item is null)
        {
            return;
        }

        string code = $"quickmt_{item.PairId}";
        SelectedEngineCode = code;
        RebuildQuickMtInstalledItems();
    }

    private void OnQuickMtInstalledChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        DispatchUi(() =>
        {
            RebuildQuickMtInstalledItems();
            SyncFromStore();
        });

    private void OnQuickMtDownloadProgress(object? sender, QuickMtDownloadProgressPayload e) =>
        DispatchUi(() =>
        {
            string status = string.IsNullOrWhiteSpace(e.Speed) ? e.Size : $"{e.Size} ({e.Speed})";
            _quickMtActiveDownloads[e.PairId] = (Math.Clamp(e.Percent, 0, 100), status);
            if (string.Equals(SelectedQuickMtPairId, e.PairId, StringComparison.OrdinalIgnoreCase))
            {
                NotifyQuickMtSelectionState();
            }
        });

    private void OnQuickMtDownloadStatus(object? sender, QuickMtDownloadStatusPayload e) =>
        DispatchUi(() =>
        {
            double pct = _quickMtActiveDownloads.TryGetValue(e.PairId, out var cur) ? cur.Percent : 0;
            _quickMtActiveDownloads[e.PairId] = (pct, e.Status);
            if (string.Equals(SelectedQuickMtPairId, e.PairId, StringComparison.OrdinalIgnoreCase))
            {
                NotifyQuickMtSelectionState();
            }
        });

    private void OnQuickMtDownloadFinished(object? sender, QuickMtDownloadFinishedPayload e) =>
        DispatchUi(() =>
        {
            _quickMtActiveDownloads.Remove(e.PairId);
            NotifyQuickMtSelectionState();
            if (e.Success)
            {
                _ = ScanQuickMtModelsAsync();
                _overlayManager?.ShowToast($"QuickMT ({e.PairId.ToUpperInvariant()}) ✓", 2.5);
            }
            else if (!string.IsNullOrWhiteSpace(e.Message) &&
                     !e.Message.Contains("stopped by user", StringComparison.OrdinalIgnoreCase))
            {
                _overlayManager?.ShowToast(
                    Loc.Instance.Format("lbl_error_with_msg", ("msg", e.Message)),
                    3.5);
            }
        });
}
