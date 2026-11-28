using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using BabilBoxOverlay.Models;
using BabilBoxOverlay.Views;

namespace BabilBoxOverlay.Services;

/// <summary>
/// Offscreen WPF RenderTargetBitmap exporter rendering the shared ControlBarView and
/// TranslationSurfaceView controls across all three view modes for visual verification.
/// </summary>
public static class PreviewRenderer
{
    public sealed record PreviewSpec(
        string FileName,
        OverlayMode Mode,
        string SampleText,
        int CanvasWidth,
        int CanvasHeight,
        PixelRect OverlayBounds,
        BarVisibilityMode BarVisibility = BarVisibilityMode.Always,
        bool BarCollapsed = false);

    private static readonly PreviewSpec[] DefaultSpecs =
    [
        new(
            "mode1_bar_top.png",
            OverlayMode.BarTop,
            "Yağmur gece boyunca durmadan yağdı; eski kütüphanenin ışıkları hâlâ sönmemişti, rafların arasında bizi bekleyen bir sır vardı.",
            960,
            340,
            new PixelRect(80, 75, 800, 190)),
        new(
            "mode2_bar_bottom.png",
            OverlayMode.BarBottom,
            "Şafak sökerken dağların ardındaki sis dağıldı ve vadi boyunca uzanan taş yol nihayet gün yüzüne çıktı.",
            960,
            340,
            new PixelRect(80, 75, 800, 190)),
        new(
            "mode3_box_mode.png",
            OverlayMode.Box,
            "Bu kadim mühür yalnızca güneş doğarken açılır. Çeviri kutusu hem şeffaflığı hem de okunabilirliği korur (ğ, ü, ş, ı, İ, ö, ç).",
            960,
            380,
            new PixelRect(150, 65, 660, 250)),
        new(
            "mode4_peek_line.png",
            OverlayMode.BarBottom,
            "Fare şeritten uzaklaştığında kontroller gizlenir; yalnızca ince bir tema çizgisi ve karartmalı çeviri alanı kalır.",
            960,
            340,
            new PixelRect(80, 75, 800, 190),
            BarVisibilityMode.PeekLine,
            BarCollapsed: true)
    ];

    public static IReadOnlyList<string> RenderAllModes(string outputDirectory, string? themePreset = "oled_dark")
    {
        if (string.IsNullOrWhiteSpace(outputDirectory))
        {
            throw new ArgumentException("Output directory cannot be empty.", nameof(outputDirectory));
        }

        Directory.CreateDirectory(outputDirectory);
        ThemePalette palette = ThemePalette.CreatePreset(themePreset);
        if (Application.Current is not null)
        {
            palette.ApplyToResources(Application.Current.Resources);
        }

        var generated = new List<string>(DefaultSpecs.Length);
        foreach (PreviewSpec spec in DefaultSpecs)
        {
            string outPath = System.IO.Path.Combine(outputDirectory, spec.FileName);
            RenderSingleMode(spec, palette, outPath);
            generated.Add(outPath);
        }

        return generated;
    }

    private static void RenderSingleMode(PreviewSpec spec, ThemePalette palette, string outputPath)
    {
        var state = new OverlayState();
        state.SetTheme(palette);
        state.ApplyRemoteConfig(new SetConfigCommand
        {
            Mode = spec.Mode.ToWireString(),
            BarVisibility = spec.BarVisibility.ToWireString(),
            BgOpacity = 0.78,
            TextOpacity = 1.0,
            FontFamily = "Noto Serif",
            FontSize = 22,
            BarHeight = 38,
            Geometry = new GeometryDto(spec.OverlayBounds.X, spec.OverlayBounds.Y, spec.OverlayBounds.Width, spec.OverlayBounds.Height)
        }, out _);

        state.ReplaceBacklog(
        [
            new BacklogEntry(1, "20:28:14", "Karanlık ormanın girişinde eski bir fener yanıyordu."),
            new BacklogEntry(2, "20:29:03", "Bekçinin sesi taş duvarlarda yankılandı."),
            new BacklogEntry(3, "20:29:47", "Haritadaki işaret bizi kuzey kulesine yönlendirdi."),
            new BacklogEntry(4, "20:30:12", spec.SampleText)
        ]);
        state.ShowText(spec.SampleText, string.Empty, 4, "20:30:12");

        OverlayStateSnapshot snap = state.Snapshot;
        DualWindowLayout layout = LayoutCoordinator.ComputeLayout(
            spec.OverlayBounds,
            snap.BarHeight,
            dpiScale: 1.0,
            spec.Mode);

        var canvas = new Canvas
        {
            Width = spec.CanvasWidth,
            Height = spec.CanvasHeight,
            SnapsToDevicePixels = true,
            UseLayoutRounding = true
        };

        // Studio backdrop makes translucent shadow gradients and glass contrast inspectable.
        var backdrop = CreateStudioBackdrop(spec.CanvasWidth, spec.CanvasHeight, palette);
        canvas.Children.Add(backdrop);

        var surfaceView = new TranslationSurfaceView
        {
            Width = layout.SurfaceBounds.Width,
            Height = layout.SurfaceBounds.Height
        };
        surfaceView.ApplyState(snap, barHidden: spec.BarCollapsed);
        Canvas.SetLeft(surfaceView, layout.SurfaceBounds.X);
        Canvas.SetTop(surfaceView, layout.SurfaceBounds.Y);
        canvas.Children.Add(surfaceView);

        var barView = new ControlBarView
        {
            Width = layout.BarBounds.Width,
            Height = layout.BarBounds.Height
        };
        // Pre-populate ControlTemplate visuals before ApplyState toggles active mode pills.
        barView.ApplyTemplate();
        barView.Measure(new Size(layout.BarBounds.Width, layout.BarBounds.Height));
        barView.Arrange(new Rect(0, 0, layout.BarBounds.Width, layout.BarBounds.Height));
        barView.UpdateLayout();
        barView.ApplyState(snap, layout.BarBounds.Width);
        if (spec.BarCollapsed)
        {
            barView.SetVisualCollapseState(BarVisualState.PeekLine, spec.Mode, animate: false);
        }

        Canvas.SetLeft(barView, layout.BarBounds.X);
        Canvas.SetTop(barView, layout.BarBounds.Y);
        canvas.Children.Add(barView);

        canvas.Measure(new Size(spec.CanvasWidth, spec.CanvasHeight));
        canvas.Arrange(new Rect(0, 0, spec.CanvasWidth, spec.CanvasHeight));
        canvas.UpdateLayout();

        var rtb = new RenderTargetBitmap(spec.CanvasWidth, spec.CanvasHeight, 96, 96, PixelFormats.Pbgra32);
        rtb.Render(canvas);

        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(rtb));
        using var fs = new FileStream(outputPath, FileMode.Create, FileAccess.Write, FileShare.None);
        encoder.Save(fs);
    }

    private static Grid CreateStudioBackdrop(int width, int height, ThemePalette palette)
    {
        var grid = new Grid { Width = width, Height = height };
        grid.Background = new LinearGradientBrush(
            Color.FromRgb(11, 16, 27),
            Color.FromRgb(20, 28, 46),
            new Point(0, 0),
            new Point(1, 1));

        var glow = new Ellipse
        {
            Width = width * 0.72,
            Height = height * 0.85,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Fill = new RadialGradientBrush(
                ThemePalette.WithAlpha(palette.Accent, 0.14),
                Colors.Transparent)
        };
        grid.Children.Add(glow);

        for (int y = 48; y < height; y += 52)
        {
            grid.Children.Add(new Line
            {
                X1 = 24,
                X2 = width - 24,
                Y1 = y,
                Y2 = y,
                Stroke = new SolidColorBrush(Color.FromArgb(24, 148, 163, 184)),
                StrokeThickness = 1
            });
        }

        return grid;
    }
}
