using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using BabilUI.Localization;

namespace BabilUI.Controls;

/// <summary>
/// Interactive keycap button supporting bind-listen state and single-click shortcut clearing.
/// </summary>
public partial class HotkeyRecorderControl : UserControl
{
    public static readonly DependencyProperty KeyDisplayProperty =
        DependencyProperty.Register(nameof(KeyDisplay), typeof(string), typeof(HotkeyRecorderControl),
            new PropertyMetadata(string.Empty, OnDisplayChanged));

    public static readonly DependencyProperty IsRecordingProperty =
        DependencyProperty.Register(nameof(IsRecording), typeof(bool), typeof(HotkeyRecorderControl),
            new PropertyMetadata(false, OnDisplayChanged));

    public static readonly DependencyProperty ShowClearButtonProperty =
        DependencyProperty.Register(nameof(ShowClearButton), typeof(bool), typeof(HotkeyRecorderControl),
            new PropertyMetadata(true, OnClearVisibilityChanged));

    public static readonly DependencyProperty EffectiveDisplayTextProperty =
        DependencyProperty.Register(nameof(EffectiveDisplayText), typeof(string), typeof(HotkeyRecorderControl),
            new PropertyMetadata(string.Empty));

    public static readonly DependencyProperty RecordCommandProperty =
        DependencyProperty.Register(nameof(RecordCommand), typeof(ICommand), typeof(HotkeyRecorderControl));

    public static readonly DependencyProperty ClearCommandProperty =
        DependencyProperty.Register(nameof(ClearCommand), typeof(ICommand), typeof(HotkeyRecorderControl));

    public static readonly DependencyProperty BindToolTipProperty =
        DependencyProperty.Register(nameof(BindToolTip), typeof(string), typeof(HotkeyRecorderControl),
            new PropertyMetadata(string.Empty, OnToolTipChanged));

    public static readonly DependencyProperty ClearToolTipProperty =
        DependencyProperty.Register(nameof(ClearToolTip), typeof(string), typeof(HotkeyRecorderControl),
            new PropertyMetadata(string.Empty, OnToolTipChanged));

    public HotkeyRecorderControl()
    {
        InitializeComponent();
        UpdateVisualText();
        UpdateClearButtonState();
        PropertyChangedEventManager.AddHandler(Loc.Instance, OnLocPropertyChanged, string.Empty);
    }

    private void OnLocPropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (Dispatcher.CheckAccess())
        {
            UpdateVisualText();
        }
        else
        {
            Dispatcher.BeginInvoke(UpdateVisualText);
        }
    }

    public string EffectiveDisplayText
    {
        get => (string)GetValue(EffectiveDisplayTextProperty);
        private set => SetValue(EffectiveDisplayTextProperty, value);
    }

    public string KeyDisplay
    {
        get => (string)GetValue(KeyDisplayProperty);
        set => SetValue(KeyDisplayProperty, value);
    }

    public bool IsRecording
    {
        get => (bool)GetValue(IsRecordingProperty);
        set => SetValue(IsRecordingProperty, value);
    }

    public bool ShowClearButton
    {
        get => (bool)GetValue(ShowClearButtonProperty);
        set => SetValue(ShowClearButtonProperty, value);
    }

    public ICommand? RecordCommand
    {
        get => (ICommand?)GetValue(RecordCommandProperty);
        set => SetValue(RecordCommandProperty, value);
    }

    public ICommand? ClearCommand
    {
        get => (ICommand?)GetValue(ClearCommandProperty);
        set => SetValue(ClearCommandProperty, value);
    }

    public string BindToolTip
    {
        get => (string)GetValue(BindToolTipProperty);
        set => SetValue(BindToolTipProperty, value);
    }

    public string ClearToolTip
    {
        get => (string)GetValue(ClearToolTipProperty);
        set => SetValue(ClearToolTipProperty, value);
    }

    public event EventHandler? RecordRequested;
    public event EventHandler? ClearRequested;

    private static void OnDisplayChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is HotkeyRecorderControl ctrl)
        {
            ctrl.UpdateVisualText();
            ctrl.UpdateClearButtonState();
        }
    }

    private static void OnClearVisibilityChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is HotkeyRecorderControl ctrl)
        {
            ctrl.UpdateClearButtonState();
        }
    }

    private static void OnToolTipChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is HotkeyRecorderControl ctrl)
        {
            ctrl.BindButton.ToolTip = string.IsNullOrWhiteSpace(ctrl.BindToolTip) ? null : ctrl.BindToolTip;
            ctrl.ClearButton.ToolTip = string.IsNullOrWhiteSpace(ctrl.ClearToolTip)
                ? Loc.Instance["hotkey_clear"]
                : ctrl.ClearToolTip;
        }
    }

    private void UpdateClearButtonState()
    {
        ClearButton.Visibility = ShowClearButton && !string.IsNullOrWhiteSpace(KeyDisplay)
            ? Visibility.Visible
            : Visibility.Collapsed;
    }

    private void UpdateVisualText()
    {
        EffectiveDisplayText = IsRecording
            ? "..."
            : (string.IsNullOrWhiteSpace(KeyDisplay) ? Loc.Instance["not_bound"] : KeyDisplay);
        ClearButton.ToolTip = string.IsNullOrWhiteSpace(ClearToolTip)
            ? Loc.Instance["hotkey_clear"]
            : ClearToolTip;
    }

    private void OnBindClick(object sender, RoutedEventArgs e)
    {
        RecordRequested?.Invoke(this, EventArgs.Empty);
        if (RecordCommand?.CanExecute(null) == true)
        {
            RecordCommand.Execute(null);
        }
    }

    private void OnClearClick(object sender, RoutedEventArgs e)
    {
        ClearRequested?.Invoke(this, EventArgs.Empty);
        if (ClearCommand?.CanExecute(null) == true)
        {
            ClearCommand.Execute(null);
        }
    }
}
