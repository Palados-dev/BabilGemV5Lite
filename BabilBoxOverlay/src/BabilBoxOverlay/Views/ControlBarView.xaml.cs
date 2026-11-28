using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using BabilBoxOverlay.Models;
using BabilBoxOverlay.Services;

namespace BabilBoxOverlay.Views;

/// <summary>
/// Shared interactive control bar UserControl hosted by ControlBarWindow and PreviewRenderer.
/// </summary>
public partial class ControlBarView : UserControl
{
    public const double InlineOpacityBreakpoint = 620.0;
    private const string UnlockedIconPathData = "M3,6 H11 V12 H3 Z M4.5,6 V3.8 A2.5,2.5 0 0 1 9.5,3.8";
    private const string LockedIconPathData = "M3,6 H11 V12 H3 Z M4.5,6 V4 A2.5,2.5 0 0 1 9.5,4 V6";
    private const string VisAlwaysIconPathData = "M1,6 Q7,1 13,6 Q7,11 1,6 Z M7,4.2 A1.8,1.8 0 1 1 6.99,4.2 Z";
    private const string VisPeekIconPathData = "M1,2.5 H13 M2.5,6.5 H11.5 M4.5,10.5 H9.5";
    private const string VisHideIconPathData = "M1,6 Q7,1 13,6 Q7,11 1,6 Z M2,10.5 L12,1.5";

    private bool _isSyncingFromState;
    private BarVisualState _currentVisualState = BarVisualState.Expanded;

    public event Action<OverlayMode>? ModeSelected;
    public event Action? BacklogRequested;
    public event Action? FontPickerRequested;
    public event Action? OpacityFlyoutRequested;
    public event Action<int>? FontSizeDeltaRequested;
    public event Action<double>? BgOpacityChanged;
    public event Action<double>? TextOpacityChanged;
    public event Action? BarVisibilityCycleRequested;
    public event Action? DynamicExpandToggled;
    public event Action? LockToggled;
    public event Action? HideRequested;

    public event EventHandler<DragStartedEventArgs>? MoveDragStarted;
    public event EventHandler<DragDeltaEventArgs>? MoveDragDelta;
    public event EventHandler<DragCompletedEventArgs>? MoveDragCompleted;

    public event EventHandler<DragStartedEventArgs>? ResizeLeftDragStarted;
    public event EventHandler<DragDeltaEventArgs>? ResizeLeftDragDelta;
    public event EventHandler<DragCompletedEventArgs>? ResizeLeftDragCompleted;

    public event EventHandler<DragStartedEventArgs>? ResizeRightDragStarted;
    public event EventHandler<DragDeltaEventArgs>? ResizeRightDragDelta;
    public event EventHandler<DragCompletedEventArgs>? ResizeRightDragCompleted;

    public event EventHandler<DragStartedEventArgs>? ResizeCornerDragStarted;
    public event EventHandler<DragDeltaEventArgs>? ResizeCornerDragDelta;
    public event EventHandler<DragCompletedEventArgs>? ResizeCornerDragCompleted;

    public ControlBarView()
    {
        InitializeComponent();

        DragMoveThumb.DragStarted += (s, e) => MoveDragStarted?.Invoke(s, e);
        DragMoveThumb.DragDelta += (s, e) => MoveDragDelta?.Invoke(s, e);
        DragMoveThumb.DragCompleted += (s, e) => MoveDragCompleted?.Invoke(s, e);

        CenterDragThumb.DragStarted += (s, e) => MoveDragStarted?.Invoke(s, e);
        CenterDragThumb.DragDelta += (s, e) => MoveDragDelta?.Invoke(s, e);
        CenterDragThumb.DragCompleted += (s, e) => MoveDragCompleted?.Invoke(s, e);

        ResizeLeftThumb.DragStarted += (s, e) => ResizeLeftDragStarted?.Invoke(s, e);
        ResizeLeftThumb.DragDelta += (s, e) => ResizeLeftDragDelta?.Invoke(s, e);
        ResizeLeftThumb.DragCompleted += (s, e) => ResizeLeftDragCompleted?.Invoke(s, e);

        ResizeRightThumb.DragStarted += (s, e) => ResizeRightDragStarted?.Invoke(s, e);
        ResizeRightThumb.DragDelta += (s, e) => ResizeRightDragDelta?.Invoke(s, e);
        ResizeRightThumb.DragCompleted += (s, e) => ResizeRightDragCompleted?.Invoke(s, e);

        ResizeCornerThumb.DragStarted += (s, e) => ResizeCornerDragStarted?.Invoke(s, e);
        ResizeCornerThumb.DragDelta += (s, e) => ResizeCornerDragDelta?.Invoke(s, e);
        ResizeCornerThumb.DragCompleted += (s, e) => ResizeCornerDragCompleted?.Invoke(s, e);

        SizeChanged += (_, args) => UpdateResponsiveLayout(args.NewSize.Width);
    }

    /// <summary>
    /// Synchronizes all control visuals from an immutable state snapshot without firing change events.
    /// </summary>
    public void ApplyState(OverlayStateSnapshot snapshot, double? explicitWidthDip = null)
    {
        _isSyncingFromState = true;
        try
        {
            if (snapshot.Mode == OverlayMode.Box)
            {
                BarRootBorder.CornerRadius = new CornerRadius(12, 12, 0, 0);
                BarRootBorder.BorderThickness = new Thickness(1.2, 1.2, 1.2, 1);
            }
            else
            {
                BarRootBorder.CornerRadius = new CornerRadius(10);
                BarRootBorder.BorderThickness = new Thickness(1);
            }

            UpdateModePillVisual(ModeBarTopButton, snapshot.Mode == OverlayMode.BarTop);
            UpdateModePillVisual(ModeBarBottomButton, snapshot.Mode == OverlayMode.BarBottom);
            UpdateModePillVisual(ModeBoxButton, snapshot.Mode == OverlayMode.Box);

            BacklogCountText.Text = snapshot.Backlog.Count.ToString();
            FontFamilyLabel.Text = snapshot.FontFamily;
            FontSizeReadout.Text = snapshot.FontSize.ToString();

            int bgPct = (int)Math.Round(snapshot.BgOpacity * 100.0);
            int txtPct = (int)Math.Round(snapshot.TextOpacity * 100.0);
            BgOpacitySlider.Value = bgPct;
            BgOpacityReadout.Text = $"{bgPct}%";
            TextOpacitySlider.Value = txtPct;
            TextOpacityReadout.Text = $"{txtPct}%";
            CompactOpacityText.Text = $"BG {bgPct}%";

            ApplyBarVisibilityButtonVisuals(snapshot.BarVisibility, snapshot.UiLanguage);
            ApplyDynamicExpandVisuals(snapshot.DynamicExpand, snapshot.UiLanguage);
            ApplyLockVisuals(snapshot.Locked);
            ResizeCornerThumb.Cursor = snapshot.Mode == OverlayMode.BarTop ? Cursors.SizeNESW : Cursors.SizeNWSE;
            PeekLineIndicator.VerticalAlignment = snapshot.Mode == OverlayMode.BarTop
                ? VerticalAlignment.Top
                : VerticalAlignment.Bottom;

            double width = explicitWidthDip ?? (ActualWidth > 0 ? ActualWidth : snapshot.Geometry.Width);
            UpdateResponsiveLayout(width);
        }
        finally
        {
            _isSyncingFromState = false;
        }
    }

    public void SetVisualCollapseState(BarVisualState visualState, OverlayMode mode, bool animate = true)
    {
        _currentVisualState = visualState;
        PeekLineIndicator.VerticalAlignment = mode == OverlayMode.BarTop
            ? VerticalAlignment.Top
            : VerticalAlignment.Bottom;

        double targetBarOpacity = visualState == BarVisualState.Expanded ? 1.0 : 0.0;
        double targetPeekOpacity = visualState == BarVisualState.PeekLine ? 0.62 : 0.0;
        BarRootBorder.IsHitTestVisible = visualState == BarVisualState.Expanded;

        if (!animate)
        {
            BarRootBorder.BeginAnimation(OpacityProperty, null);
            PeekLineIndicator.BeginAnimation(OpacityProperty, null);
            BarRootBorder.Opacity = targetBarOpacity;
            PeekLineIndicator.Opacity = targetPeekOpacity;
            return;
        }

        int durationMs = visualState == BarVisualState.Expanded ? 120 : 180;
        var ease = new CubicEase
        {
            EasingMode = visualState == BarVisualState.Expanded ? EasingMode.EaseOut : EasingMode.EaseIn
        };
        var duration = new Duration(TimeSpan.FromMilliseconds(durationMs));

        BarRootBorder.BeginAnimation(OpacityProperty, new DoubleAnimation(targetBarOpacity, duration)
        {
            EasingFunction = ease,
            FillBehavior = FillBehavior.HoldEnd
        });
        PeekLineIndicator.BeginAnimation(OpacityProperty, new DoubleAnimation(targetPeekOpacity, duration)
        {
            EasingFunction = ease,
            FillBehavior = FillBehavior.HoldEnd
        });
    }

    private void ApplyBarVisibilityButtonVisuals(BarVisibilityMode visibility, string language)
    {
        bool isTr = !string.Equals(language, "en", StringComparison.OrdinalIgnoreCase);
        switch (visibility)
        {
            case BarVisibilityMode.Always:
                BarVisibilityIconPath.Data = Geometry.Parse(VisAlwaysIconPathData);
                BarVisibilityButton.Background = TryFindBrush("ThemeAccentDimBrush", Brushes.Transparent);
                BarVisibilityButton.BorderBrush = TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue);
                BarVisibilityIconPath.Stroke = TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue);
                AutomationProperties.SetHelpText(
                    BarVisibilityButton,
                    isTr ? "Şerit Görünürlüğü: Tam Görünür (Değiştirmek için tıkla)" : "Bar Visibility: Always Visible (Click to cycle)");
                break;

            case BarVisibilityMode.PeekLine:
                BarVisibilityIconPath.Data = Geometry.Parse(VisPeekIconPathData);
                BarVisibilityButton.Background = TryFindBrush("ThemeCardBrush", Brushes.Transparent);
                BarVisibilityButton.BorderBrush = TryFindBrush("ThemeCyanBrush", Brushes.Cyan);
                BarVisibilityIconPath.Stroke = TryFindBrush("ThemeCyanBrush", Brushes.Cyan);
                AutomationProperties.SetHelpText(
                    BarVisibilityButton,
                    isTr ? "Şerit Görünürlüğü: Fare Gidince İnce Şerit (Değiştirmek için tıkla)" : "Bar Visibility: Thin Peek Strip (Click to cycle)");
                break;

            case BarVisibilityMode.AutoHide:
                BarVisibilityIconPath.Data = Geometry.Parse(VisHideIconPathData);
                BarVisibilityButton.Background = TryFindBrush("ThemeCardBrush", Brushes.Transparent);
                BarVisibilityButton.BorderBrush = TryFindBrush("ThemeBorderBrush", Brushes.Gray);
                BarVisibilityIconPath.Stroke = TryFindBrush("ThemeTextMutedBrush", Brushes.Gray);
                AutomationProperties.SetHelpText(
                    BarVisibilityButton,
                    isTr ? "Şerit Görünürlüğü: Fare Gidince Tam Gizle (Değiştirmek için tıkla)" : "Bar Visibility: Auto-Hide on Leave (Click to cycle)");
                break;
        }

        if (_currentVisualState == BarVisualState.Expanded)
        {
            BarRootBorder.IsHitTestVisible = true;
        }
    }

    private void ApplyDynamicExpandVisuals(bool enabled, string language)
    {
        bool isTr = !string.Equals(language, "en", StringComparison.OrdinalIgnoreCase);
        if (enabled)
        {
            DynamicExpandButton.Background = TryFindBrush("ThemeAccentDimBrush", Brushes.Transparent);
            DynamicExpandButton.BorderBrush = TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue);
            DynamicExpandIconPath.Stroke = TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue);
            AutomationProperties.SetHelpText(
                DynamicExpandButton,
                isTr ? "Dinamik Yükseklik: Açık (Kapatmak için tıkla)" : "Dynamic Auto-Expand: On (Click to disable)");
        }
        else
        {
            DynamicExpandButton.Background = TryFindBrush("ThemeCardBrush", Brushes.Transparent);
            DynamicExpandButton.BorderBrush = TryFindBrush("ThemeBorderBrush", Brushes.Gray);
            DynamicExpandIconPath.Stroke = TryFindBrush("ThemeTextMutedBrush", Brushes.Gray);
            AutomationProperties.SetHelpText(
                DynamicExpandButton,
                isTr ? "Dinamik Yükseklik: Kapalı (Açmak için tıkla)" : "Dynamic Auto-Expand: Off (Click to enable)");
        }
    }

    private void ApplyLockVisuals(bool locked)
    {
        DragMoveThumb.IsEnabled = !locked;
        DragMoveThumb.Cursor = locked ? Cursors.Arrow : Cursors.SizeAll;
        DragMoveThumb.Opacity = locked ? 0.25 : 1.0;

        CenterDragThumb.IsEnabled = !locked;
        CenterDragThumb.Cursor = locked ? Cursors.Arrow : Cursors.SizeAll;

        Visibility resizeVis = locked ? Visibility.Collapsed : Visibility.Visible;
        ResizeLeftThumb.IsEnabled = !locked;
        ResizeLeftThumb.Visibility = resizeVis;
        ResizeRightThumb.IsEnabled = !locked;
        ResizeRightThumb.Visibility = resizeVis;
        ResizeCornerThumb.IsEnabled = !locked;
        ResizeCornerThumb.Visibility = resizeVis;

        LockIconPath.Data = Geometry.Parse(locked ? LockedIconPathData : UnlockedIconPathData);
        if (locked)
        {
            LockButton.Background = TryFindBrush("ThemeGreenDimBrush", Brushes.Transparent);
            LockButton.BorderBrush = TryFindBrush("ThemeGreenBrush", Brushes.LimeGreen);
            LockIconPath.Stroke = TryFindBrush("ThemeGreenBrush", Brushes.LimeGreen);
        }
        else
        {
            LockButton.Background = TryFindBrush("ThemeCardBrush", Brushes.Transparent);
            LockButton.BorderBrush = TryFindBrush("ThemeBorderBrush", Brushes.Gray);
            LockIconPath.Stroke = TryFindBrush("ThemeTextDimBrush", Brushes.LightGray);
        }
    }

    private void UpdateModePillVisual(Button btn, bool active)
    {
        btn.Foreground = active
            ? TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue)
            : TryFindBrush("ThemeTextMutedBrush", Brushes.Gray);

        btn.ApplyTemplate();
        if (btn.Template?.FindName("PillBd", btn) is Border pillBorder)
        {
            pillBorder.Background = active
                ? TryFindBrush("ThemeAccentDimBrush", Brushes.Transparent)
                : Brushes.Transparent;
            pillBorder.BorderBrush = active
                ? TryFindBrush("ThemeAccentBrush", Brushes.DeepSkyBlue)
                : Brushes.Transparent;
        }
    }

    public void UpdateResponsiveLayout(double widthDip)
    {
        bool wide = widthDip <= 0 || widthDip >= InlineOpacityBreakpoint;
        InlineOpacityPanel.Visibility = wide ? Visibility.Visible : Visibility.Collapsed;
        CompactOpacityButton.Visibility = wide ? Visibility.Collapsed : Visibility.Visible;
    }

    private Brush TryFindBrush(string key, Brush fallback) =>
        TryFindResource(key) as Brush ?? fallback;

    private void OnModeBarTopClick(object sender, RoutedEventArgs e) => ModeSelected?.Invoke(OverlayMode.BarTop);
    private void OnModeBarBottomClick(object sender, RoutedEventArgs e) => ModeSelected?.Invoke(OverlayMode.BarBottom);
    private void OnModeBoxClick(object sender, RoutedEventArgs e) => ModeSelected?.Invoke(OverlayMode.Box);
    private void OnBacklogClick(object sender, RoutedEventArgs e) => BacklogRequested?.Invoke();
    private void OnFontPickerClick(object sender, RoutedEventArgs e) => FontPickerRequested?.Invoke();
    private void OnCompactOpacityClick(object sender, RoutedEventArgs e) => OpacityFlyoutRequested?.Invoke();
    private void OnFontSizeDownClick(object sender, RoutedEventArgs e) => FontSizeDeltaRequested?.Invoke(-1);
    private void OnFontSizeUpClick(object sender, RoutedEventArgs e) => FontSizeDeltaRequested?.Invoke(1);
    private void OnBarVisibilityClick(object sender, RoutedEventArgs e) => BarVisibilityCycleRequested?.Invoke();
    private void OnDynamicExpandClick(object sender, RoutedEventArgs e) => DynamicExpandToggled?.Invoke();
    private void OnLockClick(object sender, RoutedEventArgs e) => LockToggled?.Invoke();
    private void OnHideClick(object sender, RoutedEventArgs e) => HideRequested?.Invoke();

    private void OnBgSliderChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_isSyncingFromState || !IsInitialized)
        {
            return;
        }

        int pct = (int)Math.Round(e.NewValue);
        BgOpacityReadout.Text = $"{pct}%";
        CompactOpacityText.Text = $"BG {pct}%";
        BgOpacityChanged?.Invoke(pct / 100.0);
    }

    private void OnTextSliderChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_isSyncingFromState || !IsInitialized)
        {
            return;
        }

        int pct = (int)Math.Round(e.NewValue);
        TextOpacityReadout.Text = $"{pct}%";
        TextOpacityChanged?.Invoke(pct / 100.0);
    }
}
