// Fixed-tick clock shared by the simulation, the rollback buffer and the network protocol.
// The engine's physics rate is deliberately ignored: every peer must agree on the tick length.
namespace Gde.JoltLN
{
    /// <summary>Turns variable frame time into whole simulation ticks of a fixed length.</summary>
    public sealed class JoltLNTickClock
    {
        /// <summary>Simulation ticks per second. Identical on every peer.</summary>
        public int TickRate { get; }

        /// <summary>Length of one tick in seconds.</summary>
        public double TickInterval => 1.0 / TickRate;

        /// <summary>The tick about to be simulated.</summary>
        public uint CurrentTick { get; private set; }

        private double _accumulator;
        private double _maxFrameTime;

        /// <param name="tickRate">Ticks per second. 30 to 60 is typical.</param>
        /// <param name="maxFrameTime">Largest frame the clock accepts, in seconds. Longer frames are clamped so a stall cannot trigger a huge catch-up.</param>
        public JoltLNTickClock(int tickRate, double maxFrameTime = 0.25)
        {
            if (tickRate <= 0)
            {
                throw new System.ArgumentOutOfRangeException(nameof(tickRate), "Tick rate must be positive.");
            }
            TickRate = tickRate;
            _maxFrameTime = maxFrameTime;
        }

        /// <summary>Feeds frame time in and returns how many ticks are due. Each due tick advances <see cref="CurrentTick"/> by one when consumed.</summary>
        public int Advance(double deltaSeconds)
        {
            _accumulator += System.Math.Min(deltaSeconds, _maxFrameTime);
            // A sliver of tolerance: summing many small doubles lands a hair under each whole tick.
            int due = (int)System.Math.Floor((_accumulator + TickInterval * 0.001) / TickInterval);
            if (due > 4 * TickRate)
            {
                // Far behind: drop the backlog rather than spiral.
                _accumulator = 0;
                return 0;
            }
            _accumulator -= due * TickInterval;
            return due;
        }

        /// <summary>Moves to the next tick. Call once per simulated tick.</summary>
        public void ConsumeTick() => CurrentTick++;

        /// <summary>Resets the clock to a tick, used after a rollback resimulation or on join.</summary>
        public void Reset(uint tick)
        {
            CurrentTick = tick;
            _accumulator = 0;
        }
    }
}
