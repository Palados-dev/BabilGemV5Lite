using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Windows;
using System.Windows.Threading;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Keybinds;

public sealed class KeybindRowItem : ObservableObject
{
    private readonly Action<KeybindRowItem> _onRecord;
    private readonly Action<KeybindRowItem> _onClear;
    private string _rawKey = string.Empty;
    private string _displayKey = string.Empty;
    private string _title = string.Empty;
    private string _description = string.Empty;
    private bool _isRecording;

    public KeybindRowItem(
        string action,
        string rawKey,
        Action<KeybindRowItem> onRecord,
        Action<KeybindRowItem> onClear)
    {
        Action = action;
        _onRecord = onRecord;
        _onClear = onClear;
        RecordCommand = new RelayCommand(() => _onRecord(this));
        ClearCommand = new RelayCommand(() => _onClear(this));
        SetKey(rawKey);
        RefreshLocalization();
    }

    public string Action { get; }
    public RelayCommand RecordCommand { get; }
    public RelayCommand ClearCommand { get; }

    public string Title
    {
        get => _title;
        private set => SetProperty(ref _title, value);
    }

    public string Description
    {
        get => _description;
        private set => SetProperty(ref _description, value);
    }

    public string RawKey => _rawKey;

    public string DisplayKey
    {
        get => _displayKey;
        private set => SetProperty(ref _displayKey, value);
    }

    public bool IsRecording
    {
        get => _isRecording;
        set => SetProperty(ref _isRecording, value);
    }

    public void SetKey(string rawKey)
    {
        _rawKey = rawKey ?? string.Empty;
        DisplayKey = string.IsNullOrWhiteSpace(_rawKey) ? string.Empty : Loc.Instance.FormatKeyDisplayName(_rawKey);
    }

    public void RefreshLocalization()
    {
        Title = Loc.Instance[$"action_{Action}"];
        Description = Loc.Instance[$"action_{Action}_desc"];
        SetKey(_rawKey);
    }
}

public sealed class MacroRowItem : ObservableObject
{
    private readonly Action<int, string> _onRecord;
    private readonly Action<int> _onDelete;
    private string _triggerRaw = string.Empty;
    private string _targetRaw = string.Empty;
    private string _triggerDisplay = string.Empty;
    private string _targetDisplay = string.Empty;
    private bool _isRecordingTrigger;
    private bool _isRecordingTarget;

    public MacroRowItem(
        int index,
        string triggerRaw,
        string targetRaw,
        Action<int, string> onRecord,
        Action<int> onDelete)
    {
        Index = index;
        _onRecord = onRecord;
        _onDelete = onDelete;
        RecordTriggerCommand = new RelayCommand(() => _onRecord(Index, "trigger"));
        RecordTargetCommand = new RelayCommand(() => _onRecord(Index, "target"));
        DeleteCommand = new RelayCommand(() => _onDelete(Index));
        UpdateKeys(triggerRaw, targetRaw);
    }

    public int Index { get; }
    public RelayCommand RecordTriggerCommand { get; }
    public RelayCommand RecordTargetCommand { get; }
    public RelayCommand DeleteCommand { get; }

    public string TriggerRaw => _triggerRaw;
    public string TargetRaw => _targetRaw;

    public string TriggerDisplay
    {
        get => _triggerDisplay;
        private set => SetProperty(ref _triggerDisplay, value);
    }

    public string TargetDisplay
    {
        get => _targetDisplay;
        private set => SetProperty(ref _targetDisplay, value);
    }

    public bool IsRecordingTrigger
    {
        get => _isRecordingTrigger;
        set => SetProperty(ref _isRecordingTrigger, value);
    }

    public bool IsRecordingTarget
    {
        get => _isRecordingTarget;
        set => SetProperty(ref _isRecordingTarget, value);
    }

    public void UpdateKeys(string trigger, string target)
    {
        _triggerRaw = trigger ?? string.Empty;
        _targetRaw = target ?? string.Empty;
        TriggerDisplay = string.IsNullOrWhiteSpace(_triggerRaw)
            ? Loc.Instance["btn_trigger"]
            : Loc.Instance.FormatKeyDisplayName(_triggerRaw);
        TargetDisplay = string.IsNullOrWhiteSpace(_targetRaw)
            ? Loc.Instance["btn_target"]
            : Loc.Instance.FormatKeyDisplayName(_targetRaw);
    }
}

public sealed class ExcludedKeyChipItem : ObservableObject
{
    private readonly Action<int> _onRebind;
    private readonly Action<int> _onRemove;
    private string _displayKey = string.Empty;
    private bool _isRecording;

    public ExcludedKeyChipItem(
        int index,
        string rawKey,
        Action<int> onRebind,
        Action<int> onRemove)
    {
        Index = index;
        RawKey = rawKey;
        _onRebind = onRebind;
        _onRemove = onRemove;
        RebindCommand = new RelayCommand(() => _onRebind(Index));
        RemoveCommand = new RelayCommand(() => _onRemove(Index));
        RefreshLocalization();
    }

    public int Index { get; }
    public string RawKey { get; }
    public RelayCommand RebindCommand { get; }
    public RelayCommand RemoveCommand { get; }

    public string DisplayKey
    {
        get => _displayKey;
        private set => SetProperty(ref _displayKey, value);
    }

    public bool IsRecording
    {
        get => _isRecording;
        set => SetProperty(ref _isRecording, value);
    }

    public void RefreshLocalization() =>
        DisplayKey = Loc.Instance.FormatKeyDisplayName(RawKey);
}

/// <summary>
/// ViewModel for Keybinds & Vocabulary workspace (global/profile hotkeys, macros, target word learning).
/// </summary>
public sealed class KeybindsViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;
    private string _activeCaptureToken = string.Empty;

    private string _profileBindsTitle = string.Empty;
    private string _macrosCardTitle = string.Empty;
    private bool _wordLearningEnabled;
    private bool _blockKeyboard;
    private double _wordLearningInterval = 5.0;
    private double _wordOverlayDelay = 1.5;

    public KeybindsViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        CancelCaptureCommand = new AsyncRelayCommand(CancelCaptureAsync);
        AddMacroCommand = new RelayCommand(AddMacro);
        AddExcludedKeyCommand = new AsyncRelayCommand(StartAddExcludedKeyAsync);
        ResetWasdCommand = new RelayCommand(ResetExcludedKeysToWasd);

        Store.ConfigSynced += OnStoreConfigSynced;
        Store.KeybindCaptured += OnKeybindCaptured;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public ObservableCollection<KeybindRowItem> GlobalBindRows { get; } = [];
    public ObservableCollection<KeybindRowItem> ProfileBindRows { get; } = [];
    public ObservableCollection<MacroRowItem> MacroRows { get; } = [];
    public ObservableCollection<ExcludedKeyChipItem> ExcludedKeyChips { get; } = [];

    public AsyncRelayCommand CancelCaptureCommand { get; }
    public RelayCommand AddMacroCommand { get; }
    public AsyncRelayCommand AddExcludedKeyCommand { get; }
    public RelayCommand ResetWasdCommand { get; }

    public bool IsCapturing => !string.IsNullOrEmpty(_activeCaptureToken);

    public string ProfileBindsTitle
    {
        get => _profileBindsTitle;
        private set => SetProperty(ref _profileBindsTitle, value);
    }

    public string MacrosCardTitle
    {
        get => _macrosCardTitle;
        private set => SetProperty(ref _macrosCardTitle, value);
    }

    public bool HasMacros => MacroRows.Count > 0;
    public bool HasExcludedKeys => ExcludedKeyChips.Count > 0;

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

    public bool BlockKeyboard
    {
        get => _blockKeyboard;
        set
        {
            if (SetProperty(ref _blockKeyboard, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                {
                    ["target_word_block_keyboard"] = value
                });
            }
        }
    }

    public double WordLearningInterval
    {
        get => _wordLearningInterval;
        set
        {
            double clamped = Math.Round(Math.Clamp(value, 1.0, 10.0), 1);
            if (SetProperty(ref _wordLearningInterval, clamped))
            {
                OnPropertyChanged(nameof(WordLearningIntervalDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                    {
                        ["word_learning_interval"] = clamped
                    });
                }
            }
        }
    }

    public string WordLearningIntervalDisplay => $"{WordLearningInterval:0.0} s";

    public double WordOverlayDelay
    {
        get => _wordOverlayDelay;
        set
        {
            double clamped = Math.Round(Math.Clamp(value, 0.5, 5.0), 1);
            if (SetProperty(ref _wordOverlayDelay, clamped))
            {
                OnPropertyChanged(nameof(WordOverlayDelayDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
                    {
                        ["word_overlay_delay"] = clamped
                    });
                }
            }
        }
    }

    public string WordOverlayDelayDisplay => $"{WordOverlayDelay:0.0} s";

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            ProfileDto? active = Store.ActiveProfile;
            string profName = active?.Name ?? Store.ActiveProfileName;
            ProfileBindsTitle = Loc.Instance.Format("card_profile_binds", ("name", profName));
            MacrosCardTitle = Loc.Instance.Format("card_game_macros", ("name", profName));

            GlobalBindRows.Clear();
            foreach (string action in GlobalKeybindCatalog.GlobalActions)
            {
                GlobalBindRows.Add(new KeybindRowItem(
                    action,
                    Store.GetGlobalBind(action),
                    StartGlobalCapture,
                    ClearGlobalBind));
            }

            ProfileBindRows.Clear();
            foreach (string action in GlobalKeybindCatalog.ProfileActions)
            {
                string raw = active is not null && active.Binds.TryGetValue(action, out string? v) ? v : string.Empty;
                ProfileBindRows.Add(new KeybindRowItem(
                    action,
                    raw,
                    StartProfileCapture,
                    ClearProfileBind));
            }

            MacroRows.Clear();
            if (active is not null)
            {
                for (int i = 0; i < active.Simulations.Count; i++)
                {
                    MacroSimulationDto sim = active.Simulations[i];
                    MacroRows.Add(new MacroRowItem(i, sim.Trigger, sim.Target, StartMacroCapture, DeleteMacro));
                }
            }

            OnPropertyChanged(nameof(HasMacros));

            _wordLearningEnabled = Store.WordLearningEnabled;
            _blockKeyboard = Store.TargetWordBlockKeyboard;
            _wordLearningInterval = Math.Clamp(Store.WordLearningInterval, 1.0, 10.0);
            _wordOverlayDelay = Math.Clamp(Store.WordOverlayDelay, 0.5, 5.0);

            OnPropertyChanged(nameof(WordLearningEnabled));
            OnPropertyChanged(nameof(BlockKeyboard));
            OnPropertyChanged(nameof(WordLearningInterval));
            OnPropertyChanged(nameof(WordLearningIntervalDisplay));
            OnPropertyChanged(nameof(WordOverlayDelay));
            OnPropertyChanged(nameof(WordOverlayDelayDisplay));

            ExcludedKeyChips.Clear();
            for (int i = 0; i < Store.TargetWordExcludedKeys.Count; i++)
            {
                ExcludedKeyChips.Add(new ExcludedKeyChipItem(
                    i,
                    Store.TargetWordExcludedKeys[i],
                    StartRebindExcludedKey,
                    RemoveExcludedKey));
            }

            OnPropertyChanged(nameof(HasExcludedKeys));
            ApplyActiveRecordingIndicators();
        }
        finally
        {
            _isSyncing = false;
        }
    }

    private void StartGlobalCapture(KeybindRowItem row) => _ = BeginCaptureAsync($"global:{row.Action}");
    private void ClearGlobalBind(KeybindRowItem row) => Store.SetGlobalBindLocalAndSync(row.Action, string.Empty);

    private void StartProfileCapture(KeybindRowItem row) => _ = BeginCaptureAsync($"profile:{row.Action}");
    private void ClearProfileBind(KeybindRowItem row) => Store.SetProfileBindLocalAndSync(row.Action, string.Empty);

    private void StartMacroCapture(int index, string field) => _ = BeginCaptureAsync($"sim:{index}:{field}");

    private void AddMacro()
    {
        List<MacroSimulationDto> sims = Store.ActiveProfile?.Simulations.Select(s => new MacroSimulationDto
        {
            Trigger = s.Trigger,
            Target = s.Target
        }).ToList() ?? [];
        sims.Add(new MacroSimulationDto { Trigger = string.Empty, Target = string.Empty });
        Store.SetProfileSimulationsLocalAndSync(sims);
    }

    private void DeleteMacro(int index)
    {
        if (Store.ActiveProfile is null || index < 0 || index >= Store.ActiveProfile.Simulations.Count)
        {
            return;
        }

        List<MacroSimulationDto> sims = Store.ActiveProfile.Simulations.Select(s => new MacroSimulationDto
        {
            Trigger = s.Trigger,
            Target = s.Target
        }).ToList();
        sims.RemoveAt(index);
        Store.SetProfileSimulationsLocalAndSync(sims);
    }

    private void StartRebindExcludedKey(int index) => _ = BeginCaptureAsync($"excluded:{index}");
    private Task StartAddExcludedKeyAsync() => BeginCaptureAsync("excluded:add");

    private void RemoveExcludedKey(int index)
    {
        List<string> keys = Store.TargetWordExcludedKeys.ToList();
        if (index < 0 || index >= keys.Count)
        {
            return;
        }

        keys.RemoveAt(index);
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["target_word_excluded_keys"] = keys });
    }

    private void ResetExcludedKeysToWasd()
    {
        Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
        {
            ["target_word_excluded_keys"] = new[] { "w", "a", "s", "d" }
        });
        _overlayManager?.ShowToast(Loc.Instance["lbl_keybinds_wasd_reset_done"], 1.5);
    }

    private async Task BeginCaptureAsync(string token)
    {
        if (IsCapturing)
        {
            return;
        }

        _activeCaptureToken = token;
        OnPropertyChanged(nameof(IsCapturing));
        ApplyActiveRecordingIndicators();

        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("keybind.start_capture", new { token });
        }
    }

    private async Task CancelCaptureAsync()
    {
        if (!IsCapturing)
        {
            return;
        }

        _activeCaptureToken = string.Empty;
        OnPropertyChanged(nameof(IsCapturing));
        ApplyActiveRecordingIndicators();

        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("keybind.cancel_capture");
        }
    }

    public void ApplyCapturedKey(KeybindCapturedPayload payload)
    {
        if (string.IsNullOrEmpty(_activeCaptureToken) ||
            !string.Equals(payload.Token, _activeCaptureToken, StringComparison.Ordinal))
        {
            return;
        }

        string token = _activeCaptureToken;
        _activeCaptureToken = string.Empty;
        OnPropertyChanged(nameof(IsCapturing));
        ApplyActiveRecordingIndicators();

        if (payload.Cancelled || string.IsNullOrWhiteSpace(payload.Key))
        {
            return;
        }

        string normalizedKey = payload.Key.Trim().ToLowerInvariant();
        if (token.StartsWith("global:", StringComparison.Ordinal))
        {
            Store.SetGlobalBindLocalAndSync(token["global:".Length..], normalizedKey);
        }
        else if (token.StartsWith("profile:", StringComparison.Ordinal))
        {
            Store.SetProfileBindLocalAndSync(token["profile:".Length..], normalizedKey);
        }
        else if (token.StartsWith("sim:", StringComparison.Ordinal))
        {
            string[] parts = token.Split(':', 3);
            if (parts.Length == 3 && int.TryParse(parts[1], out int idx) && Store.ActiveProfile is { } prof &&
                idx >= 0 && idx < prof.Simulations.Count)
            {
                List<MacroSimulationDto> sims = prof.Simulations.Select(s => new MacroSimulationDto
                {
                    Trigger = s.Trigger,
                    Target = s.Target
                }).ToList();
                if (parts[2] == "trigger")
                {
                    sims[idx].Trigger = normalizedKey;
                }
                else
                {
                    sims[idx].Target = normalizedKey;
                }

                Store.SetProfileSimulationsLocalAndSync(sims);
            }
        }
        else if (token.StartsWith("excluded:", StringComparison.Ordinal))
        {
            string suffix = token["excluded:".Length..];
            List<string> keys = Store.TargetWordExcludedKeys.ToList();
            if (suffix == "add")
            {
                if (!keys.Contains(normalizedKey, StringComparer.OrdinalIgnoreCase))
                {
                    keys.Add(normalizedKey);
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["target_word_excluded_keys"] = keys });
                }
            }
            else if (int.TryParse(suffix, out int idx) && idx >= 0 && idx < keys.Count)
            {
                keys[idx] = normalizedKey;
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["target_word_excluded_keys"] = keys });
            }
        }
    }

    private void ApplyActiveRecordingIndicators()
    {
        foreach (KeybindRowItem r in GlobalBindRows)
        {
            r.IsRecording = string.Equals(_activeCaptureToken, $"global:{r.Action}", StringComparison.Ordinal);
        }

        foreach (KeybindRowItem r in ProfileBindRows)
        {
            r.IsRecording = string.Equals(_activeCaptureToken, $"profile:{r.Action}", StringComparison.Ordinal);
        }

        foreach (MacroRowItem m in MacroRows)
        {
            m.IsRecordingTrigger = string.Equals(_activeCaptureToken, $"sim:{m.Index}:trigger", StringComparison.Ordinal);
            m.IsRecordingTarget = string.Equals(_activeCaptureToken, $"sim:{m.Index}:target", StringComparison.Ordinal);
        }

        foreach (ExcludedKeyChipItem c in ExcludedKeyChips)
        {
            c.IsRecording = string.Equals(_activeCaptureToken, $"excluded:{c.Index}", StringComparison.Ordinal);
        }
    }

    private void OnKeybindCaptured(object? sender, KeybindCapturedPayload payload) =>
        DispatchUi(() => ApplyCapturedKey(payload));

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
