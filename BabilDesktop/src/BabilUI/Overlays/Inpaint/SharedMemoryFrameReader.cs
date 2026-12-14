using System.IO.MemoryMappedFiles;
using BabilDesktop.Shared.Ipc;

namespace BabilUI.Overlays.Inpaint;

/// <summary>
/// Reads double-buffered premultiplied BGRA32 frames written by Python InpaintMmapTransport.
/// Caches named MemoryMappedFile and view handles per slot and reopens only on buffer growth.
/// </summary>
public sealed unsafe class SharedMemoryFrameReader : IDisposable
{
    private sealed class SlotMapping : IDisposable
    {
        public string Name { get; private set; } = string.Empty;
        public MemoryMappedFile? File { get; private set; }
        public MemoryMappedViewAccessor? View { get; private set; }

        public bool EnsureOpened(string shmName, long minBytes)
        {
            if (string.IsNullOrWhiteSpace(shmName) || minBytes <= 0)
            {
                return false;
            }

            if (File is not null &&
                View is not null &&
                string.Equals(Name, shmName, StringComparison.Ordinal) &&
                View.Capacity >= minBytes)
            {
                return true;
            }

            Dispose();

            MemoryMappedFile? mmf = null;
            MemoryMappedViewAccessor? view = null;
            try
            {
                mmf = MemoryMappedFile.OpenExisting(shmName, MemoryMappedFileRights.Read);
                view = mmf.CreateViewAccessor(0, 0, MemoryMappedFileAccess.Read);
                if (view.Capacity < minBytes)
                {
                    view.Dispose();
                    mmf.Dispose();
                    return false;
                }

                Name = shmName;
                File = mmf;
                View = view;
                return true;
            }
            catch
            {
                view?.Dispose();
                mmf?.Dispose();
                return false;
            }
        }

        public void Dispose()
        {
            View?.Dispose();
            View = null;
            File?.Dispose();
            File = null;
            Name = string.Empty;
        }
    }

    private readonly SlotMapping[] _slots = [new(), new()];
    private readonly object _lock = new();
    private bool _disposed;

    public bool TryReadFrame(InpaintPresentPayload payload, Action<IntPtr, int, int, int> onFramePointer)
    {
        ArgumentNullException.ThrowIfNull(payload);
        ArgumentNullException.ThrowIfNull(onFramePointer);

        if (_disposed ||
            payload.W <= 0 ||
            payload.H <= 0 ||
            payload.Stride < payload.W * 4)
        {
            return false;
        }

        long expectedMinBytes = (long)payload.Stride * payload.H;
        if (payload.ByteLen < expectedMinBytes || expectedMinBytes <= 0)
        {
            return false;
        }

        int slotIndex = payload.Slot == 1 ? 1 : 0;
        lock (_lock)
        {
            if (_disposed)
            {
                return false;
            }

            SlotMapping slot = _slots[slotIndex];
            if (!slot.EnsureOpened(payload.ShmName, expectedMinBytes) || slot.View is null)
            {
                return false;
            }

            byte* basePtr = null;
            slot.View.SafeMemoryMappedViewHandle.AcquirePointer(ref basePtr);
            try
            {
                if (basePtr == null)
                {
                    return false;
                }

                var dataPtr = new IntPtr(basePtr + slot.View.PointerOffset);
                onFramePointer(dataPtr, payload.W, payload.H, payload.Stride);
                return true;
            }
            finally
            {
                if (basePtr != null)
                {
                    slot.View.SafeMemoryMappedViewHandle.ReleasePointer();
                }
            }
        }
    }

    public byte[]? CopyFrameBytes(InpaintPresentPayload payload)
    {
        byte[]? copy = null;
        bool ok = TryReadFrame(payload, (ptr, w, h, stride) =>
        {
            int total = stride * h;
            copy = new byte[total];
            fixed (byte* dst = copy)
            {
                Buffer.MemoryCopy(ptr.ToPointer(), dst, total, total);
            }
        });
        return ok ? copy : null;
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
            _slots[0].Dispose();
            _slots[1].Dispose();
        }
    }
}
