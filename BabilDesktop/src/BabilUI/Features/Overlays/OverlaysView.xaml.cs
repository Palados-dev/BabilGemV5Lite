using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace BabilUI.Features.Overlays;

public partial class OverlaysView : UserControl
{
    public OverlaysView()
    {
        InitializeComponent();
    }

    private void OnFontComboPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter && sender is ComboBox combo)
        {
            combo.GetBindingExpression(ComboBox.TextProperty)?.UpdateSource();
        }
    }

    private void OnFontComboSelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (sender is ComboBox combo && e.AddedItems.Count > 0 && e.AddedItems[0] is string selectedFont)
        {
            combo.Text = selectedFont;
            combo.GetBindingExpression(ComboBox.TextProperty)?.UpdateSource();
        }
    }

    private void OnTransTextColorPreviewChanged(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewTypographyColor("text", hex);
        }
    }

    private void OnTransTextColorCancelled(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewTypographyColor("text", hex);
        }
    }

    private void OnTransStrokeColorPreviewChanged(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewTypographyColor("stroke", hex);
        }
    }

    private void OnTransStrokeColorCancelled(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewTypographyColor("stroke", hex);
        }
    }

    private void OnBoxTextColorPreviewChanged(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewBoxOverlayColor("text", hex);
        }
    }

    private void OnBoxTextColorCancelled(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewBoxOverlayColor("text", hex);
        }
    }

    private void OnBoxStrokeColorPreviewChanged(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewBoxOverlayColor("stroke", hex);
        }
    }

    private void OnBoxStrokeColorCancelled(object? sender, string hex)
    {
        if (DataContext is OverlaysViewModel vm)
        {
            vm.PreviewBoxOverlayColor("stroke", hex);
        }
    }
}
