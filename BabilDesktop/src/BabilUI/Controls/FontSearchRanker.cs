using System.Text;
using BabilDesktop.Shared.Ipc;

namespace BabilUI.Controls;

/// <summary>
/// Builds categorized font catalogs and ranks font search queries from closest match downward.
/// </summary>
public static class FontSearchRanker
{
    private static readonly char[] WordSeparators = [' ', '-', '_'];

    /// <summary>
    /// Builds an ordered catalog: Favorites (yellow), portable Google Fonts (cyan),
    /// language-recommended (green), then standard system fonts.
    /// </summary>
    public static List<FontOptionItem> BuildCatalog(
        IReadOnlyList<string> systemFonts,
        IEnumerable<string>? favoriteFonts,
        string? targetLang,
        bool includeDefault = true) =>
        BuildCatalog(systemFonts, favoriteFonts, targetLang, includeDefault, googleFonts: null);

    /// <summary>
    /// Builds an ordered catalog including optional portable auto-detected and downloaded Google Fonts.
    /// </summary>
    public static List<FontOptionItem> BuildCatalog(
        IReadOnlyList<string> systemFonts,
        IEnumerable<string>? favoriteFonts,
        string? targetLang,
        bool includeDefault,
        IEnumerable<InstalledGoogleFontDto>? googleFonts)
    {
        var result = new List<FontOptionItem>(systemFonts.Count + 24);
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var systemSet = new HashSet<string>(
            systemFonts.Where(s => !string.IsNullOrWhiteSpace(s)).Select(s => s.Trim()),
            StringComparer.OrdinalIgnoreCase);

        int favoriteCount = 0;
        if (favoriteFonts is not null)
        {
            foreach (string rawFav in favoriteFonts)
            {
                if (string.IsNullOrWhiteSpace(rawFav))
                {
                    continue;
                }

                string fav = rawFav.Trim();
                if (!includeDefault && string.Equals(fav, "Default", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                if (seen.Add(fav))
                {
                    result.Add(new FontOptionItem(fav, FontOptionCategory.Favorite, hasGroupDividerAbove: false));
                    favoriteCount++;
                }
            }
        }

        int googleCount = 0;
        if (googleFonts is not null)
        {
            var orderedGoogle = googleFonts
                .Where(g => g is not null && !string.IsNullOrWhiteSpace(g.Family))
                .OrderBy(g => string.Equals(g.Source, "auto", StringComparison.OrdinalIgnoreCase) ? 0 : 1)
                .ThenBy(g => g.Family, StringComparer.OrdinalIgnoreCase);

            foreach (InstalledGoogleFontDto g in orderedGoogle)
            {
                string fam = g.Family.Trim();
                if (seen.Add(fam))
                {
                    FontOptionCategory cat = string.Equals(g.Source, "auto", StringComparison.OrdinalIgnoreCase)
                        ? FontOptionCategory.GoogleAuto
                        : FontOptionCategory.GoogleManual;
                    bool divider = googleCount == 0 && favoriteCount > 0;
                    result.Add(new FontOptionItem(fam, cat, hasGroupDividerAbove: divider));
                    googleCount++;
                }
            }
        }

        int recommendedCount = 0;
        foreach (string rawRec in TranslationLanguageCatalog.GetRecommendedFontsForLanguage(targetLang))
        {
            if (string.IsNullOrWhiteSpace(rawRec))
            {
                continue;
            }

            string rec = rawRec.Trim();
            if (systemSet.Contains(rec) && seen.Add(rec))
            {
                bool divider = recommendedCount == 0 && (favoriteCount > 0 || googleCount > 0);
                result.Add(new FontOptionItem(rec, FontOptionCategory.Recommended, hasGroupDividerAbove: divider));
                recommendedCount++;
            }
        }

        bool needsStandardDivider = favoriteCount > 0 || googleCount > 0 || recommendedCount > 0;
        if (includeDefault && seen.Add("Default"))
        {
            result.Add(new FontOptionItem("Default", FontOptionCategory.Standard, hasGroupDividerAbove: needsStandardDivider));
            needsStandardDivider = false;
        }

        foreach (string sysFont in systemFonts
                     .Where(s => !string.IsNullOrWhiteSpace(s))
                     .Select(s => s.Trim())
                     .OrderBy(s => s, StringComparer.OrdinalIgnoreCase))
        {
            if (seen.Add(sysFont))
            {
                result.Add(new FontOptionItem(sysFont, FontOptionCategory.Standard, hasGroupDividerAbove: needsStandardDivider));
                needsStandardDivider = false;
            }
        }

        return result;
    }

    /// <summary>
    /// Ranks fonts by multi-tier similarity (exact, prefix, word-start, substring, subsequence, fuzzy).
    /// Returns the original catalog with dividers intact when the query is blank.
    /// </summary>
    public static List<FontOptionItem> Rank(IReadOnlyList<FontOptionItem> catalog, string? query)
    {
        if (string.IsNullOrWhiteSpace(query))
        {
            return catalog.ToList();
        }

        string normQuery = Normalize(query);
        if (normQuery.Length == 0)
        {
            return catalog.ToList();
        }

        string[] queryTokens = normQuery.Split(WordSeparators, StringSplitOptions.RemoveEmptyEntries);
        var scored = new List<(FontOptionItem Item, double Score)>(catalog.Count);

        foreach (FontOptionItem item in catalog)
        {
            string normName = Normalize(item.Name);
            double baseScore = ComputeMatchScore(normName, normQuery, queryTokens);
            if (baseScore <= 0)
            {
                continue;
            }

            double bonus = item.Category switch
            {
                FontOptionCategory.Favorite => 18.0,
                FontOptionCategory.GoogleAuto or FontOptionCategory.GoogleManual => 14.0,
                FontOptionCategory.Recommended => 10.0,
                _ => 0.0
            };

            scored.Add((item.WithoutDivider(), baseScore + bonus));
        }

        scored.Sort(static (a, b) =>
        {
            int cmp = b.Score.CompareTo(a.Score);
            if (cmp != 0)
            {
                return cmp;
            }

            cmp = a.Item.Name.Length.CompareTo(b.Item.Name.Length);
            if (cmp != 0)
            {
                return cmp;
            }

            return StringComparer.OrdinalIgnoreCase.Compare(a.Item.Name, b.Item.Name);
        });

        var ranked = new List<FontOptionItem>(scored.Count);
        foreach ((FontOptionItem item, _) in scored)
        {
            ranked.Add(item);
        }

        return ranked;
    }

    private static double ComputeMatchScore(string normName, string normQuery, string[] queryTokens)
    {
        if (normName.Length == 0)
        {
            return 0;
        }

        // Tier 6: Exact match.
        if (string.Equals(normName, normQuery, StringComparison.Ordinal))
        {
            return 1000.0;
        }

        // Tier 5: Prefix match scaled by query coverage.
        if (normName.StartsWith(normQuery, StringComparison.Ordinal))
        {
            double ratio = (double)normQuery.Length / normName.Length;
            return 850.0 + (100.0 * ratio);
        }

        string[] nameWords = normName.Split(WordSeparators, StringSplitOptions.RemoveEmptyEntries);

        // Tier 4: Word-start match or multi-token prefix match.
        double wordStartScore = ComputeWordStartScore(normQuery, queryTokens, nameWords);
        if (wordStartScore > 0)
        {
            return wordStartScore;
        }

        // Tier 3: Contiguous substring match.
        int subIdx = normName.IndexOf(normQuery, StringComparison.Ordinal);
        if (subIdx >= 0)
        {
            double posFactor = 1.0 - Math.Min(1.0, (double)subIdx / Math.Max(1, normName.Length));
            double ratio = (double)normQuery.Length / normName.Length;
            return 580.0 + (55.0 * posFactor) + (45.0 * ratio);
        }

        if (normQuery.Length < 2)
        {
            return 0;
        }

        // Tier 2: Ordered subsequence / acronym match.
        double subseqScore = ComputeSubsequenceScore(normName, normQuery, nameWords);
        if (subseqScore > 0)
        {
            return subseqScore;
        }

        // Tier 1: Fuzzy edit distance blended with bigram Dice similarity.
        return ComputeFuzzyScore(normName, normQuery, nameWords);
    }

    private static double ComputeWordStartScore(string normQuery, string[] queryTokens, string[] nameWords)
    {
        if (nameWords.Length == 0)
        {
            return 0;
        }

        for (int i = 0; i < nameWords.Length; i++)
        {
            if (nameWords[i].StartsWith(normQuery, StringComparison.Ordinal))
            {
                double earlyFactor = 1.0 - ((double)i / Math.Max(1, nameWords.Length));
                double coverage = (double)normQuery.Length / Math.Max(1, nameWords[i].Length);
                return 720.0 + (55.0 * earlyFactor) + (45.0 * coverage);
            }
        }

        if (queryTokens.Length > 1 && nameWords.Length >= queryTokens.Length)
        {
            var used = new bool[nameWords.Length];
            bool allMatched = true;
            bool inOrder = true;
            int lastIdx = -1;
            double coverageSum = 0;

            foreach (string token in queryTokens)
            {
                int foundIdx = -1;
                for (int j = 0; j < nameWords.Length; j++)
                {
                    if (!used[j] && nameWords[j].StartsWith(token, StringComparison.Ordinal))
                    {
                        foundIdx = j;
                        break;
                    }
                }

                if (foundIdx < 0)
                {
                    allMatched = false;
                    break;
                }

                if (foundIdx < lastIdx)
                {
                    inOrder = false;
                }

                used[foundIdx] = true;
                lastIdx = foundIdx;
                coverageSum += (double)token.Length / Math.Max(1, nameWords[foundIdx].Length);
            }

            if (allMatched)
            {
                double avgCoverage = coverageSum / queryTokens.Length;
                return 720.0 + (inOrder ? 55.0 : 25.0) + (45.0 * avgCoverage);
            }
        }

        return 0;
    }

    private static double ComputeSubsequenceScore(string normName, string normQuery, string[] nameWords)
    {
        int qIdx = 0;
        int prevMatch = -2;
        int totalGap = 0;
        int consecutiveHits = 0;
        int wordStartHits = 0;

        for (int i = 0; i < normName.Length && qIdx < normQuery.Length; i++)
        {
            if (normName[i] != normQuery[qIdx])
            {
                continue;
            }

            bool isWordStart = i == 0 || Array.IndexOf(WordSeparators, normName[i - 1]) >= 0;
            if (isWordStart)
            {
                wordStartHits++;
            }

            if (prevMatch >= 0)
            {
                int gap = i - prevMatch - 1;
                if (gap == 0)
                {
                    consecutiveHits++;
                }
                else
                {
                    totalGap += gap;
                }
            }

            prevMatch = i;
            qIdx++;
        }

        if (qIdx != normQuery.Length)
        {
            return 0;
        }

        // Strongly favor acronym matches like "tnr" -> "Times New Roman".
        bool isAcronym = wordStartHits == normQuery.Length && nameWords.Length >= normQuery.Length;
        double wordBonus = ((double)wordStartHits / normQuery.Length) * 70.0;
        double consecutiveBonus = ((double)consecutiveHits / Math.Max(1, normQuery.Length - 1)) * 35.0;
        double gapPenalty = Math.Min(55.0, totalGap * 2.5);
        double acronymBonus = isAcronym ? 25.0 : 0.0;

        double raw = 435.0 + wordBonus + consecutiveBonus + acronymBonus - gapPenalty;
        return Math.Clamp(raw, 420.0, 540.0);
    }

    private static double ComputeFuzzyScore(string normName, string normQuery, string[] nameWords)
    {
        int bestDist = DamerauLevenshtein(normQuery, normName);
        double bestEditSim = 1.0 - ((double)bestDist / Math.Max(normQuery.Length, normName.Length));

        int prefixLen = Math.Min(normName.Length, normQuery.Length + 1);
        if (prefixLen > 0)
        {
            int pDist = DamerauLevenshtein(normQuery, normName[..prefixLen]);
            double pSim = 1.0 - ((double)pDist / Math.Max(normQuery.Length, prefixLen));
            if (pDist < bestDist) bestDist = pDist;
            if (pSim > bestEditSim) bestEditSim = pSim;
        }

        foreach (string word in nameWords)
        {
            if (word.Length == 0)
            {
                continue;
            }

            int wDist = DamerauLevenshtein(normQuery, word);
            double wSim = 1.0 - ((double)wDist / Math.Max(normQuery.Length, word.Length));
            if (wDist < bestDist) bestDist = wDist;
            if (wSim > bestEditSim) bestEditSim = wSim;
        }

        double dice = BigramDiceCoefficient(normQuery, normName);
        double blended = (bestEditSim * 0.68) + (dice * 0.32);

        bool passesThreshold =
            blended >= 0.38 ||
            (normQuery.Length >= 3 && bestDist <= 1) ||
            (normQuery.Length >= 5 && bestDist <= 2);

        if (!passesThreshold)
        {
            return 0;
        }

        return Math.Clamp(100.0 + (blended * 300.0), 100.0, 400.0);
    }

    private static int DamerauLevenshtein(string source, string target)
    {
        int m = source.Length;
        int n = target.Length;
        if (m == 0) return n;
        if (n == 0) return m;

        var d = new int[m + 1, n + 1];
        for (int i = 0; i <= m; i++) d[i, 0] = i;
        for (int j = 0; j <= n; j++) d[0, j] = j;

        for (int i = 1; i <= m; i++)
        {
            for (int j = 1; j <= n; j++)
            {
                int cost = source[i - 1] == target[j - 1] ? 0 : 1;
                int val = Math.Min(
                    Math.Min(d[i - 1, j] + 1, d[i, j - 1] + 1),
                    d[i - 1, j - 1] + cost);

                if (i > 1 && j > 1 &&
                    source[i - 1] == target[j - 2] &&
                    source[i - 2] == target[j - 1])
                {
                    val = Math.Min(val, d[i - 2, j - 2] + 1);
                }

                d[i, j] = val;
            }
        }

        return d[m, n];
    }

    private static double BigramDiceCoefficient(string a, string b)
    {
        if (a.Length < 2 || b.Length < 2)
        {
            return 0;
        }

        var counts = new Dictionary<int, int>(a.Length);
        int totalA = a.Length - 1;
        int totalB = b.Length - 1;

        for (int i = 0; i < totalA; i++)
        {
            int key = (a[i] << 16) | a[i + 1];
            counts[key] = counts.TryGetValue(key, out int c) ? c + 1 : 1;
        }

        int common = 0;
        for (int i = 0; i < totalB; i++)
        {
            int key = (b[i] << 16) | b[i + 1];
            if (counts.TryGetValue(key, out int c) && c > 0)
            {
                common++;
                counts[key] = c - 1;
            }
        }

        return (2.0 * common) / (totalA + totalB);
    }

    private static string Normalize(string input)
    {
        string trimmed = input.Trim();
        if (trimmed.Length == 0)
        {
            return string.Empty;
        }

        var sb = new StringBuilder(trimmed.Length);
        foreach (char ch in trimmed)
        {
            switch (ch)
            {
                case 'ı':
                case 'İ':
                    sb.Append('i');
                    break;
                case '\u0307':
                    // Drop combining dot above left behind when lowercasing Turkish 'İ'.
                    break;
                default:
                    sb.Append(char.ToLowerInvariant(ch));
                    break;
            }
        }

        return sb.ToString();
    }
}
