using System.Collections.ObjectModel;
using System.Collections.Specialized;
using System.ComponentModel;
using System.Text.Json;
using System.Windows;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Dialogs;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Dashboard;

public sealed record DashboardLogItem(string FormattedText, string Severity);

/// <summary>
/// ViewModel for the Home Dashboard workspace: Hero KPIs, profile controls, 8 mode toggles, and recent logs.
/// </summary>
public sealed class DashboardViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private readonly Action<string> _navigateWorkspace;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;

    private string _engineCardTitle = "Google Quick";
    private string _engineStatusText = string.Empty;
    private string _engineStatusTone = "green";
    private string _layoutModeDisplay = string.Empty;
    private bool _showLocalVramButton;
    private string _localVramButtonText = string.Empty;
    private bool _isLocalVramLoading;
    private bool _isLocalVramLoaded;
    private bool _showFluidRecommendation;

    private string _profileRegionText = string.Empty;
    private bool _hasProfileRegion;
    private Rect _minimapRect = Rect.Empty;
    private double _minimapScreenOriginX;
    private double _minimapScreenOriginY;
    private double _minimapScreenWidth = 1920;
    private double _minimapScreenHeight = 1080;

    private bool _isCv2InpaintActive;
    private bool _isMangaAotActive;
    private bool _isLamaInpaintActive;
    private bool _isBoxTranslateActive;
    private bool _isLiveInpaintActive;
    private bool _isLiveSubActive;
    private bool _isTsukiModeActive;
    private bool _isTargetWordActive;
    private bool _isInpaintGeneralActive;

    private ProfileDto? _selectedProfileItem;

    public DashboardViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null,
        Action<string>? navigateWorkspace = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;
        _navigateWorkspace = navigateWorkspace ?? (_ => { });

        SelectRegionCommand = new AsyncRelayCommand(SelectRegionAsync);
        ToggleEngineServiceCommand = new AsyncRelayCommand(ToggleEngineServiceAsync);
        ToggleLocalVramCommand = new AsyncRelayCommand(ToggleLocalVramAsync);
        SwitchToFluidSplitCommand = new RelayCommand(SwitchToFluidSplit);
        OpenProfileDetailsCommand = new RelayCommand(OpenProfileDetailsModal);
        OpenOcrHistoryCommand = new RelayCommand(OpenOcrHistoryModal);
        AddProfileCommand = new AsyncRelayCommand(AddProfileAsync);
        RenameProfileCommand = new AsyncRelayCommand(RenameProfileAsync);
        DeleteProfileCommand = new AsyncRelayCommand(DeleteProfileAsync);
        OpenAllLogsCommand = new RelayCommand(() => _navigateWorkspace("logs"));
        CopyRecentLogsCommand = new RelayCommand(CopyRecentLogs);

        SelectCv2InpaintCommand = new RelayCommand(() => ApplyRemovalEngine("cv2"));
        SelectMangaAotCommand = new RelayCommand(() => ApplyRemovalEngine("manga_aot"));
        SelectLamaInpaintCommand = new RelayCommand(() => ApplyRemovalEngine("lama"));
        SelectBoxTranslateCommand = new RelayCommand(SelectBoxTranslate);
        ToggleLiveInpaintCommand = new RelayCommand(ToggleLiveInpaint);
        ToggleLiveSubCommand = new RelayCommand(ToggleLiveSub);
        ToggleTsukiModeCommand = new RelayCommand(ToggleTsukiMode);
        ToggleTargetWordCommand = new RelayCommand(ToggleTargetWord);

        Store.PropertyChanged += OnStorePropertyChanged;
        Store.ConfigSynced += OnStoreConfigSynced;
        ((INotifyCollectionChanged)Store.Profiles).CollectionChanged += OnProfilesCollectionChanged;
        ((INotifyCollectionChanged)Store.RecentSysLogs).CollectionChanged += OnSysLogsCollectionChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RebuildLogs();
        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }
    public ObservableCollection<DashboardLogItem> RecentLogs { get; } = [];

    public AsyncRelayCommand SelectRegionCommand { get; }
    public AsyncRelayCommand ToggleEngineServiceCommand { get; }
    public AsyncRelayCommand ToggleLocalVramCommand { get; }
    public RelayCommand SwitchToFluidSplitCommand { get; }
    public RelayCommand OpenProfileDetailsCommand { get; }
    public RelayCommand OpenOcrHistoryCommand { get; }
    public AsyncRelayCommand AddProfileCommand { get; }
    public AsyncRelayCommand RenameProfileCommand { get; }
    public AsyncRelayCommand DeleteProfileCommand { get; }
    public RelayCommand OpenAllLogsCommand { get; }
    public RelayCommand CopyRecentLogsCommand { get; }

    public RelayCommand SelectCv2InpaintCommand { get; }
    public RelayCommand SelectMangaAotCommand { get; }
    public RelayCommand SelectLamaInpaintCommand { get; }
    public RelayCommand SelectBoxTranslateCommand { get; }
    public RelayCommand ToggleLiveInpaintCommand { get; }
    public RelayCommand ToggleLiveSubCommand { get; }
    public RelayCommand ToggleTsukiModeCommand { get; }
    public RelayCommand ToggleTargetWordCommand { get; }

    public string EngineCardTitle
    {
        get => _engineCardTitle;
        private set => SetProperty(ref _engineCardTitle, value);
    }

    public string EngineStatusText
    {
        get => _engineStatusText;
        private set => SetProperty(ref _engineStatusText, value);
    }

    public string EngineStatusTone
    {
        get => _engineStatusTone;
        private set => SetProperty(ref _engineStatusTone, value);
    }

    public string LayoutModeDisplay
    {
        get => _layoutModeDisplay;
        private set => SetProperty(ref _layoutModeDisplay, value);
    }

    public bool ShowLocalVramButton
    {
        get => _showLocalVramButton;
        private set => SetProperty(ref _showLocalVramButton, value);
    }

    public string LocalVramButtonText
    {
        get => _localVramButtonText;
        private set => SetProperty(ref _localVramButtonText, value);
    }

    public bool IsLocalVramLoading
    {
        get => _isLocalVramLoading;
        private set => SetProperty(ref _isLocalVramLoading, value);
    }

    public bool IsLocalVramLoaded
    {
        get => _isLocalVramLoaded;
        private set => SetProperty(ref _isLocalVramLoaded, value);
    }

    public bool ShowFluidRecommendation
    {
        get => _showFluidRecommendation;
        private set => SetProperty(ref _showFluidRecommendation, value);
    }

    public string ProfileRegionText
    {
        get => _profileRegionText;
        private set => SetProperty(ref _profileRegionText, value);
    }

    public bool HasProfileRegion
    {
        get => _hasProfileRegion;
        private set => SetProperty(ref _hasProfileRegion, value);
    }

    public Rect MinimapRect
    {
        get => _minimapRect;
        private set => SetProperty(ref _minimapRect, value);
    }

    public double MinimapScreenOriginX
    {
        get => _minimapScreenOriginX;
        private set => SetProperty(ref _minimapScreenOriginX, value);
    }

    public double MinimapScreenOriginY
    {
        get => _minimapScreenOriginY;
        private set => SetProperty(ref _minimapScreenOriginY, value);
    }

    public double MinimapScreenWidth
    {
        get => _minimapScreenWidth;
        private set => SetProperty(ref _minimapScreenWidth, value);
    }

    public double MinimapScreenHeight
    {
        get => _minimapScreenHeight;
        private set => SetProperty(ref _minimapScreenHeight, value);
    }

    public bool IsCv2InpaintActive
    {
        get => _isCv2InpaintActive;
        private set => SetProperty(ref _isCv2InpaintActive, value);
    }

    public bool IsMangaAotActive
    {
        get => _isMangaAotActive;
        private set => SetProperty(ref _isMangaAotActive, value);
    }

    public bool IsLamaInpaintActive
    {
        get => _isLamaInpaintActive;
        private set => SetProperty(ref _isLamaInpaintActive, value);
    }

    public bool IsBoxTranslateActive
    {
        get => _isBoxTranslateActive;
        private set => SetProperty(ref _isBoxTranslateActive, value);
    }

    public bool IsLiveInpaintActive
    {
        get => _isLiveInpaintActive;
        private set => SetProperty(ref _isLiveInpaintActive, value);
    }

    public bool IsLiveSubActive
    {
        get => _isLiveSubActive;
        private set => SetProperty(ref _isLiveSubActive, value);
    }

    public bool IsTsukiModeActive
    {
        get => _isTsukiModeActive;
        private set => SetProperty(ref _isTsukiModeActive, value);
    }

    public bool IsTargetWordActive
    {
        get => _isTargetWordActive;
        private set => SetProperty(ref _isTargetWordActive, value);
    }

    public bool IsInpaintGeneralActive
    {
        get => _isInpaintGeneralActive;
        private set => SetProperty(ref _isInpaintGeneralActive, value);
    }

    public bool CanDeleteProfile => Store.Profiles.Count > 1;
    public bool HasRecentLogs => RecentLogs.Count > 0;

    public ProfileDto? SelectedProfileItem
    {
        get => _selectedProfileItem;
        set
        {
            if (SetProperty(ref _selectedProfileItem, value) && !_isSyncing && value is not null &&
                !string.Equals(value.Id, Store.ActiveProfileId, StringComparison.Ordinal))
            {
                _ = SwitchProfileAsync(value.Id);
            }
        }
    }

    public void AttachOverlayManager(OverlayManager? overlayManager)
    {
        _overlayManager = overlayManager;
    }

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            RefreshEngineCard();
            RefreshProfileCard();
            RefreshModesAndToggles();
            SelectedProfileItem = Store.ActiveProfile;
            OnPropertyChanged(nameof(CanDeleteProfile));
        }
        finally
        {
            _isSyncing = false;
        }
    }

    private void RefreshEngineCard()
    {
        string engCode = Store.ActiveEngine;
        bool dual = Store.LunahookDualTranslateEnabled;
        if (dual)
        {
            string s1 = FormatDetailedEngineName(Store.LunahookStage1Engine);
            string s2 = FormatDetailedEngineName(Store.LunahookStage2Engine);
            EngineCardTitle = $"{s1} → {s2}";

            bool usesLocal = Store.LunahookStage1Engine.StartsWith("local_", StringComparison.OrdinalIgnoreCase) ||
                             Store.LunahookStage2Engine.StartsWith("local_", StringComparison.OrdinalIgnoreCase);
            bool usesChrome = Store.LunahookStage1Engine is "google" or "yandex_chrome" ||
                              Store.LunahookStage2Engine is "google" or "yandex_chrome";
            UpdateEngineStatusAndVram(usesLocal, usesChrome);
        }
        else
        {
            EngineCardTitle = FormatDetailedEngineName(engCode);
            bool isLocal = engCode == "local_llm" || engCode.StartsWith("local_", StringComparison.OrdinalIgnoreCase);
            bool isChrome = engCode is "google" or "google2" or "yandex_chrome";
            UpdateEngineStatusAndVram(isLocal, isChrome);
        }

        string pm = Store.PlacementMode;
        string pmKey = pm switch
        {
            "Accurate Flow" => "pm_accurate_flow",
            "Accurate" => "pm_accurate",
            _ => "pm_dialogue_box",
        };
        LayoutModeDisplay = Loc.Instance.Format("dash_layout_mode", ("mode", Loc.Instance[pmKey]));

        bool isNonChromeFast = engCode is "google_web_rpc" or "google_api" or "fast_google" or "translate_a"
            or "ts_google" or "translators" or "ts_bing" or "ts_yandex";
        ShowFluidRecommendation = isNonChromeFast && pm is not ("Accurate Flow" or "Dialogue Box");
    }

    private void UpdateEngineStatusAndVram(bool isLocal, bool isChrome)
    {
        if (isLocal)
        {
            ShowLocalVramButton = true;
            string vs = (Store.VramStatus ?? "unloaded").Trim().ToLowerInvariant();
            if (vs == "loaded" && !string.IsNullOrWhiteSpace(Store.LoadedModelName))
            {
                EngineStatusText = Loc.Instance["dash_status_loaded"];
                EngineStatusTone = "green";
                LocalVramButtonText = Loc.Instance["dash_btn_unload_model"];
                IsLocalVramLoaded = true;
                IsLocalVramLoading = false;
            }
            else if (vs == "loading")
            {
                EngineStatusText = Loc.Instance["dash_status_loading"];
                EngineStatusTone = "yellow";
                LocalVramButtonText = Loc.Instance["dash_status_loading"];
                IsLocalVramLoaded = false;
                IsLocalVramLoading = true;
            }
            else
            {
                EngineStatusText = Loc.Instance["dash_status_unloaded"];
                EngineStatusTone = "muted";
                LocalVramButtonText = Loc.Instance["dash_btn_load_model"];
                IsLocalVramLoaded = false;
                IsLocalVramLoading = false;
            }

            return;
        }

        ShowLocalVramButton = false;
        IsLocalVramLoaded = false;
        IsLocalVramLoading = false;

        if (isChrome)
        {
            if (Store.ChromeReady)
            {
                EngineStatusText = Loc.Instance["status_ready"];
                EngineStatusTone = "green";
            }
            else if (Store.ChromeStarting)
            {
                EngineStatusText = Loc.Instance["status_starting"];
                EngineStatusTone = "yellow";
            }
            else
            {
                EngineStatusText = Loc.Instance["status_stopped"];
                EngineStatusTone = "muted";
            }
        }
        else
        {
            EngineStatusText = Loc.Instance["status_ready"];
            EngineStatusTone = "green";
        }
    }

    private string FormatDetailedEngineName(string? code)
    {
        if (string.IsNullOrWhiteSpace(code))
        {
            return "Google Quick";
        }

        if (code == "local_llm" || code.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
        {
            string fname = code == "local_llm" ? Store.LocalActiveModel : code["local_".Length..];
            if (Store.SupportedModels.TryGetValue(fname, out SupportedModelDto? meta))
            {
                return $"Local AI ({meta.Title})";
            }

            string trimmed = fname.Replace(".gguf", "", StringComparison.OrdinalIgnoreCase);
            return $"Local AI ({(string.IsNullOrWhiteSpace(trimmed) ? "GGUF" : trimmed)})";
        }

        return AppStateStore.FormatEngineName(code);
    }

    private void RefreshProfileCard()
    {
        int[]? r = Store.ActiveProfileRegion;
        bool hasRegion = r is { Length: 4 } && r[2] > r[0] && r[3] > r[1];
        PixelRect monitorBounds = hasRegion
            ? OverlayWin32Native.GetMonitorBoundsForPoint((r![0] + r[2]) / 2, (r[1] + r[3]) / 2)
            : OverlayWin32Native.GetMonitorBoundsForPoint(0, 0);

        MinimapScreenOriginX = monitorBounds.X;
        MinimapScreenOriginY = monitorBounds.Y;
        MinimapScreenWidth = Math.Max(1, monitorBounds.Width);
        MinimapScreenHeight = Math.Max(1, monitorBounds.Height);

        if (hasRegion)
        {
            HasProfileRegion = true;
            MinimapRect = new Rect(r![0], r[1], r[2] - r[0], r[3] - r[1]);
            ProfileRegionText = Loc.Instance.Format("region_set", ("x1", r[0]), ("y1", r[1]), ("x2", r[2]), ("y2", r[3]));
        }
        else
        {
            HasProfileRegion = false;
            MinimapRect = Rect.Empty;
            ProfileRegionText = Loc.Instance["region_not_set"];
        }
    }

    private void RefreshModesAndToggles()
    {
        bool useInpaint = Store.UseCv2Inpaint;
        string inpEng = Store.InpaintEngine;
        IsCv2InpaintActive = useInpaint && string.Equals(inpEng, "cv2", StringComparison.OrdinalIgnoreCase);
        IsMangaAotActive = useInpaint && string.Equals(inpEng, "manga_aot", StringComparison.OrdinalIgnoreCase);
        IsLamaInpaintActive = useInpaint && string.Equals(inpEng, "lama", StringComparison.OrdinalIgnoreCase);
        IsBoxTranslateActive = !useInpaint;
        IsInpaintGeneralActive = useInpaint && inpEng is "cv2" or "manga_aot" or "lama";
        IsLiveInpaintActive = Store.LiveInpaintMode;
        IsLiveSubActive = Store.LiveSubtitleMode;
        IsTsukiModeActive = Store.LiveSubTsukiMode;
        IsTargetWordActive = Store.WordLearningEnabled;
    }

    private void ApplyRemovalEngine(string engine)
    {
        _overlayManager?.HideInpaintLocal();
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["use_cv2_inpaint"] = true,
            ["inpaint_engine"] = engine
        });
        RefreshModesAndToggles();
    }

    private void SelectBoxTranslate()
    {
        _overlayManager?.HideInpaintLocal();
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["use_cv2_inpaint"] = false,
            ["box_overlay_enabled"] = true,
            ["live_inpaint_mode"] = false
        });
        RefreshModesAndToggles();
    }

    private void ToggleLiveInpaint()
    {
        bool nextVal = !Store.LiveInpaintMode;
        var patch = new Dictionary<string, object?>
        {
            ["live_inpaint_mode"] = nextVal
        };
        if (nextVal)
        {
            if (!Store.UseCv2Inpaint)
            {
                patch["use_cv2_inpaint"] = true;
                if (string.IsNullOrWhiteSpace(Store.InpaintEngine))
                {
                    patch["inpaint_engine"] = "manga_aot";
                }
            }

            if (!Store.LiveSubtitleMode)
            {
                patch["live_subtitle_mode"] = true;
            }

            _overlayManager?.ShowToast(Loc.Instance["msg_live_inpaint_on"], Store.NotificationOverlayDelay);
        }
        else
        {
            _overlayManager?.HideInpaintLocal();
            _overlayManager?.ShowToast(Loc.Instance["msg_live_inpaint_off"], Store.NotificationOverlayDelay);
        }

        Store.ApplyLocalConfigPatch(patch);
        RefreshModesAndToggles();
    }

    private void ToggleLiveSub()
    {
        bool nextVal = !Store.LiveSubtitleMode;
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["live_subtitle_mode"] = nextVal
        });
        RefreshModesAndToggles();
    }

    private void ToggleTsukiMode()
    {
        bool nextVal = !Store.LiveSubTsukiMode;
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["live_sub_tsuki_mode"] = nextVal
        });
        RefreshModesAndToggles();
    }

    private void ToggleTargetWord()
    {
        bool nextVal = !Store.WordLearningEnabled;
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["word_learning_enabled"] = nextVal,
            ["in_game_word_translate"] = nextVal
        });
        RefreshModesAndToggles();
    }

    private void SwitchToFluidSplit()
    {
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["placement_mode"] = "Accurate Flow"
        });
        _overlayManager?.ShowToast(Loc.Instance["msg_switched_fluid"], Store.NotificationOverlayDelay);
        RefreshEngineCard();
    }

    private async Task SelectRegionAsync()
    {
        if (_overlayManager is not null)
        {
            await _overlayManager.RequestRegionSelectionAsync("profile", Store.ActiveProfileId).ConfigureAwait(false);
        }
    }

    private async Task ToggleEngineServiceAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        string eng = Store.ActiveEngine;
        if (eng == "local_llm" || eng.StartsWith("local_", StringComparison.OrdinalIgnoreCase))
        {
            await ToggleLocalVramAsync().ConfigureAwait(false);
            return;
        }

        await _host.SendRequestAsync("translation.toggle_service").ConfigureAwait(false);
    }

    private async Task ToggleLocalVramAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        await _host.SendRequestAsync("vram.toggle_local_llm", new { model_name = Store.LocalActiveModel }).ConfigureAwait(false);
    }

    private async Task SwitchProfileAsync(string profileId)
    {
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                await _host.SendRequestAsync("profile.switch", new { profile_id = profileId });
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["last_profile"] = profileId }, sendToBackend: false);
            }
            catch
            {
                // Ignore transient IPC failure during profile switch.
            }
        }
        else
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["last_profile"] = profileId }, sendToBackend: false);
        }
    }

    private async Task AddProfileAsync()
    {
        int nextNum = Store.Profiles
            .Select(p => int.TryParse(p.Id, out int n) ? n : 0)
            .DefaultIfEmpty(0)
            .Max() + 1;
        string defaultName = $"Profile {nextNum}";
        List<string> existingNames = Store.Profiles.Select(p => p.Name).ToList();

        var dlg = new ProfileNameDialog(isRename: false, initialName: defaultName, otherNames: existingNames, defaultName: defaultName);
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
                JsonElement data = await _host.SendRequestAsync("profile.create", new { name = dlg.ResultName });
                if (data.ValueKind == JsonValueKind.Object &&
                    data.TryGetProperty("profiles", out JsonElement profs) &&
                    data.TryGetProperty("current_profile_id", out JsonElement pid))
                {
                    Store.ApplyProfilesMutation(profs, pid.GetString());
                }
            }
            catch
            {
                // Backend error logged via event stream.
            }
        }
    }

    private async Task RenameProfileAsync()
    {
        ProfileDto? active = Store.ActiveProfile;
        if (active is null)
        {
            return;
        }

        List<string> otherNames = Store.Profiles
            .Where(p => !string.Equals(p.Id, active.Id, StringComparison.Ordinal))
            .Select(p => p.Name)
            .ToList();

        var dlg = new ProfileNameDialog(isRename: true, initialName: active.Name, otherNames: otherNames);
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
                JsonElement data = await _host.SendRequestAsync("profile.rename", new { profile_id = active.Id, name = dlg.ResultName });
                if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("profiles", out JsonElement profs))
                {
                    Store.ApplyProfilesMutation(profs, active.Id);
                    _overlayManager?.ShowToast($"✓ {dlg.ResultName}", 2.0);
                }
            }
            catch
            {
                // Backend error logged via event stream.
            }
        }
    }

    private async Task DeleteProfileAsync()
    {
        if (Store.Profiles.Count <= 1 || Store.ActiveProfile is null)
        {
            return;
        }

        if (_host is not null && _host.IsRunning)
        {
            try
            {
                JsonElement data = await _host.SendRequestAsync("profile.delete", new { profile_id = Store.ActiveProfile.Id });
                if (data.ValueKind == JsonValueKind.Object &&
                    data.TryGetProperty("profiles", out JsonElement profs) &&
                    data.TryGetProperty("current_profile_id", out JsonElement pid))
                {
                    Store.ApplyProfilesMutation(profs, pid.GetString());
                }
            }
            catch
            {
                // Backend error logged via event stream.
            }
        }
    }

    private void OpenProfileDetailsModal()
    {
        ProfileDto? active = Store.ActiveProfile;
        if (active is null)
        {
            return;
        }

        var dlg = new ProfileDetailsDialog(active, MinimapScreenWidth, MinimapScreenHeight, MinimapScreenOriginX, MinimapScreenOriginY);
        if (Application.Current?.MainWindow is { IsVisible: true } owner)
        {
            dlg.Owner = owner;
        }

        dlg.ShowDialog();
        if (dlg.RenameRequested)
        {
            _ = RenameProfileAsync();
        }
        else if (dlg.SelectRegionRequested)
        {
            _ = SelectRegionAsync();
        }
    }

    private void OpenOcrHistoryModal()
    {
        var dlg = new OcrHistoryDialog(_host, Store);
        if (Application.Current?.MainWindow is { IsVisible: true } owner)
        {
            dlg.Owner = owner;
        }

        dlg.ShowDialog();
    }

    private void CopyRecentLogs()
    {
        if (RecentLogs.Count == 0)
        {
            return;
        }

        string text = string.Join(Environment.NewLine, RecentLogs.Select(l => l.FormattedText));
        Clipboard.SetText(text);
        _overlayManager?.ShowToast(Loc.Instance["status_all_copied"], Store.NotificationOverlayDelay);
    }

    private void RebuildLogs()
    {
        RecentLogs.Clear();
        int skip = Math.Max(0, Store.RecentSysLogs.Count - 40);
        for (int i = skip; i < Store.RecentSysLogs.Count; i++)
        {
            LogEntryDto entry = Store.RecentSysLogs[i];
            string text = !string.IsNullOrWhiteSpace(entry.Formatted) ? entry.Formatted : entry.Text;
            string line = string.IsNullOrWhiteSpace(entry.Ts) || text.StartsWith('[') ? text : $"[{entry.Ts}] {text}";
            RecentLogs.Add(new DashboardLogItem(line, ClassifySeverity(line)));
        }

        OnPropertyChanged(nameof(HasRecentLogs));
    }

    private static string ClassifySeverity(string line)
    {
        if (line.Contains("[ERROR]", StringComparison.OrdinalIgnoreCase) || line.Contains("[FAIL]", StringComparison.OrdinalIgnoreCase))
        {
            return "error";
        }

        if (line.Contains("[WARN]", StringComparison.OrdinalIgnoreCase))
        {
            return "warn";
        }

        if (line.Contains("[SUCCESS]", StringComparison.OrdinalIgnoreCase))
        {
            return "success";
        }

        return "info";
    }

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RefreshAll);
    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(RefreshAll);
    private void OnProfilesCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) => DispatchUi(RefreshAll);
    private void OnSysLogsCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) => DispatchUi(RebuildLogs);
    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RefreshAll);

    private static void DispatchUi(Action action)
    {
        System.Windows.Threading.Dispatcher? dispatcher = Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
            return;
        }

        action();
    }

    public void Dispose()
    {
        Store.PropertyChanged -= OnStorePropertyChanged;
        Store.ConfigSynced -= OnStoreConfigSynced;
        ((INotifyCollectionChanged)Store.Profiles).CollectionChanged -= OnProfilesCollectionChanged;
        ((INotifyCollectionChanged)Store.RecentSysLogs).CollectionChanged -= OnSysLogsCollectionChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
