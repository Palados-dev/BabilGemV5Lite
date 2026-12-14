using System.Text.Json;
using System.Text.Json.Serialization;

namespace BabilDesktop.Shared.Theme;

/// <summary>
/// Serializable user-created custom theme profile stored in ocr_config.json.
/// </summary>
public sealed class SavedCustomTheme
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = string.Empty;

    [JsonPropertyName("name")]
    public string Name { get; set; } = string.Empty;

    [JsonPropertyName("branch")]
    public string Branch { get; set; } = "dark";

    [JsonPropertyName("colors")]
    public Dictionary<string, string> Colors { get; set; } = new(StringComparer.OrdinalIgnoreCase);

    public SavedCustomTheme Clone() => new()
    {
        Id = Id,
        Name = Name,
        Branch = Branch,
        Colors = new Dictionary<string, string>(Colors, StringComparer.OrdinalIgnoreCase)
    };

    public static List<SavedCustomTheme> ParseList(JsonElement arrayElem)
    {
        var list = new List<SavedCustomTheme>();
        if (arrayElem.ValueKind != JsonValueKind.Array)
        {
            return list;
        }

        var seenIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (JsonElement item in arrayElem.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object)
            {
                continue;
            }

            string id = item.TryGetProperty("id", out JsonElement idEl) && idEl.ValueKind == JsonValueKind.String
                ? (idEl.GetString() ?? string.Empty).Trim()
                : string.Empty;
            string name = item.TryGetProperty("name", out JsonElement nameEl) && nameEl.ValueKind == JsonValueKind.String
                ? (nameEl.GetString() ?? string.Empty).Trim()
                : string.Empty;
            if (string.IsNullOrEmpty(id) || string.IsNullOrEmpty(name) || !seenIds.Add(id))
            {
                continue;
            }

            string branch = item.TryGetProperty("branch", out JsonElement brEl) && brEl.ValueKind == JsonValueKind.String
                && string.Equals(brEl.GetString(), "light", StringComparison.OrdinalIgnoreCase)
                ? "light"
                : "dark";

            var colors = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (item.TryGetProperty("colors", out JsonElement colEl) && colEl.ValueKind == JsonValueKind.Object)
            {
                foreach (JsonProperty p in colEl.EnumerateObject())
                {
                    if (p.Value.ValueKind == JsonValueKind.String && p.Value.GetString() is { } val)
                    {
                        colors[p.Name] = val;
                    }
                }
            }

            list.Add(new SavedCustomTheme { Id = id, Name = name, Branch = branch, Colors = colors });
        }

        return list;
    }
}
