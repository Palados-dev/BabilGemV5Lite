using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilBoxOverlay.Models;

[JsonConverter(typeof(OverlayModeJsonConverter))]
public enum OverlayMode
{
    BarTop,
    BarBottom,
    Box
}

public static class OverlayModeExtensions
{
    public static string ToWireString(this OverlayMode mode) => mode switch
    {
        OverlayMode.BarTop => "bar_top",
        OverlayMode.BarBottom => "bar_bottom",
        OverlayMode.Box => "box",
        _ => "bar_top"
    };

    public static bool TryParseWire(string? value, out OverlayMode mode)
    {
        switch (value?.Trim().ToLowerInvariant())
        {
            case "bar_top":
                mode = OverlayMode.BarTop;
                return true;
            case "bar_bottom":
                mode = OverlayMode.BarBottom;
                return true;
            case "box":
                mode = OverlayMode.Box;
                return true;
            default:
                mode = OverlayMode.BarTop;
                return false;
        }
    }
}

public sealed class OverlayModeJsonConverter : JsonConverter<OverlayMode>
{
    public override OverlayMode Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        if (reader.TokenType != JsonTokenType.String)
        {
            throw new JsonException("Overlay mode must be a JSON string.");
        }

        string? raw = reader.GetString();
        if (!OverlayModeExtensions.TryParseWire(raw, out OverlayMode mode))
        {
            throw new JsonException($"Invalid overlay mode '{raw}'.");
        }

        return mode;
    }

    public override void Write(Utf8JsonWriter writer, OverlayMode value, JsonSerializerOptions options)
    {
        writer.WriteStringValue(value.ToWireString());
    }
}
