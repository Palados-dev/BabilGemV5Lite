using System.Windows;
using BabilDesktop.Shared.Ipc;
using BabilUI.Localization;

namespace BabilUI.Dialogs;

/// <summary>
/// Frameless modal displaying a profile's region minimap, assigned hotkeys, and macros.
/// </summary>
public partial class ProfileDetailsDialog : Window
{
    public ProfileDetailsDialog(
        ProfileDto profile,
        double screenWidth,
        double screenHeight,
        double screenOriginX = 0,
        double screenOriginY = 0)
    {
        ArgumentNullException.ThrowIfNull(profile);

        InitializeComponent();
        DialogWindowHelper.ConfigureModal(this);

        HeaderTitleLabel.Text = string.IsNullOrWhiteSpace(profile.Name) ? profile.Id : profile.Name;
        Title = HeaderTitleLabel.Text;

        RegionMinimap.ScreenOriginX = screenOriginX;
        RegionMinimap.ScreenOriginY = screenOriginY;
        RegionMinimap.ScreenWidth = Math.Max(1, screenWidth);
        RegionMinimap.ScreenHeight = Math.Max(1, screenHeight);

        if (profile.Region is { Length: 4 } r && r[2] > r[0] && r[3] > r[1])
        {
            int w = r[2] - r[0];
            int h = r[3] - r[1];
            RegionMinimap.RegionRect = new Rect(r[0], r[1], w, h);
            RegionCoordsLabel.Text = Loc.Instance.Format("region_set", ("x1", r[0]), ("y1", r[1]), ("x2", r[2]), ("y2", r[3]));
            RegionCoordsLabel.SetResourceReference(ForegroundProperty, "ThemeTextBrush");
            RegionSizeLabel.Text = Loc.Instance.Format("lbl_region_size_px", ("w", w), ("h", h));
            RegionSizeLabel.Visibility = Visibility.Visible;
        }
        else
        {
            RegionMinimap.RegionRect = Rect.Empty;
            RegionCoordsLabel.Text = Loc.Instance["region_not_set"];
            RegionCoordsLabel.SetResourceReference(ForegroundProperty, "ThemeRedBrush");
            RegionSizeLabel.Visibility = Visibility.Collapsed;
        }

        profile.Binds.TryGetValue("translate", out string? trKey);
        profile.Binds.TryGetValue("hide", out string? hideKey);
        profile.Binds.TryGetValue("activate", out string? actKey);
        BindTranslateLabel.Text = Loc.Instance.Format("mod_manual_translate", ("key", Loc.Instance.FormatKeyDisplayName(trKey)));
        BindHideLabel.Text = Loc.Instance.Format("mod_hide_overlay", ("key", Loc.Instance.FormatKeyDisplayName(hideKey)));
        BindActivateLabel.Text = Loc.Instance.Format("mod_toggle_active", ("key", Loc.Instance.FormatKeyDisplayName(actKey)));

        if (profile.Simulations.Count > 0)
        {
            MacrosList.ItemsSource = profile.Simulations
                .Select((s, idx) =>
                    $"{Loc.Instance.Format("lbl_macro_item", ("index", idx + 1))}:  {Loc.Instance.FormatKeyDisplayName(s.Trigger)}  ->  {Loc.Instance.FormatKeyDisplayName(s.Target)}")
                .ToList();
            NoMacrosLabel.Visibility = Visibility.Collapsed;
        }
        else
        {
            MacrosList.ItemsSource = null;
            NoMacrosLabel.Visibility = Visibility.Visible;
        }
    }

    public bool RenameRequested { get; private set; }
    public bool SelectRegionRequested { get; private set; }

    private void OnRenameClick(object sender, RoutedEventArgs e)
    {
        RenameRequested = true;
        DialogResult = true;
        Close();
    }

    private void OnSelectRegionClick(object sender, RoutedEventArgs e)
    {
        SelectRegionRequested = true;
        DialogResult = true;
        Close();
    }

    private void OnCloseClick(object sender, RoutedEventArgs e)
    {
        DialogResult = false;
        Close();
    }
}
