using System.Text.Json;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using BabilDesktop.Shared.Ipc;
using BabilUI.Localization;
using BabilUI.Services;

namespace BabilUI.Dialogs;

/// <summary>
/// Frameless modal displaying searchable OCR scan history with copy and clear actions.
/// </summary>
public partial class OcrHistoryDialog : Window
{
    private static readonly Regex PrefixTagRegex = new(@"^(?:\[LunaHook[^\]]*\]\s*)+(?:\[[^\]]+\]\s*)*", RegexOptions.Compiled | RegexOptions.IgnoreCase);
    private static readonly Regex TrailingElapsedRegex = new(@"\s*\[\d+(?:\.\d+)?s\]$", RegexOptions.Compiled);

    private readonly BackendProcessHost? _host;
    private readonly AppStateStore? _store;
    private readonly string _channel;
    private readonly string _titleKey;
    private readonly string _subtitleKey;
    private readonly string _searchPlaceholderKey;
    private readonly string _emptyKey;
    private readonly DispatcherTimer _statusClearTimer;
    private List<OcrHistoryCardItem> _allItems = [];

    public OcrHistoryDialog(
        BackendProcessHost? host = null,
        AppStateStore? store = null,
        IReadOnlyList<OcrHistoryItemDto>? preloadedItems = null,
        string channel = "ocr",
        string? titleKey = null,
        string? subtitleKey = null,
        string? searchPlaceholderKey = null,
        string? emptyKey = null)
    {
        _host = host;
        _store = store;
        _channel = string.IsNullOrWhiteSpace(channel) ? "ocr" : channel.Trim().ToLowerInvariant();
        bool isTrans = _channel == "trans";
        _titleKey = titleKey ?? (isTrans ? "mod_trans_title" : "mod_ocr_title");
        _subtitleKey = subtitleKey ?? (isTrans ? "mod_trans_sub" : "mod_ocr_sub");
        _searchPlaceholderKey = searchPlaceholderKey ?? (isTrans ? "ph_search_trans" : "ph_search_ocr");
        _emptyKey = emptyKey ?? (isTrans ? "empty_trans_history" : "empty_ocr_history");

        InitializeComponent();
        DialogWindowHelper.ConfigureModal(this);

        Title = Loc.Instance[_titleKey];
        TitleLabel.Text = Title;
        SearchInput.Tag = Loc.Instance[_searchPlaceholderKey];
        EmptyStateLabel.Text = Loc.Instance[_emptyKey];
        if (isTrans)
        {
            TitleLabel.SetResourceReference(TextBlock.ForegroundProperty, "ThemeGreenBrush");
        }

        _statusClearTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2.5) };
        _statusClearTimer.Tick += (_, _) =>
        {
            _statusClearTimer.Stop();
            StatusLabel.Text = string.Empty;
        };

        if (preloadedItems is not null)
        {
            SetItems(preloadedItems);
        }
        else
        {
            SetItems([]);
            Loaded += async (_, _) => await LoadHistoryFromBackendAsync();
        }
    }

    public static string CleanCopyText(string? rawText)
    {
        string raw = (rawText ?? string.Empty).Trim();
        if (raw.Length == 0)
        {
            return string.Empty;
        }

        string cleaned = PrefixTagRegex.Replace(raw, string.Empty);
        cleaned = TrailingElapsedRegex.Replace(cleaned, string.Empty).Trim();
        return string.IsNullOrEmpty(cleaned) ? raw : cleaned;
    }

    public void SetItems(IReadOnlyList<OcrHistoryItemDto> items)
    {
        bool isTrans = _channel == "trans";
        _allItems = items
            .Select(i => new OcrHistoryCardItem(i.Id, i.Time, i.Text, isTrans))
            .Reverse()
            .ToList();
        ApplyFilter();
    }

    private async Task LoadHistoryFromBackendAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement data = await _host.SendRequestAsync("history.get", new { channel = _channel, limit = 2000 }, timeoutMs: 8000);
            if (data.ValueKind == JsonValueKind.Object && data.TryGetProperty("items", out JsonElement itemsElem))
            {
                List<OcrHistoryItemDto>? parsed = itemsElem.Deserialize<List<OcrHistoryItemDto>>(IpcJson.Options);
                SetItems(parsed ?? []);
            }
        }
        catch
        {
            // Keep current list on transient IPC error.
        }
    }

    private void ApplyFilter()
    {
        string query = (SearchInput.Text ?? string.Empty).Trim();
        IEnumerable<OcrHistoryCardItem> filtered = string.IsNullOrEmpty(query)
            ? _allItems
            : _allItems.Where(i => i.Text.Contains(query, StringComparison.OrdinalIgnoreCase));

        List<OcrHistoryCardItem> result = filtered.ToList();
        HistoryList.ItemsSource = result;
        SubtitleLabel.Text = Loc.Instance.Format(_subtitleKey, ("count", _allItems.Count));
        EmptyStateLabel.Visibility = result.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private void ShowStatus(string message)
    {
        StatusLabel.Text = message;
        _statusClearTimer.Stop();
        _statusClearTimer.Start();
    }

    private void OnSearchTextChanged(object sender, TextChangedEventArgs e) => ApplyFilter();

    private void OnCopyItemClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: OcrHistoryCardItem item })
        {
            Clipboard.SetText(CleanCopyText(item.Text));
            ShowStatus(Loc.Instance.Format("status_item_copied", ("id", item.Id)));
        }
    }

    private void OnCopyAllClick(object sender, RoutedEventArgs e)
    {
        if (_allItems.Count == 0)
        {
            return;
        }

        string combined = string.Join("\n\n", _allItems.AsEnumerable().Reverse().Select(i => $"[{i.Id}] {CleanCopyText(i.Text)}"));
        Clipboard.SetText(combined);
        ShowStatus(Loc.Instance["status_all_copied"]);
    }

    private async void OnClearClick(object sender, RoutedEventArgs e)
    {
        try
        {
            if (_host is not null && _host.IsRunning && _channel is "ocr" or "trans")
            {
                await _host.SendRequestAsync("logs.clear", new { channel = _channel });
            }

            if (_channel is "ocr" or "trans")
            {
                _store?.ClearChannelLogsLocal(_channel);
            }

            _allItems.Clear();
            ApplyFilter();
            ShowStatus(Loc.Instance["status_cleared"]);
        }
        catch (Exception ex)
        {
            ShowStatus(ex.Message);
        }
    }

    private void OnMaximizeRestoreClick(object sender, RoutedEventArgs e)
    {
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
        string iconKey = WindowState == WindowState.Maximized ? "IconRestore" : "IconMaximize";
        if (TryFindResource(iconKey) is System.Windows.Media.Geometry geo)
        {
            MaxRestoreIcon.Data = geo;
        }
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Close();

    protected override void OnClosed(EventArgs e)
    {
        _statusClearTimer.Stop();
        base.OnClosed(e);
    }

    public sealed record OcrHistoryCardItem(int Id, string Time, string Text, bool IsTrans = false)
    {
        public string IdDisplay => $"#{Id}";
        public string TimeDisplay => string.IsNullOrWhiteSpace(Time) ? string.Empty : $"[{Time}]";
    }
}
