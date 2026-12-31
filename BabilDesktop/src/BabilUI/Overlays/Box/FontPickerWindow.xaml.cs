using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using BabilDesktop.Shared.Ipc;
using BabilUI.Controls;

namespace BabilUI.Overlays.Box;

/// <summary>
/// Owned DWM-glass font picker flyout preserving WDA (0x11) across all open windows.
/// </summary>
public partial class FontPickerWindow : Window
{
    private static readonly Lazy<IReadOnlyList<string>> InstalledSystemFontsCache =
        new(LoadSystemFonts, LazyThreadSafetyMode.ExecutionAndPublication);

    private IReadOnlyList<FontOptionItem> _allFonts;
    private IReadOnlyList<string> _favoriteFonts = [];
    private IReadOnlyList<InstalledGoogleFontDto> _googleFonts = [];
    private string? _targetLang = "tr";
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
        _allFonts = FontSearchRanker.BuildCatalog(InstalledSystemFontsCache.Value, _favoriteFonts, _targetLang, includeDefault: false);
        IsVisibleChanged += OnVisibleChanged;
    }

    private static IReadOnlyList<string> LoadSystemFonts() =>
        Fonts.SystemFontFamilies
            .Select(f => f.Source)
            .Where(s => !string.IsNullOrWhiteSpace(s))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(n => n, StringComparer.OrdinalIgnoreCase)
            .ToList();

    /// <summary>
    /// Updates favorite fonts, portable Google Fonts, and target language metadata so groups stay in sync.
    /// </summary>
    public void UpdateFontMetadata(
        IEnumerable<string>? favoriteFonts,
        string? targetLang,
        IEnumerable<InstalledGoogleFontDto>? googleFonts = null)
    {
        _favoriteFonts = favoriteFonts is null ? [] : favoriteFonts.Where(s => !string.IsNullOrWhiteSpace(s)).ToList();
        _targetLang = targetLang;
        if (googleFonts is not null)
        {
            _googleFonts = googleFonts.ToList();
        }

        _allFonts = FontSearchRanker.BuildCatalog(
            InstalledSystemFontsCache.Value,
            _favoriteFonts,
            _targetLang,
            includeDefault: false,
            googleFonts: _googleFonts);
        if (IsVisible)
        {
            ApplyFilter();
        }
    }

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
        string normalized = BoxOverlayState.NormalizeOptionalHex(activeHex);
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

            string tagHex = BoxOverlayState.NormalizeOptionalHex(btn.Tag as string);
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
        FontsListBox.ItemsSource = FontSearchRanker.Rank(_allFonts, query);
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

        string hex = BoxOverlayState.NormalizeOptionalHex(btn.Tag as string);
        SyncSwatchPanel(TextColorSwatchesPanel, hex);
        TextColorChanged?.Invoke(hex);
    }

    private void OnStrokeColorSwatchClick(object sender, RoutedEventArgs e)
    {
        if (_syncing || sender is not Button btn)
        {
            return;
        }

        string hex = BoxOverlayState.NormalizeOptionalHex(btn.Tag as string);
        SyncSwatchPanel(StrokeColorSwatchesPanel, hex);
        StrokeColorChanged?.Invoke(hex);
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Hide();
}
