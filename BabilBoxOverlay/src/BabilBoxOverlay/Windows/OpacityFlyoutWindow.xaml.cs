using System.Windows;

namespace BabilBoxOverlay.Windows;

/// <summary>
/// Owned DWM-glass opacity flyout shown on narrow bar widths (&lt; 620px) with WDA (0x11) enforced.
/// </summary>
public partial class OpacityFlyoutWindow : Window
{
    private bool _syncing;

    public DwmWindowHelper DwmHelper { get; }

    public event Action<double>? BgOpacityChanged;
    public event Action<double>? TextOpacityChanged;

    public OpacityFlyoutWindow(Action<string, string>? onError = null)
    {
        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: false, onError: onError);
    }

    public void ApplyLanguage(string? language)
    {
        bool isTr = !string.Equals(language, "en", StringComparison.OrdinalIgnoreCase);
        HeaderTitleText.Text = isTr ? "Opaklık Ayarları" : "Opacity Controls";
        BgLabelText.Text = isTr ? "Arka Plan" : "Background";
        TxtLabelText.Text = isTr ? "Yazı" : "Text";
    }

    public void SyncValues(double bgOpacity, double textOpacity)
    {
        _syncing = true;
        try
        {
            int bgPct = (int)Math.Round(bgOpacity * 100.0);
            int txtPct = (int)Math.Round(textOpacity * 100.0);
            BgSlider.Value = bgPct;
            BgValueText.Text = $"{bgPct}%";
            TxtSlider.Value = txtPct;
            TxtValueText.Text = $"{txtPct}%";
        }
        finally
        {
            _syncing = false;
        }
    }

    private void OnBgChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_syncing || !IsInitialized)
        {
            return;
        }

        int pct = (int)Math.Round(e.NewValue);
        BgValueText.Text = $"{pct}%";
        BgOpacityChanged?.Invoke(pct / 100.0);
    }

    private void OnTxtChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_syncing || !IsInitialized)
        {
            return;
        }

        int pct = (int)Math.Round(e.NewValue);
        TxtValueText.Text = $"{pct}%";
        TextOpacityChanged?.Invoke(pct / 100.0);
    }

    private void OnCloseClick(object sender, RoutedEventArgs e) => Hide();
}
