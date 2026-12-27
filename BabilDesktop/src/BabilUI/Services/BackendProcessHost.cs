using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using BabilDesktop.Shared.Interop;
using BabilDesktop.Shared.Ipc;

namespace BabilUI.Services;

public sealed record BackendLaunchResolution(
    string PythonExecutable,
    string[] PrefixArguments,
    string AppDirectory,
    string BackendScriptPath);

/// <summary>
/// Spawns and supervises the headless Python backend process over UTF-8 NDJSON stdin/stdout
/// with JobObject termination safety and correlated async request/response multiplexing.
/// </summary>
public sealed class BackendProcessHost : IDisposable
{
    private readonly ConcurrentDictionary<long, TaskCompletionSource<JsonElement>> _pending = new();
    private readonly object _writeLock = new();
    private readonly SemaphoreSlim _lifecycleGate = new(1, 1);

    private Process? _process;
    private JobObjectGuard? _jobGuard;
    private Thread? _stdoutThread;
    private Thread? _stderrThread;
    private TaskCompletionSource<JsonElement>? _readyTcs;
    private long _nextRequestId;
    private int _disposed;
    private int _shutdownStarted;
    private int _exitedRaised;

    private string[]? _lastExtraArgs;
    private Dictionary<string, string>? _lastExtraEnv;
    private string? _lastAppDirOverride;
    private int _lastReadyTimeoutMs = 20000;

    public bool IsRunning => _process is { HasExited: false };

    public int? ProcessId => _process is { HasExited: false } p ? p.Id : null;

    public event Action<string, JsonElement>? EventReceived;
    public event Action<string>? StderrLineReceived;
    public event Action<int>? Exited;

    public static BackendLaunchResolution ResolveBackendPaths(string? appDirOverride = null)
    {
        string? appDir = FindBabilAppDir(appDirOverride);
        if (appDir is null)
        {
            throw new DirectoryNotFoundException("Could not locate BabilGemV5Lite directory containing core/backend_server.py.");
        }

        string scriptPath = Path.Combine(appDir, "core", "backend_server.py");
        (string pyExe, string[] prefix) = ResolvePythonInterpreter(appDir);
        return new BackendLaunchResolution(pyExe, prefix, appDir, scriptPath);
    }

    internal static string? FindBabilAppDir(string? explicitOverride = null)
    {
        var candidates = new List<string>();
        if (!string.IsNullOrWhiteSpace(explicitOverride))
        {
            candidates.Add(explicitOverride);
        }

        string? envDir = Environment.GetEnvironmentVariable("BABIL_APP_DIR");
        if (!string.IsNullOrWhiteSpace(envDir))
        {
            candidates.Add(envDir);
        }

        foreach (string seed in new[] { AppContext.BaseDirectory, Environment.CurrentDirectory })
        {
            if (string.IsNullOrWhiteSpace(seed))
            {
                continue;
            }

            DirectoryInfo? cur = new(seed);
            for (int depth = 0; depth < 8 && cur is not null; depth++)
            {
                candidates.Add(cur.FullName);
                candidates.Add(Path.Combine(cur.FullName, "BabilGemV5Lite"));
                cur = cur.Parent;
            }
        }

        foreach (string dir in candidates)
        {
            if (File.Exists(Path.Combine(dir, "core", "backend_server.py")))
            {
                return Path.GetFullPath(dir);
            }
        }

        return null;
    }

    private static (string Executable, string[] PrefixArgs) ResolvePythonInterpreter(string appDir)
    {
        string? envPy = Environment.GetEnvironmentVariable("BABIL_PYTHON_EXE");
        if (!string.IsNullOrWhiteSpace(envPy) && File.Exists(envPy))
        {
            if (string.Equals(Path.GetFileName(envPy), "pythonw.exe", StringComparison.OrdinalIgnoreCase))
            {
                string? dir = Path.GetDirectoryName(envPy);
                if (!string.IsNullOrEmpty(dir))
                {
                    string consoleExe = Path.Combine(dir, "python.exe");
                    if (File.Exists(consoleExe))
                    {
                        return (consoleExe, []);
                    }
                }
            }

            return (envPy, []);
        }

        // Only prefer embedded portable Python once run.bat has completed pip dependency installation.
        string embeddedExe = Path.Combine(appDir, "python", "python.exe");
        string depsDone = Path.Combine(appDir, "python", ".deps_done");
        if (File.Exists(embeddedExe) && File.Exists(depsDone))
        {
            return (embeddedExe, []);
        }

        string localPy310 = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Programs",
            "Python",
            "Python310",
            "python.exe");
        if (File.Exists(localPy310))
        {
            return (localPy310, []);
        }

        string pyLauncher = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "py.exe");
        if (File.Exists(pyLauncher))
        {
            return (pyLauncher, ["-3.10"]);
        }

        return ("python", []);
    }

    public async Task<JsonElement> StartAsync(
        string[]? extraArgs = null,
        IReadOnlyDictionary<string, string>? extraEnv = null,
        string? appDirOverride = null,
        int readyTimeoutMs = 20000,
        CancellationToken cancellationToken = default)
    {
        if (IsRunning && _readyTcs is { Task.IsCompletedSuccessfully: true })
        {
            return await _readyTcs.Task.ConfigureAwait(false);
        }

        _lastExtraArgs = extraArgs is not null ? [.. extraArgs] : null;
        _lastExtraEnv = extraEnv is not null ? new Dictionary<string, string>(extraEnv, StringComparer.Ordinal) : null;
        _lastAppDirOverride = appDirOverride;
        _lastReadyTimeoutMs = readyTimeoutMs;

        return await StartProcessCoreAsync(extraArgs, extraEnv, appDirOverride, readyTimeoutMs, cancellationToken)
            .ConfigureAwait(false);
    }

    /// <summary>
    /// Tears down any residual backend process resources and launches a fresh backend instance
    /// using the previously configured launch arguments and environment.
    /// </summary>
    public async Task<JsonElement> RestartAsync(
        int? readyTimeoutMs = null,
        CancellationToken cancellationToken = default)
    {
        if (Volatile.Read(ref _disposed) != 0)
        {
            throw new ObjectDisposedException(nameof(BackendProcessHost));
        }

        await _lifecycleGate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            if (Volatile.Read(ref _disposed) != 0)
            {
                throw new ObjectDisposedException(nameof(BackendProcessHost));
            }

            Process? oldProc = _process;
            if (oldProc is not null)
            {
                Volatile.Write(ref _shutdownStarted, 1);
                try
                {
                    if (!oldProc.HasExited)
                    {
                        try
                        {
                            oldProc.Kill(entireProcessTree: true);
                        }
                        catch
                        {
                            // JobObject disposal below guarantees termination.
                        }
                    }
                }
                catch
                {
                    // Ignore handle teardown races.
                }

                CleanupProcessResources();
            }

            return await StartProcessCoreAsync(
                _lastExtraArgs,
                _lastExtraEnv,
                _lastAppDirOverride,
                readyTimeoutMs ?? _lastReadyTimeoutMs,
                cancellationToken).ConfigureAwait(false);
        }
        finally
        {
            _lifecycleGate.Release();
        }
    }

    private async Task<JsonElement> StartProcessCoreAsync(
        string[]? extraArgs,
        IReadOnlyDictionary<string, string>? extraEnv,
        string? appDirOverride,
        int readyTimeoutMs,
        CancellationToken cancellationToken)
    {
        BackendLaunchResolution res = ResolveBackendPaths(appDirOverride);
        var readyTcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        _readyTcs = readyTcs;
        Volatile.Write(ref _shutdownStarted, 0);
        Volatile.Write(ref _exitedRaised, 0);

        var psi = new ProcessStartInfo
        {
            FileName = res.PythonExecutable,
            WorkingDirectory = res.AppDirectory,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
        };

        foreach (string arg in res.PrefixArguments)
        {
            psi.ArgumentList.Add(arg);
        }

        psi.ArgumentList.Add("-u");
        psi.ArgumentList.Add(res.BackendScriptPath);
        if (extraArgs is not null)
        {
            foreach (string arg in extraArgs)
            {
                psi.ArgumentList.Add(arg);
            }
        }

        psi.Environment["PYTHONUNBUFFERED"] = "1";
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["HF_HOME"] = Path.Combine(res.AppDirectory, "models", ".cache", "huggingface");
        psi.Environment["TORCH_HOME"] = Path.Combine(res.AppDirectory, "models", ".cache", "torch");

        if (extraEnv is not null)
        {
            foreach (KeyValuePair<string, string> kv in extraEnv)
            {
                psi.Environment[kv.Key] = kv.Value;
            }
        }

        _jobGuard = new JobObjectGuard();
        var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
        proc.Exited += (_, _) =>
        {
            // Ignore late exit callbacks from superseded processes after RestartAsync.
            if (!ReferenceEquals(_process, proc))
            {
                return;
            }

            int code = -1;
            try
            {
                code = proc.ExitCode;
            }
            catch
            {
                // Ignore if handle unavailable.
            }

            FailAllPending(new IOException($"Backend process exited unexpectedly with code {code}."));
            readyTcs.TrySetException(new IOException($"Backend exited before ready (code {code})."));
            RaiseExited(code);
        };

        if (!proc.Start())
        {
            throw new InvalidOperationException("Failed to start Python backend process.");
        }

        _process = proc;
        _jobGuard.TryAttach(proc);

        _stdoutThread = new Thread(() => ReadStdoutLoop(proc))
        {
            Name = "BabilBackend.StdoutReader",
            IsBackground = true
        };
        _stderrThread = new Thread(() => ReadStderrLoop(proc))
        {
            Name = "BabilBackend.StderrReader",
            IsBackground = true
        };
        _stdoutThread.Start();
        _stderrThread.Start();

        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeoutCts.CancelAfter(readyTimeoutMs);
        using CancellationTokenRegistration reg = timeoutCts.Token.Register(() =>
            readyTcs.TrySetException(new TimeoutException($"Timed out waiting for backend.ready ({readyTimeoutMs}ms).")));

        return await readyTcs.Task.ConfigureAwait(false);
    }

    public Task<JsonElement> SendRequestAsync(
        string cmd,
        object? paramsObj = null,
        int timeoutMs = 15000,
        CancellationToken cancellationToken = default)
    {
        if (!IsRunning)
        {
            throw new InvalidOperationException($"Cannot send '{cmd}': backend is not running.");
        }

        long reqId = Interlocked.Increment(ref _nextRequestId);
        var tcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        _pending[reqId] = tcs;

        var envelope = new IpcRequest(reqId, cmd, paramsObj);
        if (!WriteJsonLine(envelope))
        {
            _pending.TryRemove(reqId, out _);
            throw new IOException($"Failed writing IPC request '{cmd}'.");
        }

        var timer = new Timer(_ =>
        {
            if (_pending.TryRemove(reqId, out TaskCompletionSource<JsonElement>? removed))
            {
                removed.TrySetException(new TimeoutException($"IPC request '{cmd}' (id={reqId}) timed out after {timeoutMs}ms."));
            }
        }, null, timeoutMs, Timeout.Infinite);

        CancellationTokenRegistration ctr = cancellationToken.Register(() =>
        {
            if (_pending.TryRemove(reqId, out TaskCompletionSource<JsonElement>? removed))
            {
                removed.TrySetCanceled(cancellationToken);
            }
        });

        tcs.Task.ContinueWith(_ =>
        {
            timer.Dispose();
            ctr.Dispose();
        }, TaskScheduler.Default);

        return tcs.Task;
    }

    public bool SendCommand(string cmd, object? paramsObj = null)
    {
        if (!IsRunning)
        {
            return false;
        }

        return WriteJsonLine(new IpcFireCommand(cmd, paramsObj));
    }

    public async Task ShutdownAsync(int timeoutMs = 2000)
    {
        if (Interlocked.Exchange(ref _shutdownStarted, 1) != 0)
        {
            return;
        }

        Process? proc = _process;
        if (proc is null)
        {
            return;
        }

        try
        {
            if (!proc.HasExited)
            {
                int rpcTimeoutMs = Math.Clamp(timeoutMs, 500, 5000);
                int waitTimeoutMs = Math.Clamp(timeoutMs, 500, 1500);

                try
                {
                    await SendRequestAsync("system.shutdown", new { save = true }, timeoutMs: rpcTimeoutMs)
                        .ConfigureAwait(false);
                }
                catch
                {
                    // Fall back to closing stdin and forced teardown below.
                }

                try
                {
                    proc.StandardInput.Close();
                }
                catch
                {
                    // Ignore closed pipe.
                }

                using var cts = new CancellationTokenSource(waitTimeoutMs);
                try
                {
                    await proc.WaitForExitAsync(cts.Token).ConfigureAwait(false);
                }
                catch
                {
                    try
                    {
                        proc.Kill(entireProcessTree: true);
                    }
                    catch
                    {
                        // JobObject disposal below guarantees termination.
                    }
                }
                if (proc.HasExited)
                {
                    RaiseExited(proc.ExitCode);
                }
            }
        }
        finally
        {
            CleanupProcessResources();
        }
    }

    private void RaiseExited(int code)
    {
        if (Interlocked.Exchange(ref _exitedRaised, 1) == 0)
        {
            Exited?.Invoke(code);
        }
    }

    private bool WriteJsonLine<T>(T payload)
    {
        Process? proc = _process;
        if (proc is null || proc.HasExited)
        {
            return false;
        }

        string line = JsonSerializer.Serialize(payload, IpcJson.Options);
        lock (_writeLock)
        {
            try
            {
                proc.StandardInput.Write(line);
                proc.StandardInput.Write('\n');
                proc.StandardInput.Flush();
                return true;
            }
            catch
            {
                return false;
            }
        }
    }

    private void ReadStdoutLoop(Process proc)
    {
        try
        {
            while (!proc.StandardOutput.EndOfStream)
            {
                string? line = proc.StandardOutput.ReadLine();
                if (line is null)
                {
                    break;
                }

                string trimmed = line.Trim().TrimStart('\uFEFF');
                if (string.IsNullOrEmpty(trimmed))
                {
                    continue;
                }

                HandleInboundLine(trimmed);
            }
        }
        catch
        {
            // Process exited or stream closed during shutdown.
        }
    }

    private void ReadStderrLoop(Process proc)
    {
        try
        {
            while (!proc.StandardError.EndOfStream)
            {
                string? line = proc.StandardError.ReadLine();
                if (line is null)
                {
                    break;
                }

                StderrLineReceived?.Invoke(line);
            }
        }
        catch
        {
            // Process exited or stream closed during shutdown.
        }
    }

    internal void HandleInboundLine(string jsonLine)
    {
        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(jsonLine);
        }
        catch (JsonException)
        {
            return;
        }

        using (doc)
        {
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object ||
                !root.TryGetProperty("kind", out JsonElement kindProp) ||
                kindProp.ValueKind != JsonValueKind.String)
            {
                return;
            }

            string kind = kindProp.GetString()!;
            if (kind == "res")
            {
                if (!root.TryGetProperty("id", out JsonElement idProp) || !idProp.TryGetInt64(out long id))
                {
                    return;
                }

                if (!_pending.TryRemove(id, out TaskCompletionSource<JsonElement>? tcs))
                {
                    return;
                }

                bool ok = root.TryGetProperty("ok", out JsonElement okProp) && okProp.GetBoolean();
                if (ok)
                {
                    JsonElement data = root.TryGetProperty("data", out JsonElement d) ? d.Clone() : default;
                    tcs.TrySetResult(data);
                }
                else
                {
                    string errMsg = "Backend command failed.";
                    if (root.TryGetProperty("error", out JsonElement errElem) &&
                        errElem.ValueKind == JsonValueKind.Object &&
                        errElem.TryGetProperty("message", out JsonElement msgProp))
                    {
                        errMsg = msgProp.GetString() ?? errMsg;
                    }

                    tcs.TrySetException(new InvalidOperationException(errMsg));
                }

                return;
            }

            if (kind == "evt" &&
                root.TryGetProperty("event", out JsonElement evtProp) &&
                evtProp.ValueKind == JsonValueKind.String)
            {
                string eventName = evtProp.GetString()!;
                JsonElement data = root.TryGetProperty("data", out JsonElement d) ? d.Clone() : default;
                // Dispatch event subscribers before completing StartAsync's TCS so listeners see backend.ready first.
                try
                {
                    EventReceived?.Invoke(eventName, data);
                }
                catch (Exception ex)
                {
                    Console.Error.WriteLine($"[BabilUI] IPC event '{eventName}' handler failed: {ex.Message}");
                }

                if (eventName == "backend.ready")
                {
                    _readyTcs?.TrySetResult(data);
                }
            }
        }
    }

    private void FailAllPending(Exception ex)
    {
        foreach (long id in _pending.Keys.ToArray())
        {
            if (_pending.TryRemove(id, out TaskCompletionSource<JsonElement>? tcs))
            {
                tcs.TrySetException(ex);
            }
        }
    }

    private void CleanupProcessResources()
    {
        FailAllPending(new ObjectDisposedException(nameof(BackendProcessHost)));

        try
        {
            _jobGuard?.Dispose();
        }
        catch
        {
            // Ignore disposal errors.
        }
        finally
        {
            _jobGuard = null;
        }

        try
        {
            _process?.Dispose();
        }
        catch
        {
            // Ignore disposal errors.
        }
        finally
        {
            _process = null;
        }
    }

    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0)
        {
            return;
        }

        CleanupProcessResources();
        _lifecycleGate.Dispose();
    }
}
