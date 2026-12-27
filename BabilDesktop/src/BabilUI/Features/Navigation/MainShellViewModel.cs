using System.Collections.ObjectModel;
using System.Windows;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Features.Appearance;
using BabilUI.Features.Dashboard;
using BabilUI.Features.Keybinds;
using BabilUI.Features.Logs;
using BabilUI.Features.LunaHook;
using BabilUI.Features.Overlays;
using BabilUI.Features.Search;
using BabilUI.Features.Translation;
using BabilUI.Features.Upscale;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Navigation;

/// <summary>
/// ViewModel orchestrating the 8 grouped workspaces, collapsible sidebar, quick theme/lang switches,
/// and live backend telemetry chips in the MainWindow chrome.
/// </summary>
public sealed class MainShellViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private readonly Func<Task<bool>>? _restartBackendAction;
    private readonly Dictionary<string, object> _workspaceViewModels = new(StringComparer.OrdinalIgnoreCase);

    private WorkspaceNavItem _selectedWorkspace;
    private object _currentWorkspaceContent;
    private bool _isSidebarCollapsed;
    private bool _isLightTheme;
    private string _settingsSearchQuery = string.Empty;

    public MainShellViewModel(
        AppStateStore store,
        BackendProcessHost? host = null,
        Func<Task<bool>>? restartBackendAction = null)
    {
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;
        _restartBackendAction = restartBackendAction;
        _isLightTheme = ThemeService.Instance.CurrentPalette.IsLight;

        Workspaces =
        [
            new WorkspaceNavItem("dashboard",   "nav_group_main",        "nav_dashboard",           "tt_nav_dashboard",           "IconDashboard", [], isFirstInGroup: true),
            new WorkspaceNavItem("translation", "nav_group_translation", "nav_translation_ai",      "tt_nav_translation_ai",      "IconTranslate", ["tab_engines_langs", "tab_local_ai", "tab_quick_translate"], isFirstInGroup: true),
            new WorkspaceNavItem("overlays",    "nav_group_translation", "nav_overlays_ocr",        "tt_nav_overlays_ocr",        "IconLayers",    ["tab_ocr_live", "tab_inpaint_typo", "tab_box_overlay"]),
            new WorkspaceNavItem("lunahook",    "nav_group_translation", "nav_lunahook_studio",     "tt_nav_lunahook_studio",     "IconHook",      ["tab_game_hooks", "tab_live_stream", "tab_dual_pipeline", "tab_regex_filters"]),
            new WorkspaceNavItem("upscale",     "nav_group_graphics",    "nav_upscale_screenshots", "tt_nav_upscale_screenshots", "IconUpscale",   ["tab_realtime_upscaler", "tab_screenshot_pipeline"], isFirstInGroup: true),
            new WorkspaceNavItem("keybinds",    "nav_group_graphics",    "nav_keybinds_vocab",      "tt_nav_keybinds_vocab",      "IconKeyboard",  ["tab_hotkeys_macros", "tab_target_word"]),
            new WorkspaceNavItem("logs",        "nav_group_system",      "nav_logs_history",        "tt_nav_logs_history",        "IconLogs",      [], isFirstInGroup: true),
            new WorkspaceNavItem("appearance",  "nav_group_system",      "nav_appearance_settings", "tt_nav_appearance_settings", "IconPalette",   ["tab_themes_colors", "tab_general_settings"]),
        ];

        Dashboard = new DashboardViewModel(Workspaces[0], store, host, SelectWorkspaceById);
        Translation = new TranslationViewModel(Workspaces[1], store, host);
        Overlays = new OverlaysViewModel(Workspaces[2], store, host);
        LunaHook = new LunaHookViewModel(Workspaces[3], store, host);
        Upscale = new UpscaleViewModel(Workspaces[4], store, host);
        Keybinds = new KeybindsViewModel(Workspaces[5], store, host);
        Logs = new LogsViewModel(Workspaces[6], store, host);
        Appearance = new AppearanceViewModel(Workspaces[7], store, host, restartBackendAction);
        SettingsSearch = new SettingsSearchViewModel(this, NavigateToWorkspaceTab, ClearSettingsSearch);

        _workspaceViewModels["dashboard"] = Dashboard;
        _workspaceViewModels["translation"] = Translation;
        _workspaceViewModels["overlays"] = Overlays;
        _workspaceViewModels["lunahook"] = LunaHook;
        _workspaceViewModels["upscale"] = Upscale;
        _workspaceViewModels["keybinds"] = Keybinds;
        _workspaceViewModels["logs"] = Logs;
        _workspaceViewModels["appearance"] = Appearance;

        _selectedWorkspace = Workspaces[0];
        _currentWorkspaceContent = ResolveContentForWorkspace(_selectedWorkspace);

        SelectWorkspaceCommand = new RelayCommand<string>(SelectWorkspaceById);
        ToggleSidebarCommand = new RelayCommand(() => IsSidebarCollapsed = !IsSidebarCollapsed);
        ToggleThemeBranchCommand = new RelayCommand(ToggleThemeBranch);
        ToggleLanguageCommand = new RelayCommand(ToggleLanguage);
        ToggleInputLockCommand = new AsyncRelayCommand(ToggleInputLockAsync);
        PurgeVramCommand = new AsyncRelayCommand(PurgeAllVramAsync);
        RestartBackendCommand = new AsyncRelayCommand(RestartBackendAsync);
        ClearSettingsSearchCommand = new RelayCommand(ClearSettingsSearch);

        Loc.Instance.PropertyChanged += OnLocalizationChanged;
        ThemeService.Instance.ThemeChanged += OnThemeChanged;
        Store.PropertyChanged += OnStorePropertyChanged;
    }

    public AppStateStore Store { get; }
    public ObservableCollection<WorkspaceNavItem> Workspaces { get; }
    public DashboardViewModel Dashboard { get; }
    public TranslationViewModel Translation { get; }
    public OverlaysViewModel Overlays { get; }
    public LunaHookViewModel LunaHook { get; }
    public UpscaleViewModel Upscale { get; }
    public KeybindsViewModel Keybinds { get; }
    public LogsViewModel Logs { get; }
    public AppearanceViewModel Appearance { get; }
    public SettingsSearchViewModel SettingsSearch { get; }

    public RelayCommand<string> SelectWorkspaceCommand { get; }
    public RelayCommand ToggleSidebarCommand { get; }
    public RelayCommand ToggleThemeBranchCommand { get; }
    public RelayCommand ToggleLanguageCommand { get; }
    public AsyncRelayCommand ToggleInputLockCommand { get; }
    public AsyncRelayCommand PurgeVramCommand { get; }
    public AsyncRelayCommand RestartBackendCommand { get; }
    public RelayCommand ClearSettingsSearchCommand { get; }

    public string SettingsSearchQuery
    {
        get => _settingsSearchQuery;
        set
        {
            string next = value ?? string.Empty;
            if (!SetProperty(ref _settingsSearchQuery, next))
            {
                return;
            }

            OnPropertyChanged(nameof(IsSearchingSettings));
            if (IsSearchingSettings)
            {
                SettingsSearch.UpdateQuery(next);
                CurrentWorkspaceContent = SettingsSearch;
            }
            else
            {
                SettingsSearch.UpdateQuery(string.Empty);
                CurrentWorkspaceContent = ResolveContentForWorkspace(_selectedWorkspace);
            }
        }
    }

    public bool IsSearchingSettings => !string.IsNullOrWhiteSpace(_settingsSearchQuery);

    public WorkspaceNavItem SelectedWorkspace
    {
        get => _selectedWorkspace;
        set
        {
            bool changed = SetProperty(ref _selectedWorkspace, value);
            if (value is null)
            {
                return;
            }

            if (IsSearchingSettings)
            {
                ClearSettingsSearch();
            }
            else if (changed)
            {
                CurrentWorkspaceContent = ResolveContentForWorkspace(value);
            }

            TriggerWorkspaceLazyLoad(value.Id);
        }
    }

    public object CurrentWorkspaceContent
    {
        get => _currentWorkspaceContent;
        private set => SetProperty(ref _currentWorkspaceContent, value);
    }

    public bool IsSidebarCollapsed
    {
        get => _isSidebarCollapsed;
        set
        {
            if (SetProperty(ref _isSidebarCollapsed, value))
            {
                OnPropertyChanged(nameof(SidebarWidth));
                OnPropertyChanged(nameof(SidebarToggleTooltip));
            }
        }
    }

    public GridLength SidebarWidth => new(_isSidebarCollapsed ? 68 : 246);

    public string SidebarToggleTooltip =>
        Loc.Instance[_isSidebarCollapsed ? "shell_sidebar_expand" : "shell_sidebar_collapse"];

    public string InputLockTooltip
    {
        get
        {
            string keyDisp = Loc.Instance.FormatKeyDisplayName(Store.GetGlobalBind("toggle_input_lock"));
            return Loc.Instance.Format(Store.InputLocked ? "sidebar_tt_unlock" : "sidebar_tt_lock", ("key", keyDisp));
        }
    }

    public bool IsLightTheme
    {
        get => _isLightTheme;
        private set => SetProperty(ref _isLightTheme, value);
    }

    public string LanguageChipText => Loc.Instance.CurrentLanguage.ToUpperInvariant();

    public void AttachOverlayManager(OverlayManager? overlayManager)
    {
        Dashboard.AttachOverlayManager(overlayManager);
        Translation.AttachOverlayManager(overlayManager);
        Overlays.AttachOverlayManager(overlayManager);
        LunaHook.AttachOverlayManager(overlayManager);
        Upscale.AttachOverlayManager(overlayManager);
        Keybinds.AttachOverlayManager(overlayManager);
        Logs.AttachOverlayManager(overlayManager);
        Appearance.AttachOverlayManager(overlayManager);
    }

    public void SelectWorkspaceById(string? id)
    {
        if (string.IsNullOrWhiteSpace(id))
        {
            return;
        }

        WorkspaceNavItem? match = Workspaces.FirstOrDefault(w => string.Equals(w.Id, id, StringComparison.OrdinalIgnoreCase));
        if (match is not null)
        {
            if (IsSearchingSettings)
            {
                _settingsSearchQuery = string.Empty;
                OnPropertyChanged(nameof(SettingsSearchQuery));
                OnPropertyChanged(nameof(IsSearchingSettings));
                SettingsSearch.UpdateQuery(string.Empty);
            }

            SelectedWorkspace = match;
            CurrentWorkspaceContent = ResolveContentForWorkspace(match);
        }
    }

    public void NavigateToWorkspaceTab(string workspaceId, int tabIndex)
    {
        WorkspaceNavItem? match = Workspaces.FirstOrDefault(w => string.Equals(w.Id, workspaceId, StringComparison.OrdinalIgnoreCase));
        if (match is null)
        {
            return;
        }

        if (match.HasTabs)
        {
            match.SelectedTabIndex = Math.Clamp(tabIndex, 0, Math.Max(0, match.TabKeys.Count - 1));
        }

        SelectWorkspaceById(match.Id);
    }

    public void ClearSettingsSearch()
    {
        SettingsSearchQuery = string.Empty;
    }

    private async Task RestartBackendAsync()
    {
        if (_restartBackendAction is not null)
        {
            await _restartBackendAction().ConfigureAwait(false);
        }
    }

    private object ResolveContentForWorkspace(WorkspaceNavItem item) =>
        _workspaceViewModels.TryGetValue(item.Id, out object? vm) ? vm : item;

    private void ToggleThemeBranch()
    {
        string nextBranch = ThemeService.Instance.Branch == "light" ? "dark" : "light";
        string nextPreset = nextBranch == "light" ? "default_light" : "default_dark";
        Store.SetThemeLocalAndSync(nextBranch, nextPreset);
    }

    private void ToggleLanguage()
    {
        string nextLang = Loc.Instance.CurrentLanguage == "tr" ? "en" : "tr";
        Store.SetLanguageLocalAndSync(nextLang);
    }

    private async Task ToggleInputLockAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("input.toggle_lock").ConfigureAwait(false);
        }
    }

    private async Task PurgeAllVramAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("vram.purge_all").ConfigureAwait(false);
        }
    }

    private void TriggerWorkspaceLazyLoad(string workspaceId)
    {
        if (string.Equals(workspaceId, "lunahook", StringComparison.OrdinalIgnoreCase))
        {
            _ = LunaHook.EnsureProcessesLoadedAsync();
        }
        else if (string.Equals(workspaceId, "upscale", StringComparison.OrdinalIgnoreCase))
        {
            _ = Upscale.EnsureWindowsLoadedAsync();
        }
    }

    private void OnStorePropertyChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(AppStateStore.InputLocked))
        {
            OnPropertyChanged(nameof(InputLockTooltip));
        }
        else if (e.PropertyName == nameof(AppStateStore.IsBackendReady) && Store.IsBackendReady)
        {
            TriggerWorkspaceLazyLoad(_selectedWorkspace.Id);
        }
    }

    private void OnLocalizationChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        foreach (WorkspaceNavItem item in Workspaces)
        {
            item.RefreshLocalizedStrings();
        }

        OnPropertyChanged(nameof(LanguageChipText));
        OnPropertyChanged(nameof(SidebarToggleTooltip));
        OnPropertyChanged(nameof(InputLockTooltip));
    }

    private void OnThemeChanged(object? sender, BabilDesktop.Shared.Theme.ThemePalette palette)
    {
        IsLightTheme = palette.IsLight;
    }

    public void Dispose()
    {
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
        ThemeService.Instance.ThemeChanged -= OnThemeChanged;
        Store.PropertyChanged -= OnStorePropertyChanged;
        SettingsSearch.Dispose();
        Dashboard.Dispose();
        Translation.Dispose();
        Overlays.Dispose();
        LunaHook.Dispose();
        Upscale.Dispose();
        Keybinds.Dispose();
        Logs.Dispose();
        Appearance.Dispose();
    }
}
