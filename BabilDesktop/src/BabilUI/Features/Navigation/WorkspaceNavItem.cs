using BabilDesktop.Shared.Mvvm;
using BabilUI.Localization;

namespace BabilUI.Features.Navigation;

/// <summary>
/// Represents one grouped workspace entry and its localized sub-tabs in the shell sidebar.
/// </summary>
public sealed class WorkspaceNavItem : ObservableObject
{
    private string _title = string.Empty;
    private string _tooltip = string.Empty;
    private string _groupTitle = string.Empty;
    private int _selectedTabIndex;
    private IReadOnlyList<string> _tabTitles = [];

    public WorkspaceNavItem(
        string id,
        string groupKey,
        string titleKey,
        string tooltipKey,
        string iconResourceKey,
        IReadOnlyList<string> tabKeys,
        bool isFirstInGroup = false)
    {
        Id = id;
        GroupKey = groupKey;
        TitleKey = titleKey;
        TooltipKey = tooltipKey;
        IconResourceKey = iconResourceKey;
        TabKeys = tabKeys;
        IsFirstInGroup = isFirstInGroup;
        RefreshLocalizedStrings();
    }

    public string Id { get; }
    public string GroupKey { get; }
    public string TitleKey { get; }
    public string TooltipKey { get; }
    public string IconResourceKey { get; }
    public IReadOnlyList<string> TabKeys { get; }
    public bool IsFirstInGroup { get; }
    public bool HasTabs => TabKeys.Count > 0;

    public string Title
    {
        get => _title;
        private set => SetProperty(ref _title, value);
    }

    public string Tooltip
    {
        get => _tooltip;
        private set => SetProperty(ref _tooltip, value);
    }

    public string GroupTitle
    {
        get => _groupTitle;
        private set => SetProperty(ref _groupTitle, value);
    }

    public IReadOnlyList<string> TabTitles
    {
        get => _tabTitles;
        private set => SetProperty(ref _tabTitles, value);
    }

    public int SelectedTabIndex
    {
        get => _selectedTabIndex;
        set => SetProperty(ref _selectedTabIndex, Math.Max(0, value));
    }

    public void RefreshLocalizedStrings()
    {
        Title = Loc.Instance[TitleKey];
        Tooltip = Loc.Instance[TooltipKey];
        GroupTitle = Loc.Instance[GroupKey];
        TabTitles = TabKeys.Select(k => Loc.Instance[k]).ToList();
    }
}
