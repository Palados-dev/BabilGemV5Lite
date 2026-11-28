using System.Windows;
using BabilBoxOverlay.Models;

namespace BabilBoxOverlay;

public partial class App : Application
{
    public void InitializeDefaultResources(ThemePalette? palette = null)
    {
        ThemePalette resolved = palette ?? ThemePalette.CreateOledDarkDefault();
        resolved.ApplyToResources(Resources);
    }
}
