using System.Globalization;
using System.Text;
using BabilUI.Localization;

namespace BabilUI.Features.Search;

public sealed record SettingsSearchMatch(SettingsSearchEntry Entry, int Score);

/// <summary>
/// Bilingual (TR + EN) diacritic-insensitive relevance ranker ordering setting cards
/// from strongest exact/prefix matches down to broader token and typo-tolerant matches.
/// </summary>
public static class SettingsSearchEngine
{
    private static readonly char[] TokenSeparators =
        [' ', '\t', '\r', '\n', '-', '_', '/', '\\', ',', '.', ':', ';', '(', ')', '[', ']', '&', '→', '➔'];

    public static IReadOnlyList<SettingsSearchMatch> Search(
        string? rawQuery,
        IReadOnlyList<SettingsSearchEntry>? catalog = null,
        Loc? loc = null)
    {
        string normalizedQuery = NormalizeText(rawQuery);
        if (string.IsNullOrEmpty(normalizedQuery))
        {
            return [];
        }

        string[] queryTokens = Tokenize(normalizedQuery);
        if (queryTokens.Length == 0)
        {
            return [];
        }

        IReadOnlyList<SettingsSearchEntry> entries = catalog ?? SettingsSearchCatalog.Entries;
        Loc locale = loc ?? Loc.Instance;
        bool isTrActive = string.Equals(locale.CurrentLanguage, "tr", StringComparison.OrdinalIgnoreCase);
        IReadOnlyDictionary<string, string> primaryDict = isTrActive ? locale.TurkishStrings : locale.EnglishStrings;
        IReadOnlyDictionary<string, string> secondaryDict = isTrActive ? locale.EnglishStrings : locale.TurkishStrings;

        var ranked = new List<(SettingsSearchEntry Entry, int Score, int Order)>();
        for (int i = 0; i < entries.Count; i++)
        {
            SettingsSearchEntry entry = entries[i];
            int score = ScoreEntry(entry, normalizedQuery, queryTokens, primaryDict, secondaryDict);
            if (score > 0)
            {
                ranked.Add((entry, score, i));
            }
        }

        ranked.Sort((a, b) =>
        {
            int cmp = b.Score.CompareTo(a.Score);
            return cmp != 0 ? cmp : a.Order.CompareTo(b.Order);
        });

        return ranked.Select(r => new SettingsSearchMatch(r.Entry, r.Score)).ToList();
    }

    internal static string NormalizeText(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return string.Empty;
        }

        string lower = value.Trim().ToLower(CultureInfo.InvariantCulture);
        var sb = new StringBuilder(lower.Length);
        bool prevSpace = false;

        foreach (char ch in lower)
        {
            char mapped = ch switch
            {
                'ı' or 'İ' or 'î' or 'ï' or 'í' or 'ì' => 'i',
                'ş' or 'Ş' => 's',
                'ç' or 'Ç' => 'c',
                'ğ' or 'Ğ' => 'g',
                'ö' or 'Ö' or 'ô' or 'ó' or 'ò' => 'o',
                'ü' or 'Ü' or 'û' or 'ú' or 'ù' => 'u',
                'â' or 'á' or 'à' or 'ä' => 'a',
                'ê' or 'é' or 'è' or 'ë' => 'e',
                _ => ch,
            };

            if (char.IsWhiteSpace(mapped))
            {
                if (!prevSpace && sb.Length > 0)
                {
                    sb.Append(' ');
                    prevSpace = true;
                }
            }
            else if (mapped != '\u0307')
            {
                // Skip combining dot above produced by lowercasing Turkish 'İ'.
                sb.Append(mapped);
                prevSpace = false;
            }
        }

        return sb.ToString().Trim();
    }

    private static string[] Tokenize(string normalized) =>
        normalized.Split(TokenSeparators, StringSplitOptions.RemoveEmptyEntries);

    private static int ScoreEntry(
        SettingsSearchEntry entry,
        string query,
        string[] queryTokens,
        IReadOnlyDictionary<string, string> primaryDict,
        IReadOnlyDictionary<string, string> secondaryDict)
    {
        string primaryTitle = NormalizeText(Lookup(primaryDict, entry.TitleKey));
        string secondaryTitle = NormalizeText(Lookup(secondaryDict, entry.TitleKey));
        string primaryBreadcrumb = NormalizeText(
            $"{Lookup(primaryDict, entry.WorkspaceTitleKey)} {(entry.TabTitleKey is not null ? Lookup(primaryDict, entry.TabTitleKey) : string.Empty)}");
        string secondaryBreadcrumb = NormalizeText(
            $"{Lookup(secondaryDict, entry.WorkspaceTitleKey)} {(entry.TabTitleKey is not null ? Lookup(secondaryDict, entry.TabTitleKey) : string.Empty)}");

        var primaryLabels = new List<string>(entry.LabelKeys.Length);
        var secondaryLabels = new List<string>(entry.LabelKeys.Length);
        foreach (string key in entry.LabelKeys)
        {
            string p = NormalizeText(Lookup(primaryDict, key));
            if (!string.IsNullOrEmpty(p)) primaryLabels.Add(p);

            string s = NormalizeText(Lookup(secondaryDict, key));
            if (!string.IsNullOrEmpty(s)) secondaryLabels.Add(s);
        }

        var extraKeywords = new List<string>(entry.ExtraKeywords.Length);
        foreach (string kw in entry.ExtraKeywords)
        {
            string n = NormalizeText(kw);
            if (!string.IsNullOrEmpty(n)) extraKeywords.Add(n);
        }

        int score = 0;

        // 1. Whole-phrase match against primary and secondary titles.
        score += ScorePhrase(primaryTitle, query, exact: 1000, prefix: 650, wordPrefix: 520, contains: 400);
        score += ScorePhrase(secondaryTitle, query, exact: 780, prefix: 500, wordPrefix: 400, contains: 300);

        // 2. Whole-phrase match against individual controls/labels inside the card.
        int bestPrimaryLabel = 0;
        foreach (string lbl in primaryLabels)
        {
            int s = ScorePhrase(lbl, query, exact: 480, prefix: 360, wordPrefix: 310, contains: 240);
            if (s > bestPrimaryLabel) bestPrimaryLabel = s;
        }

        int bestSecondaryLabel = 0;
        foreach (string lbl in secondaryLabels)
        {
            int s = ScorePhrase(lbl, query, exact: 360, prefix: 270, wordPrefix: 230, contains: 175);
            if (s > bestSecondaryLabel) bestSecondaryLabel = s;
        }

        score += bestPrimaryLabel + (bestSecondaryLabel / 2);

        // 3. Whole-phrase match against curated domain keywords and breadcrumbs.
        int bestKeyword = 0;
        foreach (string kw in extraKeywords)
        {
            int s = ScorePhrase(kw, query, exact: 420, prefix: 300, wordPrefix: 260, contains: 180);
            if (s > bestKeyword) bestKeyword = s;
        }

        score += bestKeyword;
        score += ScorePhrase(primaryBreadcrumb, query, exact: 220, prefix: 180, wordPrefix: 150, contains: 110);
        score += ScorePhrase(secondaryBreadcrumb, query, exact: 160, prefix: 130, wordPrefix: 105, contains: 75);

        // 4. Token-level scoring (supports multi-word queries and partial/fuzzy relevance ordering).
        string[] primaryTitleTokens = Tokenize(primaryTitle);
        string[] secondaryTitleTokens = Tokenize(secondaryTitle);
        string[] primaryLabelTokens = primaryLabels.SelectMany(Tokenize).Distinct().ToArray();
        string[] secondaryLabelTokens = secondaryLabels.SelectMany(Tokenize).Distinct().ToArray();
        string[] keywordTokens = extraKeywords.SelectMany(Tokenize).Distinct().ToArray();
        string[] breadcrumbTokens = Tokenize(primaryBreadcrumb).Concat(Tokenize(secondaryBreadcrumb)).Distinct().ToArray();

        int matchedTokens = 0;
        int tokenBonus = 0;

        foreach (string qt in queryTokens)
        {
            int bestTokenScore = 0;
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, primaryTitleTokens, exact: 140, prefix: 105, contains: 65, fuzzy: 45));
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, secondaryTitleTokens, exact: 115, prefix: 85, contains: 55, fuzzy: 35));
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, primaryLabelTokens, exact: 95, prefix: 70, contains: 42, fuzzy: 28));
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, keywordTokens, exact: 90, prefix: 65, contains: 40, fuzzy: 26));
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, secondaryLabelTokens, exact: 75, prefix: 55, contains: 32, fuzzy: 20));
            bestTokenScore = Math.Max(bestTokenScore, ScoreTokenAgainstPool(qt, breadcrumbTokens, exact: 55, prefix: 40, contains: 24, fuzzy: 14));

            if (bestTokenScore > 0)
            {
                matchedTokens++;
                tokenBonus += bestTokenScore;
            }
        }

        // For multi-word queries, strongly reward matching every word; still keep partial matches below.
        if (queryTokens.Length > 1)
        {
            if (matchedTokens == queryTokens.Length)
            {
                score += tokenBonus + 180;
            }
            else if (matchedTokens > 0)
            {
                score += tokenBonus / 2;
            }
        }
        else
        {
            score += tokenBonus;
        }

        return score;
    }

    private static int ScorePhrase(string text, string query, int exact, int prefix, int wordPrefix, int contains)
    {
        if (string.IsNullOrEmpty(text) || string.IsNullOrEmpty(query))
        {
            return 0;
        }

        if (string.Equals(text, query, StringComparison.Ordinal))
        {
            return exact;
        }

        if (text.StartsWith(query, StringComparison.Ordinal))
        {
            return prefix;
        }

        int idx = text.IndexOf(query, StringComparison.Ordinal);
        if (idx > 0)
        {
            char before = text[idx - 1];
            return char.IsLetterOrDigit(before) ? contains : wordPrefix;
        }

        return 0;
    }

    private static int ScoreTokenAgainstPool(
        string queryToken,
        string[] pool,
        int exact,
        int prefix,
        int contains,
        int fuzzy)
    {
        int best = 0;
        bool allowFuzzy = queryToken.Length >= 4;

        foreach (string word in pool)
        {
            if (string.Equals(word, queryToken, StringComparison.Ordinal))
            {
                return exact;
            }

            if (word.StartsWith(queryToken, StringComparison.Ordinal))
            {
                best = Math.Max(best, prefix);
            }
            else if (queryToken.Length >= 3 && word.Contains(queryToken, StringComparison.Ordinal))
            {
                best = Math.Max(best, contains);
            }
            else if (allowFuzzy && best < fuzzy && Math.Abs(word.Length - queryToken.Length) <= 1 && IsWithinEditDistanceOne(queryToken, word))
            {
                best = Math.Max(best, fuzzy);
            }
        }

        return best;
    }

    private static bool IsWithinEditDistanceOne(string a, string b)
    {
        int la = a.Length;
        int lb = b.Length;
        if (Math.Abs(la - lb) > 1)
        {
            return false;
        }

        int i = 0;
        int j = 0;
        int edits = 0;

        while (i < la && j < lb)
        {
            if (a[i] == b[j])
            {
                i++;
                j++;
                continue;
            }

            // Allow a single adjacent character transposition (e.g. "inpiant" vs "inpaint").
            if (edits == 0 && i + 1 < la && j + 1 < lb && a[i] == b[j + 1] && a[i + 1] == b[j])
            {
                edits++;
                i += 2;
                j += 2;
                continue;
            }

            edits++;
            if (edits > 1)
            {
                return false;
            }

            if (la > lb) i++;
            else if (lb > la) j++;
            else
            {
                i++;
                j++;
            }
        }

        if (i < la || j < lb)
        {
            edits++;
        }

        return edits <= 1;
    }

    private static string Lookup(IReadOnlyDictionary<string, string> dict, string key) =>
        dict.TryGetValue(key, out string? val) ? val : string.Empty;
}
