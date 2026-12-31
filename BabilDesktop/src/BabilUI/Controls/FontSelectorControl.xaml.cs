using System.Collections.Specialized;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace BabilUI.Controls;

/// <summary>
/// Searchable font selector rendering each font in its own typeface with categorized colors and ranked filtering.
/// </summary>
public partial class FontSelectorControl : UserControl
{
    public static readonly DependencyProperty ItemsSourceProperty =
        DependencyProperty.Register(
            nameof(ItemsSource),
            typeof(IEnumerable<FontOptionItem>),
            typeof(FontSelectorControl),
            new PropertyMetadata(null, OnItemsSourceChanged));

    public static readonly DependencyProperty SelectedFontProperty =
        DependencyProperty.Register(
            nameof(SelectedFont),
            typeof(string),
            typeof(FontSelectorControl),
            new FrameworkPropertyMetadata("Default", FrameworkPropertyMetadataOptions.BindsTwoWayByDefault, OnSelectedFontChanged));

    public static readonly DependencyProperty MaxDropDownHeightProperty =
        DependencyProperty.Register(
            nameof(MaxDropDownHeight),
            typeof(double),
            typeof(FontSelectorControl),
            new PropertyMetadata(340.0));

    private IReadOnlyList<FontOptionItem> _allItems = [];
    private IReadOnlyList<FontOptionItem> _filteredItems = [];
    private INotifyCollectionChanged? _subscribedCollection;
    private Window? _hostWindow;
    private bool _isUpdatingText;
    private bool _isSearchActive;
    private long _lastPopupClosedTick;

    public FontSelectorControl()
    {
        InitializeComponent();
        Loaded += OnControlLoaded;
        Unloaded += OnControlUnloaded;
        SyncTextBoxFromSelectedFont();
    }

    public IEnumerable<FontOptionItem>? ItemsSource
    {
        get => (IEnumerable<FontOptionItem>?)GetValue(ItemsSourceProperty);
        set => SetValue(ItemsSourceProperty, value);
    }

    public string SelectedFont
    {
        get => (string)GetValue(SelectedFontProperty);
        set => SetValue(SelectedFontProperty, value);
    }

    public double MaxDropDownHeight
    {
        get => (double)GetValue(MaxDropDownHeightProperty);
        set => SetValue(MaxDropDownHeightProperty, value);
    }

    public IReadOnlyList<FontOptionItem> FilteredItems => _filteredItems;

    /// <summary>
    /// Filters and ranks the dropdown items without committing SelectedFont until confirmed.
    /// </summary>
    public void ApplySearchQuery(string? query)
    {
        _isSearchActive = !string.IsNullOrEmpty(query);
        SetSearchTextSilently(query ?? string.Empty);
        UpdateFilteredList(query, scrollToTop: true, highlightFirst: !string.IsNullOrWhiteSpace(query));
    }

    /// <summary>
    /// Commits the highlighted item (or the top ranked result) to SelectedFont and closes the popup.
    /// </summary>
    public void CommitHighlightedOrTop()
    {
        FontOptionItem? candidate = FontsListBox.SelectedItem as FontOptionItem;
        if (candidate is null && _filteredItems.Count > 0)
        {
            candidate = _filteredItems[0];
        }

        if (candidate is not null)
        {
            CommitSelection(candidate.Name);
            return;
        }

        string typed = SearchTextBox.Text?.Trim() ?? string.Empty;
        FontOptionItem? exact = FindExactItem(typed);
        if (exact is not null)
        {
            CommitSelection(exact.Name);
            return;
        }

        _isSearchActive = false;
        SyncTextBoxFromSelectedFont();
        ClosePopup();
    }

    private static void OnItemsSourceChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is FontSelectorControl ctrl)
        {
            ctrl.RebindItemsSource(e.NewValue as IEnumerable<FontOptionItem>);
        }
    }

    private static void OnSelectedFontChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is FontSelectorControl ctrl && !ctrl._isSearchActive)
        {
            ctrl.SyncTextBoxFromSelectedFont();
        }
    }

    private void RebindItemsSource(IEnumerable<FontOptionItem>? source)
    {
        if (_subscribedCollection is not null)
        {
            _subscribedCollection.CollectionChanged -= OnSourceCollectionChanged;
            _subscribedCollection = null;
        }

        if (source is INotifyCollectionChanged notify)
        {
            _subscribedCollection = notify;
            _subscribedCollection.CollectionChanged += OnSourceCollectionChanged;
        }

        RefreshCatalogSnapshot(source);
    }

    private void OnSourceCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e)
    {
        RefreshCatalogSnapshot(ItemsSource);
    }

    private void RefreshCatalogSnapshot(IEnumerable<FontOptionItem>? source)
    {
        _allItems = source is null ? [] : source.ToList();
        string? query = _isSearchActive ? SearchTextBox.Text : null;
        UpdateFilteredList(query, scrollToTop: false, highlightFirst: false);
    }

    private void UpdateFilteredList(string? query, bool scrollToTop, bool highlightFirst)
    {
        _filteredItems = FontSearchRanker.Rank(_allItems, query);
        FontsListBox.ItemsSource = _filteredItems;
        EmptyPlaceholder.Visibility = _filteredItems.Count == 0 ? Visibility.Visible : Visibility.Collapsed;

        if (_filteredItems.Count == 0)
        {
            FontsListBox.SelectedIndex = -1;
            return;
        }

        if (highlightFirst)
        {
            FontsListBox.SelectedIndex = 0;
        }
        else if (!_isSearchActive)
        {
            int selectedIdx = FindIndexByName(_filteredItems, SelectedFont);
            FontsListBox.SelectedIndex = selectedIdx;
        }

        if (scrollToTop)
        {
            ScrollItemIntoViewSafe(_filteredItems[0]);
        }
    }

    private void OpenPopupWithFullCatalog()
    {
        _isSearchActive = false;
        UpdateFilteredList(query: null, scrollToTop: true, highlightFirst: false);
        DropDownPopup.IsOpen = true;
        DropDownButton.IsChecked = true;
    }

    private void ClosePopup()
    {
        DropDownPopup.IsOpen = false;
        DropDownButton.IsChecked = false;
    }

    private void CommitSelection(string fontName)
    {
        _isSearchActive = false;
        SelectedFont = fontName;
        SetSearchTextSilently(fontName);
        ClosePopup();
    }

    private void SyncTextBoxFromSelectedFont()
    {
        SetSearchTextSilently(SelectedFont ?? string.Empty);
    }

    private void SetSearchTextSilently(string text)
    {
        if (string.Equals(SearchTextBox.Text, text, StringComparison.Ordinal))
        {
            return;
        }

        _isUpdatingText = true;
        try
        {
            SearchTextBox.Text = text;
        }
        finally
        {
            _isUpdatingText = false;
        }
    }

    private FontOptionItem? FindExactItem(string name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return null;
        }

        foreach (FontOptionItem item in _allItems)
        {
            if (string.Equals(item.Name, name, StringComparison.OrdinalIgnoreCase))
            {
                return item;
            }
        }

        return null;
    }

    private static int FindIndexByName(IReadOnlyList<FontOptionItem> items, string? name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return -1;
        }

        for (int i = 0; i < items.Count; i++)
        {
            if (string.Equals(items[i].Name, name.Trim(), StringComparison.OrdinalIgnoreCase))
            {
                return i;
            }
        }

        return -1;
    }

    private void ScrollItemIntoViewSafe(FontOptionItem item)
    {
        FontsListBox.ScrollIntoView(item);
        Dispatcher.BeginInvoke(() =>
        {
            if (FontsListBox.Items.Count > 0 && ReferenceEquals(FontsListBox.Items[0], item))
            {
                FontsListBox.ScrollIntoView(item);
            }
        }, System.Windows.Threading.DispatcherPriority.Loaded);
    }

    private void OnSearchTextBoxPreviewMouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (!SearchTextBox.IsKeyboardFocusWithin)
        {
            e.Handled = true;
            SearchTextBox.Focus();
            SearchTextBox.SelectAll();
            OpenPopupWithFullCatalog();
        }
    }

    private void OnDropDownButtonClick(object sender, RoutedEventArgs e)
    {
        long elapsedSinceClose = Environment.TickCount64 - _lastPopupClosedTick;
        if (DropDownPopup.IsOpen || elapsedSinceClose < 180)
        {
            ClosePopup();
            return;
        }

        OpenPopupWithFullCatalog();
        SearchTextBox.Focus();
        SearchTextBox.SelectAll();
    }

    private void OnSearchTextBoxTextChanged(object sender, TextChangedEventArgs e)
    {
        if (_isUpdatingText)
        {
            return;
        }

        _isSearchActive = true;
        if (!DropDownPopup.IsOpen)
        {
            DropDownPopup.IsOpen = true;
            DropDownButton.IsChecked = true;
        }

        UpdateFilteredList(SearchTextBox.Text, scrollToTop: true, highlightFirst: true);
    }

    private void OnSearchTextBoxPreviewKeyDown(object sender, KeyEventArgs e)
    {
        switch (e.Key)
        {
            case Key.Down:
                if (!DropDownPopup.IsOpen)
                {
                    OpenPopupWithFullCatalog();
                }
                else if (_filteredItems.Count > 0)
                {
                    int next = Math.Min(_filteredItems.Count - 1, FontsListBox.SelectedIndex + 1);
                    FontsListBox.SelectedIndex = next;
                    FontsListBox.ScrollIntoView(_filteredItems[next]);
                }

                e.Handled = true;
                break;

            case Key.Up:
                if (DropDownPopup.IsOpen && _filteredItems.Count > 0)
                {
                    int prev = Math.Max(0, FontsListBox.SelectedIndex - 1);
                    FontsListBox.SelectedIndex = prev;
                    FontsListBox.ScrollIntoView(_filteredItems[prev]);
                }

                e.Handled = true;
                break;

            case Key.Enter:
                CommitHighlightedOrTop();
                e.Handled = true;
                break;

            case Key.Escape:
                if (DropDownPopup.IsOpen || _isSearchActive)
                {
                    _isSearchActive = false;
                    ClosePopup();
                    SyncTextBoxFromSelectedFont();
                    e.Handled = true;
                }

                break;
        }
    }

    private void OnFontsListBoxPreviewMouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        DependencyObject? cur = e.OriginalSource as DependencyObject;
        while (cur is not null && cur is not ListBoxItem)
        {
            cur = VisualTreeHelper.GetParent(cur);
        }

        if (cur is ListBoxItem { DataContext: FontOptionItem item })
        {
            e.Handled = true;
            CommitSelection(item.Name);
        }
    }

    private void OnDropDownPopupClosed(object? sender, EventArgs e)
    {
        _lastPopupClosedTick = Environment.TickCount64;
        DropDownButton.IsChecked = false;

        if (_isSearchActive)
        {
            FontOptionItem? exact = FindExactItem(SearchTextBox.Text?.Trim() ?? string.Empty);
            _isSearchActive = false;
            if (exact is not null)
            {
                SelectedFont = exact.Name;
            }

            SyncTextBoxFromSelectedFont();
        }
    }

    private void OnControlLoaded(object sender, RoutedEventArgs e)
    {
        Window? win = Window.GetWindow(this);
        if (ReferenceEquals(win, _hostWindow))
        {
            return;
        }

        UnhookHostWindow();
        _hostWindow = win;
        if (_hostWindow is not null)
        {
            _hostWindow.LocationChanged += OnHostWindowDismissTrigger;
            _hostWindow.Deactivated += OnHostWindowDismissTrigger;
        }
    }

    private void OnControlUnloaded(object sender, RoutedEventArgs e)
    {
        UnhookHostWindow();
        ClosePopup();
    }

    private void UnhookHostWindow()
    {
        if (_hostWindow is null)
        {
            return;
        }

        _hostWindow.LocationChanged -= OnHostWindowDismissTrigger;
        _hostWindow.Deactivated -= OnHostWindowDismissTrigger;
        _hostWindow = null;
    }

    private void OnHostWindowDismissTrigger(object? sender, EventArgs e)
    {
        if (DropDownPopup.IsOpen)
        {
            ClosePopup();
        }
    }
}
