using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using BabilBoxOverlay.Interop;

namespace BabilBoxOverlay.Windows;

/// <summary>
/// Enables selective keyboard focus inside a SearchBox on WS_EX_NOACTIVATE flyout windows
/// without stealing game/target focus on non-search clicks or leaving WS_EX_NOACTIVATE cleared.
/// </summary>
internal sealed class PopupSearchFocusHelper
{
    private readonly Window _window;
    private readonly DwmWindowHelper _dwmHelper;
    private readonly FrameworkElement _searchRegion;
    private readonly TextBox _searchBox;
    private bool _hookAttached;

    internal Point? TestCursorScreenPoint { get; set; }

    public PopupSearchFocusHelper(
        Window window,
        DwmWindowHelper dwmHelper,
        FrameworkElement searchRegion,
        TextBox searchBox)
    {
        _window = window ?? throw new ArgumentNullException(nameof(window));
        _dwmHelper = dwmHelper ?? throw new ArgumentNullException(nameof(dwmHelper));
        _searchRegion = searchRegion ?? throw new ArgumentNullException(nameof(searchRegion));
        _searchBox = searchBox ?? throw new ArgumentNullException(nameof(searchBox));

        _window.SourceInitialized += OnSourceInitialized;
        _window.IsVisibleChanged += OnWindowIsVisibleChanged;
        _window.Deactivated += OnWindowDeactivated;
        _searchRegion.PreviewMouseLeftButtonDown += OnSearchRegionMouseDown;

        AttachHookIfHandleExists();
    }

    public void AttachHookIfHandleExists()
    {
        if (_hookAttached)
        {
            return;
        }

        IntPtr hwnd = new WindowInteropHelper(_window).Handle;
        if (hwnd != IntPtr.Zero && HwndSource.FromHwnd(hwnd) is { } src)
        {
            src.AddHook(WndProcHook);
            _hookAttached = true;
        }
    }

    private void OnSourceInitialized(object? sender, EventArgs e)
    {
        AttachHookIfHandleExists();
    }

    private IntPtr WndProcHook(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == Win32Native.WM_MOUSEACTIVATE)
        {
            if (IsCursorOverSearchRegion())
            {
                Win32Native.SetNoActivate(hwnd, noActivate: false);
                handled = true;
                return new IntPtr(Win32Native.MA_ACTIVATE);
            }

            Win32Native.SetNoActivate(hwnd, noActivate: true);
            handled = true;
            return new IntPtr(Win32Native.MA_NOACTIVATE);
        }

        return IntPtr.Zero;
    }

    private bool IsCursorOverSearchRegion()
    {
        if (!_window.IsVisible || !_searchRegion.IsVisible)
        {
            return false;
        }

        Point screenPt;
        if (TestCursorScreenPoint is { } overridePt)
        {
            screenPt = overridePt;
        }
        else
        {
            if (!Win32Native.GetCursorPos(out Win32Native.POINT pt))
            {
                return false;
            }

            screenPt = new Point(pt.X, pt.Y);
        }

        try
        {
            Point local = _searchRegion.PointFromScreen(screenPt);
            return local.X >= 0 &&
                   local.Y >= 0 &&
                   local.X <= _searchRegion.ActualWidth &&
                   local.Y <= _searchRegion.ActualHeight;
        }
        catch (InvalidOperationException)
        {
            return false;
        }
    }

    private void OnSearchRegionMouseDown(object sender, MouseButtonEventArgs e)
    {
        IntPtr hwnd = _dwmHelper.EnsureInitializedHandle();
        Win32Native.SetNoActivate(hwnd, noActivate: false);

        if (!_window.IsActive)
        {
            Win32Native.SetForegroundWindow(hwnd);
            _window.Activate();
        }

        if (!_searchBox.IsKeyboardFocusWithin)
        {
            _searchBox.Focus();
            Keyboard.Focus(_searchBox);
        }
    }

    private void OnWindowIsVisibleChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (!_window.IsVisible)
        {
            RestoreNoActivate();
        }
    }

    private void OnWindowDeactivated(object? sender, EventArgs e)
    {
        RestoreNoActivate();
    }

    private void RestoreNoActivate()
    {
        if (_searchBox.IsKeyboardFocusWithin)
        {
            Keyboard.ClearFocus();
        }

        IntPtr hwnd = new WindowInteropHelper(_window).Handle;
        if (hwnd != IntPtr.Zero)
        {
            Win32Native.SetNoActivate(hwnd, noActivate: true);
        }
    }
}
