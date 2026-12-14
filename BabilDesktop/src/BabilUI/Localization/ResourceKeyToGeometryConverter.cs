using System.Globalization;
using System.Windows;
using System.Windows.Data;
using System.Windows.Media;

namespace BabilUI.Localization;

/// <summary>
/// Resolves a string resource key (e.g., "IconDashboard") into a WPF Geometry resource.
/// </summary>
public sealed class ResourceKeyToGeometryConverter : IValueConverter
{
    public object? Convert(object? value, Type targetType, object? parameter, CultureInfo culture)
    {
        if (value is string key && !string.IsNullOrWhiteSpace(key))
        {
            object? found = Application.Current?.TryFindResource(key);
            if (found is Geometry geo)
            {
                return geo;
            }
        }

        return Geometry.Empty;
    }

    public object ConvertBack(object? value, Type targetType, object? parameter, CultureInfo culture) =>
        Binding.DoNothing;
}
