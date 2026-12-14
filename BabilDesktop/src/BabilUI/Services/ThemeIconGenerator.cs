using System.IO;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using BabilDesktop.Shared.Theme;

namespace BabilUI.Services;

/// <summary>
/// Generates the theme-adaptive Tower of Babel vector logo, multi-resolution ICO payload,
/// and live Win32 taskbar/titlebar icons bound to the active ThemePalette.
/// </summary>
public static class ThemeIconGenerator
{
    public const string ResourceKeyLogoImageSource = "ThemeLogoImageSource";
    public const string DefaultAppUserModelId = "Palados.BabilGemV5Lite";

    private static readonly int[] IcoSizes = [16, 24, 32, 48, 64, 128, 256];
    private static readonly ConditionalWeakTable<Window, WindowIconHandleState> WindowIconStates = new();

    private const int WmSetIcon = 0x0080;
    private static readonly IntPtr IconSmall = new(0);
    private static readonly IntPtr IconBig = new(1);

    private sealed class WindowIconHandleState
    {
        public IntPtr SmallIcon;
        public IntPtr BigIcon;
        public bool Hooked;

        public void ReleaseHandles()
        {
            if (SmallIcon != IntPtr.Zero)
            {
                DestroyIcon(SmallIcon);
                SmallIcon = IntPtr.Zero;
            }

            if (BigIcon != IntPtr.Zero)
            {
                DestroyIcon(BigIcon);
                BigIcon = IntPtr.Zero;
            }
        }
    }

    public static void ApplyAppUserModelId(string appId = DefaultAppUserModelId)
    {
        if (string.IsNullOrWhiteSpace(appId))
        {
            return;
        }

        try
        {
            _ = SetCurrentProcessExplicitAppUserModelID(appId);
        }
        catch
        {
            // Ignore shell registration errors on restricted environments.
        }
    }

    public static BitmapSource CreateLogoImageSource(ThemePalette palette, int pixelSize = 64)
    {
        ArgumentNullException.ThrowIfNull(palette);
        int size = Math.Clamp(pixelSize, 16, 512);

        DrawingVisual visual = new();
        using (DrawingContext dc = visual.RenderOpen())
        {
            double scale = size / 100.0;
            dc.PushTransform(new ScaleTransform(scale, scale));
            DrawTowerOfBabelLogo(dc, palette);
            dc.Pop();
        }

        var rtb = new RenderTargetBitmap(size, size, 96, 96, PixelFormats.Pbgra32);
        rtb.Render(visual);
        rtb.Freeze();
        return rtb;
    }

    public static void ApplyToResources(ThemePalette palette, ResourceDictionary resources)
    {
        ArgumentNullException.ThrowIfNull(palette);
        ArgumentNullException.ThrowIfNull(resources);
        resources[ResourceKeyLogoImageSource] = CreateLogoImageSource(palette, 96);
    }

    public static void ApplyToApplication(ThemePalette palette)
    {
        ArgumentNullException.ThrowIfNull(palette);
        if (Application.Current is not { } app)
        {
            return;
        }

        ApplyToResources(palette, app.Resources);

        foreach (Window win in app.Windows)
        {
            if (win.AllowsTransparency && !win.ShowInTaskbar)
            {
                continue;
            }

            ApplyToWindow(win, palette);
        }
    }

    public static void ApplyToWindow(Window window, ThemePalette palette)
    {
        ArgumentNullException.ThrowIfNull(window);
        ArgumentNullException.ThrowIfNull(palette);

        BitmapSource wpfIcon = CreateLogoImageSource(palette, 64);
        window.Icon = wpfIcon;

        IntPtr hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero)
        {
            return;
        }

        WindowIconHandleState state = WindowIconStates.GetOrCreateValue(window);
        if (!state.Hooked)
        {
            state.Hooked = true;
            window.Closed += (_, _) => state.ReleaseHandles();
        }

        IntPtr newBig = CreateHIconFromBitmap(CreateLogoImageSource(palette, 48));
        IntPtr newSmall = CreateHIconFromBitmap(CreateLogoImageSource(palette, 16));

        IntPtr oldBig = state.BigIcon;
        IntPtr oldSmall = state.SmallIcon;

        if (newBig != IntPtr.Zero)
        {
            SendMessage(hwnd, WmSetIcon, IconBig, newBig);
            state.BigIcon = newBig;
        }

        if (newSmall != IntPtr.Zero)
        {
            SendMessage(hwnd, WmSetIcon, IconSmall, newSmall);
            state.SmallIcon = newSmall;
        }

        if (oldBig != IntPtr.Zero)
        {
            DestroyIcon(oldBig);
        }

        if (oldSmall != IntPtr.Zero)
        {
            DestroyIcon(oldSmall);
        }
    }

    public static byte[] CreateMultiSizeIcoBytes(ThemePalette palette)
    {
        ArgumentNullException.ThrowIfNull(palette);

        var frames = new List<(int Size, byte[] PngBytes)>(IcoSizes.Length);
        foreach (int size in IcoSizes)
        {
            BitmapSource bmp = CreateLogoImageSource(palette, size);
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(bmp));
            using var pngMs = new MemoryStream();
            encoder.Save(pngMs);
            frames.Add((size, pngMs.ToArray()));
        }

        using var outMs = new MemoryStream();
        using var writer = new BinaryWriter(outMs);

        // ICONDIR header: reserved (0), type (1 = icon), image count.
        writer.Write((ushort)0);
        writer.Write((ushort)1);
        writer.Write((ushort)frames.Count);

        int offset = 6 + (16 * frames.Count);
        foreach ((int size, byte[] png) in frames)
        {
            byte dim = size >= 256 ? (byte)0 : (byte)size;
            writer.Write(dim);              // bWidth
            writer.Write(dim);              // bHeight
            writer.Write((byte)0);          // bColorCount
            writer.Write((byte)0);          // bReserved
            writer.Write((ushort)1);        // wPlanes
            writer.Write((ushort)32);       // wBitCount
            writer.Write((uint)png.Length); // dwBytesInRes
            writer.Write((uint)offset);     // dwImageOffset
            offset += png.Length;
        }

        foreach ((_, byte[] png) in frames)
        {
            writer.Write(png);
        }

        writer.Flush();
        return outMs.ToArray();
    }

    private static void DrawTowerOfBabelLogo(DrawingContext dc, ThemePalette palette)
    {
        Color gradStart = palette.EffectiveGradientStart;
        Color gradMid = palette.EffectiveGradientMid;
        Color gradEnd = palette.EffectiveGradientEnd;

        Color badgeTop = palette.IsLight
            ? ThemePalette.Lighten(palette.Card, 0.04)
            : ThemePalette.Lighten(palette.Card, 0.04);
        Color badgeBottom = palette.IsLight
            ? ThemePalette.Darken(palette.Card, 0.06)
            : ThemePalette.Darken(palette.Sidebar, 0.22);

        var badgeFill = new LinearGradientBrush(badgeTop, badgeBottom, new Point(0.15, 0.0), new Point(0.85, 1.0));
        badgeFill.Freeze();

        var rimBrush = BuildThreeStopBrush(gradStart, gradMid, gradEnd, new Point(0.0, 0.0), new Point(1.0, 1.0));
        var rimPen = new Pen(rimBrush, 3.0);
        rimPen.Freeze();

        // Outer squircle badge.
        dc.DrawRoundedRectangle(badgeFill, rimPen, new Rect(3.5, 3.5, 93.0, 93.0), 23.0, 23.0);

        // Inner soft specular rim.
        Color innerGlowColor = palette.IsLight
            ? Color.FromArgb(80, 255, 255, 255)
            : Color.FromArgb(26, 255, 255, 255);
        var innerPen = new Pen(new SolidColorBrush(innerGlowColor), 1.2);
        innerPen.Freeze();
        dc.DrawRoundedRectangle(null, innerPen, new Rect(6.5, 6.5, 87.0, 87.0), 20.0, 20.0);

        // Ambient glow behind tower silhouette.
        var ambientBrush = new RadialGradientBrush(
            ThemePalette.WithAlpha(gradStart, palette.IsLight ? 0.16 : 0.24),
            Color.FromArgb(0, gradEnd.R, gradEnd.G, gradEnd.B))
        {
            Center = new Point(0.5, 0.56),
            GradientOrigin = new Point(0.5, 0.52),
            RadiusX = 0.44,
            RadiusY = 0.44
        };
        ambientBrush.Freeze();
        dc.DrawEllipse(ambientBrush, null, new Point(50, 56), 36, 36);

        var towerBrush = BuildThreeStopBrush(gradStart, gradMid, gradEnd, new Point(0.0, 1.0), new Point(1.0, 0.0));
        Color facetShadeColor = palette.IsLight
            ? Color.FromArgb(34, 255, 255, 255)
            : Color.FromArgb(46, 255, 255, 255);
        var facetHighlight = new SolidColorBrush(facetShadeColor);
        facetHighlight.Freeze();

        // Tier 1 (Base foundation with twin buttresses + arched gateway).
        var baseGeo = new StreamGeometry();
        using (StreamGeometryContext ctx = baseGeo.Open())
        {
            ctx.BeginFigure(new Point(21, 82), true, true);
            ctx.LineTo(new Point(24, 66), true, false);
            ctx.LineTo(new Point(76, 66), true, false);
            ctx.LineTo(new Point(79, 82), true, false);
            ctx.LineTo(new Point(58, 82), true, false);
            ctx.LineTo(new Point(58, 74.5), true, false);
            ctx.ArcTo(new Point(42, 74.5), new Size(8, 7), 0, false, SweepDirection.Counterclockwise, true, false);
            ctx.LineTo(new Point(42, 82), true, false);
        }
        baseGeo.Freeze();
        dc.DrawGeometry(towerBrush, null, baseGeo);

        // Tier 2 (Middle ziggurat terrace).
        var midGeo = new StreamGeometry();
        using (StreamGeometryContext ctx = midGeo.Open())
        {
            ctx.BeginFigure(new Point(27.5, 61.5), true, true);
            ctx.LineTo(new Point(30.5, 48.5), true, false);
            ctx.LineTo(new Point(69.5, 48.5), true, false);
            ctx.LineTo(new Point(72.5, 61.5), true, false);
        }
        midGeo.Freeze();
        dc.DrawGeometry(towerBrush, null, midGeo);

        // Tier 3 (Upper sanctuary terrace).
        var topGeo = new StreamGeometry();
        using (StreamGeometryContext ctx = topGeo.Open())
        {
            ctx.BeginFigure(new Point(34.5, 44), true, true);
            ctx.LineTo(new Point(37.5, 32), true, false);
            ctx.LineTo(new Point(62.5, 32), true, false);
            ctx.LineTo(new Point(65.5, 44), true, false);
        }
        topGeo.Freeze();
        dc.DrawGeometry(towerBrush, null, topGeo);

        // Left sculptural diagonal highlight ribbon across all three tiers.
        var leftFacet = new StreamGeometry();
        using (StreamGeometryContext ctx = leftFacet.Open())
        {
            ctx.BeginFigure(new Point(37.5, 32), true, true);
            ctx.LineTo(new Point(50, 32), true, false);
            ctx.LineTo(new Point(50, 44), true, false);
            ctx.LineTo(new Point(34.5, 44), true, false);
        }
        leftFacet.Freeze();
        dc.DrawGeometry(facetHighlight, null, leftFacet);

        var midLeftFacet = new StreamGeometry();
        using (StreamGeometryContext ctx = midLeftFacet.Open())
        {
            ctx.BeginFigure(new Point(30.5, 48.5), true, true);
            ctx.LineTo(new Point(45.5, 48.5), true, false);
            ctx.LineTo(new Point(45.5, 61.5), true, false);
            ctx.LineTo(new Point(27.5, 61.5), true, false);
        }
        midLeftFacet.Freeze();
        dc.DrawGeometry(facetHighlight, null, midLeftFacet);

        // Central ascending energy beam inside portal.
        var portalBrush = new SolidColorBrush(palette.IsLight ? palette.Accent : palette.Cyan);
        portalBrush.Freeze();
        dc.DrawRoundedRectangle(portalBrush, null, new Rect(47.8, 72.5, 4.4, 9.5), 2.2, 2.2);

        // Apex radiant translation prism.
        Color prismLight = palette.IsLight ? palette.AccentHover : palette.Cyan;
        Color prismDark = palette.IsLight ? palette.Accent : palette.EffectiveGradientStart;
        var prismBrush = new LinearGradientBrush(prismLight, prismDark, new Point(0.5, 0.0), new Point(0.5, 1.0));
        prismBrush.Freeze();

        var prismGeo = new StreamGeometry();
        using (StreamGeometryContext ctx = prismGeo.Open())
        {
            ctx.BeginFigure(new Point(50, 12.5), true, true);
            ctx.LineTo(new Point(58.5, 21), true, false);
            ctx.LineTo(new Point(50, 28.5), true, false);
            ctx.LineTo(new Point(41.5, 21), true, false);
        }
        prismGeo.Freeze();
        dc.DrawGeometry(prismBrush, null, prismGeo);

        // Subtle twin translation signal arcs framing the apex prism.
        Color arcColor = ThemePalette.WithAlpha(palette.IsLight ? palette.Accent : palette.Cyan, 0.78);
        var arcPen = new Pen(new SolidColorBrush(arcColor), 2.3)
        {
            StartLineCap = PenLineCap.Round,
            EndLineCap = PenLineCap.Round
        };
        arcPen.Freeze();

        DrawArcSegment(dc, arcPen, new Point(37.5, 26.5), new Point(37.5, 15.5), 9.5, SweepDirection.Clockwise);
        DrawArcSegment(dc, arcPen, new Point(62.5, 15.5), new Point(62.5, 26.5), 9.5, SweepDirection.Clockwise);
    }

    private static void DrawArcSegment(DrawingContext dc, Pen pen, Point start, Point end, double radius, SweepDirection dir)
    {
        var geo = new StreamGeometry();
        using (StreamGeometryContext ctx = geo.Open())
        {
            ctx.BeginFigure(start, false, false);
            ctx.ArcTo(end, new Size(radius, radius), 0, false, dir, true, false);
        }
        geo.Freeze();
        dc.DrawGeometry(null, pen, geo);
    }

    private static LinearGradientBrush BuildThreeStopBrush(Color start, Color mid, Color end, Point p0, Point p1)
    {
        var stops = new GradientStopCollection
        {
            new GradientStop(start, 0.0),
            new GradientStop(mid, 0.5),
            new GradientStop(end, 1.0)
        };
        var brush = new LinearGradientBrush(stops, p0, p1);
        brush.Freeze();
        return brush;
    }

    private static IntPtr CreateHIconFromBitmap(BitmapSource source)
    {
        BitmapSource bgra = source.Format == PixelFormats.Bgra32
            ? source
            : new FormatConvertedBitmap(source, PixelFormats.Bgra32, null, 0);

        int width = bgra.PixelWidth;
        int height = bgra.PixelHeight;
        int stride = width * 4;
        byte[] pixels = new byte[stride * height];
        bgra.CopyPixels(pixels, stride, 0);

        var header = new BITMAPV5HEADER
        {
            bV5Size = (uint)Marshal.SizeOf<BITMAPV5HEADER>(),
            bV5Width = width,
            bV5Height = -height, // Top-down DIB matching WPF pixel buffer order.
            bV5Planes = 1,
            bV5BitCount = 32,
            bV5Compression = 3, // BI_BITFIELDS
            bV5RedMask = 0x00FF0000,
            bV5GreenMask = 0x0000FF00,
            bV5BlueMask = 0x000000FF,
            bV5AlphaMask = 0xFF000000
        };

        IntPtr hColor = IntPtr.Zero;
        IntPtr hMask = IntPtr.Zero;
        try
        {
            hColor = CreateDIBSection(IntPtr.Zero, ref header, 0, out IntPtr bits, IntPtr.Zero, 0);
            if (hColor == IntPtr.Zero || bits == IntPtr.Zero)
            {
                return IntPtr.Zero;
            }

            Marshal.Copy(pixels, 0, bits, pixels.Length);
            hMask = CreateBitmap(width, height, 1, 1, IntPtr.Zero);
            if (hMask == IntPtr.Zero)
            {
                return IntPtr.Zero;
            }

            var iconInfo = new ICONINFO
            {
                fIcon = true,
                xHotspot = 0,
                yHotspot = 0,
                hbmMask = hMask,
                hbmColor = hColor
            };
            return CreateIconIndirect(ref iconInfo);
        }
        finally
        {
            if (hMask != IntPtr.Zero)
            {
                DeleteObject(hMask);
            }

            if (hColor != IntPtr.Zero)
            {
                DeleteObject(hColor);
            }
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ICONINFO
    {
        [MarshalAs(UnmanagedType.Bool)]
        public bool fIcon;
        public int xHotspot;
        public int yHotspot;
        public IntPtr hbmMask;
        public IntPtr hbmColor;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BITMAPV5HEADER
    {
        public uint bV5Size;
        public int bV5Width;
        public int bV5Height;
        public ushort bV5Planes;
        public ushort bV5BitCount;
        public uint bV5Compression;
        public uint bV5SizeImage;
        public int bV5XPelsPerMeter;
        public int bV5YPelsPerMeter;
        public uint bV5ClrUsed;
        public uint bV5ClrImportant;
        public uint bV5RedMask;
        public uint bV5GreenMask;
        public uint bV5BlueMask;
        public uint bV5AlphaMask;
        public uint bV5CSType;
        public int bV5EndpointRedX;
        public int bV5EndpointRedY;
        public int bV5EndpointRedZ;
        public int bV5EndpointGreenX;
        public int bV5EndpointGreenY;
        public int bV5EndpointGreenZ;
        public int bV5EndpointBlueX;
        public int bV5EndpointBlueY;
        public int bV5EndpointBlueZ;
        public uint bV5GammaRed;
        public uint bV5GammaGreen;
        public uint bV5GammaBlue;
        public uint bV5Intent;
        public uint bV5ProfileData;
        public uint bV5ProfileSize;
        public uint bV5Reserved;
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern int SetCurrentProcessExplicitAppUserModelID([MarshalAs(UnmanagedType.LPWStr)] string appId);

    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern IntPtr CreateIconIndirect([In] ref ICONINFO piconinfo);

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool DestroyIcon(IntPtr hIcon);

    [DllImport("gdi32.dll", SetLastError = true)]
    private static extern IntPtr CreateDIBSection(IntPtr hdc, [In] ref BITMAPV5HEADER pbmi, uint iUsage, out IntPtr ppvBits, IntPtr hSection, uint dwOffset);

    [DllImport("gdi32.dll", SetLastError = true)]
    private static extern IntPtr CreateBitmap(int nWidth, int nHeight, uint cPlanes, uint cBitsPerPel, IntPtr lpvBits);

    [DllImport("gdi32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool DeleteObject(IntPtr hObject);
}
