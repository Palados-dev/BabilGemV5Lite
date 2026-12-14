using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace BabilDesktop.Shared.Interop;

/// <summary>
/// Configures Windows 10/11 frameless WindowChrome windows with DWM rounded corners,
/// dark/light immersive title attribute, and work-area-clamped WM_GETMINMAXINFO maximizing.
/// </summary>
public static class WindowChromeHelper
{
    private const int WM_GETMINMAXINFO = 0x0024;
    private const uint MONITOR_DEFAULTTONEAREST = 0x00000002;

    private const int DWMWA_USE_IMMERSIVE_DARK_MODE_PRE20H1 = 19;
    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
    private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
    private const int DWMWCP_DONOTROUND = 1;
    private const int DWMWCP_ROUND = 2;

    public static void AttachFramelessWindow(Window window, bool isDarkTheme)
    {
        ArgumentNullException.ThrowIfNull(window);

        void ApplyAttributes()
        {
            IntPtr hwnd = new WindowInteropHelper(window).Handle;
            if (hwnd == IntPtr.Zero)
            {
                return;
            }

            SetDarkModeAttribute(hwnd, isDarkTheme);
            SetCornerPreference(hwnd, window.WindowState == WindowState.Maximized ? DWMWCP_DONOTROUND : DWMWCP_ROUND);
        }

        window.SourceInitialized += (_, _) =>
        {
            IntPtr hwnd = new WindowInteropHelper(window).Handle;
            if (hwnd != IntPtr.Zero)
            {
                HwndSource.FromHwnd(hwnd)?.AddHook(WndProc);
                ApplyAttributes();
            }
        };

        window.StateChanged += (_, _) =>
        {
            IntPtr hwnd = new WindowInteropHelper(window).Handle;
            if (hwnd != IntPtr.Zero)
            {
                SetCornerPreference(hwnd, window.WindowState == WindowState.Maximized ? DWMWCP_DONOTROUND : DWMWCP_ROUND);
            }
        };
    }

    public static void UpdateThemeAppearance(Window window, bool isDarkTheme)
    {
        IntPtr hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd != IntPtr.Zero)
        {
            SetDarkModeAttribute(hwnd, isDarkTheme);
        }
    }

    private static void SetDarkModeAttribute(IntPtr hwnd, bool isDark)
    {
        int val = isDark ? 1 : 0;
        if (DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref val, sizeof(int)) != 0)
        {
            DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_PRE20H1, ref val, sizeof(int));
        }
    }

    private static void SetCornerPreference(IntPtr hwnd, int preference)
    {
        try
        {
            DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ref preference, sizeof(int));
        }
        catch
        {
            // Attribute unsupported on Windows 10 builds; ignore safely.
        }
    }

    private static IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WM_GETMINMAXINFO)
        {
            ApplyWorkAreaMaxBounds(hwnd, lParam);
            handled = true;
        }

        return IntPtr.Zero;
    }

    private static void ApplyWorkAreaMaxBounds(IntPtr hwnd, IntPtr lParam)
    {
        IntPtr monitor = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST);
        if (monitor == IntPtr.Zero)
        {
            return;
        }

        var info = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
        if (!GetMonitorInfoW(monitor, ref info))
        {
            return;
        }

        MINMAXINFO mmi = Marshal.PtrToStructure<MINMAXINFO>(lParam);
        RECT work = info.rcWork;
        RECT mon = info.rcMonitor;

        mmi.ptMaxPosition.X = Math.Abs(work.Left - mon.Left);
        mmi.ptMaxPosition.Y = Math.Abs(work.Top - mon.Top);
        mmi.ptMaxSize.X = Math.Abs(work.Right - work.Left);
        mmi.ptMaxSize.Y = Math.Abs(work.Bottom - work.Top);

        Marshal.StructureToPtr(mmi, lParam, true);
    }

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

    [DllImport("user32.dll")]
    private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);

    [DllImport("user32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetMonitorInfoW(IntPtr hMonitor, ref MONITORINFO lpmi);

    [StructLayout(LayoutKind.Sequential)]
    private struct POINT
    {
        public int X;
        public int Y;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct RECT
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MINMAXINFO
    {
        public POINT ptReserved;
        public POINT ptMaxSize;
        public POINT ptMaxPosition;
        public POINT ptMinTrackSize;
        public POINT ptMaxTrackSize;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    private struct MONITORINFO
    {
        public int cbSize;
        public RECT rcMonitor;
        public RECT rcWork;
        public uint dwFlags;
    }
}
