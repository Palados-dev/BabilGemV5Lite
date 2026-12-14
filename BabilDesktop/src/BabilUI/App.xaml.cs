using System.Windows;
using BabilDesktop.Shared.Theme;
using BabilUI.Services;

namespace BabilUI;

public partial class App : Application
{
    public void InitializeDefaultResources(ThemePalette? palette = null, bool preloadFromDisk = false)
    {
        if (palette is not null)
        {
            ThemeService.Instance.ApplyPalette(palette, Resources);
            return;
        }

        if (preloadFromDisk)
        {
            StartupConfigPreloader.ApplyPreloadedDefaults(Resources);
            return;
        }

        ThemeService.Instance.ApplyTheme("dark", "default_dark", targetResources: Resources);
    }
}
