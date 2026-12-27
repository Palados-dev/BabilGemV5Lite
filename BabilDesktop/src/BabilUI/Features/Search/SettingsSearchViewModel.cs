using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Windows;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Features.Navigation;
using BabilUI.Localization;

namespace BabilUI.Features.Search;

/// <summary>
/// Represents one ranked setting card result shown in the right-side SettingsSearchView panel.
/// </summary>
public sealed class SettingsSearchResultItem : ObservableObject
{
    private FrameworkElement? _cardElement;

    public SettingsSearchResultItem(
        SettingsSearchEntry entry,
        int score,
        string breadcrumb,
        FrameworkElement? cardElement,
        RelayCommand openSectionCommand)
    {
        Entry = entry;
        Score = score;
        Breadcrumb = breadcrumb;
        _cardElement = cardElement;
        OpenSectionCommand = openSectionCommand;
    }

    public SettingsSearchEntry Entry { get; }
    public int Score { get; }
    public string Breadcrumb { get; }
    public string IconResourceKey => Entry.IconResourceKey;
    public RelayCommand OpenSectionCommand { get; }

    public FrameworkElement? CardElement
    {
        get => _cardElement;
        set => SetProperty(ref _cardElement, value);
    }
}

/// <summary>
/// ViewModel powering the live Settings Search panel displayed when typing in the sidebar search box.
/// </summary>
public sealed class SettingsSearchViewModel : ObservableObject, IDisposable
{
    private readonly SettingsSearchCardFactory _cardFactory;
    private readonly Action<string, int> _navigateToSection;
    private readonly Action _clearSearch;
    private string _query = string.Empty;

    public SettingsSearchViewModel(
        MainShellViewModel shell,
        Action<string, int> navigateToSection,
        Action clearSearch)
    {
        _navigateToSection = navigateToSection ?? throw new ArgumentNullException(nameof(navigateToSection));
        _clearSearch = clearSearch ?? throw new ArgumentNullException(nameof(clearSearch));
        _cardFactory = new SettingsSearchCardFactory(shell, _navigateToSection);

        ClearSearchCommand = new RelayCommand(_clearSearch);
        Loc.Instance.PropertyChanged += OnLocalizationChanged;
    }

    public ObservableCollection<SettingsSearchResultItem> Results { get; } = [];

    public RelayCommand ClearSearchCommand { get; }

    public string Query
    {
        get => _query;
        private set
        {
            if (SetProperty(ref _query, value))
            {
                OnPropertyChanged(nameof(SubtitleText));
                OnPropertyChanged(nameof(EmptyDescriptionText));
            }
        }
    }

    public bool HasResults => Results.Count > 0;

    public string SubtitleText =>
        Loc.Instance.Format("search_results_subtitle", ("query", _query), ("count", Results.Count));

    public string EmptyDescriptionText =>
        Loc.Instance.Format("search_results_empty_desc", ("query", _query));

    public void UpdateQuery(string? rawQuery)
    {
        string trimmed = (rawQuery ?? string.Empty).Trim();
        Query = trimmed;

        // Disconnect live card elements from previous result containers before repopulating.
        foreach (SettingsSearchResultItem existing in Results)
        {
            FrameworkElement? elem = existing.CardElement;
            existing.CardElement = null;
            SettingsSearchCardFactory.DetachFromParent(elem);
        }

        Results.Clear();

        if (!string.IsNullOrEmpty(trimmed))
        {
            IReadOnlyList<SettingsSearchMatch> matches = SettingsSearchEngine.Search(trimmed);
            foreach (SettingsSearchMatch match in matches)
            {
                FrameworkElement? card = _cardFactory.AcquireCard(match.Entry);
                if (card is null)
                {
                    continue;
                }

                string wsTitle = Loc.Instance[match.Entry.WorkspaceTitleKey];
                string breadcrumb = match.Entry.TabTitleKey is not null
                    ? $"{wsTitle}  ›  {Loc.Instance[match.Entry.TabTitleKey]}"
                    : wsTitle;

                SettingsSearchEntry captured = match.Entry;
                var openCmd = new RelayCommand(() => _navigateToSection(captured.WorkspaceId, captured.TabIndex));
                Results.Add(new SettingsSearchResultItem(captured, match.Score, breadcrumb, card, openCmd));
            }
        }

        OnPropertyChanged(nameof(HasResults));
        OnPropertyChanged(nameof(SubtitleText));
        OnPropertyChanged(nameof(EmptyDescriptionText));
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (!string.IsNullOrEmpty(_query))
        {
            UpdateQuery(_query);
        }
        else
        {
            OnPropertyChanged(nameof(SubtitleText));
            OnPropertyChanged(nameof(EmptyDescriptionText));
        }
    }

    public void Dispose()
    {
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
        foreach (SettingsSearchResultItem existing in Results)
        {
            FrameworkElement? elem = existing.CardElement;
            existing.CardElement = null;
            SettingsSearchCardFactory.DetachFromParent(elem);
        }

        Results.Clear();
        _cardFactory.Dispose();
    }
}
