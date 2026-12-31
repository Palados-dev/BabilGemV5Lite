using System.Windows.Media;
using BabilUI.Services;

namespace BabilUI.Controls;

/// <summary>
/// Ordering and color category for font selector entries.
/// </summary>
public enum FontOptionCategory
{
    Favorite,
    GoogleAuto,
    GoogleManual,
    Recommended,
    Standard
}

/// <summary>
/// Represents a single font entry with its display category, divider state, and cached preview FontFamily.
/// </summary>
public sealed class FontOptionItem
{
    public FontOptionItem(
        string name,
        FontOptionCategory category,
        bool hasGroupDividerAbove = false,
        FontFamily? previewFontFamily = null)
    {
        Name = name;
        Category = category;
        HasGroupDividerAbove = hasGroupDividerAbove;
        PreviewFontFamily = previewFontFamily ?? ResolvePreviewFontFamily(name);
    }

    public string Name { get; }
    public FontOptionCategory Category { get; }
    public bool HasGroupDividerAbove { get; }
    public FontFamily PreviewFontFamily { get; }

    public bool IsFavorite => Category == FontOptionCategory.Favorite;
    public bool IsRecommended => Category == FontOptionCategory.Recommended;
    public bool IsGoogleFont => Category is FontOptionCategory.GoogleAuto or FontOptionCategory.GoogleManual;
    public bool IsAutoDetected => Category == FontOptionCategory.GoogleAuto;

    public string Tone => Category switch
    {
        FontOptionCategory.Favorite => "yellow",
        FontOptionCategory.GoogleAuto or FontOptionCategory.GoogleManual => "cyan",
        FontOptionCategory.Recommended => "green",
        _ => string.Empty
    };

    /// <summary>
    /// Returns a copy with HasGroupDividerAbove cleared for flat ranked search results.
    /// </summary>
    public FontOptionItem WithoutDivider() =>
        HasGroupDividerAbove ? new FontOptionItem(Name, Category, hasGroupDividerAbove: false, PreviewFontFamily) : this;

    public static FontFamily ResolvePreviewFontFamily(string? name) =>
        PortableFontLoader.ResolveFontFamily(name);

    public override string ToString() => Name;
}
