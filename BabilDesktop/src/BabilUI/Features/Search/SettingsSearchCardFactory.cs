using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using BabilUI.Features.Appearance;
using BabilUI.Features.Dashboard;
using BabilUI.Features.Keybinds;
using BabilUI.Features.LunaHook;
using BabilUI.Features.Navigation;
using BabilUI.Features.Overlays;
using BabilUI.Features.Translation;
using BabilUI.Features.Upscale;
using BabilUI.Localization;

namespace BabilUI.Features.Search;

/// <summary>
/// Lazily instantiates hidden workspace backing views bound to live shell ViewModels and
/// extracts tagged interactive cards so search results render real controls without duplicating XAML.
/// </summary>
public sealed class SettingsSearchCardFactory : IDisposable
{
    private readonly MainShellViewModel _shell;
    private readonly Action<string, int> _navigateToSection;
    private readonly Dictionary<string, FrameworkElement> _backingViews = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, FrameworkElement> _cardCache = new(StringComparer.OrdinalIgnoreCase);
    private bool _disposed;

    public SettingsSearchCardFactory(MainShellViewModel shell, Action<string, int> navigateToSection)
    {
        _shell = shell ?? throw new ArgumentNullException(nameof(shell));
        _navigateToSection = navigateToSection ?? throw new ArgumentNullException(nameof(navigateToSection));
    }

    public FrameworkElement? AcquireCard(SettingsSearchEntry entry)
    {
        if (_disposed)
        {
            return null;
        }

        if (!_cardCache.TryGetValue(entry.CardId, out FrameworkElement? card))
        {
            if (string.Equals(entry.CardId, "logs.workspace", StringComparison.OrdinalIgnoreCase))
            {
                card = BuildLogsSummaryCard();
                _cardCache[entry.CardId] = card;
            }
            else
            {
                EnsureWorkspaceCardsIndexed(entry.WorkspaceId);
                _cardCache.TryGetValue(entry.CardId, out card);
            }
        }

        if (card is null)
        {
            return null;
        }

        DetachFromParent(card);
        card.Visibility = Visibility.Visible;
        card.Margin = new Thickness(0);
        card.HorizontalAlignment = HorizontalAlignment.Stretch;
        card.VerticalAlignment = VerticalAlignment.Top;
        return card;
    }

    public static void DetachFromParent(FrameworkElement? element)
    {
        if (element is null)
        {
            return;
        }

        DependencyObject? parent = element.Parent ?? LogicalTreeHelper.GetParent(element);
        switch (parent)
        {
            case Panel panel:
                panel.Children.Remove(element);
                break;
            case Decorator decorator when ReferenceEquals(decorator.Child, element):
                decorator.Child = null;
                break;
            case ContentControl cc when ReferenceEquals(cc.Content, element):
                cc.Content = null;
                break;
            case ContentPresenter cp when ReferenceEquals(cp.Content, element):
                cp.Content = null;
                break;
        }
    }

    private void EnsureWorkspaceCardsIndexed(string workspaceId)
    {
        if (_backingViews.ContainsKey(workspaceId))
        {
            return;
        }

        (FrameworkElement? view, object? viewModel) = CreateBackingView(workspaceId);
        if (view is null || viewModel is null)
        {
            return;
        }

        view.DataContext = viewModel;
        _backingViews[workspaceId] = view;

        // Collect tagged cards first before detaching so logical tree iteration stays stable.
        var discovered = new List<(string Id, FrameworkElement Element)>();
        CollectTaggedCards(view, discovered);

        foreach ((string id, FrameworkElement elem) in discovered)
        {
            DetachFromParent(elem);
            elem.DataContext = viewModel;
            elem.ClearValue(Grid.RowProperty);
            elem.ClearValue(Grid.ColumnProperty);
            elem.ClearValue(Grid.RowSpanProperty);
            elem.ClearValue(Grid.ColumnSpanProperty);
            _cardCache[id] = elem;
        }
    }

    private (FrameworkElement? View, object? ViewModel) CreateBackingView(string workspaceId) =>
        workspaceId.ToLowerInvariant() switch
        {
            "dashboard" => (new DashboardView(), _shell.Dashboard),
            "translation" => (new TranslationView(), _shell.Translation),
            "overlays" => (new OverlaysView(), _shell.Overlays),
            "lunahook" => (new LunaHookView(), _shell.LunaHook),
            "upscale" => (new UpscaleView(), _shell.Upscale),
            "keybinds" => (new KeybindsView(), _shell.Keybinds),
            "appearance" => (new AppearanceView(), _shell.Appearance),
            _ => (null, null),
        };

    private static void CollectTaggedCards(DependencyObject node, List<(string Id, FrameworkElement Element)> results)
    {
        if (node is FrameworkElement fe)
        {
            string cardId = SearchCard.GetId(fe);
            if (!string.IsNullOrWhiteSpace(cardId))
            {
                results.Add((cardId, fe));
                return;
            }
        }

        foreach (object child in LogicalTreeHelper.GetChildren(node))
        {
            if (child is DependencyObject dep)
            {
                CollectTaggedCards(dep, results);
            }
        }
    }

    private FrameworkElement BuildLogsSummaryCard()
    {
        var border = new Border();
        border.SetResourceReference(FrameworkElement.StyleProperty, "CardBorderStyle");

        var grid = new Grid();
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

        var left = new StackPanel { Margin = new Thickness(0, 0, 14, 0) };
        var title = new TextBlock { Margin = new Thickness(0, 0, 0, 6) };
        title.SetResourceReference(FrameworkElement.StyleProperty, "CardTitleTextStyle");
        title.SetBinding(TextBlock.TextProperty, new Binding("[logs_title]") { Source = Loc.Instance });

        var desc = new TextBlock { TextWrapping = TextWrapping.Wrap };
        desc.SetResourceReference(FrameworkElement.StyleProperty, "CaptionTextStyle");
        desc.SetBinding(TextBlock.TextProperty, new Binding("[search_card_logs_desc]") { Source = Loc.Instance });

        left.Children.Add(title);
        left.Children.Add(desc);
        Grid.SetColumn(left, 0);

        var openBtn = new Button
        {
            VerticalAlignment = VerticalAlignment.Center,
            Command = new BabilDesktop.Shared.Mvvm.RelayCommand(() => _navigateToSection("logs", 0)),
        };
        openBtn.SetResourceReference(FrameworkElement.StyleProperty, "PrimaryButtonStyle");
        openBtn.SetBinding(ContentControl.ContentProperty, new Binding("[search_card_logs_btn]") { Source = Loc.Instance });
        Grid.SetColumn(openBtn, 1);

        grid.Children.Add(left);
        grid.Children.Add(openBtn);
        border.Child = grid;
        return border;
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        foreach (FrameworkElement card in _cardCache.Values)
        {
            DetachFromParent(card);
            card.DataContext = null;
        }

        _cardCache.Clear();

        foreach (FrameworkElement view in _backingViews.Values)
        {
            view.DataContext = null;
        }

        _backingViews.Clear();
    }
}
