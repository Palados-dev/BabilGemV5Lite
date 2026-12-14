using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using BabilDesktop.Shared.Interop;
using BabilUI.Services;

namespace BabilUI.Dialogs;

/// <summary>
/// Attaches frameless WindowChrome styling and Escape-key dismissal to modal dialogs.
/// </summary>
public static class DialogWindowHelper
{
    public static void ConfigureModal(Window dialog)
    {
        ArgumentNullException.ThrowIfNull(dialog);
        WindowChromeHelper.AttachFramelessWindow(dialog, !ThemeService.Instance.CurrentPalette.IsLight);
        dialog.PreviewKeyDown += (_, e) =>
        {
            if (e.Key != Key.Escape || e.Handled)
            {
                return;
            }

            // Let an open ComboBox popup consume Escape before closing the modal dialog.
            if (Keyboard.FocusedElement is DependencyObject focused && HasOpenComboBoxAncestor(focused))
            {
                return;
            }

            e.Handled = true;
            dialog.DialogResult = false;
            dialog.Close();
        };
    }

    private static bool HasOpenComboBoxAncestor(DependencyObject current)
    {
        DependencyObject? node = current;
        while (node is not null)
        {
            if (node is ComboBox { IsDropDownOpen: true })
            {
                return true;
            }

            node = VisualTreeHelper.GetParent(node);
        }

        return false;
    }
}
