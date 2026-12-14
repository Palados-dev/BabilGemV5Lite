using System.Collections.Specialized;
using System.Windows;
using System.Windows.Controls;

namespace BabilUI.Features.LunaHook;

/// <summary>
/// Interaction logic for LunaHook Studio workspace.
/// </summary>
public partial class LunaHookView : UserControl
{
    private LunaHookViewModel? _attachedVm;

    public LunaHookView()
    {
        InitializeComponent();
        DataContextChanged += OnViewDataContextChanged;
        Loaded += OnViewLoaded;
        Unloaded += OnViewUnloaded;

        GameDropZone.FileDropped += async (_, path) =>
        {
            if (DataContext is LunaHookViewModel vm)
            {
                await vm.HandleDroppedFileAsync(path);
            }
        };

        GameDropZone.BrowseRequested += (_, _) =>
        {
            if (DataContext is LunaHookViewModel vm)
            {
                vm.BrowseGameCommand.Execute(null);
            }
        };

        GameDropZone.Cleared += (_, _) =>
        {
            if (DataContext is LunaHookViewModel vm)
            {
                vm.ClearSelectedGame();
            }
        };
    }

    private void OnViewLoaded(object sender, RoutedEventArgs e)
    {
        AttachStreamListeners(DataContext as LunaHookViewModel);
    }

    private void OnViewUnloaded(object sender, RoutedEventArgs e)
    {
        DetachStreamListeners();
    }

    private void OnViewDataContextChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        DetachStreamListeners();
        if (IsLoaded)
        {
            AttachStreamListeners(e.NewValue as LunaHookViewModel);
        }
    }

    private void AttachStreamListeners(LunaHookViewModel? vm)
    {
        if (vm is null || ReferenceEquals(_attachedVm, vm))
        {
            return;
        }

        _attachedVm = vm;
        vm.RawStreamItems.CollectionChanged += OnRawStreamCollectionChanged;
        vm.Stage1StreamItems.CollectionChanged += OnStage1StreamCollectionChanged;
        vm.Stage2StreamItems.CollectionChanged += OnStage2StreamCollectionChanged;
    }

    private void DetachStreamListeners()
    {
        if (_attachedVm is null)
        {
            return;
        }

        _attachedVm.RawStreamItems.CollectionChanged -= OnRawStreamCollectionChanged;
        _attachedVm.Stage1StreamItems.CollectionChanged -= OnStage1StreamCollectionChanged;
        _attachedVm.Stage2StreamItems.CollectionChanged -= OnStage2StreamCollectionChanged;
        _attachedVm = null;
    }

    private void OnRawStreamCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        ScrollColumnToEnd(RawStreamList, e);

    private void OnStage1StreamCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        ScrollColumnToEnd(Stage1StreamList, e);

    private void OnStage2StreamCollectionChanged(object? sender, NotifyCollectionChangedEventArgs e) =>
        ScrollColumnToEnd(Stage2StreamList, e);

    private void ScrollColumnToEnd(ListBox listBox, NotifyCollectionChangedEventArgs e)
    {
        if (_attachedVm?.AutoScrollEnabled != true)
        {
            return;
        }

        if (e.Action is NotifyCollectionChangedAction.Add or NotifyCollectionChangedAction.Reset && listBox.Items.Count > 0)
        {
            listBox.ScrollIntoView(listBox.Items[^1]);
        }
    }

    private void OnCopyStreamLineClick(object sender, RoutedEventArgs e)
    {
        if (DataContext is LunaHookViewModel vm && sender is FrameworkElement { Tag: LunaHookStreamLineItem item })
        {
            vm.CopyLineText(item);
        }
    }

    private void OnOpenRawHistoryClick(object sender, RoutedEventArgs e) =>
        (DataContext as LunaHookViewModel)?.OpenColumnHistoryModal("raw");

    private void OnOpenStage1HistoryClick(object sender, RoutedEventArgs e) =>
        (DataContext as LunaHookViewModel)?.OpenColumnHistoryModal("s1");

    private void OnOpenStage2HistoryClick(object sender, RoutedEventArgs e) =>
        (DataContext as LunaHookViewModel)?.OpenColumnHistoryModal("s2");
}
