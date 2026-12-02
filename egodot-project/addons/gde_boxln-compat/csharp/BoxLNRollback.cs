// Client-side rollback over the Box2D snapshot API, plus the input history that drives resimulation.
using System;
using System.Collections.Generic;
using Godot;

namespace Gde.BoxLN
{
    /// <summary>
    /// Keeps one Box2D world snapshot per simulated tick so the client can return to a past tick,
    /// apply a late-arriving authoritative state or input, and simulate forward again.
    /// </summary>
    public sealed class BoxLNRollback2D
    {
        private readonly Box2DRollbackApi _server;
        private readonly Rid _space;
        private readonly uint[] _ticks;
        private readonly byte[][] _images;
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

        /// <param name="server">The live Box2D server.</param>
        /// <param name="space">The world's 2D space, for example <c>GetWorld2D().Space</c>.</param>
        /// <param name="capacity">Ticks of history to keep. A power of two.</param>
        public BoxLNRollback2D(Box2DRollbackApi server, Rid space, int capacity = 64)
        {
            if (server == null || !server.IsAvailable)
            {
                throw new InvalidOperationException("Rollback needs the gde_box2d physics server to be the project's 2D physics engine.");
            }
            if (capacity <= 0 || (capacity & (capacity - 1)) != 0)
            {
                throw new ArgumentException("Capacity must be a power of two.", nameof(capacity));
            }
            _server = server;
            _space = space;
            _capacity = capacity;
            _mask = capacity - 1;
            _ticks = new uint[capacity];
            _images = new byte[capacity][];
        }

        /// <summary>Captures the world as it stands at the end of a tick. Overwrites the oldest entry when full.</summary>
        public void Capture(uint tick)
        {
            byte[] image = _server.SpaceSnapshot(_space);
            if (image.Length == 0)
            {
                return;
            }
            // When full this lands on the oldest entry and replaces it in place.
            int index = (OldestIndex + Count) & _mask;
            _ticks[index] = tick;
            _images[index] = image;
            if (Count == _capacity)
            {
                OldestIndex = (OldestIndex + 1) & _mask;
            }
            else
            {
                Count++;
            }
        }

        /// <summary>True when a snapshot for exactly this tick is held.</summary>
        public bool HasTick(uint tick)
        {
            if (Count == 0 || tick < _ticks[OldestIndex])
            {
                return false;
            }
            uint newest = _ticks[(OldestIndex + Count - 1) & _mask];
            return tick <= newest;
        }

        /// <summary>
        /// Restores the world to the end of a tick. The physics server re-attaches every body, shape
        /// and joint, so references held by the game stay valid.
        /// </summary>
        public bool Restore(uint tick)
        {
            if (!HasTick(tick))
            {
                return false;
            }
            int index = (OldestIndex + (int)(tick - _ticks[OldestIndex])) & _mask;
            return _server.SpaceRestore(_space, _images[index]);
        }

        /// <summary>
        /// Rolls back to a tick and simulates forward to a target tick, handing each tick to a callback
        /// that must re-apply that tick's local input before the world is stepped.
        /// </summary>
        /// <returns>False when the start tick is no longer held.</returns>
        public bool Resimulate(uint fromTick, uint toTick, float step, Action<uint> beforeTick)
        {
            if (toTick < fromTick || !Restore(fromTick))
            {
                return false;
            }
            for (uint tick = fromTick + 1; tick <= toTick; tick++)
            {
                beforeTick?.Invoke(tick);
                _server.SpaceStep(_space, step);
                Capture(tick);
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
    public sealed class BoxLNInputBuffer<TInput> where TInput : unmanaged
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
        public BoxLNInputBuffer(int capacity)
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
            uint newestAllowed = WindowStart + (uint)_inputs.Length - 1;
            if (tick > newestAllowed)
            {
                uint shift = tick - newestAllowed;
                for (uint i = 0; i < shift; i++)
                {
                    _present[(WindowStart + i) & _mask] = false;
                }
                WindowStart += shift;
            }
            if (tick < WindowStart)
            {
                return;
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
            if (!HasAny || tick < WindowStart || tick > WindowStart + (uint)_inputs.Length - 1 || !_present[tick & _mask])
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
            if (HasAny && tick > WindowStart)
            {
                WindowStart = tick;
            }
        }
    }
}
