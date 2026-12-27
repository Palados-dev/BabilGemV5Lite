using System.ComponentModel;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using BabilDesktop.Shared.Interop;
using BabilUI.Controls;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;
using Microsoft.Win32;

namespace BabilUI.Windows;

public partial class MainWindow : Window
{
    private const int MaxAutoRestartsInWindow = 3;
    private static readonly TimeSpan AutoRestartWindow = TimeSpan.FromSeconds(60);
    private static readonly int[] AutoRestartBackoffMs = [500, 1500, 3000];

    private readonly AppStateStore _store;
    private readonly BackendProcessHost? _host;
    private readonly Queue<DateTime> _recentUnexpectedExits = new();
    private readonly object _recoveryLock = new();

    private OverlayManager? _overlayManager;
    private bool _shutdownCompleted;
    private bool _closingStarted;
    private bool _isRestartingBackend;
    private bool _searchTargetWordPaused;

    internal bool IsSearchTargetWordPaused => _searchTargetWordPaused;

    public MainWindow(AppStateStore store, BackendProcessHost? host = null)
    {
        _store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        InitializeComponent();
        Rect workArea = SystemParameters.WorkArea;
        if (workArea.Width > 0 && workArea.Height > 0)
        {
            Width = Math.Min(Width, Math.Max(MinWidth, workArea.Width - 40));
            Height = Math.Min(Height, Math.Max(MinHeight, workArea.Height - 40));
        }

        ViewModel = new MainShellViewModel(store, host, () => RestartBackendAsync(isAutomatic: false));
        DataContext = ViewModel;

        WindowChromeHelper.AttachFramelessWindow(this, !ThemeService.Instance.CurrentPalette.IsLight);
        ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
        SourceInitialized += (_, _) => ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
        PreviewKeyDown += OnWindowPreviewKeyDown;
        PreviewMouseDown += OnWindowPreviewMouseDown;
        Deactivated += OnWindowDeactivated;
        StateChanged += OnWindowStateChanged;
        _store.PropertyChanged += OnStorePropertyChanged;
        _store.ChromePathRequested += OnChromePathRequested;
        if (_host is not null)
        {
            _host.Exited += OnBackendExited;
        }
        MouseWheelGuard.AllowWheelAdjust = _store.EnableMouseWheelAdjust;
    }

    public MainShellViewModel ViewModel { get; }

    public void AttachOverlayManager(OverlayManager overlayManager)
    {
        _overlayManager = overlayManager ?? throw new ArgumentNullException(nameof(overlayManager));
        ViewModel.AttachOverlayManager(_overlayManager);
    }

    private void OnWindowPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.K && (Keyboard.Modifiers & ModifierKeys.Control) == ModifierKeys.Control)
        {
            FocusSidebarSearch();
            e.Handled = true;
        }
    }

    private void OnCollapsedSearchClick(object sender, RoutedEventArgs e)
    {
        FocusSidebarSearch();
    }

    private void FocusSidebarSearch()
    {
        if (ViewModel.IsSidebarCollapsed)
        {
            ViewModel.IsSidebarCollapsed = false;
        }

        Dispatcher.BeginInvoke(() =>
        {
            SidebarSearchBox.Focus();
            SidebarSearchBox.SelectAll();
        });
    }

    private void OnSidebarSearchPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Escape)
        {
            if (ViewModel.IsSearchingSettings)
            {
                ViewModel.ClearSettingsSearch();
            }

            Keyboard.ClearFocus();
            SetSearchTargetWordPause(false);
            e.Handled = true;
        }
    }

    private void OnSidebarSearchGotKeyboardFocus(object sender, KeyboardFocusChangedEventArgs e)
    {
        if (SidebarSearchBox.IsVisible)
        {
            SetSearchTargetWordPause(true);
        }
    }

    private void OnSidebarSearchLostKeyboardFocus(object sender, KeyboardFocusChangedEventArgs e)
    {
        SetSearchTargetWordPause(false);
    }

    private void OnSidebarSearchIsVisibleChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (!SidebarSearchBox.IsVisible)
        {
            if (SidebarSearchBox.IsKeyboardFocusWithin)
            {
                Keyboard.ClearFocus();
            }

            SetSearchTargetWordPause(false);
        }
    }

    private void OnSidebarSearchClearClick(object sender, RoutedEventArgs e)
    {
        Keyboard.ClearFocus();
        SetSearchTargetWordPause(false);
    }

    private void OnWindowPreviewMouseDown(object sender, MouseButtonEventArgs e)
    {
        if (SidebarSearchBox.IsKeyboardFocusWithin && !IsDescendantOf(e.OriginalSource as DependencyObject, SidebarSearchBorder))
        {
            Keyboard.ClearFocus();
            SetSearchTargetWordPause(false);
        }
    }

    private void OnWindowDeactivated(object? sender, EventArgs e)
    {
        SetSearchTargetWordPause(false);
    }

    private void OnWindowStateChanged(object? sender, EventArgs e)
    {
        if (WindowState == WindowState.Minimized)
        {
            SetSearchTargetWordPause(false);
        }
    }

    private void SetSearchTargetWordPause(bool paused)
    {
        if (_searchTargetWordPaused == paused)
        {
            return;
        }

        _searchTargetWordPaused = paused;
        _ = SendSearchTargetWordPauseAsync(paused);
    }

    private async Task SendSearchTargetWordPauseAsync(bool paused)
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            await _host.SendRequestAsync("input.set_target_word_pause", new { paused }).ConfigureAwait(false);
        }
        catch
        {
            // Ignore transient IPC errors during focus transitions or shutdown.
        }
    }

    private static bool IsDescendantOf(DependencyObject? source, DependencyObject ancestor)
    {
        DependencyObject? current = source;
        while (current is not null)
        {
            if (ReferenceEquals(current, ancestor))
            {
                return true;
            }

            current = current is Visual or System.Windows.Media.Media3D.Visual3D
                ? VisualTreeHelper.GetParent(current)
                : LogicalTreeHelper.GetParent(current);
        }

        return false;
    }

    private void OnWorkspaceListPreviewMouseDown(object sender, MouseButtonEventArgs e)
    {
        // Re-clicking the already-selected workspace while searching exits search back to that workspace.
        if (!ViewModel.IsSearchingSettings)
        {
            return;
        }

        DependencyObject? cur = e.OriginalSource as DependencyObject;
        while (cur is not null && cur is not ListBoxItem)
        {
            cur = VisualTreeHelper.GetParent(cur);
        }

        if (cur is ListBoxItem { DataContext: WorkspaceNavItem nav } && ReferenceEquals(nav, ViewModel.SelectedWorkspace))
        {
            ViewModel.ClearSettingsSearch();
        }
    }

    private async void OnChromePathRequested(object? sender, EventArgs e)
    {
        var dlg = new OpenFileDialog
        {
            Title = Loc.Instance["btn_select_chrome"],
            Filter = "Chrome Executable (*.exe)|*.exe",
            CheckFileExists = true
        };
        if (dlg.ShowDialog(this) != true || string.IsNullOrWhiteSpace(dlg.FileName))
        {
            return;
        }

        if (_host is not null && _host.IsRunning)
        {
            try
            {
                await _host.SendRequestAsync("translation.set_chrome_path", new { path = dlg.FileName, restart = true });
                _store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["chrome_path"] = dlg.FileName }, sendToBackend: false);
            }
            catch
            {
                // Ignore transient IPC error while updating chrome path.
            }
        }
    }

    private void OnBackendExited(int code)
    {
        if (_closingStarted || _shutdownCompleted)
        {
            return;
        }

        int attemptIndex = -1;
        lock (_recoveryLock)
        {
            if (_closingStarted || _shutdownCompleted || _isRestartingBackend)
            {
                return;
            }

            DateTime now = DateTime.UtcNow;
            while (_recentUnexpectedExits.Count > 0 && (now - _recentUnexpectedExits.Peek()) > AutoRestartWindow)
            {
                _recentUnexpectedExits.Dequeue();
            }

            if (_recentUnexpectedExits.Count < MaxAutoRestartsInWindow)
            {
                attemptIndex = _recentUnexpectedExits.Count;
                _recentUnexpectedExits.Enqueue(now);
            }
        }

        Dispatcher.BeginInvoke(() =>
        {
            if (_closingStarted || _shutdownCompleted)
            {
                return;
            }

            _store.AppendLocalSysLog($"[ERROR] Backend process exited unexpectedly (code {code}).");
            if (attemptIndex >= 0)
            {
                _store.SetBackendState(isReady: false, isRecovering: true, recoveryFailed: false);
                _overlayManager?.ShowToast(Loc.Instance["toast_backend_restarting"], 3.0);
                int delayMs = AutoRestartBackoffMs[Math.Clamp(attemptIndex, 0, AutoRestartBackoffMs.Length - 1)];
                _ = RecoverBackendAfterDelayAsync(delayMs);
            }
            else
            {
                _store.SetBackendState(isReady: false, isRecovering: false, recoveryFailed: true);
                _store.AppendLocalSysLog("[ERROR] Automatic backend recovery paused after repeated crashes.");
                _overlayManager?.ShowToast(Loc.Instance["toast_backend_recovery_failed"], 5.0);
            }
        });
    }

    private async Task RecoverBackendAfterDelayAsync(int delayMs)
    {
        if (delayMs > 0)
        {
            await Task.Delay(delayMs).ConfigureAwait(false);
        }

        if (_closingStarted || _shutdownCompleted)
        {
            return;
        }

        await RestartBackendAsync(isAutomatic: true).ConfigureAwait(false);
    }

    /// <summary>
    /// Restarts the Python backend process, rehydrates AppStateStore, and re-registers overlay HWNDs.
    /// </summary>
    public async Task<bool> RestartBackendAsync(bool isAutomatic = false)
    {
        if (_host is null || _closingStarted || _shutdownCompleted)
        {
            return false;
        }

        lock (_recoveryLock)
        {
            if (_isRestartingBackend)
            {
                return false;
            }

            _isRestartingBackend = true;
            if (!isAutomatic)
            {
                _recentUnexpectedExits.Clear();
            }
        }

        try
        {
            _store.SetBackendState(isReady: false, isRecovering: true, recoveryFailed: false);
            _store.AppendLocalSysLog("[INFO] Restarting Python backend process...");

            JsonElement readySnapshot = await _host.RestartAsync(readyTimeoutMs: 25000).ConfigureAwait(false);
            if (_closingStarted || _shutdownCompleted)
            {
                return false;
            }

            await Dispatcher.InvokeAsync(() =>
            {
                _store.ApplyReadySnapshot(readySnapshot);
                _store.SetBackendState(isReady: true, isRecovering: false, recoveryFailed: false);
                if (SidebarSearchBox.IsKeyboardFocusWithin && IsActive && SidebarSearchBox.IsVisible)
                {
                    _searchTargetWordPaused = true;
                    _ = SendSearchTargetWordPauseAsync(true);
                }
            });

            if (_overlayManager is not null && !_closingStarted && !_shutdownCompleted)
            {
                await _overlayManager.RegisterHwndsWithBackendAsync().ConfigureAwait(false);
            }

            _store.AppendLocalSysLog("[INFO] Python backend recovered and reconnected.");
            _overlayManager?.ShowToast(Loc.Instance["toast_backend_recovered"], 3.0);
            return true;
        }
        catch (Exception ex)
        {
            if (!_closingStarted && !_shutdownCompleted)
            {
                _store.SetBackendState(isReady: false, isRecovering: false, recoveryFailed: true);
                _store.AppendLocalSysLog($"[ERROR] Backend restart failed: {ex.Message}");
                _overlayManager?.ShowToast(Loc.Instance["toast_backend_recovery_failed"], 4.5);
            }

            return false;
        }
        finally
        {
            lock (_recoveryLock)
            {
                _isRestartingBackend = false;
            }
        }
    }

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(AppStateStore.EnableMouseWheelAdjust))
        {
            MouseWheelGuard.AllowWheelAdjust = _store.EnableMouseWheelAdjust;
        }
    }

    private void OnMinimizeClick(object sender, RoutedEventArgs e) =>
        WindowState = WindowState.Minimized;

    private void OnMaximizeRestoreClick(object sender, RoutedEventArgs e) =>
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;

    private void OnCloseClick(object sender, RoutedEventArgs e) => Close();

    protected override async void OnClosing(CancelEventArgs e)
    {
        if (_shutdownCompleted)
        {
            base.OnClosing(e);
            return;
        }

        if (_host is not null && _host.IsRunning)
        {
            e.Cancel = true;
            if (_closingStarted)
            {
                return;
            }

            _closingStarted = true;
            _host.Exited -= OnBackendExited;
            SetSearchTargetWordPause(false);

            // Hide window and close overlays immediately so closing feels instantaneous.
            try
            {
                Hide();
            }
            catch
            {
                // Ignore if window handle is already tearing down.
            }

            _overlayManager?.Dispose();
            _overlayManager = null;

            try
            {
                await Task.WhenAny(_store.FlushPendingConfigAsync(), Task.Delay(500));
                await _host.ShutdownAsync(timeoutMs: 2000);
            }
            catch
            {
                // Ignore teardown races; JobObject terminates residual processes.
            }
            finally
            {
                _shutdownCompleted = true;
                PreviewKeyDown -= OnWindowPreviewKeyDown;
                PreviewMouseDown -= OnWindowPreviewMouseDown;
                Deactivated -= OnWindowDeactivated;
                StateChanged -= OnWindowStateChanged;
                _store.PropertyChanged -= OnStorePropertyChanged;
                _store.ChromePathRequested -= OnChromePathRequested;
                ViewModel.Dispose();
                Close();
            }

            return;
        }

        _shutdownCompleted = true;
        SetSearchTargetWordPause(false);
        PreviewKeyDown -= OnWindowPreviewKeyDown;
        PreviewMouseDown -= OnWindowPreviewMouseDown;
        Deactivated -= OnWindowDeactivated;
        StateChanged -= OnWindowStateChanged;
        if (_host is not null)
        {
            _host.Exited -= OnBackendExited;
        }
        _store.PropertyChanged -= OnStorePropertyChanged;
        _store.ChromePathRequested -= OnChromePathRequested;
        _overlayManager?.Dispose();
        _overlayManager = null;
        ViewModel.Dispose();
        base.OnClosing(e);
    }
}
