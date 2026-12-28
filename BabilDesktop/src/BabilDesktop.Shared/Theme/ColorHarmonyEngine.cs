using System.Globalization;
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
                (double sbH, double sbS, double sbL) = ToHsl(newColor);
                double safeSbL = isLight ? Math.Clamp(sbL, 0.815, 0.905) : Math.Clamp(sbL, 0.025, 0.115);
                Color safeSidebar = FromHsl(sbH, Math.Min(sbS, 0.38), safeSbL);
                Color sbBg = FromHsl(sbH, Math.Min(sbS, 0.36), isLight ? Math.Clamp(safeSbL + 0.045, 0.86, 0.95) : Math.Clamp(safeSbL + 0.025, 0.04, 0.14));
                HarmonizeFromBackground(map, sbBg, isLight);
                map["sidebar"] = ThemePalette.ToHex(safeSidebar);
                break;
            case "border":
                map["border_light"] = ThemePalette.ToHex(isLight ? ThemePalette.Darken(newColor, 0.14) : ThemePalette.Lighten(newColor, 0.18));
                break;
            case "text":
                HarmonizeFromText(map, newColor);
                break;
            case "grad_start":
                HarmonizeFromGradientStop(map, newColor, isStart: true, isLight: isLight);
                break;
            case "grad_end":
                HarmonizeFromGradientStop(map, newColor, isStart: false, isLight: isLight);
                break;
            case "grad_mid":
                map["accent"] = ThemePalette.ToHex(newColor);
                HarmonizeFromAccent(map, newColor, isLight);
                break;
            case "slider_handle":
                HarmonizeFromAccent(map, newColor, isLight);
                map["slider_handle"] = ThemePalette.ToHex(newColor);
                map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(newColor, 0.22));
                break;
        }

        return map;
    }

    /// <summary>
    /// Applies a curated gradient preset while harmonizing accent, border, and surface tones around it.
    /// </summary>
    public static Dictionary<string, string> ApplyGradientPresetHarmony(
        GradientSpec spec,
        IReadOnlyDictionary<string, string> currentColors,
        bool isLight)
    {
        ArgumentNullException.ThrowIfNull(spec);
        var map = new Dictionary<string, string>(currentColors, StringComparer.OrdinalIgnoreCase);

        bool hasStart = ThemePalette.TryParseHex(spec.StartHex, out Color start);
        bool hasMid = ThemePalette.TryParseHex(spec.MidHex, out Color mid);
        bool hasEnd = ThemePalette.TryParseHex(spec.EndHex, out Color end);

        string mode = string.Equals(spec.Mode, "2stop", StringComparison.OrdinalIgnoreCase) ? "2stop" : "3stop";
        string handleHex = !string.IsNullOrWhiteSpace(spec.HandleHex) ? spec.HandleHex! : spec.EndHex;
        string handleHoverHex = !string.IsNullOrWhiteSpace(spec.HandleHoverHex)
            ? spec.HandleHoverHex!
            : (ThemePalette.TryParseHex(handleHex, out Color hCol)
                ? ThemePalette.ToHex(ThemePalette.Lighten(hCol, 0.20))
                : handleHex);

        if (hasStart) map["grad_start"] = ThemePalette.ToHex(start);
        if (hasMid) map["grad_mid"] = ThemePalette.ToHex(mid);
        if (hasEnd) map["grad_end"] = ThemePalette.ToHex(end);
        map["grad_mode"] = mode;
        map["grad_angle"] = ((int)Math.Round(ThemePalette.NormalizeAngle(spec.Angle))).ToString(CultureInfo.InvariantCulture);
        if (ThemePalette.TryParseHex(handleHex, out Color parsedHandle))
        {
            map["slider_handle"] = ThemePalette.ToHex(parsedHandle);
        }

        if (ThemePalette.TryParseHex(handleHoverHex, out Color parsedHandleHover))
        {
            map["slider_handle_hover"] = ThemePalette.ToHex(parsedHandleHover);
        }

        Color anchor;
        if (mode == "3stop" && hasMid)
        {
            anchor = mid;
        }
        else if (hasStart && hasEnd)
        {
            anchor = InterpolateMidpoint(start, end);
        }
        else if (hasMid)
        {
            anchor = mid;
        }
        else if (hasStart)
        {
            anchor = start;
        }
        else if (hasEnd)
        {
            anchor = end;
        }
        else
        {
            return map;
        }

        (double h, double s, _) = ToHsl(anchor);
        double endHue = NormalizeHue(h + 28.0);
        map["accent"] = ThemePalette.ToHex(anchor);
        map["accent_hover"] = ThemePalette.ToHex(DeriveHoverAccent(anchor, isLight));
        map["cyan"] = ThemePalette.ToHex(FromHsl(endHue, Math.Clamp(s * 0.85, 0.35, 0.82), isLight ? 0.38 : 0.74));

        double borderSat = Math.Clamp(s * 0.32, 0.08, 0.28);
        map["border"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.82 : 0.19));
        map["border_light"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.70 : 0.28));

        TintSurfacesTowardHue(map, h, s, isLight);
        return map;
    }

    private static void HarmonizeFromAccent(Dictionary<string, string> map, Color accent, bool isLight)
    {
        (double h, double s, _) = ToHsl(accent);
        HarmonizeButtonAndAccentTokens(map, accent, isLight, updateBorders: true);
        TintSurfacesTowardHue(map, h, s, isLight);
    }

    private static void HarmonizeButtonAndAccentTokens(
        Dictionary<string, string> map,
        Color accent,
        bool isLight,
        bool updateBorders = true)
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

        map["accent"] = ThemePalette.ToHex(accent);
        map["accent_hover"] = ThemePalette.ToHex(accentHover);
        map["grad_start"] = ThemePalette.ToHex(gradStart);
        map["grad_mid"] = ThemePalette.ToHex(accent);
        map["grad_end"] = ThemePalette.ToHex(gradEnd);
        map["slider_handle"] = ThemePalette.ToHex(isLight ? accent : gradEnd);
        map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(isLight ? accent : gradEnd, 0.20));
        map["cyan"] = ThemePalette.ToHex(infoAccent);

        if (updateBorders)
        {
            // Gently tint borders toward the accent hue so panels feel unified.
            double borderSat = Math.Clamp(s * 0.32, 0.08, 0.28);
            map["border"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.82 : 0.19));
            map["border_light"] = ThemePalette.ToHex(FromHsl(h, borderSat, isLight ? 0.70 : 0.28));
        }
    }

    private static void TintSurfacesTowardHue(
        Dictionary<string, string> map,
        double hue,
        double sourceSat,
        bool isLight)
    {
        if (sourceSat < 0.08)
        {
            return;
        }

        double tintSat = Math.Clamp(sourceSat * 0.24, 0.08, 0.22);
        (string Key, double DefaultL, double MinL, double MaxL)[] surfaces = isLight
            ? [
                ("bg", 0.92, 0.86, 0.95),
                ("sidebar", 0.875, 0.815, 0.905),
                ("card", 0.96, 0.895, 0.975),
                ("card_hover", 0.905, 0.845, 0.945),
                ("input_bg", 0.90, 0.84, 0.94),
            ]
            : [
                ("bg", 0.068, 0.04, 0.14),
                ("sidebar", 0.043, 0.025, 0.115),
                ("card", 0.106, 0.06, 0.20),
                ("card_hover", 0.145, 0.095, 0.24),
                ("input_bg", 0.058, 0.035, 0.13),
            ];

        foreach ((string key, double defaultL, double minL, double maxL) in surfaces)
        {
            double targetL = defaultL;
            if (map.TryGetValue(key, out string? existing) && ThemePalette.TryParseHex(existing, out Color cur))
            {
                (_, _, double curL) = ToHsl(cur);
                targetL = Math.Clamp(curL, minL, maxL);
            }

            map[key] = ThemePalette.ToHex(FromHsl(hue, tintSat, targetL));
        }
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

        if (s >= 0.08)
        {
            double accentSat = Math.Clamp(Math.Max(s * 1.85, 0.56), 0.52, 0.86);
            double accentL = isLight ? 0.44 : 0.58;
            Color derivedAccent = FromHsl(h, accentSat, accentL);
            HarmonizeButtonAndAccentTokens(map, derivedAccent, isLight, updateBorders: false);
        }
    }

    private static void HarmonizeFromCard(Dictionary<string, string> map, Color card, bool isLight)
    {
        (double h, double s, double l) = ToHsl(card);
        double tintSat = Math.Clamp(s, 0.0, 0.36);
        double cardL = isLight ? Math.Clamp(l, 0.88, 0.975) : Math.Clamp(l, 0.06, 0.20);
        double baseL = isLight ? Math.Clamp(cardL - 0.035, 0.86, 0.95) : Math.Clamp(cardL - 0.038, 0.04, 0.14);

        map["bg"] = ThemePalette.ToHex(FromHsl(h, tintSat, baseL));
        map["sidebar"] = ThemePalette.ToHex(FromHsl(h, tintSat, isLight ? baseL - 0.045 : Math.Max(0.025, baseL - 0.025)));
        map["card"] = ThemePalette.ToHex(FromHsl(h, tintSat, cardL));
        map["card_hover"] = ThemePalette.ToHex(FromHsl(h, tintSat, isLight ? cardL - 0.04 : cardL + 0.04));
        map["input_bg"] = ThemePalette.ToHex(FromHsl(h, tintSat, isLight ? cardL - 0.035 : Math.Max(0.035, cardL - 0.03)));
        map["border"] = ThemePalette.ToHex(FromHsl(h, Math.Clamp(tintSat + 0.06, 0.08, 0.34), isLight ? cardL - 0.13 : cardL + 0.08));
        map["border_light"] = ThemePalette.ToHex(FromHsl(h, Math.Clamp(tintSat + 0.08, 0.10, 0.38), isLight ? cardL - 0.22 : cardL + 0.16));

        if (s >= 0.08)
        {
            double accentSat = Math.Clamp(Math.Max(s * 1.85, 0.56), 0.52, 0.86);
            double accentL = isLight ? 0.44 : 0.58;
            Color derivedAccent = FromHsl(h, accentSat, accentL);
            HarmonizeButtonAndAccentTokens(map, derivedAccent, isLight, updateBorders: false);
        }
    }

    private static void HarmonizeFromText(Dictionary<string, string> map, Color text)
    {
        (double h, double s, double l) = ToHsl(text);
        bool darkText = l < 0.5;
        map["text_dim"] = ThemePalette.ToHex(FromHsl(h, s * 0.85, darkText ? Math.Min(0.45, l + 0.20) : Math.Max(0.62, l - 0.22)));
        map["text_muted"] = ThemePalette.ToHex(FromHsl(h, s * 0.70, darkText ? Math.Min(0.58, l + 0.36) : Math.Max(0.40, l - 0.44)));
    }

    private static void HarmonizeFromGradientStop(Dictionary<string, string> map, Color stopColor, bool isStart, bool isLight)
    {
        (double h, double s, double l) = ToHsl(stopColor);
        double gradSat = Math.Clamp(Math.Max(s, 0.45), 0.38, 0.92);

        double midHue;
        Color gradStart;
        Color gradMid;
        Color gradEnd;
        double infoHue;

        if (isStart)
        {
            midHue = NormalizeHue(h + 22.0);
            double endHue = NormalizeHue(h + 48.0);
            infoHue = endHue;
            gradStart = stopColor;
            gradMid = FromHsl(midHue, gradSat, isLight ? Math.Clamp(l + 0.05, 0.34, 0.54) : Math.Clamp(l + 0.04, 0.46, 0.66));
            gradEnd = FromHsl(endHue, gradSat, isLight ? Math.Clamp(l + 0.11, 0.38, 0.60) : Math.Clamp(l + 0.10, 0.52, 0.74));
        }
        else
        {
            midHue = NormalizeHue(h - 22.0);
            double startHue = NormalizeHue(h - 48.0);
            infoHue = h;
            gradEnd = stopColor;
            gradMid = FromHsl(midHue, gradSat, isLight ? Math.Clamp(l - 0.05, 0.32, 0.52) : Math.Clamp(l - 0.06, 0.44, 0.64));
            gradStart = FromHsl(startHue, gradSat, isLight ? Math.Clamp(l - 0.11, 0.28, 0.48) : Math.Clamp(l - 0.10, 0.40, 0.60));
        }

        Color handle = isLight ? gradMid : gradEnd;
        map["grad_start"] = ThemePalette.ToHex(gradStart);
        map["grad_mid"] = ThemePalette.ToHex(gradMid);
        map["grad_end"] = ThemePalette.ToHex(gradEnd);
        map["accent"] = ThemePalette.ToHex(gradMid);
        map["accent_hover"] = ThemePalette.ToHex(DeriveHoverAccent(gradMid, isLight));
        map["slider_handle"] = ThemePalette.ToHex(handle);
        map["slider_handle_hover"] = ThemePalette.ToHex(ThemePalette.Lighten(handle, 0.20));
        map["cyan"] = ThemePalette.ToHex(FromHsl(infoHue, Math.Clamp(gradSat * 0.85, 0.35, 0.82), isLight ? 0.38 : 0.74));

        double borderSat = Math.Clamp(gradSat * 0.32, 0.08, 0.28);
        map["border"] = ThemePalette.ToHex(FromHsl(midHue, borderSat, isLight ? 0.82 : 0.19));
        map["border_light"] = ThemePalette.ToHex(FromHsl(midHue, borderSat, isLight ? 0.70 : 0.28));

        TintSurfacesTowardHue(map, midHue, gradSat, isLight);
    }

    private static Color InterpolateMidpoint(Color start, Color end)
    {
        (double h1, double s1, double l1) = ToHsl(start);
        (double h2, double s2, double l2) = ToHsl(end);

        // Shortest-arc circular hue interpolation avoids muddy center stops across red/violet wraps.
        double diff = ((h2 - h1 + 540.0) % 360.0) - 180.0;
        double midH = NormalizeHue(h1 + diff * 0.5);
        return FromHsl(midH, (s1 + s2) * 0.5, (l1 + l2) * 0.5);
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
