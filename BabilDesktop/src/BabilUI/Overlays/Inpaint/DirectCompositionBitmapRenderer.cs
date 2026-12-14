using BabilDesktop.Shared.Interop;
using static BabilDesktop.Shared.Interop.DirectCompositionNative;

namespace BabilUI.Overlays.Inpaint;

/// <summary>
/// Hardware-accelerated D3D11 + DirectComposition + Direct2D 1.1 premultiplied BGRA bitmap presenter
/// with WARP fallback and automatic DXGI device-lost recovery.
/// </summary>
internal sealed unsafe class DirectCompositionBitmapRenderer : IDisposable
{
    private readonly IntPtr _hwnd;
    private readonly Action<string, string>? _onError;

    private IntPtr _d2dFactory;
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

    private uint _bufferWidth;
    private uint _bufferHeight;
    private bool _disposed;

    public DirectCompositionBitmapRenderer(IntPtr hwnd, Action<string, string>? onError = null)
    {
        _hwnd = hwnd;
        _onError = onError;
        ThrowIfFailed(D2D1CreateFactory(0, IID_ID2D1Factory1, IntPtr.Zero, out _d2dFactory), nameof(D2D1CreateFactory));
        InitializeDeviceResources(1, 1);
    }

    public bool PresentBgra(IntPtr bgraPtr, int imgW, int imgH, int stride, int displayW, int displayH)
    {
        if (_disposed || bgraPtr == IntPtr.Zero || imgW <= 0 || imgH <= 0 || stride < imgW * 4)
        {
            return false;
        }

        uint targetW = (uint)Math.Max(1, displayW);
        uint targetH = (uint)Math.Max(1, displayH);

        for (int attempt = 0; attempt < 2; attempt++)
        {
            try
            {
                EnsureSurfaceSize(targetW, targetH);
                int hr = RenderBitmapFrame(bgraPtr, (uint)imgW, (uint)imgH, (uint)stride, targetW, targetH);
                if (IsDeviceLostHResult(hr))
                {
                    DiscardDeviceResources();
                    InitializeDeviceResources(targetW, targetH);
                    continue;
                }

                if (hr < 0)
                {
                    _onError?.Invoke("INPAINT_DCOMP_FAILED", $"Direct2D bitmap render failed (hr=0x{hr:X8}).");
                    return false;
                }

                return true;
            }
            catch (Exception ex) when (attempt == 0)
            {
                DiscardDeviceResources();
                try
                {
                    InitializeDeviceResources(targetW, targetH);
                }
                catch
                {
                    _onError?.Invoke("INPAINT_DCOMP_RECOVERY_FAILED", ex.Message);
                    return false;
                }
            }
            catch (Exception ex)
            {
                _onError?.Invoke("INPAINT_DCOMP_FAILED", ex.Message);
                return false;
            }
        }

        return false;
    }

    public bool Clear()
    {
        if (_disposed || _d2dContext == IntPtr.Zero || _swapChain == IntPtr.Zero)
        {
            return false;
        }

        try
        {
            D2DCtxBeginDraw(_d2dContext);
            D2DCtxClear(_d2dContext, new D2D1_COLOR_F());
            int hr = D2DCtxEndDraw(_d2dContext);
            if (hr < 0)
            {
                return false;
            }

            hr = SwapChainPresent(_swapChain, 0, 0);
            if (hr < 0 && hr != DXGI_STATUS_OCCLUDED)
            {
                return false;
            }

            hr = DCompCommit(_dcompDevice);
            return hr >= 0;
        }
        catch
        {
            return false;
        }
    }

    private void InitializeDeviceResources(uint width, uint height)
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

        D2DCtxSetAntialiasMode(_d2dContext, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE);
        D2DCtxSetUnitMode(_d2dContext, D2D1_UNIT_MODE_DIPS);

        _bufferWidth = width;
        _bufferHeight = height;
        BindSwapChainTargetBitmap();
    }

    private void EnsureSurfaceSize(uint width, uint height)
    {
        if (_swapChain == IntPtr.Zero)
        {
            InitializeDeviceResources(width, height);
            return;
        }

        if (_bufferWidth != width || _bufferHeight != height || _targetBitmap == IntPtr.Zero)
        {
            D2DCtxSetTarget(_d2dContext, IntPtr.Zero);
            SafeRelease(ref _targetBitmap);

            int hr = SwapChainResizeBuffers(_swapChain, width, height);
            if (IsDeviceLostHResult(hr))
            {
                DiscardDeviceResources();
                InitializeDeviceResources(width, height);
                return;
            }

            ThrowIfFailed(hr, nameof(SwapChainResizeBuffers));
            _bufferWidth = width;
            _bufferHeight = height;
            BindSwapChainTargetBitmap();
        }
    }

    private void BindSwapChainTargetBitmap()
    {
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
                dpiX = 96.0f,
                dpiY = 96.0f,
                bitmapOptions = D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW,
                colorContext = IntPtr.Zero
            };

            ThrowIfFailed(D2DCtxCreateBitmapFromDxgiSurface(_d2dContext, dxgiSurface, props, out _targetBitmap), nameof(D2DCtxCreateBitmapFromDxgiSurface));
            D2DCtxSetTarget(_d2dContext, _targetBitmap);
            D2DCtxSetDpi(_d2dContext, 96.0f, 96.0f);
        }
        finally
        {
            SafeRelease(ref dxgiSurface);
        }
    }

    private int RenderBitmapFrame(IntPtr bgraPtr, uint imgW, uint imgH, uint stride, uint displayW, uint displayH)
    {
        IntPtr d2dBitmap = IntPtr.Zero;
        try
        {
            var bmpProps = new D2D1_BITMAP_PROPERTIES
            {
                pixelFormat = new D2D1_PIXEL_FORMAT
                {
                    format = DXGI_FORMAT_B8G8R8A8_UNORM,
                    alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED
                },
                dpiX = 96.0f,
                dpiY = 96.0f
            };

            int hr = D2DCtxCreateBitmap(
                _d2dContext,
                new D2D1_SIZE_U { width = imgW, height = imgH },
                bgraPtr,
                stride,
                bmpProps,
                out d2dBitmap);
            if (hr < 0)
            {
                return hr;
            }

            D2DCtxBeginDraw(_d2dContext);
            D2DCtxClear(_d2dContext, new D2D1_COLOR_F());
            var destRect = new D2D1_RECT_F
            {
                left = 0f,
                top = 0f,
                right = displayW,
                bottom = displayH
            };
            D2DCtxDrawBitmap(_d2dContext, d2dBitmap, destRect, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR);

            hr = D2DCtxEndDraw(_d2dContext);
            if (hr < 0)
            {
                return hr;
            }

            hr = SwapChainPresent(_swapChain, 0, 0);
            if (hr < 0 && hr != DXGI_STATUS_OCCLUDED)
            {
                return hr;
            }

            return DCompCommit(_dcompDevice);
        }
        finally
        {
            SafeRelease(ref d2dBitmap);
        }
    }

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

        SafeRelease(ref _targetBitmap);
        SafeRelease(ref _d2dContext);
        SafeRelease(ref _d2dDevice);
        SafeRelease(ref _dcompTarget);
        SafeRelease(ref _dcompVisual);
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
        SafeRelease(ref _d2dFactory);
    }
}
