using BabilDesktop.Shared.Interop;

namespace BabilUI.Overlays.Box;

public enum BarVisualState
{
    Expanded,
    PeekLine,
    Hidden
}

public readonly record struct BarHoverDecision(BarVisualState VisualState, bool ShouldBeClickThrough);

/// <summary>
/// Evaluates cursor proximity against the control bar region to drive peek-line and auto-hide transitions.
/// </summary>
public sealed class BarAutoHideController
{
    private const double TriggerMarginDip = 10.0;

    private long? _leftAtMs;
    private long _revealLockUntilMs;

    public void ForceReveal(long nowMs, int graceMs = 0)
    {
        _leftAtMs = nowMs;
        _revealLockUntilMs = graceMs > 0 ? nowMs + graceMs : nowMs;
    }

    public void Reset()
    {
        _leftAtMs = null;
        _revealLockUntilMs = 0;
    }

    public BarHoverDecision Evaluate(
        BarVisibilityMode mode,
        PixelRect barBounds,
        int cursorX,
        int cursorY,
        double dpiScale,
        bool isDragging,
        bool anyFlyoutOpen,
        int hideDelayMs,
        long nowMs)
    {
        if (mode == BarVisibilityMode.Always)
        {
            _leftAtMs = null;
            return new BarHoverDecision(BarVisualState.Expanded, false);
        }

        if (isDragging || anyFlyoutOpen || nowMs < _revealLockUntilMs)
        {
            _leftAtMs = null;
            return new BarHoverDecision(BarVisualState.Expanded, false);
        }

        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;
        int margin = Math.Max(6, (int)Math.Ceiling(TriggerMarginDip * effectiveScale));

        bool insideTriggerZone =
            barBounds.Width > 0 &&
            barBounds.Height > 0 &&
            cursorX >= barBounds.X - margin &&
            cursorX <= barBounds.X + barBounds.Width + margin &&
            cursorY >= barBounds.Y - margin &&
            cursorY <= barBounds.Y + barBounds.Height + margin;

        if (insideTriggerZone)
        {
            _leftAtMs = null;
            return new BarHoverDecision(BarVisualState.Expanded, false);
        }

        _leftAtMs ??= nowMs;
        int clampedDelay = Math.Clamp(hideDelayMs, BoxOverlayState.MinBarHideDelayMs, BoxOverlayState.MaxBarHideDelayMs);
        if (nowMs - _leftAtMs.Value < clampedDelay)
        {
            return new BarHoverDecision(BarVisualState.Expanded, false);
        }

        BarVisualState collapsedState = mode == BarVisibilityMode.PeekLine
            ? BarVisualState.PeekLine
            : BarVisualState.Hidden;
        return new BarHoverDecision(collapsedState, true);
    }
}
