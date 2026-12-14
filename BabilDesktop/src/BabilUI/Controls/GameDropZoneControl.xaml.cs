using System.ComponentModel;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using BabilDesktop.Shared.Interop;
using BabilUI.Localization;

namespace BabilUI.Controls;

/// <summary>
/// Drag-and-drop executable/shortcut target displaying native shell icon and architecture badge.
/// </summary>
public partial class GameDropZoneControl : UserControl
{
    public static readonly DependencyProperty SelectedPathProperty =
        DependencyProperty.Register(nameof(SelectedPath), typeof(string), typeof(GameDropZoneControl),
            new PropertyMetadata(string.Empty, OnPathOrArchChanged));

    public static readonly DependencyProperty ArchitectureProperty =
        DependencyProperty.Register(nameof(Architecture), typeof(string), typeof(GameDropZoneControl),
            new PropertyMetadata("x64", OnPathOrArchChanged));

    public GameDropZoneControl()
    {
        InitializeComponent();
        RefreshDisplay();
        PropertyChangedEventManager.AddHandler(Loc.Instance, OnLocPropertyChanged, string.Empty);
    }

    private void OnLocPropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (Dispatcher.CheckAccess())
        {
            RefreshDisplay();
        }
        else
        {
            Dispatcher.BeginInvoke(RefreshDisplay);
        }
    }

    public string SelectedPath
    {
        get => (string)GetValue(SelectedPathProperty);
        set => SetValue(SelectedPathProperty, value);
    }

    public string Architecture
    {
        get => (string)GetValue(ArchitectureProperty);
        set => SetValue(ArchitectureProperty, value);
    }

    public event EventHandler<string>? FileDropped;
    public event EventHandler? BrowseRequested;
    public event EventHandler? Cleared;

    private static void OnPathOrArchChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        if (d is GameDropZoneControl ctrl)
        {
            ctrl.RefreshDisplay();
        }
    }

    private void RefreshDisplay()
    {
        bool hasFile = !string.IsNullOrWhiteSpace(SelectedPath);
        if (!hasFile)
        {
            PathTitleLabel.Text = Loc.Instance["dropzone_hint"];
            PathSubLabel.Text = ".exe / .lnk";
            AppIconImage.Source = null;
            AppIconImage.Visibility = Visibility.Collapsed;
            FallbackIcon.Visibility = Visibility.Visible;
            ArchBadge.Visibility = Visibility.Collapsed;
            ClearButton.Visibility = Visibility.Collapsed;
            return;
        }

        PathTitleLabel.Text = Path.GetFileName(SelectedPath);
        PathSubLabel.Text = SelectedPath;
        ImageSource? icon = Win32ShellHelper.ExtractFileIcon(SelectedPath);
        if (icon is not null)
        {
            AppIconImage.Source = icon;
            AppIconImage.Visibility = Visibility.Visible;
            FallbackIcon.Visibility = Visibility.Collapsed;
        }
        else
        {
            AppIconImage.Visibility = Visibility.Collapsed;
            FallbackIcon.Visibility = Visibility.Visible;
        }

        ArchLabel.Text = (Architecture ?? "x64").ToUpperInvariant();
        ArchBadge.Visibility = Visibility.Visible;
        ClearButton.Visibility = Visibility.Visible;
    }

    private void OnDragOver(object sender, DragEventArgs e)
    {
        if (e.Data.GetDataPresent(DataFormats.FileDrop))
        {
            string[]? files = e.Data.GetData(DataFormats.FileDrop) as string[];
            bool valid = files?.Any(IsSupportedExecutable) == true;
            e.Effects = valid ? DragDropEffects.Copy : DragDropEffects.None;
        }
        else
        {
            e.Effects = DragDropEffects.None;
        }

        e.Handled = true;
    }

    private void OnDrop(object sender, DragEventArgs e)
    {
        if (!e.Data.GetDataPresent(DataFormats.FileDrop))
        {
            return;
        }

        string[]? files = e.Data.GetData(DataFormats.FileDrop) as string[];
        string? match = files?.FirstOrDefault(IsSupportedExecutable);
        if (!string.IsNullOrWhiteSpace(match))
        {
            SelectedPath = match;
            FileDropped?.Invoke(this, match);
        }
    }

    private void OnZoneClick(object sender, MouseButtonEventArgs e)
    {
        BrowseRequested?.Invoke(this, EventArgs.Empty);
    }

    private void OnClearClick(object sender, RoutedEventArgs e)
    {
        e.Handled = true;
        SelectedPath = string.Empty;
        Cleared?.Invoke(this, EventArgs.Empty);
    }

    private static bool IsSupportedExecutable(string? path)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            return false;
        }

        string ext = Path.GetExtension(path);
        return string.Equals(ext, ".exe", StringComparison.OrdinalIgnoreCase) ||
               string.Equals(ext, ".lnk", StringComparison.OrdinalIgnoreCase);
    }
}
