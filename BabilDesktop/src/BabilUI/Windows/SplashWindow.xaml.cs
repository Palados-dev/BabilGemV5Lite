using System.Windows;
using BabilDesktop.Shared.Interop;
using BabilUI.Services;

namespace BabilUI.Windows;

public partial class SplashWindow : Window
{
    public SplashWindow(AppStateStore store)
    {
        InitializeComponent();
        DataContext = store;
        WindowChromeHelper.AttachFramelessWindow(this, !ThemeService.Instance.CurrentPalette.IsLight);
        ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
        SourceInitialized += (_, _) => ThemeIconGenerator.ApplyToWindow(this, ThemeService.Instance.CurrentPalette);
    }
}
