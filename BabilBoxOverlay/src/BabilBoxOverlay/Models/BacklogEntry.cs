namespace BabilBoxOverlay.Models;

public sealed record BacklogEntry(
    int Id,
    string Timestamp,
    string Text,
    string SourceText = "");
