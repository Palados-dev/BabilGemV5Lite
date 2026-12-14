using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Theme;
using BabilUI.Services;

namespace BabilUI.Overlays.Toast;

/// <summary>
/// Click-through DWM-glass toast notification card with WDA_EXCLUDEFROMCAPTURE protection.
/// </summary>
public partial class ToastNotificationWindow : Window
{
    private readonly DispatcherTimer _hideTimer;
    private ThemePalette _palette = ThemeService.Instance.CurrentPalette;
    private ToastTone _currentTone = ToastTone.Accent;
    private bool _tagUsesAccent;
    private int _fadeGeneration;
    private bool _isFadingOut;

    public DwmWindowHelper DwmHelper { get; }

    public ToastNotificationWindow(Action<string, string>? onError = null)
    {
        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: true, onError: onError);

        _hideTimer = new DispatcherTimer(DispatcherPriority.Normal, Dispatcher);
        _hideTimer.Tick += OnHideTimerTick;

        ThemeService.Instance.ThemeChanged += OnThemeServiceChanged;
        ApplyTheme(_palette);
    }

    public IntPtr EnsureInitializedHandle() => DwmHelper.EnsureInitializedHandle();

    public void ApplyTheme(ThemePalette palette)
    {
        _palette = palette ?? ThemeService.Instance.CurrentPalette;
        UpdateThemeVisuals();
    }

    public void ApplyPreviewMessage(string message)
    {
        _hideTimer.Stop();
        _isFadingOut = false;
        _fadeGeneration++;
        CardHost.BeginAnimation(OpacityProperty, null);
        CardHost.Opacity = 1.0;
        ApplyClassifiedContent(message);
    }

    public void ShowMessage(string message, double durationSeconds = 1.5)
    {
        if (string.IsNullOrWhiteSpace(message))
        {
            return;
        }

        _hideTimer.Stop();
        _isFadingOut = false;
        _fadeGeneration++;

        ApplyClassifiedContent(message);
        EnsureInitializedHandle();

        Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        double dpi = OverlayWin32Native.GetDpiScaleForPoint(45, 45);
        int physW = Math.Max(200, (int)Math.Ceiling(DesiredSize.Width * dpi));
        int physH = Math.Max(48, (int)Math.Ceiling(DesiredSize.Height * dpi));

        bool wasVisible = IsVisible;
        if (!wasVisible)
        {
            CardHost.BeginAnimation(OpacityProperty, null);
            CardHost.Opacity = 0.0;
            Show();
        }

        IntPtr hwnd = DwmHelper.Hwnd;
        if (hwnd != IntPtr.Zero && OverlayWin32Native.IsWindow(hwnd))
        {
            OverlayWin32Native.SetWindowPos(
                hwnd,
                OverlayWin32Native.HWND_TOPMOST,
                45,
                45,
                physW,
                physH,
                OverlayWin32Native.SWP_NOACTIVATE | OverlayWin32Native.SWP_SHOWWINDOW);
            DwmHelper.VerifyAffinity();
        }

        AnimateCardOpacity(CardHost.Opacity, 1.0, TimeSpan.FromMilliseconds(160), isEaseOut: true);

        _hideTimer.Interval = TimeSpan.FromSeconds(Math.Clamp(durationSeconds, 0.2, 30.0));
        _hideTimer.Start();
    }

    public void HideAnimated()
    {
        if (!IsVisible)
        {
            return;
        }

        _hideTimer.Stop();
        _isFadingOut = true;
        int gen = ++_fadeGeneration;

        var anim = new DoubleAnimation(CardHost.Opacity, 0.0, new Duration(TimeSpan.FromMilliseconds(220)))
        {
            EasingFunction = new CubicEase { EasingMode = EasingMode.EaseIn },
            FillBehavior = FillBehavior.Stop
        };
        anim.Completed += (_, _) =>
        {
            if (gen == _fadeGeneration && _isFadingOut)
            {
                _isFadingOut = false;
                CardHost.Opacity = 0.0;
                Hide();
            }
        };
        CardHost.BeginAnimation(OpacityProperty, anim);
    }

    protected override void OnClosed(EventArgs e)
    {
        _hideTimer.Stop();
        _hideTimer.Tick -= OnHideTimerTick;
        ThemeService.Instance.ThemeChanged -= OnThemeServiceChanged;
        base.OnClosed(e);
    }

    private void OnThemeServiceChanged(object? sender, ThemePalette palette)
    {
        if (Dispatcher.HasShutdownStarted)
        {
            return;
        }

        if (Dispatcher.CheckAccess())
        {
            ApplyTheme(palette);
        }
        else
        {
            Dispatcher.BeginInvoke(() => ApplyTheme(palette));
        }
    }

    private void OnHideTimerTick(object? sender, EventArgs e)
    {
        _hideTimer.Stop();
        HideAnimated();
    }

    private void ApplyClassifiedContent(string message)
    {
        ToastVisualModel model = ToastMessageClassifier.Classify(message);
        _currentTone = model.Tone;
        _tagUsesAccent = !string.IsNullOrEmpty(model.Tag) && model.Tag.StartsWith('[');

        if (string.IsNullOrEmpty(model.Tag))
        {
            TagLabel.Text = string.Empty;
            TagLabel.Visibility = Visibility.Collapsed;
        }
        else
        {
            TagLabel.Text = model.Tag;
            TagLabel.Visibility = Visibility.Visible;
        }

        BodyLabel.Text = model.Body;
        BodyLabel.FontSize = model.BodyFontSize;
        UpdateThemeVisuals();
    }

    private void UpdateThemeVisuals()
    {
        Color bgTop = _palette.IsLight
            ? ThemePalette.WithAlpha(Colors.White, 0.97)
            : ThemePalette.WithAlpha(_palette.Card, 0.93);
        Color bgBottom = _palette.IsLight
            ? ThemePalette.WithAlpha(_palette.Sidebar, 0.98)
            : ThemePalette.WithAlpha(_palette.Bg, 0.97);

        var bgBrush = new LinearGradientBrush(bgTop, bgBottom, new Point(0, 0), new Point(1, 1));
        bgBrush.Freeze();
        CardHost.Background = bgBrush;

        var borderBrush = new LinearGradientBrush(_palette.Accent, _palette.Cyan, new Point(0, 0), new Point(1, 1));
        borderBrush.Freeze();
        CardHost.BorderBrush = borderBrush;

        CardShadow.Opacity = _palette.IsLight ? 0.22 : 0.45;

        Color indicatorColor = _currentTone switch
        {
            ToastTone.Green => _palette.Green,
            ToastTone.Red => _palette.Red,
            _ => _palette.Accent
        };
        var pillBrush = new SolidColorBrush(indicatorColor);
        pillBrush.Freeze();
        IndicatorPill.Background = pillBrush;

        Color tagColor = _tagUsesAccent ? _palette.Accent : _palette.TextDim;
        var tagBrush = new SolidColorBrush(tagColor);
        tagBrush.Freeze();
        TagLabel.Foreground = tagBrush;

        bool bodyUsesStatusTint = TagLabel.Visibility == Visibility.Visible &&
                                  (_currentTone == ToastTone.Green || _currentTone == ToastTone.Red) &&
                                  !_tagUsesAccent;
        Color bodyColor = bodyUsesStatusTint ? indicatorColor : _palette.Text;
        var bodyBrush = new SolidColorBrush(bodyColor);
        bodyBrush.Freeze();
        BodyLabel.Foreground = bodyBrush;
    }

    private void AnimateCardOpacity(double from, double to, Duration duration, bool isEaseOut)
    {
        var anim = new DoubleAnimation(from, to, duration)
        {
            EasingFunction = new CubicEase { EasingMode = isEaseOut ? EasingMode.EaseOut : EasingMode.EaseIn },
            FillBehavior = FillBehavior.HoldEnd
        };
        CardHost.BeginAnimation(OpacityProperty, anim);
    }
}
