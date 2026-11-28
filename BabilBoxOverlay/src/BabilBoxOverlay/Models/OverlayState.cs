namespace BabilBoxOverlay.Models;

public enum StateChangeOrigin
{
    RemoteIpc,
    UserInteraction
}

public readonly record struct PixelRect(int X, int Y, int Width, int Height);

public readonly record struct OverlayGeometry(double X, double Y, double Width, double Height)
{
    public OverlayGeometry ClampDimensions() => new(
        X,
        Y,
        Math.Max(OverlayState.MinWidth, Width),
        Math.Max(OverlayState.MinHeight, Height));

    public PixelRect ToPixelRect() => new(
        (int)Math.Round(X),
        (int)Math.Round(Y),
        Math.Max((int)OverlayState.MinWidth, (int)Math.Round(Width)),
        Math.Max((int)OverlayState.MinHeight, (int)Math.Round(Height)));
}

public sealed record OverlayStateSnapshot(
    OverlayMode Mode,
    bool Locked,
    double BgOpacity,
    double TextOpacity,
    string FontFamily,
    int FontSize,
    bool FontBold,
    bool FontStroke,
    OverlayGeometry Geometry,
    double BarHeight,
    int MaxBacklog,
    string CurrentText,
    string SourceText,
    bool Visible,
    ThemePalette Theme,
    IReadOnlyList<BacklogEntry> Backlog,
    BarVisibilityMode BarVisibility = BarVisibilityMode.PeekLine,
    int BarHideDelayMs = OverlayState.DefaultBarHideDelayMs,
    TextAlignmentMode TextAlign = TextAlignmentMode.Center,
    string TextColorOverride = "",
    string UiLanguage = "tr",
    string StrokeColorOverride = "",
    bool DynamicExpand = true);

/// <summary>
/// Thread-safe central state store for the overlay, partitioning remote IPC mutations
/// from local user interactions to prevent feedback echo loops.
/// </summary>
public sealed class OverlayState
{
    public const double MinWidth = 480.0;
    public const double MinHeight = 110.0;
    public const double MinBgOpacity = 0.0;
    public const double MaxBgOpacity = 1.0;
    public const double DefaultBgOpacity = 0.78;
    public const double MinTextOpacity = 0.05;
    public const double MaxTextOpacity = 1.0;
    public const double DefaultTextOpacity = 1.0;
    public const int MinFontSize = 10;
    public const int MaxFontSize = 72;
    public const int DefaultFontSize = 22;
    public const double MinBarHeight = 34.0;
    public const double MaxBarHeight = 48.0;
    public const double DefaultBarHeight = 38.0;
    public const int MinBarHideDelayMs = 100;
    public const int MaxBarHideDelayMs = 3000;
    public const int DefaultBarHideDelayMs = 350;
    public const int MinBacklog = 1;
    public const int MaxBacklogCap = 500;
    public const int DefaultMaxBacklog = 50;
    public const string DefaultFontFamily = "Segoe UI";
    public const string DefaultUiLanguage = "tr";

    public static readonly OverlayGeometry DefaultGeometry = new(560, 760, 800, 160);

    private readonly object _gate = new();
    private readonly List<BacklogEntry> _backlog = new();

    private OverlayMode _mode = OverlayMode.BarBottom;
    private BarVisibilityMode _barVisibility = BarVisibilityMode.PeekLine;
    private int _barHideDelayMs = DefaultBarHideDelayMs;
    private bool _locked;
    private double _bgOpacity = DefaultBgOpacity;
    private double _textOpacity = DefaultTextOpacity;
    private string _fontFamily = DefaultFontFamily;
    private int _fontSize = DefaultFontSize;
    private bool _fontBold;
    private bool _fontStroke = true;
    private TextAlignmentMode _textAlign = TextAlignmentMode.Center;
    private string _textColorOverride = string.Empty;
    private string _strokeColorOverride = string.Empty;
    private bool _dynamicExpand = true;
    private string _uiLanguage = DefaultUiLanguage;
    private OverlayGeometry _geometry = DefaultGeometry;
    private double _barHeight = DefaultBarHeight;
    private int _maxBacklog = DefaultMaxBacklog;
    private string _currentText = string.Empty;
    private string _sourceText = string.Empty;
    private bool _visible = true;
    private ThemePalette _theme = ThemePalette.CreateOledDarkDefault();
    private int _nextAutoId;

    public event Action<OverlayStateSnapshot, StateChangeOrigin>? StateChanged;
    public event Action<OverlayGeometry, StateChangeOrigin>? GeometryChanged;
    public event Action<BacklogEntry>? BacklogSelected;
    public event Action<ThemePalette>? ThemeChanged;

    public OverlayStateSnapshot Snapshot
    {
        get
        {
            lock (_gate)
            {
                return BuildSnapshotUnsafe();
            }
        }
    }

    public static string NormalizeFontFamily(string? fontFamily)
    {
        if (string.IsNullOrWhiteSpace(fontFamily))
        {
            return DefaultFontFamily;
        }

        string trimmed = fontFamily.Trim();
        return string.Equals(trimmed, "Default", StringComparison.OrdinalIgnoreCase)
            ? DefaultFontFamily
            : trimmed;
    }

    public void SetTheme(ThemePalette palette)
    {
        ArgumentNullException.ThrowIfNull(palette);
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            _theme = palette;
            snap = BuildSnapshotUnsafe();
        }

        ThemeChanged?.Invoke(palette);
        StateChanged?.Invoke(snap, StateChangeOrigin.RemoteIpc);
    }

    public bool ApplyRemoteConfig(SetConfigCommand cmd, out string? errorMessage)
    {
        ArgumentNullException.ThrowIfNull(cmd);
        errorMessage = null;

        OverlayStateSnapshot snap;
        OverlayGeometry? updatedGeom = null;

        lock (_gate)
        {
            if (cmd.Mode is not null)
            {
                if (!OverlayModeExtensions.TryParseWire(cmd.Mode, out OverlayMode parsedMode))
                {
                    errorMessage = $"Invalid overlay mode '{cmd.Mode}'.";
                    return false;
                }

                _mode = parsedMode;
            }

            if (cmd.BarVisibility is not null)
            {
                if (!BarVisibilityModeExtensions.TryParseWire(cmd.BarVisibility, out BarVisibilityMode parsedVis))
                {
                    errorMessage = $"Invalid bar visibility mode '{cmd.BarVisibility}'.";
                    return false;
                }

                _barVisibility = parsedVis;
            }

            if (cmd.BarHideDelayMs.HasValue)
            {
                _barHideDelayMs = Math.Clamp(cmd.BarHideDelayMs.Value, MinBarHideDelayMs, MaxBarHideDelayMs);
            }

            if (cmd.Locked.HasValue)
            {
                _locked = cmd.Locked.Value;
            }

            if (cmd.BgOpacity.HasValue && !double.IsNaN(cmd.BgOpacity.Value))
            {
                _bgOpacity = Math.Clamp(cmd.BgOpacity.Value, MinBgOpacity, MaxBgOpacity);
            }

            if (cmd.TextOpacity.HasValue && !double.IsNaN(cmd.TextOpacity.Value))
            {
                _textOpacity = Math.Clamp(cmd.TextOpacity.Value, MinTextOpacity, MaxTextOpacity);
            }

            if (cmd.FontFamily is not null)
            {
                _fontFamily = NormalizeFontFamily(cmd.FontFamily);
            }

            if (cmd.FontSize.HasValue && !double.IsNaN(cmd.FontSize.Value))
            {
                _fontSize = Math.Clamp((int)Math.Round(cmd.FontSize.Value), MinFontSize, MaxFontSize);
            }

            if (cmd.FontBold.HasValue)
            {
                _fontBold = cmd.FontBold.Value;
            }

            if (cmd.FontStroke.HasValue)
            {
                _fontStroke = cmd.FontStroke.Value;
            }

            if (cmd.TextAlign is not null)
            {
                if (!TextAlignmentModeExtensions.TryParseWire(cmd.TextAlign, out TextAlignmentMode parsedAlign))
                {
                    errorMessage = $"Invalid text alignment '{cmd.TextAlign}'.";
                    return false;
                }

                _textAlign = parsedAlign;
            }

            if (cmd.TextColor is not null)
            {
                _textColorOverride = NormalizeOptionalHex(cmd.TextColor);
            }

            if (cmd.StrokeColor is not null)
            {
                _strokeColorOverride = NormalizeOptionalHex(cmd.StrokeColor);
            }

            if (cmd.DynamicExpand.HasValue)
            {
                _dynamicExpand = cmd.DynamicExpand.Value;
            }

            if (cmd.Language is not null)
            {
                _uiLanguage = NormalizeLanguage(cmd.Language);
            }

            if (cmd.BarHeight.HasValue && !double.IsNaN(cmd.BarHeight.Value))
            {
                _barHeight = Math.Clamp(cmd.BarHeight.Value, MinBarHeight, MaxBarHeight);
            }

            if (cmd.MaxBacklog.HasValue)
            {
                _maxBacklog = Math.Clamp(cmd.MaxBacklog.Value, MinBacklog, MaxBacklogCap);
                TrimBacklogUnsafe();
            }

            if (cmd.Visible.HasValue)
            {
                _visible = cmd.Visible.Value;
            }

            if (cmd.Geometry is not null)
            {
                var nextGeom = new OverlayGeometry(
                    cmd.Geometry.X,
                    cmd.Geometry.Y,
                    cmd.Geometry.Width,
                    cmd.Geometry.Height).ClampDimensions();
                if (nextGeom != _geometry)
                {
                    _geometry = nextGeom;
                    updatedGeom = nextGeom;
                }
            }

            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, StateChangeOrigin.RemoteIpc);
        if (updatedGeom.HasValue)
        {
            GeometryChanged?.Invoke(updatedGeom.Value, StateChangeOrigin.RemoteIpc);
        }

        return true;
    }

    public void SetMode(OverlayMode mode, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_mode == mode)
            {
                return;
            }

            _mode = mode;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetBarVisibility(BarVisibilityMode barVisibility, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_barVisibility == barVisibility)
            {
                return;
            }

            _barVisibility = barVisibility;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetFontStroke(bool stroke, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_fontStroke == stroke)
            {
                return;
            }

            _fontStroke = stroke;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetTextAlign(TextAlignmentMode align, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_textAlign == align)
            {
                return;
            }

            _textAlign = align;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetTextColorOverride(string? hex, StateChangeOrigin origin)
    {
        string normalized = NormalizeOptionalHex(hex);
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (string.Equals(_textColorOverride, normalized, StringComparison.Ordinal))
            {
                return;
            }

            _textColorOverride = normalized;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetStrokeColorOverride(string? hex, StateChangeOrigin origin)
    {
        string normalized = NormalizeOptionalHex(hex);
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (string.Equals(_strokeColorOverride, normalized, StringComparison.Ordinal))
            {
                return;
            }

            _strokeColorOverride = normalized;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetDynamicExpand(bool enabled, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_dynamicExpand == enabled)
            {
                return;
            }

            _dynamicExpand = enabled;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public static string NormalizeLanguage(string? language)
    {
        if (string.IsNullOrWhiteSpace(language))
        {
            return DefaultUiLanguage;
        }

        return string.Equals(language.Trim(), "en", StringComparison.OrdinalIgnoreCase)
            ? "en"
            : "tr";
    }

    public static string NormalizeOptionalHex(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return string.Empty;
        }

        string trimmed = raw.Trim();
        return ThemePalette.TryParseHex(trimmed, out _) ? trimmed.ToLowerInvariant() : string.Empty;
    }

    public void SetBgOpacity(double value, StateChangeOrigin origin)
    {
        if (double.IsNaN(value))
        {
            return;
        }

        double clamped = Math.Clamp(value, MinBgOpacity, MaxBgOpacity);
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (Math.Abs(_bgOpacity - clamped) < 0.0001)
            {
                return;
            }

            _bgOpacity = clamped;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetTextOpacity(double value, StateChangeOrigin origin)
    {
        if (double.IsNaN(value))
        {
            return;
        }

        double clamped = Math.Clamp(value, MinTextOpacity, MaxTextOpacity);
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (Math.Abs(_textOpacity - clamped) < 0.0001)
            {
                return;
            }

            _textOpacity = clamped;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetFont(string? family, int? size, bool? bold, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            bool changed = false;
            if (family is not null)
            {
                string norm = NormalizeFontFamily(family);
                if (!string.Equals(_fontFamily, norm, StringComparison.Ordinal))
                {
                    _fontFamily = norm;
                    changed = true;
                }
            }

            if (size.HasValue)
            {
                int clampedSize = Math.Clamp(size.Value, MinFontSize, MaxFontSize);
                if (_fontSize != clampedSize)
                {
                    _fontSize = clampedSize;
                    changed = true;
                }
            }

            if (bold.HasValue && _fontBold != bold.Value)
            {
                _fontBold = bold.Value;
                changed = true;
            }

            if (!changed)
            {
                return;
            }

            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetLocked(bool locked, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_locked == locked)
            {
                return;
            }

            _locked = locked;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public void SetVisible(bool visible, StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_visible == visible)
            {
                return;
            }

            _visible = visible;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    /// <summary>
    /// Updates geometry from user drag/resize only when unlocked. Never clamps against OCR region locks.
    /// </summary>
    public bool TrySetUserGeometry(OverlayGeometry geometry)
    {
        OverlayGeometry clamped = geometry.ClampDimensions();
        lock (_gate)
        {
            if (_locked)
            {
                return false;
            }

            _geometry = clamped;
        }

        GeometryChanged?.Invoke(clamped, StateChangeOrigin.UserInteraction);
        return true;
    }

    public void ShowText(string? text, string? sourceText, int? id, string? timestamp)
    {
        string trimmed = text?.Trim() ?? string.Empty;
        string trimmedSource = sourceText?.Trim() ?? string.Empty;
        OverlayStateSnapshot snap;

        lock (_gate)
        {
            if (string.IsNullOrEmpty(trimmed))
            {
                _currentText = string.Empty;
                _sourceText = string.Empty;
                _visible = false;
                snap = BuildSnapshotUnsafe();
            }
            else
            {
                int entryId = id is > 0 ? id.Value : ++_nextAutoId;
                if (entryId > _nextAutoId)
                {
                    _nextAutoId = entryId;
                }

                string ts = string.IsNullOrWhiteSpace(timestamp)
                    ? DateTime.Now.ToString("HH:mm:ss")
                    : timestamp.Trim();

                var entry = new BacklogEntry(entryId, ts, trimmed, trimmedSource);
                if (_backlog.Count > 0 && string.Equals(_backlog[^1].Text, trimmed, StringComparison.Ordinal))
                {
                    _backlog[^1] = entry;
                }
                else
                {
                    _backlog.Add(entry);
                    TrimBacklogUnsafe();
                }

                _currentText = trimmed;
                _sourceText = trimmedSource;
                _visible = true;
                snap = BuildSnapshotUnsafe();
            }
        }

        StateChanged?.Invoke(snap, StateChangeOrigin.RemoteIpc);
    }

    public void ReplaceBacklog(IEnumerable<BacklogEntry> entries)
    {
        ArgumentNullException.ThrowIfNull(entries);
        OverlayStateSnapshot snap;

        lock (_gate)
        {
            _backlog.Clear();
            foreach (BacklogEntry item in entries)
            {
                string trimmed = item.Text.Trim();
                if (string.IsNullOrEmpty(trimmed))
                {
                    continue;
                }

                int entryId = item.Id > 0 ? item.Id : ++_nextAutoId;
                if (entryId > _nextAutoId)
                {
                    _nextAutoId = entryId;
                }

                string ts = string.IsNullOrWhiteSpace(item.Timestamp)
                    ? DateTime.Now.ToString("HH:mm:ss")
                    : item.Timestamp.Trim();

                var normalized = new BacklogEntry(entryId, ts, trimmed, item.SourceText.Trim());
                if (_backlog.Count > 0 && string.Equals(_backlog[^1].Text, trimmed, StringComparison.Ordinal))
                {
                    _backlog[^1] = normalized;
                }
                else
                {
                    _backlog.Add(normalized);
                }
            }

            TrimBacklogUnsafe();
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, StateChangeOrigin.RemoteIpc);
    }

    public void ClearBacklog(StateChangeOrigin origin)
    {
        OverlayStateSnapshot snap;
        lock (_gate)
        {
            if (_backlog.Count == 0)
            {
                return;
            }

            _backlog.Clear();
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, origin);
    }

    public bool SelectBacklogEntry(int id)
    {
        BacklogEntry? found;
        OverlayStateSnapshot snap;

        lock (_gate)
        {
            found = _backlog.FirstOrDefault(e => e.Id == id);
            if (found is null)
            {
                return false;
            }

            _currentText = found.Text;
            _sourceText = found.SourceText;
            _visible = true;
            snap = BuildSnapshotUnsafe();
        }

        StateChanged?.Invoke(snap, StateChangeOrigin.UserInteraction);
        BacklogSelected?.Invoke(found);
        return true;
    }

    private void TrimBacklogUnsafe()
    {
        while (_backlog.Count > _maxBacklog)
        {
            _backlog.RemoveAt(0);
        }
    }

    private OverlayStateSnapshot BuildSnapshotUnsafe() => new(
        _mode,
        _locked,
        _bgOpacity,
        _textOpacity,
        _fontFamily,
        _fontSize,
        _fontBold,
        _fontStroke,
        _geometry,
        _barHeight,
        _maxBacklog,
        _currentText,
        _sourceText,
        _visible,
        _theme,
        _backlog.ToArray(),
        _barVisibility,
        _barHideDelayMs,
        _textAlign,
        _textColorOverride,
        _uiLanguage,
        _strokeColorOverride,
        _dynamicExpand);
}
