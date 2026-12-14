using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using BabilUI.Localization;

namespace BabilUI.Dialogs;

/// <summary>
/// Frameless modal dialog for creating or renaming an OCR profile with duplicate validation.
/// </summary>
public partial class ProfileNameDialog : Window
{
    private readonly bool _isRename;
    private readonly IReadOnlyCollection<string> _otherNames;
    private readonly string _defaultName;

    public ProfileNameDialog(
        bool isRename,
        string initialName,
        IReadOnlyCollection<string> otherNames,
        string defaultName = "Profile 1")
    {
        _isRename = isRename;
        _otherNames = otherNames ?? [];
        _defaultName = string.IsNullOrWhiteSpace(defaultName) ? "Profile 1" : defaultName;

        InitializeComponent();
        DialogWindowHelper.ConfigureModal(this);

        TitleLabel.Text = Loc.Instance[isRename ? "prof_rename_title" : "prof_new_title"];
        PromptLabel.Text = Loc.Instance[isRename ? "prof_rename_prompt" : "prof_new_prompt"];
        ConfirmButton.Content = Loc.Instance[isRename ? "btn_save" : "btn_create"];
        Title = TitleLabel.Text;

        NameInput.Text = initialName ?? string.Empty;
        Loaded += (_, _) =>
        {
            NameInput.Focus();
            NameInput.SelectAll();
        };
    }

    public string ResultName { get; private set; } = string.Empty;

    public static (bool IsValid, string FinalName, string? ErrorKey) ValidateName(
        string? rawInput,
        IReadOnlyCollection<string> otherNames,
        bool allowFallbackDefault,
        string defaultName)
    {
        string trimmed = (rawInput ?? string.Empty).Trim();
        if (string.IsNullOrWhiteSpace(trimmed))
        {
            if (!allowFallbackDefault)
            {
                return (false, string.Empty, "err_profile_name_empty");
            }

            trimmed = string.IsNullOrWhiteSpace(defaultName) ? "Profile 1" : defaultName.Trim();
        }

        bool duplicate = otherNames.Any(n => string.Equals(n?.Trim(), trimmed, StringComparison.OrdinalIgnoreCase));
        if (duplicate)
        {
            return (false, string.Empty, "err_profile_name_exists");
        }

        return (true, trimmed, null);
    }

    private void Submit()
    {
        (bool ok, string finalName, string? errKey) = ValidateName(
            NameInput.Text,
            _otherNames,
            allowFallbackDefault: !_isRename,
            defaultName: _defaultName);

        if (!ok)
        {
            ErrorLabel.Text = Loc.Instance[errKey ?? "err_profile_name_empty"];
            ErrorLabel.Visibility = Visibility.Visible;
            NameInput.Focus();
            NameInput.SelectAll();
            return;
        }

        ResultName = finalName;
        DialogResult = true;
        Close();
    }

    private void OnConfirmClick(object sender, RoutedEventArgs e) => Submit();

    private void OnCancelClick(object sender, RoutedEventArgs e)
    {
        DialogResult = false;
        Close();
    }

    private void OnInputKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter)
        {
            e.Handled = true;
            Submit();
        }
    }

    private void OnInputTextChanged(object sender, TextChangedEventArgs e)
    {
        if (ErrorLabel.Visibility == Visibility.Visible)
        {
            ErrorLabel.Visibility = Visibility.Collapsed;
        }
    }
}
