using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilBoxOverlay.Models;

[JsonConverter(typeof(BarVisibilityModeJsonConverter))]
public enum BarVisibilityMode
{
    Always,
    PeekLine,
    AutoHide
}

[JsonConverter(typeof(TextAlignmentModeJsonConverter))]
public enum TextAlignmentMode
{
    Center,
    Left
}

public static class BarVisibilityModeExtensions
{
    public static string ToWireString(this BarVisibilityMode mode) => mode switch
    {
        BarVisibilityMode.Always => "always",
        BarVisibilityMode.PeekLine => "peek_line",
        BarVisibilityMode.AutoHide => "auto_hide",
        _ => "peek_line"
    };

    public static bool TryParseWire(string? value, out BarVisibilityMode mode)
    {
        switch (value?.Trim().ToLowerInvariant())
        {
            case "always":
                mode = BarVisibilityMode.Always;
                return true;
            case "peek_line":
                mode = BarVisibilityMode.PeekLine;
                return true;
            case "auto_hide":
                mode = BarVisibilityMode.AutoHide;
                return true;
            default:
                mode = BarVisibilityMode.PeekLine;
                return false;
        }
    }

    public static BarVisibilityMode Next(this BarVisibilityMode mode) => mode switch
    {
        BarVisibilityMode.Always => BarVisibilityMode.PeekLine,
        BarVisibilityMode.PeekLine => BarVisibilityMode.AutoHide,
        BarVisibilityMode.AutoHide => BarVisibilityMode.Always,
        _ => BarVisibilityMode.PeekLine
    };
}

public static class TextAlignmentModeExtensions
{
    public static string ToWireString(this TextAlignmentMode align) => align switch
    {
        TextAlignmentMode.Center => "center",
        TextAlignmentMode.Left => "left",
        _ => "center"
    };

    public static bool TryParseWire(string? value, out TextAlignmentMode align)
    {
        switch (value?.Trim().ToLowerInvariant())
        {
            case "center":
                align = TextAlignmentMode.Center;
                return true;
            case "left":
                align = TextAlignmentMode.Left;
                return true;
            default:
                align = TextAlignmentMode.Center;
                return false;
        }
    }
}

public sealed class BarVisibilityModeJsonConverter : JsonConverter<BarVisibilityMode>
{
    public override BarVisibilityMode Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        if (reader.TokenType != JsonTokenType.String)
        {
            throw new JsonException("Bar visibility mode must be a JSON string.");
        }

        string? raw = reader.GetString();
        if (!BarVisibilityModeExtensions.TryParseWire(raw, out BarVisibilityMode mode))
        {
            throw new JsonException($"Invalid bar visibility mode '{raw}'.");
        }

        return mode;
    }

    public override void Write(Utf8JsonWriter writer, BarVisibilityMode value, JsonSerializerOptions options)
    {
        writer.WriteStringValue(value.ToWireString());
    }
}

public sealed class TextAlignmentModeJsonConverter : JsonConverter<TextAlignmentMode>
{
    public override TextAlignmentMode Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        if (reader.TokenType != JsonTokenType.String)
        {
            throw new JsonException("Text alignment mode must be a JSON string.");
        }

        string? raw = reader.GetString();
        if (!TextAlignmentModeExtensions.TryParseWire(raw, out TextAlignmentMode align))
        {
            throw new JsonException($"Invalid text alignment mode '{raw}'.");
        }

        return align;
    }

    public override void Write(Utf8JsonWriter writer, TextAlignmentMode value, JsonSerializerOptions options)
    {
        writer.WriteStringValue(value.ToWireString());
    }
}
