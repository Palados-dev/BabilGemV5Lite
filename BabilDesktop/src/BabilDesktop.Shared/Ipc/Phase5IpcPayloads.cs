using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilDesktop.Shared.Ipc;

public sealed class LunaHookProcessDto
{
    [JsonPropertyName("pid")]
    public int Pid { get; set; }

    [JsonPropertyName("name")]
    public string Name { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("arch")]
    public string Arch { get; set; } = "x64";

    [JsonPropertyName("exe")]
    public string Exe { get; set; } = string.Empty;

    [JsonIgnore]
    public string DisplayLabel =>
        string.IsNullOrWhiteSpace(Title) || string.Equals(Title, Name, StringComparison.OrdinalIgnoreCase)
            ? $"{Name} [PID: {Pid} • {Arch}]"
            : $"{Title} — {Name} [PID: {Pid} • {Arch}]";

    public override string ToString() => DisplayLabel;
}

public sealed class LunaHookThreadDto
{
    [JsonPropertyName("handle")]
    public string Handle { get; set; } = string.Empty;

    [JsonPropertyName("name")]
    public string Name { get; set; } = "Hook";

    [JsonPropertyName("code")]
    public string Code { get; set; } = string.Empty;

    [JsonPropertyName("count")]
    public int Count { get; set; }

    [JsonPropertyName("last_text")]
    public string LastText { get; set; } = string.Empty;

    [JsonIgnore]
    public string DisplayLabel => string.Equals(Handle, "all", StringComparison.OrdinalIgnoreCase)
        ? Name
        : string.IsNullOrWhiteSpace(Code)
            ? $"{Name} ({Handle})"
            : $"{Name} [{Code}] ({Handle})";

    public override string ToString() => DisplayLabel;
}

public sealed class LunaHookThreadMetaDto
{
    [JsonPropertyName("handle")]
    public string Handle { get; set; } = string.Empty;

    [JsonPropertyName("name")]
    public string Name { get; set; } = string.Empty;

    [JsonPropertyName("code")]
    public string Code { get; set; } = string.Empty;
}

public sealed class LunaHookDialoguePayload
{
    [JsonPropertyName("ts")]
    public string Ts { get; set; } = string.Empty;

    [JsonPropertyName("thread")]
    public LunaHookThreadMetaDto? Thread { get; set; }

    [JsonPropertyName("raw")]
    public string Raw { get; set; } = string.Empty;

    [JsonPropertyName("s1")]
    public string S1 { get; set; } = string.Empty;

    [JsonPropertyName("s2")]
    public string? S2 { get; set; }

    [JsonPropertyName("is_manual_s2")]
    public bool IsManualS2 { get; set; }

    [JsonPropertyName("timing")]
    public Dictionary<string, JsonElement>? Timing { get; set; }
}

public sealed class LunaHookStatusPayload
{
    [JsonPropertyName("connected")]
    public bool Connected { get; set; }

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;

    [JsonPropertyName("pid")]
    public int Pid { get; set; }

    [JsonPropertyName("process")]
    public string Process { get; set; } = string.Empty;

    [JsonPropertyName("arch")]
    public string Arch { get; set; } = "x64";
}

public sealed class LunaHookRegexRuleDto
{
    [JsonPropertyName("pattern")]
    public string Pattern { get; set; } = string.Empty;

    [JsonPropertyName("replace")]
    public string Replace { get; set; } = string.Empty;

    [JsonPropertyName("is_regex")]
    public bool IsRegex { get; set; }

    [JsonPropertyName("enabled")]
    public bool Enabled { get; set; } = true;
}

public sealed class UpscaleWindowDto
{
    [JsonPropertyName("hwnd")]
    public long Hwnd { get; set; }

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    public override string ToString() => Title;
}

public sealed record UpscaleModelEntryDto(
    string Key,
    string Family,
    string MagpieName,
    string LocaleKey,
    string[] Effects,
    bool DirectScale,
    bool ForceCas,
    string GpuTier);

public sealed record UpscalePresetDto(
    string Model,
    string Resampler,
    bool CasEnabled,
    double CasSharpness,
    bool Use2xScaleForce);

public sealed class UpscalePipelineSummaryDto
{
    [JsonPropertyName("summary")]
    public string Summary { get; set; } = string.Empty;

    [JsonPropertyName("resolved_model")]
    public string ResolvedModel { get; set; } = string.Empty;

    [JsonPropertyName("gpu_tier")]
    public string GpuTier { get; set; } = "medium";

    [JsonPropertyName("family")]
    public string Family { get; set; } = string.Empty;
}

public sealed class KeybindCapturedPayload
{
    [JsonPropertyName("token")]
    public string Token { get; set; } = string.Empty;

    [JsonPropertyName("key")]
    public string Key { get; set; } = string.Empty;

    [JsonPropertyName("cancelled")]
    public bool Cancelled { get; set; }
}

/// <summary>
/// Canonical Magpie upscale profiles, shader families, model catalog, preset resolver, and pipeline formatter.
/// Mirrors BabilGemV5Lite/core/anime4k_service.py.
/// </summary>
public static class UpscaleCatalog
{
    public static readonly string[] Profiles = ["best", "good", "medium", "low", "manual"];
    public static readonly string[] Families = ["anime4k", "cunny2", "cunny", "fsrcnnx", "scaleforce"];
    public static readonly string[] EngineModes = ["auto", "cunny2", "cunny", "anime4k", "fsrcnnx", "scaleforce"];
    public static readonly string[] Resamplers = ["bicubic", "lanczos", "jinc", "bilinear"];

    public static readonly IReadOnlyDictionary<string, string> DefaultFamilyModel =
        new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["anime4k"] = "anime4k-l",
            ["cunny2"] = "cunny2-4x24",
            ["cunny"] = "cunny-8x16",
            ["fsrcnnx"] = "fsrcnnx-lineart",
            ["scaleforce"] = "scaleforce",
        };

    public static readonly IReadOnlyList<UpscaleModelEntryDto> Models =
    [
        // Anime4K
        new("anime4k-s", "anime4k", "Anime4K (Small)", "anime4k_model_s", ["Anime4K_Upscale_S"], false, false, "low"),
        new("anime4k-soft", "anime4k", "Anime4K (Soft Restore)", "anime4k_model_soft", ["Anime4K_Restore_Soft_L", "Anime4K_Upscale_L"], false, false, "medium"),
        new("anime4k-l", "anime4k", "Anime4K (Large)", "anime4k_model_l", ["Anime4K_Upscale_L"], false, false, "medium"),
        new("anime4k-vl", "anime4k", "Anime4K (Very Large)", "anime4k_model_vl", ["Anime4K_Upscale_VL"], false, false, "high"),
        new("anime4k-ul", "anime4k", "Anime4K (Ultra)", "anime4k_model_ul", ["Anime4K_Upscale_UL"], false, false, "high"),
        new("anime4k-gan-s", "anime4k", "Anime4K (GAN x2 S)", "anime4k_model_gan_s", ["Anime4K_Upscale_GAN_x2_S"], false, false, "medium"),
        new("anime4k-gan-m", "anime4k", "Anime4K (GAN x2 M)", "anime4k_model_gan_m", ["Anime4K_Upscale_GAN_x2_M"], false, false, "high"),
        new("anime4k-gan-l", "anime4k", "Anime4K (GAN x3 L)", "anime4k_model_gan_l", ["Anime4K_Upscale_GAN_x3_L"], false, false, "ultra"),
        new("anime4k-denoise-l", "anime4k", "Anime4K (Denoise L)", "anime4k_model_denoise_l", ["Anime4K_Upscale_Denoise_L"], false, false, "medium"),
        new("anime4k-denoise-vl", "anime4k", "Anime4K (Denoise VL)", "anime4k_model_denoise_vl", ["Anime4K_Upscale_Denoise_VL"], false, false, "high"),

        // CuNNy2
        new("cunny2-veryfast", "cunny2", "CuNNy2 (VeryFast NVL)", "upscale_model_cunny2_veryfast", ["CuNNy-veryfast-NVL"], false, false, "low"),
        new("cunny2-faster", "cunny2", "CuNNy2 (Faster NVL)", "upscale_model_cunny2_faster", ["CuNNy-faster-NVL"], false, false, "low"),
        new("cunny2-fast", "cunny2", "CuNNy2 (Fast NVL)", "upscale_model_cunny2_fast", ["CuNNy-fast-NVL"], false, false, "low"),
        new("cunny2-3x12", "cunny2", "CuNNy2 (3x12 NVL)", "upscale_model_cunny2_3x12", ["CuNNy-3x12-NVL"], false, false, "medium"),
        new("cunny2-4x12", "cunny2", "CuNNy2 (4x12 NVL)", "upscale_model_cunny2_4x12", ["CuNNy-4x12-NVL"], false, false, "medium"),
        new("cunny2-4x16", "cunny2", "CuNNy2 (4x16 NVL)", "upscale_model_cunny2_4x16", ["CuNNy-4x16-NVL"], false, false, "medium"),
        new("cunny2-4x24", "cunny2", "CuNNy2 (4x24 NVL)", "upscale_model_cunny2_4x24", ["CuNNy-4x24-NVL"], false, false, "high"),
        new("cunny2-4x32", "cunny2", "CuNNy2 (4x32 NVL)", "upscale_model_cunny2_4x32", ["CuNNy-4x32-NVL"], false, false, "ultra"),
        new("cunny2-8x32", "cunny2", "CuNNy2 (8x32 NVL)", "upscale_model_cunny2_8x32", ["CuNNy-8x32-NVL"], false, false, "ultra"),

        // CuNNy (v1)
        new("cunny-4x8", "cunny", "CuNNy (4x8C NVL)", "upscale_model_cunny_4x8", ["CuNNy-4x8C-NVL"], false, false, "low"),
        new("cunny-4x16", "cunny", "CuNNy (4x16C NVL)", "upscale_model_cunny_4x16", ["CuNNy-4x16C-NVL"], false, false, "medium"),
        new("cunny-8x8", "cunny", "CuNNy (8x8C NVL)", "upscale_model_cunny_8x8", ["CuNNy-8x8C-NVL"], false, false, "medium"),
        new("cunny-8x16", "cunny", "CuNNy (8x16C NVL)", "upscale_model_cunny_8x16", ["CuNNy-8x16C-NVL"], false, false, "high"),
        new("cunny-16x16", "cunny", "CuNNy (16x16C NVL)", "upscale_model_cunny_16x16", ["CuNNy-16x16C-NVL"], false, false, "ultra"),
        new("cunny-4x8-dn", "cunny", "CuNNy (4x8C NVL-DN)", "upscale_model_cunny_4x8_dn", ["CuNNy-4x8C-NVL-DN"], false, false, "low"),
        new("cunny-4x16-dn", "cunny", "CuNNy (4x16C NVL-DN)", "upscale_model_cunny_4x16_dn", ["CuNNy-4x16C-NVL-DN"], false, false, "medium"),
        new("cunny-8x8-dn", "cunny", "CuNNy (8x8C NVL-DN)", "upscale_model_cunny_8x8_dn", ["CuNNy-8x8C-NVL-DN"], false, false, "medium"),
        new("cunny-8x16-dn", "cunny", "CuNNy (8x16C NVL-DN)", "upscale_model_cunny_8x16_dn", ["CuNNy-8x16C-NVL-DN"], false, false, "high"),
        new("cunny-16x16-dn", "cunny", "CuNNy (16x16C NVL-DN)", "upscale_model_cunny_16x16_dn", ["CuNNy-16x16C-NVL-DN"], false, false, "ultra"),

        // FSRCNNX
        new("fsrcnnx", "fsrcnnx", "FSRCNNX", "upscale_model_fsrcnnx", ["FSRCNNX"], false, false, "medium"),
        new("fsrcnnx-lineart", "fsrcnnx", "FSRCNNX (LineArt)", "upscale_model_fsrcnnx_lineart", ["FSRCNNX_LineArt"], false, false, "medium"),

        // ScaleForce
        new("scaleforce", "scaleforce", "ScaleForce", "upscale_model_scaleforce", ["ScaleForce"], true, false, "low"),
        new("scaleforce-cas", "scaleforce", "ScaleForce (CAS)", "upscale_model_scaleforce_cas", ["ScaleForce"], true, true, "low"),
    ];

    private static readonly IReadOnlyDictionary<string, UpscaleModelEntryDto> ByKey =
        Models.ToDictionary(m => m.Key, StringComparer.OrdinalIgnoreCase);

    private static readonly IReadOnlyDictionary<string, UpscaleModelEntryDto> ByMagpieName =
        Models.ToDictionary(m => m.MagpieName, StringComparer.OrdinalIgnoreCase);

    private static readonly IReadOnlyDictionary<string, string> LegacyAliases =
        new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["lossless-large"] = "anime4k-l",
            ["acnet-gan"] = "anime4k-l",
            ["acnet-hdn0"] = "anime4k-l",
            ["acnet-hdn1"] = "anime4k-vl",
            ["acnet-hdn2"] = "anime4k-ul",
            ["acnet-hdn3"] = "anime4k-ul",
            ["arnet-hdn"] = "anime4k-soft",
            ["Anime4K (S)"] = "anime4k-s",
            ["Anime4K (M)"] = "anime4k-l",
            ["Anime4K (L)"] = "anime4k-l",
            ["Anime4K (VL)"] = "anime4k-vl",
            ["Anime4K (UL)"] = "anime4k-ul",
        };

    private static readonly IReadOnlyDictionary<string, UpscalePresetDto> GlobalPresets =
        new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
        {
            ["best"] = new("cunny2-8x32", "lanczos", false, 0.35, false),
            ["good"] = new("cunny2-4x24", "lanczos", false, 0.35, false),
            ["medium"] = new("cunny2-4x12", "jinc", false, 0.35, false),
            ["low"] = new("fsrcnnx-lineart", "lanczos", false, 0.35, false),
        };

    private static readonly IReadOnlyDictionary<string, IReadOnlyDictionary<string, UpscalePresetDto>> FamilyPresets =
        new Dictionary<string, IReadOnlyDictionary<string, UpscalePresetDto>>(StringComparer.OrdinalIgnoreCase)
        {
            ["cunny2"] = new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
            {
                ["best"] = new("cunny2-8x32", "lanczos", false, 0.35, false),
                ["good"] = new("cunny2-4x32", "lanczos", false, 0.35, false),
                ["medium"] = new("cunny2-4x16", "lanczos", false, 0.35, false),
                ["low"] = new("cunny2-fast", "bicubic", false, 0.35, false),
            },
            ["cunny"] = new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
            {
                ["best"] = new("cunny-16x16", "lanczos", false, 0.35, false),
                ["good"] = new("cunny-8x16", "lanczos", false, 0.35, false),
                ["medium"] = new("cunny-8x8", "jinc", false, 0.35, false),
                ["low"] = new("cunny-4x8", "lanczos", false, 0.35, false),
            },
            ["anime4k"] = new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
            {
                ["best"] = new("anime4k-ul", "jinc", false, 0.35, false),
                ["good"] = new("anime4k-vl", "lanczos", false, 0.35, false),
                ["medium"] = new("anime4k-l", "jinc", false, 0.35, false),
                ["low"] = new("anime4k-s", "lanczos", false, 0.35, false),
            },
            ["fsrcnnx"] = new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
            {
                ["best"] = new("fsrcnnx-lineart", "lanczos", false, 0.35, false),
                ["good"] = new("fsrcnnx-lineart", "jinc", false, 0.35, false),
                ["medium"] = new("fsrcnnx", "lanczos", false, 0.35, false),
                ["low"] = new("fsrcnnx", "bicubic", false, 0.35, false),
            },
            ["scaleforce"] = new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
            {
                ["best"] = new("scaleforce-cas", "lanczos", true, 0.35, true),
                ["good"] = new("scaleforce", "lanczos", false, 0.35, true),
                ["medium"] = new("scaleforce", "jinc", false, 0.35, true),
                ["low"] = new("scaleforce", "bilinear", false, 0.35, false),
            },
        };

    private static readonly IReadOnlyDictionary<string, UpscalePresetDto> CunnyDenoisePresets =
        new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
        {
            ["best"] = new("cunny-16x16-dn", "lanczos", false, 0.35, false),
            ["good"] = new("cunny-8x16-dn", "lanczos", false, 0.35, false),
            ["medium"] = new("cunny-8x8-dn", "jinc", false, 0.35, false),
            ["low"] = new("cunny-4x8-dn", "lanczos", false, 0.35, false),
        };

    private static readonly IReadOnlyDictionary<string, UpscalePresetDto> Anime4k480pPresets =
        new Dictionary<string, UpscalePresetDto>(StringComparer.OrdinalIgnoreCase)
        {
            ["best"] = new("anime4k-gan-l", "jinc", false, 0.35, false),
            ["good"] = new("anime4k-gan-m", "lanczos", false, 0.35, false),
            ["medium"] = new("anime4k-gan-s", "jinc", false, 0.35, false),
            ["low"] = new("anime4k-gan-s", "bicubic", false, 0.35, false),
        };

    public static string NormalizeModelKey(string? modelName)
    {
        if (string.IsNullOrWhiteSpace(modelName))
        {
            return "anime4k-l";
        }

        if (ByKey.TryGetValue(modelName, out UpscaleModelEntryDto? exact))
        {
            return exact.Key;
        }

        if (LegacyAliases.TryGetValue(modelName, out string? mapped))
        {
            return mapped;
        }

        if (ByMagpieName.TryGetValue(modelName, out UpscaleModelEntryDto? byName))
        {
            return byName.Key;
        }

        return "anime4k-l";
    }

    public static UpscaleModelEntryDto GetModelEntry(string? modelKey)
    {
        string canonical = NormalizeModelKey(modelKey);
        return ByKey.TryGetValue(canonical, out UpscaleModelEntryDto? entry) ? entry : ByKey["anime4k-l"];
    }

    public static string GetFamilyForModel(string? modelKey) => GetModelEntry(modelKey).Family;

    public static IReadOnlyList<UpscaleModelEntryDto> GetModelsForFamily(string? family)
    {
        string fam = (family ?? string.Empty).Trim().ToLowerInvariant();
        return Models.Where(m => string.Equals(m.Family, fam, StringComparison.OrdinalIgnoreCase)).ToList();
    }

    public static string GetDefaultModelForFamily(string? family)
    {
        string fam = (family ?? string.Empty).Trim().ToLowerInvariant();
        if (DefaultFamilyModel.TryGetValue(fam, out string? model))
        {
            return model;
        }

        return GetModelsForFamily(fam).FirstOrDefault()?.Key ?? "anime4k-l";
    }

    public static UpscalePresetDto? ResolvePreset(
        string? profile,
        string? engineMode = "auto",
        bool cunnyDenoise = false,
        bool anime4k480p = false)
    {
        string prof = (profile ?? "good").Trim().ToLowerInvariant();
        if (prof == "manual")
        {
            return null;
        }

        if (!GlobalPresets.ContainsKey(prof))
        {
            prof = "good";
        }

        string eng = (engineMode ?? "auto").Trim().ToLowerInvariant();
        if (!EngineModes.Contains(eng, StringComparer.OrdinalIgnoreCase))
        {
            eng = "auto";
        }

        if (eng == "auto")
        {
            return GlobalPresets[prof];
        }

        if (eng == "cunny" && cunnyDenoise)
        {
            return CunnyDenoisePresets[prof];
        }

        if (eng == "anime4k" && anime4k480p)
        {
            return Anime4k480pPresets[prof];
        }

        return FamilyPresets.TryGetValue(eng, out var map) && map.TryGetValue(prof, out var preset)
            ? preset
            : GlobalPresets[prof];
    }

    public static string BuildPipelineSummary(
        string? modelKey,
        string? resampler = "bicubic",
        bool casEnabled = true,
        double casSharpness = 0.35,
        bool scaleforce2x = false)
    {
        UpscaleModelEntryDto entry = GetModelEntry(modelKey);
        int sharpPct = (int)Math.Round(Math.Clamp(casSharpness, 0.0, 1.0) * 100.0);
        string resLabel = (resampler ?? "bicubic").Trim().ToLowerInvariant() switch
        {
            "lanczos" => "Lanczos",
            "jinc" => "Jinc",
            "bilinear" => "Bilinear",
            _ => "Bicubic"
        };

        if (entry.DirectScale)
        {
            if (scaleforce2x)
            {
                var sfParts = new List<string> { "ScaleForce (2x)", resLabel };
                if (entry.ForceCas || casEnabled)
                {
                    sfParts.Add($"CAS ({sharpPct}%)");
                }

                return string.Join(" → ", sfParts);
            }

            return entry.ForceCas ? $"ScaleForce → CAS ({sharpPct}%)" : "ScaleForce";
        }

        string baseNames = string.Join(" + ", entry.Effects);
        var parts = new List<string> { baseNames, resLabel };
        if (casEnabled)
        {
            parts.Add($"CAS ({sharpPct}%)");
        }

        return string.Join(" → ", parts);
    }
}

public sealed record ScreenshotSpeedSpec(
    bool Supported,
    int Min,
    int Max,
    int SafeMin,
    int SafeMax,
    string ConfigKey,
    string CgConfigKey,
    string TitleKey,
    string CgTitleKey,
    string DescKey,
    string TooltipKey);

/// <summary>
/// Dual-screenshot format list, lossless classification, and codec effort slider metadata.
/// </summary>
public static class ScreenshotFormatCatalog
{
    public static readonly (string Code, string LocaleKey, string DescKey)[] StandardFormats =
    [
        ("webp_lossy", "fmt_webp_lossy", "desc_fmt_webp_lossy"),
        ("webp_lossless", "fmt_webp_lossless", "desc_fmt_webp_lossless"),
        ("png", "fmt_png", "desc_fmt_png"),
        ("jxl_lossless", "fmt_jxl_lossless", "desc_fmt_jxl_lossless"),
        ("jxl_lossy", "fmt_jxl_lossy", "desc_fmt_jxl_lossy"),
        ("avif_lossless", "fmt_avif_lossless", "desc_fmt_avif_lossless"),
        ("avif_lossy", "fmt_avif_lossy", "desc_fmt_avif_lossy"),
        ("jpg", "fmt_jpg", "desc_fmt_jpg"),
    ];

    public static readonly (string Code, string LocaleKey)[] CgFormats =
    [
        ("webp_lossless", "fmt_webp_lossless"),
        ("jxl_lossless", "fmt_jxl_lossless"),
        ("avif_lossless", "fmt_avif_lossless"),
        ("png", "fmt_png"),
        ("avif_lossy", "fmt_avif_lossy"),
        ("jxl_lossy", "fmt_jxl_lossy"),
        ("webp_lossy", "fmt_webp_lossy"),
        ("jpg", "fmt_jpg"),
    ];

    public static bool IsLossless(string? fmtKey) => (fmtKey ?? string.Empty).Trim().ToLowerInvariant() switch
    {
        "webp_lossless" or "png" or "jxl_lossless" or "avif_lossless" => true,
        _ => false
    };

    public static ScreenshotSpeedSpec GetSpeedSpec(string? fmtKey)
    {
        string key = (fmtKey ?? string.Empty).Trim().ToLowerInvariant();
        if (key.Contains("webp", StringComparison.Ordinal))
        {
            return new(
                true, 0, 6, 2, 4,
                "screenshot_webp_method", "screenshot_cg_webp_method",
                "lbl_screenshot_speed_webp", "lbl_screenshot_cg_speed_webp",
                "desc_screenshot_speed_webp", "tt_screenshot_speed_webp");
        }

        if (key.Contains("avif", StringComparison.Ordinal))
        {
            return new(
                true, 0, 10, 6, 8,
                "screenshot_avif_speed", "screenshot_cg_avif_speed",
                "lbl_screenshot_speed_avif", "lbl_screenshot_cg_speed_avif",
                "desc_screenshot_speed_avif", "tt_screenshot_speed_avif");
        }

        if (key.Contains("jxl", StringComparison.Ordinal))
        {
            return new(
                true, 1, 9, 6, 8,
                "screenshot_jxl_effort", "screenshot_cg_jxl_effort",
                "lbl_screenshot_speed_jxl", "lbl_screenshot_cg_speed_jxl",
                "desc_screenshot_speed_jxl", "tt_screenshot_speed_jxl");
        }

        if (key == "png")
        {
            return new(
                true, 0, 9, 5, 7,
                "screenshot_png_compress_level", "screenshot_cg_png_compress_level",
                "lbl_screenshot_speed_png", "lbl_screenshot_cg_speed_png",
                "desc_screenshot_speed_png", "tt_screenshot_speed_png");
        }

        return new(
            false, 0, 10, 0, 10,
            string.Empty, string.Empty,
            string.Empty, string.Empty,
            string.Empty, string.Empty);
    }
}

/// <summary>
/// Canonical ordered list of global and profile keybinding action identifiers.
/// </summary>
public static class GlobalKeybindCatalog
{
    public static readonly string[] GlobalActions =
    [
        "set_region",
        "toggle_region_lock",
        "toggle_engine",
        "toggle_ocr_engine",
        "toggle_input_lock",
        "toggle_auto_hide",
        "live_sub",
        "take_screenshot",
        "toggle_anime4k_theater",
        "toggle_borderless_fullscreen",
        "lunahook_dual_translate",
    ];

    public static readonly string[] ProfileActions =
    [
        "activate",
        "translate",
        "hide",
    ];
}
