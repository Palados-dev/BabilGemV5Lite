using System.Windows.Media;
using BabilBoxOverlay.Interop;
using BabilBoxOverlay.Models;
using static BabilBoxOverlay.Interop.DirectCompositionNative;

namespace BabilBoxOverlay.Services;

/// <summary>
/// Hardware-accelerated DirectComposition + Direct2D + DirectWrite renderer for TranslationSurfaceWindow.
/// Matches TranslationSurfaceView.xaml(.cs) visuals across bar_top, bar_bottom, and box modes.
/// </summary>
internal sealed unsafe class DirectCompositionSurfaceRenderer : IDisposable
{
    private readonly IntPtr _hwnd;
    private readonly Action<string, string>? _onError;

    private IntPtr _d2dFactory;
    private IntPtr _dwFactory;

    private IntPtr _d3dDevice;
    private IntPtr _d3dContext;
    private IntPtr _dxgiDevice;
    private IntPtr _dxgiAdapter;
    private IntPtr _dxgiFactory2;
    private IntPtr _swapChain;
    private IntPtr _dcompDevice;
    private IntPtr _dcompTarget;
    private IntPtr _dcompVisual;
    private IntPtr _d2dDevice;
    private IntPtr _d2dContext;
    private IntPtr _targetBitmap;
    private IntPtr _shadowEffect;

    private uint _bufferWidth;
    private uint _bufferHeight;
    private float _dpiScale = 1.0f;
    private bool _disposed;

    public DirectCompositionSurfaceRenderer(IntPtr hwnd, Action<string, string>? onError = null)
    {
        _hwnd = hwnd;
        _onError = onError;
        InitializeFactories();
        InitializeDeviceResources(1, 1, 1.0f);
    }

    public void Render(OverlayStateSnapshot snapshot, int physicalWidth, int physicalHeight, double dpiScale, bool barHidden = false)
    {
        if (_disposed)
        {
            return;
        }

        uint targetW = (uint)Math.Max(1, physicalWidth);
        uint targetH = (uint)Math.Max(1, physicalHeight);
        float targetScale = (float)(double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0);

        for (int attempt = 0; attempt < 2; attempt++)
        {
            try
            {
                EnsureSurfaceSize(targetW, targetH, targetScale);
                int hr = RenderFrameInternal(snapshot, targetW, targetH, targetScale, barHidden);
                if (IsDeviceLostHResult(hr))
                {
                    DiscardDeviceResources();
                    InitializeDeviceResources(targetW, targetH, targetScale);
                    continue;
                }

                if (hr < 0)
                {
                    _onError?.Invoke("DCOMP_RENDER_FAILED", $"Direct2D/DirectComposition render failed (hr=0x{hr:X8}).");
                }

                return;
            }
            catch (Exception ex) when (attempt == 0)
            {
                DiscardDeviceResources();
                try
                {
                    InitializeDeviceResources(targetW, targetH, targetScale);
                }
                catch
                {
                    _onError?.Invoke("DCOMP_RECOVERY_FAILED", ex.Message);
                    return;
                }
            }
            catch (Exception ex)
            {
                _onError?.Invoke("DCOMP_RENDER_FAILED", ex.Message);
                return;
            }
        }
    }

    /// <summary>
    /// Measures physical pixel surface height required to display text at full configured FontSize.
    /// </summary>
    public int MeasureRequiredSurfaceHeightPhys(OverlayStateSnapshot snapshot, int physicalWidth, double dpiScale)
    {
        if (_disposed || _dwFactory == IntPtr.Zero || string.IsNullOrWhiteSpace(snapshot.CurrentText) || physicalWidth <= 0)
        {
            return 0;
        }

        float scale = (float)(double.IsFinite(dpiScale) && dpiScale >= 0.5 ? dpiScale : 1.0);
        float wDip = physicalWidth / scale;
        GetPadding(snapshot.Mode, out float padL, out float padT, out float padR, out float padB);
        float availW = Math.Max(1f, wDip - padL - padR);

        string fontFamily = OverlayState.NormalizeFontFamily(snapshot.FontFamily);
        int weight = snapshot.FontBold ? DWRITE_FONT_WEIGHT_BOLD : DWRITE_FONT_WEIGHT_NORMAL;
        string locale = string.Equals(snapshot.UiLanguage, "en", StringComparison.OrdinalIgnoreCase) ? "en-US" : "tr-TR";
        int textAlign = snapshot.TextAlign == TextAlignmentMode.Left
            ? DWRITE_TEXT_ALIGNMENT_LEADING
            : DWRITE_TEXT_ALIGNMENT_CENTER;

        IntPtr textFormat = IntPtr.Zero;
        IntPtr textLayout = IntPtr.Zero;
        try
        {
            if (DWriteCreateTextFormat(_dwFactory, fontFamily, weight, snapshot.FontSize, locale, out textFormat) < 0)
            {
                return 0;
            }

            DWriteTextFormatSetTextAlignment(textFormat, textAlign);
            DWriteTextFormatSetWordWrapping(textFormat, DWRITE_WORD_WRAPPING_WRAP);

            if (DWriteCreateTextLayout(_dwFactory, snapshot.CurrentText, textFormat, availW, 4096f, out textLayout) < 0)
            {
                return 0;
            }

            if (DWriteTextLayoutGetMetrics(textLayout, out DWRITE_TEXT_METRICS metrics) < 0)
            {
                return 0;
            }

            return (int)Math.Ceiling((metrics.height + padT + padB + 6f) * scale);
        }
        finally
        {
            SafeRelease(ref textLayout);
            SafeRelease(ref textFormat);
        }
    }

    private void InitializeFactories()
    {
        int hr = D2D1CreateFactory(0, IID_ID2D1Factory1, IntPtr.Zero, out _d2dFactory);
        ThrowIfFailed(hr, nameof(D2D1CreateFactory));

        hr = DWriteCreateFactory(0, IID_IDWriteFactory, out _dwFactory);
        ThrowIfFailed(hr, nameof(DWriteCreateFactory));
    }

    private void InitializeDeviceResources(uint width, uint height, float dpiScale)
    {
        int[] levels = [0xB100, 0xB000, 0xA100, 0xA000, 0x9300, 0x9100];
        int hr;
        fixed (int* pLevels = levels)
        {
            hr = D3D11CreateDevice(
                IntPtr.Zero,
                D3D_DRIVER_TYPE_HARDWARE,
                IntPtr.Zero,
                D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                pLevels,
                (uint)levels.Length,
                D3D11_SDK_VERSION,
                out _d3dDevice,
                out _,
                out _d3dContext);

            if (hr < 0)
            {
                hr = D3D11CreateDevice(
                    IntPtr.Zero,
                    D3D_DRIVER_TYPE_WARP,
                    IntPtr.Zero,
                    D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                    pLevels,
                    (uint)levels.Length,
                    D3D11_SDK_VERSION,
                    out _d3dDevice,
                    out _,
                    out _d3dContext);
            }
        }
        ThrowIfFailed(hr, nameof(D3D11CreateDevice));

        ThrowIfFailed(QueryInterface(_d3dDevice, IID_IDXGIDevice, out _dxgiDevice), "QI(IDXGIDevice)");
        ThrowIfFailed(DxgiDeviceGetAdapter(_dxgiDevice, out _dxgiAdapter), nameof(DxgiDeviceGetAdapter));
        ThrowIfFailed(DxgiObjectGetParent(_dxgiAdapter, IID_IDXGIFactory2, out _dxgiFactory2), "GetParent(IDXGIFactory2)");

        var scDesc = new DXGI_SWAP_CHAIN_DESC1
        {
            Width = width,
            Height = height,
            Format = DXGI_FORMAT_B8G8R8A8_UNORM,
            Stereo = 0,
            SampleDesc = new DXGI_SAMPLE_DESC { Count = 1, Quality = 0 },
            BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT,
            BufferCount = 2,
            Scaling = DXGI_SCALING_STRETCH,
            SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL,
            AlphaMode = DXGI_ALPHA_MODE_PREMULTIPLIED,
            Flags = 0
        };
        ThrowIfFailed(DxgiFactory2CreateSwapChainForComposition(_dxgiFactory2, _d3dDevice, scDesc, out _swapChain), nameof(DxgiFactory2CreateSwapChainForComposition));

        ThrowIfFailed(DCompositionCreateDevice(_dxgiDevice, IID_IDCompositionDevice, out _dcompDevice), nameof(DCompositionCreateDevice));
        ThrowIfFailed(DCompCreateTargetForHwnd(_dcompDevice, _hwnd, topmost: true, out _dcompTarget), nameof(DCompCreateTargetForHwnd));
        ThrowIfFailed(DCompCreateVisual(_dcompDevice, out _dcompVisual), nameof(DCompCreateVisual));
        ThrowIfFailed(DCompVisualSetContent(_dcompVisual, _swapChain), nameof(DCompVisualSetContent));
        ThrowIfFailed(DCompTargetSetRoot(_dcompTarget, _dcompVisual), nameof(DCompTargetSetRoot));
        ThrowIfFailed(DCompCommit(_dcompDevice), nameof(DCompCommit));

        ThrowIfFailed(D2DFactory1CreateDevice(_d2dFactory, _dxgiDevice, out _d2dDevice), nameof(D2DFactory1CreateDevice));
        ThrowIfFailed(D2DDeviceCreateDeviceContext(_d2dDevice, out _d2dContext), nameof(D2DDeviceCreateDeviceContext));
        ThrowIfFailed(D2DCtxCreateEffect(_d2dContext, CLSID_D2D1Shadow, out _shadowEffect), nameof(D2DCtxCreateEffect));

        D2DCtxSetAntialiasMode(_d2dContext, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE);
        D2DCtxSetTextAntialiasMode(_d2dContext, D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE);
        D2DCtxSetUnitMode(_d2dContext, D2D1_UNIT_MODE_DIPS);

        _bufferWidth = width;
        _bufferHeight = height;
        _dpiScale = dpiScale;
        BindSwapChainTargetBitmap(dpiScale);
    }

    private void EnsureSurfaceSize(uint width, uint height, float dpiScale)
    {
        if (_swapChain == IntPtr.Zero)
        {
            InitializeDeviceResources(width, height, dpiScale);
            return;
        }

        if (_bufferWidth != width || _bufferHeight != height)
        {
            D2DCtxSetTarget(_d2dContext, IntPtr.Zero);
            SafeRelease(ref _targetBitmap);

            int hr = SwapChainResizeBuffers(_swapChain, width, height);
            if (IsDeviceLostHResult(hr))
            {
                DiscardDeviceResources();
                InitializeDeviceResources(width, height, dpiScale);
                return;
            }

            ThrowIfFailed(hr, nameof(SwapChainResizeBuffers));
            _bufferWidth = width;
            _bufferHeight = height;
            _dpiScale = dpiScale;
            BindSwapChainTargetBitmap(dpiScale);
        }
        else if (Math.Abs(_dpiScale - dpiScale) > 0.001f || _targetBitmap == IntPtr.Zero)
        {
            D2DCtxSetTarget(_d2dContext, IntPtr.Zero);
            SafeRelease(ref _targetBitmap);
            _dpiScale = dpiScale;
            BindSwapChainTargetBitmap(dpiScale);
        }
    }

    private void BindSwapChainTargetBitmap(float dpiScale)
    {
        float dpi = 96.0f * dpiScale;
        ThrowIfFailed(SwapChainGetBuffer(_swapChain, 0, IID_IDXGISurface, out IntPtr dxgiSurface), nameof(SwapChainGetBuffer));
        try
        {
            var props = new D2D1_BITMAP_PROPERTIES1
            {
                pixelFormat = new D2D1_PIXEL_FORMAT
                {
                    format = DXGI_FORMAT_B8G8R8A8_UNORM,
                    alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED
                },
                dpiX = dpi,
                dpiY = dpi,
                bitmapOptions = D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW,
                colorContext = IntPtr.Zero
            };

            ThrowIfFailed(D2DCtxCreateBitmapFromDxgiSurface(_d2dContext, dxgiSurface, props, out _targetBitmap), nameof(D2DCtxCreateBitmapFromDxgiSurface));
            D2DCtxSetTarget(_d2dContext, _targetBitmap);
            D2DCtxSetDpi(_d2dContext, dpi, dpi);
        }
        finally
        {
            SafeRelease(ref dxgiSurface);
        }
    }

    private int RenderFrameInternal(OverlayStateSnapshot snapshot, uint physW, uint physH, float dpiScale, bool barHidden)
    {
        float wDip = physW / dpiScale;
        float hDip = physH / dpiScale;

        IntPtr textFormat = IntPtr.Zero;
        IntPtr textLayout = IntPtr.Zero;
        IntPtr textBrush = IntPtr.Zero;
        IntPtr haloBrush = IntPtr.Zero;
        IntPtr textCmdList = IntPtr.Zero;
        IntPtr shadowOutput = IntPtr.Zero;
        IntPtr fillGeo = IntPtr.Zero;
        IntPtr borderGeo = IntPtr.Zero;
        IntPtr stopCollection = IntPtr.Zero;
        IntPtr bgBrush = IntPtr.Zero;
        IntPtr borderBrush = IntPtr.Zero;

        try
        {
            GetPadding(snapshot.Mode, out float padL, out float padT, out float padR, out float padB);
            float availW = Math.Max(1f, wDip - padL - padR);
            float availH = Math.Max(1f, hDip - padT - padB);

            D2D1_POINT_2F textOrigin = default;
            bool hasText = !string.IsNullOrEmpty(snapshot.CurrentText);

            if (hasText)
            {
                string fontFamily = OverlayState.NormalizeFontFamily(snapshot.FontFamily);
                int weight = snapshot.FontBold ? DWRITE_FONT_WEIGHT_BOLD : DWRITE_FONT_WEIGHT_NORMAL;
                string locale = string.Equals(snapshot.UiLanguage, "en", StringComparison.OrdinalIgnoreCase) ? "en-US" : "tr-TR";
                int textAlign = snapshot.TextAlign == TextAlignmentMode.Left
                    ? DWRITE_TEXT_ALIGNMENT_LEADING
                    : DWRITE_TEXT_ALIGNMENT_CENTER;

                float effectiveFontSize = snapshot.FontSize;
                DWRITE_TEXT_METRICS metrics;
                while (true)
                {
                    SafeRelease(ref textLayout);
                    SafeRelease(ref textFormat);

                    ThrowIfFailed(DWriteCreateTextFormat(_dwFactory, fontFamily, weight, effectiveFontSize, locale, out textFormat), nameof(DWriteCreateTextFormat));
                    DWriteTextFormatSetTextAlignment(textFormat, textAlign);
                    DWriteTextFormatSetWordWrapping(textFormat, DWRITE_WORD_WRAPPING_WRAP);

                    ThrowIfFailed(DWriteCreateTextLayout(_dwFactory, snapshot.CurrentText, textFormat, availW, availH, out textLayout), nameof(DWriteCreateTextLayout));
                    ThrowIfFailed(DWriteTextLayoutGetMetrics(textLayout, out metrics), nameof(DWriteTextLayoutGetMetrics));

                    if (metrics.height <= availH || effectiveFontSize <= 12f)
                    {
                        break;
                    }

                    effectiveFontSize = Math.Max(12f, effectiveFontSize - 1f);
                }

                float textY = snapshot.Mode switch
                {
                    OverlayMode.BarTop => Math.Max(padT, hDip - padB - metrics.height),
                    OverlayMode.BarBottom => padT,
                    _ => padT + Math.Max(0f, (availH - metrics.height) * 0.5f)
                };
                textOrigin = new D2D1_POINT_2F { x = padL, y = textY };

                Color resolvedTextColor = ThemePalette.TryParseHex(snapshot.TextColorOverride, out Color customTextColor)
                    ? customTextColor
                    : snapshot.Theme.Text;
                Color resolvedHaloColor = ThemePalette.TryParseHex(snapshot.StrokeColorOverride, out Color customStrokeColor)
                    ? customStrokeColor
                    : (ThemePalette.GetLuminance(resolvedTextColor) > 0.50 ? Colors.Black : Colors.White);

                D2D1_COLOR_F textColor = ToD2DColor(resolvedTextColor);
                ThrowIfFailed(D2DCtxCreateSolidColorBrush(_d2dContext, textColor, out textBrush), "TextBrush");

                D2D1_COLOR_F haloColor = ToD2DColor(ThemePalette.WithAlpha(resolvedHaloColor, 0.94));
                ThrowIfFailed(D2DCtxCreateSolidColorBrush(_d2dContext, haloColor, out haloBrush), "HaloBrush");

                if (snapshot.FontStroke)
                {
                    // Record primary text into command list so CLSID_D2D1Shadow produces the WPF DropShadowEffect halo.
                    ThrowIfFailed(D2DCtxCreateCommandList(_d2dContext, out textCmdList), nameof(D2DCtxCreateCommandList));
                    D2DCtxSetTarget(_d2dContext, textCmdList);
                    try
                    {
                        D2DCtxBeginDraw(_d2dContext);
                        D2DCtxDrawTextLayout(_d2dContext, textOrigin, textLayout, textBrush);
                        int cmdHr = D2DCtxEndDraw(_d2dContext);
                        if (cmdHr < 0)
                        {
                            return cmdHr;
                        }
                        ThrowIfFailed(D2DCommandListClose(textCmdList), nameof(D2DCommandListClose));

                        D2DEffectSetFloat(_shadowEffect, D2D1_SHADOW_PROP_BLUR_STANDARD_DEVIATION, 2.2f);
                        D2DEffectSetVector4(_shadowEffect, D2D1_SHADOW_PROP_COLOR, new D2D1_VECTOR_4F
                        {
                            x = resolvedHaloColor.R / 255f,
                            y = resolvedHaloColor.G / 255f,
                            z = resolvedHaloColor.B / 255f,
                            w = 0.95f
                        });
                        D2DEffectSetInput(_shadowEffect, 0, textCmdList);
                        D2DEffectGetOutput(_shadowEffect, out shadowOutput);
                    }
                    finally
                    {
                        D2DCtxSetTarget(_d2dContext, _targetBitmap);
                    }
                }
            }

            double bgAlpha = Math.Clamp(snapshot.BgOpacity, OverlayState.MinBgOpacity, OverlayState.MaxBgOpacity);
            BuildSurfaceFillAndBrush(snapshot.Theme, snapshot.Mode, bgAlpha, wDip, hDip, barHidden, out fillGeo, out stopCollection, out bgBrush);
            bool drawBorder = bgAlpha > 0.01;
            if (drawBorder)
            {
                Color rawBorder = snapshot.Mode == OverlayMode.Box ? snapshot.Theme.BorderLight : snapshot.Theme.Border;
                D2D1_COLOR_F bCol = ToD2DColor(ThemePalette.WithAlpha(rawBorder, Math.Max(0.45, bgAlpha)));
                ThrowIfFailed(D2DCtxCreateSolidColorBrush(_d2dContext, bCol, out borderBrush), "BorderBrush");
                if (snapshot.Mode == OverlayMode.Box)
                {
                    float r = Math.Min(12f, Math.Min(wDip, hDip) * 0.5f);
                    borderGeo = barHidden
                        ? BuildBoxClosedBorderGeometry(wDip, hDip, r)
                        : BuildBoxOpenBorderGeometry(wDip, hDip, r);
                }
            }

            D2DCtxBeginDraw(_d2dContext);
            D2DCtxClear(_d2dContext, new D2D1_COLOR_F { r = 0, g = 0, b = 0, a = 0 });

            D2DCtxFillGeometry(_d2dContext, fillGeo, bgBrush);

            if (drawBorder)
            {
                if (snapshot.Mode == OverlayMode.BarTop && !barHidden)
                {
                    float y = hDip - 0.75f;
                    D2DCtxDrawLine(_d2dContext, new D2D1_POINT_2F { x = 0f, y = y }, new D2D1_POINT_2F { x = wDip, y = y }, borderBrush, 1.5f);
                }
                else if (snapshot.Mode == OverlayMode.BarBottom && !barHidden)
                {
                    D2DCtxDrawLine(_d2dContext, new D2D1_POINT_2F { x = 0f, y = 0.75f }, new D2D1_POINT_2F { x = wDip, y = 0.75f }, borderBrush, 1.5f);
                }
                else if (borderGeo != IntPtr.Zero)
                {
                    D2DCtxDrawGeometry(_d2dContext, borderGeo, borderBrush, 1.2f);
                }
            }

            if (hasText)
            {
                D2DCtxPushAxisAlignedClip(_d2dContext, new D2D1_RECT_F
                {
                    left = padL - 6f,
                    top = padT - 6f,
                    right = wDip - padR + 6f,
                    bottom = hDip - padB + 6f
                });

                float textOpacity = (float)Math.Clamp(snapshot.TextOpacity, OverlayState.MinTextOpacity, OverlayState.MaxTextOpacity);
                D2DCtxPushLayer(_d2dContext, textOpacity);

                if (shadowOutput != IntPtr.Zero)
                {
                    D2DCtxDrawImage(_d2dContext, shadowOutput);
                }

                if (snapshot.FontStroke)
                {
                    ReadOnlySpan<(float Dx, float Dy)> outlineOffsets =
                    [
                        (-1.25f, 0f), (1.25f, 0f), (0f, -1.25f), (0f, 1.25f),
                        (-0.9f, -0.9f), (0.9f, -0.9f), (-0.9f, 0.9f), (0.9f, 0.9f)
                    ];
                    foreach ((float dx, float dy) in outlineOffsets)
                    {
                        D2DCtxDrawTextLayout(
                            _d2dContext,
                            new D2D1_POINT_2F { x = textOrigin.x + dx, y = textOrigin.y + dy },
                            textLayout,
                            haloBrush);
                    }
                }

                D2DCtxDrawTextLayout(_d2dContext, textOrigin, textLayout, textBrush);

                D2DCtxPopLayer(_d2dContext);
                D2DCtxPopAxisAlignedClip(_d2dContext);
            }

            int endHr = D2DCtxEndDraw(_d2dContext);
            if (endHr < 0)
            {
                return endHr;
            }

            int presentHr = SwapChainPresent(_swapChain, 0, 0);
            if (presentHr < 0)
            {
                return presentHr;
            }

            return DCompCommit(_dcompDevice);
        }
        finally
        {
            // Detach transient command list after EndDraw so it is not retained across frames.
            if (_shadowEffect != IntPtr.Zero)
            {
                D2DEffectSetInput(_shadowEffect, 0, IntPtr.Zero, invalidate: false);
            }

            SafeRelease(ref borderBrush);
            SafeRelease(ref bgBrush);
            SafeRelease(ref stopCollection);
            SafeRelease(ref borderGeo);
            SafeRelease(ref fillGeo);
            SafeRelease(ref shadowOutput);
            SafeRelease(ref textCmdList);
            SafeRelease(ref haloBrush);
            SafeRelease(ref textBrush);
            SafeRelease(ref textLayout);
            SafeRelease(ref textFormat);
        }
    }

    private void BuildSurfaceFillAndBrush(
        ThemePalette theme,
        OverlayMode mode,
        double alpha,
        float wDip,
        float hDip,
        bool barHidden,
        out IntPtr fillGeo,
        out IntPtr stopCollection,
        out IntPtr brush)
    {
        Color baseColor = theme.IsLight ? theme.Card : theme.Bg;
        Color edgeColor = theme.IsLight ? theme.Bg : theme.Sidebar;
        float maxR = Math.Min(wDip, hDip) * 0.5f;

        if (mode == OverlayMode.BarTop)
        {
            float r = Math.Min(10f, maxR);
            fillGeo = barHidden
                ? BuildSelectiveRoundedRectGeometry(wDip, hDip, r, r, r, r)
                : BuildSelectiveRoundedRectGeometry(wDip, hDip, r, r, 0f, 0f);
            ReadOnlySpan<D2D1_GRADIENT_STOP> stops =
            [
                new() { position = 0.00f, color = ToD2DColor(edgeColor, 0.0) },
                new() { position = 0.18f, color = ToD2DColor(edgeColor, 0.62 * alpha) },
                new() { position = 0.55f, color = ToD2DColor(baseColor, 0.90 * alpha) },
                new() { position = 1.00f, color = ToD2DColor(baseColor, (barHidden ? 0.96 : 1.00) * alpha) }
            ];
            ThrowIfFailed(D2DCtxCreateGradientStopCollection(_d2dContext, stops, out stopCollection), nameof(D2DCtxCreateGradientStopCollection));
        }
        else if (mode == OverlayMode.BarBottom)
        {
            float r = Math.Min(10f, maxR);
            fillGeo = barHidden
                ? BuildSelectiveRoundedRectGeometry(wDip, hDip, r, r, r, r)
                : BuildSelectiveRoundedRectGeometry(wDip, hDip, 0f, 0f, r, r);
            ReadOnlySpan<D2D1_GRADIENT_STOP> stops =
            [
                new() { position = 0.00f, color = ToD2DColor(baseColor, (barHidden ? 0.96 : 1.00) * alpha) },
                new() { position = 0.45f, color = ToD2DColor(baseColor, 0.90 * alpha) },
                new() { position = 0.82f, color = ToD2DColor(edgeColor, 0.62 * alpha) },
                new() { position = 1.00f, color = ToD2DColor(edgeColor, 0.0) }
            ];
            ThrowIfFailed(D2DCtxCreateGradientStopCollection(_d2dContext, stops, out stopCollection), nameof(D2DCtxCreateGradientStopCollection));
        }
        else
        {
            float r = Math.Min(12f, maxR);
            fillGeo = barHidden
                ? BuildSelectiveRoundedRectGeometry(wDip, hDip, r, r, r, r)
                : BuildSelectiveRoundedRectGeometry(wDip, hDip, 0f, 0f, r, r);
            ReadOnlySpan<D2D1_GRADIENT_STOP> stops =
            [
                new() { position = 0.00f, color = ToD2DColor(theme.Card, alpha) },
                new() { position = 1.00f, color = ToD2DColor(theme.Bg, Math.Min(1.0, alpha * 1.04)) }
            ];
            ThrowIfFailed(D2DCtxCreateGradientStopCollection(_d2dContext, stops, out stopCollection), nameof(D2DCtxCreateGradientStopCollection));
        }

        ThrowIfFailed(D2DCtxCreateLinearGradientBrush(
            _d2dContext,
            new D2D1_POINT_2F { x = 0f, y = 0f },
            new D2D1_POINT_2F { x = 0f, y = hDip },
            stopCollection,
            out brush), nameof(D2DCtxCreateLinearGradientBrush));
    }

    private IntPtr BuildSelectiveRoundedRectGeometry(float w, float h, float tl, float tr, float br, float bl)
    {
        ThrowIfFailed(D2DFactoryCreatePathGeometry(_d2dFactory, out IntPtr geo), nameof(D2DFactoryCreatePathGeometry));
        ThrowIfFailed(D2DPathGeometryOpen(geo, out IntPtr sink), nameof(D2DPathGeometryOpen));
        try
        {
            D2DSinkBeginFigure(sink, new D2D1_POINT_2F { x = tl, y = 0f }, D2D1_FIGURE_BEGIN_FILLED);

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w - tr, y = 0f });
            if (tr > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = w, y = tr },
                    size = new D2D1_SIZE_F { width = tr, height = tr },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w, y = h - br });
            if (br > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = w - br, y = h },
                    size = new D2D1_SIZE_F { width = br, height = br },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = bl, y = h });
            if (bl > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = 0f, y = h - bl },
                    size = new D2D1_SIZE_F { width = bl, height = bl },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = 0f, y = tl });
            if (tl > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = tl, y = 0f },
                    size = new D2D1_SIZE_F { width = tl, height = tl },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkEndFigure(sink, D2D1_FIGURE_END_CLOSED);
            ThrowIfFailed(D2DSinkClose(sink), nameof(D2DSinkClose));
            return geo;
        }
        finally
        {
            SafeRelease(ref sink);
        }
    }

    private IntPtr BuildBoxOpenBorderGeometry(float w, float h, float r)
    {
        const float half = 0.6f;
        float ir = Math.Max(0f, r - half);
        ThrowIfFailed(D2DFactoryCreatePathGeometry(_d2dFactory, out IntPtr geo), nameof(D2DFactoryCreatePathGeometry));
        ThrowIfFailed(D2DPathGeometryOpen(geo, out IntPtr sink), nameof(D2DPathGeometryOpen));
        try
        {
            D2DSinkBeginFigure(sink, new D2D1_POINT_2F { x = half, y = 0f }, D2D1_FIGURE_BEGIN_HOLLOW);
            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = half, y = h - half - ir });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = half + ir, y = h - half },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w - half - ir, y = h - half });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = w - half, y = h - half - ir },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w - half, y = 0f });
            D2DSinkEndFigure(sink, D2D1_FIGURE_END_OPEN);
            ThrowIfFailed(D2DSinkClose(sink), nameof(D2DSinkClose));
            return geo;
        }
        finally
        {
            SafeRelease(ref sink);
        }
    }

    private IntPtr BuildBoxClosedBorderGeometry(float w, float h, float r)
    {
        const float half = 0.6f;
        float iw = Math.Max(1f, w - 2f * half);
        float ih = Math.Max(1f, h - 2f * half);
        float ir = Math.Max(0f, Math.Min(r - half, Math.Min(iw, ih) * 0.5f));
        ThrowIfFailed(D2DFactoryCreatePathGeometry(_d2dFactory, out IntPtr geo), nameof(D2DFactoryCreatePathGeometry));
        ThrowIfFailed(D2DPathGeometryOpen(geo, out IntPtr sink), nameof(D2DPathGeometryOpen));
        try
        {
            D2DSinkBeginFigure(sink, new D2D1_POINT_2F { x = half + ir, y = half }, D2D1_FIGURE_BEGIN_HOLLOW);
            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w - half - ir, y = half });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = w - half, y = half + ir },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = w - half, y = h - half - ir });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = w - half - ir, y = h - half },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = half + ir, y = h - half });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = half, y = h - half - ir },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkAddLine(sink, new D2D1_POINT_2F { x = half, y = half + ir });
            if (ir > 0.1f)
            {
                D2DSinkAddArc(sink, new D2D1_ARC_SEGMENT
                {
                    point = new D2D1_POINT_2F { x = half + ir, y = half },
                    size = new D2D1_SIZE_F { width = ir, height = ir },
                    sweepDirection = D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    arcSize = D2D1_ARC_SIZE_SMALL
                });
            }

            D2DSinkEndFigure(sink, D2D1_FIGURE_END_CLOSED);
            ThrowIfFailed(D2DSinkClose(sink), nameof(D2DSinkClose));
            return geo;
        }
        finally
        {
            SafeRelease(ref sink);
        }
    }

    private static void GetPadding(OverlayMode mode, out float left, out float top, out float right, out float bottom)
    {
        left = 24f;
        right = 24f;
        switch (mode)
        {
            case OverlayMode.BarTop:
                top = 16f;
                bottom = 12f;
                break;
            case OverlayMode.BarBottom:
                top = 12f;
                bottom = 16f;
                break;
            default:
                top = 14f;
                bottom = 14f;
                break;
        }
    }

    private static D2D1_COLOR_F ToD2DColor(Color c) => new()
    {
        r = c.R / 255f,
        g = c.G / 255f,
        b = c.B / 255f,
        a = c.A / 255f
    };

    private static D2D1_COLOR_F ToD2DColor(Color c, double alphaNormalized) => new()
    {
        r = c.R / 255f,
        g = c.G / 255f,
        b = c.B / 255f,
        a = (float)Math.Clamp(alphaNormalized, 0.0, 1.0)
    };

    private static void ThrowIfFailed(int hr, string operation)
    {
        if (hr < 0)
        {
            throw new InvalidOperationException($"{operation} failed with HRESULT 0x{hr:X8}.");
        }
    }

    private void DiscardDeviceResources()
    {
        if (_d2dContext != IntPtr.Zero)
        {
            D2DCtxSetTarget(_d2dContext, IntPtr.Zero);
        }

        SafeRelease(ref _shadowEffect);
        SafeRelease(ref _targetBitmap);
        SafeRelease(ref _d2dContext);
        SafeRelease(ref _d2dDevice);
        SafeRelease(ref _dcompVisual);
        SafeRelease(ref _dcompTarget);
        SafeRelease(ref _dcompDevice);
        SafeRelease(ref _swapChain);
        SafeRelease(ref _dxgiFactory2);
        SafeRelease(ref _dxgiAdapter);
        SafeRelease(ref _dxgiDevice);
        SafeRelease(ref _d3dContext);
        SafeRelease(ref _d3dDevice);
        _bufferWidth = 0;
        _bufferHeight = 0;
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        DiscardDeviceResources();
        SafeRelease(ref _dwFactory);
        SafeRelease(ref _d2dFactory);
    }
}
