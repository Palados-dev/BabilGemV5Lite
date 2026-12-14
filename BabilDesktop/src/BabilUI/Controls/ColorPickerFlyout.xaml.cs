using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using BabilDesktop.Shared.Theme;

namespace BabilUI.Controls;

/// <summary>
/// GPU-lightweight 2D HSV + Hex color picker emitting live preview events and rollback on cancel.
/// </summary>
public partial class ColorPickerFlyout : UserControl
{
    private const int SvWidth = 180;
    private const int SvHeight = 140;
    private const int HueHeight = 140;

    private readonly WriteableBitmap _svBitmap = new(SvWidth, SvHeight, 96, 96, PixelFormats.Bgr32, null);
    private readonly WriteableBitmap _hueBitmap = new(12, HueHeight, 96, 96, PixelFormats.Bgr32, null);
    private readonly byte[] _svPixels = new byte[SvWidth * SvHeight * 4];

    private double _hue;
    private double _sat = 1.0;
    private double _val = 1.0;
    private Color _initialColor = Color.FromRgb(124, 92, 252);
    private Color _selectedColor = Color.FromRgb(124, 92, 252);
    private bool _draggingSv;
    private bool _draggingHue;
    private bool _suppressHexChange;

    public ColorPickerFlyout()
    {
        InitializeComponent();
        SvImage.Source = _svBitmap;
        HueImage.Source = _hueBitmap;
        RenderHueStrip();
        SetInitialColor(_initialColor);
    }

    public Color SelectedColor => _selectedColor;
    public string SelectedHex => ThemePalette.ToHex(_selectedColor);

    public event EventHandler<Color>? PreviewColorChanged;
    public event EventHandler<Color>? ColorApplied;
    public event EventHandler<Color>? Cancelled;

    public void SetInitialHex(string? hex)
    {
        Color c = ThemePalette.TryParseHex(hex, out Color parsed) ? parsed : Color.FromRgb(124, 92, 252);
        SetInitialColor(c);
    }

    public void SetInitialColor(Color color)
    {
        _initialColor = color;
        _selectedColor = color;
        RgbToHsv(color, out _hue, out _sat, out _val);
        InitialSwatch.Background = new SolidColorBrush(_initialColor);
        RenderSvSquare();
        UpdateSwatchesAndHex(emitPreview: false);
    }

    private void RenderHueStrip()
    {
        byte[] buf = new byte[12 * HueHeight * 4];
        for (int y = 0; y < HueHeight; y++)
        {
            double h = (double)y / (HueHeight - 1) * 360.0;
            Color c = HsvToRgb(h, 1.0, 1.0);
            for (int x = 0; x < 12; x++)
            {
                int idx = (y * 12 + x) * 4;
                buf[idx] = c.B;
                buf[idx + 1] = c.G;
                buf[idx + 2] = c.R;
                buf[idx + 3] = 255;
            }
        }

        _hueBitmap.WritePixels(new Int32Rect(0, 0, 12, HueHeight), buf, 12 * 4, 0);
    }

    private void RenderSvSquare()
    {
        for (int y = 0; y < SvHeight; y++)
        {
            double v = 1.0 - (double)y / (SvHeight - 1);
            for (int x = 0; x < SvWidth; x++)
            {
                double s = (double)x / (SvWidth - 1);
                Color c = HsvToRgb(_hue, s, v);
                int idx = (y * SvWidth + x) * 4;
                _svPixels[idx] = c.B;
                _svPixels[idx + 1] = c.G;
                _svPixels[idx + 2] = c.R;
                _svPixels[idx + 3] = 255;
            }
        }

        _svBitmap.WritePixels(new Int32Rect(0, 0, SvWidth, SvHeight), _svPixels, SvWidth * 4, 0);
    }

    private void UpdateSwatchesAndHex(bool emitPreview)
    {
        _selectedColor = HsvToRgb(_hue, _sat, _val);
        var brush = new SolidColorBrush(_selectedColor);
        brush.Freeze();
        CurrentSwatch.Background = brush;

        _suppressHexChange = true;
        HexInput.Text = ThemePalette.ToHex(_selectedColor);
        _suppressHexChange = false;

        double svW = SvSurface.ActualWidth > 0 ? SvSurface.ActualWidth : SvWidth;
        double svH = SvSurface.ActualHeight > 0 ? SvSurface.ActualHeight : SvHeight;
        Canvas.SetLeft(SvSelector, _sat * svW - 6);
        Canvas.SetTop(SvSelector, (1.0 - _val) * svH - 6);

        double hH = HueSurface.ActualHeight > 0 ? HueSurface.ActualHeight : HueHeight;
        Canvas.SetTop(HueSelector, (_hue / 360.0) * hH - 2.5);

        if (emitPreview)
        {
            PreviewColorChanged?.Invoke(this, _selectedColor);
        }
    }

    private void OnSvMouseDown(object sender, MouseButtonEventArgs e)
    {
        _draggingSv = true;
        SvSurface.CaptureMouse();
        UpdateSvFromPoint(e.GetPosition(SvSurface));
    }

    private void OnSvMouseMove(object sender, MouseEventArgs e)
    {
        if (_draggingSv)
        {
            UpdateSvFromPoint(e.GetPosition(SvSurface));
        }
    }

    private void OnSvMouseUp(object sender, MouseButtonEventArgs e)
    {
        if (_draggingSv)
        {
            _draggingSv = false;
            SvSurface.ReleaseMouseCapture();
        }
    }

    private void UpdateSvFromPoint(Point pt)
    {
        double w = Math.Max(1, SvSurface.ActualWidth);
        double h = Math.Max(1, SvSurface.ActualHeight);
        _sat = Math.Clamp(pt.X / w, 0.0, 1.0);
        _val = 1.0 - Math.Clamp(pt.Y / h, 0.0, 1.0);
        UpdateSwatchesAndHex(emitPreview: true);
    }

    private void OnHueMouseDown(object sender, MouseButtonEventArgs e)
    {
        _draggingHue = true;
        HueSurface.CaptureMouse();
        UpdateHueFromPoint(e.GetPosition(HueSurface));
    }

    private void OnHueMouseMove(object sender, MouseEventArgs e)
    {
        if (_draggingHue)
        {
            UpdateHueFromPoint(e.GetPosition(HueSurface));
        }
    }

    private void OnHueMouseUp(object sender, MouseButtonEventArgs e)
    {
        if (_draggingHue)
        {
            _draggingHue = false;
            HueSurface.ReleaseMouseCapture();
        }
    }

    private void UpdateHueFromPoint(Point pt)
    {
        double h = Math.Max(1, HueSurface.ActualHeight);
        _hue = Math.Clamp(pt.Y / h, 0.0, 1.0) * 359.99;
        RenderSvSquare();
        UpdateSwatchesAndHex(emitPreview: true);
    }

    private void OnHexTextChanged(object sender, TextChangedEventArgs e)
    {
        if (_suppressHexChange)
        {
            return;
        }

        if (ThemePalette.TryParseHex(HexInput.Text, out Color parsed))
        {
            _selectedColor = parsed;
            RgbToHsv(parsed, out _hue, out _sat, out _val);
            RenderSvSquare();
            var brush = new SolidColorBrush(parsed);
            brush.Freeze();
            CurrentSwatch.Background = brush;
            PreviewColorChanged?.Invoke(this, parsed);
        }
    }

    private void OnApplyClick(object sender, RoutedEventArgs e)
    {
        ColorApplied?.Invoke(this, _selectedColor);
    }

    private void OnCancelClick(object sender, RoutedEventArgs e)
    {
        _selectedColor = _initialColor;
        Cancelled?.Invoke(this, _initialColor);
    }

    internal static Color HsvToRgb(double h, double s, double v)
    {
        double c = v * s;
        double x = c * (1.0 - Math.Abs((h / 60.0) % 2.0 - 1.0));
        double m = v - c;

        (double r1, double g1, double b1) = h switch
        {
            < 60 => (c, x, 0.0),
            < 120 => (x, c, 0.0),
            < 180 => (0.0, c, x),
            < 240 => (0.0, x, c),
            < 300 => (x, 0.0, c),
            _ => (c, 0.0, x)
        };

        return Color.FromRgb(
            (byte)Math.Clamp(Math.Round((r1 + m) * 255.0), 0, 255),
            (byte)Math.Clamp(Math.Round((g1 + m) * 255.0), 0, 255),
            (byte)Math.Clamp(Math.Round((b1 + m) * 255.0), 0, 255));
    }

    internal static void RgbToHsv(Color color, out double h, out double s, out double v)
    {
        double r = color.R / 255.0;
        double g = color.G / 255.0;
        double b = color.B / 255.0;
        double max = Math.Max(r, Math.Max(g, b));
        double min = Math.Min(r, Math.Min(g, b));
        double delta = max - min;

        h = 0;
        if (delta > 1e-6)
        {
            if (Math.Abs(max - r) < 1e-6)
            {
                h = 60.0 * (((g - b) / delta) % 6.0);
            }
            else if (Math.Abs(max - g) < 1e-6)
            {
                h = 60.0 * ((b - r) / delta + 2.0);
            }
            else
            {
                h = 60.0 * ((r - g) / delta + 4.0);
            }

            if (h < 0)
            {
                h += 360.0;
            }
        }

        s = max <= 1e-6 ? 0.0 : delta / max;
        v = max;
    }
}
