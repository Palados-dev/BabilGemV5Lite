using System.Windows;
using BabilDesktop.Shared.Interop;

namespace BabilUI.Overlays.Region;

/// <summary>
/// Normalizes interactive pointer coordinates into clamped physical screen coordinates [x1, y1, x2, y2].
/// </summary>
public static class RegionCoordinateMath
{
    public const double DefaultMinSelectionDip = 10.0;

    public static Rect NormalizeRect(Point a, Point b)
    {
        double x = Math.Min(a.X, b.X);
        double y = Math.Min(a.Y, b.Y);
        double w = Math.Abs(a.X - b.X);
        double h = Math.Abs(a.Y - b.Y);
        return new Rect(x, y, w, h);
    }

    public static bool IsSelectionValid(Rect localDipRect, double minSizeDip = DefaultMinSelectionDip) =>
        localDipRect.Width >= minSizeDip && localDipRect.Height >= minSizeDip;

    public static int[] LocalDipRectToPhysical(Rect localDipRect, PixelRect monitorPhysRect, double dpiScale)
    {
        double scale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;

        int maxW = Math.Max(1, monitorPhysRect.Width);
        int maxH = Math.Max(1, monitorPhysRect.Height);

        int relX1 = ClampInt((int)Math.Round(localDipRect.Left * scale), 0, maxW);
        int relY1 = ClampInt((int)Math.Round(localDipRect.Top * scale), 0, maxH);
        int relX2 = ClampInt((int)Math.Round(localDipRect.Right * scale), 0, maxW);
        int relY2 = ClampInt((int)Math.Round(localDipRect.Bottom * scale), 0, maxH);

        return
        [
            monitorPhysRect.X + Math.Min(relX1, relX2),
            monitorPhysRect.Y + Math.Min(relY1, relY2),
            monitorPhysRect.X + Math.Max(relX1, relX2),
            monitorPhysRect.Y + Math.Max(relY1, relY2),
        ];
    }

    private static int ClampInt(int value, int min, int max) =>
        value < min ? min : (value > max ? max : value);
}
