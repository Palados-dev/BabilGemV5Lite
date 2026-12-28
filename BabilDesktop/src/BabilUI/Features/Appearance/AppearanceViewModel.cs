using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Text.Json;
using System.Windows.Media;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilDesktop.Shared.Theme;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Appearance;

public sealed record PresetSwatchChip(Brush Fill, Brush Border);

public sealed class PresetCardItem : ObservableObject
{
    public PresetCardItem(
        ThemePresetInfo info,
        string title,
        string description,
        bool isActive,
        IReadOnlyList<Brush> swatchBrushes,
        RelayCommand<string> selectCommand,
        Brush? gradientBrush = null,
        Brush? swatchBorderBrush = null)
    {
        PresetId = info.PresetId;
        Title = title;
        Description = description;
        IsActive = isActive;
        SwatchBrushes = swatchBrushes;
        GradientBrush = gradientBrush ?? (swatchBrushes.Count > 3 ? swatchBrushes[3] : Brushes.MediumPurple);
        SwatchBorderBrush = swatchBorderBrush ?? Brushes.Gray;
        SwatchChips = swatchBrushes.Select(b => new PresetSwatchChip(b, SwatchBorderBrush)).ToList();
        SelectCommand = selectCommand;
    }

    public string PresetId { get; }
    public string Title { get; }
    public string Description { get; }
    public bool IsActive { get; }
    public Brush GradientBrush { get; }
    public Brush SwatchBorderBrush { get; }
    public IReadOnlyList<Brush> SwatchBrushes { get; }
    public IReadOnlyList<PresetSwatchChip> SwatchChips { get; }
    public RelayCommand<string> SelectCommand { get; }
}

public sealed class CuratedGradientItem
{
    public CuratedGradientItem(
        string id,
        string name,
        GradientSpec spec,
        Brush previewBrush,
        RelayCommand<string> selectCommand)
    {
        Id = id;
        Name = name;
        Spec = spec;
        PreviewBrush = previewBrush;
        SelectCommand = selectCommand;
    }

    public string Id { get; }
    public string Name { get; }
    public GradientSpec Spec { get; }
    public Brush PreviewBrush { get; }
    public RelayCommand<string> SelectCommand { get; }
}

public sealed class SavedThemeCardItem : ObservableObject
{
    public SavedThemeCardItem(
        SavedCustomTheme model,
        string branchBadgeText,
        bool isActive,
        Brush gradientBrush,
        IReadOnlyList<PresetSwatchChip> swatchChips,
        RelayCommand<string> selectCommand,
        RelayCommand<string> deleteCommand)
    {
        Id = model.Id;
        Name = model.Name;
        Branch = model.Branch;
        BranchBadgeText = branchBadgeText;
        IsActive = isActive;
        GradientBrush = gradientBrush;
        SwatchChips = swatchChips;
        SelectCommand = selectCommand;
        DeleteCommand = deleteCommand;
    }

    public string Id { get; }
    public string Name { get; }
    public string Branch { get; }
    public string BranchBadgeText { get; }
    public bool IsActive { get; }
    public Brush GradientBrush { get; }
    public IReadOnlyList<PresetSwatchChip> SwatchChips { get; }
    public RelayCommand<string> SelectCommand { get; }
    public RelayCommand<string> DeleteCommand { get; }
}

public sealed class TokenSwatchItem : ObservableObject
{
    private string _hexColor;

    public TokenSwatchItem(string tokenKey, string label, string hexColor)
    {
        TokenKey = tokenKey;
        Label = label;
        _hexColor = hexColor;
    }

    public string TokenKey { get; }
    public string Label { get; }

    public string HexColor
    {
        get => _hexColor;
        set => SetProperty(ref _hexColor, value);
    }
}

/// <summary>
/// ViewModel for Appearance & Settings: 20 theme presets, 16 live color tokens, TR/EN UI, and general controls.
/// </summary>
public sealed class AppearanceViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private readonly Func<Task<bool>>? _restartBackendAction;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;

    private ThemePalette? _previewSnapshotPalette;
    private string? _previewSnapshotBranch;
    private Dictionary<string, string>? _previewSnapshotCustomColors;
    private string _newSavedThemeName = string.Empty;
    private string? _lastSavedThemeId;

    private bool _isDarkBranch = true;
    private string _branchDescription = string.Empty;
    private string _selectedLanguageCode = "tr";
    private bool _enableMouseWheelAdjust;
    private double _notificationDelay = 1.5;

    private string _gradientStartHex = "#7c5cfc";
    private string _gradientMidHex = "#5b8def";
    private string _gradientEndHex = "#38bdf8";
    private string _sliderHandleHex = "#38bdf8";
    private string _gradientMode = "3stop";
    private double _gradientAngle;
    private double _sampleSliderValue = 62.0;

    public AppearanceViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null,
        Func<Task<bool>>? restartBackendAction = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;
        _restartBackendAction = restartBackendAction;

        SelectDarkBranchCommand = new RelayCommand(() => SwitchBranch("dark"));
        SelectLightBranchCommand = new RelayCommand(() => SwitchBranch("light"));
        SelectPresetCommand = new RelayCommand<string>(SelectPreset);
        SaveNewCustomThemeCommand = new RelayCommand(SaveNewCustomTheme);
        UpdateActiveSavedThemeCommand = new RelayCommand(UpdateActiveSavedTheme);
        DeleteSavedThemeCommand = new RelayCommand<string>(DeleteSavedTheme);
        SelectGradientModeCommand = new RelayCommand<string>(SetGradientMode);
        SelectGradientAngleCommand = new RelayCommand<string>(SetGradientAngle);
        ApplyCuratedGradientCommand = new RelayCommand<string>(ApplyCuratedGradient);
        ResetBranchColorsCommand = new AsyncRelayCommand(ResetBranchColorsAsync);
        FactoryResetThemeCommand = new AsyncRelayCommand(FactoryResetThemeAsync);
        TestToastCommand = new RelayCommand(TriggerTestToast);
        PurgeAllVramCommand = new AsyncRelayCommand(PurgeAllVramAsync);
        RestartBackendCommand = new AsyncRelayCommand(RestartBackendAsync);

        Store.ConfigSynced += OnStoreConfigSynced;
        Store.PropertyChanged += OnStorePropertyChanged;
        ThemeService.Instance.ThemeChanged += OnThemeServiceChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public ObservableCollection<PresetCardItem> Presets { get; } = [];
    public ObservableCollection<SavedThemeCardItem> SavedThemeCards { get; } = [];
    public ObservableCollection<CuratedGradientItem> CuratedGradients { get; } = [];
    public ObservableCollection<TokenSwatchItem> Tokens { get; } = [];
    public ObservableCollection<SelectOption> LanguageOptions { get; } = [];

    public RelayCommand SelectDarkBranchCommand { get; }
    public RelayCommand SelectLightBranchCommand { get; }
    public RelayCommand<string> SelectPresetCommand { get; }
    public RelayCommand SaveNewCustomThemeCommand { get; }
    public RelayCommand UpdateActiveSavedThemeCommand { get; }
    public RelayCommand<string> DeleteSavedThemeCommand { get; }
    public RelayCommand<string> SelectGradientModeCommand { get; }
    public RelayCommand<string> SelectGradientAngleCommand { get; }
    public RelayCommand<string> ApplyCuratedGradientCommand { get; }
    public AsyncRelayCommand ResetBranchColorsCommand { get; }
    public AsyncRelayCommand FactoryResetThemeCommand { get; }
    public RelayCommand TestToastCommand { get; }
    public AsyncRelayCommand PurgeAllVramCommand { get; }
    public AsyncRelayCommand RestartBackendCommand { get; }
    public bool CanRestartBackend => _restartBackendAction is not null || _host is not null;

    public bool IsDarkBranch
    {
        get => _isDarkBranch;
        private set
        {
            if (SetProperty(ref _isDarkBranch, value))
            {
                OnPropertyChanged(nameof(IsLightBranch));
            }
        }
    }

    public bool IsLightBranch => !_isDarkBranch;

    public string BranchDescription
    {
        get => _branchDescription;
        private set => SetProperty(ref _branchDescription, value);
    }

    public string SelectedLanguageCode
    {
        get => _selectedLanguageCode;
        set
        {
            if (SetProperty(ref _selectedLanguageCode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.SetLanguageLocalAndSync(value);
            }
        }
    }

    public bool EnableMouseWheelAdjust
    {
        get => _enableMouseWheelAdjust;
        set
        {
            if (SetProperty(ref _enableMouseWheelAdjust, value) && !_isSyncing)
            {
                Store.EnableMouseWheelAdjust = value;
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["enable_mouse_wheel_adjust"] = value });
            }
        }
    }

    public double NotificationDelay
    {
        get => _notificationDelay;
        set
        {
            double rounded = Math.Round(Math.Clamp(value, 0.5, 5.0), 1);
            if (SetProperty(ref _notificationDelay, rounded))
            {
                OnPropertyChanged(nameof(NotificationDelayDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["notification_overlay_delay"] = rounded });
                }
            }
        }
    }

    public string NotificationDelayDisplay => $"{_notificationDelay:0.0} s";

    public string BackendStatusText
    {
        get
        {
            if (Store.IsBackendRecovering)
            {
                return Loc.Instance["shell_status_backend_restarting"];
            }

            if (Store.BackendRecoveryFailed)
            {
                return Loc.Instance["shell_status_backend_error"];
            }

            return Loc.Instance[Store.IsBackendReady ? "shell_status_backend_ready" : "shell_status_backend_connecting"];
        }
    }

    public string GradientStartHex
    {
        get => _gradientStartHex;
        set => SetProperty(ref _gradientStartHex, value);
    }

    public string GradientMidHex
    {
        get => _gradientMidHex;
        set => SetProperty(ref _gradientMidHex, value);
    }

    public string GradientEndHex
    {
        get => _gradientEndHex;
        set => SetProperty(ref _gradientEndHex, value);
    }

    public string SliderHandleHex
    {
        get => _sliderHandleHex;
        set => SetProperty(ref _sliderHandleHex, value);
    }

    public bool IsTwoStopGradient => string.Equals(_gradientMode, "2stop", StringComparison.OrdinalIgnoreCase);
    public bool IsThreeStopGradient => !IsTwoStopGradient;

    public bool IsAngle0 => Math.Abs(_gradientAngle) < 1.0;
    public bool IsAngle45 => Math.Abs(_gradientAngle - 45.0) < 1.0;
    public bool IsAngle90 => Math.Abs(_gradientAngle - 90.0) < 1.0;
    public bool IsAngle135 => Math.Abs(_gradientAngle - 135.0) < 1.0;

    public double SampleSliderValue
    {
        get => _sampleSliderValue;
        set => SetProperty(ref _sampleSliderValue, value);
    }

    public string NewSavedThemeName
    {
        get => _newSavedThemeName;
        set => SetProperty(ref _newSavedThemeName, value ?? string.Empty);
    }

    public bool HasSavedThemes => SavedThemeCards.Count > 0;
    public bool CanUpdateSavedTheme => ResolveEditableSavedTheme() is not null;
    public string UpdateSavedThemeButtonText =>
        ResolveEditableSavedTheme() is { } t
            ? Loc.Instance.Format("btn_saved_theme_update", ("name", t.Name))
            : Loc.Instance["btn_saved_theme_save"];

    public bool AutoColorHarmonyEnabled
    {
        get => Store.ThemeAutoHarmony;
        set
        {
            if (Store.ThemeAutoHarmony != value)
            {
                Store.ThemeAutoHarmony = value;
                OnPropertyChanged(nameof(AutoColorHarmonyEnabled));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["theme_auto_harmony"] = value });
                }
            }
        }
    }

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void SwitchBranch(string branch)
    {
        string normalized = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
        if (string.Equals(ThemeService.Instance.Branch, normalized, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        string defaultPreset = normalized == "light" ? "default_light" : "default_dark";
        Store.SetThemeLocalAndSync(normalized, defaultPreset);
    }

    public void SelectPreset(string? presetId)
    {
        if (string.IsNullOrWhiteSpace(presetId))
        {
            return;
        }

        _lastSavedThemeId = ThemeService.Instance.FindSavedTheme(presetId)?.Id;
        Store.SetThemeLocalAndSync(ThemeService.Instance.Branch, presetId);
    }

    private SavedCustomTheme? ResolveEditableSavedTheme()
    {
        string activeId = ThemeService.Instance.CurrentPalette.Preset;
        if (ThemeService.Instance.FindSavedTheme(activeId) is { } activeSaved)
        {
            return activeSaved;
        }

        return !string.IsNullOrWhiteSpace(_lastSavedThemeId)
            ? ThemeService.Instance.FindSavedTheme(_lastSavedThemeId)
            : null;
    }

    public void SaveNewCustomTheme()
    {
        string rawName = (NewSavedThemeName ?? string.Empty).Trim();
        List<SavedCustomTheme> existing = Store.SavedCustomThemes.Select(t => t.Clone()).ToList();
        if (string.IsNullOrWhiteSpace(rawName))
        {
            rawName = Loc.Instance.Format("lbl_saved_theme_default_name", ("num", existing.Count + 1));
        }

        ThemePalette active = ThemeService.Instance.CurrentPalette;
        string id = $"saved_{Guid.NewGuid().ToString("N")[..10]}";
        var created = new SavedCustomTheme
        {
            Id = id,
            Name = rawName,
            Branch = active.Branch,
            Colors = active.ToFullCustomDictionary(),
        };

        existing.Add(created);
        _lastSavedThemeId = id;
        NewSavedThemeName = string.Empty;
        Store.SaveCustomThemesLocalAndSync(existing, active.Branch, id);
        _overlayManager?.ShowToast(Loc.Instance.Format("toast_theme_saved", ("name", rawName)), Store.NotificationOverlayDelay);
    }

    public void UpdateActiveSavedTheme()
    {
        SavedCustomTheme? target = ResolveEditableSavedTheme();
        if (target is null)
        {
            return;
        }

        ThemePalette active = ThemeService.Instance.CurrentPalette;
        List<SavedCustomTheme> updated = Store.SavedCustomThemes.Select(t => t.Clone()).ToList();
        SavedCustomTheme? item = updated.FirstOrDefault(t => string.Equals(t.Id, target.Id, StringComparison.OrdinalIgnoreCase));
        if (item is null)
        {
            return;
        }

        item.Branch = active.Branch;
        item.Colors = active.ToFullCustomDictionary();
        _lastSavedThemeId = item.Id;
        Store.SaveCustomThemesLocalAndSync(updated, item.Branch, item.Id);
        _overlayManager?.ShowToast(Loc.Instance.Format("toast_theme_updated", ("name", item.Name)), Store.NotificationOverlayDelay);
    }

    public void DeleteSavedTheme(string? themeId)
    {
        if (string.IsNullOrWhiteSpace(themeId))
        {
            return;
        }

        List<SavedCustomTheme> updated = Store.SavedCustomThemes.Select(t => t.Clone()).ToList();
        int idx = updated.FindIndex(t => string.Equals(t.Id, themeId, StringComparison.OrdinalIgnoreCase));
        if (idx < 0)
        {
            return;
        }

        string removedName = updated[idx].Name;
        bool wasActive = string.Equals(ThemeService.Instance.PresetId, updated[idx].Id, StringComparison.OrdinalIgnoreCase);
        updated.RemoveAt(idx);
        if (string.Equals(_lastSavedThemeId, themeId, StringComparison.OrdinalIgnoreCase))
        {
            _lastSavedThemeId = null;
        }

        if (wasActive)
        {
            string fallbackBranch = ThemeService.Instance.Branch;
            string fallbackPreset = fallbackBranch == "light" ? "default_light" : "default_dark";
            Store.SaveCustomThemesLocalAndSync(updated, fallbackBranch, fallbackPreset);
        }
        else
        {
            Store.SaveCustomThemesLocalAndSync(updated);
        }

        _overlayManager?.ShowToast(Loc.Instance.Format("toast_theme_deleted", ("name", removedName)), Store.NotificationOverlayDelay);
    }

    public void BeginTokenPreview()
    {
        if (_previewSnapshotPalette is not null)
        {
            return;
        }

        _previewSnapshotPalette = ThemeService.Instance.CurrentPalette;
        _previewSnapshotBranch = ThemeService.Instance.Branch;
        IReadOnlyDictionary<string, string> src = ThemeService.Instance.CurrentPalette.IsLight
            ? ThemeService.Instance.CustomLightColors
            : ThemeService.Instance.CustomDarkColors;
        _previewSnapshotCustomColors = new Dictionary<string, string>(src, StringComparer.OrdinalIgnoreCase);
    }

    public void PreviewTokenColor(string tokenKey, string hexColor)
    {
        BeginTokenPreview();
        ApplyTokenChangeInternal(tokenKey, hexColor);
        SyncDisplayedTokenHexesInPlace(ThemeService.Instance.CurrentPalette);
    }

    public void CommitTokenColor(string tokenKey, string hexColor)
    {
        _previewSnapshotPalette = null;
        _previewSnapshotBranch = null;
        _previewSnapshotCustomColors = null;

        ApplyTokenChangeInternal(tokenKey, hexColor);
        CommitCurrentCustomMapToStore();
    }

    private void ApplyTokenChangeInternal(string tokenKey, string hexColor)
    {
        if (AutoColorHarmonyEnabled && ThemePalette.TryParseHex(hexColor, out Color parsed))
        {
            ThemePalette cur = ThemeService.Instance.CurrentPalette;
            Dictionary<string, string> harmonized = ColorHarmonyEngine.ApplyHarmony(
                tokenKey,
                parsed,
                cur.ToFullCustomDictionary(),
                cur.IsLight);
            ThemeService.Instance.ApplyCustomColorsMapPreview(harmonized);
            return;
        }

        ThemeService.Instance.ApplyCustomTokenPreview(tokenKey, hexColor);
    }

    private void SyncDisplayedTokenHexesInPlace(ThemePalette palette)
    {
        foreach (TokenSwatchItem item in Tokens)
        {
            string updatedHex = ThemePalette.ToHex(palette.GetTokenColor(item.TokenKey)).ToLowerInvariant();
            if (!string.Equals(item.HexColor, updatedHex, StringComparison.OrdinalIgnoreCase))
            {
                item.HexColor = updatedHex;
            }
        }

        GradientStartHex = ThemePalette.ToHex(palette.EffectiveGradientStart).ToLowerInvariant();
        GradientMidHex = ThemePalette.ToHex(palette.EffectiveGradientMid).ToLowerInvariant();
        GradientEndHex = ThemePalette.ToHex(palette.EffectiveGradientEnd).ToLowerInvariant();
        SliderHandleHex = ThemePalette.ToHex(palette.EffectiveSliderHandle).ToLowerInvariant();
    }

    public void SetGradientMode(string? mode)
    {
        string normalized = string.Equals(mode, "2stop", StringComparison.OrdinalIgnoreCase) ? "2stop" : "3stop";
        ThemeService.Instance.ApplyCustomGradientPreview(gradMode: normalized);
        CommitCurrentCustomMapToStore();
    }

    public void SetGradientAngle(string? angleText)
    {
        if (!double.TryParse(angleText, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double angle))
        {
            return;
        }

        ThemeService.Instance.ApplyCustomGradientPreview(gradAngle: angle);
        CommitCurrentCustomMapToStore();
    }

    public void ApplyCuratedGradient(string? gradientId)
    {
        if (string.IsNullOrWhiteSpace(gradientId))
        {
            return;
        }

        GradientPresetInfo? item = ThemePresets.CuratedGradients
            .FirstOrDefault(g => string.Equals(g.Id, gradientId, StringComparison.OrdinalIgnoreCase));
        if (item is null)
        {
            return;
        }

        if (AutoColorHarmonyEnabled)
        {
            ThemePalette cur = ThemeService.Instance.CurrentPalette;
            Dictionary<string, string> harmonized = ColorHarmonyEngine.ApplyGradientPresetHarmony(
                item.Spec,
                cur.ToFullCustomDictionary(),
                cur.IsLight);
            ThemeService.Instance.ApplyCustomColorsMapPreview(harmonized);
        }
        else
        {
            GradientSpec s = item.Spec;
            ThemeService.Instance.ApplyCustomGradientPreview(
                gradStartHex: s.StartHex,
                gradMidHex: s.MidHex,
                gradEndHex: s.EndHex,
                gradMode: s.Mode,
                gradAngle: s.Angle,
                handleHex: s.HandleHex ?? s.EndHex);
        }

        CommitCurrentCustomMapToStore();
    }

    private void CommitCurrentCustomMapToStore()
    {
        bool isLight = ThemeService.Instance.CurrentPalette.IsLight;
        string customPreset = isLight ? "custom_light" : "custom_dark";
        string mapKey = isLight ? "custom_light_colors" : "custom_dark_colors";
        IReadOnlyDictionary<string, string> customMap = isLight
            ? ThemeService.Instance.CustomLightColors
            : ThemeService.Instance.CustomDarkColors;

        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["theme_branch"] = ThemeService.Instance.Branch,
            ["theme_preset"] = customPreset,
            [mapKey] = new Dictionary<string, string>(customMap, StringComparer.OrdinalIgnoreCase)
        });
    }

    public void CancelTokenPreview()
    {
        if (_previewSnapshotPalette is null)
        {
            return;
        }

        ThemePalette snapPalette = _previewSnapshotPalette;
        string snapBranch = _previewSnapshotBranch ?? snapPalette.Branch;
        Dictionary<string, string>? snapCustom = _previewSnapshotCustomColors;

        _previewSnapshotPalette = null;
        _previewSnapshotBranch = null;
        _previewSnapshotCustomColors = null;

        ThemeService.Instance.RestoreCustomColorsSnapshot(snapBranch, snapCustom);
        ThemeService.Instance.RevertPreview(snapPalette);
        RebuildTokens();
    }

    private async Task ResetBranchColorsAsync()
    {
        string branch = ThemeService.Instance.Branch;
        ThemeService.Instance.ResetCustomColorsForBranch(branch);
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                JsonElement data = await _host.SendRequestAsync("config.reset_theme", new { scope = "branch", branch });
                if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("config", out JsonElement cfg))
                {
                    Store.ApplyConfigDictionary(cfg);
                }
            }
            catch
            {
                // Ignore transient IPC failure; local reset already applied.
            }
        }
        else
        {
            string mapKey = branch == "light" ? "custom_light_colors" : "custom_dark_colors";
            string defPreset = branch == "light" ? "default_light" : "default_dark";
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
            {
                ["theme_preset"] = defPreset,
                [mapKey] = new Dictionary<string, string>()
            }, sendToBackend: false);
        }
    }

    private async Task FactoryResetThemeAsync()
    {
        ThemeService.Instance.ResetAllToFactoryDefault();
        if (_host is not null && _host.IsRunning)
        {
            try
            {
                JsonElement data = await _host.SendRequestAsync("config.reset_theme", new { scope = "all" });
                if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("config", out JsonElement cfg))
                {
                    Store.ApplyConfigDictionary(cfg);
                }
            }
            catch
            {
                // Ignore transient IPC failure; local factory reset already applied.
            }
        }
        else
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
            {
                ["theme_branch"] = "dark",
                ["theme_preset"] = "default_dark",
                ["custom_dark_colors"] = new Dictionary<string, string>(),
                ["custom_light_colors"] = new Dictionary<string, string>()
            }, sendToBackend: false);
        }

        _overlayManager?.ShowToast(Loc.Instance["toast_default_dark_restored"], Store.NotificationOverlayDelay);
    }

    private void TriggerTestToast()
    {
        _overlayManager?.ShowToast(Loc.Instance["lbl_test_toast_sample"], NotificationDelay);
    }

    private async Task PurgeAllVramAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("vram.purge_all").ConfigureAwait(false);
        }
    }

    private async Task RestartBackendAsync()
    {
        if (_restartBackendAction is not null)
        {
            await _restartBackendAction().ConfigureAwait(false);
        }
    }

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            ThemePalette active = ThemeService.Instance.CurrentPalette;
            IsDarkBranch = !active.IsLight;
            BranchDescription = Loc.Instance[IsDarkBranch ? "branch_dark_desc" : "branch_light_desc"];

            LanguageOptions.Clear();
            LanguageOptions.Add(new("tr", "TR — Türkçe"));
            LanguageOptions.Add(new("en", "EN — English"));
            SelectedLanguageCode = Store.AppLanguage;
            EnableMouseWheelAdjust = Store.EnableMouseWheelAdjust;
            NotificationDelay = Store.NotificationOverlayDelay;

            RebuildPresets();
            RebuildSavedThemes(active);
            RebuildGradientStudio(active);
            RebuildTokens();
            OnPropertyChanged(nameof(AutoColorHarmonyEnabled));
            OnPropertyChanged(nameof(BackendStatusText));
        }
        finally
        {
            _isSyncing = false;
        }
    }

    private static (List<PresetSwatchChip> Swatches, Brush GradientBrush, Brush BorderBrush) BuildPaletteVisuals(ThemePalette resolved)
    {
        string[] swatchKeys = ["bg", "card", "border", "accent", "green", "text"];
        var borderBrush = new SolidColorBrush(resolved.BorderLight);
        borderBrush.Freeze();

        var chips = new List<PresetSwatchChip>(swatchKeys.Length);
        foreach (string sk in swatchKeys)
        {
            var brush = new SolidColorBrush(resolved.GetTokenColor(sk));
            brush.Freeze();
            chips.Add(new PresetSwatchChip(brush, borderBrush));
        }

        Brush gradBrush = resolved.CreateAccentGradientBrush(overrideAngle: 0.0);
        return (chips, gradBrush, borderBrush);
    }

    private void RebuildPresets()
    {
        Presets.Clear();
        ThemePalette current = ThemeService.Instance.CurrentPalette;
        string branch = current.Branch;
        IReadOnlyDictionary<string, string> custom = current.IsLight
            ? ThemeService.Instance.CustomLightColors
            : ThemeService.Instance.CustomDarkColors;

        foreach (ThemePresetInfo info in ThemePresets.GetByBranch(branch))
        {
            ThemePalette resolved = ThemePresets.Resolve(branch, info.PresetId, custom);
            (List<PresetSwatchChip> chips, Brush gradBrush, Brush borderBrush) = BuildPaletteVisuals(resolved);
            var brushes = chips.Select(c => c.Fill).ToList();

            bool isActive = string.Equals(info.PresetId, current.Preset, StringComparison.OrdinalIgnoreCase);
            Presets.Add(new PresetCardItem(
                info,
                Loc.Instance[info.NameKey],
                Loc.Instance[info.DescKey],
                isActive,
                brushes,
                SelectPresetCommand,
                gradBrush,
                borderBrush));
        }
    }

    private void RebuildSavedThemes(ThemePalette current)
    {
        SavedThemeCards.Clear();
        foreach (SavedCustomTheme saved in Store.SavedCustomThemes)
        {
            string br = string.Equals(saved.Branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
            ThemePalette resolved = ThemePalette.FromDictionary(br, saved.Id, saved.Colors, ThemePresets.GetDefaultForBranch(br));
            (List<PresetSwatchChip> chips, Brush gradBrush, _) = BuildPaletteVisuals(resolved);

            bool isActive = string.Equals(saved.Id, current.Preset, StringComparison.OrdinalIgnoreCase);
            if (isActive)
            {
                _lastSavedThemeId = saved.Id;
            }

            string badgeText = Loc.Instance[br == "light" ? "lbl_branch_short_light" : "lbl_branch_short_dark"];
            SavedThemeCards.Add(new SavedThemeCardItem(
                saved,
                badgeText,
                isActive,
                gradBrush,
                chips,
                SelectPresetCommand,
                DeleteSavedThemeCommand));
        }

        OnPropertyChanged(nameof(HasSavedThemes));
        OnPropertyChanged(nameof(CanUpdateSavedTheme));
        OnPropertyChanged(nameof(UpdateSavedThemeButtonText));
    }

    private void RebuildGradientStudio(ThemePalette active)
    {
        GradientStartHex = ThemePalette.ToHex(active.EffectiveGradientStart).ToLowerInvariant();
        GradientMidHex = ThemePalette.ToHex(active.EffectiveGradientMid).ToLowerInvariant();
        GradientEndHex = ThemePalette.ToHex(active.EffectiveGradientEnd).ToLowerInvariant();
        SliderHandleHex = ThemePalette.ToHex(active.EffectiveSliderHandle).ToLowerInvariant();

        _gradientMode = active.NormalizedGradientMode;
        _gradientAngle = active.NormalizedGradientAngle;
        OnPropertyChanged(nameof(IsTwoStopGradient));
        OnPropertyChanged(nameof(IsThreeStopGradient));
        OnPropertyChanged(nameof(IsAngle0));
        OnPropertyChanged(nameof(IsAngle45));
        OnPropertyChanged(nameof(IsAngle90));
        OnPropertyChanged(nameof(IsAngle135));

        CuratedGradients.Clear();
        foreach (GradientPresetInfo g in ThemePresets.CuratedGradients)
        {
            Color s = ThemePalette.TryParseHex(g.Spec.StartHex, out Color cs) ? cs : Colors.MediumPurple;
            Color m = ThemePalette.TryParseHex(g.Spec.MidHex, out Color cm) ? cm : Colors.MediumSlateBlue;
            Color e = ThemePalette.TryParseHex(g.Spec.EndHex, out Color ce) ? ce : Colors.DeepSkyBlue;
            LinearGradientBrush preview = ThemePalette.CreateGradientBrush(s, m, e, g.Spec.Mode, 0.0);
            CuratedGradients.Add(new CuratedGradientItem(
                g.Id,
                Loc.Instance[g.NameKey],
                g.Spec,
                preview,
                ApplyCuratedGradientCommand));
        }
    }

    private void RebuildTokens()
    {
        ThemePalette current = ThemeService.Instance.CurrentPalette;
        Tokens.Clear();
        foreach (string key in ThemePresets.TokenKeys)
        {
            string hex = ThemePalette.ToHex(current.GetTokenColor(key)).ToLowerInvariant();
            Tokens.Add(new TokenSwatchItem(key, Loc.Instance[$"token_{key}"], hex));
        }
    }

    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(RefreshAll);

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AppStateStore.IsBackendReady)
            or nameof(AppStateStore.IsBackendRecovering)
            or nameof(AppStateStore.BackendRecoveryFailed)
            or nameof(AppStateStore.VersionText))
        {
            DispatchUi(() => OnPropertyChanged(nameof(BackendStatusText)));
        }
    }

    private void OnThemeServiceChanged(object? sender, ThemePalette palette)
    {
        // Avoid rebuilding the TokenSwatchItem collection mid-drag while the HSV popup is open.
        if (_previewSnapshotPalette is null)
        {
            DispatchUi(RefreshAll);
        }
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RefreshAll);

    private static void DispatchUi(Action action)
    {
        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
            return;
        }

        action();
    }

    public void Dispose()
    {
        Store.ConfigSynced -= OnStoreConfigSynced;
        Store.PropertyChanged -= OnStorePropertyChanged;
        ThemeService.Instance.ThemeChanged -= OnThemeServiceChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
