using System.Windows;
using System.Windows.Threading;
using BabilUI.Localization;

namespace BabilUI.Dialogs;

/// <summary>
/// Confirmation dialog for deleting local GGUF model files with a safety countdown timer.
/// </summary>
public partial class ModelDeleteConfirmDialog : Window
{
    private readonly DispatcherTimer _timer;
    private int _remainingSeconds;

    public ModelDeleteConfirmDialog(
        string filename,
        string filepath,
        string filesizeText,
        int countdownSeconds = 5)
    {
        InitializeComponent();
        DialogWindowHelper.ConfigureModal(this);

        Title = Loc.Instance["dialog_delete_model_title"];
        PromptLabel.Text = Loc.Instance.Format("dialog_delete_model_msg", ("name", filename));
        PathLabel.Text = $"{Loc.Instance["dialog_delete_model_path"]}: {filepath}";
        SizeLabel.Text = $"{Loc.Instance["dialog_delete_model_size"]}: {filesizeText}";

        _remainingSeconds = Math.Max(0, countdownSeconds);
        UpdateCountdownState();

        _timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        _timer.Tick += (_, _) => StepCountdown();
        if (_remainingSeconds > 0)
        {
            _timer.Start();
        }
    }

    public int RemainingSeconds => _remainingSeconds;
    public bool IsDeleteConfirmedEnabled => ConfirmDeleteButton.IsEnabled;

    public void StepCountdown()
    {
        if (_remainingSeconds > 0)
        {
            _remainingSeconds--;
        }

        UpdateCountdownState();
    }

    private void UpdateCountdownState()
    {
        if (_remainingSeconds > 0)
        {
            ConfirmDeleteButton.IsEnabled = false;
            ConfirmDeleteButton.Content = Loc.Instance.Format("btn_delete_countdown", ("sec", _remainingSeconds));
        }
        else
        {
            _timer.Stop();
            ConfirmDeleteButton.IsEnabled = true;
            ConfirmDeleteButton.Content = Loc.Instance["btn_delete_confirm"];
        }
    }

    private void OnConfirmDeleteClick(object sender, RoutedEventArgs e)
    {
        DialogResult = true;
        Close();
    }

    private void OnCancelClick(object sender, RoutedEventArgs e)
    {
        DialogResult = false;
        Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        _timer.Stop();
        base.OnClosed(e);
    }
}
