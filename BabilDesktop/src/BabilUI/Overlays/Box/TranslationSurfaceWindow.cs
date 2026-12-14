using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using BabilDesktop.Shared.Interop;

namespace BabilUI.Overlays.Box;

/// <summary>
/// Pure Win32 DirectComposition translation surface window enforcing cross-process click-through
/// (WS_EX_NOREDIRECTIONBITMAP | WS_EX_LAYERED | WS_EX_TRANSPARENT + LWA_ALPHA=255) and WDA (0x11).
/// </summary>
public sealed unsafe class TranslationSurfaceWindow : IDisposable
{
    private const string WindowClassName = "BabilUI.BoxTranslationSurfaceClass";
    private static readonly object ClassLock = new();
    private static ushort _classAtom;

    private readonly Action<string, string>? _onError;
    private DirectCompositionSurfaceRenderer? _renderer;
    private BoxOverlayStateSnapshot? _lastSnapshot;
    private PixelRect _bounds = new(560, 760, 800, 122);
    private double _dpiScale = 1.0;
    private bool _barHidden;
    private bool _disposed;

    public IntPtr Hwnd { get; private set; }
    public uint LastAffinity { get; private set; }
    public bool IsWdaVerified { get; private set; }
    public bool IsVisible { get; private set; }

    public TranslationSurfaceWindow(Action<string, string>? onError = null)
    {
        _onError = onError;
    }

    public IntPtr EnsureInitializedHandle(IntPtr ownerHwnd = default)
    {
        if (_disposed)
        {
            return IntPtr.Zero;
        }

        if (Hwnd != IntPtr.Zero)
        {
            return Hwnd;
        }

        EnsureWindowClassRegistered();
        IntPtr hInst = OverlayWin32Native.GetModuleHandleW(null);
        uint exStyle = (uint)(
            OverlayWin32Native.WS_EX_NOREDIRECTIONBITMAP |
            OverlayWin32Native.WS_EX_LAYERED |
            OverlayWin32Native.WS_EX_TRANSPARENT |
            OverlayWin32Native.WS_EX_NOACTIVATE |
            OverlayWin32Native.WS_EX_TOOLWINDOW |
            OverlayWin32Native.WS_EX_TOPMOST);

        Hwnd = OverlayWin32Native.CreateWindowExW(
            exStyle,
            WindowClassName,
            "BabilTranslationSurface",
            OverlayWin32Native.WS_POPUP,
            _bounds.X,
            _bounds.Y,
            Math.Max(1, _bounds.Width),
            Math.Max(1, _bounds.Height),
            ownerHwnd,
            IntPtr.Zero,
            hInst,
            IntPtr.Zero);

        if (Hwnd == IntPtr.Zero)
        {
            int err = Marshal.GetLastWin32Error();
            throw new Win32Exception(err, $"CreateWindowExW failed for TranslationSurfaceWindow (err={err}).");
        }

        if (!OverlayWin32Native.SetLayeredWindowAttributes(Hwnd, 0, 255, OverlayWin32Native.LWA_ALPHA))
        {
            int err = Marshal.GetLastWin32Error();
            _onError?.Invoke("LWA_FAILED", $"SetLayeredWindowAttributes failed on TranslationSurfaceWindow (err={err}).");
        }

        VerifyAffinity();
        _renderer = new DirectCompositionSurfaceRenderer(Hwnd, _onError);
        return Hwnd;
    }

    public bool VerifyAffinity()
    {
        if (Hwnd == IntPtr.Zero || !OverlayWin32Native.IsWindow(Hwnd))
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
                $"SetWindowDisplayAffinity(0x11) verification failed on TranslationSurfaceWindow (hwnd=0x{Hwnd:X}, aff=0x{aff:X}, err={err}).");
        }

        return ok;
    }

    public void Show()
    {
        if (_disposed)
        {
            return;
        }

        EnsureInitializedHandle();
        OverlayWin32Native.ShowWindow(Hwnd, OverlayWin32Native.SW_SHOWNOACTIVATE);
        IsVisible = true;
        VerifyAffinity();

        if (_lastSnapshot is not null)
        {
            _renderer?.Render(_lastSnapshot, _bounds.Width, _bounds.Height, _dpiScale, _barHidden);
        }
    }

    public void SetBarHiddenState(bool barHidden)
    {
        if (_disposed || _barHidden == barHidden)
        {
            return;
        }

        _barHidden = barHidden;
        if (IsVisible && _lastSnapshot is not null)
        {
            _renderer?.Render(_lastSnapshot, _bounds.Width, _bounds.Height, _dpiScale, _barHidden);
        }
    }

    public void Hide()
    {
        if (_disposed || Hwnd == IntPtr.Zero)
        {
            IsVisible = false;
            return;
        }

        OverlayWin32Native.ShowWindow(Hwnd, OverlayWin32Native.SW_HIDE);
        IsVisible = false;
    }

    public void ApplyState(BoxOverlayStateSnapshot snapshot, double? dpiScale = null)
    {
        if (_disposed)
        {
            return;
        }

        double nextScale = dpiScale is >= 0.5 && double.IsFinite(dpiScale.Value)
            ? dpiScale.Value
            : _dpiScale;
        bool scaleChanged = Math.Abs(_dpiScale - nextScale) > 0.001;
        bool visualChanged = _lastSnapshot is null || HasSurfaceVisualChange(_lastSnapshot, snapshot) || scaleChanged;
        _dpiScale = nextScale;
        _lastSnapshot = snapshot;

        if (IsVisible && visualChanged)
        {
            _renderer?.Render(snapshot, _bounds.Width, _bounds.Height, _dpiScale, _barHidden);
        }
    }

    public int MeasureRequiredSurfaceHeightPhys(BoxOverlayStateSnapshot snapshot, int physicalWidth, double dpiScale) =>
        _renderer?.MeasureRequiredSurfaceHeightPhys(snapshot, physicalWidth, dpiScale) ?? 0;

    public void UpdateBoundsAndRender(PixelRect bounds, double dpiScale)
    {
        if (_disposed)
        {
            return;
        }

        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;
        bool sizeOrDpiChanged =
            _bounds.Width != bounds.Width ||
            _bounds.Height != bounds.Height ||
            Math.Abs(_dpiScale - effectiveScale) > 0.001;

        _bounds = bounds;
        _dpiScale = effectiveScale;

        if (IsVisible && sizeOrDpiChanged && _lastSnapshot is not null)
        {
            _renderer?.Render(_lastSnapshot, _bounds.Width, _bounds.Height, _dpiScale, _barHidden);
        }
    }

    public void Close() => Dispose();

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        IsVisible = false;

        _renderer?.Dispose();
        _renderer = null;

        if (Hwnd != IntPtr.Zero && OverlayWin32Native.IsWindow(Hwnd))
        {
            OverlayWin32Native.DestroyWindow(Hwnd);
        }

        Hwnd = IntPtr.Zero;
    }

    private static bool HasSurfaceVisualChange(BoxOverlayStateSnapshot prev, BoxOverlayStateSnapshot next) =>
        prev.Mode != next.Mode ||
        Math.Abs(prev.BgOpacity - next.BgOpacity) > 0.0001 ||
        Math.Abs(prev.TextOpacity - next.TextOpacity) > 0.0001 ||
        !string.Equals(prev.FontFamily, next.FontFamily, StringComparison.Ordinal) ||
        prev.FontSize != next.FontSize ||
        prev.FontBold != next.FontBold ||
        prev.FontStroke != next.FontStroke ||
        prev.TextAlign != next.TextAlign ||
        prev.DynamicExpand != next.DynamicExpand ||
        !string.Equals(prev.TextColorOverride, next.TextColorOverride, StringComparison.Ordinal) ||
        !string.Equals(prev.StrokeColorOverride, next.StrokeColorOverride, StringComparison.Ordinal) ||
        !string.Equals(prev.CurrentText, next.CurrentText, StringComparison.Ordinal) ||
        !ReferenceEquals(prev.Theme, next.Theme);

    private static void EnsureWindowClassRegistered()
    {
        if (_classAtom != 0)
        {
            return;
        }

        lock (ClassLock)
        {
            if (_classAtom != 0)
            {
                return;
            }

            var wc = new OverlayWin32Native.WNDCLASSEXW
            {
                cbSize = (uint)Marshal.SizeOf<OverlayWin32Native.WNDCLASSEXW>(),
                lpfnWndProc = &SurfaceWndProc,
                hInstance = OverlayWin32Native.GetModuleHandleW(null),
                lpszClassName = WindowClassName
            };

            _classAtom = OverlayWin32Native.RegisterClassExW(ref wc);
            if (_classAtom == 0)
            {
                int err = Marshal.GetLastWin32Error();
                throw new Win32Exception(err, $"RegisterClassExW failed for {WindowClassName} (err={err}).");
            }
        }
    }

    [UnmanagedCallersOnly(CallConvs = [typeof(CallConvStdcall)])]
    private static IntPtr SurfaceWndProc(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam)
    {
        switch (msg)
        {
            case OverlayWin32Native.WM_NCHITTEST:
                return OverlayWin32Native.HTTRANSPARENT;

            case OverlayWin32Native.WM_MOUSEACTIVATE:
                return new IntPtr(OverlayWin32Native.MA_NOACTIVATE);

            case OverlayWin32Native.WM_ERASEBKGND:
                return new IntPtr(1);

            case OverlayWin32Native.WM_PAINT:
                OverlayWin32Native.BeginPaint(hWnd, out OverlayWin32Native.PAINTSTRUCT ps);
                OverlayWin32Native.EndPaint(hWnd, ref ps);
                return IntPtr.Zero;

            default:
                return OverlayWin32Native.DefWindowProcW(hWnd, msg, wParam, lParam);
        }
    }
}
