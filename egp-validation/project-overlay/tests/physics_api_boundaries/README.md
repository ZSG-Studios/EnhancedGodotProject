# Physics API boundary fixture

This scene runs in a staged EGP validation project with the installed Box2D, Box3D, and BoxLN addons. Each role runs the same boundary checks. Use `-Mode local` for socket-free execution. Listen and dedicated modes compare each participant's result through the shared harness on an isolated runner.

| API | Behavioral assertion |
| --- | --- |
| BoxLN state and input packets | Check the fixed little-endian state prefix, complete state and input round-trips at a nonzero offset, zero-body batches, truncated payloads, type mismatch, impossible count, and invalid array slices. |
| BoxLN tick clock | Fractional frames produce exact ticks, long frames clamp, and reset discards fractional time. |
| BoxLN input history | Out-of-order inputs fill a gap. Dropping earlier history preserves the current tick and clears stale slots before they alias future ticks. Accept the last two unsigned tick values. |
| Box2D dynamic tree | Ray and box sweep filter the high category bit, preserve signed user data, honor maximum fraction and result count, and reflect category changes and destruction. |
| Box3D static world queries | Static AABB and shape queries select a known static shape and exclude the moving shape. A zero mask selects neither. |
| Box3D heightfield and mesh | The typed heightfield query marshals every unique planar triangle, honors the cap, and rejects a distant region. The mesh query preserves the same first triangle with a limit of one. Both release their handles and return empty afterward. |

Existing Box2D level and solver scenes own the broader joint, snapshot, mover, contact, and world lifecycle checks. The Box3D level and script-contract scenes own the existing joints, replay and recording ownership, filters, and compound serialization. This fixture complements those scenarios with API boundaries.
