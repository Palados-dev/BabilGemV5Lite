using System.IO;
using System.Text;
using System.Text.Json;
using BabilBoxOverlay.Models;

namespace BabilBoxOverlay.Services;

/// <summary>
/// Bidirectional UTF-8 NDJSON bridge over stdin/stdout with echo-loop suppression
/// and deterministic shutdown on "shutdown" command or stdin EOF.
/// </summary>
public sealed class IpcBridge : IDisposable
{
    private readonly OverlayState _state;
    private readonly TextReader _input;
    private readonly TextWriter _output;
    private readonly Action _onShutdownRequested;
    private readonly object _writeLock = new();

    private Thread? _readerThread;
    private int _started;
    private int _shutdownInvoked;
    private int _disposed;

    public IpcBridge(
        OverlayState state,
        TextReader? input = null,
        TextWriter? output = null,
        Action? onShutdownRequested = null)
    {
        _state = state ?? throw new ArgumentNullException(nameof(state));
        _input = input ?? new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
        _output = output ?? new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false))
        {
            AutoFlush = false,
            NewLine = "\n"
        };
        _onShutdownRequested = onShutdownRequested ?? (() => { });

        _state.StateChanged += OnStateChanged;
        _state.GeometryChanged += OnGeometryChanged;
        _state.BacklogSelected += OnBacklogSelected;
    }

    public void Start()
    {
        if (Interlocked.Exchange(ref _started, 1) != 0)
        {
            return;
        }

        _readerThread = new Thread(ReadLoop)
        {
            Name = "BabilBoxOverlay.IpcReader",
            IsBackground = true
        };
        _readerThread.Start();
    }

    public void SendReady(long[] hwnds, long barHwnd, long surfaceHwnd, bool wdaVerified, uint[] wdaValues)
    {
        SendEvent(new ReadyEvent(hwnds, barHwnd, surfaceHwnd, wdaVerified, wdaValues));
    }

    public void SendError(string code, string message)
    {
        SendEvent(new ErrorEvent(code, message));
    }

    public void SendEvent<T>(T payload)
    {
        if (Volatile.Read(ref _disposed) != 0)
        {
            return;
        }

        string line = JsonSerializer.Serialize(payload, IpcJson.Options);
        lock (_writeLock)
        {
            try
            {
                _output.Write(line);
                _output.Write('\n');
                _output.Flush();
            }
            catch (IOException)
            {
                // Ignore broken pipe during parent teardown.
            }
            catch (ObjectDisposedException)
            {
                // Ignore disposed writer during shutdown.
            }
        }
    }

    /// <summary>
    /// Processes a single NDJSON command line. Exposed for deterministic unit testing.
    /// </summary>
    public bool ProcessLine(string rawLine)
    {
        string line = rawLine.Trim().TrimStart('\uFEFF');
        if (string.IsNullOrEmpty(line))
        {
            return true;
        }

        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(line);
        }
        catch (JsonException ex)
        {
            SendError("INVALID_JSON", ex.Message);
            return true;
        }

        using (doc)
        {
            if (doc.RootElement.ValueKind != JsonValueKind.Object ||
                !doc.RootElement.TryGetProperty("type", out JsonElement typeProp) ||
                typeProp.ValueKind != JsonValueKind.String)
            {
                SendError("INVALID_COMMAND", "Missing string 'type' field.");
                return true;
            }

            string cmdType = typeProp.GetString()!.Trim().ToLowerInvariant();
            switch (cmdType)
            {
                case "set_theme":
                case "init":
                    HandleSetTheme(doc.RootElement);
                    return true;

                case "set_config":
                    HandleSetConfig(doc.RootElement);
                    return true;

                case "show_text":
                    HandleShowText(doc.RootElement);
                    return true;

                case "push_backlog":
                    HandlePushBacklog(doc.RootElement);
                    return true;

                case "hide":
                    _state.SetVisible(false, StateChangeOrigin.RemoteIpc);
                    return true;

                case "set_lock":
                    HandleSetLock(doc.RootElement);
                    return true;

                case "set_mode":
                    HandleSetMode(doc.RootElement);
                    return true;

                case "set_bar_visibility":
                    HandleSetBarVisibility(doc.RootElement);
                    return true;

                case "shutdown":
                    RequestShutdown();
                    return false;

                default:
                    SendError("UNKNOWN_COMMAND", $"Unsupported IPC command '{cmdType}'.");
                    return true;
            }
        }
    }

    private void ReadLoop()
    {
        try
        {
            while (Volatile.Read(ref _disposed) == 0)
            {
                string? raw = _input.ReadLine();
                if (raw is null)
                {
                    RequestShutdown();
                    break;
                }

                if (!ProcessLine(raw))
                {
                    break;
                }
            }
        }
        catch (IOException)
        {
            RequestShutdown();
        }
        catch (ObjectDisposedException)
        {
            RequestShutdown();
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[IpcBridge] Reader fault: {ex}");
            RequestShutdown();
        }
    }

    private void HandleSetTheme(JsonElement root)
    {
        SetThemeCommand? cmd = DeserializeOrError<SetThemeCommand>(root);
        if (cmd is null)
        {
            return;
        }

        ThemePalette palette = ThemePalette.FromDictionary(cmd.Branch, cmd.Preset, cmd.Colors);
        _state.SetTheme(palette);
    }

    private void HandleSetConfig(JsonElement root)
    {
        SetConfigCommand? cmd = DeserializeOrError<SetConfigCommand>(root);
        if (cmd is null)
        {
            return;
        }

        if (!_state.ApplyRemoteConfig(cmd, out string? errorMessage))
        {
            SendError("INVALID_ARGUMENT", errorMessage ?? "Invalid set_config argument.");
        }
    }

    private void HandleShowText(JsonElement root)
    {
        ShowTextCommand? cmd = DeserializeOrError<ShowTextCommand>(root);
        if (cmd is null)
        {
            return;
        }

        _state.ShowText(cmd.Text, cmd.SourceText, cmd.Id, cmd.EffectiveTimestamp);
    }

    private void HandlePushBacklog(JsonElement root)
    {
        PushBacklogCommand? cmd = DeserializeOrError<PushBacklogCommand>(root);
        if (cmd is null)
        {
            return;
        }

        IEnumerable<BacklogEntry> entries = (cmd.Entries ?? Enumerable.Empty<BacklogItemDto>())
            .Where(item => !string.IsNullOrWhiteSpace(item.Text))
            .Select(item => new BacklogEntry(
                item.Id,
                item.EffectiveTimestamp,
                item.Text!,
                item.SourceText ?? string.Empty));

        _state.ReplaceBacklog(entries);
    }

    private void HandleSetLock(JsonElement root)
    {
        SetLockCommand? cmd = DeserializeOrError<SetLockCommand>(root);
        if (cmd is null)
        {
            return;
        }

        _state.SetLocked(cmd.Locked, StateChangeOrigin.RemoteIpc);
    }

    private void HandleSetMode(JsonElement root)
    {
        SetModeCommand? cmd = DeserializeOrError<SetModeCommand>(root);
        if (cmd is null)
        {
            return;
        }

        if (!OverlayModeExtensions.TryParseWire(cmd.Mode, out OverlayMode mode))
        {
            SendError("INVALID_ARGUMENT", $"Invalid overlay mode '{cmd.Mode}'.");
            return;
        }

        _state.SetMode(mode, StateChangeOrigin.RemoteIpc);
    }

    private void HandleSetBarVisibility(JsonElement root)
    {
        SetBarVisibilityCommand? cmd = DeserializeOrError<SetBarVisibilityCommand>(root);
        if (cmd is null)
        {
            return;
        }

        if (!BarVisibilityModeExtensions.TryParseWire(cmd.BarVisibility, out BarVisibilityMode visibility))
        {
            SendError("INVALID_ARGUMENT", $"Invalid bar visibility mode '{cmd.BarVisibility}'.");
            return;
        }

        _state.SetBarVisibility(visibility, StateChangeOrigin.RemoteIpc);
    }

    private T? DeserializeOrError<T>(JsonElement root) where T : class
    {
        try
        {
            T? value = root.Deserialize<T>(IpcJson.Options);
            if (value is null)
            {
                SendError("INVALID_ARGUMENT", $"Failed to parse {typeof(T).Name}.");
            }

            return value;
        }
        catch (JsonException ex)
        {
            SendError("INVALID_ARGUMENT", ex.Message);
            return null;
        }
    }

    private void OnStateChanged(OverlayStateSnapshot snap, StateChangeOrigin origin)
    {
        if (origin != StateChangeOrigin.UserInteraction)
        {
            return;
        }

        SendEvent(new StateChangedEvent(
            snap.Mode.ToWireString(),
            snap.Locked,
            Math.Round(snap.BgOpacity, 3),
            Math.Round(snap.TextOpacity, 3),
            snap.FontFamily,
            snap.FontSize,
            snap.FontBold,
            snap.Visible,
            snap.FontStroke,
            snap.BarVisibility.ToWireString(),
            snap.TextAlign.ToWireString(),
            snap.TextColorOverride,
            snap.StrokeColorOverride,
            snap.DynamicExpand));
    }

    private void OnGeometryChanged(OverlayGeometry geom, StateChangeOrigin origin)
    {
        if (origin != StateChangeOrigin.UserInteraction)
        {
            return;
        }

        PixelRect rect = geom.ToPixelRect();
        SendEvent(new GeometryChangedEvent(rect.X, rect.Y, rect.Width, rect.Height));
    }

    private void OnBacklogSelected(BacklogEntry entry)
    {
        SendEvent(new BacklogSelectedEvent(entry.Id, entry.Text));
    }

    private void RequestShutdown()
    {
        if (Interlocked.Exchange(ref _shutdownInvoked, 1) != 0)
        {
            return;
        }

        _onShutdownRequested();
    }

    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0)
        {
            return;
        }

        _state.StateChanged -= OnStateChanged;
        _state.GeometryChanged -= OnGeometryChanged;
        _state.BacklogSelected -= OnBacklogSelected;
    }
}
