using System.ComponentModel;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace BabilUI.Localization;

/// <summary>
/// Embedded TR/EN localization provider with dynamic indexer notifications for live language switching.
/// </summary>
public sealed class Loc : INotifyPropertyChanged
{
    public static Loc Instance { get; } = new();

    private readonly IReadOnlyDictionary<string, string> _tr;
    private readonly IReadOnlyDictionary<string, string> _en;
    private string _currentLanguage = "tr";

    public event PropertyChangedEventHandler? PropertyChanged;

    private Loc()
    {
        _tr = LoadEmbeddedDictionary("strings.tr.json");
        _en = LoadEmbeddedDictionary("strings.en.json");
    }

    public string CurrentLanguage => _currentLanguage;

    public IReadOnlyDictionary<string, string> TurkishStrings => _tr;
    public IReadOnlyDictionary<string, string> EnglishStrings => _en;

    public string this[string key]
    {
        get
        {
            if (string.IsNullOrEmpty(key))
            {
                return string.Empty;
            }

            IReadOnlyDictionary<string, string> active = _currentLanguage == "en" ? _en : _tr;
            if (active.TryGetValue(key, out string? val) && !string.IsNullOrEmpty(val))
            {
                return val;
            }

            if (_tr.TryGetValue(key, out string? fallback) && !string.IsNullOrEmpty(fallback))
            {
                return fallback;
            }

            return key;
        }
    }

    public string Format(string key, params (string Name, object? Value)[] args)
    {
        string template = this[key];
        foreach ((string name, object? value) in args)
        {
            template = template.Replace($"{{{name}}}", value?.ToString() ?? string.Empty, StringComparison.Ordinal);
        }

        return template;
    }

    public void SetLanguage(string? language)
    {
        string normalized = string.Equals(language?.Trim(), "en", StringComparison.OrdinalIgnoreCase) ? "en" : "tr";
        if (string.Equals(_currentLanguage, normalized, StringComparison.Ordinal))
        {
            return;
        }

        _currentLanguage = normalized;
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(CurrentLanguage)));
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs("Item[]"));
    }

    public string FormatKeyDisplayName(string? rawKey)
    {
        if (string.IsNullOrWhiteSpace(rawKey))
        {
            return this["not_bound"];
        }

        string key = rawKey.Trim();
        if (key.StartsWith("mouse_", StringComparison.OrdinalIgnoreCase))
        {
            string suffix = key["mouse_".Length..].Replace('_', ' ');
            return $"Mouse {char.ToUpperInvariant(suffix[0])}{suffix[1..]}";
        }

        if (key.StartsWith("sc:", StringComparison.OrdinalIgnoreCase) &&
            int.TryParse(key[3..], out int scanCode))
        {
            int lParam = (scanCode << 16) | (1 << 25);
            var sb = new StringBuilder(128);
            if (GetKeyNameTextW(lParam, sb, sb.Capacity) > 0)
            {
                return sb.ToString().ToUpperInvariant();
            }

            return $"KEY {scanCode}";
        }

        return key.ToUpperInvariant();
    }

    private static IReadOnlyDictionary<string, string> LoadEmbeddedDictionary(string fileSuffix)
    {
        Assembly asm = typeof(Loc).Assembly;
        string? resName = asm.GetManifestResourceNames()
            .FirstOrDefault(n => n.EndsWith(fileSuffix, StringComparison.OrdinalIgnoreCase));
        if (resName is null)
        {
            return new Dictionary<string, string>(StringComparer.Ordinal);
        }

        using Stream? stream = asm.GetManifestResourceStream(resName);
        if (stream is null)
        {
            return new Dictionary<string, string>(StringComparer.Ordinal);
        }

        Dictionary<string, string>? parsed = JsonSerializer.Deserialize<Dictionary<string, string>>(stream);
        return parsed is not null
            ? new Dictionary<string, string>(parsed, StringComparer.Ordinal)
            : new Dictionary<string, string>(StringComparer.Ordinal);
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetKeyNameTextW(int lParam, StringBuilder lpString, int nSize);
}
