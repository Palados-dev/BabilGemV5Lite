using System.IO;
using System.Text.Json;
using System.Windows;
using BabilDesktop.Shared.Theme;
using BabilUI.Localization;

namespace BabilUI.Services;

public sealed record PreloadedStartupConfig(
    string AppLanguage,
    string ThemeBranch,
    string ThemePreset,
    Dictionary<string, string> CustomDarkColors,
    Dictionary<string, string> CustomLightColors,
    List<SavedCustomTheme> SavedCustomThemes);

/// <summary>
/// Reads ocr_config.json synchronously before SplashWindow creation so theme and locale render without flash.
/// </summary>
public static class StartupConfigPreloader
{
    public static string? ResolveConfigFilePath(string? appDirOverride = null)
    {
        string? testConfig = Environment.GetEnvironmentVariable("BABIL_TEST_CONFIG");
        if (!string.IsNullOrWhiteSpace(testConfig))
        {
            return Path.GetFullPath(testConfig.Trim());
        }

        string? appDir = BackendProcessHost.FindBabilAppDir(appDirOverride);
        if (string.IsNullOrWhiteSpace(appDir))
        {
            return null;
        }

        string primary = Path.Combine(appDir, "ocr_config.json");
        if (File.Exists(primary))
        {
            return primary;
        }

        string fallback = Path.Combine(appDir, "default_ocr_config.json");
        return File.Exists(fallback) ? fallback : primary;
    }

    public static string ResolveCrashLogPath(string? appDirOverride = null)
    {
        string? appDir = BackendProcessHost.FindBabilAppDir(appDirOverride);
        if (!string.IsNullOrWhiteSpace(appDir))
        {
            return Path.Combine(appDir, "crash.log");
        }

        return Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "crash.log"));
    }

    public static PreloadedStartupConfig Load(string? appDirOverride = null)
    {
        string? path = ResolveConfigFilePath(appDirOverride);
        return LoadFromFile(path);
    }

    public static PreloadedStartupConfig LoadFromFile(string? configPath)
    {
        string lang = "tr";
        string branch = "dark";
        string preset = "default_dark";
        var customDark = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var customLight = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var savedThemes = new List<SavedCustomTheme>();

        if (string.IsNullOrWhiteSpace(configPath) || !File.Exists(configPath))
        {
            return new PreloadedStartupConfig(lang, branch, preset, customDark, customLight, savedThemes);
        }

        try
        {
            string json = File.ReadAllText(configPath);
            using JsonDocument doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                return new PreloadedStartupConfig(lang, branch, preset, customDark, customLight, savedThemes);
            }

            JsonElement root = doc.RootElement;
            if (root.TryGetProperty("app_language", out JsonElement langElem) && langElem.ValueKind == JsonValueKind.String)
            {
                string rawLang = (langElem.GetString() ?? string.Empty).Trim().ToLowerInvariant();
                if (rawLang is "tr" or "en")
                {
                    lang = rawLang;
                }
            }

            if (root.TryGetProperty("theme_branch", out JsonElement branchElem) && branchElem.ValueKind == JsonValueKind.String)
            {
                string rawBranch = (branchElem.GetString() ?? string.Empty).Trim().ToLowerInvariant();
                if (rawBranch is "dark" or "light")
                {
                    branch = rawBranch;
                    preset = branch == "light" ? "default_light" : "default_dark";
                }
            }

            if (root.TryGetProperty("theme_preset", out JsonElement presetElem) && presetElem.ValueKind == JsonValueKind.String)
            {
                string rawPreset = (presetElem.GetString() ?? string.Empty).Trim();
                if (!string.IsNullOrWhiteSpace(rawPreset))
                {
                    preset = rawPreset;
                }
            }

            ReadColorDictionary(root, "custom_dark_colors", customDark);
            ReadColorDictionary(root, "custom_light_colors", customLight);
            ReadSavedThemes(root, savedThemes);
        }
        catch
        {
            // Fall back to safe defaults if config is unreadable or malformed.
        }

        return new PreloadedStartupConfig(lang, branch, preset, customDark, customLight, savedThemes);
    }

    public static PreloadedStartupConfig ApplyPreloadedDefaults(ResourceDictionary targetResources, string? appDirOverride = null)
    {
        PreloadedStartupConfig cfg = Load(appDirOverride);
        Loc.Instance.SetLanguage(cfg.AppLanguage);
        ThemeService.Instance.SetSavedThemes(cfg.SavedCustomThemes);
        ThemeService.Instance.ApplyTheme(
            cfg.ThemeBranch,
            cfg.ThemePreset,
            cfg.CustomDarkColors,
            cfg.CustomLightColors,
            targetResources: targetResources);
        return cfg;
    }

    public static void ReadSavedThemes(JsonElement root, List<SavedCustomTheme> target)
    {
        if (root.TryGetProperty("saved_custom_themes", out JsonElement elem))
        {
            target.AddRange(SavedCustomTheme.ParseList(elem));
        }
    }

    private static void ReadColorDictionary(JsonElement root, string key, Dictionary<string, string> target)
    {
        if (!root.TryGetProperty(key, out JsonElement elem) || elem.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        foreach (JsonProperty prop in elem.EnumerateObject())
        {
            if (prop.Value.ValueKind == JsonValueKind.String && prop.Value.GetString() is { } val)
            {
                target[prop.Name] = val;
            }
        }
    }
}
