using System.Diagnostics;
using System.Windows;
using System.Windows.Controls.Primitives;
using System.Windows.Threading;
using BabilBoxOverlay.Interop;
using BabilBoxOverlay.Models;
using BabilBoxOverlay.Services;
using BabilBoxOverlay.Views;

namespace BabilBoxOverlay.Windows;

/// <summary>
/// Interactive DWM-glass control bar window owning the click-through TranslationSurfaceWindow
/// and WDA-verified flyout windows (BacklogPopupWindow, FontPickerWindow, OpacityFlyoutWindow).
/// </summary>
public partial class ControlBarWindow : Window
{
    private enum DragKind
    {
        None,
        Move,
        ResizeLeft,
        ResizeRight,
        ResizeCorner
    }

    private readonly OverlayState _state;
    private readonly Action<string, string>? _onError;
    private readonly Stopwatch _dragEmitTimer = Stopwatch.StartNew();
    private readonly Stopwatch _hoverClock = Stopwatch.StartNew();
    private readonly BarAutoHideController _autoHideController = new();
    private readonly DispatcherTimer _hoverTimer;

    private DragKind _activeDrag = DragKind.None;
    private Win32Native.POINT _dragStartCursor;
    private OverlayGeometry _dragStartGeom;
    private OverlayGeometry _pendingDragGeom;
    private long _lastEmitMs;

    private PixelRect _currentBarBounds;
    private double _currentDpiScale = 1.0;
    private BarVisualState _lastVisualState = BarVisualState.Expanded;
    private bool _lastClickThrough;
    private BarVisibilityMode _lastKnownBarVisibility = BarVisibilityMode.PeekLine;
    private bool _lastKnownVisible;

    public DwmWindowHelper DwmHelper { get; }
    public TranslationSurfaceWindow SurfaceWindow { get; }
    public BacklogPopupWindow BacklogWindow { get; }
    public FontPickerWindow FontWindow { get; }
    public OpacityFlyoutWindow OpacityWindow { get; }

    public ControlBarView View => BarView;

    public ControlBarWindow(OverlayState state, Action<string, string>? onError = null)
    {
        _state = state ?? throw new ArgumentNullException(nameof(state));
        _onError = onError;

        InitializeComponent();
        DwmHelper = new DwmWindowHelper(this, clickThrough: false, onError: _onError);

        SurfaceWindow = new TranslationSurfaceWindow(_onError);
        BacklogWindow = new BacklogPopupWindow(_onError);
        FontWindow = new FontPickerWindow(_onError);
        OpacityWindow = new OpacityFlyoutWindow(_onError);

        _hoverTimer = new DispatcherTimer(DispatcherPriority.Background, Dispatcher)
        {
            Interval = TimeSpan.FromMilliseconds(40)
        };
        _hoverTimer.Tick += OnHoverTimerTick;

        WireBarEvents();
        WirePopupEvents();
        WireStateEvents();
    }

    /// <summary>
    /// Pre-creates HWNDs for the control bar, translation surface, and all owned popups,
    /// enforcing DWM glass + WDA_EXCLUDEFROMCAPTURE (0x11) on every HWND immediately.
    /// </summary>
    public (long[] Hwnds, long BarHwnd, long SurfaceHwnd, bool WdaVerified, uint[] WdaValues) InitializeAllWindows()
    {
        IntPtr barHwnd = DwmHelper.EnsureInitializedHandle();
        IntPtr surfaceHwnd = SurfaceWindow.EnsureInitializedHandle(barHwnd);

        BacklogWindow.Owner = this;
        FontWindow.Owner = this;
        OpacityWindow.Owner = this;

        IntPtr backlogHwnd = BacklogWindow.DwmHelper.EnsureInitializedHandle();
        IntPtr fontHwnd = FontWindow.DwmHelper.EnsureInitializedHandle();
        IntPtr opacityHwnd = OpacityWindow.DwmHelper.EnsureInitializedHandle();

        bool barOk = DwmHelper.VerifyAffinity();
        bool surfOk = SurfaceWindow.VerifyAffinity();
        bool backlogOk = BacklogWindow.DwmHelper.VerifyAffinity();
        bool fontOk = FontWindow.DwmHelper.VerifyAffinity();
        bool opacityOk = OpacityWindow.DwmHelper.VerifyAffinity();

        long[] hwnds =
        [
            barHwnd.ToInt64(),
            surfaceHwnd.ToInt64(),
            backlogHwnd.ToInt64(),
            fontHwnd.ToInt64(),
            opacityHwnd.ToInt64()
        ];
        uint[] wdaValues =
        [
            DwmHelper.LastAffinity,
            SurfaceWindow.LastAffinity,
            BacklogWindow.DwmHelper.LastAffinity,
            FontWindow.DwmHelper.LastAffinity,
            OpacityWindow.DwmHelper.LastAffinity
        ];
        bool allVerified = barOk && surfOk && backlogOk && fontOk && opacityOk;

        OverlayStateSnapshot snap = _state.Snapshot;
        snap.Theme.ApplyToResources(Application.Current.Resources);
        ApplySnapshotToUi(snap, applyGeometry: true);

        return (hwnds, barHwnd.ToInt64(), surfaceHwnd.ToInt64(), allVerified, wdaValues);
    }

    public void ShowInitial()
    {
        OverlayStateSnapshot snap = _state.Snapshot;
        if (snap.Visible)
        {
            (double dpiScale, _) = ApplyGeometryLayout(snap);
            SurfaceWindow.ApplyState(snap, dpiScale);
            Show();
            SurfaceWindow.Show();
            ApplySnapshotToUi(snap, applyGeometry: true);
            _autoHideController.ForceReveal(_hoverClock.ElapsedMilliseconds);
            SyncHoverTimerState(snap);
        }
    }

    public void CloseAllOwnedWindows()
    {
        _hoverTimer.Stop();
        _hoverTimer.Tick -= OnHoverTimerTick;

        _state.StateChanged -= OnStateChanged;
        _state.GeometryChanged -= OnGeometryChanged;
        _state.ThemeChanged -= OnThemeChanged;

        OpacityWindow.Close();
        FontWindow.Close();
        BacklogWindow.Close();
        SurfaceWindow.Close();
        Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        SurfaceWindow.Dispose();
        base.OnClosed(e);
    }

    protected override void OnDpiChanged(DpiScale oldDpi, DpiScale newDpi)
    {
        base.OnDpiChanged(oldDpi, newDpi);
        double scale = double.IsFinite(newDpi.DpiScaleX) && newDpi.DpiScaleX >= 0.5
            ? newDpi.DpiScaleX
            : 1.0;

        if (_activeDrag != DragKind.None)
        {
            ApplyPhysicalGeometry(_pendingDragGeom, _state.Snapshot.BarHeight, _state.Snapshot.Mode, scale);
            SurfaceWindow.ApplyState(_state.Snapshot, scale);
            return;
        }

        ApplyGeometryLayout(_state.Snapshot, scale);
        SurfaceWindow.ApplyState(_state.Snapshot, scale);
    }

    private void WireBarEvents()
    {
        BarView.ModeSelected += mode => _state.SetMode(mode, StateChangeOrigin.UserInteraction);
        BarView.FontSizeDeltaRequested += delta =>
        {
            OverlayStateSnapshot snap = _state.Snapshot;
            _state.SetFont(null, snap.FontSize + delta, null, StateChangeOrigin.UserInteraction);
        };
        BarView.BgOpacityChanged += val => _state.SetBgOpacity(val, StateChangeOrigin.UserInteraction);
        BarView.TextOpacityChanged += val => _state.SetTextOpacity(val, StateChangeOrigin.UserInteraction);
        BarView.BarVisibilityCycleRequested += () =>
        {
            BarVisibilityMode next = _state.Snapshot.BarVisibility.Next();
            _state.SetBarVisibility(next, StateChangeOrigin.UserInteraction);
        };
        BarView.DynamicExpandToggled += () => _state.SetDynamicExpand(!_state.Snapshot.DynamicExpand, StateChangeOrigin.UserInteraction);
        BarView.LockToggled += () => _state.SetLocked(!_state.Snapshot.Locked, StateChangeOrigin.UserInteraction);
        BarView.HideRequested += () => _state.SetVisible(false, StateChangeOrigin.UserInteraction);

        BarView.BacklogRequested += ToggleBacklogPopup;
        BarView.FontPickerRequested += ToggleFontPopup;
        BarView.OpacityFlyoutRequested += ToggleOpacityPopup;

        BarView.MoveDragStarted += (_, _) => BeginDrag(DragKind.Move);
        BarView.MoveDragDelta += (_, _) => UpdateDrag();
        BarView.MoveDragCompleted += (_, _) => EndDrag();

        BarView.ResizeLeftDragStarted += (_, _) => BeginDrag(DragKind.ResizeLeft);
        BarView.ResizeLeftDragDelta += (_, _) => UpdateDrag();
        BarView.ResizeLeftDragCompleted += (_, _) => EndDrag();

        BarView.ResizeRightDragStarted += (_, _) => BeginDrag(DragKind.ResizeRight);
        BarView.ResizeRightDragDelta += (_, _) => UpdateDrag();
        BarView.ResizeRightDragCompleted += (_, _) => EndDrag();

        BarView.ResizeCornerDragStarted += (_, _) => BeginDrag(DragKind.ResizeCorner);
        BarView.ResizeCornerDragDelta += (_, _) => UpdateDrag();
        BarView.ResizeCornerDragCompleted += (_, _) => EndDrag();
    }

    private void WirePopupEvents()
    {
        BacklogWindow.EntrySelected += id => _state.SelectBacklogEntry(id);
        BacklogWindow.ClearRequested += () => _state.ClearBacklog(StateChangeOrigin.UserInteraction);

        FontWindow.FontSelected += family => _state.SetFont(family, null, null, StateChangeOrigin.UserInteraction);
        FontWindow.BoldChanged += bold => _state.SetFont(null, null, bold, StateChangeOrigin.UserInteraction);
        FontWindow.StrokeChanged += stroke => _state.SetFontStroke(stroke, StateChangeOrigin.UserInteraction);
        FontWindow.AlignmentChanged += align => _state.SetTextAlign(align, StateChangeOrigin.UserInteraction);
        FontWindow.TextColorChanged += hex => _state.SetTextColorOverride(hex, StateChangeOrigin.UserInteraction);
        FontWindow.StrokeColorChanged += hex => _state.SetStrokeColorOverride(hex, StateChangeOrigin.UserInteraction);

        OpacityWindow.BgOpacityChanged += val => _state.SetBgOpacity(val, StateChangeOrigin.UserInteraction);
        OpacityWindow.TextOpacityChanged += val => _state.SetTextOpacity(val, StateChangeOrigin.UserInteraction);
    }

    private void WireStateEvents()
    {
        _state.StateChanged += OnStateChanged;
        _state.GeometryChanged += OnGeometryChanged;
        _state.ThemeChanged += OnThemeChanged;
    }

    private void OnThemeChanged(ThemePalette palette)
    {
        InvokeOnDispatcher(() =>
        {
            if (Application.Current is not null)
            {
                palette.ApplyToResources(Application.Current.Resources);
            }

            ApplySnapshotToUi(_state.Snapshot, applyGeometry: false);
        });
    }

    private void OnStateChanged(OverlayStateSnapshot snap, StateChangeOrigin origin)
    {
        InvokeOnDispatcher(() => ApplySnapshotToUi(snap, applyGeometry: true));
    }

    private void OnGeometryChanged(OverlayGeometry geom, StateChangeOrigin origin)
    {
        // RemoteIpc geometry updates are applied synchronously with StateChanged.
        if (origin == StateChangeOrigin.RemoteIpc ||
            (origin == StateChangeOrigin.UserInteraction && _activeDrag != DragKind.None))
        {
            return;
        }

        InvokeOnDispatcher(() => ApplyGeometryLayout(_state.Snapshot));
    }

    private void InvokeOnDispatcher(Action action)
    {
        if (Dispatcher.CheckAccess())
        {
            action();
        }
        else
        {
            Dispatcher.BeginInvoke(action);
        }
    }

    private void ApplySnapshotToUi(OverlayStateSnapshot snap, bool applyGeometry)
    {
        if (!snap.Visible)
        {
            _lastKnownVisible = false;
            _hoverTimer.Stop();
            _autoHideController.Reset();
            ApplyHoverDecision(new BarHoverDecision(BarVisualState.Expanded, false), snap, animate: false);

            HideFlyouts();
            if (SurfaceWindow.IsVisible)
            {
                SurfaceWindow.Hide();
            }

            if (IsVisible)
            {
                Hide();
            }

            return;
        }

        bool wasBarVisible = IsVisible;
        bool wasSurfaceVisible = SurfaceWindow.IsVisible;
        bool visibilityOrModeChanged = !_lastKnownVisible || _lastKnownBarVisibility != snap.BarVisibility;
        _lastKnownVisible = true;
        _lastKnownBarVisibility = snap.BarVisibility;

        double effectiveScale;
        double activeWidthPhys;

        if (applyGeometry && _activeDrag == DragKind.None)
        {
            (effectiveScale, activeWidthPhys) = ApplyGeometryLayout(snap);
        }
        else
        {
            double rawScale = DwmHelper.Hwnd != IntPtr.Zero
                ? Win32Native.GetDpiScaleForWindow(DwmHelper.Hwnd)
                : Win32Native.GetDpiScaleForPoint(
                    (int)Math.Round(snap.Geometry.X + snap.Geometry.Width / 2.0),
                    (int)Math.Round(snap.Geometry.Y + snap.Geometry.Height / 2.0));
            effectiveScale = double.IsFinite(rawScale) && rawScale >= 0.5 ? rawScale : 1.0;
            activeWidthPhys = _activeDrag != DragKind.None ? _pendingDragGeom.Width : snap.Geometry.Width;
        }

        double widthDip = activeWidthPhys / effectiveScale;

        BarView.ApplyState(snap, widthDip);
        SurfaceWindow.ApplyState(snap, effectiveScale);

        if (!wasBarVisible)
        {
            Show();
        }

        if (!wasSurfaceVisible)
        {
            SurfaceWindow.Show();
        }

        if (applyGeometry && _activeDrag == DragKind.None && (!wasBarVisible || !wasSurfaceVisible))
        {
            ApplyGeometryLayout(snap);
        }

        BacklogWindow.UpdateEntries(snap.Backlog);
        BacklogWindow.ApplyLanguage(snap.UiLanguage);
        FontWindow.SyncSelection(snap.FontFamily, snap.FontBold, snap.FontStroke, snap.TextAlign, snap.TextColorOverride, snap.StrokeColorOverride);
        FontWindow.ApplyLanguage(snap.UiLanguage);
        OpacityWindow.SyncValues(snap.BgOpacity, snap.TextOpacity);
        OpacityWindow.ApplyLanguage(snap.UiLanguage);

        RaiseVisibleFlyoutsToTop();

        if (visibilityOrModeChanged)
        {
            _autoHideController.ForceReveal(_hoverClock.ElapsedMilliseconds);
        }

        SyncHoverTimerState(snap);
    }

    private (double DpiScale, int BarWidthPhys) ApplyGeometryLayout(
        OverlayStateSnapshot snap,
        double? explicitDpiScale = null)
    {
        return ApplyPhysicalGeometry(snap.Geometry, snap.BarHeight, snap.Mode, explicitDpiScale, snap);
    }

    private (double DpiScale, int BarWidthPhys) ApplyPhysicalGeometry(
        OverlayGeometry rawGeometry,
        double barHeightDip,
        OverlayMode mode,
        double? explicitDpiScale = null,
        OverlayStateSnapshot? snap = null)
    {
        PixelRect virtualScreen = Win32Native.GetVirtualScreenBounds();
        double initialScale = explicitDpiScale is >= 0.5
            ? explicitDpiScale.Value
            : Win32Native.GetDpiScaleForPoint(
                (int)Math.Round(rawGeometry.X + rawGeometry.Width / 2.0),
                (int)Math.Round(rawGeometry.Y + rawGeometry.Height / 2.0));

        PixelRect clamped = LayoutCoordinator.ClampToVirtualScreen(rawGeometry, virtualScreen, initialScale, barHeightDip);
        double dpiScale = explicitDpiScale is >= 0.5
            ? explicitDpiScale.Value
            : Win32Native.GetDpiScaleForPoint(clamped.X + clamped.Width / 2, clamped.Y + clamped.Height / 2);
        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;
        DualWindowLayout layout = LayoutCoordinator.ComputeLayout(clamped, barHeightDip, effectiveScale, mode);

        if (snap is not null &&
            snap.DynamicExpand &&
            _activeDrag == DragKind.None &&
            !string.IsNullOrWhiteSpace(snap.CurrentText))
        {
            int requiredSurfaceH = SurfaceWindow.MeasureRequiredSurfaceHeightPhys(snap, layout.SurfaceBounds.Width, effectiveScale);
            PixelRect workArea = Win32Native.GetMonitorWorkArea(
                layout.BarBounds.X + layout.BarBounds.Width / 2,
                layout.BarBounds.Y + layout.BarBounds.Height / 2);
            layout = LayoutCoordinator.ApplyDynamicHeight(layout, requiredSurfaceH, workArea);
        }

        LayoutCoordinator.PositionDualWindowsPhysical(
            DwmHelper.Hwnd,
            layout.BarBounds,
            SurfaceWindow.Hwnd,
            layout.SurfaceBounds);

        _currentBarBounds = layout.BarBounds;
        _currentDpiScale = effectiveScale;

        SurfaceWindow.UpdateBoundsAndRender(layout.SurfaceBounds, effectiveScale);
        BarView.UpdateResponsiveLayout(layout.BarBounds.Width / effectiveScale);
        RaiseVisibleFlyoutsToTop();
        RaiseVisibleFlyoutsToTop();
        return (effectiveScale, layout.BarBounds.Width);
    }

    private void BeginDrag(DragKind kind)
    {
        OverlayStateSnapshot snap = _state.Snapshot;
        if (snap.Locked)
        {
            _activeDrag = DragKind.None;
            return;
        }

        if (!Win32Native.GetCursorPos(out _dragStartCursor))
        {
            _activeDrag = DragKind.None;
            return;
        }

        _activeDrag = kind;
        _dragStartGeom = snap.Geometry;
        _pendingDragGeom = snap.Geometry;
        _lastEmitMs = _dragEmitTimer.ElapsedMilliseconds;
    }

    private void UpdateDrag()
    {
        if (_activeDrag == DragKind.None)
        {
            return;
        }

        OverlayStateSnapshot snap = _state.Snapshot;
        if (snap.Locked)
        {
            _activeDrag = DragKind.None;
            return;
        }

        if (!Win32Native.GetCursorPos(out Win32Native.POINT cur))
        {
            return;
        }

        int dx = cur.X - _dragStartCursor.X;
        int dy = cur.Y - _dragStartCursor.Y;

        double startScale = Win32Native.GetDpiScaleForPoint(
            (int)Math.Round(_dragStartGeom.X + _dragStartGeom.Width / 2.0),
            (int)Math.Round(_dragStartGeom.Y + _dragStartGeom.Height / 2.0));

        OverlayGeometry next = ComputeDraggedGeometry(
            _dragStartGeom,
            _activeDrag,
            snap.Mode,
            dx,
            dy,
            startScale,
            snap.BarHeight);
        _pendingDragGeom = next;

        // Position windows atomically at display refresh rate, throttling IPC emissions to ~50ms.
        PixelRect virtualScreen = Win32Native.GetVirtualScreenBounds();
        PixelRect clamped = LayoutCoordinator.ClampToVirtualScreen(next, virtualScreen, startScale, snap.BarHeight);
        double dpiScale = Win32Native.GetDpiScaleForPoint(clamped.X + clamped.Width / 2, clamped.Y + clamped.Height / 2);
        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;
        DualWindowLayout layout = LayoutCoordinator.ComputeLayout(clamped, snap.BarHeight, effectiveScale, snap.Mode);

        LayoutCoordinator.PositionDualWindowsPhysical(
            DwmHelper.Hwnd,
            layout.BarBounds,
            SurfaceWindow.Hwnd,
            layout.SurfaceBounds);

        _currentBarBounds = layout.BarBounds;
        _currentDpiScale = effectiveScale;

        SurfaceWindow.UpdateBoundsAndRender(layout.SurfaceBounds, effectiveScale);
        BarView.UpdateResponsiveLayout(layout.BarBounds.Width / effectiveScale);
        RaiseVisibleFlyoutsToTop();

        long nowMs = _dragEmitTimer.ElapsedMilliseconds;
        if (nowMs - _lastEmitMs >= 50)
        {
            _lastEmitMs = nowMs;
            _state.TrySetUserGeometry(new OverlayGeometry(clamped.X, clamped.Y, clamped.Width, clamped.Height));
        }
    }

    private void EndDrag()
    {
        if (_activeDrag == DragKind.None)
        {
            return;
        }

        DragKind finished = _activeDrag;
        _activeDrag = DragKind.None;

        if (_state.Snapshot.Locked || finished == DragKind.None)
        {
            return;
        }

        OverlayStateSnapshot snap = _state.Snapshot;
        PixelRect virtualScreen = Win32Native.GetVirtualScreenBounds();
        double endScale = Win32Native.GetDpiScaleForPoint(
            (int)Math.Round(_pendingDragGeom.X + _pendingDragGeom.Width / 2.0),
            (int)Math.Round(_pendingDragGeom.Y + _pendingDragGeom.Height / 2.0));
        PixelRect clamped = LayoutCoordinator.ClampToVirtualScreen(_pendingDragGeom, virtualScreen, endScale, snap.BarHeight);
        _state.TrySetUserGeometry(new OverlayGeometry(clamped.X, clamped.Y, clamped.Width, clamped.Height));
        ApplyGeometryLayout(_state.Snapshot);
    }

    /// <summary>
    /// Computes updated physical-pixel bounds for move and 2D resize grips without OCR region locks.
    /// </summary>
    public static OverlayGeometry ComputeDraggedGeometry(
        OverlayGeometry start,
        string dragMode,
        OverlayMode overlayMode,
        int dx,
        int dy,
        double dpiScale = 1.0,
        double barHeightDip = OverlayState.DefaultBarHeight)
    {
        DragKind kind = dragMode switch
        {
            "move" => DragKind.Move,
            "resize_left" => DragKind.ResizeLeft,
            "resize_right" => DragKind.ResizeRight,
            "resize_corner" => DragKind.ResizeCorner,
            _ => DragKind.None
        };
        return ComputeDraggedGeometry(start, kind, overlayMode, dx, dy, dpiScale, barHeightDip);
    }

    private static OverlayGeometry ComputeDraggedGeometry(
        OverlayGeometry start,
        DragKind kind,
        OverlayMode mode,
        int dx,
        int dy,
        double dpiScale = 1.0,
        double barHeightDip = OverlayState.DefaultBarHeight)
    {
        (int minPhysW, int minPhysH, _, _) = LayoutCoordinator.ComputeMinimumBounds(barHeightDip, dpiScale);

        switch (kind)
        {
            case DragKind.Move:
                return new OverlayGeometry(start.X + dx, start.Y + dy, start.Width, start.Height);

            case DragKind.ResizeLeft:
            {
                double right = start.X + start.Width;
                double newW = Math.Max(minPhysW, start.Width - dx);
                return new OverlayGeometry(right - newW, start.Y, newW, start.Height);
            }

            case DragKind.ResizeRight:
                return new OverlayGeometry(start.X, start.Y, Math.Max(minPhysW, start.Width + dx), start.Height);

            case DragKind.ResizeCorner:
            {
                double newW = Math.Max(minPhysW, start.Width + dx);
                if (mode == OverlayMode.BarTop)
                {
                    // Anchor bottom edge under the control bar so upward drags grow the top shadow.
                    double bottom = start.Y + start.Height;
                    double newH = Math.Max(minPhysH, start.Height - dy);
                    return new OverlayGeometry(start.X, bottom - newH, newW, newH);
                }

                double height = Math.Max(minPhysH, start.Height + dy);
                return new OverlayGeometry(start.X, start.Y, newW, height);
            }

            default:
                return start;
        }
    }

    private void ToggleBacklogPopup()
    {
        if (BacklogWindow.IsVisible)
        {
            BacklogWindow.Hide();
            return;
        }

        FontWindow.Hide();
        OpacityWindow.Hide();
        ShowFlyoutAnchored(BacklogWindow, 540, 410, alignRight: false);
    }

    private void ToggleFontPopup()
    {
        if (FontWindow.IsVisible)
        {
            FontWindow.Hide();
            return;
        }

        BacklogWindow.Hide();
        OpacityWindow.Hide();
        ShowFlyoutAnchored(FontWindow, 304, 404, alignRight: false);
    }

    private void ToggleOpacityPopup()
    {
        if (OpacityWindow.IsVisible)
        {
            OpacityWindow.Hide();
            return;
        }

        BacklogWindow.Hide();
        FontWindow.Hide();
        ShowFlyoutAnchored(OpacityWindow, 240, 118, alignRight: true);
    }

    private void ShowFlyoutAnchored(Window flyout, int dipW, int dipH, bool alignRight)
    {
        OverlayStateSnapshot snap = _state.Snapshot;
        PixelRect virtualScreen = Win32Native.GetVirtualScreenBounds();
        double initialScale = Win32Native.GetDpiScaleForPoint(
            (int)Math.Round(snap.Geometry.X + snap.Geometry.Width / 2.0),
            (int)Math.Round(snap.Geometry.Y + snap.Geometry.Height / 2.0));
        PixelRect clamped = LayoutCoordinator.ClampToVirtualScreen(snap.Geometry, virtualScreen, initialScale, snap.BarHeight);
        double dpiScale = Win32Native.GetDpiScaleForPoint(clamped.X + clamped.Width / 2, clamped.Y + clamped.Height / 2);
        double effectiveScale = double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0;
        DualWindowLayout layout = LayoutCoordinator.ComputeLayout(clamped, snap.BarHeight, effectiveScale, snap.Mode);
        PixelRect workArea = Win32Native.GetMonitorWorkArea(
            layout.BarBounds.X + layout.BarBounds.Width / 2,
            layout.BarBounds.Y + layout.BarBounds.Height / 2);

        int physW = (int)Math.Round(dipW * effectiveScale);
        int physH = (int)Math.Round(dipH * effectiveScale);
        PixelRect flyoutRect = LayoutCoordinator.ComputeFlyoutBounds(layout.BarBounds, physW, physH, snap.Mode, workArea, alignRight);

        IntPtr hwnd = new System.Windows.Interop.WindowInteropHelper(flyout).EnsureHandle();
        LayoutCoordinator.PositionWindowPhysical(hwnd, flyoutRect);
        flyout.Show();
        LayoutCoordinator.PositionWindowPhysical(hwnd, flyoutRect);
        LayoutCoordinator.BringWindowToTopmost(hwnd);
    }

    private void RaiseVisibleFlyoutsToTop()
    {
        if (BacklogWindow.IsVisible)
        {
            LayoutCoordinator.BringWindowToTopmost(BacklogWindow.DwmHelper.Hwnd);
        }

        if (FontWindow.IsVisible)
        {
            LayoutCoordinator.BringWindowToTopmost(FontWindow.DwmHelper.Hwnd);
        }

        if (OpacityWindow.IsVisible)
        {
            LayoutCoordinator.BringWindowToTopmost(OpacityWindow.DwmHelper.Hwnd);
        }
    }

    private void HideFlyouts()
    {
        if (BacklogWindow.IsVisible) BacklogWindow.Hide();
        if (FontWindow.IsVisible) FontWindow.Hide();
        if (OpacityWindow.IsVisible) OpacityWindow.Hide();
    }

    private void SyncHoverTimerState(OverlayStateSnapshot snap)
    {
        if (!snap.Visible || snap.BarVisibility == BarVisibilityMode.Always)
        {
            _hoverTimer.Stop();
            ApplyHoverDecision(new BarHoverDecision(BarVisualState.Expanded, false), snap, animate: snap.Visible);
            return;
        }

        if (!_hoverTimer.IsEnabled)
        {
            _hoverTimer.Start();
        }
    }

    private void OnHoverTimerTick(object? sender, EventArgs e)
    {
        OverlayStateSnapshot snap = _state.Snapshot;
        if (!snap.Visible || snap.BarVisibility == BarVisibilityMode.Always)
        {
            SyncHoverTimerState(snap);
            return;
        }

        if (!Win32Native.GetCursorPos(out Win32Native.POINT pt))
        {
            return;
        }

        bool anyFlyoutOpen = BacklogWindow.IsVisible || FontWindow.IsVisible || OpacityWindow.IsVisible;
        BarHoverDecision decision = _autoHideController.Evaluate(
            snap.BarVisibility,
            _currentBarBounds,
            pt.X,
            pt.Y,
            _currentDpiScale,
            _activeDrag != DragKind.None,
            anyFlyoutOpen,
            snap.BarHideDelayMs,
            _hoverClock.ElapsedMilliseconds);

        ApplyHoverDecision(decision, snap, animate: true);
    }

    private void ApplyHoverDecision(BarHoverDecision decision, OverlayStateSnapshot snap, bool animate)
    {
        if (decision.ShouldBeClickThrough != _lastClickThrough)
        {
            _lastClickThrough = decision.ShouldBeClickThrough;
            DwmHelper.SetClickThrough(decision.ShouldBeClickThrough);
        }

        if (decision.VisualState != _lastVisualState)
        {
            _lastVisualState = decision.VisualState;
            BarView.SetVisualCollapseState(decision.VisualState, snap.Mode, animate);
            SurfaceWindow.SetBarHiddenState(decision.VisualState != BarVisualState.Expanded);
        }
    }
}
