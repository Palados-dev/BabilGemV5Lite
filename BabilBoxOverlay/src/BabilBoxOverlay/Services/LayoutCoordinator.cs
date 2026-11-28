using BabilBoxOverlay.Interop;
using BabilBoxOverlay.Models;

namespace BabilBoxOverlay.Services;

public readonly record struct DualWindowLayout(
    PixelRect BarBounds,
    PixelRect SurfaceBounds,
    OverlayMode Mode);

/// <summary>
/// Computes and applies non-overlapping physical-pixel bounds for the dual-HWND overlay
/// and anchored owned flyout windows without OCR region clamping.
/// </summary>
public static class LayoutCoordinator
{
    public const int MinSurfaceHeight = 72;

    /// <summary>
    /// Computes DPI-scaled minimum physical bounds so controls (>=480 DIP wide) and bar height
    /// (34..48 DIP) never clip on high-DPI monitors while preserving 480x110 at 100% DPI.
    /// </summary>
    public static (int MinWidthPhys, int MinHeightPhys, int BarPhysHeight, int MinSurfacePhysHeight) ComputeMinimumBounds(
        double barHeightDip,
        double dpiScale)
    {
        double safeBarDip = double.IsFinite(barHeightDip) ? barHeightDip : OverlayState.DefaultBarHeight;
        double clampedBarDip = Math.Clamp(safeBarDip, OverlayState.MinBarHeight, OverlayState.MaxBarHeight);
        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;

        int minWidthPhys = (int)Math.Ceiling(OverlayState.MinWidth * effectiveScale);
        int barPhysH = Math.Max(28, (int)Math.Ceiling(clampedBarDip * effectiveScale));
        int minSurfacePhysH = (int)Math.Ceiling(MinSurfaceHeight * effectiveScale);
        int minHeightPhys = barPhysH + minSurfacePhysH;

        return (minWidthPhys, minHeightPhys, barPhysH, minSurfacePhysH);
    }

    /// <summary>
    /// Clamps dimensions to DPI-scaled minimum panel bounds and keeps the overlay within the
    /// virtual screen while preserving negative multi-monitor coordinates.
    /// </summary>
    public static PixelRect ClampToVirtualScreen(
        OverlayGeometry raw,
        PixelRect virtualScreen,
        double dpiScale = 1.0,
        double barHeightDip = OverlayState.DefaultBarHeight)
    {
        (int minWidthPhys, int minHeightPhys, _, _) = ComputeMinimumBounds(barHeightDip, dpiScale);
        int width = Math.Max(minWidthPhys, (int)Math.Round(raw.Width));
        int height = Math.Max(minHeightPhys, (int)Math.Round(raw.Height));
        int x = (int)Math.Round(raw.X);
        int y = (int)Math.Round(raw.Y);

        if (virtualScreen.Width >= width)
        {
            x = Math.Clamp(x, virtualScreen.X, virtualScreen.X + virtualScreen.Width - width);
        }

        if (virtualScreen.Height >= height)
        {
            y = Math.Clamp(y, virtualScreen.Y, virtualScreen.Y + virtualScreen.Height - height);
        }

        return new PixelRect(x, y, width, height);
    }

    /// <summary>
    /// Splits unified physical bounds into adjacent non-overlapping bar and surface rectangles.
    /// </summary>
    public static DualWindowLayout ComputeLayout(
        PixelRect unifiedBounds,
        double barHeightDip,
        double dpiScale,
        OverlayMode mode)
    {
        (int minWidthPhys, int minHeightPhys, int barPhysH, int minSurfacePhysH) =
            ComputeMinimumBounds(barHeightDip, dpiScale);

        int width = Math.Max(minWidthPhys, unifiedBounds.Width);
        int height = Math.Max(minHeightPhys, unifiedBounds.Height);
        int surfaceH = Math.Max(minSurfacePhysH, height - barPhysH);

        PixelRect barRect;
        PixelRect surfaceRect;

        if (mode == OverlayMode.BarTop)
        {
            surfaceRect = new PixelRect(unifiedBounds.X, unifiedBounds.Y, width, surfaceH);
            barRect = new PixelRect(unifiedBounds.X, unifiedBounds.Y + surfaceH, width, barPhysH);
        }
        else
        {
            barRect = new PixelRect(unifiedBounds.X, unifiedBounds.Y, width, barPhysH);
            surfaceRect = new PixelRect(unifiedBounds.X, unifiedBounds.Y + barPhysH, width, surfaceH);
        }

        return new DualWindowLayout(barRect, surfaceRect, mode);
    }

    /// <summary>
    /// Expands only the translation surface height to fit multi-line or large-font text
    /// without mutating the user's baseline configured geometry.
    /// </summary>
    public static DualWindowLayout ApplyDynamicHeight(
        DualWindowLayout baseLayout,
        int requiredSurfaceHeightPhys,
        PixelRect workArea)
    {
        if (requiredSurfaceHeightPhys <= baseLayout.SurfaceBounds.Height)
        {
            return baseLayout;
        }

        int barH = baseLayout.BarBounds.Height;
        int minSurfaceH = baseLayout.SurfaceBounds.Height;
        int maxTotalH = Math.Max(barH + minSurfaceH, (int)Math.Floor(workArea.Height * 0.80));
        int maxSurfaceCap = Math.Max(minSurfaceH, maxTotalH - barH);
        int targetSurfaceH = Math.Min(requiredSurfaceHeightPhys, maxSurfaceCap);
        int width = baseLayout.BarBounds.Width;
        int x = baseLayout.BarBounds.X;

        if (baseLayout.Mode == OverlayMode.BarTop)
        {
            int barY = baseLayout.BarBounds.Y;
            if (barY - targetSurfaceH < workArea.Y)
            {
                barY = Math.Min(workArea.Y + workArea.Height - barH, workArea.Y + targetSurfaceH);
            }

            int clampedSurfaceH = Math.Max(minSurfaceH, Math.Min(targetSurfaceH, Math.Max(minSurfaceH, barY - workArea.Y)));
            int surfaceY = Math.Max(workArea.Y, barY - clampedSurfaceH);
            return new DualWindowLayout(
                new PixelRect(x, barY, width, barH),
                new PixelRect(x, surfaceY, width, clampedSurfaceH),
                baseLayout.Mode);
        }
        else
        {
            int barY = baseLayout.BarBounds.Y;
            int workBottom = workArea.Y + workArea.Height;
            if (barY + barH + targetSurfaceH > workBottom)
            {
                barY = Math.Max(workArea.Y, workBottom - barH - targetSurfaceH);
            }

            int remainingBelow = Math.Max(minSurfaceH, workBottom - (barY + barH));
            int clampedSurfaceH = Math.Max(minSurfaceH, Math.Min(targetSurfaceH, remainingBelow));
            return new DualWindowLayout(
                new PixelRect(x, barY, width, barH),
                new PixelRect(x, barY + barH, width, clampedSurfaceH),
                baseLayout.Mode);
        }
    }

    public static void BringWindowToTopmost(IntPtr hwnd)
    {
        if (hwnd == IntPtr.Zero || !Win32Native.IsWindow(hwnd))
        {
            return;
        }

        Win32Native.SetWindowPos(
            hwnd,
            Win32Native.HWND_TOPMOST,
            0,
            0,
            0,
            0,
            Win32Native.SWP_NOMOVE | Win32Native.SWP_NOSIZE | Win32Native.SWP_NOACTIVATE);
    }

    /// <summary>
    /// Computes physical-pixel placement for owned flyout windows anchored to the control bar.
    /// </summary>
    public static PixelRect ComputeFlyoutBounds(
        PixelRect barBounds,
        int popupWidthPhys,
        int popupHeightPhys,
        OverlayMode mode,
        PixelRect workArea,
        bool alignRight = false)
    {
        int w = Math.Min(popupWidthPhys, Math.Max(200, workArea.Width - 16));
        int h = Math.Min(popupHeightPhys, Math.Max(140, workArea.Height - 16));

        int rawX = alignRight ? barBounds.X + barBounds.Width - w : barBounds.X;
        int x = Math.Clamp(rawX, workArea.X, Math.Max(workArea.X, workArea.X + workArea.Width - w));

        const int gap = 6;
        int preferAboveY = barBounds.Y - h - gap;
        int preferBelowY = barBounds.Y + barBounds.Height + gap;

        int y;
        if (mode == OverlayMode.BarTop)
        {
            y = preferAboveY >= workArea.Y
                ? preferAboveY
                : Math.Min(preferBelowY, workArea.Y + workArea.Height - h);
        }
        else
        {
            y = preferBelowY + h <= workArea.Y + workArea.Height
                ? preferBelowY
                : Math.Max(workArea.Y, preferAboveY);
        }

        y = Math.Clamp(y, workArea.Y, Math.Max(workArea.Y, workArea.Y + workArea.Height - h));
        return new PixelRect(x, y, w, h);
    }

    public static void PositionWindowPhysical(IntPtr hwnd, PixelRect rect)
    {
        if (hwnd == IntPtr.Zero || !Win32Native.IsWindow(hwnd))
        {
            return;
        }

        Win32Native.SetWindowPos(
            hwnd,
            Win32Native.HWND_TOPMOST,
            rect.X,
            rect.Y,
            rect.Width,
            rect.Height,
            Win32Native.SWP_NOACTIVATE);
    }

    /// <summary>
    /// Atomically positions the control bar and translation surface in a single Win32
    /// BeginDeferWindowPos pass to eliminate single-frame desync during drag/mode switches.
    /// </summary>
    public static void PositionDualWindowsPhysical(
        IntPtr barHwnd,
        PixelRect barBounds,
        IntPtr surfaceHwnd,
        PixelRect surfaceBounds)
    {
        bool barValid = barHwnd != IntPtr.Zero && Win32Native.IsWindow(barHwnd);
        bool surfValid = surfaceHwnd != IntPtr.Zero && Win32Native.IsWindow(surfaceHwnd);
        if (!barValid && !surfValid)
        {
            return;
        }

        if (barValid && surfValid)
        {
            IntPtr hdwp = Win32Native.BeginDeferWindowPos(2);
            if (hdwp != IntPtr.Zero)
            {
                hdwp = Win32Native.DeferWindowPos(
                    hdwp,
                    barHwnd,
                    Win32Native.HWND_TOPMOST,
                    barBounds.X,
                    barBounds.Y,
                    barBounds.Width,
                    barBounds.Height,
                    Win32Native.SWP_NOACTIVATE);
                if (hdwp != IntPtr.Zero)
                {
                    hdwp = Win32Native.DeferWindowPos(
                        hdwp,
                        surfaceHwnd,
                        Win32Native.HWND_TOPMOST,
                        surfaceBounds.X,
                        surfaceBounds.Y,
                        surfaceBounds.Width,
                        surfaceBounds.Height,
                        Win32Native.SWP_NOACTIVATE);
                }

                if (hdwp != IntPtr.Zero && Win32Native.EndDeferWindowPos(hdwp))
                {
                    return;
                }
            }
        }

        if (barValid) PositionWindowPhysical(barHwnd, barBounds);
        if (surfValid) PositionWindowPhysical(surfaceHwnd, surfaceBounds);
    }
}
