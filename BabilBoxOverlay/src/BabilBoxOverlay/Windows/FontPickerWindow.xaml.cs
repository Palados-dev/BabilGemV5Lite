using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using BabilBoxOverlay.Models;

namespace BabilBoxOverlay.Windows;

/// <summary>
/// Owned DWM-glass font picker flyout replacing native ComboBox PART_Popup so WDA (0x11)
/// remains intact across every open window.
/// </summary>
public partial class FontPickerWindow : Window
{
    private static readonly string[] RecommendedFonts =
    [
        "Noto Serif",
        "Segoe UI",
        "Noto Sans",
        "DejaVu Sans Condensed",
        "Arial",
        "Roboto",
        "Open Sans",
        "Tahoma",
        "Trebuchet MS"
    ];

    private static readonly Lazy<IReadOnlyList<string>> InstalledFontsCache =
        new(BuildFontCatalog, LazyThreadSafetyMode.ExecutionAndPublication);

    private readonly IReadOnlyList<string> _allFonts;
    private readonly PopupSearchFocusHelper _searchFocusHelper;
    private bool _syncing;

    public DwmWindowHelper DwmHelper { get; }
    internal PopupSearchFocusHelper SearchFocusHelper => _searchFocusHelper;

    public event Action<string>? FontSelected;
    public event Action<bool>? BoldChanged;
    public event Action<bool>? StrokeChanged;
    public event Action<TextAlignmentMode>? AlignmentChanged;
    public event Action<string>? TextColorChanged;
    public event Action<string>? StrokeColorChanged;

    public FontPickerWindow(Action<string, string>? onError = null)
    {
        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: false, onError: onError);
        _searchFocusHelper = new PopupSearchFocusHelper(this, DwmHelper, SearchBorder, SearchBox);
        _allFonts = InstalledFontsCache.Value;
        IsVisibleChanged += OnVisibleChanged;
    }

    private static IReadOnlyList<string> BuildFontCatalog()
    {
        var installed = Fonts.SystemFontFamilies
            .Select(f => f.Source)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(n => n, StringComparer.OrdinalIgnoreCase)
            .ToList();

        var ordered = new List<string>(installed.Count + RecommendedFonts.Length);
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (string rec in RecommendedFonts)
        {
            if (seen.Add(rec))
            {
                ordered.Add(rec);
            }
        }

        foreach (string sys in installed)
        {
            if (seen.Add(sys))
            {
                ordered.Add(sys);
            }
        }

        return ordered;
    }

    public void SyncSelection(string activeFont, bool bold) =>
        SyncSelection(activeFont, bold, stroke: true, align: TextAlignmentMode.Center, textColorHex: string.Empty, strokeColorHex: string.Empty);

    public void SyncSelection(string activeFont, bool bold, bool stroke, TextAlignmentMode align) =>
        SyncSelection(activeFont, bold, stroke, align, textColorHex: string.Empty, strokeColorHex: string.Empty);

    public void SyncSelection(
        string activeFont,
        bool bold,
        bool stroke,
        TextAlignmentMode align,
        string? textColorHex,
        string? strokeColorHex)
    {
        _syncing = true;
        try
        {
            BoldToggle.IsChecked = bold;
            StrokeToggle.IsChecked = stroke;
            AlignToggle.IsChecked = align == TextAlignmentMode.Left;
            AlignToggle.Content = align == TextAlignmentMode.Left ? "⫷" : "≡";
            SyncSwatchPanel(TextColorSwatchesPanel, textColorHex);
            SyncSwatchPanel(StrokeColorSwatchesPanel, strokeColorHex);
            if (IsVisible)
            {
                ApplyFilter();
            }
        }
        finally
        {
            _syncing = false;
        }
    }

    public void ApplyLanguage(string? language)
    {
        bool isTr = !string.Equals(language, "en", StringComparison.OrdinalIgnoreCase);
        HeaderTitleText.Text = isTr ? "Yazı Tipi" : "Font Family";
        TextColorLabel.Text = isTr ? "Yazı:" : "Text:";
        StrokeColorLabel.Text = isTr ? "Anahat:" : "Outline:";
        TextColorAutoButton.Content = isTr ? "Oto" : "Auto";
        StrokeColorAutoButton.Content = isTr ? "Oto" : "Auto";
        SearchPlaceholder.Text = isTr ? "Yazı tiplerinde ara..." : "Filter fonts...";
    }

    private void SyncSwatchPanel(Panel panel, string? activeHex)
    {
        string normalized = OverlayState.NormalizeOptionalHex(activeHex);
        Brush cardBrush = TryFindResource("ThemeCardBrush") as Brush ?? Brushes.Transparent;
        Brush borderLightBrush = TryFindResource("ThemeBorderLightBrush") as Brush ?? Brushes.Gray;
        Brush borderBrush = TryFindResource("ThemeBorderBrush") as Brush ?? Brushes.Gray;
        Brush accentDimBrush = TryFindResource("ThemeAccentDimBrush") as Brush ?? Brushes.Transparent;
        Brush accentBrush = TryFindResource("ThemeAccentBrush") as Brush ?? Brushes.DeepSkyBlue;

        foreach (object child in panel.Children)
        {
            if (child is not Button btn)
            {
                continue;
            }

            string tagHex = OverlayState.NormalizeOptionalHex(btn.Tag as string);
            bool selected = string.Equals(tagHex, normalized, StringComparison.Ordinal);
            bool isAuto = string.IsNullOrEmpty(tagHex);
            btn.Background = selected ? accentDimBrush : cardBrush;
            btn.BorderBrush = selected ? accentBrush : (isAuto ? borderBrush : borderLightBrush);
            btn.BorderThickness = selected ? new Thickness(1.8) : new Thickness(1.0);
        }
    }

    private void OnVisibleChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (IsVisible)
        {
            ApplyFilter();
        }
    }

    private void ApplyFilter()
    {
        string query = SearchBox.Text?.Trim() ?? string.Empty;
        SearchPlaceholder.Visibility = string.IsNullOrEmpty(SearchBox.Text) ? Visibility.Visible : Visibility.Collapsed;

        IEnumerable<string> filtered = string.IsNullOrEmpty(query)
            ? _allFonts
            : _allFonts.Where(f => f.Contains(query, StringComparison.OrdinalIgnoreCase));

        FontsListBox.ItemsSource = filtered.ToList();
    }

    private void OnSearchTextChanged(object sender, TextChangedEventArgs e)
    {
        if (IsVisible)
        {
            ApplyFilter();
        }
    }

    private void OnFontItemClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: string family })
        {
            FontSelected?.Invoke(family);
            Hide();
        }
    }

    private void OnBoldToggleClick(object sender, RoutedEventArgs e)
    {
        if (_syncing)
        {
            return;
        }

        BoldChanged?.Invoke(BoldToggle.IsChecked == true);
    }

    private void OnStrokeToggleClick(object sender, RoutedEventArgs e)
    {
        if (_syncing)
        {
            return;
        }

        StrokeChanged?.Invoke(StrokeToggle.IsChecked == true);
    }

    private void OnAlignToggleClick(object sender, RoutedEventArgs e)
    {
        if (_syncing)
        {
            return;
        }

        TextAlignmentMode next = AlignToggle.IsChecked == true
            ? TextAlignmentMode.Left
            : TextAlignmentMode.Center;
        AlignToggle.Content = next == TextAlignmentMode.Left ? "⫷" : "≡";
        AlignmentChanged?.Invoke(next);
    }

    private void OnTextColorSwatchClick(object sender, RoutedEventArgs e)
    {
        if (_syncing || sender is not Button btn)
        {
            return;
        }

        string hex = OverlayState.NormalizeOptionalHex(btn.Tag as string);
        SyncSwatchPanel(TextColorSwatchesPanel, hex);
        TextColorChanged?.Invoke(hex);
    }

    private void OnStrokeColorSwatchClick(object sender, RoutedEventArgs e)
    {
        if (_syncing || sender is not Button btn)
        {
            return;
        }

        string hex = OverlayState.NormalizeOptionalHex(btn.Tag as string);
        SyncSwatchPanel(StrokeColorSwatchesPanel, hex);
        StrokeColorChanged?.Invoke(hex);
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Hide();
}
