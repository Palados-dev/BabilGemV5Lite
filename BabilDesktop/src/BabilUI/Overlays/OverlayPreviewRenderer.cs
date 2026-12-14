using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Theme;
using BabilUI.Localization;
using BabilUI.Overlays.Box;
using BabilUI.Overlays.Region;
using BabilUI.Overlays.Toast;
using BabilUI.Services;

namespace BabilUI.Overlays;

/// <summary>
/// Offscreen RenderTargetBitmap exporter for Phase 3 native overlay visuals (Toast, RegionSelector, BoxOverlay).
/// </summary>
public static class OverlayPreviewRenderer
{
    public static IReadOnlyList<string> RenderAll(string outputDirectory)
    {
        if (string.IsNullOrWhiteSpace(outputDirectory))
        {
            throw new ArgumentException("Output directory cannot be empty.", nameof(outputDirectory));
        }

        Directory.CreateDirectory(outputDirectory);
        var generated = new List<string>(4);

        ThemePalette prevPalette = ThemeService.Instance.CurrentPalette;
        string prevLang = Loc.Instance.CurrentLanguage;

        try
        {
            Loc.Instance.SetLanguage("tr");

            // 1. Dark toast preview
            ThemeService.Instance.ApplyTheme("dark", "default_dark");
            string toastDarkPath = System.IO.Path.Combine(outputDirectory, "toast_dark.png");
            RenderToastPreview("LIVE MODE: ON", ThemeService.Instance.CurrentPalette, toastDarkPath);
            generated.Add(toastDarkPath);

            // 2. Light toast preview
            ThemeService.Instance.ApplyTheme("light", "default_light");
            string toastLightPath = System.IO.Path.Combine(outputDirectory, "toast_light.png");
            RenderToastPreview("[OCR] -> Bölge Kaydedildi ✓", ThemeService.Instance.CurrentPalette, toastLightPath);
            generated.Add(toastLightPath);

            // 3. Region selector preview
            ThemeService.Instance.ApplyTheme("dark", "default_dark");
            string regionPath = System.IO.Path.Combine(outputDirectory, "region_selector.png");
            RenderRegionPreview(regionPath);
            generated.Add(regionPath);

            // 4. Unified Box overlay preview
            ThemeService.Instance.ApplyTheme("dark", "oled_dark");
            string boxPath = System.IO.Path.Combine(outputDirectory, "box_overlay_bar_bottom.png");
            RenderBoxOverlayPreview(ThemeService.Instance.CurrentPalette, boxPath);
            generated.Add(boxPath);
        }
        finally
        {
            ThemeService.Instance.ApplyPalette(prevPalette);
            Loc.Instance.SetLanguage(prevLang);
        }

        return generated;
    }

    private static void RenderToastPreview(string message, ThemePalette palette, string outputPath)
    {
        const int width = 440;
        const int height = 136;

        var win = new ToastNotificationWindow();
        try
        {
            win.ApplyTheme(palette);
            win.ApplyPreviewMessage(message);

            UIElement content = (UIElement)win.Content;
            win.Content = null;

            var host = new Grid
            {
                Width = width,
                Height = height,
                Background = CreateStudioBackdrop(width, height, palette),
                UseLayoutRounding = true
            };
            if (content is FrameworkElement fe)
            {
                fe.HorizontalAlignment = HorizontalAlignment.Center;
                fe.VerticalAlignment = VerticalAlignment.Center;
                host.Children.Add(fe);
            }

            SaveElementPng(host, width, height, outputPath);
        }
        finally
        {
            win.Close();
        }
    }

    private static void RenderRegionPreview(string outputPath)
    {
        const int width = 1280;
        const int height = 720;

        var selector = new RegionSelectorWindow(new PixelRect(0, 0, width, height), 1.0);
        try
        {
            selector.SetPreviewSelection(new Rect(280, 410, 720, 190));

            UIElement rootContent = (UIElement)selector.Content;
            selector.Content = null;

            var host = new Grid
            {
                Width = width,
                Height = height,
                UseLayoutRounding = true
            };

            // Simulated game scene backdrop behind the transparent cutout region.
            host.Children.Add(CreateSimulatedGameBackdrop(width, height));
            host.Children.Add(rootContent);

            SaveElementPng(host, width, height, outputPath);
        }
        finally
        {
            selector.Close();
        }
    }

    private static void RenderBoxOverlayPreview(ThemePalette palette, string outputPath)
    {
        const int width = 960;
        const int height = 340;
        var overlayBounds = new PixelRect(80, 75, 800, 190);
        const string sample = "Şafak sökerken dağların ardındaki sis dağıldı ve vadi boyunca uzanan taş yol nihayet gün yüzüne çıktı (ğ, ü, ş, ı, İ, ö, ç).";

        var state = new BoxOverlayState(initialVisible: true);
        state.SetTheme(palette);
        state.ApplyRemoteConfig(new BoxOverlayConfigPayload
        {
            Mode = "bar_bottom",
            BarVisibility = "always",
            BgOpacity = 0.78,
            TextOpacity = 1.0,
            FontFamily = "Segoe UI",
            FontSize = 22,
            BarHeight = 38,
            Geometry = new BoxOverlayGeometryDto { X = overlayBounds.X, Y = overlayBounds.Y, Width = overlayBounds.Width, Height = overlayBounds.Height }
        }, out _);
        state.ShowText(sample, string.Empty, 4, "20:30:12");

        BoxOverlayStateSnapshot snap = state.Snapshot;
        DualWindowLayout layout = LayoutCoordinator.ComputeLayout(
            overlayBounds,
            snap.BarHeight,
            dpiScale: 1.0,
            snap.Mode);

        var canvas = new Canvas
        {
            Width = width,
            Height = height,
            SnapsToDevicePixels = true,
            UseLayoutRounding = true
        };
        canvas.Children.Add(CreateStudioBackdropElement(width, height, palette));

        var surfaceView = new TranslationSurfaceView
        {
            Width = layout.SurfaceBounds.Width,
            Height = layout.SurfaceBounds.Height
        };
        surfaceView.ApplyState(snap, barHidden: false);
        Canvas.SetLeft(surfaceView, layout.SurfaceBounds.X);
        Canvas.SetTop(surfaceView, layout.SurfaceBounds.Y);
        canvas.Children.Add(surfaceView);

        var barView = new ControlBarView
        {
            Width = layout.BarBounds.Width,
            Height = layout.BarBounds.Height
        };
        barView.ApplyTemplate();
        barView.Measure(new Size(layout.BarBounds.Width, layout.BarBounds.Height));
        barView.Arrange(new Rect(0, 0, layout.BarBounds.Width, layout.BarBounds.Height));
        barView.UpdateLayout();
        barView.ApplyState(snap, layout.BarBounds.Width);
        Canvas.SetLeft(barView, layout.BarBounds.X);
        Canvas.SetTop(barView, layout.BarBounds.Y);
        canvas.Children.Add(barView);

        SaveElementPng(canvas, width, height, outputPath);
    }

    private static Brush CreateStudioBackdrop(int width, int height, ThemePalette palette) =>
        new LinearGradientBrush(
            palette.IsLight ? Color.FromRgb(226, 232, 240) : Color.FromRgb(11, 16, 27),
            palette.IsLight ? Color.FromRgb(241, 245, 249) : Color.FromRgb(20, 28, 46),
            new Point(0, 0),
            new Point(1, 1));

    private static Grid CreateStudioBackdropElement(int width, int height, ThemePalette palette)
    {
        var grid = new Grid
        {
            Width = width,
            Height = height,
            Background = CreateStudioBackdrop(width, height, palette)
        };

        grid.Children.Add(new Ellipse
        {
            Width = width * 0.72,
            Height = height * 0.85,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Fill = new RadialGradientBrush(ThemePalette.WithAlpha(palette.Accent, 0.14), Colors.Transparent)
        });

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

    private static Grid CreateSimulatedGameBackdrop(int width, int height)
    {
        var grid = new Grid
        {
            Width = width,
            Height = height,
            Background = new LinearGradientBrush(
                Color.FromRgb(26, 36, 58),
                Color.FromRgb(15, 23, 42),
                new Point(0, 0),
                new Point(1, 1))
        };

        var dialogueBox = new Border
        {
            Width = 680,
            Height = 140,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Bottom,
            Margin = new Thickness(0, 0, 0, 145),
            CornerRadius = new CornerRadius(10),
            Background = new SolidColorBrush(Color.FromArgb(220, 18, 22, 34)),
            BorderBrush = new SolidColorBrush(Color.FromRgb(94, 114, 150)),
            BorderThickness = new Thickness(1.5),
            Padding = new Thickness(24, 18, 24, 18),
            Child = new TextBlock
            {
                Text = "「この古びた塔の最上階で、ついに真実が明かされる。」",
                FontFamily = new FontFamily("Segoe UI"),
                FontSize = 22,
                FontWeight = FontWeights.SemiBold,
                Foreground = Brushes.White,
                VerticalAlignment = VerticalAlignment.Center,
                TextWrapping = TextWrapping.Wrap
            }
        };
        grid.Children.Add(dialogueBox);
        return grid;
    }

    private static void SaveElementPng(FrameworkElement element, int width, int height, string outputPath)
    {
        element.Width = width;
        element.Height = height;
        element.Measure(new Size(width, height));
        element.Arrange(new Rect(0, 0, width, height));
        element.UpdateLayout();

        var rtb = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        rtb.Render(element);

        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(rtb));
        using var fs = new FileStream(outputPath, FileMode.Create, FileAccess.Write, FileShare.None);
        encoder.Save(fs);
    }
}
