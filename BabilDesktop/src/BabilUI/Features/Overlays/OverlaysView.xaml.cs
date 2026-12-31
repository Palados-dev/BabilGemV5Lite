using System.Windows;
using System.Windows.Controls;
using BabilUI.Dialogs;

namespace BabilUI.Features.Overlays;

public partial class OverlaysView : UserControl
{
    public OverlaysView()
    {
        InitializeComponent();
    }

    private void OnOpenInpaintGoogleFontsClick(object sender, RoutedEventArgs e) => OpenGoogleFontsDialog("inpaint");

    private void OnOpenBoxGoogleFontsClick(object sender, RoutedEventArgs e) => OpenGoogleFontsDialog("box");

    private async void OnInpaintAutoFontClick(object sender, RoutedEventArgs e) => await HandleAutoFontClickAsync("inpaint");

    private async void OnBoxAutoFontClick(object sender, RoutedEventArgs e) => await HandleAutoFontClickAsync("box");

    private async Task HandleAutoFontClickAsync(string target)
    {
        if (DataContext is not OverlaysViewModel vm || vm.BackendHost is null || !vm.BackendHost.IsRunning)
        {
            return;
        }

        bool isSameArmed = vm.Store.IsAutoFontArmed &&
                           string.Equals(vm.Store.AutoFontArmedTarget, target, StringComparison.OrdinalIgnoreCase);
        if (isSameArmed)
        {
            await vm.CancelAutoFontAsync().ConfigureAwait(true);
            return;
        }

        bool modelReady = await vm.CheckClassifierModelReadyAsync().ConfigureAwait(true);
        if (!modelReady)
        {
            var dlg = new FontModelDownloadDialog(vm.Store, vm.BackendHost)
            {
                Owner = Window.GetWindow(this)
            };
            if (dlg.ShowDialog() != true)
            {
                return;
            }
        }

        await vm.ArmAutoFontAsync(target).ConfigureAwait(true);
    }

    private void OpenGoogleFontsDialog(string target)
    {
        if (DataContext is not OverlaysViewModel vm)
        {
            return;
        }

        var dlg = new GoogleFontsDialog(vm.Store, vm.BackendHost, family => vm.ApplyGoogleFontSelection(family, target))
        {
            Owner = Window.GetWindow(this)
        };
        dlg.ShowDialog();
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
