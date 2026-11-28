using System.Text;
using System.Windows;
using BabilBoxOverlay.Models;
using BabilBoxOverlay.Services;
using BabilBoxOverlay.Windows;

namespace BabilBoxOverlay;

public static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        Console.InputEncoding = new UTF8Encoding(false);
        Console.OutputEncoding = new UTF8Encoding(false);

        if (TryParseRenderPreviewsArgs(args, out string? outputDir, out string? themePreset))
        {
            return RunPreviewRenderer(outputDir!, themePreset);
        }

        return RunIpcOverlay();
    }

    private static bool TryParseRenderPreviewsArgs(string[] args, out string? outputDir, out string? themePreset)
    {
        outputDir = null;
        themePreset = "oled_dark";

        for (int i = 0; i < args.Length; i++)
        {
            if (string.Equals(args[i], "--render-previews", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
            {
                outputDir = args[i + 1];
            }
            else if (string.Equals(args[i], "--theme", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
            {
                themePreset = args[i + 1];
            }
        }

        return !string.IsNullOrWhiteSpace(outputDir);
    }

    private static int RunPreviewRenderer(string outputDir, string? themePreset)
    {
        try
        {
            var app = new App { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            app.InitializeComponent();
            app.InitializeDefaultResources(ThemePalette.CreatePreset(themePreset));

            PreviewRenderer.RenderAllModes(outputDir, themePreset);
            app.Shutdown(0);
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[PreviewRenderer] Failed: {ex}");
            return 1;
        }
    }

    private static int RunIpcOverlay()
    {
        var app = new App { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        app.InitializeComponent();
        app.InitializeDefaultResources();

        var state = new OverlayState();
        ControlBarWindow? barWindow = null;
        IpcBridge? bridge = null;

        void RequestAppShutdown()
        {
            if (app.Dispatcher.HasShutdownStarted || app.Dispatcher.HasShutdownFinished)
            {
                return;
            }

            app.Dispatcher.BeginInvoke(() =>
            {
                try
                {
                    barWindow?.CloseAllOwnedWindows();
                }
                catch
                {
                    // Ignore window close races on shutdown.
                }

                app.Shutdown(0);
            });

            // Watchdog guarantees process exit < 500ms if Dispatcher teardown stalls.
            ThreadPool.QueueUserWorkItem(_ =>
            {
                Thread.Sleep(350);
                Environment.Exit(0);
            });
        }

        bridge = new IpcBridge(state, onShutdownRequested: RequestAppShutdown);
        barWindow = new ControlBarWindow(state, onError: (code, msg) => bridge.SendError(code, msg));

        var readyInfo = barWindow.InitializeAllWindows();
        barWindow.ShowInitial();

        bridge.SendReady(
            readyInfo.Hwnds,
            readyInfo.BarHwnd,
            readyInfo.SurfaceHwnd,
            readyInfo.WdaVerified,
            readyInfo.WdaValues);

        bridge.Start();
        int exitCode = app.Run();
        bridge.Dispose();
        return exitCode;
    }
}
