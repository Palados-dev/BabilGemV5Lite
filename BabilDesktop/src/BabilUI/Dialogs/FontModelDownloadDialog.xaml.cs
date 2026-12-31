using System.ComponentModel;
using System.Text.Json;
using System.Windows;
using BabilUI.Localization;
using BabilUI.Services;

namespace BabilUI.Dialogs;

/// <summary>
/// Confirmation and progress dialog for one-time Storia-AI ONNX font classifier download.
/// </summary>
public partial class FontModelDownloadDialog : Window
{
    private readonly AppStateStore _store;
    private readonly BackendProcessHost _host;
    private bool _isDownloading;

    public FontModelDownloadDialog(AppStateStore store, BackendProcessHost host)
    {
        InitializeComponent();
        DialogWindowHelper.ConfigureModal(this);

        _store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host ?? throw new ArgumentNullException(nameof(host));
        _store.PropertyChanged += OnStorePropertyChanged;
    }

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (!_isDownloading || e.PropertyName != nameof(AppStateStore.AutoFontDownloadPercent))
        {
            return;
        }

        Dispatcher.BeginInvoke(() =>
        {
            int pct = Math.Clamp(_store.AutoFontDownloadPercent, 0, 100);
            DownloadProgressBar.Value = pct;
            ProgressLabel.Text = Loc.Instance.Format("dlg_font_model_downloading", ("pct", pct));
        });
    }

    private async void OnDownloadClick(object sender, RoutedEventArgs e)
    {
        if (_isDownloading)
        {
            return;
        }

        _isDownloading = true;
        DownloadButton.IsEnabled = false;
        CancelButton.IsEnabled = false;
        CloseTitleButton.IsEnabled = false;
        ErrorLabel.Visibility = Visibility.Collapsed;
        ProgressPanel.Visibility = Visibility.Visible;
        DownloadProgressBar.Value = 0;
        ProgressLabel.Text = Loc.Instance.Format("dlg_font_model_downloading", ("pct", 0));

        try
        {
            JsonElement res = await _host.SendRequestAsync("fonts.model_download", timeoutMs: 300000).ConfigureAwait(true);
            bool ok = res.TryGetProperty("ok", out JsonElement okEl) && okEl.ValueKind == JsonValueKind.True;
            if (ok)
            {
                DownloadProgressBar.Value = 100;
                ProgressLabel.Text = Loc.Instance["msg_font_auto_model_ready"];
                DialogResult = true;
                Close();
                return;
            }

            string errMsg = res.TryGetProperty("error", out JsonElement errEl) && !string.IsNullOrWhiteSpace(errEl.GetString())
                ? errEl.GetString()!
                : Loc.Instance["dlg_font_model_err"];
            ShowError(errMsg);
        }
        catch (Exception ex)
        {
            ShowError($"{Loc.Instance["dlg_font_model_err"]} ({ex.Message})");
        }
        finally
        {
            _isDownloading = false;
        }
    }

    private void ShowError(string message)
    {
        ErrorLabel.Text = message;
        ErrorLabel.Visibility = Visibility.Visible;
        DownloadButton.IsEnabled = true;
        CancelButton.IsEnabled = true;
        CloseTitleButton.IsEnabled = true;
    }

    private void OnCancelClick(object sender, RoutedEventArgs e)
    {
        if (_isDownloading)
        {
            return;
        }

        DialogResult = false;
        Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        _store.PropertyChanged -= OnStorePropertyChanged;
        base.OnClosed(e);
    }
}
