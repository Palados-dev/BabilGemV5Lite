namespace BabilUI.Overlays.Box;

public enum StateChangeOrigin
{
    RemoteIpc,
    UserInteraction
}

public sealed record BacklogEntry(
    int Id,
    string Timestamp,
    string Text,
    string SourceText = "");
