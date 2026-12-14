namespace BabilDesktop.Shared.Theme;

public sealed record GradientSpec(
    string StartHex,
    string MidHex,
    string EndHex,
    string Mode = "3stop",
    double Angle = 0.0,
    string? HandleHex = null,
    string? HandleHoverHex = null);

public sealed record GradientPresetInfo(
    string Id,
    string NameKey,
    GradientSpec Spec);

public sealed record ThemePresetInfo(
    string Branch,
    string PresetId,
    string NameKey,
    string DescKey,
    IReadOnlyDictionary<string, string> BaseColors,
    GradientSpec? Gradient = null);

/// <summary>
/// Exact C# catalog of all 20 Babil presets (10 dark + 10 light), 16 core tokens, and curated 2/3-stop gradients.
/// </summary>
public static class ThemePresets
{
    public static readonly IReadOnlyList<string> TokenKeys =
    [
        "bg", "sidebar", "card", "card_hover",
        "border", "border_light", "input_bg", "accent",
        "accent_hover", "text", "text_dim", "text_muted",
        "green", "red", "yellow", "cyan"
    ];

    public static readonly IReadOnlyList<string> GradientMetaKeys =
    [
        "grad_start", "grad_mid", "grad_end", "grad_mode", "grad_angle", "slider_handle", "slider_handle_hover"
    ];

    public static readonly IReadOnlyList<GradientPresetInfo> CuratedGradients =
    [
        new("cyber_violet",   "grad_preset_cyber_violet",   new("#7c5cfc", "#6366f1", "#38bdf8", "3stop", 0.0, "#38bdf8", "#7dd3fc")),
        new("ocean_pulse",    "grad_preset_ocean_pulse",    new("#4f46e5", "#0284c7", "#2dd4bf", "3stop", 0.0, "#2dd4bf", "#5eead4")),
        new("sunset_ember",   "grad_preset_sunset_ember",   new("#dc2626", "#f97316", "#fbbf24", "3stop", 0.0, "#fbbf24", "#fde68a")),
        new("emerald_aurora", "grad_preset_emerald_aurora", new("#0284c7", "#10b981", "#34d399", "3stop", 0.0, "#34d399", "#6ee7b7")),
        new("crimson_rose",   "grad_preset_crimson_rose",   new("#7c3aed", "#f43f5e", "#fb7185", "3stop", 0.0, "#fb7185", "#fecdd3")),
        new("royal_amethyst", "grad_preset_royal_amethyst", new("#6d28d9", "#9333ea", "#e879f9", "3stop", 0.0, "#e879f9", "#f5d0fe")),
        new("golden_amber",   "grad_preset_golden_amber",   new("#ea580c", "#f59e0b", "#fde047", "2stop", 0.0, "#fbbf24", "#fef08a")),
        new("arctic_frost",   "grad_preset_arctic_frost",   new("#2563eb", "#38bdf8", "#a5f3fc", "2stop", 0.0, "#38bdf8", "#bae6fd")),
    ];

    public static readonly IReadOnlyList<ThemePresetInfo> AllPresets =
    [
        // Dark Branch (10 presets)
        new("dark", "default_dark", "preset_default_dark", "preset_default_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#0f1117", ["sidebar"] = "#0a0d14", ["card"] = "#161b26", ["card_hover"] = "#1e2536",
            ["border"] = "#1e293b", ["border_light"] = "#2d3a4f", ["input_bg"] = "#0f1420", ["accent"] = "#7c5cfc",
            ["accent_hover"] = "#9678ff", ["text"] = "#e2e8f0", ["text_dim"] = "#94a3b8", ["text_muted"] = "#475569",
            ["green"] = "#34d399", ["red"] = "#f87171", ["yellow"] = "#fbbf24", ["cyan"] = "#5eead4"
        }, new("#7c5cfc", "#5b8def", "#38bdf8", "3stop", 0.0, "#38bdf8", "#7dd3fc")),

        new("dark", "oled_dark", "preset_oled_dark", "preset_oled_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#08090c", ["sidebar"] = "#050608", ["card"] = "#111318", ["card_hover"] = "#191c24",
            ["border"] = "#232732", ["border_light"] = "#343a4a", ["input_bg"] = "#0b0d12", ["accent"] = "#60a5fa",
            ["accent_hover"] = "#93c5fd", ["text"] = "#e8ecf4", ["text_dim"] = "#9aa4b6", ["text_muted"] = "#5d6678",
            ["green"] = "#34d399", ["red"] = "#f87171", ["yellow"] = "#facc15", ["cyan"] = "#7dd3fc"
        }, new("#3b82f6", "#60a5fa", "#93c5fd", "3stop", 0.0, "#7dd3fc", "#bae6fd")),

        new("dark", "orange_dark", "preset_orange_dark", "preset_orange_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#110d0b", ["sidebar"] = "#0b0807", ["card"] = "#1c1512", ["card_hover"] = "#271e19",
            ["border"] = "#382a22", ["border_light"] = "#523d31", ["input_bg"] = "#15100d", ["accent"] = "#f97316",
            ["accent_hover"] = "#fb923c", ["text"] = "#faefe3", ["text_dim"] = "#c9b5a3", ["text_muted"] = "#7d6858",
            ["green"] = "#4ade80", ["red"] = "#fb7185", ["yellow"] = "#fbbf24", ["cyan"] = "#fdba74"
        }, new("#dc2626", "#f97316", "#fbbf24", "3stop", 0.0, "#fb923c", "#fdba74")),

        new("dark", "emerald_dark", "preset_emerald_dark", "preset_emerald_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#0a1210", ["sidebar"] = "#070d0b", ["card"] = "#121e1b", ["card_hover"] = "#1a2a26",
            ["border"] = "#223832", ["border_light"] = "#315047", ["input_bg"] = "#0d1714", ["accent"] = "#10b981",
            ["accent_hover"] = "#34d399", ["text"] = "#e6f5ef", ["text_dim"] = "#9bc4b5", ["text_muted"] = "#587d70",
            ["green"] = "#34d399", ["red"] = "#f87171", ["yellow"] = "#e9c46a", ["cyan"] = "#5eead4"
        }, new("#059669", "#10b981", "#5eead4", "3stop", 0.0, "#34d399", "#6ee7b7")),

        new("dark", "ocean_dark", "preset_ocean_dark", "preset_ocean_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#0b1220", ["sidebar"] = "#070c16", ["card"] = "#121e33", ["card_hover"] = "#1a2a46",
            ["border"] = "#223659", ["border_light"] = "#304b7a", ["input_bg"] = "#0d1729", ["accent"] = "#0ea5e9",
            ["accent_hover"] = "#38bdf8", ["text"] = "#e8f3fc", ["text_dim"] = "#9ab8d6", ["text_muted"] = "#587596",
            ["green"] = "#2dd4bf", ["red"] = "#fb7185", ["yellow"] = "#fbbf24", ["cyan"] = "#67e8f9"
        }, new("#2563eb", "#0ea5e9", "#38bdf8", "3stop", 0.0, "#38bdf8", "#7dd3fc")),

        new("dark", "rose_dark", "preset_rose_dark", "preset_rose_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#130c15", ["sidebar"] = "#0c070e", ["card"] = "#1d1321", ["card_hover"] = "#291b2e",
            ["border"] = "#3a2542", ["border_light"] = "#54365e", ["input_bg"] = "#160e19", ["accent"] = "#f43f5e",
            ["accent_hover"] = "#fb7185", ["text"] = "#faeef2", ["text_dim"] = "#cbb0bc", ["text_muted"] = "#7f6270",
            ["green"] = "#4ade80", ["red"] = "#fb7185", ["yellow"] = "#fcd34d", ["cyan"] = "#f0abfc"
        }, new("#be185d", "#f43f5e", "#f9a8d4", "3stop", 0.0, "#fb7185", "#fda4af")),

        new("dark", "amber_dark", "preset_amber_dark", "preset_amber_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#130f0b", ["sidebar"] = "#0c0907", ["card"] = "#1f1913", ["card_hover"] = "#2b221a",
            ["border"] = "#3d3126", ["border_light"] = "#574636", ["input_bg"] = "#17120d", ["accent"] = "#f59e0b",
            ["accent_hover"] = "#fbbf24", ["text"] = "#f7eedc", ["text_dim"] = "#c9b99d", ["text_muted"] = "#7e6d56",
            ["green"] = "#84cc16", ["red"] = "#f87171", ["yellow"] = "#fbbf24", ["cyan"] = "#fcd34d"
        }, new("#b45309", "#f59e0b", "#fde68a", "3stop", 0.0, "#fbbf24", "#fde68a")),

        new("dark", "burgundy_dark", "preset_burgundy_dark", "preset_burgundy_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#12090c", ["sidebar"] = "#0b0507", ["card"] = "#1c0f14", ["card_hover"] = "#28161d",
            ["border"] = "#3c1e29", ["border_light"] = "#562b3b", ["input_bg"] = "#160b0f", ["accent"] = "#e11d48",
            ["accent_hover"] = "#fb7185", ["text"] = "#f6e7ec", ["text_dim"] = "#c59eab", ["text_muted"] = "#7a5562",
            ["green"] = "#34d399", ["red"] = "#fda4af", ["yellow"] = "#fbbf24", ["cyan"] = "#f9a8d4"
        }, new("#881337", "#e11d48", "#fb7185", "3stop", 0.0, "#fb7185", "#fda4af")),

        new("dark", "purple_dark", "preset_purple_dark", "preset_purple_dark_desc", new Dictionary<string, string>
        {
            ["bg"] = "#0f0a16", ["sidebar"] = "#0a0610", ["card"] = "#181124", ["card_hover"] = "#231934",
            ["border"] = "#31234a", ["border_light"] = "#473369", ["input_bg"] = "#120c1c", ["accent"] = "#8b5cf6",
            ["accent_hover"] = "#a78bfa", ["text"] = "#f0eafc", ["text_dim"] = "#b4a3d1", ["text_muted"] = "#6c5b8c",
            ["green"] = "#34d399", ["red"] = "#f87171", ["yellow"] = "#fbbf24", ["cyan"] = "#c4b5fd"
        }, new("#6d28d9", "#8b5cf6", "#c4b5fd", "3stop", 0.0, "#a78bfa", "#ddd6fe")),

        new("dark", "custom_dark", "preset_custom_dark", "preset_custom_dark_desc", new Dictionary<string, string>()),

        // Light Branch (10 presets — purple_light preserved untouched; others softened against #ffffff glare)
        new("light", "default_light", "preset_default_light", "preset_default_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#e9eef5", ["sidebar"] = "#dde4ef", ["card"] = "#f4f7fb", ["card_hover"] = "#ebf0f7",
            ["border"] = "#cbd5e1", ["border_light"] = "#a5b4c8", ["input_bg"] = "#eef2f8", ["accent"] = "#5b5fe6",
            ["accent_hover"] = "#464ad1", ["text"] = "#162033", ["text_dim"] = "#42526b", ["text_muted"] = "#6b7c93",
            ["green"] = "#0d8a5e", ["red"] = "#c92a3a", ["yellow"] = "#b86e00", ["cyan"] = "#0b7ea1"
        }, new("#4f46e5", "#5b7cfa", "#0b96b8", "3stop", 0.0, "#464ad1", "#5b7cfa")),

        new("light", "minimal_light", "preset_minimal_light", "preset_minimal_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#ecece9", ["sidebar"] = "#e3e3df", ["card"] = "#f5f5f2", ["card_hover"] = "#ededeb",
            ["border"] = "#d4d4cf", ["border_light"] = "#b8b8b0", ["input_bg"] = "#efefe9", ["accent"] = "#3b5bdb",
            ["accent_hover"] = "#2b4bc8", ["text"] = "#1c1d21", ["text_dim"] = "#4b4e57", ["text_muted"] = "#767a85",
            ["green"] = "#1b8a4b", ["red"] = "#c92a42", ["yellow"] = "#a87200", ["cyan"] = "#1971a8"
        }, new("#2b4bc8", "#3b5bdb", "#228be6", "3stop", 0.0, "#3b5bdb", "#4c6ef5")),

        new("light", "orange_light", "preset_orange_light", "preset_orange_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#f6ede2", ["sidebar"] = "#ede0cf", ["card"] = "#faf4ec", ["card_hover"] = "#f3e8da",
            ["border"] = "#e0ccb6", ["border_light"] = "#c9ae92", ["input_bg"] = "#f4eadc", ["accent"] = "#d95314",
            ["accent_hover"] = "#b8420c", ["text"] = "#2c1a0d", ["text_dim"] = "#5e422e", ["text_muted"] = "#8a6d57",
            ["green"] = "#227d43", ["red"] = "#c82c2c", ["yellow"] = "#a85e06", ["cyan"] = "#c46a10"
        }, new("#b8420c", "#d95314", "#e58e1a", "3stop", 0.0, "#d95314", "#ea6f28")),

        new("light", "emerald_light", "preset_emerald_light", "preset_emerald_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#e7f2ec", ["sidebar"] = "#daeae1", ["card"] = "#f2f8f4", ["card_hover"] = "#e7f2eb",
            ["border"] = "#bddbc9", ["border_light"] = "#96c4aa", ["input_bg"] = "#eaf4ee", ["accent"] = "#0f8a62",
            ["accent_hover"] = "#0a6e4e", ["text"] = "#0f3025", ["text_dim"] = "#32594a", ["text_muted"] = "#5b8272",
            ["green"] = "#0f8a62", ["red"] = "#c6303c", ["yellow"] = "#a86b08", ["cyan"] = "#0e7d78"
        }, new("#0a6e4e", "#0f8a62", "#14998b", "3stop", 0.0, "#0f8a62", "#17a577")),

        new("light", "ocean_light", "preset_ocean_light", "preset_ocean_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#e6f0f8", ["sidebar"] = "#d8e7f4", ["card"] = "#f2f7fc", ["card_hover"] = "#e7f1fa",
            ["border"] = "#bdd6eb", ["border_light"] = "#92bce0", ["input_bg"] = "#ebf3fa", ["accent"] = "#0c74b0",
            ["accent_hover"] = "#085c8f", ["text"] = "#102a42", ["text_dim"] = "#355470", ["text_muted"] = "#5d7c99",
            ["green"] = "#0e8565", ["red"] = "#c6303c", ["yellow"] = "#a86b08", ["cyan"] = "#0c74b0"
        }, new("#1d5bbf", "#0c74b0", "#0ea5b7", "3stop", 0.0, "#0c74b0", "#1492d4")),

        new("light", "rose_light", "preset_rose_light", "preset_rose_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#f6e9ec", ["sidebar"] = "#eedce1", ["card"] = "#fbf3f5", ["card_hover"] = "#f4e6ea",
            ["border"] = "#e3c4cc", ["border_light"] = "#cea0ad", ["input_bg"] = "#f5e8eb", ["accent"] = "#c92652",
            ["accent_hover"] = "#a61b41", ["text"] = "#381520", ["text_dim"] = "#6e3d4c", ["text_muted"] = "#996978",
            ["green"] = "#1b8255", ["red"] = "#c92652", ["yellow"] = "#a86b08", ["cyan"] = "#a83c72"
        }, new("#9d174d", "#c92652", "#e05a84", "3stop", 0.0, "#c92652", "#e1416c")),

        new("light", "amber_light", "preset_amber_light", "preset_amber_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#f5efe0", ["sidebar"] = "#ece3cc", ["card"] = "#faf6eb", ["card_hover"] = "#f2ead8",
            ["border"] = "#dfd1b0", ["border_light"] = "#c7b286", ["input_bg"] = "#f3ecdc", ["accent"] = "#b8660a",
            ["accent_hover"] = "#965006", ["text"] = "#2e1d0a", ["text_dim"] = "#61482c", ["text_muted"] = "#8c7253",
            ["green"] = "#2d7a36", ["red"] = "#c4322b", ["yellow"] = "#b8660a", ["cyan"] = "#9e5814"
        }, new("#965006", "#b8660a", "#d98c1c", "3stop", 0.0, "#b8660a", "#d97b14")),

        new("light", "burgundy_light", "preset_burgundy_light", "preset_burgundy_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#f5eaed", ["sidebar"] = "#ecdee2", ["card"] = "#faf3f5", ["card_hover"] = "#f2e5e9",
            ["border"] = "#dfc5cd", ["border_light"] = "#c8a2ae", ["input_bg"] = "#f2e4e8", ["accent"] = "#9f1b3f",
            ["accent_hover"] = "#821331", ["text"] = "#2d131a", ["text_dim"] = "#663f4a", ["text_muted"] = "#946c77",
            ["green"] = "#1b8255", ["red"] = "#c42838", ["yellow"] = "#a86b08", ["cyan"] = "#9f1b3f"
        }, new("#7a102e", "#9f1b3f", "#c93b60", "3stop", 0.0, "#9f1b3f", "#c22750")),

        new("light", "purple_light", "preset_purple_light", "preset_purple_light_desc", new Dictionary<string, string>
        {
            ["bg"] = "#f8f5fd", ["sidebar"] = "#f0eaf9", ["card"] = "#ffffff", ["card_hover"] = "#f3ecfc",
            ["border"] = "#dfd1f4", ["border_light"] = "#c8b0ea", ["input_bg"] = "#ede4f8", ["accent"] = "#6d28d9",
            ["accent_hover"] = "#7c3aed", ["text"] = "#1e1130", ["text_dim"] = "#584175", ["text_muted"] = "#8a75a6",
            ["green"] = "#059669", ["red"] = "#dc2626", ["yellow"] = "#d97706", ["cyan"] = "#7c3aed"
        }, new("#5b21b6", "#7c3aed", "#a855f7", "3stop", 0.0, "#7c3aed", "#9333ea")),

        new("light", "custom_light", "preset_custom_light", "preset_custom_light_desc", new Dictionary<string, string>()),
    ];

    private static readonly Dictionary<string, ThemePresetInfo> ById =
        AllPresets.ToDictionary(p => p.PresetId, StringComparer.OrdinalIgnoreCase);

    public static IReadOnlyList<ThemePresetInfo> GetByBranch(string branch)
    {
        string target = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
        return AllPresets.Where(p => string.Equals(p.Branch, target, StringComparison.OrdinalIgnoreCase)).ToList();
    }

    public static ThemePalette GetDefaultForBranch(string branch)
    {
        bool isLight = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase);
        ThemePresetInfo info = ById[isLight ? "default_light" : "default_dark"];
        return BuildFromPresetInfo(info, fallback: new ThemePalette());
    }

    public static ThemePalette Resolve(
        string? branch,
        string? presetId,
        IReadOnlyDictionary<string, string>? customOverrides = null)
    {
        string resolvedBranch = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase) ? "light" : "dark";
        ThemePalette branchDefault = GetDefaultForBranch(resolvedBranch);
        string resolvedPreset = string.IsNullOrWhiteSpace(presetId) ? branchDefault.Preset : presetId.Trim();

        if (resolvedPreset.StartsWith("custom_", StringComparison.OrdinalIgnoreCase))
        {
            return ThemePalette.FromDictionary(resolvedBranch, resolvedPreset, customOverrides, fallback: branchDefault);
        }

        if (ById.TryGetValue(resolvedPreset, out ThemePresetInfo? info) &&
            string.Equals(info.Branch, resolvedBranch, StringComparison.OrdinalIgnoreCase) &&
            info.BaseColors.Count > 0)
        {
            return BuildFromPresetInfo(info, fallback: branchDefault);
        }

        return branchDefault;
    }

    private static ThemePalette BuildFromPresetInfo(ThemePresetInfo info, ThemePalette fallback)
    {
        if (info.Gradient is null)
        {
            return ThemePalette.FromDictionary(info.Branch, info.PresetId, info.BaseColors, fallback: fallback);
        }

        var merged = new Dictionary<string, string>(info.BaseColors, StringComparer.OrdinalIgnoreCase)
        {
            ["grad_start"] = info.Gradient.StartHex,
            ["grad_mid"] = info.Gradient.MidHex,
            ["grad_end"] = info.Gradient.EndHex,
            ["grad_mode"] = info.Gradient.Mode,
            ["grad_angle"] = info.Gradient.Angle.ToString(System.Globalization.CultureInfo.InvariantCulture),
        };

        if (!string.IsNullOrWhiteSpace(info.Gradient.HandleHex))
        {
            merged["slider_handle"] = info.Gradient.HandleHex;
        }

        if (!string.IsNullOrWhiteSpace(info.Gradient.HandleHoverHex))
        {
            merged["slider_handle_hover"] = info.Gradient.HandleHoverHex;
        }

        return ThemePalette.FromDictionary(info.Branch, info.PresetId, merged, fallback: fallback);
    }
}
