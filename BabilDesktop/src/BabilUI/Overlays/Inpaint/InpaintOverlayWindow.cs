using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Windows.Threading;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Ipc;

namespace BabilUI.Overlays.Inpaint;

/// <summary>
/// Pure Win32 click-through DirectComposition window rendering premultiplied BGRA32 inpaint frames
/// from Python shared memory with zero-copy pointer acquisition and WDA_EXCLUDEFROMCAPTURE.
/// </summary>
public sealed unsafe class InpaintOverlayWindow : IDisposable
{
    private const string WindowClassName = "BabilUI.InpaintOverlayClass";
    private static readonly object ClassLock = new();
    private static ushort _classAtom;

    private readonly Dispatcher _dispatcher;
    private readonly SharedMemoryFrameReader _shmReader = new();
    private readonly DispatcherTimer _autoHideTimer;
    private readonly Action<string, string>? _onError;
    private DirectCompositionBitmapRenderer? _renderer;
    private long _lastSeq;
    private bool _disposed;

    public IntPtr Hwnd { get; private set; }
    public uint LastAffinity { get; private set; }
    public bool IsWdaVerified { get; private set; }
    public bool IsVisible { get; private set; }
    public PixelRect LastBounds { get; private set; }

    public InpaintOverlayWindow(Dispatcher dispatcher, Action<string, string>? onError = null)
    {
        _dispatcher = dispatcher ?? throw new ArgumentNullException(nameof(dispatcher));
        _onError = onError;
        _autoHideTimer = new DispatcherTimer(DispatcherPriority.Normal, _dispatcher);
        _autoHideTimer.Tick += OnAutoHideTick;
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
            "BabilInpaintOverlay",
            OverlayWin32Native.WS_POPUP,
            0,
            0,
            1,
            1,
            ownerHwnd,
            IntPtr.Zero,
            hInst,
            IntPtr.Zero);

        if (Hwnd == IntPtr.Zero)
        {
            int err = Marshal.GetLastWin32Error();
            throw new Win32Exception(err, $"CreateWindowExW failed for InpaintOverlayWindow (err={err}).");
        }

        if (!OverlayWin32Native.SetLayeredWindowAttributes(Hwnd, 0, 255, OverlayWin32Native.LWA_ALPHA))
        {
            int err = Marshal.GetLastWin32Error();
            _onError?.Invoke("INPAINT_LWA_FAILED", $"SetLayeredWindowAttributes failed on InpaintOverlayWindow (err={err}).");
        }

        VerifyAffinity();
        _renderer = new DirectCompositionBitmapRenderer(Hwnd, _onError);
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
                "INPAINT_WDA_FAILED",
                $"SetWindowDisplayAffinity(0x11) verification failed on InpaintOverlayWindow (hwnd=0x{Hwnd:X}, aff=0x{aff:X}, err={err}).");
        }

        return ok;
    }

    public bool PresentFromSharedMemory(InpaintPresentPayload payload)
    {
        ArgumentNullException.ThrowIfNull(payload);
        if (_disposed)
        {
            return false;
        }

        if (payload.Seq > 0 && payload.Seq < _lastSeq)
        {
            return false;
        }

        EnsureInitializedHandle();
        int displayW = payload.DisplayW > 0 ? payload.DisplayW : payload.W;
        int displayH = payload.DisplayH > 0 ? payload.DisplayH : payload.H;
        if (displayW <= 0 || displayH <= 0)
        {
            return false;
        }

        bool rendered = false;
        bool readOk = _shmReader.TryReadFrame(payload, (ptr, imgW, imgH, stride) =>
        {
            rendered = PresentPointerInternal(ptr, payload.X, payload.Y, imgW, imgH, stride, displayW, displayH);
        });

        if (!readOk || !rendered)
        {
            return false;
        }

        if (payload.Seq > 0)
        {
            _lastSeq = payload.Seq;
        }

        UpdateAutoHideTimer(payload.AutoHideS);
        return true;
    }

    public bool PresentRawBgra(
        ReadOnlySpan<byte> bgra,
        int x,
        int y,
        int imgW,
        int imgH,
        int displayW,
        int displayH,
        double? autoHideSeconds = null)
    {
        if (_disposed || imgW <= 0 || imgH <= 0 || bgra.Length < imgW * imgH * 4)
        {
            return false;
        }

        EnsureInitializedHandle();
        bool rendered;
        fixed (byte* ptr = bgra)
        {
            rendered = PresentPointerInternal((IntPtr)ptr, x, y, imgW, imgH, imgW * 4, displayW, displayH);
        }

        if (rendered)
        {
            UpdateAutoHideTimer(autoHideSeconds);
        }

        return rendered;
    }

    public void Hide()
    {
        _autoHideTimer.Stop();
        if (_disposed || Hwnd == IntPtr.Zero)
        {
            IsVisible = false;
            return;
        }

        _renderer?.Clear();
        OverlayWin32Native.ShowWindow(Hwnd, OverlayWin32Native.SW_HIDE);
        IsVisible = false;
    }

    internal byte[]? ReadSharedMemoryCopyForTest(InpaintPresentPayload payload) =>
        _shmReader.CopyFrameBytes(payload);

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        IsVisible = false;
        _autoHideTimer.Stop();
        _autoHideTimer.Tick -= OnAutoHideTick;

        _renderer?.Dispose();
        _renderer = null;
        _shmReader.Dispose();

        if (Hwnd != IntPtr.Zero && OverlayWin32Native.IsWindow(Hwnd))
        {
            OverlayWin32Native.DestroyWindow(Hwnd);
        }

        Hwnd = IntPtr.Zero;
    }

    private bool PresentPointerInternal(IntPtr ptr, int x, int y, int imgW, int imgH, int stride, int displayW, int displayH)
    {
        if (_renderer is null || Hwnd == IntPtr.Zero)
        {
            return false;
        }

        int targetW = Math.Max(1, displayW);
        int targetH = Math.Max(1, displayH);

        if (!IsVisible)
        {
            OverlayWin32Native.ShowWindow(Hwnd, OverlayWin32Native.SW_SHOWNOACTIVATE);
            IsVisible = true;
        }

        LastBounds = new PixelRect(x, y, targetW, targetH);
        OverlayWin32Native.SetWindowPos(
            Hwnd,
            OverlayWin32Native.HWND_TOPMOST,
            x,
            y,
            targetW,
            targetH,
            OverlayWin32Native.SWP_NOACTIVATE | OverlayWin32Native.SWP_SHOWWINDOW);

        VerifyAffinity();
        return _renderer.PresentBgra(ptr, imgW, imgH, stride, targetW, targetH);
    }

    private void UpdateAutoHideTimer(double? autoHideSeconds)
    {
        _autoHideTimer.Stop();
        if (autoHideSeconds is double s && s > 0)
        {
            _autoHideTimer.Interval = TimeSpan.FromSeconds(Math.Clamp(s, 0.2, 60.0));
            _autoHideTimer.Start();
        }
    }

    private void OnAutoHideTick(object? sender, EventArgs e)
    {
        Hide();
    }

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
                lpfnWndProc = &InpaintWndProc,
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
    private static IntPtr InpaintWndProc(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam)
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
