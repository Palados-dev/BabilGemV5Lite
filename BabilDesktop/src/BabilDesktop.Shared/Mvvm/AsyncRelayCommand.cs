using System.Windows;
using System.Windows.Input;
using System.Windows.Threading;

namespace BabilDesktop.Shared.Mvvm;

/// <summary>
/// Asynchronous ICommand implementation with atomic re-entrancy guard and UI-thread-safe notifications.
/// </summary>
public sealed class AsyncRelayCommand : ICommand
{
    private readonly Func<Task> _execute;
    private readonly Func<bool>? _canExecute;
    private readonly bool _allowConcurrent;
    private int _runningCount;

    public static event EventHandler<Exception>? UnhandledException;

    internal static void NotifyUnhandledException(object sender, Exception ex) =>
        UnhandledException?.Invoke(sender, ex);

    internal static void DispatchCanExecuteChanged(EventHandler? handler, object sender)
    {
        if (handler is null)
        {
            return;
        }

        Dispatcher? dispatcher = Application.Current?.Dispatcher;
        if (dispatcher is not null && !dispatcher.HasShutdownStarted && !dispatcher.CheckAccess())
        {
            dispatcher.BeginInvoke(() => handler.Invoke(sender, EventArgs.Empty));
            return;
        }

        handler.Invoke(sender, EventArgs.Empty);
    }

    public AsyncRelayCommand(
        Func<Task> execute,
        Func<bool>? canExecute = null,
        bool allowConcurrent = false)
    {
        _execute = execute ?? throw new ArgumentNullException(nameof(execute));
        _canExecute = canExecute;
        _allowConcurrent = allowConcurrent;
    }

    public event EventHandler? CanExecuteChanged;

    public bool IsRunning => Volatile.Read(ref _runningCount) > 0;

    public bool CanExecute(object? parameter)
    {
        if (!_allowConcurrent && IsRunning)
        {
            return false;
        }

        return _canExecute?.Invoke() ?? true;
    }

    public async void Execute(object? parameter)
    {
        try
        {
            await ExecuteAsync();
        }
        catch (Exception ex)
        {
            NotifyUnhandledException(this, ex);
        }
    }

    public async Task ExecuteAsync()
    {
        if (!_allowConcurrent)
        {
            if (_canExecute is not null && !_canExecute())
            {
                return;
            }

            if (Interlocked.CompareExchange(ref _runningCount, 1, 0) != 0)
            {
                return;
            }
        }
        else
        {
            if (!CanExecute(null))
            {
                return;
            }

            Interlocked.Increment(ref _runningCount);
        }

        RaiseCanExecuteChanged();
        try
        {
            await _execute();
        }
        finally
        {
            Interlocked.Decrement(ref _runningCount);
            RaiseCanExecuteChanged();
        }
    }

    public void RaiseCanExecuteChanged() => DispatchCanExecuteChanged(CanExecuteChanged, this);
}

/// <summary>
/// Typed asynchronous ICommand implementation with atomic re-entrancy guard and UI-thread-safe notifications.
/// </summary>
public sealed class AsyncRelayCommand<T> : ICommand
{
    private readonly Func<T?, Task> _execute;
    private readonly Predicate<T?>? _canExecute;
    private readonly bool _allowConcurrent;
    private int _runningCount;

    public AsyncRelayCommand(
        Func<T?, Task> execute,
        Predicate<T?>? canExecute = null,
        bool allowConcurrent = false)
    {
        _execute = execute ?? throw new ArgumentNullException(nameof(execute));
        _canExecute = canExecute;
        _allowConcurrent = allowConcurrent;
    }

    public event EventHandler? CanExecuteChanged;

    public bool IsRunning => Volatile.Read(ref _runningCount) > 0;

    public bool CanExecute(object? parameter)
    {
        if (!_allowConcurrent && IsRunning)
        {
            return false;
        }

        T? typed = parameter is T v ? v : default;
        return _canExecute?.Invoke(typed) ?? true;
    }

    public async void Execute(object? parameter)
    {
        try
        {
            T? typed = parameter is T v ? v : default;
            await ExecuteAsync(typed);
        }
        catch (Exception ex)
        {
            AsyncRelayCommand.NotifyUnhandledException(this, ex);
        }
    }

    public async Task ExecuteAsync(T? parameter)
    {
        if (!_allowConcurrent)
        {
            if (_canExecute is not null && !_canExecute(parameter))
            {
                return;
            }

            if (Interlocked.CompareExchange(ref _runningCount, 1, 0) != 0)
            {
                return;
            }
        }
        else
        {
            if (!CanExecute(parameter))
            {
                return;
            }

            Interlocked.Increment(ref _runningCount);
        }

        RaiseCanExecuteChanged();
        try
        {
            await _execute(parameter);
        }
        finally
        {
            Interlocked.Decrement(ref _runningCount);
            RaiseCanExecuteChanged();
        }
    }

    public void RaiseCanExecuteChanged() => AsyncRelayCommand.DispatchCanExecuteChanged(CanExecuteChanged, this);
}
