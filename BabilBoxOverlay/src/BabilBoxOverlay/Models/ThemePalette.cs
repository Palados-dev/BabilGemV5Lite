using System.Globalization;
using System.Windows;
using System.Windows.Media;

namespace BabilBoxOverlay.Models;

/// <summary>
/// Maps all 16 theme.py hex tokens and derived accent/contrast values into frozen WPF resources.
/// </summary>
public sealed class ThemePalette
{
    public string Branch { get; init; } = "dark";
    public string Preset { get; init; } = "oled_dark";

    public Color Bg { get; init; }
    public Color Sidebar { get; init; }
    public Color Card { get; init; }
    public Color CardHover { get; init; }
    public Color Border { get; init; }
    public Color BorderLight { get; init; }
    public Color InputBg { get; init; }
    public Color Accent { get; init; }
    public Color AccentHover { get; init; }
    public Color Text { get; init; }
    public Color TextDim { get; init; }
    public Color TextMuted { get; init; }
    public Color Green { get; init; }
    public Color Red { get; init; }
    public Color Yellow { get; init; }
    public Color Cyan { get; init; }
    public Color RedHover { get; init; }

    public Color AccentDim => WithAlpha(Accent, 0.14);
    public Color GreenDim => WithAlpha(Green, 0.15);
    public Color Glow => WithAlpha(Accent, 0.08);
    public Color AccentForeground => GetLuminance(Accent) > 0.60 ? Colors.Black : Colors.White;
    public Color TextHaloColor => GetLuminance(Text) > 0.50 ? Colors.Black : Colors.White;
    public bool IsLight => string.Equals(Branch, "light", StringComparison.OrdinalIgnoreCase);

    public static ThemePalette CreateOledDarkDefault() => new()
    {
        Branch = "dark",
        Preset = "oled_dark",
        Bg = ParseHex("#000000"),
        Sidebar = ParseHex("#080808"),
        Card = ParseHex("#121212"),
        CardHover = ParseHex("#1c1c1c"),
        Border = ParseHex("#242424"),
        BorderLight = ParseHex("#3a3a3a"),
        InputBg = ParseHex("#0a0a0a"),
        Accent = ParseHex("#38bdf8"),
        AccentHover = ParseHex("#7dd3fc"),
        Text = ParseHex("#f8fafc"),
        TextDim = ParseHex("#94a3b8"),
        TextMuted = ParseHex("#64748b"),
        Green = ParseHex("#22c55e"),
        Red = ParseHex("#ef4444"),
        Yellow = ParseHex("#eab308"),
        Cyan = ParseHex("#38bdf8"),
        RedHover = ParseHex("#fca5a5")
    };

    public static ThemePalette CreateDefaultLight() => new()
    {
        Branch = "light",
        Preset = "default_light",
        Bg = ParseHex("#f1f5f9"),
        Sidebar = ParseHex("#e2e8f0"),
        Card = ParseHex("#ffffff"),
        CardHover = ParseHex("#f8fafc"),
        Border = ParseHex("#cbd5e1"),
        BorderLight = ParseHex("#94a3b8"),
        InputBg = ParseHex("#f8fafc"),
        Accent = ParseHex("#6366f1"),
        AccentHover = ParseHex("#4f46e5"),
        Text = ParseHex("#0f172a"),
        TextDim = ParseHex("#334155"),
        TextMuted = ParseHex("#64748b"),
        Green = ParseHex("#059669"),
        Red = ParseHex("#dc2626"),
        Yellow = ParseHex("#d97706"),
        Cyan = ParseHex("#0891b2"),
        RedHover = ParseHex("#fca5a5")
    };

    public static ThemePalette CreatePreset(string? preset)
    {
        if (!string.IsNullOrWhiteSpace(preset) &&
            preset.Trim().Contains("light", StringComparison.OrdinalIgnoreCase))
        {
            return CreateDefaultLight();
        }

        return CreateOledDarkDefault();
    }

    /// <summary>
    /// Parses inbound set_theme colors while safely ignoring non-hex derived CSS strings
    /// injected by Python's theme.get_colors() (e.g., rgba(...) and slider_grad).
    /// </summary>
    public static ThemePalette FromDictionary(
        string? branch,
        string? preset,
        IReadOnlyDictionary<string, string>? colors)
    {
        ThemePalette fallback = string.Equals(branch, "light", StringComparison.OrdinalIgnoreCase)
            ? CreateDefaultLight()
            : CreatePreset(preset);

        string resolvedBranch = string.IsNullOrWhiteSpace(branch) ? fallback.Branch : branch.Trim().ToLowerInvariant();
        string resolvedPreset = string.IsNullOrWhiteSpace(preset) ? fallback.Preset : preset.Trim();

        Color Resolve(string key, Color defaultColor)
        {
            if (colors is null)
            {
                return defaultColor;
            }

            foreach (KeyValuePair<string, string> kv in colors)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase))
                {
                    return TryParseHex(kv.Value, out Color parsed) ? parsed : defaultColor;
                }
            }

            return defaultColor;
        }

        return new ThemePalette
        {
            Branch = resolvedBranch,
            Preset = resolvedPreset,
            Bg = Resolve("bg", fallback.Bg),
            Sidebar = Resolve("sidebar", fallback.Sidebar),
            Card = Resolve("card", fallback.Card),
            CardHover = Resolve("card_hover", fallback.CardHover),
            Border = Resolve("border", fallback.Border),
            BorderLight = Resolve("border_light", fallback.BorderLight),
            InputBg = Resolve("input_bg", fallback.InputBg),
            Accent = Resolve("accent", fallback.Accent),
            AccentHover = Resolve("accent_hover", fallback.AccentHover),
            Text = Resolve("text", fallback.Text),
            TextDim = Resolve("text_dim", fallback.TextDim),
            TextMuted = Resolve("text_muted", fallback.TextMuted),
            Green = Resolve("green", fallback.Green),
            Red = Resolve("red", fallback.Red),
            Yellow = Resolve("yellow", fallback.Yellow),
            Cyan = Resolve("cyan", fallback.Cyan),
            RedHover = Resolve("red_hover", fallback.RedHover)
        };
    }

    /// <summary>
    /// Updates DynamicResource brush and color entries so all open windows re-skin atomically.
    /// </summary>
    public void ApplyToResources(ResourceDictionary resources)
    {
        SetBrush(resources, "ThemeBgBrush", Bg);
        SetBrush(resources, "ThemeSidebarBrush", Sidebar);
        SetBrush(resources, "ThemeCardBrush", Card);
        SetBrush(resources, "ThemeCardHoverBrush", CardHover);
        SetBrush(resources, "ThemeBorderBrush", Border);
        SetBrush(resources, "ThemeBorderLightBrush", BorderLight);
        SetBrush(resources, "ThemeInputBgBrush", InputBg);
        SetBrush(resources, "ThemeAccentBrush", Accent);
        SetBrush(resources, "ThemeAccentHoverBrush", AccentHover);
        SetBrush(resources, "ThemeAccentDimBrush", AccentDim);
        SetBrush(resources, "ThemeAccentFgBrush", AccentForeground);
        SetBrush(resources, "ThemeTextBrush", Text);
        SetBrush(resources, "ThemeTextDimBrush", TextDim);
        SetBrush(resources, "ThemeTextMutedBrush", TextMuted);
        SetBrush(resources, "ThemeGreenBrush", Green);
        SetBrush(resources, "ThemeGreenDimBrush", GreenDim);
        SetBrush(resources, "ThemeRedBrush", Red);
        SetBrush(resources, "ThemeRedHoverBrush", RedHover);
        SetBrush(resources, "ThemeYellowBrush", Yellow);
        SetBrush(resources, "ThemeCyanBrush", Cyan);
        SetBrush(resources, "ThemeGlowBrush", Glow);

        Color barBg = IsLight ? WithAlpha(Card, 0.96) : WithAlpha(Sidebar, 0.94);
        SetBrush(resources, "ThemeControlBarBgBrush", barBg);
        SetBrush(resources, "ThemePopupBgBrush", IsLight ? WithAlpha(Card, 0.98) : WithAlpha(Sidebar, 0.96));
        SetBrush(resources, "ThemeTextHaloBrush", WithAlpha(TextHaloColor, 0.82));

        resources["ThemeAccentColor"] = Accent;
        resources["ThemeCyanColor"] = Cyan;
        resources["ThemeTextHaloColor"] = TextHaloColor;
        resources["ThemeSurfaceBaseColor"] = IsLight ? Card : Bg;
        resources["ThemeSurfaceEdgeColor"] = IsLight ? Bg : Sidebar;
        resources["ThemeCardColor"] = Card;
        resources["ThemeBorderColor"] = Border;
        resources["ThemeBorderLightColor"] = BorderLight;
    }

    private static void SetBrush(ResourceDictionary resources, string key, Color color)
    {
        var brush = new SolidColorBrush(color);
        brush.Freeze();
        resources[key] = brush;
    }

    public static Color ParseHex(string hex)
    {
        if (!TryParseHex(hex, out Color color))
        {
            throw new FormatException($"Invalid hex color '{hex}'.");
        }

        return color;
    }

    public static bool TryParseHex(string? raw, out Color color)
    {
        color = default;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string s = raw.Trim();
        if (!s.StartsWith('#'))
        {
            return false;
        }

        string digits = s[1..];
        if (digits.Length == 3)
        {
            if (TryHexNibble(digits[0], out byte r) &&
                TryHexNibble(digits[1], out byte g) &&
                TryHexNibble(digits[2], out byte b))
            {
                color = Color.FromRgb((byte)(r * 17), (byte)(g * 17), (byte)(b * 17));
                return true;
            }

            return false;
        }

        if (digits.Length == 6 && uint.TryParse(digits, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out uint rgb))
        {
            color = Color.FromRgb((byte)((rgb >> 16) & 0xFF), (byte)((rgb >> 8) & 0xFF), (byte)(rgb & 0xFF));
            return true;
        }

        if (digits.Length == 8 && uint.TryParse(digits, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out uint argb))
        {
            color = Color.FromArgb(
                (byte)((argb >> 24) & 0xFF),
                (byte)((argb >> 16) & 0xFF),
                (byte)((argb >> 8) & 0xFF),
                (byte)(argb & 0xFF));
            return true;
        }

        return false;
    }

    private static bool TryHexNibble(char c, out byte value)
    {
        if (c is >= '0' and <= '9')
        {
            value = (byte)(c - '0');
            return true;
        }

        if (c is >= 'a' and <= 'f')
        {
            value = (byte)(10 + c - 'a');
            return true;
        }

        if (c is >= 'A' and <= 'F')
        {
            value = (byte)(10 + c - 'A');
            return true;
        }

        value = 0;
        return false;
    }

    public static Color WithAlpha(Color color, double alphaNormalized)
    {
        byte a = (byte)Math.Clamp(Math.Round(alphaNormalized * 255.0), 0, 255);
        return Color.FromArgb(a, color.R, color.G, color.B);
    }

    public static double GetLuminance(Color color) =>
        (0.299 * color.R + 0.587 * color.G + 0.114 * color.B) / 255.0;
}
