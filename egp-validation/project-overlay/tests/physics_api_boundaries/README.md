# Physics API boundary fixture

Run with the engine's Jolt 2D and Jolt 3D servers and the installed JoltLN and LiteNet addons. Each role runs the same checks. Use `-Mode local` for socket-free execution. Listen and dedicated modes compare results through the shared harness on an isolated runner.

| API | Behavioral assertion |
| --- | --- |
| JoltLN packets | Verify the fixed little-endian prefix, round-trips at a nonzero offset, empty batches, truncation, type mismatches, impossible counts, and invalid slices. |
| JoltLN tick clock and history | Verify fractional ticks, clamping and reset, out-of-order input, gaps, stale slot eviction and the high unsigned tick range. |
| Jolt 2D queries | Verify high-bit collision masks, clipped rays and sweeps, overlap limits, layer changes and removal. |
| Jolt 3D queries | Verify overlap limits and layer masks with static and moving bodies. Raycast flat heightfield and concave mesh surfaces, then verify removal and distant misses. |
