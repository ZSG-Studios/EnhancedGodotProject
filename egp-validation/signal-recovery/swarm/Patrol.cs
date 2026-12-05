using System.Diagnostics;
using System.Numerics;

namespace Egp.Validation;

internal sealed class Patrol(byte seat)
{
    private const float WaypointScale = 6f;
    private const float ArrivalRadius = 0.6f;
    private const float ReturnRadius = 7.5f;
    private static readonly Vector2[][] routes =
    [
        [new(0.86f, 0), new(0, 0.86f), new(-0.86f, 0), new(0, -0.86f)],
        [new(0.75f, 0.75f), new(-0.75f, -0.75f), new(-0.75f, 0.75f), new(0.75f, -0.75f)],
        [new(0.85f, 0.62f), new(0.15f, -0.82f), new(-0.8f, 0.55f), new(0.1f, 0.7f)],
    ];
    private Vector2 anchor;
    private readonly Vector2[] route = routes[(seat - 1) % routes.Length];
    private readonly int direction = (seat & 1) == 0 ? 1 : -1;
    private int target = (seat - 1) % 4;
    private Vector2 progressPosition;
    private long progressAt;
    private uint sequence;
    private Vector2 initial, current;
    private bool seen;
    private long updatedAt;

    public bool Moved { get; private set; }

    public void Observe(uint incomingSequence, Vector2 position, long now)
    {
        if (seen && !SwarmWire.IsNewer(incomingSequence, sequence))
            return;
        if (!seen)
        {
            anchor = initial = position;
            progressPosition = position;
            progressAt = now;
        }
        else
        {
            Moved |= Vector2.DistanceSquared(initial, position) > 0.0004f;
        }
        seen = true;
        current = position;
        sequence = incomingSequence;
        updatedAt = now;
    }

    public Vector2 Axes(long now)
    {
        if (!seen || Stopwatch.GetElapsedTime(updatedAt, now) > TimeSpan.FromMilliseconds(650))
        {
            progressAt = 0;
            return Vector2.Zero;
        }

        if (progressAt == 0 || Vector2.DistanceSquared(progressPosition, current) > 0.0064f)
        {
            progressPosition = current;
            progressAt = now;
        }
        Vector2 desired = anchor + route[target] * WaypointScale - current;
        if (desired.LengthSquared() < ArrivalRadius * ArrivalRadius ||
            Stopwatch.GetElapsedTime(progressAt, now) > TimeSpan.FromMilliseconds(850))
        {
            // Advance past a blocked waypoint instead of holding input against the cell boundary.
            target = (target + direction + route.Length) % route.Length;
            progressPosition = current;
            progressAt = now;
            desired = anchor + route[target] * WaypointScale - current;
        }

        // Waypoints stay inside the seat cell with room for neighboring rovers.
        // Correct toward its center first if an authoritative correction left the cell.
        if (Vector2.DistanceSquared(current, anchor) > ReturnRadius * ReturnRadius)
            desired = anchor - current;

        return desired.LengthSquared() > 1e-6f ? Vector2.Normalize(desired) : Vector2.Zero;
    }
}
