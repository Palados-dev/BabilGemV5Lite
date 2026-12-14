using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace BabilUI.Controls;

/// <summary>
/// Redirects mouse wheel events over sliders and closed combo boxes to the nearest parent ScrollViewer
/// unless AllowWheelAdjust is explicitly enabled.
/// </summary>
public static class MouseWheelGuard
{
    public static bool AllowWheelAdjust { get; set; }

    public static readonly DependencyProperty EnableScrollRedirectProperty =
        DependencyProperty.RegisterAttached(
            "EnableScrollRedirect",
            typeof(bool),
            typeof(MouseWheelGuard),
            new PropertyMetadata(false, OnEnableScrollRedirectChanged));

    public static bool GetEnableScrollRedirect(DependencyObject obj) =>
        (bool)obj.GetValue(EnableScrollRedirectProperty);

    public static void SetEnableScrollRedirect(DependencyObject obj, bool value) =>
        obj.SetValue(EnableScrollRedirectProperty, value);

    private static void OnEnableScrollRedirectChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is not UIElement elem)
        {
            return;
        }

        if ((bool)e.NewValue)
        {
            elem.PreviewMouseWheel += OnPreviewMouseWheel;
        }
        else
        {
            elem.PreviewMouseWheel -= OnPreviewMouseWheel;
        }
    }

    private static void OnPreviewMouseWheel(object sender, MouseWheelEventArgs e)
    {
        if (AllowWheelAdjust || e.Handled || sender is not DependencyObject dep)
        {
            return;
        }

        if (sender is ComboBox { IsDropDownOpen: true })
        {
            return;
        }

        ScrollViewer? parentScroll = FindParentScrollViewer(dep);
        if (parentScroll is null)
        {
            return;
        }

        e.Handled = true;
        var forwarded = new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta)
        {
            RoutedEvent = UIElement.MouseWheelEvent,
            Source = sender
        };
        parentScroll.RaiseEvent(forwarded);
    }

    private static ScrollViewer? FindParentScrollViewer(DependencyObject child)
    {
        DependencyObject? cur = VisualTreeHelper.GetParent(child);
        while (cur is not null)
        {
            if (cur is ScrollViewer sv)
            {
                return sv;
            }

            cur = VisualTreeHelper.GetParent(cur);
        }

        return null;
    }
}
