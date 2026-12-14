using System.Diagnostics;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;
using BabilDesktop.Shared.Interop;

namespace BabilUI.Overlays.Region;

/// <summary>
/// Fullscreen monitor-scoped region capture overlay with WS_EX_NOACTIVATE focus protection.
/// </summary>
public partial class RegionSelectorWindow : Window
{
    private const long ReopenCooldownMs = 450;
    private static readonly HashSet<string> ShellClasses = new(StringComparer.Ordinal)
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
    };

    private static int _activeFlag;
    private static long _lastEndTimestampMs;

    private readonly PixelRect _monitorPhysRect;
    private readonly double _dpiScale;
    private readonly DispatcherTimer _escapePollTimer;
    private HwndSource? _hwndSource;
    private Point? _startPoint;
    private Point? _endPoint;
    private bool _escWasDown;

    public DwmWindowHelper DwmHelper { get; }
    public int[]? SelectedPhysicalRegion { get; private set; }

    public RegionSelectorWindow(PixelRect monitorPhysRect, double dpiScale, Action<string, string>? onError = null)
    {
        _monitorPhysRect = monitorPhysRect;
        _dpiScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;

        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: false, onError: onError);

        Left = monitorPhysRect.X / _dpiScale;
        Top = monitorPhysRect.Y / _dpiScale;
        Width = Math.Max(1.0, monitorPhysRect.Width / _dpiScale);
        Height = Math.Max(1.0, monitorPhysRect.Height / _dpiScale);

        _escWasDown = (OverlayWin32Native.GetAsyncKeyState(OverlayWin32Native.VK_ESCAPE) & 0x8000) != 0;
        _escapePollTimer = new DispatcherTimer(DispatcherPriority.Input, Dispatcher)
        {
            Interval = TimeSpan.FromMilliseconds(25)
        };
        _escapePollTimer.Tick += OnEscapePollTick;

        SourceInitialized += OnWindowSourceInitialized;
        UpdateSelectionVisuals();
    }

    public static bool IsSelectionSessionActive => Volatile.Read(ref _activeFlag) != 0;

    public static Task<int[]?> SelectRegionAsync(
        Func<IntPtr, bool>? isBabilHwnd = null,
        Action<string, string>? onError = null)
    {
        long elapsedSinceEnd = Environment.TickCount64 - Volatile.Read(ref _lastEndTimestampMs);
        if (elapsedSinceEnd < ReopenCooldownMs)
        {
            return Task.FromResult<int[]?>(null);
        }

        if (Interlocked.CompareExchange(ref _activeFlag, 1, 0) != 0)
        {
            return Task.FromResult<int[]?>(null);
        }

        IntPtr prevFg = ResolveNonBabilForegroundHwnd(isBabilHwnd);
        PixelRect monRect = OverlayWin32Native.GetMonitorBoundsForWindowOrCursor(prevFg, out double dpiScale);

        var tcs = new TaskCompletionSource<int[]?>(TaskCreationOptions.RunContinuationsAsynchronously);
        var window = new RegionSelectorWindow(monRect, dpiScale, onError);

        window.Closed += (_, _) =>
        {
            Volatile.Write(ref _lastEndTimestampMs, Environment.TickCount64);
            Interlocked.Exchange(ref _activeFlag, 0);

            if (prevFg != IntPtr.Zero &&
                OverlayWin32Native.IsWindow(prevFg) &&
                OverlayWin32Native.IsIconic(prevFg))
            {
                OverlayWin32Native.ShowWindow(prevFg, OverlayWin32Native.SW_RESTORE);
                OverlayWin32Native.SetForegroundWindow(prevFg);
            }

            tcs.TrySetResult(window.SelectedPhysicalRegion);
        };

        window.ShowNonActivating();
        return tcs.Task;
    }

    public void ShowNonActivating()
    {
        DwmHelper.EnsureInitializedHandle();
        Show();
        PositionOverMonitor();
        _escapePollTimer.Start();
    }

    public void SetPreviewSelection(Rect dipRect)
    {
        _startPoint = new Point(dipRect.Left, dipRect.Top);
        _endPoint = new Point(dipRect.Right, dipRect.Bottom);
        UpdateSelectionVisuals(Width, Height);
    }

    protected override void OnClosed(EventArgs e)
    {
        _escapePollTimer.Stop();
        _escapePollTimer.Tick -= OnEscapePollTick;
        SourceInitialized -= OnWindowSourceInitialized;
        if (_hwndSource is not null)
        {
            _hwndSource.RemoveHook(WndProcHook);
            _hwndSource = null;
        }

        base.OnClosed(e);
    }

    private void OnWindowSourceInitialized(object? sender, EventArgs e)
    {
        IntPtr hwnd = DwmHelper.EnsureInitializedHandle();
        if (hwnd != IntPtr.Zero)
        {
            _hwndSource = HwndSource.FromHwnd(hwnd);
            _hwndSource?.AddHook(WndProcHook);
            PositionOverMonitor();
        }
    }

    private void PositionOverMonitor()
    {
        IntPtr hwnd = DwmHelper.Hwnd;
        if (hwnd == IntPtr.Zero || !OverlayWin32Native.IsWindow(hwnd))
        {
            return;
        }

        OverlayWin32Native.ShowWindow(hwnd, OverlayWin32Native.SW_SHOWNOACTIVATE);
        OverlayWin32Native.SetWindowPos(
            hwnd,
            OverlayWin32Native.HWND_TOPMOST,
            _monitorPhysRect.X,
            _monitorPhysRect.Y,
            _monitorPhysRect.Width,
            _monitorPhysRect.Height,
            OverlayWin32Native.SWP_NOACTIVATE | OverlayWin32Native.SWP_SHOWWINDOW);
    }

    private IntPtr WndProcHook(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == OverlayWin32Native.WM_MOUSEACTIVATE)
        {
            handled = true;
            return new IntPtr(OverlayWin32Native.MA_NOACTIVATE);
        }

        return IntPtr.Zero;
    }

    private void OnEscapePollTick(object? sender, EventArgs e)
    {
        bool isDown = (OverlayWin32Native.GetAsyncKeyState(OverlayWin32Native.VK_ESCAPE) & 0x8000) != 0;
        if (isDown && !_escWasDown)
        {
            CancelAndClose();
            return;
        }

        _escWasDown = isDown;
    }

    private void OnWindowKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Escape)
        {
            e.Handled = true;
            CancelAndClose();
        }
    }

    private void OnMouseRightButtonDown(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        CancelAndClose();
    }

    private void OnMouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        _startPoint = e.GetPosition(RootViewport);
        _endPoint = _startPoint;
        RootViewport.CaptureMouse();
        UpdateSelectionVisuals();
    }

    private void OnMouseMove(object sender, MouseEventArgs e)
    {
        if (_startPoint is null)
        {
            return;
        }

        _endPoint = e.GetPosition(RootViewport);
        UpdateSelectionVisuals();
    }

    private void OnMouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (_startPoint is null)
        {
            return;
        }

        if (RootViewport.IsMouseCaptured)
        {
            RootViewport.ReleaseMouseCapture();
        }

        _endPoint = e.GetPosition(RootViewport);
        Rect selDip = RegionCoordinateMath.NormalizeRect(_startPoint.Value, _endPoint.Value);
        SelectedPhysicalRegion = RegionCoordinateMath.IsSelectionValid(selDip)
            ? RegionCoordinateMath.LocalDipRectToPhysical(selDip, _monitorPhysRect, _dpiScale)
            : null;
        Close();
    }

    private void OnViewportSizeChanged(object sender, SizeChangedEventArgs e) =>
        UpdateSelectionVisuals(e.NewSize.Width, e.NewSize.Height);

    private void CancelAndClose()
    {
        if (RootViewport.IsMouseCaptured)
        {
            RootViewport.ReleaseMouseCapture();
        }

        SelectedPhysicalRegion = null;
        Close();
    }

    private void UpdateSelectionVisuals(double? explicitWidth = null, double? explicitHeight = null)
    {
        double vw = explicitWidth ?? (RootViewport.ActualWidth > 0 ? RootViewport.ActualWidth : Width);
        double vh = explicitHeight ?? (RootViewport.ActualHeight > 0 ? RootViewport.ActualHeight : Height);
        if (!double.IsFinite(vw) || vw <= 0)
        {
            vw = Math.Max(1.0, _monitorPhysRect.Width / _dpiScale);
        }

        if (!double.IsFinite(vh) || vh <= 0)
        {
            vh = Math.Max(1.0, _monitorPhysRect.Height / _dpiScale);
        }

        var fullRect = new Rect(0, 0, vw, vh);
        var fullGeo = new RectangleGeometry(fullRect);

        if (_startPoint is null || _endPoint is null)
        {
            fullGeo.Freeze();
            ScrimPath.Data = fullGeo;
            SelectionBorder.Visibility = Visibility.Collapsed;
            DimensionBadge.Visibility = Visibility.Collapsed;
            return;
        }

        Rect selDip = RegionCoordinateMath.NormalizeRect(_startPoint.Value, _endPoint.Value);
        double clampedX = Math.Clamp(selDip.X, 0, vw);
        double clampedY = Math.Clamp(selDip.Y, 0, vh);
        double clampedW = Math.Clamp(selDip.Right, 0, vw) - clampedX;
        double clampedH = Math.Clamp(selDip.Bottom, 0, vh) - clampedY;
        var clampedDip = new Rect(clampedX, clampedY, Math.Max(0, clampedW), Math.Max(0, clampedH));

        if (clampedDip.Width >= 1 && clampedDip.Height >= 1)
        {
            var holeGeo = new RectangleGeometry(clampedDip);
            var combined = new CombinedGeometry(GeometryCombineMode.Exclude, fullGeo, holeGeo);
            combined.Freeze();
            ScrimPath.Data = combined;

            Canvas.SetLeft(SelectionBorder, clampedDip.Left);
            Canvas.SetTop(SelectionBorder, clampedDip.Top);
            SelectionBorder.Width = clampedDip.Width;
            SelectionBorder.Height = clampedDip.Height;
            SelectionBorder.Visibility = Visibility.Visible;

            int physW = Math.Max(1, (int)Math.Round(clampedDip.Width * _dpiScale));
            int physH = Math.Max(1, (int)Math.Round(clampedDip.Height * _dpiScale));
            DimensionLabel.Text = $"{physW} × {physH} px";
            DimensionBadge.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
            double bw = DimensionBadge.DesiredSize.Width;
            double bh = DimensionBadge.DesiredSize.Height;

            double bx = Math.Clamp(clampedDip.Left, 8, Math.Max(8, vw - bw - 8));
            double by = clampedDip.Top >= bh + 12
                ? clampedDip.Top - bh - 6
                : Math.Min(vh - bh - 8, clampedDip.Bottom + 6);

            Canvas.SetLeft(DimensionBadge, bx);
            Canvas.SetTop(DimensionBadge, Math.Max(8, by));
            DimensionBadge.Visibility = Visibility.Visible;
        }
        else
        {
            fullGeo.Freeze();
            ScrimPath.Data = fullGeo;
            SelectionBorder.Visibility = Visibility.Collapsed;
            DimensionBadge.Visibility = Visibility.Collapsed;
        }
    }

    private static IntPtr ResolveNonBabilForegroundHwnd(Func<IntPtr, bool>? isBabilHwnd)
    {
        IntPtr fg = OverlayWin32Native.GetForegroundWindow();
        if (fg == IntPtr.Zero || !OverlayWin32Native.IsWindow(fg))
        {
            return IntPtr.Zero;
        }

        if (isBabilHwnd?.Invoke(fg) == true)
        {
            return IntPtr.Zero;
        }

        var sb = new StringBuilder(256);
        int len = OverlayWin32Native.GetClassNameW(fg, sb, sb.Capacity);
        if (len > 0 && ShellClasses.Contains(sb.ToString()))
        {
            return IntPtr.Zero;
        }

        return fg;
    }
}
