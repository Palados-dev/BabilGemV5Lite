using System.Windows;
using System.Windows.Controls;

namespace BabilUI.Controls;

/// <summary>
/// Slider subclass highlighting a theme-harmonized recommended interval directly inside the track groove.
/// </summary>
public class SafeZoneSlider : Slider
{
    private Border? _safeZoneBand;
    private Border? _safeMinTick;
    private Border? _safeMaxTick;
    private Grid? _trackHost;

    public static readonly DependencyProperty SafeMinProperty =
        DependencyProperty.Register(nameof(SafeMin), typeof(double), typeof(SafeZoneSlider),
            new PropertyMetadata(0.0, OnSafeZonePropertyChanged));

    public static readonly DependencyProperty SafeMaxProperty =
        DependencyProperty.Register(nameof(SafeMax), typeof(double), typeof(SafeZoneSlider),
            new PropertyMetadata(0.0, OnSafeZonePropertyChanged));

    public static readonly DependencyProperty ShowSafeZoneProperty =
        DependencyProperty.Register(nameof(ShowSafeZone), typeof(bool), typeof(SafeZoneSlider),
            new PropertyMetadata(true, OnSafeZonePropertyChanged));

    public static readonly DependencyProperty IsInSafeZoneProperty =
        DependencyProperty.Register(nameof(IsInSafeZone), typeof(bool), typeof(SafeZoneSlider),
            new PropertyMetadata(false));

    static SafeZoneSlider()
    {
        DefaultStyleKeyProperty.OverrideMetadata(
            typeof(SafeZoneSlider),
            new FrameworkPropertyMetadata(typeof(SafeZoneSlider)));
    }

    public SafeZoneSlider()
    {
        MouseWheelGuard.SetEnableScrollRedirect(this, true);
        Loaded += (_, _) => UpdateSafeZoneGeometry();
        SizeChanged += (_, _) => UpdateSafeZoneGeometry();
    }

    public double SafeMin
    {
        get => (double)GetValue(SafeMinProperty);
        set => SetValue(SafeMinProperty, value);
    }

    public double SafeMax
    {
        get => (double)GetValue(SafeMaxProperty);
        set => SetValue(SafeMaxProperty, value);
    }

    public bool ShowSafeZone
    {
        get => (bool)GetValue(ShowSafeZoneProperty);
        set => SetValue(ShowSafeZoneProperty, value);
    }

    public bool IsInSafeZone
    {
        get => (bool)GetValue(IsInSafeZoneProperty);
        private set => SetValue(IsInSafeZoneProperty, value);
    }

    public override void OnApplyTemplate()
    {
        base.OnApplyTemplate();
        _safeZoneBand = GetTemplateChild("PART_SafeZoneBand") as Border;
        _safeMinTick = GetTemplateChild("PART_SafeMinTick") as Border;
        _safeMaxTick = GetTemplateChild("PART_SafeMaxTick") as Border;
        _trackHost = GetTemplateChild("PART_TrackHost") as Grid;
        UpdateSafeZoneGeometry();
    }

    protected override void OnMinimumChanged(double oldMinimum, double newMinimum)
    {
        base.OnMinimumChanged(oldMinimum, newMinimum);
        UpdateSafeZoneGeometry();
    }

    protected override void OnMaximumChanged(double oldMaximum, double newMaximum)
    {
        base.OnMaximumChanged(oldMaximum, newMaximum);
        UpdateSafeZoneGeometry();
    }

    protected override void OnValueChanged(double oldValue, double newValue)
    {
        base.OnValueChanged(oldValue, newValue);
        UpdateIsInSafeZone();
    }

    private static void OnSafeZonePropertyChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is SafeZoneSlider slider)
        {
            slider.UpdateIsInSafeZone();
            slider.UpdateSafeZoneGeometry();
        }
    }

    private void UpdateIsInSafeZone()
    {
        IsInSafeZone = ShowSafeZone && SafeMax > SafeMin && Value >= SafeMin && Value <= SafeMax;
    }

    private void UpdateSafeZoneGeometry()
    {
        UpdateIsInSafeZone();

        double span = Maximum - Minimum;
        bool valid = ShowSafeZone && span > 0 && SafeMax > SafeMin;
        if (!valid)
        {
            SetPartCollapsed(_safeZoneBand);
            SetPartCollapsed(_safeMinTick);
            SetPartCollapsed(_safeMaxTick);
            return;
        }

        double hostWidth = _trackHost?.ActualWidth > 0 ? _trackHost.ActualWidth : ActualWidth;
        if (hostWidth <= 0)
        {
            return;
        }

        double lo = Math.Clamp((SafeMin - Minimum) / span, 0.0, 1.0);
        double hi = Math.Clamp((SafeMax - Minimum) / span, 0.0, 1.0);
        if (hi <= lo)
        {
            SetPartCollapsed(_safeZoneBand);
            SetPartCollapsed(_safeMinTick);
            SetPartCollapsed(_safeMaxTick);
            return;
        }

        if (_safeZoneBand is not null)
        {
            _safeZoneBand.Visibility = Visibility.Visible;
            _safeZoneBand.Margin = new Thickness(lo * hostWidth, 0, 0, 0);
            _safeZoneBand.Width = Math.Max(4.0, (hi - lo) * hostWidth);
        }

        if (_safeMinTick is not null)
        {
            _safeMinTick.Visibility = Visibility.Visible;
            _safeMinTick.Margin = new Thickness(Math.Clamp(lo * hostWidth - 1.0, 0, Math.Max(0, hostWidth - 2)), 0, 0, 0);
        }

        if (_safeMaxTick is not null)
        {
            _safeMaxTick.Visibility = Visibility.Visible;
            _safeMaxTick.Margin = new Thickness(Math.Clamp(hi * hostWidth - 1.0, 0, Math.Max(0, hostWidth - 2)), 0, 0, 0);
        }
    }

    private static void SetPartCollapsed(UIElement? part)
    {
        if (part is not null)
        {
            part.Visibility = Visibility.Collapsed;
        }
    }
}
