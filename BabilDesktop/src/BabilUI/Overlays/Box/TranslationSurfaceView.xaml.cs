using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using BabilDesktop.Shared.Theme;
using BabilUI.Services;

namespace BabilUI.Overlays.Box;

/// <summary>
/// Shared translation and shadow surface UserControl hosted in previews with independent
/// BgOpacity and TextOpacity rendering.
/// </summary>
public partial class TranslationSurfaceView : UserControl
{
    public TranslationSurfaceView()
    {
        InitializeComponent();
    }

    public Border BackgroundSurfaceElement => SurfaceBackgroundBorder;
    public Grid TextContainerElement => TextContainer;
    public TextBlock PrimaryTextElement => PrimaryTextBlock;

    public void ApplyState(BoxOverlayStateSnapshot snapshot, bool barHidden = false)
    {
        ApplySurfaceBrushes(snapshot.Theme, snapshot.Mode, snapshot.BgOpacity, barHidden);

        TextContainer.Opacity = Math.Clamp(snapshot.TextOpacity, BoxOverlayState.MinTextOpacity, BoxOverlayState.MaxTextOpacity);

        FontFamily fontFamily = PortableFontLoader.ResolveFontFamily(snapshot.FontFamily);
        FontWeight weight = snapshot.FontBold ? FontWeights.Bold : FontWeights.Normal;
        TextAlignment align = snapshot.TextAlign == TextAlignmentMode.Left
            ? TextAlignment.Left
            : TextAlignment.Center;
        TextFormattingMode formattingMode = snapshot.FontSize <= 18
            ? TextFormattingMode.Display
            : TextFormattingMode.Ideal;

        Color resolvedTextColor = ThemePalette.TryParseHex(snapshot.TextColorOverride, out Color customColor)
            ? customColor
            : snapshot.Theme.Text;
        Color resolvedHaloColor = ThemePalette.TryParseHex(snapshot.StrokeColorOverride, out Color customStrokeColor)
            ? customStrokeColor
            : (ThemePalette.GetLuminance(resolvedTextColor) > 0.50 ? Colors.Black : Colors.White);
        var textBrush = new SolidColorBrush(resolvedTextColor);
        textBrush.Freeze();
        var haloBrush = new SolidColorBrush(ThemePalette.WithAlpha(resolvedHaloColor, 0.94));
        haloBrush.Freeze();

        PrimaryTextBlock.FontFamily = fontFamily;
        PrimaryTextBlock.FontSize = snapshot.FontSize;
        PrimaryTextBlock.FontWeight = weight;
        PrimaryTextBlock.TextAlignment = align;
        PrimaryTextBlock.Foreground = textBrush;
        PrimaryTextBlock.Text = snapshot.CurrentText;
        TextOptions.SetTextFormattingMode(PrimaryTextBlock, formattingMode);

        ShadowTextBlock.FontFamily = fontFamily;
        ShadowTextBlock.FontSize = snapshot.FontSize;
        ShadowTextBlock.FontWeight = weight;
        ShadowTextBlock.TextAlignment = align;
        ShadowTextBlock.Foreground = haloBrush;
        ShadowTextBlock.Text = snapshot.CurrentText;
        ShadowTextBlock.Visibility = snapshot.FontStroke ? Visibility.Visible : Visibility.Collapsed;
        TextOptions.SetTextFormattingMode(ShadowTextBlock, formattingMode);

        TextHaloEffect.Color = resolvedHaloColor;
        TextHaloEffect.Opacity = snapshot.FontStroke ? 0.95 : 0.0;

        switch (snapshot.Mode)
        {
            case OverlayMode.BarTop:
                TextContainer.VerticalAlignment = VerticalAlignment.Bottom;
                SurfaceBackgroundBorder.Padding = new Thickness(24, 16, 24, 12);
                break;
            case OverlayMode.BarBottom:
                TextContainer.VerticalAlignment = VerticalAlignment.Top;
                SurfaceBackgroundBorder.Padding = new Thickness(24, 12, 24, 16);
                break;
            case OverlayMode.Box:
                TextContainer.VerticalAlignment = VerticalAlignment.Center;
                SurfaceBackgroundBorder.Padding = new Thickness(24, 14, 24, 14);
                break;
        }
    }

    private void ApplySurfaceBrushes(ThemePalette theme, OverlayMode mode, double bgOpacity, bool barHidden)
    {
        double alpha = Math.Clamp(bgOpacity, BoxOverlayState.MinBgOpacity, BoxOverlayState.MaxBgOpacity);
        Color baseColor = theme.IsLight ? theme.Card : theme.Bg;
        Color edgeColor = theme.IsLight ? theme.Bg : theme.Sidebar;

        if (mode == OverlayMode.BarTop)
        {
            var gradient = new LinearGradientBrush
            {
                StartPoint = new Point(0, 0),
                EndPoint = new Point(0, 1)
            };
            gradient.GradientStops.Add(new GradientStop(Color.FromArgb(0, edgeColor.R, edgeColor.G, edgeColor.B), 0.00));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(edgeColor, 0.62 * alpha), 0.18));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(baseColor, 0.90 * alpha), 0.55));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(baseColor, (barHidden ? 0.96 : 1.00) * alpha), 1.00));
            gradient.Freeze();

            SurfaceBackgroundBorder.Background = gradient;
            SurfaceBackgroundBorder.CornerRadius = barHidden ? new CornerRadius(10) : new CornerRadius(10, 10, 0, 0);
            SurfaceBackgroundBorder.BorderThickness = barHidden ? new Thickness(0) : new Thickness(0, 0, 0, 1.5);
            SurfaceBackgroundBorder.BorderBrush = barHidden ? Brushes.Transparent : CreateAlphaBorderBrush(theme.Border, alpha);
        }
        else if (mode == OverlayMode.BarBottom)
        {
            var gradient = new LinearGradientBrush
            {
                StartPoint = new Point(0, 0),
                EndPoint = new Point(0, 1)
            };
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(baseColor, (barHidden ? 0.96 : 1.00) * alpha), 0.00));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(baseColor, 0.90 * alpha), 0.45));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(edgeColor, 0.62 * alpha), 0.82));
            gradient.GradientStops.Add(new GradientStop(Color.FromArgb(0, edgeColor.R, edgeColor.G, edgeColor.B), 1.00));
            gradient.Freeze();

            SurfaceBackgroundBorder.Background = gradient;
            SurfaceBackgroundBorder.CornerRadius = barHidden ? new CornerRadius(10) : new CornerRadius(0, 0, 10, 10);
            SurfaceBackgroundBorder.BorderThickness = barHidden ? new Thickness(0) : new Thickness(0, 1.5, 0, 0);
            SurfaceBackgroundBorder.BorderBrush = barHidden ? Brushes.Transparent : CreateAlphaBorderBrush(theme.Border, alpha);
        }
        else
        {
            var gradient = new LinearGradientBrush
            {
                StartPoint = new Point(0, 0),
                EndPoint = new Point(0, 1)
            };
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(theme.Card, alpha), 0.00));
            gradient.GradientStops.Add(new GradientStop(ThemePalette.WithAlpha(theme.Bg, Math.Min(1.0, alpha * 1.04)), 1.00));
            gradient.Freeze();

            SurfaceBackgroundBorder.Background = gradient;
            SurfaceBackgroundBorder.CornerRadius = barHidden ? new CornerRadius(12) : new CornerRadius(0, 0, 12, 12);
            SurfaceBackgroundBorder.BorderThickness = barHidden ? new Thickness(1.2) : new Thickness(1.2, 0, 1.2, 1.2);
            SurfaceBackgroundBorder.BorderBrush = CreateAlphaBorderBrush(theme.BorderLight, alpha);
        }
    }

    private static Brush CreateAlphaBorderBrush(Color borderColor, double bgOpacity)
    {
        if (bgOpacity <= 0.01)
        {
            return Brushes.Transparent;
        }

        var brush = new SolidColorBrush(ThemePalette.WithAlpha(borderColor, Math.Max(0.45, bgOpacity)));
        brush.Freeze();
        return brush;
    }
}
