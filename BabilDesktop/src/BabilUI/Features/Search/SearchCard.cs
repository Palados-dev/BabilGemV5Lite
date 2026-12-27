using System.Windows;

namespace BabilUI.Features.Search;

/// <summary>
/// Attached property used to tag searchable setting card elements in workspace XAML views.
/// </summary>
public static class SearchCard
{
    public static readonly DependencyProperty IdProperty = DependencyProperty.RegisterAttached(
        "Id",
        typeof(string),
        typeof(SearchCard),
        new PropertyMetadata(string.Empty));

    public static string GetId(DependencyObject element) =>
        (string)(element.GetValue(IdProperty) ?? string.Empty);

    public static void SetId(DependencyObject element, string value) =>
        element.SetValue(IdProperty, value ?? string.Empty);
}
