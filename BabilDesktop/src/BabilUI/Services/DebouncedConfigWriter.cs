namespace BabilUI.Services;

/// <summary>
/// Coalesces rapid setting edits (e.g., slider drags) into a single batched config patch.
/// </summary>
public sealed class DebouncedConfigWriter : IDisposable
{
    private readonly Func<Dictionary<string, object?>, Task> _flushHandler;
    private readonly TimeSpan _delay;
    private readonly object _lock = new();

    private Dictionary<string, object?> _pending = new(StringComparer.Ordinal);
    private Timer? _timer;
    private bool _disposed;

    public DebouncedConfigWriter(Func<Dictionary<string, object?>, Task> flushHandler, TimeSpan? delay = null)
    {
        _flushHandler = flushHandler ?? throw new ArgumentNullException(nameof(flushHandler));
        _delay = delay ?? TimeSpan.FromMilliseconds(150);
    }

    public int PendingCount
    {
        get
        {
            lock (_lock)
            {
                return _pending.Count;
            }
        }
    }

    public void QueuePatch(string key, object? value)
    {
        if (string.IsNullOrWhiteSpace(key))
        {
            return;
        }

        lock (_lock)
        {
            if (_disposed)
            {
                return;
            }

            _pending[key] = value;
            RestartTimerLocked();
        }
    }

    public void QueuePatch(IReadOnlyDictionary<string, object?> patch)
    {
        if (patch.Count == 0)
        {
            return;
        }

        lock (_lock)
        {
            if (_disposed)
            {
                return;
            }

            foreach (KeyValuePair<string, object?> kv in patch)
            {
                if (!string.IsNullOrWhiteSpace(kv.Key))
                {
                    _pending[kv.Key] = kv.Value;
                }
            }

            RestartTimerLocked();
        }
    }

    public Task FlushAsync()
    {
        Dictionary<string, object?> batch;
        lock (_lock)
        {
            _timer?.Change(Timeout.Infinite, Timeout.Infinite);
            if (_pending.Count == 0)
            {
                return Task.CompletedTask;
            }

            batch = _pending;
            _pending = new Dictionary<string, object?>(StringComparer.Ordinal);
        }

        return _flushHandler(batch);
    }

    private void RestartTimerLocked()
    {
        if (_timer is null)
        {
            _timer = new Timer(_ => _ = SafeFlushAsync(), null, _delay, Timeout.InfiniteTimeSpan);
        }
        else
        {
            _timer.Change(_delay, Timeout.InfiniteTimeSpan);
        }
    }

    private async Task SafeFlushAsync()
    {
        try
        {
            await FlushAsync().ConfigureAwait(false);
        }
        catch
        {
            // Swallow background flush exceptions during teardown or transient offline mode.
        }
    }

    public void Dispose()
    {
        lock (_lock)
        {
            if (_disposed)
            {
                return;
            }

            _disposed = true;
            _timer?.Dispose();
            _timer = null;
            _pending.Clear();
        }
    }
}
