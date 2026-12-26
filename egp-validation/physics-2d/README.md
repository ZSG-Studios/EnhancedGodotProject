# Jolt Physics 2D scene fixtures

A headless C# project with `physics/2d/physics_engine="Jolt Physics"` that runs real nodes and
server objects on real physics frames and asserts the outcomes C# game code depends on
(PLAN-B 9.2):

| Case | What it checks |
|---|---|
| P1 | CharacterBody2D: flat floor, wall, ceiling, 45° slope (stop on slope, constant speed), snap down a step, moving AnimatableBody2D platform |
| P2 | TileMapLayer one-way tiles: jump through from below, stand on top, drop through by mask |
| P3 | RigidBody2D: contact monitor and `body_entered`, contact count, `_IntegrateForces`, freeze modes, lock rotation |
| P4 | Area2D: body enter/exit, area enter, point gravity |
| P5 | RayCast2D and ShapeCast2D on every shape type |
| P6 | PinJoint2D rope, GrooveJoint2D slider, DampedSpringJoint2D |
| P7 | Collision layers and masks: a body is stopped by what its own mask sees |
| P8 | `space_snapshot`/`space_restore`/`space_step`, state hash, user data, move events, `cast_shape(_all)` |
| P9 | One shape in two spaces, `shape_disabled`, freeing |
| P10 | `free_rid` from a thread and a callback, nested `space_step`, flipped and scaled one-way |
| P11 | Shape order: 128 shapes, point-query index, removal shift |
| T-DET | State hash of a fixed 300-step scene |

P12 (DEFAULT resolves to Jolt) is `jolt-default-physics`.

```text
python -B egp-validation/physics-2d/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --output <new folder> --host <host.json>
python -B egp-validation/physics-2d/compare_hash.py --linux <linux summary.txt> --windows <windows summary.txt>
```

`run.py` imports once and runs the scene three times; each run must pass all checks, print only
the two ERROR lines the fixture provokes on purpose, and print the same state hash. The summary
ends with `EGP_PHYSICS_2D_STATE_HASH <hash>`; `compare_hash.py` holds the Windows hash against the
Linux hash (T-DET across platforms). `test_run.py` tests the verdict without an editor.
