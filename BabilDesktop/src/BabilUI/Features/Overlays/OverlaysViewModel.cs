using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Windows.Media;
using BabilDesktop.Shared.Ipc;
using BabilDesktop.Shared.Mvvm;
using BabilUI.Controls;
using BabilUI.Features.Navigation;
using BabilUI.Localization;
using BabilUI.Overlays;
using BabilUI.Services;

namespace BabilUI.Features.Overlays;

/// <summary>
/// ViewModel for Overlays & OCR workspace: PP-OCRv6 & Live Mode, Inpaint Typography, and BoxOverlay settings.
/// </summary>
public sealed class OverlaysViewModel : ObservableObject, IDisposable
{
    private static List<string>? _cachedSystemFontNames;

    private readonly BackendProcessHost? _host;
    private OverlayManager? _overlayManager;
    private bool _isSyncing;
    private bool _boxPreviewVisible;

    private string _ocrModelTier = "medium";
    private string _ocrTierDescription = string.Empty;
    private string _ocrTierTone = "yellow";
    private bool _rapidOcrFastMode = true;
    private bool _smartBgFilterEnabled = true;
    private bool _filterVerticalSigns = true;
    private bool _liveSubtitleMode;
    private bool _liveInpaintMode;
    private bool _liveSubTsukiMode;
    private double _liveOcrInterval = 0.1;
    private bool _autoHideEnabled;
    private double _autoHideDelay = 1.5;

    private string _textFontFamily = "Default";
    private bool _isCurrentFontFavorite;
    private bool _isBoxFontFavorite;
    private bool _textFontBold;
    private bool _transFontStroke = true;
    private int _transStrokeWidth = 1;
    private string _transTextColor = "#ffffff";
    private string _transStrokeColor = "#0a0a0a";
    private bool _inpaintFontSizeAuto = true;
    private int _inpaintFontSize = 22;
    private string _placementMode = "Dialogue Box";
    private string _placementDescription = string.Empty;
    private string _previewSampleText = string.Empty;
    private int _previewBackdropIndex;

    private string _boxOverlayMode = "bar_bottom";
    private string _boxOverlayBarVisibility = "peek_line";
    private int _boxOverlayBarHideDelayMs = 350;
    private double _boxOverlayBgOpacityPercent = 78;
    private double _boxOverlayTextOpacityPercent = 100;
    private string _boxOverlayFontFamily = "Segoe UI";
    private int _boxOverlayFontSize = 22;
    private string _boxOverlayTextAlign = "center";
    private bool _boxOverlayFontBold;
    private bool _boxOverlayFontStroke = true;
    private bool _boxOverlayLocked;
    private bool _boxOverlayDynamicExpand = true;
    private string _boxOverlayTextColor = string.Empty;
    private string _boxOverlayStrokeColor = string.Empty;

    public OverlaysViewModel(
        WorkspaceNavItem navItem,
        AppStateStore store,
        BackendProcessHost? host = null)
    {
        NavItem = navItem ?? throw new ArgumentNullException(nameof(navItem));
        Store = store ?? throw new ArgumentNullException(nameof(store));
        _host = host;

        TranslateNowCommand = new AsyncRelayCommand(TranslateNowAsync);
        HideOverlaysCommand = new AsyncRelayCommand(HideOverlaysAsync);
        SelectRegionCommand = new AsyncRelayCommand(SelectRegionAsync);
        ToggleFavoriteFontCommand = new RelayCommand(() => ToggleFavoriteFontFor(TextFontFamily));
        ToggleFavoriteBoxFontCommand = new RelayCommand(() => ToggleFavoriteFontFor(BoxOverlayFontFamily));
        ToggleAutoFontCommand = new AsyncRelayCommand(() => ToggleAutoFontAsync("inpaint"));
        ToggleBoxAutoFontCommand = new AsyncRelayCommand(() => ToggleAutoFontAsync("box"));
        ToggleBoxPreviewCommand = new AsyncRelayCommand(ToggleBoxPreviewAsync);
        ResetBoxGeometryCommand = new AsyncRelayCommand(ResetBoxGeometryAsync);

        Store.ConfigSynced += OnStoreConfigSynced;
        Store.PropertyChanged += OnStorePropertyChanged;
        Loc.Instance.PropertyChanged += OnLocalizationChanged;

        RefreshAll();
    }

    public WorkspaceNavItem NavItem { get; }
    public AppStateStore Store { get; }
    public BackendProcessHost? BackendHost => _host;

    public ObservableCollection<SelectOption> OcrTierOptions { get; } = [];
    public ObservableCollection<SelectOption> PlacementModeOptions { get; } = [];
    public ObservableCollection<SelectOption> BoxLayoutModeOptions { get; } = [];
    public ObservableCollection<SelectOption> BoxVisibilityOptions { get; } = [];
    public ObservableCollection<SelectOption> BoxTextAlignOptions { get; } = [];
    public ObservableCollection<FontOptionItem> FontOptions { get; } = [];
    public ObservableCollection<FontOptionItem> BoxFontOptions { get; } = [];
    public ObservableCollection<string> PreviewBackdropTitles { get; } = [];

    public AsyncRelayCommand TranslateNowCommand { get; }
    public AsyncRelayCommand HideOverlaysCommand { get; }
    public AsyncRelayCommand SelectRegionCommand { get; }
    public RelayCommand ToggleFavoriteFontCommand { get; }
    public RelayCommand ToggleFavoriteBoxFontCommand { get; }
    public AsyncRelayCommand ToggleAutoFontCommand { get; }
    public AsyncRelayCommand ToggleBoxAutoFontCommand { get; }
    public AsyncRelayCommand ToggleBoxPreviewCommand { get; }
    public AsyncRelayCommand ResetBoxGeometryCommand { get; }

    public bool IsInpaintAutoFontArmed =>
        Store.IsAutoFontArmed && string.Equals(Store.AutoFontArmedTarget, "inpaint", StringComparison.OrdinalIgnoreCase);

    public bool IsBoxAutoFontArmed =>
        Store.IsAutoFontArmed && string.Equals(Store.AutoFontArmedTarget, "box", StringComparison.OrdinalIgnoreCase);

    public bool IsAutoFontBusy => Store.IsAutoFontBusy;
    public string AutoFontStatusText => Store.AutoFontStatusText;
    public bool HasAutoFontStatus => !string.IsNullOrWhiteSpace(Store.AutoFontStatusText);

    public string InpaintAutoFontButtonText =>
        IsInpaintAutoFontArmed ? Loc.Instance["btn_font_auto_cancel"] : Loc.Instance["btn_font_auto"];

    public string BoxAutoFontButtonText =>
        IsBoxAutoFontArmed ? Loc.Instance["btn_font_auto_cancel"] : Loc.Instance["btn_font_auto"];

    public string OcrModelTier
    {
        get => _ocrModelTier;
        set
        {
            if (SetProperty(ref _ocrModelTier, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["ocr_model_tier"] = value });
                UpdateOcrTierDescription();
            }
        }
    }

    public string OcrTierDescription
    {
        get => _ocrTierDescription;
        private set => SetProperty(ref _ocrTierDescription, value);
    }

    public string OcrTierTone
    {
        get => _ocrTierTone;
        private set => SetProperty(ref _ocrTierTone, value);
    }

    public bool RapidOcrFastMode
    {
        get => _rapidOcrFastMode;
        set
        {
            if (SetProperty(ref _rapidOcrFastMode, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["rapidocr_fast_mode"] = value });
            }
        }
    }

    public bool SmartBgFilterEnabled
    {
        get => _smartBgFilterEnabled;
        set
        {
            if (SetProperty(ref _smartBgFilterEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["smart_bg_filter_enabled"] = value });
            }
        }
    }

    public bool FilterVerticalSigns
    {
        get => _filterVerticalSigns;
        set
        {
            if (SetProperty(ref _filterVerticalSigns, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["filter_vertical_signs"] = value });
            }
        }
    }

    public bool LiveSubtitleMode
    {
        get => _liveSubtitleMode;
        set
        {
            if (SetProperty(ref _liveSubtitleMode, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["live_subtitle_mode"] = value });
            }
        }
    }

    public bool LiveInpaintMode
    {
        get => _liveInpaintMode;
        set
        {
            if (SetProperty(ref _liveInpaintMode, value) && !_isSyncing)
            {
                var patch = new Dictionary<string, object?> { ["live_inpaint_mode"] = value };
                if (value)
                {
                    if (!Store.UseCv2Inpaint)
                    {
                        patch["use_cv2_inpaint"] = true;
                    }

                    if (!Store.LiveSubtitleMode)
                    {
                        patch["live_subtitle_mode"] = true;
                        _liveSubtitleMode = true;
                        OnPropertyChanged(nameof(LiveSubtitleMode));
                    }

                    _overlayManager?.ShowToast(Loc.Instance["msg_live_inpaint_on"], Store.NotificationOverlayDelay);
                }
                else
                {
                    _overlayManager?.HideInpaintLocal();
                    _overlayManager?.ShowToast(Loc.Instance["msg_live_inpaint_off"], Store.NotificationOverlayDelay);
                }

                Store.ApplyLocalConfigPatch(patch);
            }
        }
    }

    public bool LiveSubTsukiMode
    {
        get => _liveSubTsukiMode;
        set
        {
            if (SetProperty(ref _liveSubTsukiMode, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["live_sub_tsuki_mode"] = value });
            }
        }
    }

    public double LiveOcrInterval
    {
        get => _liveOcrInterval;
        set
        {
            double rounded = Math.Round(Math.Clamp(value, 0.01, 1.0), 2);
            if (SetProperty(ref _liveOcrInterval, rounded))
            {
                OnPropertyChanged(nameof(LiveOcrIntervalDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["live_ocr_interval"] = rounded });
                }
            }
        }
    }

    public string LiveOcrIntervalDisplay => $"{_liveOcrInterval:0.00} s";

    public bool AutoHideEnabled
    {
        get => _autoHideEnabled;
        set
        {
            if (SetProperty(ref _autoHideEnabled, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["auto_hide_enabled"] = value });
            }
        }
    }

    public double AutoHideDelay
    {
        get => _autoHideDelay;
        set
        {
            double rounded = Math.Round(Math.Clamp(value, 0.5, 5.0), 1);
            if (SetProperty(ref _autoHideDelay, rounded))
            {
                OnPropertyChanged(nameof(AutoHideDelayDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["auto_hide_delay"] = rounded });
                }
            }
        }
    }

    public string AutoHideDelayDisplay => $"{_autoHideDelay:0.0} s";

    public string TextFontFamily
    {
        get => _textFontFamily;
        set
        {
            string clean = string.IsNullOrWhiteSpace(value) ? "Default" : value.Trim();
            if (SetProperty(ref _textFontFamily, clean))
            {
                UpdateFavoriteState();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["text_font_family"] = clean });
                }
            }
        }
    }

    public bool IsCurrentFontFavorite
    {
        get => _isCurrentFontFavorite;
        private set => SetProperty(ref _isCurrentFontFavorite, value);
    }

    public bool IsBoxFontFavorite
    {
        get => _isBoxFontFavorite;
        private set => SetProperty(ref _isBoxFontFavorite, value);
    }

    public bool IsBoxPreviewVisible
    {
        get => _boxPreviewVisible;
        private set => SetProperty(ref _boxPreviewVisible, value);
    }

    public bool TextFontBold
    {
        get => _textFontBold;
        set
        {
            if (SetProperty(ref _textFontBold, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["text_font_bold"] = value });
            }
        }
    }

    public bool TransFontStroke
    {
        get => _transFontStroke;
        set
        {
            if (SetProperty(ref _transFontStroke, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["trans_font_stroke"] = value });
            }
        }
    }

    public int TransStrokeWidth
    {
        get => _transStrokeWidth;
        set
        {
            int clamped = Math.Clamp(value, 0, 10);
            if (SetProperty(ref _transStrokeWidth, clamped))
            {
                OnPropertyChanged(nameof(TransStrokeWidthDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["trans_stroke_width"] = clamped });
                }
            }
        }
    }

    public string TransStrokeWidthDisplay => $"{_transStrokeWidth} px";

    public string TransTextColor
    {
        get => _transTextColor;
        set
        {
            if (SetProperty(ref _transTextColor, value ?? "#ffffff") && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["trans_text_color"] = _transTextColor });
            }
        }
    }

    public string TransStrokeColor
    {
        get => _transStrokeColor;
        set
        {
            if (SetProperty(ref _transStrokeColor, value ?? "#0a0a0a") && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["trans_stroke_color"] = _transStrokeColor });
            }
        }
    }

    public bool InpaintFontSizeAuto
    {
        get => _inpaintFontSizeAuto;
        set
        {
            if (SetProperty(ref _inpaintFontSizeAuto, value))
            {
                OnPropertyChanged(nameof(IsInpaintManualSizeEnabled));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["inpaint_font_size_auto"] = value });
                }
            }
        }
    }

    public bool IsInpaintManualSizeEnabled => !_inpaintFontSizeAuto;

    public int InpaintFontSize
    {
        get => _inpaintFontSize;
        set
        {
            int clamped = Math.Clamp(value, 12, 60);
            if (SetProperty(ref _inpaintFontSize, clamped))
            {
                OnPropertyChanged(nameof(InpaintFontSizeDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["inpaint_font_size"] = clamped });
                }
            }
        }
    }

    public string InpaintFontSizeDisplay => $"{_inpaintFontSize} px";

    public string PlacementMode
    {
        get => _placementMode;
        set
        {
            if (SetProperty(ref _placementMode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["placement_mode"] = value });
                UpdatePlacementDescription();
            }
        }
    }

    public string PlacementDescription
    {
        get => _placementDescription;
        private set => SetProperty(ref _placementDescription, value);
    }

    public string PreviewSampleText
    {
        get => _previewSampleText;
        private set => SetProperty(ref _previewSampleText, value);
    }

    public int PreviewBackdropIndex
    {
        get => _previewBackdropIndex;
        set
        {
            int clamped = Math.Clamp(value, 0, 2);
            if (SetProperty(ref _previewBackdropIndex, clamped))
            {
                OnPropertyChanged(nameof(PreviewBackdropMode));
            }
        }
    }

    public string PreviewBackdropMode => _previewBackdropIndex switch
    {
        1 => "light",
        2 => "checker",
        _ => "dark"
    };

    public string BoxOverlayMode
    {
        get => _boxOverlayMode;
        set
        {
            if (SetProperty(ref _boxOverlayMode, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_mode"] = value });
            }
        }
    }

    public string BoxOverlayBarVisibility
    {
        get => _boxOverlayBarVisibility;
        set
        {
            if (SetProperty(ref _boxOverlayBarVisibility, value))
            {
                OnPropertyChanged(nameof(IsBoxDelaySliderEnabled));
                if (!_isSyncing && !string.IsNullOrWhiteSpace(value))
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_bar_visibility"] = value });
                }
            }
        }
    }

    public bool IsBoxDelaySliderEnabled => !string.Equals(_boxOverlayBarVisibility, "always", StringComparison.OrdinalIgnoreCase);

    public int BoxOverlayBarHideDelayMs
    {
        get => _boxOverlayBarHideDelayMs;
        set
        {
            int clamped = Math.Clamp(value, 100, 1500);
            if (SetProperty(ref _boxOverlayBarHideDelayMs, clamped))
            {
                OnPropertyChanged(nameof(BoxOverlayDelayDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_bar_hide_delay_ms"] = clamped });
                }
            }
        }
    }

    public string BoxOverlayDelayDisplay => $"{_boxOverlayBarHideDelayMs} ms";

    public double BoxOverlayBgOpacityPercent
    {
        get => _boxOverlayBgOpacityPercent;
        set
        {
            double clamped = Math.Round(Math.Clamp(value, 0, 100));
            if (SetProperty(ref _boxOverlayBgOpacityPercent, clamped))
            {
                OnPropertyChanged(nameof(BoxOverlayBgOpacityDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_bg_opacity"] = Math.Round(clamped / 100.0, 2) });
                }
            }
        }
    }

    public string BoxOverlayBgOpacityDisplay => $"{(int)_boxOverlayBgOpacityPercent}%";

    public double BoxOverlayTextOpacityPercent
    {
        get => _boxOverlayTextOpacityPercent;
        set
        {
            double clamped = Math.Round(Math.Clamp(value, 5, 100));
            if (SetProperty(ref _boxOverlayTextOpacityPercent, clamped))
            {
                OnPropertyChanged(nameof(BoxOverlayTextOpacityDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_text_opacity"] = Math.Round(clamped / 100.0, 2) });
                }
            }
        }
    }

    public string BoxOverlayTextOpacityDisplay => $"{(int)_boxOverlayTextOpacityPercent}%";

    public string BoxOverlayFontFamily
    {
        get => _boxOverlayFontFamily;
        set
        {
            string clean = string.IsNullOrWhiteSpace(value) || value == "Default" ? "Segoe UI" : value.Trim();
            if (SetProperty(ref _boxOverlayFontFamily, clean))
            {
                UpdateFavoriteState();
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_font_family"] = clean });
                }
            }
        }
    }

    public int BoxOverlayFontSize
    {
        get => _boxOverlayFontSize;
        set
        {
            int clamped = Math.Clamp(value, 10, 72);
            if (SetProperty(ref _boxOverlayFontSize, clamped))
            {
                OnPropertyChanged(nameof(BoxOverlayFontSizeDisplay));
                if (!_isSyncing)
                {
                    Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_font_size"] = clamped });
                }
            }
        }
    }

    public string BoxOverlayFontSizeDisplay => $"{_boxOverlayFontSize} px";

    public string BoxOverlayTextAlign
    {
        get => _boxOverlayTextAlign;
        set
        {
            if (SetProperty(ref _boxOverlayTextAlign, value) && !_isSyncing && !string.IsNullOrWhiteSpace(value))
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_text_align"] = value });
            }
        }
    }

    public bool BoxOverlayFontBold
    {
        get => _boxOverlayFontBold;
        set
        {
            if (SetProperty(ref _boxOverlayFontBold, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_font_bold"] = value });
            }
        }
    }

    public bool BoxOverlayFontStroke
    {
        get => _boxOverlayFontStroke;
        set
        {
            if (SetProperty(ref _boxOverlayFontStroke, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_font_stroke"] = value });
            }
        }
    }

    public bool BoxOverlayLocked
    {
        get => _boxOverlayLocked;
        set
        {
            if (SetProperty(ref _boxOverlayLocked, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_locked"] = value });
            }
        }
    }

    public bool BoxOverlayDynamicExpand
    {
        get => _boxOverlayDynamicExpand;
        set
        {
            if (SetProperty(ref _boxOverlayDynamicExpand, value) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_dynamic_expand"] = value });
            }
        }
    }

    public string BoxOverlayTextColor
    {
        get => _boxOverlayTextColor;
        set
        {
            if (SetProperty(ref _boxOverlayTextColor, value ?? string.Empty) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_text_color"] = _boxOverlayTextColor });
            }
        }
    }

    public string BoxOverlayStrokeColor
    {
        get => _boxOverlayStrokeColor;
        set
        {
            if (SetProperty(ref _boxOverlayStrokeColor, value ?? string.Empty) && !_isSyncing)
            {
                Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["box_overlay_stroke_color"] = _boxOverlayStrokeColor });
            }
        }
    }

    public void AttachOverlayManager(OverlayManager? overlayManager) => _overlayManager = overlayManager;

    public void PreviewTypographyColor(string targetField, string hex)
    {
        if (string.Equals(targetField, "text", StringComparison.Ordinal))
        {
            _transTextColor = hex;
            OnPropertyChanged(nameof(TransTextColor));
        }
        else if (string.Equals(targetField, "stroke", StringComparison.Ordinal))
        {
            _transStrokeColor = hex;
            OnPropertyChanged(nameof(TransStrokeColor));
        }
    }

    public void PreviewBoxOverlayColor(string targetField, string hex)
    {
        if (string.Equals(targetField, "text", StringComparison.Ordinal))
        {
            _boxOverlayTextColor = hex ?? string.Empty;
            OnPropertyChanged(nameof(BoxOverlayTextColor));
        }
        else if (string.Equals(targetField, "stroke", StringComparison.Ordinal))
        {
            _boxOverlayStrokeColor = hex ?? string.Empty;
            OnPropertyChanged(nameof(BoxOverlayStrokeColor));
        }
    }

    public void ToggleFavoriteFont() => ToggleFavoriteFontFor(TextFontFamily);

    private void ToggleFavoriteFontFor(string? targetFont)
    {
        string current = string.IsNullOrWhiteSpace(targetFont) ? "Default" : targetFont.Trim();
        var updated = new List<string>(Store.FavoriteFonts);
        int idx = updated.FindIndex(f => string.Equals(f, current, StringComparison.OrdinalIgnoreCase));
        if (idx >= 0)
        {
            updated.RemoveAt(idx);
        }
        else
        {
            updated.Add(current);
        }

        Store.ApplyLocalConfigPatch(new Dictionary<string, object?> { ["favorite_fonts"] = updated });
        RebuildFontOptions();
        UpdateFavoriteState();
    }

    public void RefreshAll()
    {
        _isSyncing = true;
        try
        {
            RebuildLocalizedOptions();
            RebuildFontOptions();

            OcrModelTier = Store.OcrModelTier;
            RapidOcrFastMode = Store.RapidOcrFastMode;
            SmartBgFilterEnabled = Store.SmartBgFilterEnabled;
            FilterVerticalSigns = Store.FilterVerticalSigns;
            LiveSubtitleMode = Store.LiveSubtitleMode;
            LiveInpaintMode = Store.LiveInpaintMode;
            LiveSubTsukiMode = Store.LiveSubTsukiMode;
            LiveOcrInterval = Store.LiveOcrInterval;
            AutoHideEnabled = Store.AutoHideEnabled;
            AutoHideDelay = Store.AutoHideDelay;

            TextFontFamily = Store.TextFontFamily;
            TextFontBold = Store.TextFontBold;
            TransFontStroke = Store.TransFontStroke;
            TransStrokeWidth = Store.TransStrokeWidth;
            TransTextColor = Store.TransTextColor;
            TransStrokeColor = Store.TransStrokeColor;
            InpaintFontSizeAuto = Store.InpaintFontSizeAuto;
            InpaintFontSize = Store.InpaintFontSize;
            PlacementMode = Store.PlacementMode;
            PreviewSampleText = TranslationLanguageCatalog.GetPreviewSample(Store.TargetLang);

            BoxOverlayMode = Store.BoxOverlayMode;
            BoxOverlayBarVisibility = Store.BoxOverlayBarVisibility;
            BoxOverlayBarHideDelayMs = Store.BoxOverlayBarHideDelayMs;
            BoxOverlayBgOpacityPercent = Math.Round(Store.BoxOverlayBgOpacity * 100.0);
            BoxOverlayTextOpacityPercent = Math.Round(Store.BoxOverlayTextOpacity * 100.0);
            BoxOverlayFontFamily = Store.BoxOverlayFontFamily;
            BoxOverlayFontSize = Store.BoxOverlayFontSize;
            BoxOverlayTextAlign = Store.BoxOverlayTextAlign;
            BoxOverlayFontBold = Store.BoxOverlayFontBold;
            BoxOverlayFontStroke = Store.BoxOverlayFontStroke;
            BoxOverlayLocked = Store.BoxOverlayLocked;
            BoxOverlayDynamicExpand = Store.BoxOverlayDynamicExpand;
            BoxOverlayTextColor = Store.BoxOverlayTextColor;
            BoxOverlayStrokeColor = Store.BoxOverlayStrokeColor;

            UpdateOcrTierDescription();
            UpdatePlacementDescription();
            UpdateFavoriteState();
        }
        finally
        {
            _isSyncing = false;
        }
    }

    private void RebuildLocalizedOptions()
    {
        OcrTierOptions.Clear();
        OcrTierOptions.Add(new("medium", Loc.Instance["ocr_medium"]));
        OcrTierOptions.Add(new("small", Loc.Instance["ocr_small"]));
        OcrTierOptions.Add(new("tiny", Loc.Instance["ocr_tiny"]));

        PlacementModeOptions.Clear();
        PlacementModeOptions.Add(new("Dialogue Box", Loc.Instance["pm_dialogue_box"]));
        PlacementModeOptions.Add(new("Accurate Flow", Loc.Instance["pm_accurate_flow"]));
        PlacementModeOptions.Add(new("Accurate", Loc.Instance["pm_accurate"]));

        BoxLayoutModeOptions.Clear();
        BoxLayoutModeOptions.Add(new("bar_bottom", Loc.Instance["box_overlay_mode_bar_bottom"]));
        BoxLayoutModeOptions.Add(new("bar_top", Loc.Instance["box_overlay_mode_bar_top"]));
        BoxLayoutModeOptions.Add(new("box", Loc.Instance["box_overlay_mode_box"]));

        BoxVisibilityOptions.Clear();
        BoxVisibilityOptions.Add(new("peek_line", Loc.Instance["box_overlay_vis_peek"]));
        BoxVisibilityOptions.Add(new("auto_hide", Loc.Instance["box_overlay_vis_auto_hide"]));
        BoxVisibilityOptions.Add(new("always", Loc.Instance["box_overlay_vis_always"]));

        BoxTextAlignOptions.Clear();
        BoxTextAlignOptions.Add(new("center", Loc.Instance["box_overlay_align_center"]));
        BoxTextAlignOptions.Add(new("left", Loc.Instance["box_overlay_align_left"]));

        PreviewBackdropTitles.Clear();
        PreviewBackdropTitles.Add(Loc.Instance["preview_bg_dark"]);
        PreviewBackdropTitles.Add(Loc.Instance["preview_bg_light"]);
        PreviewBackdropTitles.Add(Loc.Instance["preview_bg_checker"]);
    }

    private void RebuildFontOptions()
    {
        _cachedSystemFontNames ??= Fonts.SystemFontFamilies
            .Select(f => f.Source)
            .Where(s => !string.IsNullOrWhiteSpace(s))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(s => s, StringComparer.OrdinalIgnoreCase)
            .ToList();

        List<FontOptionItem> inpaintItems = FontSearchRanker.BuildCatalog(
            _cachedSystemFontNames,
            Store.FavoriteFonts,
            Store.TargetLang,
            includeDefault: true,
            googleFonts: Store.InstalledGoogleFonts);

        FontOptions.Clear();
        foreach (FontOptionItem item in inpaintItems)
        {
            FontOptions.Add(item);
        }

        List<FontOptionItem> boxItems = FontSearchRanker.BuildCatalog(
            _cachedSystemFontNames,
            Store.FavoriteFonts,
            Store.TargetLang,
            includeDefault: false,
            googleFonts: Store.InstalledGoogleFonts);

        BoxFontOptions.Clear();
        foreach (FontOptionItem item in boxItems)
        {
            BoxFontOptions.Add(item);
        }
    }

    private void UpdateOcrTierDescription()
    {
        string tier = (_ocrModelTier ?? "medium").Trim().ToLowerInvariant();
        if (tier == "tiny")
        {
            OcrTierDescription = Loc.Instance["ocr_tier_desc_tiny"];
            OcrTierTone = "green";
        }
        else if (tier == "small")
        {
            OcrTierDescription = Loc.Instance["ocr_tier_desc_small"];
            OcrTierTone = "cyan";
        }
        else
        {
            OcrTierDescription = Loc.Instance["ocr_tier_desc_medium"];
            OcrTierTone = "yellow";
        }
    }

    private void UpdatePlacementDescription()
    {
        PlacementDescription = _placementMode switch
        {
            "Accurate Flow" => Loc.Instance["desc_pm_accurate_flow"],
            "Accurate" => Loc.Instance["desc_pm_accurate"],
            _ => Loc.Instance["desc_pm_dialogue_box"]
        };
    }

    private void UpdateFavoriteState()
    {
        IsCurrentFontFavorite = Store.FavoriteFonts.Any(f =>
            string.Equals(f, _textFontFamily, StringComparison.OrdinalIgnoreCase));
        IsBoxFontFavorite = Store.FavoriteFonts.Any(f =>
            string.Equals(f, _boxOverlayFontFamily, StringComparison.OrdinalIgnoreCase));
    }

    private async Task TranslateNowAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("ocr.translate_now").ConfigureAwait(false);
        }
    }

    private async Task HideOverlaysAsync()
    {
        _overlayManager?.HideInpaintLocal();
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("ocr.hide_overlay").ConfigureAwait(false);
        }
    }

    private async Task SelectRegionAsync()
    {
        if (_overlayManager is not null)
        {
            await _overlayManager.RequestRegionSelectionAsync("profile", Store.ActiveProfileId).ConfigureAwait(false);
        }
    }

    public async Task<bool> CheckClassifierModelReadyAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return false;
        }

        try
        {
            System.Text.Json.JsonElement res = await _host.SendRequestAsync("fonts.model_status", timeoutMs: 10000).ConfigureAwait(false);
            return res.TryGetProperty("installed", out System.Text.Json.JsonElement inst) &&
                   inst.ValueKind == System.Text.Json.JsonValueKind.True;
        }
        catch
        {
            return false;
        }
    }

    public async Task ArmAutoFontAsync(string target)
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        await _host.SendRequestAsync("fonts.auto_arm", new { target }).ConfigureAwait(false);
    }

    public async Task CancelAutoFontAsync()
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        await _host.SendRequestAsync("fonts.auto_cancel").ConfigureAwait(false);
    }

    private async Task ToggleAutoFontAsync(string target)
    {
        if (_host is null || !_host.IsRunning)
        {
            return;
        }

        bool isSameArmed = Store.IsAutoFontArmed &&
                           string.Equals(Store.AutoFontArmedTarget, target, StringComparison.OrdinalIgnoreCase);
        if (isSameArmed)
        {
            await CancelAutoFontAsync().ConfigureAwait(false);
            return;
        }

        await ArmAutoFontAsync(target).ConfigureAwait(false);
    }

    public void ApplyGoogleFontSelection(string family, string target)
    {
        if (string.IsNullOrWhiteSpace(family))
        {
            return;
        }

        if (string.Equals(target, "box", StringComparison.OrdinalIgnoreCase))
        {
            BoxOverlayFontFamily = family;
        }
        else
        {
            TextFontFamily = family;
        }
    }

    private async Task ToggleBoxPreviewAsync()
    {
        IsBoxPreviewVisible = !IsBoxPreviewVisible;
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("box_overlay.preview", new
            {
                text = PreviewSampleText,
                visible = IsBoxPreviewVisible
            }).ConfigureAwait(false);
            return;
        }

        _overlayManager?.ToggleBoxPreviewLocal(PreviewSampleText, IsBoxPreviewVisible);
    }

    private async Task ResetBoxGeometryAsync()
    {
        if (_host is not null && _host.IsRunning)
        {
            await _host.SendRequestAsync("box_overlay.reset_geometry").ConfigureAwait(false);
        }
        else
        {
            Store.ApplyLocalConfigPatch(new Dictionary<string, object?>
            {
                ["box_overlay_geom"] = new[] { 560, 760, 800, 160 }
            }, sendToBackend: false);
        }
    }

    private void OnStoreConfigSynced(object? sender, EventArgs e) => DispatchUi(RefreshAll);

    private void OnStorePropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(AppStateStore.TargetLang))
        {
            DispatchUi(() =>
            {
                PreviewSampleText = TranslationLanguageCatalog.GetPreviewSample(Store.TargetLang);
                RebuildFontOptions();
            });
        }
        else if (e.PropertyName == nameof(AppStateStore.FavoriteFonts) ||
                 e.PropertyName == nameof(AppStateStore.InstalledGoogleFonts))
        {
            DispatchUi(() =>
            {
                RebuildFontOptions();
                UpdateFavoriteState();
            });
        }
        else if (e.PropertyName is nameof(AppStateStore.IsAutoFontArmed)
                 or nameof(AppStateStore.AutoFontArmedTarget)
                 or nameof(AppStateStore.IsAutoFontBusy)
                 or nameof(AppStateStore.AutoFontStatusText))
        {
            DispatchUi(() =>
            {
                OnPropertyChanged(nameof(IsInpaintAutoFontArmed));
                OnPropertyChanged(nameof(IsBoxAutoFontArmed));
                OnPropertyChanged(nameof(IsAutoFontBusy));
                OnPropertyChanged(nameof(AutoFontStatusText));
                OnPropertyChanged(nameof(HasAutoFontStatus));
                OnPropertyChanged(nameof(InpaintAutoFontButtonText));
                OnPropertyChanged(nameof(BoxAutoFontButtonText));
            });
        }
    }

    private void OnLocalizationChanged(object? sender, PropertyChangedEventArgs e) => DispatchUi(RefreshAll);

    private static void DispatchUi(Action action)
    {
        System.Windows.Threading.Dispatcher? dispatcher = System.Windows.Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(action);
            return;
        }

        action();
    }

    public void Dispose()
    {
        Store.ConfigSynced -= OnStoreConfigSynced;
        Store.PropertyChanged -= OnStorePropertyChanged;
        Loc.Instance.PropertyChanged -= OnLocalizationChanged;
    }
}
