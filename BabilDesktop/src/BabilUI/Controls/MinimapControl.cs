using System.Windows;
using System.Windows.Media;
using BabilUI.Services;

namespace BabilUI.Controls;

/// <summary>
/// Vector monitor previewing the active OCR capture rectangle proportionally using physical screen bounds.
/// </summary>
public class MinimapControl : FrameworkElement
{
    public static readonly DependencyProperty RegionRectProperty =
        DependencyProperty.Register(nameof(RegionRect), typeof(Rect), typeof(MinimapControl),
            new FrameworkPropertyMetadata(Rect.Empty, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty ScreenOriginXProperty =
        DependencyProperty.Register(nameof(ScreenOriginX), typeof(double), typeof(MinimapControl),
            new FrameworkPropertyMetadata(0.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty ScreenOriginYProperty =
        DependencyProperty.Register(nameof(ScreenOriginY), typeof(double), typeof(MinimapControl),
            new FrameworkPropertyMetadata(0.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty ScreenWidthProperty =
        DependencyProperty.Register(nameof(ScreenWidth), typeof(double), typeof(MinimapControl),
            new FrameworkPropertyMetadata(1920.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public static readonly DependencyProperty ScreenHeightProperty =
        DependencyProperty.Register(nameof(ScreenHeight), typeof(double), typeof(MinimapControl),
            new FrameworkPropertyMetadata(1080.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public MinimapControl()
    {
        Loaded += OnLoaded;
        Unloaded += OnUnloaded;
    }

    public Rect RegionRect
    {
        get => (Rect)GetValue(RegionRectProperty);
        set => SetValue(RegionRectProperty, value);
    }

    public double ScreenOriginX
    {
        get => (double)GetValue(ScreenOriginXProperty);
        set => SetValue(ScreenOriginXProperty, value);
    }

    public double ScreenOriginY
    {
        get => (double)GetValue(ScreenOriginYProperty);
        set => SetValue(ScreenOriginYProperty, value);
    }

    public double ScreenWidth
    {
        get => (double)GetValue(ScreenWidthProperty);
        set => SetValue(ScreenWidthProperty, value);
    }

    public double ScreenHeight
    {
        get => (double)GetValue(ScreenHeightProperty);
        set => SetValue(ScreenHeightProperty, value);
    }

    private void OnLoaded(object sender, RoutedEventArgs e)
    {
        ThemeService.Instance.ThemeChanged -= OnThemeChanged;
        ThemeService.Instance.ThemeChanged += OnThemeChanged;
        InvalidateVisual();
    }

    private void OnUnloaded(object sender, RoutedEventArgs e)
    {
        ThemeService.Instance.ThemeChanged -= OnThemeChanged;
    }

    private void OnThemeChanged(object? sender, BabilDesktop.Shared.Theme.ThemePalette palette)
    {
        if (Dispatcher.HasShutdownStarted)
        {
            return;
        }

        if (Dispatcher.CheckAccess())
        {
            InvalidateVisual();
        }
        else
        {
            Dispatcher.BeginInvoke(InvalidateVisual);
        }
    }

    protected override Size MeasureOverride(Size availableSize) => new(72, 48);

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth > 0 ? ActualWidth : 72;
        double h = ActualHeight > 0 ? ActualHeight : 48;

        Brush cardBrush = TryFindResource("ThemeCardBrush") as Brush ?? Brushes.DimGray;
        Brush screenBrush = TryFindResource("ThemeInputBgBrush") as Brush ?? Brushes.Black;
        Brush borderBrush = TryFindResource("ThemeBorderLightBrush") as Brush ?? Brushes.Gray;
        Brush innerGridBrush = TryFindResource("ThemeBorderBrush") as Brush ?? Brushes.DarkGray;
        Brush accentBrush = TryFindResource("ThemeAccentHoverBrush") as Brush ?? Brushes.MediumPurple;
        Color accentColor = TryFindResource("ThemeGradientStartColor") is Color gs ? gs : Colors.MediumPurple;
        Color accentEndColor = TryFindResource("ThemeGradientEndColor") is Color ge ? ge : Colors.DeepSkyBlue;

        var bezelPen = new Pen(borderBrush, 1.4);
        bezelPen.Freeze();

        // Monitor stand neck and base.
        double standW = Math.Max(16, w * 0.30);
        dc.DrawRoundedRectangle(borderBrush, null, new Rect((w - 7) / 2.0, h - 7.5, 7, 4.5), 1, 1);
        dc.DrawRoundedRectangle(borderBrush, null, new Rect((w - standW) / 2.0, h - 3.5, standW, 2.5), 1.2, 1.2);

        // Monitor bezel and recessed inner display.
        var monitorRect = new Rect(1.5, 1.5, Math.Max(12, w - 3), Math.Max(12, h - 9.5));
        dc.DrawRoundedRectangle(cardBrush, bezelPen, monitorRect, 3.5, 3.5);

        var inner = new Rect(
            monitorRect.X + 3,
            monitorRect.Y + 3,
            Math.Max(6, monitorRect.Width - 6),
            Math.Max(6, monitorRect.Height - 6));
        dc.DrawRoundedRectangle(screenBrush, null, inner, 1.8, 1.8);

        // Subtle 3x3 guide grid inside the screen simulation so position proportions read clearly.
        Color gridCol = innerGridBrush is SolidColorBrush scb
            ? Color.FromArgb(115, scb.Color.R, scb.Color.G, scb.Color.B)
            : Color.FromArgb(90, 120, 130, 150);
        var gridPen = new Pen(new SolidColorBrush(gridCol), 0.7);
        gridPen.Freeze();

        for (int i = 1; i <= 2; i++)
        {
            double gx = inner.X + inner.Width * (i / 3.0);
            double gy = inner.Y + inner.Height * (i / 3.0);
            dc.DrawLine(gridPen, new Point(gx, inner.Top + 1), new Point(gx, inner.Bottom - 1));
            dc.DrawLine(gridPen, new Point(inner.Left + 1, gy), new Point(inner.Right - 1, gy));
        }

        if (!RegionRect.IsEmpty && RegionRect.Width > 0 && RegionRect.Height > 0)
        {
            Rect drawRect = ComputeNormalizedRegionRect(RegionRect, ScreenOriginX, ScreenOriginY, ScreenWidth, ScreenHeight, inner);

            var regionFill = new LinearGradientBrush(
                Color.FromArgb(155, accentColor.R, accentColor.G, accentColor.B),
                Color.FromArgb(145, accentEndColor.R, accentEndColor.G, accentEndColor.B),
                new Point(0, 0),
                new Point(1, 1));
            regionFill.Freeze();

            var regionPen = new Pen(accentBrush, 1.4);
            regionPen.Freeze();
            dc.DrawRoundedRectangle(regionFill, regionPen, drawRect, 1.5, 1.5);
        }
        else
        {
            Brush redBrush = TryFindResource("ThemeRedBrush") as Brush ?? Brushes.IndianRed;
            var dashPen = new Pen(redBrush, 1.0) { DashStyle = DashStyles.Dash };
            dashPen.Freeze();
            dc.DrawRoundedRectangle(null, dashPen, new Rect(inner.X + 3, inner.Y + 3, Math.Max(2, inner.Width - 6), Math.Max(2, inner.Height - 6)), 1.5, 1.5);
        }
    }

    public static Rect ComputeNormalizedRegionRect(
        Rect regionRect,
        double screenOriginX,
        double screenOriginY,
        double screenWidth,
        double screenHeight,
        Rect inner)
    {
        double sw = screenWidth > 1 ? screenWidth : 1920.0;
        double sh = screenHeight > 1 ? screenHeight : 1080.0;

        double normX1 = Math.Clamp((regionRect.Left - screenOriginX) / sw, 0.0, 1.0);
        double normY1 = Math.Clamp((regionRect.Top - screenOriginY) / sh, 0.0, 1.0);
        double normX2 = Math.Clamp((regionRect.Right - screenOriginX) / sw, 0.0, 1.0);
        double normY2 = Math.Clamp((regionRect.Bottom - screenOriginY) / sh, 0.0, 1.0);

        double rx = inner.X + normX1 * inner.Width;
        double ry = inner.Y + normY1 * inner.Height;
        double rw = Math.Max(3.0, (normX2 - normX1) * inner.Width);
        double rh = Math.Max(3.0, (normY2 - normY1) * inner.Height);

        if (rx + rw > inner.Right)
        {
            rw = Math.Max(2.0, inner.Right - rx);
        }

        if (ry + rh > inner.Bottom)
        {
            rh = Math.Max(2.0, inner.Bottom - ry);
        }

        return new Rect(rx, ry, rw, rh);
    }
}
