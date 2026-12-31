using System.Collections.Concurrent;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows.Media;
using BabilDesktop.Shared.Ipc;

namespace BabilUI.Services;

/// <summary>
/// Loads portable Google Fonts from fonts/google/ privately into this process via FR_PRIVATE
/// without installing anything into Windows or requiring administrator privileges.
/// </summary>
public static class PortableFontLoader
{
    private const uint FrPrivate = 0x10;

    [DllImport("gdi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern int AddFontResourceExW(string lpszFilename, uint fl, IntPtr pdv);

    [DllImport("gdi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool RemoveFontResourceExW(string lpszFilename, uint fl, IntPtr pdv);

    private static readonly object SyncLock = new();
    private static readonly ConcurrentDictionary<string, FontFamily> SystemFontCache =
        new(StringComparer.OrdinalIgnoreCase);

    private static readonly Dictionary<string, FontFamily> PortableFontFamilies =
        new(StringComparer.OrdinalIgnoreCase);

    private static readonly HashSet<string> RegisteredFontFiles =
        new(StringComparer.OrdinalIgnoreCase);

    private static readonly FontFamily FallbackFontFamily = new("Segoe UI");

    private static List<InstalledGoogleFontDto> _installedFonts = [];

    public static event EventHandler? FontsChanged;

    public static IReadOnlyList<InstalledGoogleFontDto> GetInstalledFonts()
    {
        lock (SyncLock)
        {
            return _installedFonts.ToList();
        }
    }

    public static bool IsPortableFont(string? familyName)
    {
        if (string.IsNullOrWhiteSpace(familyName))
        {
            return false;
        }

        lock (SyncLock)
        {
            return PortableFontFamilies.ContainsKey(familyName.Trim());
        }
    }

    /// <summary>
    /// Scans fonts/google/manifest.json under the app directory and loads all present fonts privately.
    /// </summary>
    public static IReadOnlyList<InstalledGoogleFontDto> LoadFromDisk(string? appDirOverride = null)
    {
        string? appDir = BackendProcessHost.FindBabilAppDir(appDirOverride);
        if (string.IsNullOrWhiteSpace(appDir))
        {
            return GetInstalledFonts();
        }

        string googleDir = Path.Combine(appDir, "fonts", "google");
        string manifestPath = Path.Combine(googleDir, "manifest.json");
        var loaded = new List<InstalledGoogleFontDto>();

        if (File.Exists(manifestPath))
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(manifestPath));
                if (doc.RootElement.TryGetProperty("fonts", out JsonElement fontsObj) &&
                    fontsObj.ValueKind == JsonValueKind.Object)
                {
                    foreach (JsonProperty prop in fontsObj.EnumerateObject())
                    {
                        JsonElement val = prop.Value;
                        if (val.ValueKind != JsonValueKind.Object)
                        {
                            continue;
                        }

                        string family = val.TryGetProperty("family", out JsonElement fEl) ? fEl.GetString() ?? "" : "";
                        string slug = val.TryGetProperty("slug", out JsonElement sEl) ? sEl.GetString() ?? prop.Name : prop.Name;
                        string source = val.TryGetProperty("source", out JsonElement srcEl) ? srcEl.GetString() ?? "manual" : "manual";
                        string dirRel = val.TryGetProperty("dir", out JsonElement dEl) ? dEl.GetString() ?? slug : slug;
                        string downloadedAt = val.TryGetProperty("downloaded_at", out JsonElement daEl) ? daEl.GetString() ?? "" : "";

                        string regRel = "";
                        string boldRel = "";
                        if (val.TryGetProperty("files", out JsonElement filesEl) && filesEl.ValueKind == JsonValueKind.Object)
                        {
                            regRel = filesEl.TryGetProperty("regular", out JsonElement rEl) ? rEl.GetString() ?? "" : "";
                            boldRel = filesEl.TryGetProperty("bold", out JsonElement bEl) ? bEl.GetString() ?? "" : "";
                        }

                        if (string.IsNullOrWhiteSpace(family) || string.IsNullOrWhiteSpace(regRel))
                        {
                            continue;
                        }

                        string regAbs = ResolveAbsolute(googleDir, regRel);
                        if (!File.Exists(regAbs))
                        {
                            continue;
                        }

                        string boldAbs = string.IsNullOrWhiteSpace(boldRel) ? "" : ResolveAbsolute(googleDir, boldRel);
                        if (!string.IsNullOrEmpty(boldAbs) && !File.Exists(boldAbs))
                        {
                            boldAbs = "";
                        }

                        var subsets = new List<string>();
                        if (val.TryGetProperty("subsets", out JsonElement subEl) && subEl.ValueKind == JsonValueKind.Array)
                        {
                            foreach (JsonElement item in subEl.EnumerateArray())
                            {
                                string? s = item.GetString();
                                if (!string.IsNullOrWhiteSpace(s))
                                {
                                    subsets.Add(s);
                                }
                            }
                        }

                        loaded.Add(new InstalledGoogleFontDto
                        {
                            Family = family.Trim(),
                            Slug = slug.Trim(),
                            Source = source.Trim().ToLowerInvariant(),
                            Dir = ResolveAbsolute(googleDir, dirRel),
                            RegularPath = regAbs,
                            BoldPath = boldAbs,
                            Subsets = subsets,
                            DownloadedAt = downloadedAt
                        });
                    }
                }
            }
            catch
            {
                // Ignore corrupt manifest and keep current registry intact.
            }
        }

        loaded.Sort((a, b) =>
        {
            int srcCmp = (a.Source == "auto" ? 0 : 1).CompareTo(b.Source == "auto" ? 0 : 1);
            return srcCmp != 0 ? srcCmp : StringComparer.OrdinalIgnoreCase.Compare(a.Family, b.Family);
        });

        SyncInstalledFonts(loaded);
        return GetInstalledFonts();
    }

    /// <summary>
    /// Synchronizes private Win32 font registrations and live WPF FontFamily objects.
    /// </summary>
    public static void SyncInstalledFonts(IEnumerable<InstalledGoogleFontDto>? entries)
    {
        var list = entries?.Where(e => e is not null && !string.IsNullOrWhiteSpace(e.Family)).ToList() ?? [];
        bool changed = false;

        lock (SyncLock)
        {
            var nextFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var nextFamilies = new Dictionary<string, FontFamily>(StringComparer.OrdinalIgnoreCase);

            foreach (InstalledGoogleFontDto entry in list)
            {
                string regPath = entry.RegularPath;
                if (!string.IsNullOrWhiteSpace(regPath) && File.Exists(regPath))
                {
                    nextFiles.Add(regPath);
                    if (RegisteredFontFiles.Add(regPath))
                    {
                        try
                        {
                            AddFontResourceExW(regPath, FrPrivate, IntPtr.Zero);
                            changed = true;
                        }
                        catch
                        {
                            // Continue with WPF URI font resolution even if GDI private registration fails.
                        }
                    }
                }

                string boldPath = entry.BoldPath;
                if (!string.IsNullOrWhiteSpace(boldPath) && File.Exists(boldPath))
                {
                    nextFiles.Add(boldPath);
                    if (RegisteredFontFiles.Add(boldPath))
                    {
                        try
                        {
                            AddFontResourceExW(boldPath, FrPrivate, IntPtr.Zero);
                            changed = true;
                        }
                        catch
                        {
                            // Best-effort bold registration.
                        }
                    }
                }

                FontFamily? resolved = BuildPortableFontFamily(entry);
                if (resolved is not null)
                {
                    nextFamilies[entry.Family.Trim()] = resolved;
                }
            }

            foreach (string oldFile in RegisteredFontFiles.ToList())
            {
                if (!nextFiles.Contains(oldFile))
                {
                    try
                    {
                        RemoveFontResourceExW(oldFile, FrPrivate, IntPtr.Zero);
                    }
                    catch
                    {
                        // Ignore removal errors for already unloaded font resources.
                    }

                    RegisteredFontFiles.Remove(oldFile);
                    changed = true;
                }
            }

            if (PortableFontFamilies.Count != nextFamilies.Count ||
                _installedFonts.Count != list.Count ||
                !PortableFontFamilies.Keys.All(nextFamilies.ContainsKey))
            {
                changed = true;
            }

            PortableFontFamilies.Clear();
            foreach ((string k, FontFamily v) in nextFamilies)
            {
                PortableFontFamilies[k] = v;
            }

            _installedFonts = list;
        }

        if (changed)
        {
            FontsChanged?.Invoke(null, EventArgs.Empty);
        }
    }

    /// <summary>
    /// Resolves a portable Google FontFamily when installed, otherwise a cached system FontFamily.
    /// </summary>
    public static FontFamily ResolveFontFamily(string? familyName)
    {
        if (string.IsNullOrWhiteSpace(familyName) ||
            string.Equals(familyName.Trim(), "Default", StringComparison.OrdinalIgnoreCase))
        {
            return FallbackFontFamily;
        }

        string trimmed = familyName.Trim();
        lock (SyncLock)
        {
            if (PortableFontFamilies.TryGetValue(trimmed, out FontFamily? portable))
            {
                return portable;
            }
        }

        return SystemFontCache.GetOrAdd(trimmed, static key =>
        {
            try
            {
                string spec = key.Contains(',', StringComparison.Ordinal) ? key : $"{key}, Segoe UI";
                return new FontFamily(spec);
            }
            catch
            {
                return FallbackFontFamily;
            }
        });
    }

    private static FontFamily? BuildPortableFontFamily(InstalledGoogleFontDto entry)
    {
        string dir = !string.IsNullOrWhiteSpace(entry.Dir) && Directory.Exists(entry.Dir)
            ? entry.Dir
            : Path.GetDirectoryName(entry.RegularPath) ?? string.Empty;

        if (string.IsNullOrWhiteSpace(dir) || !Directory.Exists(dir))
        {
            return null;
        }

        try
        {
            string dirWithSlash = dir.EndsWith(Path.DirectorySeparatorChar) || dir.EndsWith(Path.AltDirectorySeparatorChar)
                ? dir
                : dir + Path.DirectorySeparatorChar;
            var baseUri = new Uri(dirWithSlash, UriKind.Absolute);

            ICollection<FontFamily> discovered = Fonts.GetFontFamilies(baseUri);
            if (discovered.Count > 0)
            {
                FontFamily? exact = discovered.FirstOrDefault(f =>
                    f.Source.EndsWith($"#{entry.Family}", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(f.FamilyNames.Values.FirstOrDefault(), entry.Family, StringComparison.OrdinalIgnoreCase));

                FontFamily picked = exact ?? discovered.First();
                string familyRef = picked.Source.Contains('#')
                    ? picked.Source.Substring(picked.Source.IndexOf('#') + 1)
                    : entry.Family;
                return new FontFamily(baseUri, $"./#{familyRef}, Segoe UI");
            }

            return new FontFamily(baseUri, $"./#{entry.Family}, Segoe UI");
        }
        catch
        {
            try
            {
                return new FontFamily($"{entry.Family}, Segoe UI");
            }
            catch
            {
                return null;
            }
        }
    }

    private static string ResolveAbsolute(string baseDir, string path) =>
        Path.IsPathRooted(path) ? Path.GetFullPath(path) : Path.GetFullPath(Path.Combine(baseDir, path));
}
