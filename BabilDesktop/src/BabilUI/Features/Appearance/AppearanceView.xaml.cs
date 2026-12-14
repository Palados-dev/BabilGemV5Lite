using System.Windows.Controls;
using BabilUI.Controls;

namespace BabilUI.Features.Appearance;

public partial class AppearanceView : UserControl
{
    public AppearanceView()
    {
        InitializeComponent();
    }

    private void OnTokenPreviewColorChanged(object? sender, string hex)
    {
        if (DataContext is AppearanceViewModel vm && sender is ColorSwatchPickerButton { Tag: string tokenKey })
        {
            vm.PreviewTokenColor(tokenKey, hex);
        }
    }

    private void OnTokenColorCommitted(object? sender, string hex)
    {
        if (DataContext is AppearanceViewModel vm && sender is ColorSwatchPickerButton { Tag: string tokenKey })
        {
            vm.CommitTokenColor(tokenKey, hex);
        }
    }

    private void OnTokenColorCancelled(object? sender, string hex)
    {
        if (DataContext is AppearanceViewModel vm)
        {
            vm.CancelTokenPreview();
        }
    }
}
