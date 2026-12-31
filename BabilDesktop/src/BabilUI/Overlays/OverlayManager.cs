using System.ComponentModel;
using System.Text.Json;
using System.Windows;
using System.Windows.Threading;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Theme;
using BabilUI.Localization;
using BabilUI.Overlays.Box;
using BabilUI.Overlays.Inpaint;
using BabilUI.Overlays.Region;
using BabilUI.Overlays.Toast;
using BabilUI.Services;

namespace BabilUI.Overlays;

/// <summary>
/// Unifies Toast, RegionSelector, shared-memory DirectComposition InpaintOverlay, and BabilBoxOverlay
/// inside the single C# BabilUI process with central WDA registration and backend event routing.
/// </summary>
public sealed class OverlayManager : IDisposable
{
    private readonly Dispatcher _dispatcher;
    private readonly AppStateStore _store;
    private readonly BackendProcessHost? _host;
    private readonly Action<string, string>? _onError;
    private readonly HashSet<long> _ownedHwnds = [];

    private bool _initialized;
    private bool _disposed;
    private bool _regionSelectionRunning;

    public ToastNotificationWindow ToastWindow { get; }
    public InpaintOverlayWindow InpaintWindow { get; }
    public BoxOverlayState BoxState { get; }
    public ControlBarWindow BoxControlBarWindow { get; }

    public IReadOnlyCollection<long> OwnedHwnds => _ownedHwnds;
    public long[] RegisteredBoxHwnds { get; private set; } = [];
    public long BarHwnd { get; private set; }
    public long SurfaceHwnd { get; private set; }
    public long ToastHwnd { get; private set; }
    public long InpaintHwnd { get; private set; }
    public long MainWindowHwnd { get; private set; }
    public bool AllWdaVerified { get; private set; }
    public bool RegionLock { get; private set; } = true;
    public bool LiveSubtitleMode { get; private set; }

    public OverlayManager(
        Dispatcher dispatcher,
        AppStateStore store,
        BackendProcessHost? host = null,
        Action<string, string>? onError = null)
    {
        _dispatcher = dispatcher ?? throw new ArgumentNullException(nameof(dispatcher));
        _store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;
        _onError = onError;

        ToastWindow = new ToastNotificationWindow(_onError);
        InpaintWindow = new InpaintOverlayWindow(_dispatcher, _onError);
        BoxState = new BoxOverlayState(initialVisible: false);
        BoxControlBarWindow = new ControlBarWindow(BoxState, _onError);

        ThemeService.Instance.ThemeChanged += OnThemeServiceChanged;
        BoxState.StateChanged += OnBoxStateChanged;
        BoxState.GeometryChanged += OnBoxGeometryChanged;
        BoxState.BacklogSelected += OnBoxBacklogSelected;
        _store.ConfigSynced += OnStoreConfigSynced;
        _store.PropertyChanged += OnStorePropertyChanged;

        if (_host is not null)
        {
            _host.EventReceived += OnBackendEvent;
        }
    }

    public bool InitializeWindows()
    {
        if (_disposed)
        {
            return false;
        }

        if (_initialized)
        {
            return AllWdaVerified;
        }

        IntPtr toastPtr = ToastWindow.EnsureInitializedHandle();
        bool toastWda = ToastWindow.DwmHelper.VerifyAffinity();
        ToastHwnd = toastPtr.ToInt64();

        (long[] boxHwnds, long barHwnd, long surfHwnd, bool boxWda, _) = BoxControlBarWindow.InitializeAllWindows();
        RegisteredBoxHwnds = boxHwnds;
        BarHwnd = barHwnd;
        SurfaceHwnd = surfHwnd;

        IntPtr inpaintPtr = InpaintWindow.EnsureInitializedHandle(barHwnd != 0 ? new IntPtr(barHwnd) : toastPtr);
        bool inpaintWda = InpaintWindow.VerifyAffinity();
        InpaintHwnd = inpaintPtr.ToInt64();

        _ownedHwnds.Clear();
        if (ToastHwnd != 0) _ownedHwnds.Add(ToastHwnd);
        if (InpaintHwnd != 0) _ownedHwnds.Add(InpaintHwnd);
        foreach (long h in boxHwnds)
        {
            if (h != 0) _ownedHwnds.Add(h);
        }

        AllWdaVerified = toastWda && boxWda && inpaintWda;
        _initialized = true;
        SyncFontPickerMetadata();
        return AllWdaVerified;
    }

    public void SetMainWindowHwnd(IntPtr hwnd) => MainWindowHwnd = hwnd.ToInt64();

    public void ShowToast(string message, double? durationSeconds = null)
    {
        if (_disposed || string.IsNullOrWhiteSpace(message))
        {
            return;
        }

        double duration = durationSeconds ?? _store.NotificationOverlayDelay;
        if (_dispatcher.CheckAccess())
        {
            ToastWindow.ShowMessage(message, duration);
        }
        else if (!_dispatcher.HasShutdownStarted)
        {
            _dispatcher.BeginInvoke(() => ToastWindow.ShowMessage(message, duration));
        }
    }

    public Task RequestRegionSelectionAsync(string purpose = "profile", string? targetId = null)
    {
        if (_disposed)
        {
            return Task.CompletedTask;
        }

        var req = new RequestRegionPayload
        {
            Purpose = string.IsNullOrWhiteSpace(purpose) ? "profile" : purpose,
            TargetId = targetId ?? string.Empty
        };

        if (_dispatcher.CheckAccess())
        {
            return HandleRegionSelectionRequestAsync(req);
        }

        return _dispatcher.InvokeAsync(() => HandleRegionSelectionRequestAsync(req)).Task.Unwrap();
    }

    public void HideInpaintLocal()
    {
        if (_disposed)
        {
            return;
        }

        if (_dispatcher.CheckAccess())
        {
            InpaintWindow.Hide();
        }
        else if (!_dispatcher.HasShutdownStarted)
        {
            _dispatcher.BeginInvoke(() => InpaintWindow.Hide());
        }
    }

    public void ToggleBoxPreviewLocal(string sampleText, bool visible)
    {
        if (_disposed)
        {
            return;
        }

        void Apply()
        {
            if (visible && !string.IsNullOrWhiteSpace(sampleText))
            {
                BoxState.ShowText(sampleText, string.Empty, 0, null);
            }

            BoxState.SetVisible(visible, StateChangeOrigin.RemoteIpc);
        }

        if (_dispatcher.CheckAccess())
        {
            Apply();
        }
        else if (!_dispatcher.HasShutdownStarted)
        {
            _dispatcher.BeginInvoke(Apply);
        }
    }

    public async Task RegisterHwndsWithBackendAsync()
    {
        if (!_initialized)
        {
            InitializeWindows();
        }

        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            await _host.SendRequestAsync("overlay.register_hwnds", new
            {
                hwnds = _ownedHwnds.ToArray(),
                box_hwnds = RegisteredBoxHwnds,
                bar_hwnd = BarHwnd,
                surface_hwnd = SurfaceHwnd,
                notification_hwnd = ToastHwnd,
                inpaint_hwnd = InpaintHwnd,
                main_window_hwnd = MainWindowHwnd,
                ui_pid = Environment.ProcessId,
                wda_verified = AllWdaVerified
            }, timeoutMs: 5000).ConfigureAwait(false);
        }
        catch (Exception ex)
        {
            _onError?.Invoke("OVERLAY_REGISTER_FAILED", ex.Message);
        }
    }

    private void OnBackendEvent(string eventName, JsonElement data)
    {
        if (_disposed || _dispatcher.HasShutdownStarted)
        {
            return;
        }

        if (_dispatcher.CheckAccess())
        {
            SafeHandleBackendEvent(eventName, data);
        }
        else
        {
            _dispatcher.BeginInvoke(() => SafeHandleBackendEvent(eventName, data));
        }
    }

    private void SafeHandleBackendEvent(string eventName, JsonElement data)
    {
        try
        {
            HandleBackendEvent(eventName, data);
        }
        catch (Exception ex)
        {
            _onError?.Invoke("IPC_EVENT_ERROR", ex.Message);
        }
    }

    internal void HandleBackendEvent(string eventName, JsonElement data)
    {
        if (_disposed)
        {
            return;
        }

        switch (eventName)
        {
            case "toast.show":
            {
                ToastShowPayload? payload = data.Deserialize<ToastShowPayload>(IpcJson.Options);
                if (payload is not null && !string.IsNullOrWhiteSpace(payload.Message))
                {
                    ToastWindow.ShowMessage(payload.Message, payload.DurationS);
                }

                break;
            }

            case "inpaint.present":
            {
                InpaintPresentPayload? payload = data.Deserialize<InpaintPresentPayload>(IpcJson.Options);
                if (payload is not null)
                {
                    InpaintWindow.PresentFromSharedMemory(payload);
                }

                break;
            }

            case "inpaint.hide":
                InpaintWindow.Hide();
                break;

            case "box_overlay.theme":
            {
                BoxOverlayThemePayload? payload = data.Deserialize<BoxOverlayThemePayload>(IpcJson.Options);
                if (payload is not null)
                {
                    ThemePalette palette = ThemePalette.FromDictionary(
                        payload.Branch,
                        payload.Preset,
                        payload.Colors,
                        ThemeService.Instance.CurrentPalette);
                    BoxState.SetTheme(palette);
                }

                break;
            }

            case "box_overlay.config":
            {
                BoxOverlayConfigPayload? payload = data.Deserialize<BoxOverlayConfigPayload>(IpcJson.Options);
                if (payload is not null)
                {
                    BoxState.ApplyRemoteConfig(payload, out _);
                }

                break;
            }

            case "box_overlay.show_text":
            {
                BoxOverlayShowTextPayload? payload = data.Deserialize<BoxOverlayShowTextPayload>(IpcJson.Options);
                if (payload is not null)
                {
                    BoxState.ShowText(payload.Text, payload.SourceText, payload.Id, payload.Timestamp);
                }

                break;
            }

            case "box_overlay.backlog":
            {
                BoxOverlayBacklogPayload? payload = data.Deserialize<BoxOverlayBacklogPayload>(IpcJson.Options);
                if (payload?.Entries is not null)
                {
                    IEnumerable<BacklogEntry> entries = payload.Entries
                        .Where(e => !string.IsNullOrWhiteSpace(e.Text))
                        .Select(e => new BacklogEntry(e.Id, e.EffectiveTimestamp, e.Text!, e.SourceText ?? string.Empty));
                    BoxState.ReplaceBacklog(entries);
                }

                break;
            }

            case "box_overlay.hide":
                BoxState.SetVisible(false, StateChangeOrigin.RemoteIpc);
                break;

            case "box_overlay.lock":
                if (data.ValueKind == JsonValueKind.Object &&
                    data.TryGetProperty("locked", out JsonElement lockProp) &&
                    (lockProp.ValueKind == JsonValueKind.True || lockProp.ValueKind == JsonValueKind.False))
                {
                    BoxState.SetLocked(lockProp.GetBoolean(), StateChangeOrigin.RemoteIpc);
                }

                break;

            case "box_overlay.mode":
                if (data.ValueKind == JsonValueKind.Object &&
                    data.TryGetProperty("mode", out JsonElement modeProp) &&
                    modeProp.ValueKind == JsonValueKind.String &&
                    OverlayModeExtensions.TryParseWire(modeProp.GetString(), out OverlayMode parsedMode))
                {
                    BoxState.SetMode(parsedMode, StateChangeOrigin.RemoteIpc);
                }

                break;

            case "box_overlay.bar_visibility":
                if (data.ValueKind == JsonValueKind.Object &&
                    data.TryGetProperty("bar_visibility", out JsonElement visProp) &&
                    visProp.ValueKind == JsonValueKind.String &&
                    BarVisibilityModeExtensions.TryParseWire(visProp.GetString(), out BarVisibilityMode parsedVis))
                {
                    BoxState.SetBarVisibility(parsedVis, StateChangeOrigin.RemoteIpc);
                }

                break;

            case "box_overlay.preview":
            {
                BoxOverlayPreviewPayload? payload = data.Deserialize<BoxOverlayPreviewPayload>(IpcJson.Options);
                if (payload is not null)
                {
                    if (!string.IsNullOrWhiteSpace(payload.Text))
                    {
                        BoxState.ShowText(payload.Text, string.Empty, 0, null);
                    }

                    BoxState.SetVisible(payload.Visible, StateChangeOrigin.RemoteIpc);
                }

                break;
            }

            case "overlay.flags_changed":
            {
                OverlayFlagsPayload? payload = data.Deserialize<OverlayFlagsPayload>(IpcJson.Options);
                if (payload is not null)
                {
                    RegionLock = payload.RegionLock;
                    LiveSubtitleMode = payload.LiveSubtitleMode;
                }

                break;
            }

            case "ui.request_region":
            {
                RequestRegionPayload? payload = data.Deserialize<RequestRegionPayload>(IpcJson.Options);
                _ = HandleRegionSelectionRequestAsync(payload ?? new RequestRegionPayload());
                break;
            }
        }
    }

    private async Task HandleRegionSelectionRequestAsync(RequestRegionPayload req)
    {
        if (_disposed || _regionSelectionRunning)
        {
            return;
        }

        _regionSelectionRunning = true;
        try
        {
            int[]? region = await RegionSelectorWindow.SelectRegionAsync(IsOwnProcessOrOverlayHwnd, _onError);
            if (_disposed)
            {
                return;
            }

            if (region is { Length: 4 })
            {
                string effectivePurpose = string.IsNullOrWhiteSpace(req.Purpose) ? "profile" : req.Purpose;
                string effectiveProfileId = string.IsNullOrWhiteSpace(req.TargetId) ? _store.ActiveProfileId : req.TargetId;
                JsonElement? updatedProfiles = null;

                if (_host is not null && _host.IsRunning)
                {
                    JsonElement response = await _host.SendRequestAsync("profile.set_region", new
                    {
                        purpose = effectivePurpose,
                        profile_id = effectiveProfileId,
                        region
                    }, timeoutMs: 5000);

                    if (response.ValueKind == JsonValueKind.Object &&
                        response.TryGetProperty("profiles", out JsonElement profsElem) &&
                        profsElem.ValueKind == JsonValueKind.Object)
                    {
                        updatedProfiles = profsElem;
                    }
                }

                _store.ApplyRegionUpdated(effectivePurpose, effectiveProfileId, region, updatedProfiles);
                ToastWindow.ShowMessage(Loc.Instance["toast_region_saved"], 2.0);
            }
            else
            {
                ToastWindow.ShowMessage(Loc.Instance["toast_region_cancelled"], 1.5);
            }
        }
        catch (Exception ex)
        {
            _onError?.Invoke("REGION_SELECT_FAILED", ex.Message);
        }
        finally
        {
            _regionSelectionRunning = false;
        }
    }

    private bool IsOwnProcessOrOverlayHwnd(IntPtr hwnd)
    {
        if (hwnd == IntPtr.Zero)
        {
            return false;
        }

        long raw = hwnd.ToInt64();
        if (_ownedHwnds.Contains(raw))
        {
            return true;
        }

        if (Application.Current is not null)
        {
            foreach (Window win in Application.Current.Windows)
            {
                var helper = new System.Windows.Interop.WindowInteropHelper(win);
                if (helper.Handle == hwnd)
                {
                    return true;
                }
            }
        }

        return false;
    }

    private void OnThemeServiceChanged(object? sender, ThemePalette palette)
    {
        if (_disposed || _dispatcher.HasShutdownStarted)
        {
            return;
        }

        if (_dispatcher.CheckAccess())
        {
            BoxState.SetTheme(palette);
            ToastWindow.ApplyTheme(palette);
        }
        else
        {
            _dispatcher.BeginInvoke(() =>
            {
                BoxState.SetTheme(palette);
                ToastWindow.ApplyTheme(palette);
            });
        }
    }

    private void OnBoxStateChanged(BoxOverlayStateSnapshot snap, StateChangeOrigin origin)
    {
        if (_disposed || origin != StateChangeOrigin.UserInteraction || _host is null || !_host.IsRunning)
        {
            return;
        }

        SafeFireAndForgetIpc("box_overlay.state_changed", new
        {
            mode = snap.Mode.ToWireString(),
            locked = snap.Locked,
            bg_opacity = Math.Round(snap.BgOpacity, 3),
            text_opacity = Math.Round(snap.TextOpacity, 3),
            font_family = snap.FontFamily,
            font_size = snap.FontSize,
            font_bold = snap.FontBold,
            visible = snap.Visible,
            font_stroke = snap.FontStroke,
            bar_visibility = snap.BarVisibility.ToWireString(),
            text_align = snap.TextAlign.ToWireString(),
            text_color = snap.TextColorOverride,
            stroke_color = snap.StrokeColorOverride,
            dynamic_expand = snap.DynamicExpand
        });
    }

    private void OnBoxGeometryChanged(OverlayGeometry geom, StateChangeOrigin origin)
    {
        if (_disposed || origin != StateChangeOrigin.UserInteraction || _host is null || !_host.IsRunning)
        {
            return;
        }

        PixelRect rect = geom.ToPixelRect((int)BoxOverlayState.MinWidth, (int)BoxOverlayState.MinHeight);
        SafeFireAndForgetIpc("box_overlay.geometry_changed", new
        {
            x = rect.X,
            y = rect.Y,
            width = rect.Width,
            height = rect.Height
        });
    }

    private void OnBoxBacklogSelected(BacklogEntry entry)
    {
        if (_disposed || _host is null || !_host.IsRunning)
        {
            return;
        }

        SafeFireAndForgetIpc("box_overlay.backlog_selected", new
        {
            id = entry.Id,
            text = entry.Text
        });
    }

    private async void SafeFireAndForgetIpc(string cmd, object payload)
    {
        try
        {
            if (_disposed || _host is null || !_host.IsRunning)
            {
                return;
            }

            await _host.SendRequestAsync(cmd, payload);
        }
        catch
        {
            // Ignore transient IPC errors during overlay teardown or rapid updates.
        }
    }

    private void OnStoreConfigSynced(object? sender, EventArgs e) => SyncFontPickerMetadata();

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AppStateStore.FavoriteFonts) or nameof(AppStateStore.TargetLang) or nameof(AppStateStore.InstalledGoogleFonts))
        {
            SyncFontPickerMetadata();
        }
    }

    private void SyncFontPickerMetadata()
    {
        if (_disposed)
        {
            return;
        }

        void Update()
        {
            if (!_disposed)
            {
                BoxControlBarWindow.FontWindow.UpdateFontMetadata(_store.FavoriteFonts, _store.TargetLang, _store.InstalledGoogleFonts);
            }
        }

        if (_dispatcher.CheckAccess())
        {
            Update();
        }
        else if (!_dispatcher.HasShutdownStarted)
        {
            _dispatcher.BeginInvoke(Update);
        }
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        ThemeService.Instance.ThemeChanged -= OnThemeServiceChanged;
        BoxState.StateChanged -= OnBoxStateChanged;
        BoxState.GeometryChanged -= OnBoxGeometryChanged;
        BoxState.BacklogSelected -= OnBoxBacklogSelected;
        _store.ConfigSynced -= OnStoreConfigSynced;
        _store.PropertyChanged -= OnStorePropertyChanged;

        if (_host is not null)
        {
            _host.EventReceived -= OnBackendEvent;
        }

        void CloseWindows()
        {
            InpaintWindow.Dispose();
            ToastWindow.Close();
            BoxControlBarWindow.CloseAllOwnedWindows();
        }

        if (_dispatcher.CheckAccess())
        {
            CloseWindows();
        }
        else if (!_dispatcher.HasShutdownStarted)
        {
            _dispatcher.Invoke(CloseWindows);
        }
    }
}
