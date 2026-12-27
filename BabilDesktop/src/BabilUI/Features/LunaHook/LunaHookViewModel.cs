using System.Collections.ObjectModel;
using System.Collections.Specialized;
using System.ComponentModel;
using System.IO;
using System.Text.Json;
using System.Text.RegularExpressions;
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

namespace BabilUI.Features.LunaHook;

public sealed class LunaHookStreamLineItem : ObservableObject
{
    public LunaHookStreamLineItem(int index, string ts, string headerTag, string text)
    {
        Index = index;
        Ts = ts;
        HeaderTag = headerTag;
        Text = text;
        MetaDisplay = string.IsNullOrWhiteSpace(HeaderTag) ? $"[{Ts}]" : $"[{Ts}]  {HeaderTag}";
    }

    public int Index { get; }
    public string Ts { get; }
    public string HeaderTag { get; }
    public string Text { get; }
    public string MetaDisplay { get; }
}

public sealed class LunaHookRegexRuleItem : ObservableObject
{
    private readonly Action _onChanged;
    private readonly Action<LunaHookRegexRuleItem> _onDelete;
    private bool _enabled;

    public LunaHookRegexRuleItem(
        LunaHookRegexRuleDto dto,
        Action onChanged,
        Action<LunaHookRegexRuleItem> onDelete)
    {
        Pattern = dto.Pattern;
        Replace = dto.Replace;
        IsRegex = dto.IsRegex;
        _enabled = dto.Enabled;
        _onChanged = onChanged;
        _onDelete = onDelete;
        DeleteCommand = new RelayCommand(() => _onDelete(this));
    }

    public string Pattern { get; }
    public string Replace { get; }
    public bool IsRegex { get; }
    public RelayCommand DeleteCommand { get; }

    public string TypeBadgeText =>
        Loc.Instance[IsRegex ? "lunahook_regex_type_regex" : "lunahook_regex_type_text"];

    public bool Enabled
    {
        get => _enabled;
        set
        {
            if (SetProperty(ref _enabled, value))
            {
                _onChanged();
            }
        }
    }

    public LunaHookRegexRuleDto ToDto() => new()
    {
        Pattern = Pattern,
        Replace = Replace,
        IsRegex = IsRegex,
        Enabled = Enabled
    };

    public void RefreshLocalization() => OnPropertyChanged(nameof(TypeBadgeText));
}

/// <summary>
/// ViewModel for the LunaHook Studio workspace (game hooking, 3-column live stream, dual pipeline, regex rules).
/// </summary>
public sealed class LunaHookViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;
    private bool _hasAttemptedProcessLoad;
    private bool _boxPreviewVisible;
    private bool _isCapturingDualHotkey;
    private string _pendingCaptureToken = string.Empty;

    private string _selectedExePath = string.Empty;
    private string _targetArch = "x64";
    private LunaHookProcessDto? _selectedProcess;
    private bool _autoReconnect = true;
    private string _selectedStreamHandle = "all";
    private string? _selectedSavedHookCode;
    private string _customHookInput = string.Empty;
    private int _flushDelay = 250;
    private string _renderMode = "box";
    private bool _sendToBox = true;
    private bool _autoHideOnText;
    private string _inpaintEngine = "manga_aot";
    private string _inpaintRegionDisplay = string.Empty;
    private bool _isInstalling;
    private int _installProgressPercent;
    private bool _isLaunching;

    private string _streamSearchQuery = string.Empty;
    private bool _autoScrollEnabled = true;

    private bool _dualTranslateEnabled;
    private string _dualMode = "manual";
    private bool _wordLearningEnabled;
    private string _stage1SrcLang = "ja";
    private string _stage1TgtLang = "en";
    private string _stage1Engine = "google_api";
    private string _stage2SrcLang = "en";
    private string _stage2TgtLang = "tr";
    private string _stage2Engine = "google_api";
    private bool _isVramSwapWarning;
    private string _vramCompatibilityText = string.Empty;
    private string _dualShortcutDisplay = "F9";
    private string _dualModeHintText = string.Empty;

    private bool _regexEnabled = true;
    private string _newRulePattern = string.Empty;
    private string _newRuleReplace = string.Empty;
    private bool _newRuleIsRegex;

    public LunaHookViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        InstallCommand = new AsyncRelayCommand(InstallLunahookAsync);
        BrowseGameCommand = new AsyncRelayCommand(BrowseGameAsync);
        LaunchGameCommand = new AsyncRelayCommand(LaunchGameAsync);
        RefreshProcessesCommand = new AsyncRelayCommand(RefreshProcessesAsync);
        AttachCommand = new AsyncRelayCommand(AttachSelectedProcessAsync);
        DetachCommand = new AsyncRelayCommand(DetachProcessAsync);
        SendHookCommand = new AsyncRelayCommand(SendHookCodeAsync);
        RemoveSavedHookCommand = new AsyncRelayCommand(RemoveSelectedSavedHookAsync);
        SetFlushDelayPresetCommand = new RelayCommand<string>(ApplyFlushDelayPreset);
        ToggleBoxPreviewCommand = new AsyncRelayCommand(ToggleBoxPreviewAsync);
        SelectInpaintRegionCommand = new AsyncRelayCommand(SelectInpaintRegionAsync);
        TriggerStage2Command = new AsyncRelayCommand(TriggerStage2Async);
        CopyLatestCommand = new RelayCommand(CopyLatestDialogue);
        CopyAllStreamCommand = new RelayCommand(CopyAllDialogues);
        ClearStreamCommand = new RelayCommand(ClearStreamDialogues);
        CaptureDualShortcutCommand = new AsyncRelayCommand(CaptureDualShortcutAsync);
        CancelDualShortcutCommand = new AsyncRelayCommand(CancelDualShortcutAsync);
        ClearDualShortcutCommand = new RelayCommand(ClearDualShortcut);
        AddRegexRuleCommand = new RelayCommand(AddRegexRule);

        Store.ConfigSynced += OnStoreConfigSynced;
        Store.PropertyChanged += OnStorePropertyChanged;
        Store.LunahookThreads.CollectionChanged += OnThreadsCollectionChanged;
        Store.LunahookDialogues.CollectionChanged += OnDialoguesCollectionChanged;
        Store.ScannedModels.CollectionChanged += OnScannedModelsChanged;
        Store.QuickMtInstalledModels.CollectionChanged += OnScannedModelsChanged;
        Store.LunahookInstallProgress += OnLunahookInstallProgress;
        Store.KeybindCaptured += OnKeybindCaptured;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public ObservableCollection<LunaHookProcessDto> Processes { get; } = [];
    public ObservableCollection<LunaHookThreadDto> StreamOptions { get; } = [];
    public ObservableCollection<string> SavedHookCodes { get; } = [];
    public ObservableCollection<SelectOption> Stage1SourceLangOptions { get; } = [];
    public ObservableCollection<SelectOption> Stage1TargetLangOptions { get; } = [];
    public ObservableCollection<SelectOption> Stage2SourceLangOptions { get; } = [];
    public ObservableCollection<SelectOption> Stage2TargetLangOptions { get; } = [];
    public ObservableCollection<SelectOption> DualEngineOptions { get; } = [];
    public ObservableCollection<LunaHookStreamLineItem> RawStreamItems { get; } = [];
    public ObservableCollection<LunaHookStreamLineItem> Stage1StreamItems { get; } = [];
    public ObservableCollection<LunaHookStreamLineItem> Stage2StreamItems { get; } = [];
    public ObservableCollection<LunaHookRegexRuleItem> RegexRules { get; } = [];

    public AsyncRelayCommand InstallCommand { get; }
    public AsyncRelayCommand BrowseGameCommand { get; }
    public AsyncRelayCommand LaunchGameCommand { get; }
    public AsyncRelayCommand RefreshProcessesCommand { get; }
    public AsyncRelayCommand AttachCommand { get; }
    public AsyncRelayCommand DetachCommand { get; }
    public AsyncRelayCommand SendHookCommand { get; }
    public AsyncRelayCommand RemoveSavedHookCommand { get; }
    public RelayCommand<string> SetFlushDelayPresetCommand { get; }
    public AsyncRelayCommand ToggleBoxPreviewCommand { get; }
    public AsyncRelayCommand SelectInpaintRegionCommand { get; }
    public AsyncRelayCommand TriggerStage2Command { get; }
    public RelayCommand CopyLatestCommand { get; }
    public RelayCommand CopyAllStreamCommand { get; }
    public RelayCommand ClearStreamCommand { get; }
    public AsyncRelayCommand CaptureDualShortcutCommand { get; }
    public AsyncRelayCommand CancelDualShortcutCommand { get; }
    public RelayCommand ClearDualShortcutCommand { get; }
    public RelayCommand AddRegexRuleCommand { get; }

    public bool IsInstalled => Store.LunahookInstalled;

    public string StatusBadgeText
    {
        get
        {
            if (!Store.LunahookInstalled)
            {
                return Loc.Instance["lunahook_status_not_installed"];
            }

            if (Store.LunahookConnected)
            {
                return Loc.Instance.Format(
                    "lunahook_status_connected",
                    ("proc", string.IsNullOrWhiteSpace(Store.LunahookProcessName) ? "Game" : Store.LunahookProcessName),
                    ("pid", Store.LunahookSelectedPid),
                    ("arch", Store.LunahookArch));
            }

            return Loc.Instance["lunahook_status_ready"];
        }
    }

    public string StatusBadgeTone =>
        !Store.LunahookInstalled ? "red" : (Store.LunahookConnected ? "green" : "muted");

    public bool IsInstalling
    {
        get => _isInstalling;
        private set => SetProperty(ref _isInstalling, value);
    }

    public int InstallProgressPercent
    {
        get => _installProgressPercent;
        private set => SetProperty(ref _installProgressPercent, value);
    }

    public bool IsLaunching
    {
        get => _isLaunching;
        private set
        {
            if (SetProperty(ref _isLaunching, value))
            {
                OnPropertyChanged(nameof(CanLaunchGame));
            }
        }
    }

    public bool CanLaunchGame => !_isLaunching;

    public bool IsBoxPreviewVisible
    {
        get => _boxPreviewVisible;
        private set => SetProperty(ref _boxPreviewVisible, value);
    }

    public string SelectedExePath
    {
        get => _selectedExePath;
        set => SetProperty(ref _selectedExePath, value);
    }

    public string TargetArch
    {
        get => _targetArch;
        set => SetProperty(ref _targetArch, value);
    }

    public LunaHookProcessDto? SelectedProcess
    {
        get => _selectedProcess;
        set
        {
            if (SetProperty(ref _selectedProcess, value) && value is not null && !string.IsNullOrWhiteSpace(value.Arch))
            {
                TargetArch = value.Arch;
                RefreshSavedHooksForCurrentGame();
            }
        }
    }

    public bool AutoReconnect
    {
        get => _autoReconnect;
        set
        {
            if (SetProperty(ref _autoReconnect, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["lunahook_auto_reconnect"] = value,
                    ["textractor_auto_reconnect"] = value
                });
            }
        }
    }

    public string SelectedStreamHandle
    {
        get => _selectedStreamHandle;
        set
        {
            if (_isSyncing || string.IsNullOrWhiteSpace(value))
            {
                return;
            }

            if (SetProperty(ref _selectedStreamHandle, value))
            {
                _ = SelectStreamAsync(value);
            }
        }
    }

    public string? SelectedSavedHookCode
    {
        get => _selectedSavedHookCode;
        set
        {
            if (SetProperty(ref _selectedSavedHookCode, value) && !string.IsNullOrWhiteSpace(value) && !_isSyncing)
            {
                CustomHookInput = value;
            }
        }
    }

    public bool HasSavedHooks => SavedHookCodes.Count > 0;

    public string CustomHookInput
    {
        get => _customHookInput;
        set => SetProperty(ref _customHookInput, value);
    }

    public int FlushDelay
    {
        get => _flushDelay;
        set
        {
            int clamped = Math.Clamp(value, 50, 3000);
            if (SetProperty(ref _flushDelay, clamped))
            {
                OnPropertyChanged(nameof(FlushDelayDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_flush_delay"] = clamped });
                }
            }
        }
    }

    public string FlushDelayDisplay => $"{FlushDelay} ms";

    public bool IsBoxRenderMode
    {
        get => string.Equals(_renderMode, "box", StringComparison.OrdinalIgnoreCase);
        set
        {
            if (value)
            {
                SetRenderMode("box");
            }
        }
    }

    public bool IsInpaintRenderMode
    {
        get => string.Equals(_renderMode, "inpaint", StringComparison.OrdinalIgnoreCase);
        set
        {
            if (value)
            {
                SetRenderMode("inpaint");
            }
        }
    }

    public bool SendToBox
    {
        get => _sendToBox;
        set
        {
            if (SetProperty(ref _sendToBox, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["lunahook_send_to_box"] = value,
                    ["textractor_send_to_box"] = value
                });
            }
        }
    }

    public bool AutoHideOnText
    {
        get => _autoHideOnText;
        set
        {
            if (SetProperty(ref _autoHideOnText, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_auto_hide_on_text"] = value });
            }
        }
    }

    public bool IsInpaintCv2
    {
        get => string.Equals(_inpaintEngine, "cv2", StringComparison.OrdinalIgnoreCase);
        set { if (value) SetInpaintEngine("cv2"); }
    }

    public bool IsInpaintMangaAot
    {
        get => string.Equals(_inpaintEngine, "manga_aot", StringComparison.OrdinalIgnoreCase);
        set { if (value) SetInpaintEngine("manga_aot"); }
    }

    public bool IsInpaintLama
    {
        get => string.Equals(_inpaintEngine, "lama", StringComparison.OrdinalIgnoreCase);
        set { if (value) SetInpaintEngine("lama"); }
    }

    public string InpaintRegionDisplay
    {
        get => _inpaintRegionDisplay;
        private set => SetProperty(ref _inpaintRegionDisplay, value);
    }

    public string StreamSearchQuery
    {
        get => _streamSearchQuery;
        set
        {
            if (SetProperty(ref _streamSearchQuery, value))
            {
                RebuildStreamColumns();
            }
        }
    }

    public bool AutoScrollEnabled
    {
        get => _autoScrollEnabled;
        set => SetProperty(ref _autoScrollEnabled, value);
    }

    public string DialogueCountText => Loc.Instance.Format("lunahook_log_count", ("count", RawStreamItems.Count));
    public string RawColumnCountText => $"({RawStreamItems.Count})";
    public string Stage1ColumnCountText => $"({Stage1StreamItems.Count})";
    public string Stage2ColumnCountText => $"({Stage2StreamItems.Count})";
    public bool IsStreamEmpty => RawStreamItems.Count == 0;

    public bool DualTranslateEnabled
    {
        get => _dualTranslateEnabled;
        set
        {
            if (SetProperty(ref _dualTranslateEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_dual_translate_enabled"] = value });
            }
        }
    }

    public bool IsDualManualMode
    {
        get => string.Equals(_dualMode, "manual", StringComparison.OrdinalIgnoreCase);
        set { if (value) SetDualMode("manual"); }
    }

    public bool IsDualAutoMode
    {
        get => string.Equals(_dualMode, "auto", StringComparison.OrdinalIgnoreCase);
        set { if (value) SetDualMode("auto"); }
    }

    public bool WordLearningEnabled
    {
        get => _wordLearningEnabled;
        set
        {
            if (SetProperty(ref _wordLearningEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["word_learning_enabled"] = value,
                    ["in_game_word_translate"] = value
                });
            }
        }
    }

    public string Stage1SrcLang
    {
        get => _stage1SrcLang;
        set
        {
            if (SetProperty(ref _stage1SrcLang, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["lunahook_stage1_src"] = value,
                    ["source_lang"] = value
                });
            }
        }
    }

    public string Stage1TgtLang
    {
        get => _stage1TgtLang;
        set
        {
            if (SetProperty(ref _stage1TgtLang, value) && !_isSyncing)
            {
                var patch = new Dictionary<string, object?> { ["lunahook_stage1_tgt"] = value };
                if (!string.Equals(_stage2SrcLang, value, StringComparison.OrdinalIgnoreCase))
                {
                    _stage2SrcLang = value;
                    OnPropertyChanged(nameof(Stage2SrcLang));
                    patch["lunahook_stage2_src"] = value;
                }

                Store.ApplyLocalConfigPatch(patch);
            }
        }
    }

    public string Stage1Engine
    {
        get => _stage1Engine;
        set
        {
            if (SetProperty(ref _stage1Engine, value))
            {
                RefreshVramCompatibility();
                if (!_isSyncing)
                {
                    var patch = new Dictionary<string, object?>
                    {
                        ["lunahook_stage1_engine"] = value,
                        ["translation_engine"] = value
                    };
                    if (value.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
                    {
                        patch["local_active_model"] = value[6..];
                    }

                    Store.ApplyLocalConfigPatch(patch);
                }
            }
        }
    }

    public string Stage2SrcLang
    {
        get => _stage2SrcLang;
        set
        {
            if (SetProperty(ref _stage2SrcLang, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_stage2_src"] = value });
            }
        }
    }

    public string Stage2TgtLang
    {
        get => _stage2TgtLang;
        set
        {
            if (SetProperty(ref _stage2TgtLang, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["lunahook_stage2_tgt"] = value,
                    ["target_lang"] = value
                });
            }
        }
    }

    public string Stage2Engine
    {
        get => _stage2Engine;
        set
        {
            if (SetProperty(ref _stage2Engine, value))
            {
                RefreshVramCompatibility();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_stage2_engine"] = value });
                }
            }
        }
    }

    public bool IsVramSwapWarning
    {
        get => _isVramSwapWarning;
        private set => SetProperty(ref _isVramSwapWarning, value);
    }

    public string VramCompatibilityText
    {
        get => _vramCompatibilityText;
        private set => SetProperty(ref _vramCompatibilityText, value);
    }

    public string DualShortcutDisplay
    {
        get => _dualShortcutDisplay;
        private set => SetProperty(ref _dualShortcutDisplay, value);
    }

    public bool IsCapturingDualHotkey
    {
        get => _isCapturingDualHotkey;
        private set => SetProperty(ref _isCapturingDualHotkey, value);
    }

    public string DualModeHintText
    {
        get => _dualModeHintText;
        private set => SetProperty(ref _dualModeHintText, value);
    }

    public bool RegexEnabled
    {
        get => _regexEnabled;
        set
        {
            if (SetProperty(ref _regexEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_regex_enabled"] = value });
            }
        }
    }

    public string NewRulePattern
    {
        get => _newRulePattern;
        set => SetProperty(ref _newRulePattern, value);
    }

    public string NewRuleReplace
    {
        get => _newRuleReplace;
        set => SetProperty(ref _newRuleReplace, value);
    }

    public bool NewRuleIsRegex
    {
        get => _newRuleIsRegex;
        set => SetProperty(ref _newRuleIsRegex, value);
    }

    public bool HasRegexRules => RegexRules.Count > 0;

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            RebuildDualComboOptions();
            RebuildStreamOptions();
            SyncFromStore();
            RebuildStreamColumns();
            RebuildRegexRules();
        }
        finally
        {
            _isSyncing = false;
        }
    }

    public void SyncFromStore()
    {
        SelectedExePath = Store.LunahookSelectedExe;
        TargetArch = string.IsNullOrWhiteSpace(Store.LunahookArch) ? "x64" : Store.LunahookArch;
        AutoReconnect = Store.LunahookAutoReconnect;
        SelectedStreamHandle = string.IsNullOrWhiteSpace(Store.LunahookActiveHook) ? "all" : Store.LunahookActiveHook;
        FlushDelay = Store.LunahookFlushDelay;
        _renderMode = string.IsNullOrWhiteSpace(Store.LunahookRenderMode) ? "box" : Store.LunahookRenderMode;
        OnPropertyChanged(nameof(IsBoxRenderMode));
        OnPropertyChanged(nameof(IsInpaintRenderMode));
        SendToBox = Store.LunahookSendToBox;
        AutoHideOnText = Store.LunahookAutoHideOnText;
        _inpaintEngine = string.IsNullOrWhiteSpace(Store.InpaintEngine) ? "manga_aot" : Store.InpaintEngine;
        OnPropertyChanged(nameof(IsInpaintCv2));
        OnPropertyChanged(nameof(IsInpaintMangaAot));
        OnPropertyChanged(nameof(IsInpaintLama));

        InpaintRegionDisplay = Store.LunahookInpaintRegion is { Length: 4 } reg
            ? Loc.Instance.Format(
                "region_set",
                ("x1", reg[0]),
                ("y1", reg[1]),
                ("x2", reg[2]),
                ("y2", reg[3]))
            : Loc.Instance["lbl_lunahook_inpaint_region_none"];

        DualTranslateEnabled = Store.LunahookDualTranslateEnabled;
        _dualMode = string.IsNullOrWhiteSpace(Store.LunahookDualMode) ? "manual" : Store.LunahookDualMode;
        OnPropertyChanged(nameof(IsDualManualMode));
        OnPropertyChanged(nameof(IsDualAutoMode));
        WordLearningEnabled = Store.WordLearningEnabled;

        Stage1SrcLang = Store.LunahookStage1Src;
        Stage1TgtLang = Store.LunahookStage1Tgt;
        Stage1Engine = ResolveEngineSelection(Store.LunahookStage1Engine);
        Stage2SrcLang = Store.LunahookStage2Src;
        Stage2TgtLang = Store.LunahookStage2Tgt;
        Stage2Engine = ResolveEngineSelection(Store.LunahookStage2Engine);
        RegexEnabled = Store.LunahookRegexEnabled;

        string hk = Store.GetGlobalBind("lunahook_dual_translate");
        DualShortcutDisplay = Loc.Instance.FormatKeyDisplayName(string.IsNullOrWhiteSpace(hk) ? "f9" : hk);
        DualModeHintText = IsDualAutoMode
            ? Loc.Instance["lunahook_dual_mode_auto"]
            : Loc.Instance.Format("lunahook_dual_status_hint", ("key", DualShortcutDisplay));

        RefreshVramCompatibility();
        RefreshSavedHooksForCurrentGame();
        OnPropertyChanged(nameof(IsInstalled));
        OnPropertyChanged(nameof(StatusBadgeText));
        OnPropertyChanged(nameof(StatusBadgeTone));
    }

    public void SetProcesses(IEnumerable<LunaHookProcessDto> items)
    {
        Processes.Clear();
        foreach (LunaHookProcessDto proc in items)
        {
            Processes.Add(proc);
        }

        if (Processes.Count > 0 && SelectedProcess is null)
        {
            SelectedProcess = Processes[0];
        }
    }

    public async Task HandleDroppedFileAsync(string path)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            return;
        }

        string resolved = path;
        string arch = TargetArch;
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                JsonElement data = await _host.SendRequestAsync("lunahook.resolve_shortcut", new { path });
                if (data.TryGetProperty("path", out JsonElement p) && p.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(p.GetString()))
                {
                    resolved = p.GetString()!;
                }

                if (data.TryGetProperty("arch", out JsonElement a) && a.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(a.GetString()))
                {
                    arch = a.GetString()!;
                }
            }
            catch
            {
                // Keep raw path when offline or resolution fails.
            }
        }

        SelectedExePath = resolved;
        TargetArch = arch;
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["lunahook_selected_exe"] = resolved,
            ["textractor_selected_exe"] = resolved,
            ["lunahook_selected_process"] = Path.GetFileName(resolved),
            ["textractor_selected_process"] = Path.GetFileName(resolved)
        });
        RefreshSavedHooksForCurrentGame();
    }

    public void ClearSelectedGame()
    {
        SelectedExePath = string.Empty;
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["lunahook_selected_exe"] = string.Empty,
            ["textractor_selected_exe"] = string.Empty
        });
        RefreshSavedHooksForCurrentGame();
    }

    public void CopyLineText(LunaHookStreamLineItem? item)
    {
        if (item is null || string.IsNullOrWhiteSpace(item.Text))
        {
            return;
        }

        Clipboard.SetText(item.Text);
        _overlayManager?.ShowToast(Loc.Instance["lbl_lunahook_copy_ok"], 1.5);
    }

    public void OpenColumnHistoryModal(string columnKey)
    {
        List<OcrHistoryItemDto> items = columnKey.ToLowerInvariant() switch
        {
            "raw" => RawStreamItems.Select(x => new OcrHistoryItemDto { Id = x.Index, Time = x.Ts, Text = x.Text }).ToList(),
            "s1" => Stage1StreamItems.Select(x => new OcrHistoryItemDto { Id = x.Index, Time = x.Ts, Text = x.Text }).ToList(),
            _ => Stage2StreamItems.Select(x => new OcrHistoryItemDto { Id = x.Index, Time = x.Ts, Text = x.Text }).ToList(),
        };

        (string titleKey, string emptyKey) = columnKey.ToLowerInvariant() switch
        {
            "raw" => ("mod_lunahook_raw_title", "empty_lunahook_history"),
            "s1" => ("mod_lunahook_s1_title", "empty_lunahook_history"),
            _ => ("mod_lunahook_s2_title", "empty_lunahook_history"),
        };

        var dlg = new OcrHistoryDialog(
            _host,
            Store,
            preloadedItems: items,
            channel: $"lunahook_{columnKey}",
            titleKey: titleKey,
            subtitleKey: "lbl_lunahook_history_sub",
            searchPlaceholderKey: "ph_lunahook_history_search",
            emptyKey: emptyKey);
        if (Application.Current?.MainWindow is { } owner && owner.IsLoaded)
        {
            dlg.Owner = owner;
        }

        dlg.ShowDialog();
    }

    private void SetRenderMode(string mode)
    {
        _renderMode = mode;
        OnPropertyChanged(nameof(IsBoxRenderMode));
        OnPropertyChanged(nameof(IsInpaintRenderMode));
        if (!_isSyncing)
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_render_mode"] = mode });
        }
    }

    private void SetInpaintEngine(string engine)
    {
        _inpaintEngine = engine;
        OnPropertyChanged(nameof(IsInpaintCv2));
        OnPropertyChanged(nameof(IsInpaintMangaAot));
        OnPropertyChanged(nameof(IsInpaintLama));
        if (!_isSyncing)
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["inpaint_engine"] = engine });
        }
    }

    private void SetDualMode(string mode)
    {
        _dualMode = mode;
        OnPropertyChanged(nameof(IsDualManualMode));
        OnPropertyChanged(nameof(IsDualAutoMode));
        DualModeHintText = IsDualAutoMode
            ? Loc.Instance["lunahook_dual_mode_auto"]
            : Loc.Instance.Format("lunahook_dual_status_hint", ("key", DualShortcutDisplay));
        if (!_isSyncing)
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_dual_mode"] = mode });
        }
    }

    private void ApplyFlushDelayPreset(string? presetValue)
    {
        if (int.TryParse(presetValue, out int ms))
        {
            FlushDelay = ms;
        }
    }

    private string ResolveEngineSelection(string raw)
    {
        string code = raw;
        if (string.Equals(code, "local_llm", StringComparison.OrdinalIgnoreCase) && !string.IsNullOrWhiteSpace(Store.LocalActiveModel))
        {
            code = $"local_{Store.LocalActiveModel}";
        }

        return DualEngineOptions.Any(o => string.Equals(o.Code, code, StringComparison.OrdinalIgnoreCase))
            ? code
            : DualEngineOptions.FirstOrDefault()?.Code ?? "google_api";
    }

    private void RefreshVramCompatibility()
    {
        bool s1Local = _stage1Engine.StartsWith("local_", StringComparison.OrdinalIgnoreCase);
        bool s2Local = _stage2Engine.StartsWith("local_", StringComparison.OrdinalIgnoreCase);
        IsVramSwapWarning = s1Local && s2Local && !string.Equals(_stage1Engine, _stage2Engine, StringComparison.OrdinalIgnoreCase);
        VramCompatibilityText = Loc.Instance[IsVramSwapWarning ? "lbl_lunahook_vram_warn" : "lbl_lunahook_vram_ok"];
    }

    private void RebuildDualComboOptions()
    {
        Stage1SourceLangOptions.Clear();
        Stage2SourceLangOptions.Clear();
        foreach (SelectOption lang in TranslationLanguageCatalog.SourceLanguages)
        {
            Stage1SourceLangOptions.Add(lang);
            Stage2SourceLangOptions.Add(lang);
        }

        Stage1TargetLangOptions.Clear();
        Stage2TargetLangOptions.Clear();
        foreach (SelectOption lang in TranslationLanguageCatalog.TargetLanguages)
        {
            Stage1TargetLangOptions.Add(lang);
            Stage2TargetLangOptions.Add(lang);
        }

        DualEngineOptions.Clear();
        DualEngineOptions.Add(new("google_web_rpc", Loc.Instance["engine_google_web_rpc"]));
        DualEngineOptions.Add(new("google_api", Loc.Instance["engine_google_api"]));
        DualEngineOptions.Add(new("ts_google", Loc.Instance["engine_ts_google"]));
        DualEngineOptions.Add(new("ts_bing", Loc.Instance["engine_ts_bing"]));
        DualEngineOptions.Add(new("ts_yandex", Loc.Instance["engine_ts_yandex"]));
        DualEngineOptions.Add(new("google", Loc.Instance["engine_google_chrome"]));
        DualEngineOptions.Add(new("yandex_chrome", Loc.Instance["engine_yandex_chrome"]));
        foreach (ScannedModelDto m in Store.ScannedModels)
        {
            DualEngineOptions.Add(new($"local_{m.Filename}", $"{m.Filename} ({m.SizeStr})"));
        }

        foreach (QuickMtInstalledModelDto qm in Store.QuickMtInstalledModels)
        {
            DualEngineOptions.Add(new($"quickmt_{qm.PairId}", $"QuickMT: {qm.Title} (CPU / 0 VRAM)"));
        }
    }

    private void RebuildStreamOptions()
    {
        StreamOptions.Clear();
        StreamOptions.Add(new LunaHookThreadDto
        {
            Handle = "all",
            Name = Loc.Instance["lunahook_all_streams"]
        });
        foreach (LunaHookThreadDto t in Store.LunahookThreads)
        {
            StreamOptions.Add(t);
        }
    }

    private void RefreshSavedHooksForCurrentGame()
    {
        SavedHookCodes.Clear();
        string procKey = !string.IsNullOrWhiteSpace(SelectedExePath)
            ? Path.GetFileName(SelectedExePath)
            : (!string.IsNullOrWhiteSpace(Store.LunahookProcessName) ? Store.LunahookProcessName : (SelectedProcess?.Name ?? string.Empty));

        if (!string.IsNullOrWhiteSpace(procKey) &&
            Store.LunahookSavedHooks.TryGetValue(procKey, out List<string>? codes))
        {
            foreach (string code in codes)
            {
                SavedHookCodes.Add(code);
            }
        }

        if (SavedHookCodes.Count > 0 && string.IsNullOrWhiteSpace(SelectedSavedHookCode))
        {
            _selectedSavedHookCode = SavedHookCodes[0];
            OnPropertyChanged(nameof(SelectedSavedHookCode));
        }

        OnPropertyChanged(nameof(HasSavedHooks));
    }

    private void RebuildStreamColumns()
    {
        string q = (StreamSearchQuery ?? string.Empty).Trim();
        RawStreamItems.Clear();
        Stage1StreamItems.Clear();
        Stage2StreamItems.Clear();

        int idx = 1;
        foreach (LunaHookDialoguePayload d in Store.LunahookDialogues)
        {
            string tag = d.Thread?.Name ?? string.Empty;
            string s1 = d.S1 ?? string.Empty;
            string s2 = d.S2 ?? string.Empty;
            if (!string.IsNullOrEmpty(q) &&
                !d.Raw.Contains(q, StringComparison.OrdinalIgnoreCase) &&
                !s1.Contains(q, StringComparison.OrdinalIgnoreCase) &&
                !s2.Contains(q, StringComparison.OrdinalIgnoreCase) &&
                !tag.Contains(q, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            RawStreamItems.Add(new LunaHookStreamLineItem(idx, d.Ts, tag, d.Raw));
            Stage1StreamItems.Add(new LunaHookStreamLineItem(idx, d.Ts, string.Empty, s1));
            Stage2StreamItems.Add(new LunaHookStreamLineItem(idx, d.Ts, d.IsManualS2 ? DualShortcutDisplay : string.Empty, s2));
            idx++;
        }

        OnPropertyChanged(nameof(DialogueCountText));
        OnPropertyChanged(nameof(RawColumnCountText));
        OnPropertyChanged(nameof(Stage1ColumnCountText));
        OnPropertyChanged(nameof(Stage2ColumnCountText));
        OnPropertyChanged(nameof(IsStreamEmpty));
    }

    private void RebuildRegexRules()
    {
        RegexRules.Clear();
        foreach (LunaHookRegexRuleDto dto in Store.LunahookRegexFilters)
        {
            RegexRules.Add(new LunaHookRegexRuleItem(dto, CommitRegexRules, DeleteRegexRule));
        }

        OnPropertyChanged(nameof(HasRegexRules));
    }

    private void AddRegexRule()
    {
        string pat = (NewRulePattern ?? string.Empty).Trim();
        if (string.IsNullOrWhiteSpace(pat))
        {
            return;
        }

        if (NewRuleIsRegex)
        {
            try
            {
                _ = new Regex(pat);
            }
            catch (ArgumentException ex)
            {
                _overlayManager?.ShowToast(ex.Message, 3.0);
                return;
            }
        }

        var dto = new LunaHookRegexRuleDto
        {
            Pattern = pat,
            Replace = NewRuleReplace ?? string.Empty,
            IsRegex = NewRuleIsRegex,
            Enabled = true
        };
        RegexRules.Add(new LunaHookRegexRuleItem(dto, CommitRegexRules, DeleteRegexRule));
        NewRulePattern = string.Empty;
        NewRuleReplace = string.Empty;
        OnPropertyChanged(nameof(HasRegexRules));
        CommitRegexRules();
    }

    private void DeleteRegexRule(LunaHookRegexRuleItem rule)
    {
        if (RegexRules.Remove(rule))
        {
            OnPropertyChanged(nameof(HasRegexRules));
            CommitRegexRules();
        }
    }

    private void CommitRegexRules()
    {
        if (_isSyncing)
        {
            return;
        }

        List<LunaHookRegexRuleDto> payload = RegexRules.Select(r => r.ToDto()).ToList();
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["lunahook_regex_filters"] = payload });
    }

    private async Task InstallLunahookAsync()
    {
        if (_host is null || !_host.IsRunning || IsInstalling)
        {
            return;
        }

        IsInstalling = true;
        InstallProgressPercent = 5;
        try
        {
            JsonElement res = await _host.SendRequestAsync("lunahook.install", timeoutMs: 120000);
            bool ok = res.TryGetProperty("installed", out JsonElement inst) && inst.GetBoolean();
            if (ok)
            {
                _overlayManager?.ShowToast(Loc.Instance["lunahook_install_success"], 3.0);
                OnPropertyChanged(nameof(IsInstalled));
                OnPropertyChanged(nameof(StatusBadgeText));
                OnPropertyChanged(nameof(StatusBadgeTone));
            }
        }
        finally
        {
            IsInstalling = false;
        }
    }

    private async Task BrowseGameAsync()
    {
        var dlg = new OpenFileDialog
        {
            Title = Loc.Instance["lunahook_drop_title"],
            Filter = "Game Executable (*.exe;*.lnk)|*.exe;*.lnk|All Files (*.*)|*.*"
        };

        if (dlg.ShowDialog() == true)
        {
            await HandleDroppedFileAsync(dlg.FileName);
        }
    }

    private async Task LaunchGameAsync()
    {
        if (string.IsNullOrWhiteSpace(SelectedExePath))
        {
            await BrowseGameAsync();
            if (string.IsNullOrWhiteSpace(SelectedExePath))
            {
                return;
            }
        }

        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        IsLaunching = true;
        try
        {
            JsonElement res = await _host.SendRequestAsync("lunahook.launch_and_attach", new { exe_path = SelectedExePath }, timeoutMs: 25000);
            if (res.TryGetProperty("message", out JsonElement msg) && msg.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(msg.GetString()))
            {
                _overlayManager?.ShowToast(msg.GetString()!, 3.0);
            }

            await RefreshProcessesAsync();
        }
        finally
        {
            IsLaunching = false;
        }
    }

    public async Task EnsureProcessesLoadedAsync()
    {
        if (_hasAttemptedProcessLoad && Processes.Count > 0)
        {
            return;
        }

        _hasAttemptedProcessLoad = true;
        await RefreshProcessesAsync();
    }

    private async Task RefreshProcessesAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement res = await _host.SendRequestAsync("lunahook.list_processes", timeoutMs: 8000);
            if (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("processes", out JsonElement procsElem))
            {
                List<LunaHookProcessDto>? list = procsElem.Deserialize<List<LunaHookProcessDto>>(IpcJson.Options);
                SetProcesses(list ?? []);
            }
        }
        catch
        {
            // Keep existing list on transient IPC error.
        }
    }

    private async Task AttachSelectedProcessAsync()
    {
        if (_host is null || !_host.IsRunning || SelectedProcess is null)
        {
            return;
        }

        await _host.SendRequestAsync("lunahook.attach", new
        {
            pid = SelectedProcess.Pid,
            proc_name = SelectedProcess.Name,
            exe_path = SelectedProcess.Exe
        });
    }

    private async Task DetachProcessAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("lunahook.detach");
        }
    }

    private async Task SelectStreamAsync(string handle)
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("lunahook.select_stream", new { handle = string.IsNullOrWhiteSpace(handle) ? "all" : handle });
        }
    }

    private async Task SendHookCodeAsync()
    {
        string code = (CustomHookInput ?? string.Empty).Trim();
        if (string.IsNullOrWhiteSpace(code) || _host is null || !_host.IsRunning)
        {
            return;
        }

        JsonElement res = await _host.SendRequestAsync("lunahook.insert_hook", new { hook_code = code, save = true });
        if (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("saved_hooks", out JsonElement saved))
        {
            Store.ApplyLunahookSavedHooks(saved);
        }
    }

    private async Task RemoveSelectedSavedHookAsync()
    {
        string? code = SelectedSavedHookCode;
        if (string.IsNullOrWhiteSpace(code) || _host is null || !_host.IsRunning)
        {
            return;
        }

        JsonElement res = await _host.SendRequestAsync("lunahook.remove_saved_hook", new { hook_code = code });
        if (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("saved_hooks", out JsonElement saved))
        {
            Store.ApplyLunahookSavedHooks(saved);
        }
    }

    private async Task ToggleBoxPreviewAsync()
    {
        IsBoxPreviewVisible = !IsBoxPreviewVisible;
        _overlayManager?.ToggleBoxPreviewLocal("BabilBoxOverlay — LunaHook Live Subtitle", IsBoxPreviewVisible);
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("box_overlay.preview", new
            {
                text = "BabilBoxOverlay — LunaHook Live Subtitle",
                visible = IsBoxPreviewVisible
            });
        }
    }

    private async Task SelectInpaintRegionAsync()
    {
        if (_overlayManager is not null)
        {
            await _overlayManager.RequestRegionSelectionAsync("lunahook_inpaint");
        }
    }

    private async Task TriggerStage2Async()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("lunahook.trigger_stage2");
        }
    }

    private void CopyLatestDialogue()
    {
        LunaHookStreamLineItem? latest = Stage2StreamItems.LastOrDefault(x => !string.IsNullOrWhiteSpace(x.Text))
            ?? Stage1StreamItems.LastOrDefault(x => !string.IsNullOrWhiteSpace(x.Text))
            ?? RawStreamItems.LastOrDefault();
        CopyLineText(latest);
    }

    private void CopyAllDialogues()
    {
        if (RawStreamItems.Count == 0)
        {
            return;
        }

        var lines = new List<string>(RawStreamItems.Count);
        for (int i = 0; i < RawStreamItems.Count; i++)
        {
            string raw = RawStreamItems[i].Text;
            string s1 = i < Stage1StreamItems.Count ? Stage1StreamItems[i].Text : string.Empty;
            string s2 = i < Stage2StreamItems.Count ? Stage2StreamItems[i].Text : string.Empty;
            lines.Add(string.IsNullOrWhiteSpace(s2)
                ? $"[{RawStreamItems[i].Ts}] {raw}\n-> {s1}"
                : $"[{RawStreamItems[i].Ts}] {raw}\n-> {s1}\n=> {s2}");
        }

        Clipboard.SetText(string.Join("\n\n", lines));
        _overlayManager?.ShowToast(Loc.Instance["lbl_lunahook_copy_ok"], 1.5);
    }

    private void ClearStreamDialogues()
    {
        Store.LunahookDialogues.Clear();
        RebuildStreamColumns();
    }

    private async Task CaptureDualShortcutAsync()
    {
        if (IsCapturingDualHotkey)
        {
            return;
        }

        _pendingCaptureToken = "global:lunahook_dual_translate";
        IsCapturingDualHotkey = true;
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("keybind.start_capture", new { token = _pendingCaptureToken });
        }
    }

    private async Task CancelDualShortcutAsync()
    {
        IsCapturingDualHotkey = false;
        _pendingCaptureToken = string.Empty;
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                await _host.SendRequestAsync("keybind.cancel_capture");
            }
            catch
            {
                // Ignore transient IPC error.
            }
        }
    }

    private void ClearDualShortcut()
    {
        Store.SetGlobalBindLocalAndSync("lunahook_dual_translate", string.Empty);
    }

    private void OnKeybindCaptured(object? sender, KeybindCapturedPayload payload)
    {
        DispatchUi(() =>
        {
            if (!string.Equals(payload.Token, _pendingCaptureToken, StringComparison.Ordinal))
            {
                return;
            }

            IsCapturingDualHotkey = false;
            _pendingCaptureToken = string.Empty;
            if (!payload.Cancelled && !string.IsNullOrWhiteSpace(payload.Key))
            {
                Store.SetGlobalBindLocalAndSync("lunahook_dual_translate", payload.Key);
            }
        });
    }

    private void OnLunahookInstallProgress(object? sender, int pct) =>
        DispatchUi(() => InstallProgressPercent = pct);

    private void OnThreadsCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        DispatchUi(RebuildStreamOptions);

    private void OnDialoguesCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        DispatchUi(RebuildStreamColumns);

    private void OnScannedModelsChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        DispatchUi(RefreshAll);

    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(RefreshAll);

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AppStateStore.LunahookConnected) or nameof(AppStateStore.LunahookProcessName)
            or nameof(AppStateStore.LunahookSelectedPid) or nameof(AppStateStore.LunahookArch)
            or nameof(AppStateStore.LunahookInstalled))
        {
            DispatchUi(() =>
            {
                OnPropertyChanged(nameof(IsInstalled));
                OnPropertyChanged(nameof(StatusBadgeText));
                OnPropertyChanged(nameof(StatusBadgeTone));
            });
        }
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e)
    {
        DispatchUi(() =>
        {
            RefreshAll();
            foreach (LunaHookRegexRuleItem item in RegexRules)
            {
                item.RefreshLocalization();
            }
        });
    }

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
        Store.PropertyChanged -= OnStorePropertyChanged;
        Store.LunahookThreads.CollectionChanged -= OnThreadsCollectionChanged;
        Store.LunahookDialogues.CollectionChanged -= OnDialoguesCollectionChanged;
        Store.ScannedModels.CollectionChanged -= OnScannedModelsChanged;
        Store.QuickMtInstalledModels.CollectionChanged -= OnScannedModelsChanged;
        Store.LunahookInstallProgress -= OnLunahookInstallProgress;
        Store.KeybindCaptured -= OnKeybindCaptured;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
