namespace BabilDesktop.Shared.Interop;

public readonly record struct PixelRect(int X, int Y, int Width, int Height);

public readonly record struct OverlayGeometry(double X, double Y, double Width, double Height)
{
    public OverlayGeometry ClampDimensions(double minWidth = 480.0, double minHeight = 110.0) => new(
        X,
        Y,
        Math.Max(minWidth, Width),
        Math.Max(minHeight, Height));

    public PixelRect ToPixelRect(int minWidth = 480, int minHeight = 110) => new(
        (int)Math.Round(X),
        (int)Math.Round(Y),
        Math.Max(minWidth, (int)Math.Round(Width)),
        Math.Max(minHeight, (int)Math.Round(Height)));
}
