using System.Text.Json.Serialization;

namespace BabilDesktop.Shared.Ipc;

/// <summary>
/// Language-independent option item for combo boxes with optional localized tooltip and semantic color tone.
/// </summary>
public sealed record SelectOption(string Code, string Label, string? Tooltip = null, string? Tone = null)
{
    public override string ToString() => Label;
}

public sealed class MacroSimulationDto
{
    [JsonPropertyName("trigger")]
    public string Trigger { get; set; } = string.Empty;

    [JsonPropertyName("target")]
    public string Target { get; set; } = string.Empty;
}

public sealed class ProfileDto
{
    public string Id { get; set; } = "1";

    [JsonPropertyName("name")]
    public string Name { get; set; } = "Profile 1";

    [JsonPropertyName("region")]
    public int[]? Region { get; set; }

    [JsonPropertyName("binds")]
    public Dictionary<string, string> Binds { get; set; } = new(StringComparer.OrdinalIgnoreCase);

    [JsonPropertyName("simulations")]
    public List<MacroSimulationDto> Simulations { get; set; } = [];

    public override string ToString() => Name;
}

public sealed class SupportedModelDto
{
    public string Key { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("family")]
    public string Family { get; set; } = string.Empty;

    [JsonPropertyName("size_str")]
    public string SizeStr { get; set; } = string.Empty;

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("vram_req")]
    public string VramReq { get; set; } = string.Empty;

    [JsonPropertyName("filename")]
    public string Filename { get; set; } = string.Empty;

    [JsonPropertyName("url")]
    public string Url { get; set; } = string.Empty;

    [JsonPropertyName("desc_key")]
    public string DescKey { get; set; } = string.Empty;

    [JsonPropertyName("desc_tr")]
    public string DescTr { get; set; } = string.Empty;

    [JsonPropertyName("desc_en")]
    public string DescEn { get; set; } = string.Empty;
}

public sealed class ScannedModelDto
{
    [JsonPropertyName("filename")]
    public string Filename { get; set; } = string.Empty;

    [JsonPropertyName("path")]
    public string Path { get; set; } = string.Empty;

    [JsonPropertyName("size_str")]
    public string SizeStr { get; set; } = string.Empty;

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("vram_req")]
    public string VramReq { get; set; } = string.Empty;
}

public sealed class CustomLocalModelDto
{
    [JsonPropertyName("filename")]
    public string Filename { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("url")]
    public string Url { get; set; } = string.Empty;

    [JsonPropertyName("size_str")]
    public string SizeStr { get; set; } = string.Empty;

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("vram_req")]
    public string VramReq { get; set; } = string.Empty;
}

public sealed class ModelDownloadProgressPayload
{
    [JsonPropertyName("model_key")]
    public string ModelKey { get; set; } = string.Empty;

    [JsonPropertyName("percent")]
    public double Percent { get; set; }

    [JsonPropertyName("speed")]
    public string Speed { get; set; } = string.Empty;

    [JsonPropertyName("size")]
    public string Size { get; set; } = string.Empty;
}

public sealed class ModelDownloadStatusPayload
{
    [JsonPropertyName("model_key")]
    public string ModelKey { get; set; } = string.Empty;

    [JsonPropertyName("status")]
    public string Status { get; set; } = string.Empty;
}

public sealed class ModelDownloadFinishedPayload
{
    [JsonPropertyName("model_key")]
    public string ModelKey { get; set; } = string.Empty;

    [JsonPropertyName("success")]
    public bool Success { get; set; }

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;
}

public sealed class QuickMtCatalogPairDto
{
    [JsonPropertyName("pair_id")]
    public string PairId { get; set; } = string.Empty;

    [JsonPropertyName("src")]
    public string Src { get; set; } = string.Empty;

    [JsonPropertyName("tgt")]
    public string Tgt { get; set; } = string.Empty;

    [JsonPropertyName("repo_id")]
    public string RepoId { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("approx_size_str")]
    public string ApproxSizeStr { get; set; } = "~385 MB";
}

public sealed class QuickMtLanguageDto
{
    [JsonPropertyName("code")]
    public string Code { get; set; } = string.Empty;

    [JsonPropertyName("name_en")]
    public string NameEn { get; set; } = string.Empty;

    [JsonPropertyName("name_tr")]
    public string NameTr { get; set; } = string.Empty;
}

public sealed class QuickMtCatalogPayload
{
    [JsonPropertyName("pairs")]
    public List<QuickMtCatalogPairDto> Pairs { get; set; } = [];

    [JsonPropertyName("languages")]
    public List<QuickMtLanguageDto> Languages { get; set; } = [];
}

public sealed class QuickMtInstalledModelDto
{
    [JsonPropertyName("pair_id")]
    public string PairId { get; set; } = string.Empty;

    [JsonPropertyName("src")]
    public string Src { get; set; } = string.Empty;

    [JsonPropertyName("tgt")]
    public string Tgt { get; set; } = string.Empty;

    [JsonPropertyName("repo_id")]
    public string RepoId { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("path")]
    public string Path { get; set; } = string.Empty;

    [JsonPropertyName("size_str")]
    public string SizeStr { get; set; } = string.Empty;

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }
}

public sealed class QuickMtDownloadProgressPayload
{
    [JsonPropertyName("pair_id")]
    public string PairId { get; set; } = string.Empty;

    [JsonPropertyName("percent")]
    public double Percent { get; set; }

    [JsonPropertyName("speed")]
    public string Speed { get; set; } = string.Empty;

    [JsonPropertyName("size")]
    public string Size { get; set; } = string.Empty;
}

public sealed class QuickMtDownloadStatusPayload
{
    [JsonPropertyName("pair_id")]
    public string PairId { get; set; } = string.Empty;

    [JsonPropertyName("status")]
    public string Status { get; set; } = string.Empty;
}

public sealed class QuickMtDownloadFinishedPayload
{
    [JsonPropertyName("pair_id")]
    public string PairId { get; set; } = string.Empty;

    [JsonPropertyName("success")]
    public bool Success { get; set; }

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;
}

public sealed class OcrHistoryItemDto
{
    [JsonPropertyName("id")]
    public int Id { get; set; }

    [JsonPropertyName("time")]
    public string Time { get; set; } = string.Empty;

    [JsonPropertyName("text")]
    public string Text { get; set; } = string.Empty;
}

public sealed class QuickTranslateResponse
{
    [JsonPropertyName("translated")]
    public string Translated { get; set; } = string.Empty;

    [JsonPropertyName("elapsed_s")]
    public double ElapsedS { get; set; }

    [JsonPropertyName("engine")]
    public string Engine { get; set; } = string.Empty;
}

/// <summary>
/// Canonical source/target languages, preview strings, font recommendations, and default model metadata.
/// </summary>
public static class TranslationLanguageCatalog
{
    public static readonly IReadOnlyList<SelectOption> SourceLanguages =
    [
        new("auto", "Auto Detect"),
        new("en", "English"),
        new("ja", "Japanese"),
        new("zh-CN", "Chinese (Simplified)"),
        new("zh-TW", "Chinese (Traditional)"),
        new("de", "German"),
        new("fr", "French"),
        new("es", "Spanish"),
        new("it", "Italian"),
        new("tr", "Turkish"),
        new("pt", "Portuguese"),
        new("nl", "Dutch"),
        new("pl", "Polish"),
        new("vi", "Vietnamese"),
        new("id", "Indonesian"),
        new("sv", "Swedish"),
        new("cs", "Czech"),
        new("ro", "Romanian"),
        new("hu", "Hungarian"),
        new("da", "Danish"),
        new("fi", "Finnish"),
        new("no", "Norwegian"),
        new("sk", "Slovak"),
        new("hr", "Croatian"),
        new("sl", "Slovenian"),
        new("lt", "Lithuanian"),
        new("lv", "Latvian"),
        new("et", "Estonian"),
        new("ca", "Catalan"),
        new("ms", "Malay"),
        new("tl", "Filipino"),
        new("sw", "Swahili"),
        new("af", "Afrikaans"),
        new("sq", "Albanian"),
        new("is", "Icelandic"),
    ];

    public static readonly IReadOnlyList<SelectOption> TargetLanguages =
    [
        new("tr", "Turkish"),
        new("en", "English"),
        new("ja", "Japanese"),
        new("de", "German"),
        new("fr", "French"),
        new("es", "Spanish"),
        new("ru", "Russian"),
        new("it", "Italian"),
        new("ko", "Korean"),
        new("zh-CN", "Chinese (Simplified)"),
        new("zh-TW", "Chinese (Traditional)"),
        new("pt", "Portuguese"),
        new("nl", "Dutch"),
        new("pl", "Polish"),
        new("ar", "Arabic"),
        new("vi", "Vietnamese"),
        new("th", "Thai"),
        new("hi", "Hindi"),
        new("id", "Indonesian"),
        new("uk", "Ukrainian"),
        new("sv", "Swedish"),
        new("el", "Greek"),
        new("cs", "Czech"),
        new("ro", "Romanian"),
        new("hu", "Hungarian"),
        new("da", "Danish"),
        new("fi", "Finnish"),
        new("no", "Norwegian"),
        new("sk", "Slovak"),
        new("bg", "Bulgarian"),
        new("hr", "Croatian"),
        new("sr", "Serbian"),
        new("sl", "Slovenian"),
        new("lt", "Lithuanian"),
        new("lv", "Latvian"),
        new("et", "Estonian"),
        new("ca", "Catalan"),
        new("he", "Hebrew"),
        new("fa", "Persian"),
        new("bn", "Bengali"),
        new("ta", "Tamil"),
        new("te", "Telugu"),
        new("ms", "Malay"),
        new("tl", "Filipino"),
        new("ur", "Urdu"),
        new("sw", "Swahili"),
        new("af", "Afrikaans"),
        new("sq", "Albanian"),
        new("is", "Icelandic"),
        new("be", "Belarusian"),
    ];

    private static readonly Dictionary<string, string> PreviewSamples = new(StringComparer.OrdinalIgnoreCase)
    {
        ["tr"] = "Merhaba Dünya (ğ, ü, ş, ı, ö, ç, İ)",
        ["en"] = "Hello World (A, B, C, a, b, c)",
        ["ja"] = "こんにちは世界 (漢字, ひらがな, カタカナ)",
        ["de"] = "Hallo Welt (ä, ö, ü, ß)",
        ["fr"] = "Bonjour le monde (é, à, è, ù, ç, ë, ï)",
        ["es"] = "Hola Mundo (ñ, á, é, í, ó, ú, ¿, ¡)",
        ["ru"] = "Привет, мир (ё, ж, ч, ш, щ, ъ, ы, ь, э, ю, я)",
        ["it"] = "Ciao Mondo (à, è, é, ì, ò, ù)",
        ["ko"] = "안녕하세요 세계 (가, 힣, 뜌, 쀍)",
        ["zh-cn"] = "你好世界 (简体中文)",
        ["zh-tw"] = "你好世界 (繁體中文)",
        ["pt"] = "Olá Mundo (ç, á, é, í, ó, ú, ã, õ)",
        ["nl"] = "Hallo Wereld (é, ë, ij)",
        ["pl"] = "Witaj Świecie (ą, ć, ę, ł, ń, ó, ś, ź, ż)",
        ["ar"] = "مرحبا بالعالم (العربية)",
        ["vi"] = "Xin chào thế giới (tiếng Việt)",
        ["th"] = "สวัสดีชาวโลก (ภาษาไทย)",
        ["hi"] = "नमस्ते दुनिया (हिंदी)",
        ["id"] = "Halo Dunia (Bahasa Indonesia)",
        ["uk"] = "Привіт, світ (українська)",
        ["sv"] = "Hej världen (å, ä, ö)",
        ["el"] = "Γεια σου κόσμε (Ελληνικά)",
        ["cs"] = "Ahoj světe (č, ď, ě, ň, ř, š, ť, ů, ž)",
        ["ro"] = "Salut Lume (ă, â, î, ș, ț)",
        ["hu"] = "Helló Világ (á, é, í, ó, ö, ő, ú, ü, ű)",
    };

    public static string GetPreviewSample(string? targetLangCode)
    {
        if (!string.IsNullOrWhiteSpace(targetLangCode) &&
            PreviewSamples.TryGetValue(targetLangCode.Trim(), out string? sample))
        {
            return sample;
        }

        return "Hello World";
    }

    public static IReadOnlyList<string> GetRecommendedFontsForLanguage(string? targetLangCode)
    {
        string code = (targetLangCode ?? "tr").Trim().ToLowerInvariant();
        return code switch
        {
            "ja" => ["Yu Gothic UI", "Meiryo", "MS Gothic", "BIZ UDPGothic"],
            "ko" => ["Malgun Gothic", "Batang", "Gulim"],
            "zh-cn" or "zh-tw" or "zh" => ["Microsoft YaHei", "SimSun", "SimHei"],
            "ru" or "uk" => ["Arial", "Times New Roman", "Consolas", "Courier New"],
            "ar" => ["Segoe UI", "Traditional Arabic", "Arial"],
            "th" => ["Leelawadee UI", "Tahoma", "Angsana New"],
            "hi" => ["Nirmala UI", "Mangal"],
            _ => ["Segoe UI", "Arial", "Roboto", "Open Sans", "Tahoma", "Trebuchet MS"],
        };
    }

    public static readonly IReadOnlyDictionary<string, SupportedModelDto> DefaultSupportedModels =
        new Dictionary<string, SupportedModelDto>(StringComparer.Ordinal)
        {
            ["Hy-MT3-1.8B-Q4_K_M.gguf"] = new()
            {
                Key = "Hy-MT3-1.8B-Q4_K_M.gguf",
                Title = "Hy-MT3 1.8B (Q4_K_M)",
                Family = "Hy-MT3",
                SizeStr = "1.26 GB",
                SizeBytes = 1348432160,
                VramReq = "~1.8 GB",
                Filename = "Hy-MT3-1.8B-Q4_K_M.gguf",
                Url = "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/main/Hy-MT3-1.8B-Q4_K_M.gguf?download=true",
                DescKey = "model_desc_hymt3_1_8b_q4",
                DescTr = "Hafif, çok hızlı ve 102 dil destekli yeni nesil yerel çeviri modeli (Hy-MT3 1.8B Q4).",
                DescEn = "Lightweight, ultra-fast next-gen local translation model supporting 102 languages (Hy-MT3 1.8B Q4).",
            },
            ["Hy-MT3-1.8B-Q8_0.gguf"] = new()
            {
                Key = "Hy-MT3-1.8B-Q8_0.gguf",
                Title = "Hy-MT3 1.8B (Q8_0)",
                Family = "Hy-MT3",
                SizeStr = "1.78 GB",
                SizeBytes = 1908528448,
                VramReq = "~2.4 GB",
                Filename = "Hy-MT3-1.8B-Q8_0.gguf",
                Url = "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/main/Hy-MT3-1.8B-Q8_0.gguf?download=true",
                DescKey = "model_desc_hymt3_1_8b_q8",
                DescTr = "Yüksek hassasiyetli 8-bit 102 dil destekli yerel çeviri modeli (Hy-MT3 1.8B Q8).",
                DescEn = "High-precision 8-bit local translation model supporting 102 languages (Hy-MT3 1.8B Q8).",
            },
            ["Hy-MT3-7B-Q4_K_M.gguf"] = new()
            {
                Key = "Hy-MT3-7B-Q4_K_M.gguf",
                Title = "Hy-MT3 7B (Q4_K_M)",
                Family = "Hy-MT3",
                SizeStr = "4.79 GB",
                SizeBytes = 5145531232,
                VramReq = "~5.8 GB",
                Filename = "Hy-MT3-7B-Q4_K_M.gguf",
                Url = "https://huggingface.co/tencent/Hy-MT3-7B-GGUF/resolve/main/Hy-MT3-7B-Q4_K_M.gguf?download=true",
                DescKey = "model_desc_hymt3_7b_q4",
                DescTr = "Gelişmiş çeviri doğruluğu, oyun yerelleştirme ve bağlam anlama (Hy-MT3 7B Q4).",
                DescEn = "Advanced translation accuracy, game localization & context understanding (Hy-MT3 7B Q4).",
            },
            ["gemma-4-E2B-it-S-TS-Q4_K_S.gguf"] = new()
            {
                Key = "gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
                Title = "Gemma 4 E2B-it (Q4_K_S)",
                Family = "Gemma 4",
                SizeStr = "2.40 GB",
                SizeBytes = 2577743872,
                VramReq = "~3.0 GB",
                Filename = "gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
                Url = "https://huggingface.co/TheStageAI/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-S-TS-Q4_K_S.gguf",
                DescKey = "model_desc_gemma4_e2b",
                DescTr = "Google Gemma 4 mimarili genel dil ve çeviri modeli (E2B).",
                DescEn = "Google Gemma 4 architecture general language & translation model (E2B).",
            },
            ["gemma-4-E4B-it-S-TS-Q4_K_S.gguf"] = new()
            {
                Key = "gemma-4-E4B-it-S-TS-Q4_K_S.gguf",
                Title = "Gemma 4 E4B-it (Q4_K_S)",
                Family = "Gemma 4",
                SizeStr = "3.75 GB",
                SizeBytes = 4026531840,
                VramReq = "~4.5 GB",
                Filename = "gemma-4-E4B-it-S-TS-Q4_K_S.gguf",
                Url = "https://huggingface.co/TheStageAI/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-S-TS-Q4_K_S.gguf",
                DescKey = "model_desc_gemma4_e4b",
                DescTr = "Google Gemma 4 yüksek akıl yürütme ve doğal çeviri modeli (E4B).",
                DescEn = "Google Gemma 4 advanced reasoning & natural translation model (E4B).",
            },
            ["plamo-3-translate-0.8b-Q4_K_M.gguf"] = new()
            {
                Key = "plamo-3-translate-0.8b-Q4_K_M.gguf",
                Title = "PLaMo 3 Translate 0.8B (Q4_K_M)",
                Family = "PLaMo 3",
                SizeStr = "547 MB",
                SizeBytes = 573126848,
                VramReq = "~1.0 GB",
                Filename = "plamo-3-translate-0.8b-Q4_K_M.gguf",
                Url = "https://huggingface.co/pfnet/plamo-3-translate-0.8b-GGUF/resolve/main/plamo-3-translate-0.8b-Q4_K_M.gguf?download=true",
                DescKey = "model_desc_plamo3_0_8b_q4",
                DescTr = "Ultra hafif, çok hızlı ve JA↔EN odaklı yerel çeviri modeli (PLaMo 3 Translate 0.8B).",
                DescEn = "Ultra-lightweight, fast JA↔EN focused local translation model (PLaMo 3 Translate 0.8B).",
            },
            ["plamo-3-translate-2b-Q4_K_M.gguf"] = new()
            {
                Key = "plamo-3-translate-2b-Q4_K_M.gguf",
                Title = "PLaMo 3 Translate 2B (Q4_K_M)",
                Family = "PLaMo 3",
                SizeStr = "1.68 GB",
                SizeBytes = 1807203040,
                VramReq = "~2.3 GB",
                Filename = "plamo-3-translate-2b-Q4_K_M.gguf",
                Url = "https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF/resolve/main/plamo-3-translate-2b-Q4_K_M.gguf?download=true",
                DescKey = "model_desc_plamo3_2b_q4",
                DescTr = "Gelişmiş JA↔EN ve çok dilli yüksek kaliteli yerel çeviri modeli (PLaMo 3 Translate 2B).",
                DescEn = "Advanced high-quality JA↔EN and multilingual local translation model (PLaMo 3 Translate 2B).",
            },
        };

    public static readonly QuickMtCatalogPayload DefaultQuickMtCatalog = BuildDefaultQuickMtCatalog();

    private static QuickMtCatalogPayload BuildDefaultQuickMtCatalog()
    {
        QuickMtLanguageDto[] languages =
        [
            new() { Code = "en", NameEn = "English", NameTr = "İngilizce" },
            new() { Code = "tr", NameEn = "Turkish", NameTr = "Türkçe" },
            new() { Code = "ja", NameEn = "Japanese", NameTr = "Japonca" },
            new() { Code = "zh", NameEn = "Chinese", NameTr = "Çince" },
            new() { Code = "ko", NameEn = "Korean", NameTr = "Korece" },
            new() { Code = "de", NameEn = "German", NameTr = "Almanca" },
            new() { Code = "fr", NameEn = "French", NameTr = "Fransızca" },
            new() { Code = "es", NameEn = "Spanish", NameTr = "İspanyolca" },
            new() { Code = "ru", NameEn = "Russian", NameTr = "Rusça" },
            new() { Code = "it", NameEn = "Italian", NameTr = "İtalyanca" },
            new() { Code = "pt", NameEn = "Portuguese", NameTr = "Portekizce" },
            new() { Code = "ar", NameEn = "Arabic", NameTr = "Arapça" },
            new() { Code = "bn", NameEn = "Bengali", NameTr = "Bengalce" },
            new() { Code = "cs", NameEn = "Czech", NameTr = "Çekçe" },
            new() { Code = "da", NameEn = "Danish", NameTr = "Danca" },
            new() { Code = "el", NameEn = "Greek", NameTr = "Yunanca" },
            new() { Code = "fa", NameEn = "Persian", NameTr = "Farsça" },
            new() { Code = "he", NameEn = "Hebrew", NameTr = "İbranice" },
            new() { Code = "hi", NameEn = "Hindi", NameTr = "Hintçe" },
            new() { Code = "hu", NameEn = "Hungarian", NameTr = "Macarca" },
            new() { Code = "id", NameEn = "Indonesian", NameTr = "Endonezce" },
            new() { Code = "is", NameEn = "Icelandic", NameTr = "İzlandaca" },
            new() { Code = "lv", NameEn = "Latvian", NameTr = "Letonca" },
            new() { Code = "pl", NameEn = "Polish", NameTr = "Lehçe" },
            new() { Code = "ro", NameEn = "Romanian", NameTr = "Rumence" },
            new() { Code = "sv", NameEn = "Swedish", NameTr = "İsveççe" },
            new() { Code = "th", NameEn = "Thai", NameTr = "Tayca" },
            new() { Code = "uk", NameEn = "Ukrainian", NameTr = "Ukraynaca" },
            new() { Code = "ur", NameEn = "Urdu", NameTr = "Urduca" },
            new() { Code = "vi", NameEn = "Vietnamese", NameTr = "Vietnamca" },
        ];

        var pairs = new List<QuickMtCatalogPairDto>();
        foreach (QuickMtLanguageDto lang in languages)
        {
            if (lang.Code == "en")
            {
                continue;
            }

            pairs.Add(new QuickMtCatalogPairDto
            {
                PairId = $"en-{lang.Code}",
                Src = "en",
                Tgt = lang.Code,
                RepoId = $"quickmt/quickmt-en-{lang.Code}",
                Title = $"English → {lang.NameEn}",
                ApproxSizeStr = "~385 MB",
            });
            pairs.Add(new QuickMtCatalogPairDto
            {
                PairId = $"{lang.Code}-en",
                Src = lang.Code,
                Tgt = "en",
                RepoId = $"quickmt/quickmt-{lang.Code}-en",
                Title = $"{lang.NameEn} → English",
                ApproxSizeStr = "~385 MB",
            });
        }

        return new QuickMtCatalogPayload
        {
            Pairs = pairs,
            Languages = languages.ToList(),
        };
    }
}

public sealed class InstalledGoogleFontDto
{
    [JsonPropertyName("family")]
    public string Family { get; set; } = string.Empty;

    [JsonPropertyName("slug")]
    public string Slug { get; set; } = string.Empty;

    [JsonPropertyName("source")]
    public string Source { get; set; } = "manual";

    [JsonPropertyName("dir")]
    public string Dir { get; set; } = string.Empty;

    [JsonPropertyName("regular_path")]
    public string RegularPath { get; set; } = string.Empty;

    [JsonPropertyName("bold_path")]
    public string BoldPath { get; set; } = string.Empty;

    [JsonPropertyName("subsets")]
    public List<string> Subsets { get; set; } = [];

    [JsonPropertyName("downloaded_at")]
    public string DownloadedAt { get; set; } = string.Empty;
}

public sealed class GoogleFontCatalogEntryDto
{
    [JsonPropertyName("family")]
    public string Family { get; set; } = string.Empty;

    [JsonPropertyName("category")]
    public string Category { get; set; } = string.Empty;

    [JsonPropertyName("subsets")]
    public List<string> Subsets { get; set; } = [];

    [JsonPropertyName("popularity")]
    public int Popularity { get; set; } = 99999;
}

public sealed class FontAutoStatusPayload
{
    [JsonPropertyName("phase")]
    public string Phase { get; set; } = "idle";

    [JsonPropertyName("target")]
    public string Target { get; set; } = string.Empty;

    [JsonPropertyName("armed")]
    public bool Armed { get; set; }

    [JsonPropertyName("family")]
    public string Family { get; set; } = string.Empty;

    [JsonPropertyName("confidence")]
    public double Confidence { get; set; }

    [JsonPropertyName("percent")]
    public int Percent { get; set; }

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;

    [JsonPropertyName("lang_verified")]
    public bool LangVerified { get; set; }
}
