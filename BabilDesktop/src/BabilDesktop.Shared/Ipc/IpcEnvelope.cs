using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilDesktop.Shared.Ipc;

public static class IpcJson
{
    public static readonly JsonSerializerOptions Options = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        PropertyNameCaseInsensitive = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        WriteIndented = false,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping
    };
}

public sealed record IpcRequest(
    [property: JsonPropertyName("id")] long Id,
    [property: JsonPropertyName("cmd")] string Cmd,
    [property: JsonPropertyName("params")] object? Params = null)
{
    [JsonPropertyName("kind")]
    public string Kind => "req";
}

public sealed record IpcFireCommand(
    [property: JsonPropertyName("cmd")] string Cmd,
    [property: JsonPropertyName("params")] object? Params = null)
{
    [JsonPropertyName("kind")]
    public string Kind => "cmd";
}

public sealed class IpcError
{
    [JsonPropertyName("code")]
    public string Code { get; set; } = string.Empty;

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;
}

public sealed class IpcResponse
{
    [JsonPropertyName("kind")]
    public string Kind { get; set; } = "res";

    [JsonPropertyName("id")]
    public long Id { get; set; }

    [JsonPropertyName("ok")]
    public bool Ok { get; set; }

    [JsonPropertyName("data")]
    public JsonElement? Data { get; set; }

    [JsonPropertyName("error")]
    public IpcError? Error { get; set; }
}

public sealed class BootProgressPayload
{
    [JsonPropertyName("stage")]
    public string Stage { get; set; } = string.Empty;

    [JsonPropertyName("percent")]
    public int Percent { get; set; }

    [JsonPropertyName("detail")]
    public string Detail { get; set; } = string.Empty;
}

public sealed class ChromeStatusDto
{
    [JsonPropertyName("s1_ready")]
    public bool S1Ready { get; set; }

    [JsonPropertyName("s1_starting")]
    public bool S1Starting { get; set; }

    [JsonPropertyName("s1_engine")]
    public string? S1Engine { get; set; }

    [JsonPropertyName("s2_ready")]
    public bool S2Ready { get; set; }

    [JsonPropertyName("s2_starting")]
    public bool S2Starting { get; set; }

    [JsonPropertyName("s2_engine")]
    public string? S2Engine { get; set; }

    [JsonPropertyName("google_ready")]
    public bool GoogleReady { get; set; }

    [JsonPropertyName("google_starting")]
    public bool GoogleStarting { get; set; }
}

public sealed class TelemetryPayload
{
    [JsonPropertyName("vram_status")]
    public string VramStatus { get; set; } = "unloaded";

    [JsonPropertyName("loaded_model")]
    public string LoadedModel { get; set; } = string.Empty;

    [JsonPropertyName("ocr_count")]
    public int OcrCount { get; set; }

    [JsonPropertyName("trans_count")]
    public int TransCount { get; set; }

    [JsonPropertyName("chrome_status")]
    public ChromeStatusDto? ChromeStatus { get; set; }

    [JsonPropertyName("input_locked")]
    public bool InputLocked { get; set; }

    [JsonPropertyName("region_lock")]
    public bool RegionLock { get; set; } = true;

    [JsonPropertyName("current_profile_id")]
    public string? CurrentProfileId { get; set; }

    [JsonPropertyName("translation_engine")]
    public string? TranslationEngine { get; set; }

    [JsonPropertyName("inpaint_engine")]
    public string InpaintEngine { get; set; } = "manga_aot";

    [JsonPropertyName("use_cv2_inpaint")]
    public bool UseCv2Inpaint { get; set; } = true;

    [JsonPropertyName("live_subtitle_mode")]
    public bool LiveSubtitleMode { get; set; }

    [JsonPropertyName("live_inpaint_mode")]
    public bool LiveInpaintMode { get; set; }

    [JsonPropertyName("live_sub_tsuki_mode")]
    public bool LiveSubTsukiMode { get; set; }

    [JsonPropertyName("word_learning_enabled")]
    public bool WordLearningEnabled { get; set; }

    [JsonPropertyName("lunahook_connected")]
    public bool LunahookConnected { get; set; }

    [JsonPropertyName("lunahook_selected_process")]
    public string LunahookSelectedProcess { get; set; } = string.Empty;

    [JsonPropertyName("lunahook_selected_pid")]
    public int LunahookSelectedPid { get; set; }

    [JsonPropertyName("lunahook_target_arch")]
    public string LunahookTargetArch { get; set; } = "x64";

    [JsonPropertyName("magpie_scaling")]
    public bool MagpieScaling { get; set; }

    [JsonPropertyName("aot_loaded")]
    public bool AotLoaded { get; set; }

    [JsonPropertyName("lama_loaded")]
    public bool LamaLoaded { get; set; }

    [JsonPropertyName("ocr_loaded")]
    public bool OcrLoaded { get; set; }
}

public sealed class LogEntryDto
{
    [JsonPropertyName("ts")]
    public string Ts { get; set; } = string.Empty;

    [JsonPropertyName("text")]
    public string Text { get; set; } = string.Empty;

    [JsonPropertyName("formatted")]
    public string Formatted { get; set; } = string.Empty;

    [JsonPropertyName("is_raw")]
    public bool IsRaw { get; set; }

    [JsonPropertyName("count")]
    public int Count { get; set; }
}

public sealed class LogBatchPayload
{
    [JsonPropertyName("channel")]
    public string Channel { get; set; } = string.Empty;

    [JsonPropertyName("entries")]
    public List<LogEntryDto> Entries { get; set; } = [];
}
