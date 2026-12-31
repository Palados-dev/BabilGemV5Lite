using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using BabilDesktop.Shared.Ipc;
using BabilUI.Localization;
using BabilUI.Services;

namespace BabilUI.Dialogs;

/// <summary>
/// Manages auto-detected and downloaded portable Google Fonts and provides searchable catalog installation.
/// </summary>
public partial class GoogleFontsDialog : Window
{
    private sealed class InstalledRow
    {
        public required string Family { get; init; }
        public required FontFamily PreviewFontFamily { get; init; }
        public required string SourceBadge { get; init; }
        public required string SubsetsText { get; init; }
    }

    private sealed class CatalogRow
    {
        public required string Family { get; init; }
        public required string Category { get; init; }
        public required string SubsetsText { get; init; }
        public required string ActionLabel { get; init; }
        public required bool CanDownload { get; init; }
    }

    private readonly AppStateStore _store;
    private readonly BackendProcessHost? _host;
    private readonly Action<string> _onFontChosen;

    private List<GoogleFontCatalogEntryDto> _catalog = [];
    private bool _catalogLoaded;
    private bool _catalogLoading;
    private string _downloadingFamily = string.Empty;

    public GoogleFontsDialog(
        AppStateStore store,
        BackendProcessHost? host,
        Action<string> onFontChosen)
    {
        InitializeComponent();
        _store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;
        _onFontChosen = onFontChosen ?? throw new ArgumentNullException(nameof(onFontChosen));

        TabControlBar.ItemsSource = new[]
        {
            Loc.Instance["dlg_gfonts_tab_installed"],
            Loc.Instance["dlg_gfonts_tab_catalog"]
        };
        TabControlBar.SelectedIndex = 0;

        string langCode = (_store.TargetLang ?? "tr").Trim().ToUpperInvariant();
        FilterLangLabel.Text = Loc.Instance.Format("dlg_gfonts_filter_lang", ("lang", langCode));

        RefreshInstalledList();
        Loaded += OnDialogLoaded;
        DialogWindowHelper.ConfigureModal(this);
    }

    private void OnDialogLoaded(object sender, RoutedEventArgs e)
    {
        if (_host is { IsRunning: true })
        {
            _ = RefreshInstalledFromBackendAsync();
        }
    }

    private async Task RefreshInstalledFromBackendAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        try
        {
            JsonElement res = await _host.SendRequestAsync("fonts.list_google_installed").ConfigureAwait(true);
            if (res.TryGetProperty("fonts", out JsonElement fontsEl) && fontsEl.ValueKind == JsonValueKind.Array)
            {
                List<InstalledGoogleFontDto>? list = fontsEl.Deserialize<List<InstalledGoogleFontDto>>(IpcJson.Options);
                if (list is not null)
                {
                    _store.UpdateInstalledGoogleFonts(list);
                    RefreshInstalledList();
                }
            }
        }
        catch
        {
            // Keep locally loaded manifest list when backend query fails.
        }
    }

    private void RefreshInstalledList()
    {
        IReadOnlyList<InstalledGoogleFontDto> installed = _store.InstalledGoogleFonts;
        var rows = installed.Select(f => new InstalledRow
        {
            Family = f.Family,
            PreviewFontFamily = PortableFontLoader.ResolveFontFamily(f.Family),
            SourceBadge = string.Equals(f.Source, "auto", StringComparison.OrdinalIgnoreCase)
                ? Loc.Instance["dlg_gfonts_badge_auto"]
                : Loc.Instance["dlg_gfonts_badge_downloaded"],
            SubsetsText = f.Subsets.Count > 0 ? string.Join(", ", f.Subsets.Take(6)) : "latin"
        }).ToList();

        InstalledListBox.ItemsSource = rows;
        InstalledEmptyText.Visibility = rows.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        if (TabControlBar.SelectedIndex == 0)
        {
            StatusText.Text = Loc.Instance.Format("dlg_gfonts_status_count", ("count", rows.Count));
        }
    }

    private async void OnTabSelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        ErrorText.Text = string.Empty;
        if (TabControlBar.SelectedIndex == 1)
        {
            InstalledPanel.Visibility = Visibility.Collapsed;
            CatalogPanel.Visibility = Visibility.Visible;
            if (!_catalogLoaded && !_catalogLoading)
            {
                await LoadCatalogAsync();
            }
            else
            {
                ApplyCatalogFilter();
            }
        }
        else
        {
            CatalogPanel.Visibility = Visibility.Collapsed;
            InstalledPanel.Visibility = Visibility.Visible;
            RefreshInstalledList();
        }
    }

    private async Task LoadCatalogAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            CatalogEmptyText.Visibility = Visibility.Visible;
            return;
        }

        _catalogLoading = true;
        StatusText.Text = Loc.Instance["dlg_gfonts_loading"];
        try
        {
            JsonElement res = await _host.SendRequestAsync("fonts.catalog", new { force_refresh = false }, timeoutMs: 30000).ConfigureAwait(true);
            if (res.TryGetProperty("catalog", out JsonElement catEl) && catEl.ValueKind == JsonValueKind.Array)
            {
                _catalog = catEl.Deserialize<List<GoogleFontCatalogEntryDto>>(IpcJson.Options) ?? [];
                _catalogLoaded = true;
            }
        }
        catch (Exception ex)
        {
            ErrorText.Text = ex.Message;
        }
        finally
        {
            _catalogLoading = false;
            ApplyCatalogFilter();
        }
    }

    private void ApplyCatalogFilter()
    {
        string query = CatalogSearchBox.Text?.Trim() ?? string.Empty;
        bool filterLang = FilterLangToggle.IsChecked == true;
        string requiredSubset = GetRequiredSubsetForLanguage(_store.TargetLang);
        var installedSet = new HashSet<string>(
            _store.InstalledGoogleFonts.Select(f => f.Family),
            StringComparer.OrdinalIgnoreCase);

        IEnumerable<GoogleFontCatalogEntryDto> src = _catalog;
        if (filterLang && requiredSubset != "latin")
        {
            src = src.Where(c => c.Subsets.Any(s => string.Equals(s, requiredSubset, StringComparison.OrdinalIgnoreCase)));
        }

        List<GoogleFontCatalogEntryDto> filtered;
        if (string.IsNullOrEmpty(query))
        {
            filtered = src.Take(120).ToList();
        }
        else
        {
            filtered = src
                .Where(c => c.Family.Contains(query, StringComparison.OrdinalIgnoreCase))
                .OrderByDescending(c => c.Family.Equals(query, StringComparison.OrdinalIgnoreCase) ? 3 : (c.Family.StartsWith(query, StringComparison.OrdinalIgnoreCase) ? 2 : 1))
                .ThenBy(c => c.Popularity)
                .Take(120)
                .ToList();
        }

        var rows = filtered.Select(c =>
        {
            bool isBusy = string.Equals(_downloadingFamily, c.Family, StringComparison.OrdinalIgnoreCase);
            bool isInstalled = installedSet.Contains(c.Family);
            string label = isBusy
                ? Loc.Instance["dlg_gfonts_btn_downloading"]
                : (isInstalled ? Loc.Instance["dlg_gfonts_btn_use"] : Loc.Instance["dlg_gfonts_btn_download"]);
            return new CatalogRow
            {
                Family = c.Family,
                Category = string.IsNullOrWhiteSpace(c.Category) ? "Font" : c.Category,
                SubsetsText = c.Subsets.Count > 0 ? string.Join(", ", c.Subsets.Take(6)) : "latin",
                ActionLabel = label,
                CanDownload = !isBusy
            };
        }).ToList();

        CatalogListBox.ItemsSource = rows;
        CatalogEmptyText.Visibility = rows.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        if (TabControlBar.SelectedIndex == 1)
        {
            StatusText.Text = Loc.Instance.Format("dlg_gfonts_status_count", ("count", rows.Count));
        }
    }

    private static string GetRequiredSubsetForLanguage(string? targetLang) =>
        (targetLang ?? "tr").Trim().ToLowerInvariant() switch
        {
            "tr" or "pl" or "cs" or "ro" or "hu" or "sv" or "de" or "fr" or "es" or "pt" or "it" => "latin-ext",
            "vi" => "vietnamese",
            "ru" or "uk" => "cyrillic",
            "el" => "greek",
            "ar" => "arabic",
            "th" => "thai",
            "hi" => "devanagari",
            "ja" => "japanese",
            "ko" => "korean",
            "zh-cn" or "zh" => "chinese-simplified",
            "zh-tw" => "chinese-traditional",
            _ => "latin"
        };

    private void OnCatalogSearchTextChanged(object sender, TextChangedEventArgs e)
    {
        if (TabControlBar.SelectedIndex == 1)
        {
            ApplyCatalogFilter();
        }
    }

    private void OnFilterLangChanged(object sender, RoutedEventArgs e)
    {
        if (TabControlBar.SelectedIndex == 1)
        {
            ApplyCatalogFilter();
        }
    }

    private void OnUseInstalledClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: string family })
        {
            _onFontChosen(family);
            Close();
        }
    }

    private async void OnDeleteInstalledClick(object sender, RoutedEventArgs e)
    {
        if (_host is null || !_host.IsRunning || sender is not Button { Tag: string family })
        {
            return;
        }

        ErrorText.Text = string.Empty;
        try
        {
            JsonElement res = await _host.SendRequestAsync("fonts.delete_google", new { family }, timeoutMs: 15000).ConfigureAwait(true);
            if (res.TryGetProperty("fonts", out JsonElement fontsEl) && fontsEl.ValueKind == JsonValueKind.Array)
            {
                List<InstalledGoogleFontDto>? list = fontsEl.Deserialize<List<InstalledGoogleFontDto>>(IpcJson.Options);
                if (list is not null)
                {
                    _store.UpdateInstalledGoogleFonts(list);
                }
            }

            RefreshInstalledList();
        }
        catch (Exception ex)
        {
            ErrorText.Text = ex.Message;
        }
    }

    private async void OnDownloadCatalogFontClick(object sender, RoutedEventArgs e)
    {
        if (sender is not Button { Tag: string family })
        {
            return;
        }

        if (_store.InstalledGoogleFonts.Any(f => string.Equals(f.Family, family, StringComparison.OrdinalIgnoreCase)))
        {
            _onFontChosen(family);
            Close();
            return;
        }

        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        ErrorText.Text = string.Empty;
        _downloadingFamily = family;
        ApplyCatalogFilter();

        try
        {
            string? verifyLang = FilterLangToggle.IsChecked == true ? _store.TargetLang : null;
            JsonElement res = await _host.SendRequestAsync(
                "fonts.download_google",
                new { family, source = "manual", verify_lang = verifyLang },
                timeoutMs: 45000).ConfigureAwait(true);

            bool ok = res.TryGetProperty("ok", out JsonElement okEl) && okEl.ValueKind == JsonValueKind.True;
            if (!ok)
            {
                ErrorText.Text = Loc.Instance.Format("msg_gfont_download_err", ("font", family));
                return;
            }

            if (res.TryGetProperty("fonts", out JsonElement fontsEl) && fontsEl.ValueKind == JsonValueKind.Array)
            {
                List<InstalledGoogleFontDto>? list = fontsEl.Deserialize<List<InstalledGoogleFontDto>>(IpcJson.Options);
                if (list is not null)
                {
                    _store.UpdateInstalledGoogleFonts(list);
                }
            }

            _onFontChosen(family);
            Close();
        }
        catch (Exception ex)
        {
            ErrorText.Text = ex.Message;
        }
        finally
        {
            _downloadingFamily = string.Empty;
            ApplyCatalogFilter();
        }
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Close();
}
