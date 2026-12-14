using System.Windows.Media;

namespace BabilDesktop.Shared.Theme;

/// <summary>
/// Derives color-theory-harmonized surface, border, gradient, and accent tokens when editing a custom theme.
/// </summary>
public static class ColorHarmonyEngine
{
    /// <summary>
    /// Computes a full harmonized token map after modifying a single theme or gradient key.
    /// </summary>
    public static Dictionary<string, string> ApplyHarmony(
        string changedKey,
        Color newColor,
        IReadOnlyDictionary<string, string> currentColors,
        bool isLight)
    {
        var map = new Dictionary<string, string>(currentColors, StringComparer.OrdinalIgnoreCase);
        string key = (changedKey ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(key))
        {
            return map;
        }

        map[key] = ThemePalette.ToHex(newColor);

        switch (key)
        {
            case "accent":
                HarmonizeFromAccent(map, newColor, isLight);
                break;
            case "bg":
                HarmonizeFromBackground(map, newColor, isLight);
                break;
            case "card":
                HarmonizeFromCard(map, newColor, isLight);
                break;
            case "sidebar":
                Color sbBg = FromHsl(ToHsl(newColor).H, Math.Min(ToHsl(newColor).S, 0.36), isLight ? 0.93 : 0.065);
                map["bg"] = ThemePalette.ToHex(sbBg);
                break;
            case "border":
                map["border_light"] = ThemePalette.ToHex(isLight ? ThemePalette.Darken(newColor, 0.14) : ThemePalette.Lighten(newColor, 0.18));
                break;
            case "text":
                HarmonizeFromText(map, newColor);
                break;
            case "grad_start":
            case "grad_end":
                HarmonizeFromGradientEndpoint(map, isLight);
                break;
            case "grad_mid":
                map["accent"] = ThemePalette.ToHex(newColor);
                map["accent_hover"] = ThemePalette.ToHex(DeriveHoverAccent(newColor, isLight));
                break;
            case "slider_handle":
                map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(newColor, 0.22));
                break;
        }

        return map;
    }

    private static void HarmonizeFromAccent(Dictionary<string, string> map, Color accent, bool isLight)
    {
        (double h, double s, double l) = ToHsl(accent);
        Color accentHover = DeriveHoverAccent(accent, isLight);

        // Analogous 3-stop gradient anchored on the chosen accent hue without harsh opponent clashes.
        double startHue = NormalizeHue(h - 22.0);
        double endHue = NormalizeHue(h + 28.0);
        double gradSat = Math.Clamp(Math.Max(s, 0.45), 0.38, 0.92);

        Color gradStart = FromHsl(startHue, gradSat, isLight ? Math.Clamp(l - 0.06, 0.30, 0.50) : Math.Clamp(l - 0.04, 0.42, 0.62));
        Color gradEnd = FromHsl(endHue, gradSat, isLight ? Math.Clamp(l + 0.06, 0.36, 0.58) : Math.Clamp(l + 0.08, 0.50, 0.72));
        Color infoAccent = FromHsl(endHue, Math.Clamp(s * 0.85, 0.35, 0.82), isLight ? 0.38 : 0.74);

        map["accent_hover"] = ThemePalette.ToHex(accentHover);
        map["grad_start"] = ThemePalette.ToHex(gradStart);
        map["grad_mid"] = ThemePalette.ToHex(accent);
        map["grad_end"] = ThemePalette.ToHex(gradEnd);
        map["slider_handle"] = ThemePalette.ToHex(isLight ? accent : gradEnd);
        map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(isLight ? accent : gradEnd, 0.20));
        map["cyan"] = ThemePalette.ToHex(infoAccent);

        // Gently tint borders toward the accent hue so panels feel unified.
        double borderSat = Math.Clamp(s * 0.32, 0.08, 0.28);
        map["border"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.82 : 0.19));
        map["border_light"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.70 : 0.28));
    }

    private static void HarmonizeFromBackground(Dictionary<string, string> map, Color bg, bool isLight)
    {
        (double h, double s, double l) = ToHsl(bg);
        double tintSat = Math.Clamp(s, 0.0, 0.38);

        // Clamp lightness slightly away from pure white or pure black to preserve layered surface contrast.
        double baseL = isLight ? Math.Clamp(l, 0.86, 0.95) : Math.Clamp(l, 0.04, 0.14);
        Color safeBg = FromHsl(h, tintSat, baseL);
        Color sidebar = FromHsl(h, tintSat, isLight ? baseL - 0.045 : Math.Max(0.025, baseL - 0.025));
        Color card = FromHsl(h, tintSat * 0.88, isLight ? Math.Min(0.975, baseL + 0.035) : baseL + 0.038);
        Color cardHover = FromHsl(h, tintSat * 0.92, isLight ? baseL - 0.015 : baseL + 0.072);
        Color inputBg = FromHsl(h, tintSat, isLight ? baseL - 0.018 : Math.Max(0.035, baseL - 0.01));
        Color border = FromHsl(h, Math.Clamp(tintSat + 0.06, 0.08, 0.34), isLight ? baseL - 0.11 : baseL + 0.11);
        Color borderLight = FromHsl(h, Math.Clamp(tintSat + 0.08, 0.10, 0.38), isLight ? baseL - 0.21 : baseL + 0.19);

        Color text = FromHsl(h, Math.Min(tintSat, 0.22), isLight ? 0.13 : 0.92);
        Color textDim = FromHsl(h, Math.Min(tintSat, 0.20), isLight ? 0.33 : 0.70);
        Color textMuted = FromHsl(h, Math.Min(tintSat, 0.16), isLight ? 0.50 : 0.45);

        map["bg"] = ThemePalette.ToHex(safeBg);
        map["sidebar"] = ThemePalette.ToHex(sidebar);
        map["card"] = ThemePalette.ToHex(card);
        map["card_hover"] = ThemePalette.ToHex(cardHover);
        map["input_bg"] = ThemePalette.ToHex(inputBg);
        map["border"] = ThemePalette.ToHex(border);
        map["border_light"] = ThemePalette.ToHex(borderLight);
        map["text"] = ThemePalette.ToHex(text);
        map["text_dim"] = ThemePalette.ToHex(textDim);
        map["text_muted"] = ThemePalette.ToHex(textMuted);
    }

    private static void HarmonizeFromCard(Dictionary<string, string> map, Color card, bool isLight)
    {
        (double h, double s, double l) = ToHsl(card);
        double tintSat = Math.Clamp(s, 0.0, 0.36);
        double cardL = isLight ? Math.Clamp(l, 0.88, 0.975) : Math.Clamp(l, 0.06, 0.20);

        map["card"] = ThemePalette.ToHex(FromHsl(h, tintSat, cardL));
        map["card_hover"] = ThemePalette.ToHex(FromHsl(h, tintSat, isLight ? cardL - 0.04 : cardL + 0.04));
        map["input_bg"] = ThemePalette.ToHex(FromHsl(h, tintSat, isLight ? cardL - 0.035 : Math.Max(0.035, cardL - 0.03)));
        map["border"] = ThemePalette.ToHex(FromHsl(h, Math.Clamp(tintSat + 0.06, 0.08, 0.34), isLight ? cardL - 0.13 : cardL + 0.08));
        map["border_light"] = ThemePalette.ToHex(FromHsl(h, Math.Clamp(tintSat + 0.08, 0.10, 0.38), isLight ? cardL - 0.22 : cardL + 0.16));
    }

    private static void HarmonizeFromText(Dictionary<string, string> map, Color text)
    {
        (double h, double s, double l) = ToHsl(text);
        bool darkText = l < 0.5;
        map["text_dim"] = ThemePalette.ToHex(FromHsl(h, s * 0.85, darkText ? Math.Min(0.45, l + 0.20) : Math.Max(0.62, l - 0.22)));
        map["text_muted"] = ThemePalette.ToHex(FromHsl(h, s * 0.70, darkText ? Math.Min(0.58, l + 0.36) : Math.Max(0.40, l - 0.44)));
    }

    private static void HarmonizeFromGradientEndpoint(Dictionary<string, string> map, bool isLight)
    {
        if (!map.TryGetValue("grad_start", out string? rawStart) || !ThemePalette.TryParseHex(rawStart, out Color start))
        {
            return;
        }

        if (!map.TryGetValue("grad_end", out string? rawEnd) || !ThemePalette.TryParseHex(rawEnd, out Color end))
        {
            return;
        }

        (double h1, double s1, double l1) = ToHsl(start);
        (double h2, double s2, double l2) = ToHsl(end);

        // Shortest-arc circular hue interpolation avoids muddy center stops across red/violet wraps.
        double diff = ((h2 - h1 + 540.0) % 360.0) - 180.0;
        double midH = NormalizeHue(h1 + diff * 0.5);
        double midS = (s1 + s2) * 0.5;
        double midL = (l1 + l2) * 0.5;

        Color mid = FromHsl(midH, midS, midL);
        map["grad_mid"] = ThemePalette.ToHex(mid);
        map["accent"] = ThemePalette.ToHex(mid);
        map["accent_hover"] = ThemePalette.ToHex(DeriveHoverAccent(mid, isLight));
        map["slider_handle"] = ThemePalette.ToHex(isLight ? mid : end);
        map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(isLight ? mid : end, 0.20));
    }

    private static Color DeriveHoverAccent(Color accent, bool isLight)
    {
        (double h, double s, double l) = ToHsl(accent);
        return FromHsl(h, s, isLight ? Math.Max(0.24, l - 0.08) : Math.Min(0.80, l + 0.09));
    }

    private static double NormalizeHue(double hue)
    {
        double m = hue % 360.0;
        return m < 0 ? m + 360.0 : m;
    }

    public static (double H, double S, double L) ToHsl(Color c)
    {
        double r = c.R / 255.0;
        double g = c.G / 255.0;
        double b = c.B / 255.0;
        double max = Math.Max(r, Math.Max(g, b));
        double min = Math.Min(r, Math.Min(g, b));
        double l = (max + min) * 0.5;
        if (Math.Abs(max - min) < 1e-6)
        {
            return (0.0, 0.0, l);
        }

        double d = max - min;
        double s = l > 0.5 ? d / (2.0 - max - min) : d / (max + min);
        double h;
        if (Math.Abs(max - r) < 1e-6)
        {
            h = (g - b) / d + (g < b ? 6.0 : 0.0);
        }
        else if (Math.Abs(max - g) < 1e-6)
        {
            h = (b - r) / d + 2.0;
        }
        else
        {
            h = (r - g) / d + 4.0;
        }

        return (h * 60.0, s, l);
    }

    public static Color FromHsl(double h, double s, double l)
    {
        h = NormalizeHue(h);
        s = Math.Clamp(s, 0.0, 1.0);
        l = Math.Clamp(l, 0.0, 1.0);
        if (s < 1e-6)
        {
            byte v = (byte)Math.Round(l * 255.0);
            return Color.FromRgb(v, v, v);
        }

        double q = l < 0.5 ? l * (1.0 + s) : l + s - l * s;
        double p = 2.0 * l - q;
        double hk = h / 360.0;

        static double HueToChannel(double t, double pv, double qv)
        {
            if (t < 0) t += 1.0;
            if (t > 1) t -= 1.0;
            if (t < 1.0 / 6.0) return pv + (qv - pv) * 6.0 * t;
            if (t < 0.5) return qv;
            if (t < 2.0 / 3.0) return pv + (qv - pv) * (2.0 / 3.0 - t) * 6.0;
            return pv;
        }

        byte r = (byte)Math.Clamp(Math.Round(HueToChannel(hk + 1.0 / 3.0, p, q) * 255.0), 0, 255);
        byte g = (byte)Math.Clamp(Math.Round(HueToChannel(hk, p, q) * 255.0), 0, 255);
        byte b = (byte)Math.Clamp(Math.Round(HueToChannel(hk - 1.0 / 3.0, p, q) * 255.0), 0, 255);
        return Color.FromRgb(r, g, b);
    }
}
