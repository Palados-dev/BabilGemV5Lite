using System.Windows;
using System.Windows.Controls.Primitives;

namespace BabilUI.Controls;

/// <summary>
/// Pill-shaped animated toggle switch styled via ControlTemplate in Controls.xaml.
/// </summary>
public class ModernToggleSwitch : ToggleButton
{
    static ModernToggleSwitch()
    {
        DefaultStyleKeyProperty.OverrideMetadata(
            typeof(ModernToggleSwitch),
            new FrameworkPropertyMetadata(typeof(ModernToggleSwitch)));
    }
}
