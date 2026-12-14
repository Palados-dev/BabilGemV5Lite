using System.Globalization;
using System.Windows;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Theme;

namespace BabilUI.Services;

/// <summary>
/// Manages the active ThemePalette across Application.Current.Resources and open WindowChrome windows.
/// </summary>
public sealed class ThemeService
{
    public static ThemeService Instance { get; } = new();

    private Dictionary<string, string> _customDark = new(StringComparer.OrdinalIgnoreCase);
    private Dictionary<string, string> _customLight = new(StringComparer.OrdinalIgnoreCase);
    private List<SavedCustomTheme> _savedThemes = [];

    public ThemePalette CurrentPalette { get; private set; } = ThemePresets.GetDefaultForBranch("dark");
    public string Branch => CurrentPalette.Branch;
    public string PresetId => CurrentPalette.Preset;
    public IReadOnlyDictionary<string, string> CustomDarkColors => _customDark;
    public IReadOnlyDictionary<string, string> CustomLightColors => _customLight;
    public IReadOnlyList<SavedCustomTheme> SavedThemes => _savedThemes;

    public event EventHandler<ThemePalette>? ThemeChanged;

    public void SetSavedThemes(IEnumerable<SavedCustomTheme>? themes)
    {
        _savedThemes = themes is null
            ? []
            : themes.Select(t => t.Clone()).ToList();
    }

    public SavedCustomTheme? FindSavedTheme(string? presetId)
    {
        if (string.IsNullOrWhiteSpace(presetId))
        {
            return null;
        }

        return _savedThemes.FirstOrDefault(t => string.Equals(t.Id, presetId.Trim(), StringComparison.OrdinalIgnoreCase));
    }

    public ThemePalette ResolveEffectivePalette(
        string? branch,
        string? presetId,
        IReadOnlyDictionary<string, string>? customDark = null,
        IReadOnlyDictionary<string, string>? customLight = null)
    {
        if (FindSavedTheme(presetId) is { } saved)
        {
            string savedBranch = string.Equals(saved.Branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
            return ThemePalette.FromDictionary(savedBranch, saved.Id, saved.Colors, ThemePresets.GetDefaultForBranch(savedBranch));
        }

        string resolvedBranch = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
        IReadOnlyDictionary<string, string> overrides = resolvedBranch == "light"
            ? (customLight ?? _customLight)
            : (customDark ?? _customDark);
        return ThemePresets.Resolve(resolvedBranch, presetId, overrides);
    }

    public void ApplyTheme(
        string? branch,
        string? presetId,
        IReadOnlyDictionary<string, string>? customDark = null,
        IReadOnlyDictionary<string, string>? customLight = null,
        ResourceDictionary? targetResources = null)
    {
        if (customDark is not null)
        {
            _customDark = new Dictionary<string, string>(customDark, StringComparer.OrdinalIgnoreCase);
        }

        if (customLight is not null)
        {
            _customLight = new Dictionary<string, string>(customLight, StringComparer.OrdinalIgnoreCase);
        }

        ThemePalette palette = ResolveEffectivePalette(branch, presetId, _customDark, _customLight);
        ApplyPalette(palette, targetResources);
    }

    public void ApplyCustomColorsMapPreview(IReadOnlyDictionary<string, string> fullMap, ResourceDictionary? targetResources = null)
    {
        Dictionary<string, string> targetMap = EnsureCustomMapSeeded();
        foreach (KeyValuePair<string, string> kv in fullMap)
        {
            if (!string.IsNullOrWhiteSpace(kv.Key) && !string.IsNullOrWhiteSpace(kv.Value))
            {
                targetMap[kv.Key] = kv.Value;
            }
        }

        string customPreset = CurrentPalette.IsLight ? "custom_light" : "custom_dark";
        ThemePalette updated = ThemePresets.Resolve(CurrentPalette.Branch, customPreset, targetMap);
        ApplyPalette(updated, targetResources);
    }

    public void ApplyCustomTokenPreview(string tokenKey, string hexColor, ResourceDictionary? targetResources = null)
    {
        if (!ThemePalette.TryParseHex(hexColor, out System.Windows.Media.Color parsed))
        {
            return;
        }

        Dictionary<string, string> targetMap = EnsureCustomMapSeeded();
        targetMap[tokenKey] = ThemePalette.ToHex(parsed);

        if (string.Equals(tokenKey, "slider_handle", StringComparison.OrdinalIgnoreCase))
        {
            targetMap["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(parsed, 0.22));
        }

        string customPreset = CurrentPalette.IsLight ? "custom_light" : "custom_dark";
        ThemePalette updated = ThemePresets.Resolve(CurrentPalette.Branch, customPreset, targetMap);
        ApplyPalette(updated, targetResources);
    }

    public void ApplyCustomGradientPreview(
        string? gradStartHex = null,
        string? gradMidHex = null,
        string? gradEndHex = null,
        string? gradMode = null,
        double? gradAngle = null,
        string? handleHex = null,
        ResourceDictionary? targetResources = null)
    {
        Dictionary<string, string> targetMap = EnsureCustomMapSeeded();

        void TrySetHex(string key, string? hex)
        {
            if (!string.IsNullOrWhiteSpace(hex) && ThemePalette.TryParseHex(hex, out System.Windows.Media.Color c))
            {
                targetMap[key] = ThemePalette.ToHex(c);
            }
        }

        TrySetHex("grad_start", gradStartHex);
        TrySetHex("grad_mid", gradMidHex);
        TrySetHex("grad_end", gradEndHex);
        if (!string.IsNullOrWhiteSpace(handleHex) && ThemePalette.TryParseHex(handleHex, out System.Windows.Media.Color hc))
        {
            targetMap["slider_handle"] = ThemePalette.ToHex(hc);
            targetMap["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(hc, 0.22));
        }

        if (!string.IsNullOrWhiteSpace(gradMode))
        {
            targetMap["grad_mode"] = string.Equals(gradMode, "2stop", StringComparison.OrdinalIgnoreCase) ? "2stop" : "3stop";
        }

        if (gradAngle.HasValue)
        {
            double norm = ThemePalette.NormalizeAngle(gradAngle.Value);
            targetMap["grad_angle"] = ((int)Math.Round(norm)).ToString(CultureInfo.InvariantCulture);
        }

        string customPreset = CurrentPalette.IsLight ? "custom_light" : "custom_dark";
        ThemePalette updated = ThemePresets.Resolve(CurrentPalette.Branch, customPreset, targetMap);
        ApplyPalette(updated, targetResources);
    }

    private Dictionary<string, string> EnsureCustomMapSeeded()
    {
        Dictionary<string, string> targetMap = CurrentPalette.IsLight ? _customLight : _customDark;
        bool isAlreadyCustomPreset = CurrentPalette.Preset.StartsWith("custom_", StringComparison.OrdinalIgnoreCase);
        if (targetMap.Count == 0 || !isAlreadyCustomPreset)
        {
            // Seed custom overrides from all currently visible tokens + gradient metadata.
            foreach (KeyValuePair<string, string> kv in CurrentPalette.ToFullCustomDictionary())
            {
                targetMap[kv.Key] = kv.Value;
            }
        }
        else
        {
            foreach (KeyValuePair<string, string> kv in CurrentPalette.ToFullCustomDictionary())
            {
                targetMap.TryAdd(kv.Key, kv.Value);
            }
        }

        return targetMap;
    }

    public void RestoreCustomColorsSnapshot(string branch, IReadOnlyDictionary<string, string>? colors)
    {
        bool isLight = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase);
        var copy = colors is null
            ? new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            : new Dictionary<string, string>(colors, StringComparer.OrdinalIgnoreCase);
        if (isLight)
        {
            _customLight = copy;
        }
        else
        {
            _customDark = copy;
        }
    }

    public void ResetCustomColorsForBranch(string branch, ResourceDictionary? targetResources = null)
    {
        bool isLight = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase);
        if (isLight)
        {
            _customLight.Clear();
            ApplyTheme("light", "default_light", targetResources: targetResources);
        }
        else
        {
            _customDark.Clear();
            ApplyTheme("dark", "default_dark", targetResources: targetResources);
        }
    }

    public void ResetAllToFactoryDefault(ResourceDictionary? targetResources = null)
    {
        _customDark.Clear();
        _customLight.Clear();
        ApplyTheme("dark", "default_dark", targetResources: targetResources);
    }

    public void RevertPreview(ThemePalette snapshot, ResourceDictionary? targetResources = null)
    {
        ApplyPalette(snapshot, targetResources);
    }

    public void ApplyPalette(ThemePalette palette, ResourceDictionary? targetResources = null)
    {
        ArgumentNullException.ThrowIfNull(palette);
        CurrentPalette = palette;

        if (targetResources is null && Application.Current is { } app)
        {
            if (app.Dispatcher is { HasShutdownStarted: false } dispatcher && !dispatcher.CheckAccess())
            {
                dispatcher.BeginInvoke(() => ApplyPaletteToApp(palette, app));
            }
            else
            {
                ApplyPaletteToApp(palette, app);
            }
        }
        else if (targetResources is not null)
        {
            palette.ApplyToResources(targetResources);
            ThemeIconGenerator.ApplyToResources(palette, targetResources);
        }

        ThemeChanged?.Invoke(this, palette);
    }

    private static void ApplyPaletteToApp(ThemePalette palette, Application app)
    {
        palette.ApplyToResources(app.Resources);
        ThemeIconGenerator.ApplyToApplication(palette);
        foreach (Window win in app.Windows)
        {
            WindowChromeHelper.UpdateThemeAppearance(win, !palette.IsLight);
        }
    }
}
