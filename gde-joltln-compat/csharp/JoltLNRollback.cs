// Client-side rollback over the Jolt 2D snapshot API, plus the input history that drives resimulation.
#nullable enable

using System;
using System.Collections.Generic;
using Godot;

namespace Gde.JoltLN
{
    /// <summary>
    /// Keeps one Jolt 2D world snapshot per simulated tick so the client can return to a past tick,
    /// apply a late-arriving authoritative state or input, and simulate forward again.
    /// </summary>
    public sealed class JoltLNRollback2D
    {
        private readonly JoltLNRollbackApi _server;
        private readonly Rid _space;
        private readonly uint[] _ticks;
        private readonly byte[]?[] _images;
        private readonly int _capacity;
        private readonly int _mask;

        /// <summary>Oldest tick still held, or false when nothing is captured yet.</summary>
        public bool TryGetOldestTick(out uint tick)
        {
            tick = Count == 0 ? 0 : _ticks[OldestIndex];
            return Count > 0;
        }

        /// <summary>Newest tick still held.</summary>
        public bool TryGetNewestTick(out uint tick)
        {
            tick = Count == 0 ? 0 : _ticks[(OldestIndex + Count - 1) & _mask];
            return Count > 0;
        }

        /// <summary>How many ticks are held.</summary>
        public int Count { get; private set; }

        /// <summary>Index of the oldest entry in the ring.</summary>
        private int OldestIndex { get; set; }

        /// <param name="server">The live Jolt 2D server.</param>
        /// <param name="space">The world's 2D space, for example <c>GetWorld2D().Space</c>.</param>
        /// <param name="capacity">Ticks of history to keep. A power of two.</param>
        public JoltLNRollback2D(JoltLNRollbackApi server, Rid space, int capacity = 64)
        {
            if (server == null || !server.IsAvailable || server.Is3D)
            {
                throw new InvalidOperationException("Rollback needs the live Jolt Physics 2D server on the main thread.");
            }
            if (capacity <= 0 || (capacity & (capacity - 1)) != 0)
            {
                throw new ArgumentException("Capacity must be a power of two.", nameof(capacity));
            }
            if (!space.IsValid)
            {
                throw new ArgumentException("Supply a valid Jolt 2D space.", nameof(space));
            }
            _server = server;
            _space = space;
            _capacity = capacity;
            _mask = capacity - 1;
            _ticks = new uint[capacity];
            _images = new byte[capacity][];
        }

        // Ring offsets follow stored tick identity, never the numeric tick delta.
        private int FindTick(uint tick)
        {
            for (int i = 0; i < Count; i++)
            {
                int index = (OldestIndex + i) & _mask;
                if (_ticks[index] == tick) return index;
            }
            return -1;
        }

        /// <summary>
        /// Captures this exact tick. Recapture replaces its image; sparse and out-of-order
        /// labels are supported. When full, retains the newest capacity unsigned labels.
        /// </summary>
        public void Capture(uint tick) => TryCapture(tick);

        private bool TryCapture(uint tick)
        {
            int existing = FindTick(tick);
            if (existing < 0 && Count == _capacity && tick < _ticks[OldestIndex]) return false;
            byte[] image = _server.SpaceSnapshot(_space);
            if (image.Length == 0) return false; // Failed capture preserves existing history.
            if (existing >= 0)
            {
                _images[existing] = image;
                return true;
            }
            if (Count == _capacity)
            {
                _images[OldestIndex] = null;
                OldestIndex = (OldestIndex + 1) & _mask;
                Count--;
            }
            int position = 0;
            while (position < Count && _ticks[(OldestIndex + position) & _mask] < tick) position++;
            for (int i = Count; i > position; i--)
            {
                int destination = (OldestIndex + i) & _mask;
                int source = (OldestIndex + i - 1) & _mask;
                _ticks[destination] = _ticks[source];
                _images[destination] = _images[source];
            }
            int index = (OldestIndex + position) & _mask;
            _ticks[index] = tick;
            _images[index] = image;
            Count++;
            return true;
        }

        /// <summary>True only when a successfully captured image for this exact tick is held.</summary>
        public bool HasTick(uint tick) => FindTick(tick) >= 0;

        /// <summary>
        /// Restores the world to the end of a tick. Jolt restores the simulation in place
        /// when the space topology still matches.
        /// </summary>
        public bool Restore(uint tick)
        {
            int index = FindTick(tick);
            if (index < 0)
            {
                return false;
            }
            byte[] image = _images[index] ?? throw new InvalidOperationException($"The rollback slot for tick {tick} holds no image.");
            return _server.SpaceRestore(_space, image);
        }

        /// <summary>
        /// Rolls back to a tick and simulates forward to a target tick, handing each tick to a callback
        /// that must re-apply that tick's local input before the world is stepped.
        /// </summary>
        /// <remarks>Discard cached future images and regenerate through the target. Labels use unsigned numeric order.</remarks>
        /// <returns>
        /// False if the start tick cannot be restored, the target precedes it, or Jolt refuses a step
        /// or snapshot. A refused snapshot leaves that completed step without a saved image.
        /// </returns>
        public bool Resimulate(uint fromTick, uint toTick, float step, Action<uint> beforeTick)
        {
            if (toTick < fromTick || !Restore(fromTick))
            {
                return false;
            }
            // Future images belong to the old simulation branch, not this replay.
            while (Count > 0)
            {
                int newest = (OldestIndex + Count - 1) & _mask;
                if (_ticks[newest] <= fromTick) break;
                _images[newest] = null;
                Count--;
            }
            for (uint tick = fromTick; tick != toTick;)
            {
                tick++; // Completes at uint.MaxValue without wrapping the loop.
                beforeTick?.Invoke(tick);
                if (!_server.SpaceStep(_space, step) || !TryCapture(tick))
                {
                    return false;
                }
            }
            return true;
        }

        /// <summary>Forgets everything older than a tick, once the server has confirmed it.</summary>
        public void DropBefore(uint tick)
        {
            while (Count > 0 && _ticks[OldestIndex] < tick)
            {
                _images[OldestIndex] = null;
                OldestIndex = (OldestIndex + 1) & _mask;
                Count--;
            }
        }

        /// <summary>Number of bytes held across all snapshots.</summary>
        public long BytesHeld
        {
            get
            {
                long total = 0;
                for (int i = 0; i < _capacity; i++)
                {
                    total += _images[i]?.Length ?? 0;
                }
                return total;
            }
        }
    }

    /// <summary>
    /// Per-tick input history for one player. The client keeps its own to resimulate; the server keeps
    /// one per client to replay late inputs and to look back for lag compensation.
    /// </summary>
    /// <typeparam name="TInput">A blittable struct so it can go on the wire as-is.</typeparam>
    public sealed class JoltLNInputBuffer<TInput> where TInput : unmanaged
    {
        private readonly TInput[] _inputs;
        private readonly bool[] _present;
        private readonly int _mask;

        /// <summary>Oldest tick that can still be stored or read.</summary>
        public uint WindowStart { get; private set; }

        /// <summary>Newest tick that has been stored.</summary>
        public uint LastStoredTick { get; private set; }

        /// <summary>True once anything was stored.</summary>
        public bool HasAny { get; private set; }

        /// <param name="capacity">Ticks of history. A power of two, typically two to three seconds.</param>
        public JoltLNInputBuffer(int capacity)
        {
            if (capacity <= 0 || (capacity & (capacity - 1)) != 0)
            {
                throw new ArgumentException("Capacity must be a power of two.", nameof(capacity));
            }
            _inputs = new TInput[capacity];
            _present = new bool[capacity];
            _mask = capacity - 1;
        }

        /// <summary>Stores the input for a tick. Storing beyond the window moves the window forward.</summary>
        public void Store(uint tick, TInput input)
        {
            if (!HasAny)
            {
                WindowStart = tick;
                HasAny = true;
            }
            if (tick < WindowStart)
            {
                return;
            }
            uint capacity = (uint)_inputs.Length;
            if (tick - WindowStart >= capacity)
            {
                DropBefore(tick - capacity + 1);
            }
            _inputs[tick & _mask] = input;
            _present[tick & _mask] = true;
            if (tick > LastStoredTick)
            {
                LastStoredTick = tick;
            }
        }

        /// <summary>Reads the input for a tick.</summary>
        public bool TryGet(uint tick, out TInput input)
        {
            if (!HasAny || tick < WindowStart || tick - WindowStart >= (uint)_inputs.Length || !_present[tick & _mask])
            {
                input = default;
                return false;
            }
            input = _inputs[tick & _mask];
            return true;
        }

        /// <summary>Copies a consecutive run of ticks into a packet for sending.</summary>
        public bool TryCollect(uint firstTick, int count, out TInput[] inputs)
        {
            inputs = new TInput[count];
            for (int i = 0; i < count; i++)
            {
                if (!TryGet(firstTick + (uint)i, out inputs[i]))
                {
                    return false;
                }
            }
            return true;
        }

        /// <summary>Drops history before a tick, once it can no longer be needed.</summary>
        public void DropBefore(uint tick)
        {
            if (!HasAny || tick <= WindowStart)
            {
                return;
            }
            uint clearCount = Math.Min(tick - WindowStart, (uint)_present.Length);
            for (uint i = 0; i < clearCount; i++)
            {
                _present[(WindowStart + i) & _mask] = false;
            }
            WindowStart = tick;
        }
    }
}
