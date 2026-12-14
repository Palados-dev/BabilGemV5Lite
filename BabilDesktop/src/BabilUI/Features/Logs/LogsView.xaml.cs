using System.Windows;
using System.Windows.Controls;

namespace BabilUI.Features.Logs;

/// <summary>
/// Interaction logic for the 3-column virtualized Logs & History workspace.
/// </summary>
public partial class LogsView : UserControl
{
    public LogsView()
    {
        InitializeComponent();
    }

    private void OnCopyLogRowClick(object sender, RoutedEventArgs e)
    {
        if (DataContext is LogsViewModel vm && sender is FrameworkElement { Tag: LogDisplayRow row })
        {
            vm.CopyRowText(row);
        }
    }
}
