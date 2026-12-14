using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using BabilDesktop.Shared.Theme;
using BabilUI.Localization;

namespace BabilUI.Controls;

/// <summary>
/// Compact color button opening a live HSV flyout popup with commit and rollback support.
/// </summary>
public partial class ColorSwatchPickerButton : UserControl
{
    public static readonly DependencyProperty ColorHexProperty =
        DependencyProperty.Register(
            nameof(ColorHex),
            typeof(string),
            typeof(ColorSwatchPickerButton),
            new FrameworkPropertyMetadata(string.Empty, FrameworkPropertyMetadataOptions.BindsTwoWayByDefault, OnVisualPropertyChanged));

    public static readonly DependencyProperty FallbackHexProperty =
        DependencyProperty.Register(
            nameof(FallbackHex),
            typeof(string),
            typeof(ColorSwatchPickerButton),
            new PropertyMetadata("#7c5cfc", OnVisualPropertyChanged));

    public static readonly DependencyProperty PlaceholderTextProperty =
        DependencyProperty.Register(
            nameof(PlaceholderText),
            typeof(string),
            typeof(ColorSwatchPickerButton),
            new PropertyMetadata(string.Empty, OnVisualPropertyChanged));

    public static readonly DependencyProperty ShowResetButtonProperty =
        DependencyProperty.Register(
            nameof(ShowResetButton),
            typeof(bool),
            typeof(ColorSwatchPickerButton),
            new PropertyMetadata(false, OnVisualPropertyChanged));

    private string _snapshotHex = string.Empty;
    private bool _committed;

    public ColorSwatchPickerButton()
    {
        InitializeComponent();
        Loaded += OnControlLoaded;
        Unloaded += OnControlUnloaded;
        UpdateVisualState();
    }

    private void OnControlLoaded(object sender, RoutedEventArgs e)
    {
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;
        UpdateVisualState();
    }

    private void OnControlUnloaded(object sender, RoutedEventArgs e)
    {
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => UpdateVisualState();

    public string ColorHex
    {
        get => (string)GetValue(ColorHexProperty);
        set => SetValue(ColorHexProperty, value);
    }

    public string FallbackHex
    {
        get => (string)GetValue(FallbackHexProperty);
        set => SetValue(FallbackHexProperty, value);
    }

    public string PlaceholderText
    {
        get => (string)GetValue(PlaceholderTextProperty);
        set => SetValue(PlaceholderTextProperty, value);
    }

    public bool ShowResetButton
    {
        get => (bool)GetValue(ShowResetButtonProperty);
        set => SetValue(ShowResetButtonProperty, value);
    }

    public event EventHandler<string>? PreviewColorChanged;
    public event EventHandler<string>? ColorCommitted;
    public event EventHandler<string>? ColorCancelled;
    public event EventHandler? ResetClicked;

    private static void OnVisualPropertyChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is ColorSwatchPickerButton control)
        {
            control.UpdateVisualState();
        }
    }

    private void UpdateVisualState()
    {
        bool hasExplicit = !string.IsNullOrWhiteSpace(ColorHex) && ThemePalette.TryParseHex(ColorHex, out Color parsed);
        if (hasExplicit)
        {
            string formatted = ThemePalette.ToHex(parsed).ToUpperInvariant();
            double lum = (0.299 * parsed.R + 0.587 * parsed.G + 0.114 * parsed.B) / 255.0;
            Color fg = lum > 0.6 ? Colors.Black : Colors.White;

            var bgBrush = new SolidColorBrush(parsed);
            bgBrush.Freeze();
            var fgBrush = new SolidColorBrush(fg);
            fgBrush.Freeze();

            SwatchButton.Background = bgBrush;
            HexLabel.Text = formatted;
            HexLabel.Foreground = fgBrush;
            MiniDot.Visibility = Visibility.Collapsed;
            ResetBtn.Visibility = ShowResetButton ? Visibility.Visible : Visibility.Collapsed;
        }
        else
        {
            Color dotColor = ThemePalette.TryParseHex(FallbackHex, out Color fb) ? fb : Color.FromRgb(124, 92, 252);
            var dotBrush = new SolidColorBrush(dotColor);
            dotBrush.Freeze();

            SwatchButton.SetResourceReference(BackgroundProperty, "ThemeInputBgBrush");
            HexLabel.SetResourceReference(TextBlock.ForegroundProperty, "ThemeTextBrush");
            HexLabel.Text = string.IsNullOrWhiteSpace(PlaceholderText) ? Loc.Instance["lbl_color_auto"] : PlaceholderText;
            MiniDot.Background = dotBrush;
            MiniDot.SetResourceReference(Border.BorderBrushProperty, "ThemeBorderLightBrush");
            MiniDot.Visibility = Visibility.Visible;
            ResetBtn.Visibility = Visibility.Collapsed;
        }
    }

    private void OnSwatchButtonClick(object sender, RoutedEventArgs e)
    {
        _committed = false;
        _snapshotHex = ColorHex ?? string.Empty;
        string seed = !string.IsNullOrWhiteSpace(_snapshotHex) ? _snapshotHex : FallbackHex;
        PickerFlyout.SetInitialHex(seed);
        FlyoutPopup.IsOpen = true;
    }

    private void OnFlyoutPreviewColorChanged(object? sender, Color color)
    {
        string hex = ThemePalette.ToHex(color);
        PreviewColorChanged?.Invoke(this, hex);
    }

    private void OnFlyoutColorApplied(object? sender, Color color)
    {
        string hex = ThemePalette.ToHex(color);
        _committed = true;
        ColorHex = hex;
        FlyoutPopup.IsOpen = false;
        ColorCommitted?.Invoke(this, hex);
    }

    private void OnFlyoutCancelled(object? sender, Color color)
    {
        _committed = false;
        FlyoutPopup.IsOpen = false;
    }

    private void OnPopupClosed(object? sender, EventArgs e)
    {
        if (!_committed)
        {
            ColorHex = _snapshotHex;
            ColorCancelled?.Invoke(this, _snapshotHex);
        }
    }

    private void OnResetClick(object sender, RoutedEventArgs e)
    {
        ColorHex = string.Empty;
        ResetClicked?.Invoke(this, EventArgs.Empty);
    }
}
