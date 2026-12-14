using System.Text.Json.Serialization;

namespace BabilDesktop.Shared.Ipc;

public sealed class ToastShowPayload
{
    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;

    [JsonPropertyName("duration_s")]
    public double DurationS { get; set; } = 1.5;
}

public sealed class InpaintPresentPayload
{
    [JsonPropertyName("shm_name")]
    public string ShmName { get; set; } = string.Empty;

    [JsonPropertyName("slot")]
    public int Slot { get; set; }

    [JsonPropertyName("seq")]
    public long Seq { get; set; }

    [JsonPropertyName("x")]
    public int X { get; set; }

    [JsonPropertyName("y")]
    public int Y { get; set; }

    [JsonPropertyName("w")]
    public int W { get; set; }

    [JsonPropertyName("h")]
    public int H { get; set; }

    [JsonPropertyName("display_w")]
    public int DisplayW { get; set; }

    [JsonPropertyName("display_h")]
    public int DisplayH { get; set; }

    [JsonPropertyName("stride")]
    public int Stride { get; set; }

    [JsonPropertyName("byte_len")]
    public int ByteLen { get; set; }

    [JsonPropertyName("auto_hide_s")]
    public double? AutoHideS { get; set; }
}

public sealed class RequestRegionPayload
{
    [JsonPropertyName("purpose")]
    public string Purpose { get; set; } = "profile";

    [JsonPropertyName("target_id")]
    public string TargetId { get; set; } = string.Empty;
}

public sealed class OverlayFlagsPayload
{
    [JsonPropertyName("region_lock")]
    public bool RegionLock { get; set; } = true;

    [JsonPropertyName("live_subtitle_mode")]
    public bool LiveSubtitleMode { get; set; }
}

public sealed class BoxOverlayGeometryDto
{
    [JsonPropertyName("x")]
    public double X { get; set; }

    [JsonPropertyName("y")]
    public double Y { get; set; }

    [JsonPropertyName("width")]
    public double Width { get; set; }

    [JsonPropertyName("height")]
    public double Height { get; set; }
}

public sealed class BoxOverlayConfigPayload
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

    [JsonPropertyName("font_stroke")]
    public bool? FontStroke { get; set; }

    [JsonPropertyName("bar_visibility")]
    public string? BarVisibility { get; set; }

    [JsonPropertyName("bar_hide_delay_ms")]
    public int? BarHideDelayMs { get; set; }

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

    [JsonPropertyName("visible")]
    public bool? Visible { get; set; }

    [JsonPropertyName("geometry")]
    public BoxOverlayGeometryDto? Geometry { get; set; }

    [JsonPropertyName("bar_height")]
    public double? BarHeight { get; set; }

    [JsonPropertyName("max_backlog")]
    public int? MaxBacklog { get; set; }
}

public sealed class BoxOverlayThemePayload
{
    [JsonPropertyName("branch")]
    public string? Branch { get; set; }

    [JsonPropertyName("preset")]
    public string? Preset { get; set; }

    [JsonPropertyName("colors")]
    public Dictionary<string, string>? Colors { get; set; }
}

public sealed class BoxOverlayShowTextPayload
{
    [JsonPropertyName("text")]
    public string Text { get; set; } = string.Empty;

    [JsonPropertyName("source_text")]
    public string? SourceText { get; set; }

    [JsonPropertyName("id")]
    public int Id { get; set; }

    [JsonPropertyName("timestamp")]
    public string? Timestamp { get; set; }
}

public sealed class BoxOverlayBacklogItemDto
{
    [JsonPropertyName("id")]
    public int Id { get; set; }

    [JsonPropertyName("timestamp")]
    public string? Timestamp { get; set; }

    [JsonPropertyName("time")]
    public string? Time { get; set; }

    [JsonPropertyName("text")]
    public string? Text { get; set; }

    [JsonPropertyName("source_text")]
    public string? SourceText { get; set; }

    public string EffectiveTimestamp =>
        !string.IsNullOrWhiteSpace(Timestamp)
            ? Timestamp!
            : (Time ?? string.Empty);
}

public sealed class BoxOverlayBacklogPayload
{
    [JsonPropertyName("entries")]
    public List<BoxOverlayBacklogItemDto>? Entries { get; set; }
}

public sealed class BoxOverlayPreviewPayload
{
    [JsonPropertyName("visible")]
    public bool Visible { get; set; } = true;

    [JsonPropertyName("text")]
    public string? Text { get; set; }
}
