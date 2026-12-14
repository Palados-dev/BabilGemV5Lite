namespace BabilUI.Overlays.Toast;

public enum ToastTone
{
    Accent,
    Green,
    Red
}

public sealed record ToastVisualModel(string? Tag, string Body, ToastTone Tone, double BodyFontSize);

/// <summary>
/// Parses toast status strings into structured tag, body, typography size, and semantic tone.
/// </summary>
public static class ToastMessageClassifier
{
    public static ToastVisualModel Classify(string? rawMessage)
    {
        string msg = (rawMessage ?? string.Empty).Trim();
        if (msg.Length == 0)
        {
            return new ToastVisualModel(null, string.Empty, ToastTone.Accent, 14.0);
        }

        if (msg.StartsWith('[') && msg.Contains(" -> ", StringComparison.Ordinal))
        {
            int idx = msg.IndexOf(" -> ", StringComparison.Ordinal);
            string tag = msg[..idx].Trim();
            string body = msg[(idx + 4)..].Trim();
            return new ToastVisualModel(tag, body, DetectTextTone(body), 13.5);
        }

        int colonIdx = msg.IndexOf(": ", StringComparison.Ordinal);
        if (colonIdx > 0)
        {
            string tag = msg[..colonIdx].Trim().ToUpperInvariant();
            string body = msg[(colonIdx + 2)..].Trim();
            string upperBody = body.ToUpperInvariant();

            ToastTone tone = upperBody switch
            {
                "ON" or "AÇIK" or "TRUE" or "ENABLED" => ToastTone.Green,
                "OFF" or "KAPALI" or "FALSE" or "DISABLED" => ToastTone.Red,
                _ => DetectTextTone(body)
            };

            return new ToastVisualModel(tag, body, tone, 15.5);
        }

        return new ToastVisualModel(null, msg, DetectTextTone(msg), 14.0);
    }

    private static ToastTone DetectTextTone(string text)
    {
        string lower = text.ToLowerInvariant();
        if (lower.Contains("saved", StringComparison.Ordinal) ||
            lower.Contains("kaydedildi", StringComparison.Ordinal) ||
            lower.Contains('✓') ||
            lower.Contains("copied", StringComparison.Ordinal) ||
            lower.Contains("kopyalandı", StringComparison.Ordinal) ||
            lower.Contains("açık", StringComparison.Ordinal))
        {
            return ToastTone.Green;
        }

        if (lower.Contains("cancelled", StringComparison.Ordinal) ||
            lower.Contains("iptal", StringComparison.Ordinal) ||
            lower.Contains("hata", StringComparison.Ordinal) ||
            lower.Contains("error", StringComparison.Ordinal) ||
            lower.Contains("kapalı", StringComparison.Ordinal))
        {
            return ToastTone.Red;
        }

        return ToastTone.Accent;
    }
}
