using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;

namespace BabilDesktop.Shared.Interop;

/// <summary>
/// Zero-dependency COM vtable interop for D3D11, DXGI, DirectComposition, Direct2D 1.1, and DirectWrite.
/// All slot indices are verified for x64 Windows 10 19045+.
/// </summary>
public static unsafe class DirectCompositionNative
{
    public const int S_OK = 0;
    public const int DXGI_STATUS_OCCLUDED = 0x087A0001;
    public const int DXGI_ERROR_DEVICE_REMOVED = unchecked((int)0x887A0005);
    public const int DXGI_ERROR_DEVICE_RESET = unchecked((int)0x887A0007);
    public const int D2DERR_RECREATE_TARGET = unchecked((int)0x8899000C);

    public const int D3D_DRIVER_TYPE_HARDWARE = 1;
    public const int D3D_DRIVER_TYPE_WARP = 5;
    public const uint D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20;
    public const uint D3D11_SDK_VERSION = 7;

    public const uint DXGI_FORMAT_B8G8R8A8_UNORM = 87;
    public const uint DXGI_USAGE_RENDER_TARGET_OUTPUT = 0x20;
    public const int DXGI_SCALING_STRETCH = 0;
    public const int DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL = 3;
    public const int DXGI_ALPHA_MODE_PREMULTIPLIED = 1;

    public const uint D2D1_ALPHA_MODE_PREMULTIPLIED = 1;
    public const uint D2D1_BITMAP_OPTIONS_TARGET = 0x1;
    public const uint D2D1_BITMAP_OPTIONS_CANNOT_DRAW = 0x2;
    public const uint D2D1_ANTIALIAS_MODE_PER_PRIMITIVE = 0;
    public const uint D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE = 2;
    public const uint D2D1_UNIT_MODE_DIPS = 0;
    public const uint D2D1_GAMMA_2_2 = 0;
    public const uint D2D1_EXTEND_MODE_CLAMP = 0;
    public const uint D2D1_INTERPOLATION_MODE_LINEAR = 1;
    public const uint D2D1_BITMAP_INTERPOLATION_MODE_LINEAR = 1;
    public const uint D2D1_COMPOSITE_MODE_SOURCE_OVER = 0;
    public const uint D2D1_PROPERTY_TYPE_FLOAT = 5;
    public const uint D2D1_PROPERTY_TYPE_VECTOR4 = 8;
    public const uint D2D1_SHADOW_PROP_BLUR_STANDARD_DEVIATION = 0;
    public const uint D2D1_SHADOW_PROP_COLOR = 1;
    public const uint D2D1_FIGURE_BEGIN_FILLED = 0;
    public const uint D2D1_FIGURE_BEGIN_HOLLOW = 1;
    public const uint D2D1_FIGURE_END_OPEN = 0;
    public const uint D2D1_FIGURE_END_CLOSED = 1;
    public const uint D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE = 0;
    public const uint D2D1_SWEEP_DIRECTION_CLOCKWISE = 1;
    public const uint D2D1_ARC_SIZE_SMALL = 0;

    public const int DWRITE_FONT_WEIGHT_NORMAL = 400;
    public const int DWRITE_FONT_WEIGHT_BOLD = 700;
    public const int DWRITE_FONT_STYLE_NORMAL = 0;
    public const int DWRITE_FONT_STRETCH_NORMAL = 5;
    public const int DWRITE_TEXT_ALIGNMENT_LEADING = 0;
    public const int DWRITE_TEXT_ALIGNMENT_CENTER = 2;
    public const int DWRITE_WORD_WRAPPING_WRAP = 0;

    public static readonly Guid IID_IDXGIDevice = new("54ec77fa-1377-44e6-8c32-88fd5f44c84c");
    public static readonly Guid IID_IDXGIFactory2 = new("50c83a1c-e072-4c48-87b0-3630fa36a6d0");
    public static readonly Guid IID_IDXGISurface = new("cafcb56c-6ac3-4889-bf47-9e23bbd260ec");
    public static readonly Guid IID_IDCompositionDevice = new("C37EA93A-E7AA-450D-B16F-9746CB0407F3");
    public static readonly Guid IID_ID2D1Factory1 = new("bb12d362-daee-4b9a-aa1d-14ba401cfa1f");
    public static readonly Guid IID_IDWriteFactory = new("b859ee5a-d838-4b5b-a2e8-1adc7d93db48");
    public static readonly Guid CLSID_D2D1Shadow = new("c67ea361-1863-4e69-89db-695d3e9a5b6b");

    [StructLayout(LayoutKind.Sequential)]
    public struct DXGI_SAMPLE_DESC
    {
        public uint Count;
        public uint Quality;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct DXGI_SWAP_CHAIN_DESC1
    {
        public uint Width;
        public uint Height;
        public uint Format;
        public int Stereo;
        public DXGI_SAMPLE_DESC SampleDesc;
        public uint BufferUsage;
        public uint BufferCount;
        public int Scaling;
        public int SwapEffect;
        public int AlphaMode;
        public uint Flags;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_PIXEL_FORMAT
    {
        public uint format;
        public uint alphaMode;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_SIZE_U
    {
        public uint width;
        public uint height;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_BITMAP_PROPERTIES
    {
        public D2D1_PIXEL_FORMAT pixelFormat;
        public float dpiX;
        public float dpiY;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_BITMAP_PROPERTIES1
    {
        public D2D1_PIXEL_FORMAT pixelFormat;
        public float dpiX;
        public float dpiY;
        public uint bitmapOptions;
        public IntPtr colorContext;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_COLOR_F
    {
        public float r;
        public float g;
        public float b;
        public float a;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_POINT_2F
    {
        public float x;
        public float y;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_SIZE_F
    {
        public float width;
        public float height;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_RECT_F
    {
        public float left;
        public float top;
        public float right;
        public float bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_GRADIENT_STOP
    {
        public float position;
        public D2D1_COLOR_F color;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES
    {
        public D2D1_POINT_2F startPoint;
        public D2D1_POINT_2F endPoint;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_MATRIX_3X2_F
    {
        public float m11;
        public float m12;
        public float m21;
        public float m22;
        public float dx;
        public float dy;

        public static D2D1_MATRIX_3X2_F Identity => new() { m11 = 1f, m22 = 1f };
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_BRUSH_PROPERTIES
    {
        public float opacity;
        public D2D1_MATRIX_3X2_F transform;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_ARC_SEGMENT
    {
        public D2D1_POINT_2F point;
        public D2D1_SIZE_F size;
        public float rotationAngle;
        public uint sweepDirection;
        public uint arcSize;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_LAYER_PARAMETERS1
    {
        public D2D1_RECT_F contentBounds;
        public IntPtr geometricMask;
        public uint maskAntialiasMode;
        public D2D1_MATRIX_3X2_F maskTransform;
        public float opacity;
        public IntPtr opacityBrush;
        public uint layerOptions;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct D2D1_VECTOR_4F
    {
        public float x;
        public float y;
        public float z;
        public float w;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct DWRITE_TEXT_METRICS
    {
        public float left;
        public float top;
        public float width;
        public float widthIncludingTrailingWhitespace;
        public float height;
        public float layoutWidth;
        public float layoutHeight;
        public uint maxBidiReorderingDepth;
        public uint lineCount;
    }

    [DllImport("d3d11.dll")]
    public static extern int D3D11CreateDevice(
        IntPtr pAdapter,
        int DriverType,
        IntPtr Software,
        uint Flags,
        int* pFeatureLevels,
        uint FeatureLevels,
        uint SDKVersion,
        out IntPtr ppDevice,
        out int pFeatureLevel,
        out IntPtr ppImmediateContext);

    [DllImport("dcomp.dll")]
    public static extern int DCompositionCreateDevice(
        IntPtr dxgiDevice,
        in Guid iid,
        out IntPtr dcompositionDevice);

    [DllImport("d2d1.dll")]
    public static extern int D2D1CreateFactory(
        int factoryType,
        in Guid riid,
        IntPtr pFactoryOptions,
        out IntPtr ppIFactory);

    [DllImport("dwrite.dll")]
    public static extern int DWriteCreateFactory(
        int factoryType,
        in Guid iid,
        out IntPtr factory);

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static void** Vtbl(IntPtr ptr) => *(void***)ptr;

    public static void SafeRelease(ref IntPtr ptr)
    {
        IntPtr p = ptr;
        if (p != IntPtr.Zero)
        {
            ptr = IntPtr.Zero;
            ((delegate* unmanaged[Stdcall]<IntPtr, uint>)Vtbl(p)[2])(p);
        }
    }

    public static int QueryInterface(IntPtr ptr, in Guid iid, out IntPtr result)
    {
        fixed (Guid* pIid = &iid)
        fixed (IntPtr* pOut = &result)
        {
            return ((delegate* unmanaged[Stdcall]<IntPtr, Guid*, IntPtr*, int>)Vtbl(ptr)[0])(ptr, pIid, pOut);
        }
    }

    public static bool IsDeviceLostHResult(int hr) =>
        hr == DXGI_ERROR_DEVICE_REMOVED ||
        hr == DXGI_ERROR_DEVICE_RESET ||
        hr == D2DERR_RECREATE_TARGET;

    public static int DxgiDeviceGetAdapter(IntPtr dxgiDevice, out IntPtr adapter)
    {
        fixed (IntPtr* pOut = &adapter)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Vtbl(dxgiDevice)[7])(dxgiDevice, pOut);
    }

    public static int DxgiObjectGetParent(IntPtr obj, in Guid iid, out IntPtr parent)
    {
        fixed (Guid* pIid = &iid)
        fixed (IntPtr* pOut = &parent)
            return ((delegate* unmanaged[Stdcall]<IntPtr, Guid*, IntPtr*, int>)Vtbl(obj)[6])(obj, pIid, pOut);
    }

    public static int DxgiFactory2CreateSwapChainForComposition(
        IntPtr factory2,
        IntPtr device,
        in DXGI_SWAP_CHAIN_DESC1 desc,
        out IntPtr swapChain)
    {
        fixed (DXGI_SWAP_CHAIN_DESC1* pDesc = &desc)
        fixed (IntPtr* pOut = &swapChain)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, DXGI_SWAP_CHAIN_DESC1*, IntPtr, IntPtr*, int>)Vtbl(factory2)[24])(
                factory2, device, pDesc, IntPtr.Zero, pOut);
    }

    public static int SwapChainPresent(IntPtr swapChain, uint syncInterval, uint flags) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, uint, int>)Vtbl(swapChain)[8])(swapChain, syncInterval, flags);

    public static int SwapChainGetBuffer(IntPtr swapChain, uint buffer, in Guid iid, out IntPtr surface)
    {
        fixed (Guid* pIid = &iid)
        fixed (IntPtr* pOut = &surface)
            return ((delegate* unmanaged[Stdcall]<IntPtr, uint, Guid*, IntPtr*, int>)Vtbl(swapChain)[9])(swapChain, buffer, pIid, pOut);
    }

    public static int SwapChainResizeBuffers(IntPtr swapChain, uint width, uint height) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, uint, uint, uint, uint, int>)Vtbl(swapChain)[13])(
            swapChain, 0, width, height, DXGI_FORMAT_B8G8R8A8_UNORM, 0);

    public static int DCompCommit(IntPtr dcompDevice) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, int>)Vtbl(dcompDevice)[3])(dcompDevice);

    public static int DCompCreateTargetForHwnd(IntPtr dcompDevice, IntPtr hwnd, bool topmost, out IntPtr target)
    {
        fixed (IntPtr* pOut = &target)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, int, IntPtr*, int>)Vtbl(dcompDevice)[6])(
                dcompDevice, hwnd, topmost ? 1 : 0, pOut);
    }

    public static int DCompCreateVisual(IntPtr dcompDevice, out IntPtr visual)
    {
        fixed (IntPtr* pOut = &visual)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Vtbl(dcompDevice)[7])(dcompDevice, pOut);
    }

    public static int DCompTargetSetRoot(IntPtr target, IntPtr visual) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, int>)Vtbl(target)[3])(target, visual);

    public static int DCompVisualSetContent(IntPtr visual, IntPtr content) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, int>)Vtbl(visual)[15])(visual, content);

    public static int D2DFactory1CreateDevice(IntPtr d2dFactory, IntPtr dxgiDevice, out IntPtr d2dDevice)
    {
        fixed (IntPtr* pOut = &d2dDevice)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, IntPtr*, int>)Vtbl(d2dFactory)[17])(d2dFactory, dxgiDevice, pOut);
    }

    public static int D2DFactoryCreatePathGeometry(IntPtr d2dFactory, out IntPtr pathGeometry)
    {
        fixed (IntPtr* pOut = &pathGeometry)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Vtbl(d2dFactory)[10])(d2dFactory, pOut);
    }

    public static int D2DPathGeometryOpen(IntPtr pathGeometry, out IntPtr sink)
    {
        fixed (IntPtr* pOut = &sink)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Vtbl(pathGeometry)[17])(pathGeometry, pOut);
    }

    public static void D2DSinkBeginFigure(IntPtr sink, D2D1_POINT_2F start, uint figureBegin) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_POINT_2F, uint, void>)Vtbl(sink)[5])(sink, start, figureBegin);

    public static void D2DSinkEndFigure(IntPtr sink, uint figureEnd) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, void>)Vtbl(sink)[8])(sink, figureEnd);

    public static int D2DSinkClose(IntPtr sink) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, int>)Vtbl(sink)[9])(sink);

    public static void D2DSinkAddLine(IntPtr sink, D2D1_POINT_2F point) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_POINT_2F, void>)Vtbl(sink)[10])(sink, point);

    public static void D2DSinkAddArc(IntPtr sink, in D2D1_ARC_SEGMENT arc)
    {
        fixed (D2D1_ARC_SEGMENT* pArc = &arc)
            ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_ARC_SEGMENT*, void>)Vtbl(sink)[14])(sink, pArc);
    }

    public static int D2DDeviceCreateDeviceContext(IntPtr d2dDevice, out IntPtr d2dCtx)
    {
        fixed (IntPtr* pOut = &d2dCtx)
            return ((delegate* unmanaged[Stdcall]<IntPtr, uint, IntPtr*, int>)Vtbl(d2dDevice)[4])(d2dDevice, 0, pOut);
    }

    public static int D2DCtxCreateBitmap(
        IntPtr d2dCtx,
        D2D1_SIZE_U size,
        IntPtr srcData,
        uint pitch,
        in D2D1_BITMAP_PROPERTIES props,
        out IntPtr bitmap)
    {
        fixed (D2D1_BITMAP_PROPERTIES* pProps = &props)
        fixed (IntPtr* pOut = &bitmap)
            return ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_SIZE_U, IntPtr, uint, D2D1_BITMAP_PROPERTIES*, IntPtr*, int>)Vtbl(d2dCtx)[4])(
                d2dCtx, size, srcData, pitch, pProps, pOut);
    }

    public static int D2DCtxCreateSolidColorBrush(IntPtr d2dCtx, in D2D1_COLOR_F color, out IntPtr brush)
    {
        var props = new D2D1_BRUSH_PROPERTIES { opacity = 1f, transform = D2D1_MATRIX_3X2_F.Identity };
        fixed (D2D1_COLOR_F* pColor = &color)
        fixed (IntPtr* pOut = &brush)
            return ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_COLOR_F*, D2D1_BRUSH_PROPERTIES*, IntPtr*, int>)Vtbl(d2dCtx)[8])(
                d2dCtx, pColor, &props, pOut);
    }

    public static int D2DCtxCreateGradientStopCollection(
        IntPtr d2dCtx,
        ReadOnlySpan<D2D1_GRADIENT_STOP> stops,
        out IntPtr stopCollection)
    {
        fixed (D2D1_GRADIENT_STOP* pStops = stops)
        fixed (IntPtr* pOut = &stopCollection)
            return ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_GRADIENT_STOP*, uint, uint, uint, IntPtr*, int>)Vtbl(d2dCtx)[9])(
                d2dCtx, pStops, (uint)stops.Length, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP, pOut);
    }

    public static int D2DCtxCreateLinearGradientBrush(
        IntPtr d2dCtx,
        D2D1_POINT_2F start,
        D2D1_POINT_2F end,
        IntPtr stopCollection,
        out IntPtr brush)
    {
        var lgProps = new D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES { startPoint = start, endPoint = end };
        var bProps = new D2D1_BRUSH_PROPERTIES { opacity = 1f, transform = D2D1_MATRIX_3X2_F.Identity };
        fixed (IntPtr* pOut = &brush)
            return ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES*, D2D1_BRUSH_PROPERTIES*, IntPtr, IntPtr*, int>)Vtbl(d2dCtx)[10])(
                d2dCtx, &lgProps, &bProps, stopCollection, pOut);
    }

    public static void D2DCtxDrawLine(IntPtr d2dCtx, D2D1_POINT_2F p0, D2D1_POINT_2F p1, IntPtr brush, float strokeWidth) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_POINT_2F, D2D1_POINT_2F, IntPtr, float, IntPtr, void>)Vtbl(d2dCtx)[15])(
            d2dCtx, p0, p1, brush, strokeWidth, IntPtr.Zero);

    public static void D2DCtxDrawGeometry(IntPtr d2dCtx, IntPtr geometry, IntPtr brush, float strokeWidth) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, IntPtr, float, IntPtr, void>)Vtbl(d2dCtx)[22])(
            d2dCtx, geometry, brush, strokeWidth, IntPtr.Zero);

    public static void D2DCtxFillGeometry(IntPtr d2dCtx, IntPtr geometry, IntPtr brush) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, IntPtr, IntPtr, void>)Vtbl(d2dCtx)[23])(
            d2dCtx, geometry, brush, IntPtr.Zero);

    public static void D2DCtxDrawBitmap(
        IntPtr d2dCtx,
        IntPtr bitmap,
        in D2D1_RECT_F destRect,
        float opacity = 1.0f,
        uint interpolationMode = D2D1_BITMAP_INTERPOLATION_MODE_LINEAR)
    {
        fixed (D2D1_RECT_F* pDest = &destRect)
            ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, D2D1_RECT_F*, float, uint, D2D1_RECT_F*, void>)Vtbl(d2dCtx)[26])(
                d2dCtx, bitmap, pDest, opacity, interpolationMode, null);
    }

    public static void D2DCtxDrawTextLayout(IntPtr d2dCtx, D2D1_POINT_2F origin, IntPtr textLayout, IntPtr brush) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_POINT_2F, IntPtr, IntPtr, uint, void>)Vtbl(d2dCtx)[28])(
            d2dCtx, origin, textLayout, brush, 0);

    public static void D2DCtxSetAntialiasMode(IntPtr d2dCtx, uint mode) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, void>)Vtbl(d2dCtx)[32])(d2dCtx, mode);

    public static void D2DCtxSetTextAntialiasMode(IntPtr d2dCtx, uint mode) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, void>)Vtbl(d2dCtx)[34])(d2dCtx, mode);

    public static void D2DCtxPopLayer(IntPtr d2dCtx) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, void>)Vtbl(d2dCtx)[41])(d2dCtx);

    public static void D2DCtxPushAxisAlignedClip(IntPtr d2dCtx, in D2D1_RECT_F clipRect)
    {
        fixed (D2D1_RECT_F* pClip = &clipRect)
            ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_RECT_F*, uint, void>)Vtbl(d2dCtx)[45])(
                d2dCtx, pClip, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE);
    }

    public static void D2DCtxPopAxisAlignedClip(IntPtr d2dCtx) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, void>)Vtbl(d2dCtx)[46])(d2dCtx);

    public static void D2DCtxClear(IntPtr d2dCtx, in D2D1_COLOR_F color)
    {
        fixed (D2D1_COLOR_F* pColor = &color)
            ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_COLOR_F*, void>)Vtbl(d2dCtx)[47])(d2dCtx, pColor);
    }

    public static void D2DCtxBeginDraw(IntPtr d2dCtx) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, void>)Vtbl(d2dCtx)[48])(d2dCtx);

    public static int D2DCtxEndDraw(IntPtr d2dCtx)
    {
        ulong t1, t2;
        return ((delegate* unmanaged[Stdcall]<IntPtr, ulong*, ulong*, int>)Vtbl(d2dCtx)[49])(d2dCtx, &t1, &t2);
    }

    public static void D2DCtxSetDpi(IntPtr d2dCtx, float dpiX, float dpiY) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, float, float, void>)Vtbl(d2dCtx)[51])(d2dCtx, dpiX, dpiY);

    public static int D2DCtxCreateBitmapFromDxgiSurface(
        IntPtr d2dCtx,
        IntPtr dxgiSurface,
        in D2D1_BITMAP_PROPERTIES1 props,
        out IntPtr bitmap)
    {
        fixed (D2D1_BITMAP_PROPERTIES1* pProps = &props)
        fixed (IntPtr* pOut = &bitmap)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, D2D1_BITMAP_PROPERTIES1*, IntPtr*, int>)Vtbl(d2dCtx)[62])(
                d2dCtx, dxgiSurface, pProps, pOut);
    }

    public static int D2DCtxCreateEffect(IntPtr d2dCtx, in Guid clsid, out IntPtr effect)
    {
        fixed (Guid* pClsid = &clsid)
        fixed (IntPtr* pOut = &effect)
            return ((delegate* unmanaged[Stdcall]<IntPtr, Guid*, IntPtr*, int>)Vtbl(d2dCtx)[63])(d2dCtx, pClsid, pOut);
    }

    public static int D2DCtxCreateCommandList(IntPtr d2dCtx, out IntPtr commandList)
    {
        fixed (IntPtr* pOut = &commandList)
            return ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Vtbl(d2dCtx)[67])(d2dCtx, pOut);
    }

    public static void D2DCtxSetTarget(IntPtr d2dCtx, IntPtr target) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, void>)Vtbl(d2dCtx)[74])(d2dCtx, target);

    public static void D2DCtxSetUnitMode(IntPtr d2dCtx, uint unitMode) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, void>)Vtbl(d2dCtx)[80])(d2dCtx, unitMode);

    public static void D2DCtxDrawImage(IntPtr d2dCtx, IntPtr image) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, IntPtr, IntPtr, uint, uint, void>)Vtbl(d2dCtx)[83])(
            d2dCtx, image, IntPtr.Zero, IntPtr.Zero, D2D1_INTERPOLATION_MODE_LINEAR, D2D1_COMPOSITE_MODE_SOURCE_OVER);

    public static void D2DCtxPushLayer(IntPtr d2dCtx, float opacity)
    {
        var lp = new D2D1_LAYER_PARAMETERS1
        {
            contentBounds = new D2D1_RECT_F { left = -1e6f, top = -1e6f, right = 1e6f, bottom = 1e6f },
            geometricMask = IntPtr.Zero,
            maskAntialiasMode = D2D1_ANTIALIAS_MODE_PER_PRIMITIVE,
            maskTransform = D2D1_MATRIX_3X2_F.Identity,
            opacity = opacity,
            opacityBrush = IntPtr.Zero,
            layerOptions = 0
        };
        ((delegate* unmanaged[Stdcall]<IntPtr, D2D1_LAYER_PARAMETERS1*, IntPtr, void>)Vtbl(d2dCtx)[86])(
            d2dCtx, &lp, IntPtr.Zero);
    }

    public static int D2DCommandListClose(IntPtr cmdList) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, int>)Vtbl(cmdList)[5])(cmdList);

    public static int D2DEffectSetFloat(IntPtr effect, uint propIndex, float value) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, uint, byte*, uint, int>)Vtbl(effect)[9])(
            effect, propIndex, D2D1_PROPERTY_TYPE_FLOAT, (byte*)&value, sizeof(float));

    public static int D2DEffectSetVector4(IntPtr effect, uint propIndex, in D2D1_VECTOR_4F value)
    {
        fixed (D2D1_VECTOR_4F* pVal = &value)
            return ((delegate* unmanaged[Stdcall]<IntPtr, uint, uint, byte*, uint, int>)Vtbl(effect)[9])(
                effect, propIndex, D2D1_PROPERTY_TYPE_VECTOR4, (byte*)pVal, (uint)sizeof(D2D1_VECTOR_4F));
    }

    public static void D2DEffectSetInput(IntPtr effect, uint index, IntPtr input, bool invalidate = true) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, uint, IntPtr, int, void>)Vtbl(effect)[14])(
            effect, index, input, invalidate ? 1 : 0);

    public static void D2DEffectGetOutput(IntPtr effect, out IntPtr outputImage)
    {
        fixed (IntPtr* pOut = &outputImage)
            ((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, void>)Vtbl(effect)[18])(effect, pOut);
    }

    public static int DWriteCreateTextFormat(
        IntPtr dwFactory,
        string fontFamily,
        int weight,
        float fontSize,
        string localeName,
        out IntPtr textFormat)
    {
        fixed (char* pFam = fontFamily)
        fixed (char* pLoc = localeName)
        fixed (IntPtr* pOut = &textFormat)
            return ((delegate* unmanaged[Stdcall]<IntPtr, char*, IntPtr, int, int, int, float, char*, IntPtr*, int>)Vtbl(dwFactory)[15])(
                dwFactory, pFam, IntPtr.Zero, weight, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, fontSize, pLoc, pOut);
    }

    public static int DWriteTextFormatSetTextAlignment(IntPtr textFormat, int alignment) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, int, int>)Vtbl(textFormat)[3])(textFormat, alignment);

    public static int DWriteTextFormatSetWordWrapping(IntPtr textFormat, int wrapping) =>
        ((delegate* unmanaged[Stdcall]<IntPtr, int, int>)Vtbl(textFormat)[5])(textFormat, wrapping);

    public static int DWriteCreateTextLayout(
        IntPtr dwFactory,
        string text,
        IntPtr textFormat,
        float maxWidth,
        float maxHeight,
        out IntPtr textLayout)
    {
        fixed (char* pText = text)
        fixed (IntPtr* pOut = &textLayout)
            return ((delegate* unmanaged[Stdcall]<IntPtr, char*, uint, IntPtr, float, float, IntPtr*, int>)Vtbl(dwFactory)[18])(
                dwFactory, pText, (uint)text.Length, textFormat, maxWidth, maxHeight, pOut);
    }

    public static int DWriteTextLayoutGetMetrics(IntPtr textLayout, out DWRITE_TEXT_METRICS metrics)
    {
        fixed (DWRITE_TEXT_METRICS* pMetrics = &metrics)
            return ((delegate* unmanaged[Stdcall]<IntPtr, DWRITE_TEXT_METRICS*, int>)Vtbl(textLayout)[60])(textLayout, pMetrics);
    }
}
