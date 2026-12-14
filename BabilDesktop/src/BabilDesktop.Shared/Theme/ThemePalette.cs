using System.Globalization;
using System.Windows;
using System.Windows.Media;

namespace BabilDesktop.Shared.Theme;

/// <summary>
/// Holds all 16 core Babil theme tokens plus customizable 2/3-stop gradient tokens and derived brushes.
/// </summary>
public sealed class ThemePalette
{
    public string Branch { get; init; } = "dark";
    public string Preset { get; init; } = "default_dark";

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
    public Color RedHover { get; init; } = Color.FromRgb(0xfc, 0xa5, 0xa5);

    // Multi-stop gradient & slider handle tokens.
    public Color GradientStart { get; init; }
    public Color GradientMid { get; init; }
    public Color GradientEnd { get; init; }
    public string GradientMode { get; init; } = "3stop";
    public double GradientAngle { get; init; }
    public Color SliderHandle { get; init; }
    public Color SliderHandleHover { get; init; }

    public bool IsLight => string.Equals(Branch, "light", StringComparison.OrdinalIgnoreCase);

    public Color EffectiveGradientStart => GradientStart.A > 0 ? GradientStart : Accent;
    public Color EffectiveGradientMid => GradientMid.A > 0 ? GradientMid : AccentHover;
    public Color EffectiveGradientEnd => GradientEnd.A > 0 ? GradientEnd : Cyan;
    public Color EffectiveSliderHandle => SliderHandle.A > 0 ? SliderHandle : EffectiveGradientEnd;
    public Color EffectiveSliderHandleHover => SliderHandleHover.A > 0 ? SliderHandleHover : Lighten(EffectiveSliderHandle, 0.22);
    public string NormalizedGradientMode => string.Equals(GradientMode, "2stop", StringComparison.OrdinalIgnoreCase) ? "2stop" : "3stop";
    public double NormalizedGradientAngle => NormalizeAngle(GradientAngle);

    public Color AccentDim => WithAlpha(Accent, 0.14);
    public Color AccentSubtle => WithAlpha(Accent, IsLight ? 0.10 : 0.16);
    public Color GreenDim => WithAlpha(Green, 0.15);
    public Color RedDim => WithAlpha(Red, 0.15);
    public Color YellowDim => WithAlpha(Yellow, 0.16);
    public Color CyanDim => WithAlpha(Cyan, 0.15);
    public Color Glow => WithAlpha(Accent, 0.08);
    public Color AccentForeground => GetLuminance(EffectiveGradientMid) > 0.62 ? Colors.Black : Colors.White;
    public Color TextHaloColor => GetLuminance(Text) > 0.50 ? Colors.Black : Colors.White;
    public Color ControlHover => IsLight ? WithAlpha(Text, 0.06) : WithAlpha(Colors.White, 0.07);
    public Color ScrollbarThumb => IsLight ? WithAlpha(TextMuted, 0.45) : WithAlpha(BorderLight, 0.85);
    public Color SliderTrack => IsLight ? Border : BorderLight;
    public Color TitleBarBg => Sidebar;

    public IReadOnlyDictionary<string, string> ToTokenDictionary() => new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
    {
        ["bg"] = ToHex(Bg),
        ["sidebar"] = ToHex(Sidebar),
        ["card"] = ToHex(Card),
        ["card_hover"] = ToHex(CardHover),
        ["border"] = ToHex(Border),
        ["border_light"] = ToHex(BorderLight),
        ["input_bg"] = ToHex(InputBg),
        ["accent"] = ToHex(Accent),
        ["accent_hover"] = ToHex(AccentHover),
        ["text"] = ToHex(Text),
        ["text_dim"] = ToHex(TextDim),
        ["text_muted"] = ToHex(TextMuted),
        ["green"] = ToHex(Green),
        ["red"] = ToHex(Red),
        ["yellow"] = ToHex(Yellow),
        ["cyan"] = ToHex(Cyan),
    };

    public Dictionary<string, string> ToFullCustomDictionary()
    {
        var map = new Dictionary<string, string>(ToTokenDictionary(), StringComparer.OrdinalIgnoreCase)
        {
            ["grad_start"] = ToHex(EffectiveGradientStart),
            ["grad_mid"] = ToHex(EffectiveGradientMid),
            ["grad_end"] = ToHex(EffectiveGradientEnd),
            ["grad_mode"] = NormalizedGradientMode,
            ["grad_angle"] = ((int)Math.Round(NormalizedGradientAngle)).ToString(CultureInfo.InvariantCulture),
            ["slider_handle"] = ToHex(EffectiveSliderHandle),
            ["slider_handle_hover"] = ToHex(EffectiveSliderHandleHover),
        };
        return map;
    }

    public Color GetTokenColor(string? tokenKey) => (tokenKey ?? string.Empty).Trim().ToLowerInvariant() switch
    {
        "bg" => Bg,
        "sidebar" => Sidebar,
        "card" => Card,
        "card_hover" => CardHover,
        "border" => Border,
        "border_light" => BorderLight,
        "input_bg" => InputBg,
        "accent" => Accent,
        "accent_hover" => AccentHover,
        "text" => Text,
        "text_dim" => TextDim,
        "text_muted" => TextMuted,
        "green" => Green,
        "red" => Red,
        "yellow" => Yellow,
        "cyan" => Cyan,
        "grad_start" => EffectiveGradientStart,
        "grad_mid" => EffectiveGradientMid,
        "grad_end" => EffectiveGradientEnd,
        "slider_handle" => EffectiveSliderHandle,
        "slider_handle_hover" => EffectiveSliderHandleHover,
        _ => Accent,
    };

    public ThemePalette WithTokenOverride(string tokenKey, Color color)
    {
        string key = tokenKey.Trim().ToLowerInvariant();
        return new ThemePalette
        {
            Branch = Branch,
            Preset = Branch == "light" ? "custom_light" : "custom_dark",
            Bg = key == "bg" ? color : Bg,
            Sidebar = key == "sidebar" ? color : Sidebar,
            Card = key == "card" ? color : Card,
            CardHover = key == "card_hover" ? color : CardHover,
            Border = key == "border" ? color : Border,
            BorderLight = key == "border_light" ? color : BorderLight,
            InputBg = key == "input_bg" ? color : InputBg,
            Accent = key == "accent" ? color : Accent,
            AccentHover = key == "accent_hover" ? color : AccentHover,
            Text = key == "text" ? color : Text,
            TextDim = key == "text_dim" ? color : TextDim,
            TextMuted = key == "text_muted" ? color : TextMuted,
            Green = key == "green" ? color : Green,
            Red = key == "red" ? color : Red,
            Yellow = key == "yellow" ? color : Yellow,
            Cyan = key == "cyan" ? color : Cyan,
            RedHover = RedHover,
            GradientStart = key == "grad_start" ? color : EffectiveGradientStart,
            GradientMid = key == "grad_mid" ? color : EffectiveGradientMid,
            GradientEnd = key == "grad_end" ? color : EffectiveGradientEnd,
            GradientMode = NormalizedGradientMode,
            GradientAngle = NormalizedGradientAngle,
            SliderHandle = key == "slider_handle" ? color : EffectiveSliderHandle,
            SliderHandleHover = key == "slider_handle_hover" ? color : EffectiveSliderHandleHover,
        };
    }

    public bool EqualsVisual(ThemePalette? other)
    {
        if (other is null)
        {
            return false;
        }

        return string.Equals(Branch, other.Branch, StringComparison.OrdinalIgnoreCase)
            && string.Equals(Preset, other.Preset, StringComparison.OrdinalIgnoreCase)
            && Bg == other.Bg
            && Sidebar == other.Sidebar
            && Card == other.Card
            && CardHover == other.CardHover
            && Border == other.Border
            && BorderLight == other.BorderLight
            && InputBg == other.InputBg
            && Accent == other.Accent
            && AccentHover == other.AccentHover
            && Text == other.Text
            && TextDim == other.TextDim
            && TextMuted == other.TextMuted
            && Green == other.Green
            && Red == other.Red
            && Yellow == other.Yellow
            && Cyan == other.Cyan
            && EffectiveGradientStart == other.EffectiveGradientStart
            && EffectiveGradientMid == other.EffectiveGradientMid
            && EffectiveGradientEnd == other.EffectiveGradientEnd
            && string.Equals(NormalizedGradientMode, other.NormalizedGradientMode, StringComparison.OrdinalIgnoreCase)
            && Math.Abs(NormalizedGradientAngle - other.NormalizedGradientAngle) < 0.01
            && EffectiveSliderHandle == other.EffectiveSliderHandle;
    }

    public static ThemePalette FromDictionary(
        string? branch,
        string? preset,
        IReadOnlyDictionary<string, string>? colors,
        ThemePalette? fallback = null)
    {
        string resolvedBranch = string.IsNullOrWhiteSpace(branch)
            ? (fallback?.Branch ?? "dark")
            : branch.Trim().ToLowerInvariant();
        ThemePalette baseFallback = fallback ?? ThemePresets.GetDefaultForBranch(resolvedBranch);
        string resolvedPreset = string.IsNullOrWhiteSpace(preset) ? baseFallback.Preset : preset.Trim();

        bool TryLookup(string key, out string? value)
        {
            value = null;
            if (colors is null)
            {
                return false;
            }

            if (colors.TryGetValue(key, out string? exact))
            {
                value = exact;
                return true;
            }

            foreach (KeyValuePair<string, string> kv in colors)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase))
                {
                    value = kv.Value;
                    return true;
                }
            }

            return false;
        }

        Color Resolve(string key, Color defaultColor) =>
            TryLookup(key, out string? raw) && TryParseHex(raw, out Color parsed) ? parsed : defaultColor;

        Color accent = Resolve("accent", baseFallback.Accent);
        Color accentHover = Resolve("accent_hover", baseFallback.AccentHover);
        Color cyan = Resolve("cyan", baseFallback.Cyan);

        Color fallbackStart = baseFallback.GradientStart.A > 0 ? baseFallback.GradientStart : accent;
        Color fallbackMid = baseFallback.GradientMid.A > 0 ? baseFallback.GradientMid : accentHover;
        Color fallbackEnd = baseFallback.GradientEnd.A > 0 ? baseFallback.GradientEnd : cyan;

        Color gradStart = Resolve("grad_start", fallbackStart);
        Color gradMid = Resolve("grad_mid", fallbackMid);
        Color gradEnd = Resolve("grad_end", fallbackEnd);

        string gradMode = baseFallback.NormalizedGradientMode;
        if (TryLookup("grad_mode", out string? rawMode) &&
            rawMode?.Trim().ToLowerInvariant() is "2stop" or "3stop")
        {
            gradMode = rawMode.Trim().ToLowerInvariant();
        }

        double gradAngle = baseFallback.NormalizedGradientAngle;
        if (TryLookup("grad_angle", out string? rawAngle) &&
            double.TryParse(rawAngle, NumberStyles.Float, CultureInfo.InvariantCulture, out double parsedAngle))
        {
            gradAngle = NormalizeAngle(parsedAngle);
        }

        Color fallbackHandle = baseFallback.SliderHandle.A > 0 ? baseFallback.SliderHandle : gradEnd;
        Color sliderHandle = Resolve("slider_handle", fallbackHandle);
        Color sliderHandleHover = Resolve("slider_handle_hover",
            baseFallback.SliderHandleHover.A > 0 ? baseFallback.SliderHandleHover : Lighten(sliderHandle, 0.22));

        return new ThemePalette
        {
            Branch = resolvedBranch,
            Preset = resolvedPreset,
            Bg = Resolve("bg", baseFallback.Bg),
            Sidebar = Resolve("sidebar", baseFallback.Sidebar),
            Card = Resolve("card", baseFallback.Card),
            CardHover = Resolve("card_hover", baseFallback.CardHover),
            Border = Resolve("border", baseFallback.Border),
            BorderLight = Resolve("border_light", baseFallback.BorderLight),
            InputBg = Resolve("input_bg", baseFallback.InputBg),
            Accent = accent,
            AccentHover = accentHover,
            Text = Resolve("text", baseFallback.Text),
            TextDim = Resolve("text_dim", baseFallback.TextDim),
            TextMuted = Resolve("text_muted", baseFallback.TextMuted),
            Green = Resolve("green", baseFallback.Green),
            Red = Resolve("red", baseFallback.Red),
            Yellow = Resolve("yellow", baseFallback.Yellow),
            Cyan = cyan,
            RedHover = Resolve("red_hover", baseFallback.RedHover),
            GradientStart = gradStart,
            GradientMid = gradMid,
            GradientEnd = gradEnd,
            GradientMode = gradMode,
            GradientAngle = gradAngle,
            SliderHandle = sliderHandle,
            SliderHandleHover = sliderHandleHover,
        };
    }

    public LinearGradientBrush CreateAccentGradientBrush(double? overrideAngle = null, double opacity = 1.0, bool brighten = false)
    {
        Color s = EffectiveGradientStart;
        Color m = EffectiveGradientMid;
        Color e = EffectiveGradientEnd;
        if (brighten)
        {
            s = Lighten(s, 0.14);
            m = Lighten(m, 0.14);
            e = Lighten(e, 0.14);
        }

        if (opacity < 0.999)
        {
            s = WithAlpha(s, opacity);
            m = WithAlpha(m, opacity);
            e = WithAlpha(e, opacity);
        }

        return CreateGradientBrush(s, m, e, NormalizedGradientMode, overrideAngle ?? NormalizedGradientAngle);
    }

    public static LinearGradientBrush CreateGradientBrush(
        Color start,
        Color mid,
        Color end,
        string mode,
        double angleDegrees)
    {
        (Point p1, Point p2) = ResolveGradientPoints(angleDegrees);
        var brush = new LinearGradientBrush { StartPoint = p1, EndPoint = p2 };
        brush.GradientStops.Add(new GradientStop(start, 0.0));
        if (!string.Equals(mode, "2stop", StringComparison.OrdinalIgnoreCase))
        {
            brush.GradientStops.Add(new GradientStop(mid, 0.5));
        }

        brush.GradientStops.Add(new GradientStop(end, 1.0));
        brush.Freeze();
        return brush;
    }

    /// <summary>
    /// Writes frozen SolidColorBrush, LinearGradientBrush, and Color entries into the target ResourceDictionary.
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
        SetBrush(resources, "ThemeAccentSubtleBrush", AccentSubtle);
        SetBrush(resources, "ThemeAccentFgBrush", AccentForeground);
        SetBrush(resources, "ThemeTextBrush", Text);
        SetBrush(resources, "ThemeTextDimBrush", TextDim);
        SetBrush(resources, "ThemeTextMutedBrush", TextMuted);
        SetBrush(resources, "ThemeGreenBrush", Green);
        SetBrush(resources, "ThemeGreenDimBrush", GreenDim);
        SetBrush(resources, "ThemeRedBrush", Red);
        SetBrush(resources, "ThemeRedDimBrush", RedDim);
        SetBrush(resources, "ThemeRedHoverBrush", RedHover);
        SetBrush(resources, "ThemeYellowBrush", Yellow);
        SetBrush(resources, "ThemeYellowDimBrush", YellowDim);
        SetBrush(resources, "ThemeCyanBrush", Cyan);
        SetBrush(resources, "ThemeCyanDimBrush", CyanDim);
        SetBrush(resources, "ThemeGlowBrush", Glow);
        SetBrush(resources, "ThemeTitleBarBrush", TitleBarBg);
        SetBrush(resources, "ThemeControlHoverBrush", ControlHover);
        SetBrush(resources, "ThemeScrollbarThumbBrush", ScrollbarThumb);
        SetBrush(resources, "ThemeSliderTrackBrush", SliderTrack);

        SetBrush(resources, "ThemeControlBarBgBrush", IsLight ? WithAlpha(Card, 0.96) : WithAlpha(Sidebar, 0.94));
        SetBrush(resources, "ThemePopupBgBrush", IsLight ? WithAlpha(Card, 0.98) : WithAlpha(Sidebar, 0.96));
        SetBrush(resources, "ThemeTextHaloBrush", WithAlpha(TextHaloColor, 0.82));

        // Multi-stop gradient & elevated surface brushes.
        resources["ThemeAccentGradientBrush"] = CreateAccentGradientBrush();
        resources["ThemeAccentGradientHoverBrush"] = CreateAccentGradientBrush(brighten: true);
        resources["ThemeSliderGradientBrush"] = CreateAccentGradientBrush(overrideAngle: 0.0);
        resources["ThemeHeaderGlowBrush"] = CreateAccentGradientBrush(overrideAngle: 0.0, opacity: 0.92);
        resources["ThemeAccentSubtleGradientBrush"] = CreateAccentGradientBrush(
            overrideAngle: NormalizedGradientAngle,
            opacity: IsLight ? 0.14 : 0.20);

        SetBrush(resources, "ThemeSliderHandleBrush", EffectiveSliderHandle);
        SetBrush(resources, "ThemeSliderHandleHoverBrush", EffectiveSliderHandleHover);

        // Theme-harmonized SafeZoneSlider indicators & screenshot format tag brushes.
        SetBrush(resources, "ThemeSafeZoneFillBrush",
            IsLight ? WithAlpha(Accent, 0.22) : WithAlpha(EffectiveGradientMid, 0.28));
        SetBrush(resources, "ThemeSafeZoneTickBrush",
            IsLight ? WithAlpha(Accent, 0.78) : WithAlpha(EffectiveGradientEnd, 0.85));

        SetBrush(resources, "ThemeFormatJpgBrush",
            IsLight ? Color.FromRgb(0xea, 0x58, 0x0c) : Color.FromRgb(0xfb, 0x92, 0x3c));
        SetBrush(resources, "ThemeFormatAvifBrush",
            IsLight ? Color.FromRgb(0xdc, 0x26, 0x26) : Color.FromRgb(0xf8, 0x71, 0x71));
        SetBrush(resources, "ThemeFormatPngBrush",
            IsLight ? Color.FromRgb(0x02, 0x84, 0xc7) : Color.FromRgb(0x38, 0xbd, 0xf8));
        SetBrush(resources, "ThemeFormatWebpBrush",
            IsLight ? Color.FromRgb(0x47, 0x5e, 0x7a) : Color.FromRgb(0x88, 0x9c, 0xb5));
        resources["ThemeFormatJxlBrush"] = CreateGradientBrush(
            IsLight ? Color.FromRgb(0xea, 0x58, 0x0c) : Color.FromRgb(0xfb, 0x92, 0x3c),
            Colors.Transparent,
            IsLight ? Color.FromRgb(0x16, 0xa3, 0x4a) : Color.FromRgb(0x34, 0xd3, 0x99),
            "2stop",
            0.0);

        Color cardTop = IsLight ? Lighten(Card, 0.02) : Lighten(Card, 0.05);
        Color cardBottom = Card;
        resources["ThemeCardGradientBrush"] = CreateGradientBrush(cardTop, cardTop, cardBottom, "2stop", 90.0);

        Color sideTop = IsLight ? Lighten(Sidebar, 0.03) : Lighten(Sidebar, 0.03);
        Color sideBottom = IsLight ? Darken(Sidebar, 0.03) : Darken(Sidebar, 0.12);
        resources["ThemeSidebarGradientBrush"] = CreateGradientBrush(sideTop, sideTop, sideBottom, "2stop", 90.0);

        resources["ThemeAccentColor"] = Accent;
        resources["ThemeCyanColor"] = Cyan;
        resources["ThemeBgColor"] = Bg;
        resources["ThemeCardColor"] = Card;
        resources["ThemeBorderColor"] = Border;
        resources["ThemeBorderLightColor"] = BorderLight;
        resources["ThemeTextColor"] = Text;
        resources["ThemeTextHaloColor"] = TextHaloColor;
        resources["ThemeSurfaceBaseColor"] = IsLight ? Card : Bg;
        resources["ThemeSurfaceEdgeColor"] = IsLight ? Bg : Sidebar;
        resources["ThemeGradientStartColor"] = EffectiveGradientStart;
        resources["ThemeGradientMidColor"] = EffectiveGradientMid;
        resources["ThemeGradientEndColor"] = EffectiveGradientEnd;
    }

    private static (Point Start, Point End) ResolveGradientPoints(double angleDegrees)
    {
        double norm = NormalizeAngle(angleDegrees);
        return norm switch
        {
            45.0 => (new Point(0, 0), new Point(1, 1)),
            90.0 => (new Point(0.5, 0), new Point(0.5, 1)),
            135.0 => (new Point(1, 0), new Point(0, 1)),
            _ => (new Point(0, 0.5), new Point(1, 0.5)),
        };
    }

    public static double NormalizeAngle(double angle)
    {
        double a = ((angle % 180) + 180) % 180;
        if (a < 22.5) return 0.0;
        if (a < 67.5) return 45.0;
        if (a < 112.5) return 90.0;
        return 135.0;
    }

    public static Color Lighten(Color color, double factor)
    {
        double f = Math.Clamp(factor, 0.0, 1.0);
        byte r = (byte)Math.Clamp(Math.Round(color.R + (255 - color.R) * f), 0, 255);
        byte g = (byte)Math.Clamp(Math.Round(color.G + (255 - color.G) * f), 0, 255);
        byte b = (byte)Math.Clamp(Math.Round(color.B + (255 - color.B) * f), 0, 255);
        return Color.FromArgb(color.A, r, g, b);
    }

    public static Color Darken(Color color, double factor)
    {
        double f = 1.0 - Math.Clamp(factor, 0.0, 1.0);
        byte r = (byte)Math.Clamp(Math.Round(color.R * f), 0, 255);
        byte g = (byte)Math.Clamp(Math.Round(color.G * f), 0, 255);
        byte b = (byte)Math.Clamp(Math.Round(color.B * f), 0, 255);
        return Color.FromArgb(color.A, r, g, b);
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

    public static string ToHex(Color color) => $"#{color.R:x2}{color.G:x2}{color.B:x2}";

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
        if (digits.Length == 3 &&
            TryHexNibble(digits[0], out byte r) &&
            TryHexNibble(digits[1], out byte g) &&
            TryHexNibble(digits[2], out byte b))
        {
            color = Color.FromRgb((byte)(r * 17), (byte)(g * 17), (byte)(b * 17));
            return true;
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
