using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Mvvm;
using BabilDesktop.Shared.Theme;
using BabilUI.Overlays;
using BabilUI.Services;
using BabilUI.Windows;

namespace BabilUI;

public static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (TryGetArgValue(args, "--export-logo", out string? logoOutputPath))
        {
            return RunPreviewRendererSafe(() => ExportDefaultLogoIco(logoOutputPath!), "ExportLogoIco");
        }

        if (TryGetArgValue(args, "--render-logo-previews", out string? logoPreviewDir))
        {
            return RunPreviewRendererSafe(() => RenderLogoThemeStrip(logoPreviewDir!), "LogoPreviewRenderer");
        }

        if (TryGetArgValue(args, "--render-phase5-previews", out string? phase5PreviewDir))
        {
            return RunPreviewRendererSafe(() => ShellPreviewRenderer.RenderPhase5Previews(phase5PreviewDir!), "Phase5PreviewRenderer");
        }

        if (TryGetArgValue(args, "--render-phase4-previews", out string? phase4PreviewDir))
        {
            return RunPhase4PreviewRenderer(phase4PreviewDir!);
        }

        if (TryGetArgValue(args, "--render-overlay-previews", out string? overlayPreviewDir))
        {
            return RunOverlayPreviewRenderer(overlayPreviewDir!);
        }

        if (TryGetArgValue(args, "--render-previews", out string? previewDir))
        {
            TryGetArgValue(args, "--theme", out string? themePreset);
            return RunPreviewRenderer(previewDir!, themePreset);
        }

        bool noBackend = args.Any(a => string.Equals(a, "--no-backend", StringComparison.OrdinalIgnoreCase));
        bool debugMode = args.Any(a => string.Equals(a, "--debug", StringComparison.OrdinalIgnoreCase))
            || string.Equals(Environment.GetEnvironmentVariable("BABIL_DEBUG"), "1", StringComparison.Ordinal);
        bool smokeTest = args.Any(a => string.Equals(a, "--smoke-test", StringComparison.OrdinalIgnoreCase));
        return RunDesktopApp(noBackend, debugMode, smokeTest);
    }

    private static bool TryGetArgValue(string[] args, string flag, out string? value)
    {
        value = null;
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase) && !string.IsNullOrWhiteSpace(args[i + 1]))
            {
                value = args[i + 1];
                return true;
            }
        }

        return false;
    }

    private static int RunPreviewRenderer(string outputDir, string? themePreset)
    {
        try
        {
            var app = new App { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            app.InitializeComponent();
            app.InitializeDefaultResources();

            ShellPreviewRenderer.RenderAll(outputDir, themePreset);
            app.Shutdown(0);
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[ShellPreviewRenderer] Failed: {ex}");
            return 1;
        }
    }

    private static int RunPreviewRendererSafe(Action renderAction, string tag)
    {
        try
        {
            var app = new App { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            app.InitializeComponent();
            app.InitializeDefaultResources();

            renderAction();
            app.Shutdown(0);
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[{tag}] Failed: {ex}");
            return 1;
        }
    }

    private static int RunPhase4PreviewRenderer(string outputDir) =>
        RunPreviewRendererSafe(() => ShellPreviewRenderer.RenderPhase4Previews(outputDir), "Phase4PreviewRenderer");

    private static int RunOverlayPreviewRenderer(string outputDir)
    {
        try
        {
            var app = new App { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            app.InitializeComponent();
            app.InitializeDefaultResources();

            OverlayPreviewRenderer.RenderAll(outputDir);
            app.Shutdown(0);
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[OverlayPreviewRenderer] Failed: {ex}");
            return 1;
        }
    }

    private static int RunDesktopApp(bool noBackend, bool debugMode, bool smokeTest)
    {
        ThemeIconGenerator.ApplyAppUserModelId();
        Mutex? instanceMutex = null;
        if (!smokeTest)
        {
            instanceMutex = new Mutex(true, @"Local\BabilUI_SingleInstance_V5Lite", out bool isNewInstance);
            if (!isNewInstance)
            {
                instanceMutex.Dispose();
                Win32ShellHelper.TryActivateExistingWindow("Tower of Babel v5 Lite");
                return 0;
            }
        }

        using (instanceMutex)
        {
            var app = new App { ShutdownMode = ShutdownMode.OnMainWindowClose };
            RegisterGlobalExceptionHandlers(app, smokeTest);
            app.InitializeComponent();
            app.InitializeDefaultResources(preloadFromDisk: true);
            PortableFontLoader.LoadFromDisk();

            BackendProcessHost? host = noBackend ? null : new BackendProcessHost();
            if (debugMode && host is not null)
            {
                host.StderrLineReceived += line => Console.Error.WriteLine($"[backend] {line}");
            }

            var store = new AppStateStore(host);

            if (noBackend)
            {
                var main = new MainWindow(store, null);
                var overlays = new OverlayManager(app.Dispatcher, store, null, (_, msg) => WriteCrashLog(new InvalidOperationException(msg)));
                overlays.InitializeWindows();
                main.AttachOverlayManager(overlays);
                app.MainWindow = main;
                main.Show();
                overlays.SetMainWindowHwnd(new System.Windows.Interop.WindowInteropHelper(main).Handle);
                int rc = app.Run();
                overlays.Dispose();
                store.Dispose();
                return rc;
            }

            var splash = new SplashWindow(store);
            splash.Show();

            _ = StartBackendAndShowMainAsync(app, splash, store, host!, smokeTest);
            int exitCode = app.Run();

            if (host is { IsRunning: true })
            {
                try
                {
                    host.ShutdownAsync(timeoutMs: 3000).GetAwaiter().GetResult();
                }
                catch
                {
                    // JobObject disposal below terminates residual processes.
                }
            }

            store.Dispose();
            host?.Dispose();
            return exitCode;
        }
    }

    private static async Task StartBackendAndShowMainAsync(
        App app,
        SplashWindow splash,
        AppStateStore store,
        BackendProcessHost host,
        bool smokeTest)
    {
        try
        {
            string[]? extraArgs = smokeTest ? ["--no-workers", "--no-prewarm", "--no-qt"] : null;
            JsonElement readySnapshot = await host.StartAsync(extraArgs: extraArgs).ConfigureAwait(false);

            if (app.Dispatcher.HasShutdownStarted)
            {
                await host.ShutdownAsync(timeoutMs: 3000).ConfigureAwait(false);
                return;
            }

            OverlayManager? overlays = null;
            MainWindow? main = null;
            await app.Dispatcher.InvokeAsync(() =>
            {
                if (!store.IsBackendReady)
                {
                    store.ApplyReadySnapshot(readySnapshot);
                }

                overlays = new OverlayManager(
                    app.Dispatcher,
                    store,
                    host,
                    (code, msg) => WriteCrashLog(new InvalidOperationException($"[{code}] {msg}")));
                overlays.InitializeWindows();

                main = new MainWindow(store, host);
                main.AttachOverlayManager(overlays);
                app.MainWindow = main;
                main.Show();
                overlays.SetMainWindowHwnd(new System.Windows.Interop.WindowInteropHelper(main).Handle);
                splash.Close();
            });

            if (overlays is not null)
            {
                await overlays.RegisterHwndsWithBackendAsync().ConfigureAwait(false);
            }

            if (smokeTest)
            {
                if (!store.IsBackendReady)
                {
                    throw new InvalidOperationException("Smoke test failed: backend.ready did not hydrate AppStateStore.");
                }

                if (overlays is null || !overlays.AllWdaVerified || overlays.MainWindowHwnd == 0 || overlays.InpaintHwnd == 0)
                {
                    throw new InvalidOperationException("Smoke test failed: overlay HWNDs or WDA affinity failed verification.");
                }

                JsonElement pong = await host.SendRequestAsync("ping", timeoutMs: 5000).ConfigureAwait(false);
                if (!pong.TryGetProperty("pong", out JsonElement pongProp) || !pongProp.GetBoolean())
                {
                    throw new InvalidOperationException("Smoke test failed: ping returned invalid payload.");
                }

                await app.Dispatcher.InvokeAsync(() => main?.Close());
            }
        }
        catch (Exception ex)
        {
            WriteCrashLog(ex);
            if (smokeTest)
            {
                Console.Error.WriteLine($"[BabilUI SmokeTest] Failed: {ex}");
            }

            await app.Dispatcher.InvokeAsync(() =>
            {
                if (!smokeTest)
                {
                    MessageBox.Show(
                        $"Backend initialization failed:\n{ex.Message}",
                        "Tower of Babel v5 Lite",
                        MessageBoxButton.OK,
                        MessageBoxImage.Error);
                }

                splash.Close();
                app.Shutdown(1);
            });
        }
    }

    private static void RegisterGlobalExceptionHandlers(App app, bool smokeTest)
    {
        app.DispatcherUnhandledException += (_, args) =>
        {
            WriteCrashLog(args.Exception, "UI DISPATCHER ERROR");
            if (!smokeTest)
            {
                args.Handled = true;
            }
        };

        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
        {
            if (args.ExceptionObject is Exception ex)
            {
                WriteCrashLog(ex, "APPDOMAIN UNHANDLED ERROR");
            }
        };

        TaskScheduler.UnobservedTaskException += (_, args) =>
        {
            WriteCrashLog(args.Exception, "UNOBSERVED TASK ERROR");
            args.SetObserved();
        };

        AsyncRelayCommand.UnhandledException += (_, ex) =>
        {
            WriteCrashLog(ex, "ASYNC COMMAND ERROR");
        };
    }

    private static void WriteCrashLog(Exception ex, string context = "BABILUI ERROR")
    {
        try
        {
            string logPath = StartupConfigPreloader.ResolveCrashLogPath();
            string? dir = Path.GetDirectoryName(logPath);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            File.AppendAllText(logPath, $"\n[{DateTime.Now:yyyy-MM-dd HH:mm:ss}] {context}:\n{ex}\n");
        }
        catch
        {
            // Ignore crash logging failures.
        }
    }

    private static void ExportDefaultLogoIco(string outputPath)
    {
        string fullPath = Path.GetFullPath(outputPath);
        string? dir = Path.GetDirectoryName(fullPath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        ThemePalette palette = ThemePresets.GetDefaultForBranch("dark");
        byte[] icoBytes = ThemeIconGenerator.CreateMultiSizeIcoBytes(palette);
        File.WriteAllBytes(fullPath, icoBytes);
    }

    private static void RenderLogoThemeStrip(string outputDir)
    {
        Directory.CreateDirectory(outputDir);
        (string Branch, string Preset, string Label)[] samples =
        [
            ("dark", "default_dark", "Default Dark"),
            ("dark", "rose_dark", "Rose Dark"),
            ("dark", "emerald_dark", "Emerald Dark"),
            ("dark", "amber_dark", "Amber Dark"),
            ("light", "purple_light", "Purple Light"),
            ("light", "default_light", "Default Light"),
        ];

        const int cellSize = 152;
        int totalW = cellSize * samples.Length;
        const int totalH = 180;

        DrawingVisual visual = new();
        using (DrawingContext dc = visual.RenderOpen())
        {
            dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(18, 20, 28)), null, new Rect(0, 0, totalW, totalH));
            for (int i = 0; i < samples.Length; i++)
            {
                (string branch, string preset, string label) = samples[i];
                ThemePalette pal = ThemePresets.Resolve(branch, preset);
                BitmapSource bmp = ThemeIconGenerator.CreateLogoImageSource(pal, 128);
                int x = (i * cellSize) + ((cellSize - 128) / 2);
                dc.DrawImage(bmp, new Rect(x, 12, 128, 128));

                var formatted = new FormattedText(
                    label,
                    System.Globalization.CultureInfo.InvariantCulture,
                    FlowDirection.LeftToRight,
                    new Typeface("Segoe UI"),
                    13,
                    Brushes.Gainsboro,
                    96);
                double tx = (i * cellSize) + ((cellSize - formatted.Width) / 2.0);
                dc.DrawText(formatted, new Point(tx, 148));
            }
        }

        var rtb = new RenderTargetBitmap(totalW, totalH, 96, 96, PixelFormats.Pbgra32);
        rtb.Render(visual);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(rtb));
        using var fs = File.Create(Path.Combine(outputDir, "logo_themes_strip.png"));
        encoder.Save(fs);
    }
}
