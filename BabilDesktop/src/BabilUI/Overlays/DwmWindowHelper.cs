using System.Windows;
using System.Windows.Interop;
using BabilDesktop.Shared.Interop;

namespace BabilUI.Overlays;

/// <summary>
/// Enforces DWM glass compositing, Win32 extended styles, and WDA_EXCLUDEFROMCAPTURE (0x11)
/// across SourceInitialized, Loaded, and IsVisibleChanged on every overlay window.
/// </summary>
public sealed class DwmWindowHelper
{
    private readonly Window _window;
    private readonly Action<string, string>? _onError;
    private bool _clickThrough;

    public IntPtr Hwnd { get; private set; }
    public uint LastAffinity { get; private set; }
    public bool IsWdaVerified { get; private set; }
    public bool IsClickThrough => _clickThrough;

    public DwmWindowHelper(Window window, bool clickThrough, Action<string, string>? onError = null)
    {
        _window = window ?? throw new ArgumentNullException(nameof(window));
        _clickThrough = clickThrough;
        _onError = onError;

        _window.SourceInitialized += OnSourceInitialized;
        _window.Loaded += OnLoadedOrShown;
        _window.IsVisibleChanged += OnIsVisibleChanged;
    }

    public void SetClickThrough(bool clickThrough)
    {
        if (_clickThrough == clickThrough)
        {
            return;
        }

        _clickThrough = clickThrough;
        if (Hwnd != IntPtr.Zero && OverlayWin32Native.IsWindow(Hwnd))
        {
            OverlayWin32Native.ApplyExtendedStyles(Hwnd, _clickThrough);
            VerifyAffinity();
        }
    }

    public IntPtr EnsureInitializedHandle()
    {
        if (Hwnd == IntPtr.Zero)
        {
            Hwnd = new WindowInteropHelper(_window).EnsureHandle();
        }

        if (Hwnd != IntPtr.Zero && !IsWdaVerified)
        {
            EnforceAll();
        }

        return Hwnd;
    }

    public bool VerifyAffinity()
    {
        if (Hwnd == IntPtr.Zero)
        {
            return false;
        }

        if (OverlayWin32Native.GetWindowDisplayAffinity(Hwnd, out uint current) &&
            current == OverlayWin32Native.WDA_EXCLUDEFROMCAPTURE)
        {
            LastAffinity = current;
            IsWdaVerified = true;
            return true;
        }

        bool ok = OverlayWin32Native.ApplyAndVerifyExcludeFromCapture(Hwnd, out uint aff, out int err);
        LastAffinity = aff;
        IsWdaVerified = ok;
        if (!ok)
        {
            _onError?.Invoke(
                "WDA_FAILED",
                $"SetWindowDisplayAffinity(0x11) verification failed on {_window.GetType().Name} (hwnd=0x{Hwnd:X}, aff=0x{aff:X}, err={err}).");
        }

        return ok;
    }

    private void OnSourceInitialized(object? sender, EventArgs e)
    {
        Hwnd = new WindowInteropHelper(_window).Handle;
        EnforceAll();
    }

    private void OnLoadedOrShown(object? sender, RoutedEventArgs e)
    {
        EnforceStylesAndAffinity();
    }

    private void OnIsVisibleChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (_window.IsVisible)
        {
            EnforceAll();
        }
    }

    private void EnforceAll()
    {
        if (Hwnd == IntPtr.Zero)
        {
            return;
        }

        OverlayWin32Native.EnableDwmGlass(Hwnd);
        EnforceStylesAndAffinity();
    }

    private void EnforceStylesAndAffinity()
    {
        if (Hwnd == IntPtr.Zero)
        {
            return;
        }

        OverlayWin32Native.ApplyExtendedStyles(Hwnd, _clickThrough);
        VerifyAffinity();
    }
}
