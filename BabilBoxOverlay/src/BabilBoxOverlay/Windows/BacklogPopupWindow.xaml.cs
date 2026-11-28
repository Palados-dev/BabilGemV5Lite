using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using BabilBoxOverlay.Models;

namespace BabilBoxOverlay.Windows;

/// <summary>
/// Owned DWM-glass backlog popup window with WDA_EXCLUDEFROMCAPTURE, search, copy, and re-display.
/// </summary>
public partial class BacklogPopupWindow : Window
{
    private readonly PopupSearchFocusHelper _searchFocusHelper;
    private readonly HashSet<int> _copiedEntryIds = new();
    private IReadOnlyList<BacklogEntry> _entries = Array.Empty<BacklogEntry>();

    internal Action<string> ClipboardSetter { get; set; } = static text => Clipboard.SetText(text);

    public DwmWindowHelper DwmHelper { get; }
    internal PopupSearchFocusHelper SearchFocusHelper => _searchFocusHelper;

    public event Action<int>? EntrySelected;
    public event Action? ClearRequested;

    public BacklogPopupWindow(Action<string, string>? onError = null)
    {
        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: false, onError: onError);
        _searchFocusHelper = new PopupSearchFocusHelper(this, DwmHelper, SearchBorder, SearchBox);
        IsVisibleChanged += OnVisibleChanged;
    }

    public void ApplyLanguage(string? language)
    {
        bool isTr = !string.Equals(language, "en", StringComparison.OrdinalIgnoreCase);
        HeaderTitleText.Text = isTr ? "Çeviri Geçmişi" : "Translation Backlog";
        ClearButton.Content = isTr ? "Temizle" : "Clear";
        SearchPlaceholder.Text = isTr ? "Çevirilerde ara..." : "Search translations...";
    }

    public void UpdateEntries(IReadOnlyList<BacklogEntry> entries)
    {
        _entries = entries ?? Array.Empty<BacklogEntry>();
        CountBadgeText.Text = $"({_entries.Count})";
        if (IsVisible)
        {
            ApplyFilter();
        }
    }

    private void OnVisibleChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (IsVisible)
        {
            ApplyFilter();
        }
        else
        {
            _copiedEntryIds.Clear();
            SyncRealizedCopyButtons();
        }
    }

    private void ApplyFilter()
    {
        string query = SearchBox.Text?.Trim() ?? string.Empty;
        SearchPlaceholder.Visibility = string.IsNullOrEmpty(SearchBox.Text) ? Visibility.Visible : Visibility.Collapsed;

        IEnumerable<BacklogEntry> ordered = _entries.Reverse();
        if (!string.IsNullOrEmpty(query))
        {
            ordered = ordered.Where(e =>
                e.Text.Contains(query, StringComparison.OrdinalIgnoreCase) ||
                e.Timestamp.Contains(query, StringComparison.OrdinalIgnoreCase) ||
                e.Id.ToString().Contains(query, StringComparison.OrdinalIgnoreCase));
        }

        List<BacklogEntry> list = ordered.ToList();
        EntriesListBox.ItemsSource = list;
        CountBadgeText.Text = $"({_entries.Count})";
    }

    private void OnSearchTextChanged(object sender, TextChangedEventArgs e)
    {
        if (IsVisible)
        {
            ApplyFilter();
        }
    }

    private void OnCopyEntryClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: BacklogEntry entry } btn)
        {
            try
            {
                ClipboardSetter(entry.Text);
                _copiedEntryIds.Add(entry.Id);
                SyncCopyButtonContent(btn);
            }
            catch
            {
                // Ignore transient Win32 clipboard contention.
            }
        }
    }

    private void OnCopyButtonLoaded(object sender, RoutedEventArgs e)
    {
        if (sender is Button btn)
        {
            SyncCopyButtonContent(btn);
        }
    }

    private void OnCopyButtonDataContextChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (sender is Button btn)
        {
            SyncCopyButtonContent(btn);
        }
    }

    private void SyncCopyButtonContent(Button btn)
    {
        bool isCopied = btn.DataContext is BacklogEntry entry && _copiedEntryIds.Contains(entry.Id);
        btn.Content = isCopied ? "Copied" : "Copy";
    }

    private void SyncRealizedCopyButtons()
    {
        for (int i = 0; i < EntriesListBox.Items.Count; i++)
        {
            if (EntriesListBox.ItemContainerGenerator.ContainerFromIndex(i) is DependencyObject container)
            {
                Button? btn = FindDescendantCopyButton(container);
                if (btn is not null)
                {
                    SyncCopyButtonContent(btn);
                }
            }
        }
    }

    private static Button? FindDescendantCopyButton(DependencyObject root)
    {
        int count = VisualTreeHelper.GetChildrenCount(root);
        for (int i = 0; i < count; i++)
        {
            DependencyObject child = VisualTreeHelper.GetChild(root, i);
            if (child is Button btn && btn.Name == "CopyEntryButton")
            {
                return btn;
            }

            Button? nested = FindDescendantCopyButton(child);
            if (nested is not null)
            {
                return nested;
            }
        }

        return null;
    }

    private void OnSelectEntryClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: BacklogEntry entry })
        {
            EntrySelected?.Invoke(entry.Id);
            Hide();
        }
    }

    private void OnEntryTextClick(object sender, MouseButtonEventArgs e)
    {
        if (sender is TextBlock { Tag: BacklogEntry entry })
        {
            EntrySelected?.Invoke(entry.Id);
            Hide();
        }
    }

    private void OnClearClick(object sender, RoutedEventArgs e)
    {
        _copiedEntryIds.Clear();
        ClearRequested?.Invoke();
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Hide();
}
