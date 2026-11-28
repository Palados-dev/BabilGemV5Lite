using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilBoxOverlay.Models;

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

public sealed record GeometryDto(
    [property: JsonPropertyName("x")] double X,
    [property: JsonPropertyName("y")] double Y,
    [property: JsonPropertyName("width")] double Width,
    [property: JsonPropertyName("height")] double Height);

public sealed class BacklogItemDto
{
    [JsonPropertyName("id")]
    public int Id { get; set; }

    [JsonPropertyName("timestamp")]
    public string? Timestamp { get; set; }

    [JsonPropertyName("time")]
    public string? TimeFallback { get; set; }

    [JsonPropertyName("text")]
    public string? Text { get; set; }

    [JsonPropertyName("source_text")]
    public string? SourceText { get; set; }

    [JsonIgnore]
    public string EffectiveTimestamp =>
        !string.IsNullOrWhiteSpace(Timestamp)
            ? Timestamp.Trim()
            : (!string.IsNullOrWhiteSpace(TimeFallback) ? TimeFallback.Trim() : string.Empty);
}

public sealed class SetThemeCommand
{
    [JsonPropertyName("branch")]
    public string? Branch { get; set; }

    [JsonPropertyName("preset")]
    public string? Preset { get; set; }

    [JsonPropertyName("colors")]
    public Dictionary<string, string>? Colors { get; set; }
}

public sealed class SetConfigCommand
{
    [JsonPropertyName("mode")]
    public string? Mode { get; set; }

    [JsonPropertyName("locked")]
    public bool? Locked { get; set; }

    [JsonPropertyName("bg_opacity")]
    public double? BgOpacity { get; set; }

    [JsonPropertyName("text_opacity")]
    public double? TextOpacity { get; set; }

    [JsonPropertyName("font_family")]
    public string? FontFamily { get; set; }

    [JsonPropertyName("font_size")]
    public double? FontSize { get; set; }

    [JsonPropertyName("font_bold")]
    public bool? FontBold { get; set; }

    [JsonPropertyName("geometry")]
    public GeometryDto? Geometry { get; set; }

    [JsonPropertyName("bar_height")]
    public double? BarHeight { get; set; }

    [JsonPropertyName("max_backlog")]
    public int? MaxBacklog { get; set; }

    [JsonPropertyName("visible")]
    public bool? Visible { get; set; }

    [JsonPropertyName("bar_visibility")]
    public string? BarVisibility { get; set; }

    [JsonPropertyName("bar_hide_delay_ms")]
    public int? BarHideDelayMs { get; set; }

    [JsonPropertyName("font_stroke")]
    public bool? FontStroke { get; set; }

    [JsonPropertyName("text_align")]
    public string? TextAlign { get; set; }

    [JsonPropertyName("text_color")]
    public string? TextColor { get; set; }

    [JsonPropertyName("stroke_color")]
    public string? StrokeColor { get; set; }

    [JsonPropertyName("dynamic_expand")]
    public bool? DynamicExpand { get; set; }

    [JsonPropertyName("language")]
    public string? Language { get; set; }
}

public sealed class ShowTextCommand
{
    [JsonPropertyName("text")]
    public string? Text { get; set; }

    [JsonPropertyName("source_text")]
    public string? SourceText { get; set; }

    [JsonPropertyName("id")]
    public int? Id { get; set; }

    [JsonPropertyName("timestamp")]
    public string? Timestamp { get; set; }

    [JsonPropertyName("time")]
    public string? TimeFallback { get; set; }

    [JsonIgnore]
    public string? EffectiveTimestamp =>
        !string.IsNullOrWhiteSpace(Timestamp) ? Timestamp : TimeFallback;
}

public sealed class PushBacklogCommand
{
    [JsonPropertyName("entries")]
    public List<BacklogItemDto>? Entries { get; set; }
}

public sealed class SetLockCommand
{
    [JsonPropertyName("locked")]
    public bool Locked { get; set; }
}

public sealed class SetModeCommand
{
    [JsonPropertyName("mode")]
    public string? Mode { get; set; }
}

public sealed class SetBarVisibilityCommand
{
    [JsonPropertyName("bar_visibility")]
    public string? BarVisibility { get; set; }
}

public sealed record ReadyEvent(
    [property: JsonPropertyName("hwnds")] long[] Hwnds,
    [property: JsonPropertyName("bar_hwnd")] long BarHwnd,
    [property: JsonPropertyName("surface_hwnd")] long SurfaceHwnd,
    [property: JsonPropertyName("wda_verified")] bool WdaVerified,
    [property: JsonPropertyName("wda_values")] uint[] WdaValues)
{
    [JsonPropertyName("type")]
    public string Type => "ready";
}

public sealed record StateChangedEvent(
    [property: JsonPropertyName("mode")] string Mode,
    [property: JsonPropertyName("locked")] bool Locked,
    [property: JsonPropertyName("bg_opacity")] double BgOpacity,
    [property: JsonPropertyName("text_opacity")] double TextOpacity,
    [property: JsonPropertyName("font_family")] string FontFamily,
    [property: JsonPropertyName("font_size")] int FontSize,
    [property: JsonPropertyName("font_bold")] bool? FontBold = null,
    [property: JsonPropertyName("visible")] bool? Visible = null,
    [property: JsonPropertyName("font_stroke")] bool? FontStroke = null,
    [property: JsonPropertyName("bar_visibility")] string? BarVisibility = null,
    [property: JsonPropertyName("text_align")] string? TextAlign = null,
    [property: JsonPropertyName("text_color")] string? TextColor = null,
    [property: JsonPropertyName("stroke_color")] string? StrokeColor = null,
    [property: JsonPropertyName("dynamic_expand")] bool? DynamicExpand = null)
{
    [JsonPropertyName("type")]
    public string Type => "state_changed";
}

public sealed record GeometryChangedEvent(
    [property: JsonPropertyName("x")] int X,
    [property: JsonPropertyName("y")] int Y,
    [property: JsonPropertyName("width")] int Width,
    [property: JsonPropertyName("height")] int Height)
{
    [JsonPropertyName("type")]
    public string Type => "geometry_changed";
}

public sealed record BacklogSelectedEvent(
    [property: JsonPropertyName("id")] int Id,
    [property: JsonPropertyName("text")] string Text)
{
    [JsonPropertyName("type")]
    public string Type => "backlog_selected";
}

public sealed record ErrorEvent(
    [property: JsonPropertyName("code")] string Code,
    [property: JsonPropertyName("message")] string Message)
{
    [JsonPropertyName("type")]
    public string Type => "error";
}
