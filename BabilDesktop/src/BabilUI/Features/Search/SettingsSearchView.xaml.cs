using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;

namespace BabilUI.Features.Search;

public partial class SettingsSearchView : UserControl
{
    private SettingsSearchViewModel? _attachedVm;

    public SettingsSearchView()
    {
        InitializeComponent();
        DataContextChanged += OnDataContextChanged;
        Unloaded += OnUnloaded;
    }

    private void OnDataContextChanged(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (_attachedVm is not null)
        {
            _attachedVm.PropertyChanged -= OnVmPropertyChanged;
        }

        _attachedVm = e.NewValue as SettingsSearchViewModel;
        if (_attachedVm is not null)
        {
            _attachedVm.PropertyChanged += OnVmPropertyChanged;
        }
    }

    private void OnVmPropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(SettingsSearchViewModel.Query))
        {
            ResultsScrollViewer.ScrollToHome();
        }
    }

    private void OnUnloaded(object sender, RoutedEventArgs e)
    {
        if (_attachedVm is not null)
        {
            _attachedVm.PropertyChanged -= OnVmPropertyChanged;
            _attachedVm = null;
        }
    }
}
