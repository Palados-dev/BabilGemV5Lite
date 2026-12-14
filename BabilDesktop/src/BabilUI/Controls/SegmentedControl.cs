using System.Windows;
using System.Windows.Controls;

namespace BabilUI.Controls;

/// <summary>
/// Horizontal segmented pill selector styled via Controls.xaml.
/// </summary>
public class SegmentedControl : ListBox
{
    static SegmentedControl()
    {
        DefaultStyleKeyProperty.OverrideMetadata(
            typeof(SegmentedControl),
            new FrameworkPropertyMetadata(typeof(SegmentedControl)));
    }
}
