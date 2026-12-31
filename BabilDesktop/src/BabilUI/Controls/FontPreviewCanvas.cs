using System.Globalization;
using System.Windows;
using System.Windows.Media;
using BabilUI.Services;

namespace BabilUI.Controls;

/// <summary>
/// Live typography preview canvas rendering stroked and filled vector text over selectable backdrops.
/// </summary>
public class FontPreviewCanvas : FrameworkElement
{
    public FontPreviewCanvas()
    {
        Loaded += OnCanvasLoaded;
        Unloaded += OnCanvasUnloaded;
    }

    private void OnCanvasLoaded(object sender, RoutedEventArgs e)
    {
        ThemeService.Instance.ThemeChanged -= OnThemeChanged;
        ThemeService.Instance.ThemeChanged += OnThemeChanged;
        InvalidateVisual();
    }

    private void OnCanvasUnloaded(object sender, RoutedEventArgs e)
    {
        ThemeService.Instance.ThemeChanged -= OnThemeChanged;
    }

    private void OnThemeChanged(object? sender, BabilDesktop.Shared.Theme.ThemePalette e)
    {
        InvalidateVisual();
    }
    public static readonly DependencyProperty SampleTextProperty =
        DependencyProperty.Register(nameof(SampleText), typeof(string), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata("Tower of Babel — Önizleme Text (ğüşiöç)", FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty PreviewFontFamilyProperty =
        DependencyProperty.Register(nameof(PreviewFontFamily), typeof(string), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata("Segoe UI", FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty PreviewFontSizeProperty =
        DependencyProperty.Register(nameof(PreviewFontSize), typeof(double), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata(22.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty IsBoldProperty =
        DependencyProperty.Register(nameof(IsBold), typeof(bool), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata(false, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty StrokeEnabledProperty =
        DependencyProperty.Register(nameof(StrokeEnabled), typeof(bool), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata(true, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty StrokeWidthProperty =
        DependencyProperty.Register(nameof(StrokeWidth), typeof(double), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata(2.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty TextColorHexProperty =
        DependencyProperty.Register(nameof(TextColorHex), typeof(string), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata("#ffffff", FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty StrokeColorHexProperty =
        DependencyProperty.Register(nameof(StrokeColorHex), typeof(string), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata("#0a0a0a", FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty BackdropModeProperty =
        DependencyProperty.Register(nameof(BackdropMode), typeof(string), typeof(FontPreviewCanvas),
            new FrameworkPropertyMetadata("dark", FrameworkPropertyMetadataOptions.AffectsRender));

    public string SampleText
    {
        get => (string)GetValue(SampleTextProperty);
        set => SetValue(SampleTextProperty, value);
    }

    public string PreviewFontFamily
    {
        get => (string)GetValue(PreviewFontFamilyProperty);
        set => SetValue(PreviewFontFamilyProperty, value);
    }

    public double PreviewFontSize
    {
        get => (double)GetValue(PreviewFontSizeProperty);
        set => SetValue(PreviewFontSizeProperty, value);
    }

    public bool IsBold
    {
        get => (bool)GetValue(IsBoldProperty);
        set => SetValue(IsBoldProperty, value);
    }

    public bool StrokeEnabled
    {
        get => (bool)GetValue(StrokeEnabledProperty);
        set => SetValue(StrokeEnabledProperty, value);
    }

    public double StrokeWidth
    {
        get => (double)GetValue(StrokeWidthProperty);
        set => SetValue(StrokeWidthProperty, value);
    }

    public string TextColorHex
    {
        get => (string)GetValue(TextColorHexProperty);
        set => SetValue(TextColorHexProperty, value);
    }

    public string StrokeColorHex
    {
        get => (string)GetValue(StrokeColorHexProperty);
        set => SetValue(StrokeColorHexProperty, value);
    }

    public string BackdropMode
    {
        get => (string)GetValue(BackdropModeProperty);
        set => SetValue(BackdropModeProperty, value);
    }

    protected override Size MeasureOverride(Size availableSize)
    {
        double w = double.IsInfinity(availableSize.Width) ? 480 : availableSize.Width;
        return new Size(Math.Max(120, w), 86);
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth > 0 ? ActualWidth : 480;
        double h = ActualHeight > 0 ? ActualHeight : 86;
        var rect = new Rect(0, 0, w, h);

        dc.PushClip(new RectangleGeometry(rect, 8, 8));
        DrawBackdrop(dc, rect);

        string famName = string.IsNullOrWhiteSpace(PreviewFontFamily) || PreviewFontFamily == "Default"
            ? "Segoe UI"
            : PreviewFontFamily;
        var typeface = new Typeface(
            PortableFontLoader.ResolveFontFamily(famName),
            FontStyles.Normal,
            IsBold ? FontWeights.Bold : FontWeights.Normal,
            FontStretches.Normal);

        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        double fontPx = Math.Clamp(PreviewFontSize, 10, 48);
        var ft = new FormattedText(
            SampleText ?? string.Empty,
            CultureInfo.CurrentUICulture,
            FlowDirection.LeftToRight,
            typeface,
            fontPx,
            Brushes.White,
            dpi)
        {
            MaxTextWidth = Math.Max(40, w - 28),
            TextAlignment = TextAlignment.Center
        };

        double x = 14;
        double y = Math.Max(6, (h - ft.Height) / 2.0);
        Geometry geo = ft.BuildGeometry(new Point(x, y));

        Color fg = ParseColorOrDefault(TextColorHex, Colors.White);
        Color stroke = ParseColorOrDefault(StrokeColorHex, Color.FromRgb(10, 10, 10));
        var fgBrush = new SolidColorBrush(fg);
        fgBrush.Freeze();

        if (StrokeEnabled && StrokeWidth > 0)
        {
            var strokeBrush = new SolidColorBrush(stroke);
            strokeBrush.Freeze();
            var pen = new Pen(strokeBrush, Math.Clamp(StrokeWidth * 1.8, 0.5, 16.0))
            {
                LineJoin = PenLineJoin.Round,
                StartLineCap = PenLineCap.Round,
                EndLineCap = PenLineCap.Round
            };
            pen.Freeze();
            dc.DrawGeometry(null, pen, geo);
        }

        dc.DrawGeometry(fgBrush, null, geo);
        dc.Pop();

        Brush borderBrush = TryFindResource("ThemeBorderBrush") as Brush ?? Brushes.DimGray;
        var borderPen = new Pen(borderBrush, 1.0);
        borderPen.Freeze();
        dc.DrawRoundedRectangle(null, borderPen, new Rect(0.5, 0.5, Math.Max(1, w - 1), Math.Max(1, h - 1)), 8, 8);
    }

    private void DrawBackdrop(DrawingContext dc, Rect rect)
    {
        string mode = (BackdropMode ?? "dark").Trim().ToLowerInvariant();
        if (mode == "light")
        {
            var lightBg = new SolidColorBrush(Color.FromRgb(241, 245, 249));
            lightBg.Freeze();
            dc.DrawRectangle(lightBg, null, rect);
            return;
        }

        if (mode == "checker")
        {
            var c1 = new SolidColorBrush(Color.FromRgb(36, 42, 54));
            var c2 = new SolidColorBrush(Color.FromRgb(50, 58, 74));
            c1.Freeze();
            c2.Freeze();
            dc.DrawRectangle(c1, null, rect);
            const double tile = 14;
            for (double y = 0; y < rect.Height; y += tile)
            {
                int row = (int)(y / tile);
                for (double x = (row % 2 == 0 ? 0 : tile); x < rect.Width; x += tile * 2)
                {
                    dc.DrawRectangle(c2, null, new Rect(x, y, tile, tile));
                }
            }

            return;
        }

        var darkBg = new SolidColorBrush(Color.FromRgb(15, 18, 26));
        darkBg.Freeze();
        dc.DrawRectangle(darkBg, null, rect);
    }

    private static Color ParseColorOrDefault(string? hex, Color fallback)
    {
        return BabilDesktop.Shared.Theme.ThemePalette.TryParseHex(hex, out Color parsed) ? parsed : fallback;
    }
}
