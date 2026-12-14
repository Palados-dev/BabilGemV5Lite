using System.ComponentModel;
using System.Windows;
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
    private readonly AppStateStore _store;
    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private bool _shutdownCompleted;
    private bool _closingStarted;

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

        ViewModel = new MainShellViewModel(store, host);
        DataContext = ViewModel;

        WindowChromeHelper.AttachFramelessWindow(this, !ThemeService.Instance.CurrentPalette.IsLight);
        ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
        SourceInitialized += (_, _) => ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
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

        Dispatcher.BeginInvoke(() =>
        {
            if (_closingStarted || _shutdownCompleted)
            {
                return;
            }

            _store.AppendLocalSysLog($"[ERROR] Backend process exited unexpectedly (code {code}).");
            _overlayManager?.ShowToast($"Backend exited unexpectedly (code {code})", 4.0);
        });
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
            try
            {
                await _store.FlushPendingConfigAsync();
                await _host.ShutdownAsync();
            }
            catch
            {
                // Ignore teardown races; JobObject terminates residual processes.
            }
            finally
            {
                _shutdownCompleted = true;
                _host.Exited -= OnBackendExited;
                _store.PropertyChanged -= OnStorePropertyChanged;
                _store.ChromePathRequested -= OnChromePathRequested;
                _overlayManager?.Dispose();
                _overlayManager = null;
                ViewModel.Dispose();
                Close();
            }

            return;
        }

        _shutdownCompleted = true;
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
