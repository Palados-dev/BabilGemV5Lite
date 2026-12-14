using System.Collections.Specialized;
using System.Windows.Controls;

namespace BabilUI.Features.Dashboard;

public partial class DashboardView : UserControl
{
    public DashboardView()
    {
        InitializeComponent();
        Loaded += (_, _) => HookLogAutoScroll();
    }

    private void HookLogAutoScroll()
    {
        if (DataContext is DashboardViewModel vm)
        {
            ((INotifyCollectionChanged)vm.RecentLogs).CollectionChanged -= OnRecentLogsChanged;
            ((INotifyCollectionChanged)vm.RecentLogs).CollectionChanged += OnRecentLogsChanged;
            ScrollToBottom();
        }
    }

    private void OnRecentLogsChanged(object? sender, NotifyCollectionChangedEventArgs e) => ScrollToBottom();

    private void ScrollToBottom()
    {
        if (RecentLogsList.Items.Count > 0)
        {
            RecentLogsList.ScrollIntoView(RecentLogsList.Items[^1]);
        }
    }
}
