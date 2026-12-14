using System.Collections.ObjectModel;
using System.Collections.Specialized;
using System.ComponentModel;
using System.Windows;
using System.Windows.Threading;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Dialogs;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Logs;

public sealed class LogDisplayRow
{
    public LogDisplayRow(string ts, string text, string tone)
    {
        Ts = ts;
        Text = text;
        Tone = tone;
        MetaDisplay = string.IsNullOrWhiteSpace(Ts) ? string.Empty : $"[{Ts}]";
    }

    public string Ts { get; }
    public string Text { get; }
    public string Tone { get; }
    public string MetaDisplay { get; }
}

/// <summary>
/// ViewModel for the virtualized 3-column Logs & History workspace.
/// </summary>
public sealed class LogsViewModel : ObservableObject, IDisposable
{
    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private string _searchQuery = string.Empty;
    private bool _warnErrorOnly;

    public LogsViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        OpenOcrHistoryCommand = new RelayCommand(OpenOcrHistory);
        OpenTransHistoryCommand = new RelayCommand(OpenTransHistory);
        ClearOcrCommand = new AsyncRelayCommand(() => ClearChannelAsync("ocr"));
        ClearTransCommand = new AsyncRelayCommand(() => ClearChannelAsync("trans"));
        ClearSysCommand = new AsyncRelayCommand(() => ClearChannelAsync("sys"));
        ClearAllCommand = new AsyncRelayCommand(() => ClearChannelAsync("all"));
        CopyAllOcrCommand = new RelayCommand(() => CopyCollectionToClipboard(OcrItems));
        CopyAllTransCommand = new RelayCommand(() => CopyCollectionToClipboard(TransItems));
        CopyAllSystemCommand = new RelayCommand(() => CopyCollectionToClipboard(SysItems));

        Store.OcrLogs.CollectionChanged += OnLogsCollectionChanged;
        Store.TransLogs.CollectionChanged += OnLogsCollectionChanged;
        Store.RecentSysLogs.CollectionChanged += OnLogsCollectionChanged;
        Store.PropertyChanged += OnStorePropertyChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RebuildAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }

    public ObservableCollection<LogDisplayRow> OcrItems { get; } = [];
    public ObservableCollection<LogDisplayRow> TransItems { get; } = [];
    public ObservableCollection<LogDisplayRow> SysItems { get; } = [];

    public RelayCommand OpenOcrHistoryCommand { get; }
    public RelayCommand OpenTransHistoryCommand { get; }
    public AsyncRelayCommand ClearOcrCommand { get; }
    public AsyncRelayCommand ClearTransCommand { get; }
    public AsyncRelayCommand ClearSysCommand { get; }
    public AsyncRelayCommand ClearAllCommand { get; }
    public RelayCommand CopyAllOcrCommand { get; }
    public RelayCommand CopyAllTransCommand { get; }
    public RelayCommand CopyAllSystemCommand { get; }

    public string SearchQuery
    {
        get => _searchQuery;
        set
        {
            if (SetProperty(ref _searchQuery, value ?? string.Empty))
            {
                RebuildAll();
            }
        }
    }

    public bool ShowAllSystem
    {
        get => !_warnErrorOnly;
        set
        {
            if (value && _warnErrorOnly)
            {
                _warnErrorOnly = false;
                OnPropertyChanged(nameof(ShowAllSystem));
                OnPropertyChanged(nameof(ShowWarnErrorOnly));
                RebuildSys();
            }
        }
    }

    public bool ShowWarnErrorOnly
    {
        get => _warnErrorOnly;
        set
        {
            if (value && !_warnErrorOnly)
            {
                _warnErrorOnly = true;
                OnPropertyChanged(nameof(ShowAllSystem));
                OnPropertyChanged(nameof(ShowWarnErrorOnly));
                RebuildSys();
            }
        }
    }

    public string OcrHeaderTitle => Loc.Instance.Format("lbl_ocr_logs", ("count", Store.OcrCount));
    public string TransHeaderTitle => Loc.Instance.Format("lbl_trans_logs", ("count", Store.TransCount));
    public bool IsOcrEmpty => OcrItems.Count == 0;
    public bool IsTransEmpty => TransItems.Count == 0;
    public bool IsSysEmpty => SysItems.Count == 0;

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void CopyRowText(LogDisplayRow? row)
    {
        if (row is null || string.IsNullOrWhiteSpace(row.Text))
        {
            return;
        }

        Clipboard.SetText(row.Text);
        _overlayManager?.ShowToast(Loc.Instance["lbl_logs_copied"], 1.5);
    }

    public void RebuildAll()
    {
        RebuildOcr();
        RebuildTrans();
        RebuildSys();
        OnPropertyChanged(nameof(OcrHeaderTitle));
        OnPropertyChanged(nameof(TransHeaderTitle));
    }

    private void RebuildOcr()
    {
        string q = SearchQuery.Trim();
        OcrItems.Clear();
        for (int i = Store.OcrLogs.Count - 1; i >= 0; i--)
        {
            LogEntryDto e = Store.OcrLogs[i];
            string txt = string.IsNullOrWhiteSpace(e.Text) ? e.Formatted : e.Text;
            if (!string.IsNullOrEmpty(q) && !txt.Contains(q, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            OcrItems.Add(new LogDisplayRow(e.Ts, txt, "cyan"));
        }

        OnPropertyChanged(nameof(IsOcrEmpty));
    }

    private void RebuildTrans()
    {
        string q = SearchQuery.Trim();
        TransItems.Clear();
        for (int i = Store.TransLogs.Count - 1; i >= 0; i--)
        {
            LogEntryDto e = Store.TransLogs[i];
            string txt = string.IsNullOrWhiteSpace(e.Text) ? e.Formatted : e.Text;
            if (!string.IsNullOrEmpty(q) && !txt.Contains(q, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            TransItems.Add(new LogDisplayRow(e.Ts, txt, "green"));
        }

        OnPropertyChanged(nameof(IsTransEmpty));
    }

    private void RebuildSys()
    {
        string q = SearchQuery.Trim();
        SysItems.Clear();
        for (int i = Store.RecentSysLogs.Count - 1; i >= 0; i--)
        {
            LogEntryDto e = Store.RecentSysLogs[i];
            string txt = string.IsNullOrWhiteSpace(e.Formatted) ? e.Text : e.Formatted;
            string tone = DetectSeverityTone(txt);
            if (_warnErrorOnly && tone is not ("red" or "yellow"))
            {
                continue;
            }

            if (!string.IsNullOrEmpty(q) && !txt.Contains(q, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            SysItems.Add(new LogDisplayRow(e.Ts, txt, tone));
        }

        OnPropertyChanged(nameof(IsSysEmpty));
    }

    public static string DetectSeverityTone(string line)
    {
        if (line.Contains("[ERROR]", StringComparison.OrdinalIgnoreCase) ||
            line.Contains("[FAIL]", StringComparison.OrdinalIgnoreCase) ||
            line.Contains("EXCEPTION", StringComparison.OrdinalIgnoreCase))
        {
            return "red";
        }

        if (line.Contains("[WARN]", StringComparison.OrdinalIgnoreCase) ||
            line.Contains("[WARNING]", StringComparison.OrdinalIgnoreCase))
        {
            return "yellow";
        }

        if (line.Contains("[SUCCESS]", StringComparison.OrdinalIgnoreCase) ||
            line.Contains("ready", StringComparison.OrdinalIgnoreCase))
        {
            return "green";
        }

        if (line.Contains("[INFO]", StringComparison.OrdinalIgnoreCase))
        {
            return "cyan";
        }

        return "text";
    }

    private void OpenOcrHistory()
    {
        var items = Store.OcrLogs
            .Select((e, idx) => new OcrHistoryItemDto
            {
                Id = idx + 1,
                Time = e.Ts,
                Text = string.IsNullOrWhiteSpace(e.Text) ? e.Formatted : e.Text
            })
            .ToList();

        var dlg = new OcrHistoryDialog(
            _host,
            Store,
            preloadedItems: _host is { IsRunning: true } ? null : items,
            channel: "ocr");
        if (Application.Current?.MainWindow is { } owner && owner.IsLoaded)
        {
            dlg.Owner = owner;
        }

        dlg.ShowDialog();
    }

    private void OpenTransHistory()
    {
        var items = Store.TransLogs
            .Select((e, idx) => new OcrHistoryItemDto
            {
                Id = idx + 1,
                Time = e.Ts,
                Text = string.IsNullOrWhiteSpace(e.Text) ? e.Formatted : e.Text
            })
            .ToList();

        var dlg = new OcrHistoryDialog(
            _host,
            Store,
            preloadedItems: _host is { IsRunning: true } ? null : items,
            channel: "trans");
        if (Application.Current?.MainWindow is { } owner && owner.IsLoaded)
        {
            dlg.Owner = owner;
        }

        dlg.ShowDialog();
    }

    private async Task ClearChannelAsync(string channel)
    {
        if (_host is not null && _host.IsRunning && channel is "ocr" or "trans" or "all")
        {
            await _host.SendRequestAsync("logs.clear", new { channel });
        }

        Store.ClearChannelLogsLocal(channel);
        RebuildAll();
    }

    private void CopyCollectionToClipboard(IEnumerable<LogDisplayRow> rows)
    {
        var lines = rows
            .Select(x => string.IsNullOrEmpty(x.Ts) ? x.Text : $"[{x.Ts}] {x.Text}")
            .Where(static line => !string.IsNullOrWhiteSpace(line))
            .ToList();
        if (lines.Count == 0)
        {
            return;
        }

        Clipboard.SetText(string.Join(Environment.NewLine, lines));
        _overlayManager?.ShowToast(Loc.Instance["lbl_logs_copied"], 1.5);
    }

    private void OnLogsCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e)
    {
        if (ReferenceEquals(sender, Store.OcrLogs))
        {
            DispatchUi(() =>
            {
                if (!TryAppendChannel(OcrItems, e, "cyan", filterWarnErr: false, preferFormatted: false))
                {
                    RebuildOcr();
                }

                OnPropertyChanged(nameof(IsOcrEmpty));
                OnPropertyChanged(nameof(OcrHeaderTitle));
            });
        }
        else if (ReferenceEquals(sender, Store.TransLogs))
        {
            DispatchUi(() =>
            {
                if (!TryAppendChannel(TransItems, e, "green", filterWarnErr: false, preferFormatted: false))
                {
                    RebuildTrans();
                }

                OnPropertyChanged(nameof(IsTransEmpty));
                OnPropertyChanged(nameof(TransHeaderTitle));
            });
        }
        else if (ReferenceEquals(sender, Store.RecentSysLogs))
        {
            DispatchUi(() =>
            {
                if (!TryAppendChannel(SysItems, e, null, filterWarnErr: _warnErrorOnly, preferFormatted: true))
                {
                    RebuildSys();
                }

                OnPropertyChanged(nameof(IsSysEmpty));
            });
        }
    }

    private bool TryAppendChannel(
        ObservableCollection<LogDisplayRow> target,
        NotifyCollectionChangedEventArgs e,
        string? fixedTone,
        bool filterWarnErr,
        bool preferFormatted)
    {
        // Only incrementally prepend newest additions so existing TextBox selection stays intact.
        if (e.Action != NotifyCollectionChangedAction.Add || e.NewItems is null || e.NewItems.Count == 0)
        {
            return false;
        }

        string q = SearchQuery.Trim();
        foreach (object? raw in e.NewItems)
        {
            if (raw is not LogEntryDto dto)
            {
                continue;
            }

            string txt = preferFormatted
                ? (string.IsNullOrWhiteSpace(dto.Formatted) ? dto.Text : dto.Formatted)
                : (string.IsNullOrWhiteSpace(dto.Text) ? dto.Formatted : dto.Text);
            string tone = fixedTone ?? DetectSeverityTone(txt);

            if (filterWarnErr && tone is not ("red" or "yellow"))
            {
                continue;
            }

            if (!string.IsNullOrEmpty(q) && !txt.Contains(q, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            target.Insert(0, new LogDisplayRow(dto.Ts, txt, tone));
        }

        return true;
    }

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AppStateStore.OcrCount) or nameof(AppStateStore.TransCount))
        {
            DispatchUi(() =>
            {
                OnPropertyChanged(nameof(OcrHeaderTitle));
                OnPropertyChanged(nameof(TransHeaderTitle));
            });
        }
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RebuildAll);

    private static void DispatchUi(Action action)
    {
        Dispatcher? dispatcher = Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
        }
        else
        {
            action();
        }
    }

    public void Dispose()
    {
        Store.OcrLogs.CollectionChanged -= OnLogsCollectionChanged;
        Store.TransLogs.CollectionChanged -= OnLogsCollectionChanged;
        Store.RecentSysLogs.CollectionChanged -= OnLogsCollectionChanged;
        Store.PropertyChanged -= OnStorePropertyChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
