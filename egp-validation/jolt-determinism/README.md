# Jolt cross-platform determinism, per step (R6, owner decision D1)

A headless C# project with both physics engines set to `Jolt Physics`. It builds six fixed scenes
from one seed and steps each by hand with `space_step`:

| Scene | What moves |
|---|---|
| 2d-stack | A pyramid of 36 boxes between two walls, with 12 seeded boxes and circles thrown into it |
| 2d-joints | A pinned rope of 10 links, a groove slider, three damped spring pairs |
| 2d-areas | A point-gravity well (replace) and a sideways gravity and damping strip (combine), 24 seeded bodies |
| 3d-stack | A 3×3×8 tower of boxes, with 16 seeded spheres and boxes thrown into it |
| 3d-joints | A pinned chain of 8 links, a limited hinge door, a limited slider, a cone-twist pendulum |
| 3d-areas | A point-gravity well (replace) and a sideways gravity and damping box (combine), 24 seeded bodies |

Every scene also runs fixed casts after each step: a fan of rays (some including areas), a circle
or sphere cast across it and a box overlap in its middle, areas included.

After every step the fixture writes one line to the hash file:
`step=<n> all=<hash> <scene>=<hash> <scene>-jolt=<hash> ...`. `<scene>` is an FNV-1a hash of the
exact bits of every body's transform, velocities and sleep state, the area events of that step and
the cast results. `<scene>-jolt` is Jolt's `space_get_state_hash` of that space. Step 0 is the state
before the first step. The fixture's own arithmetic uses only `+ - * /` and `sqrt`, never the C
library's `sin`, `cos`, `atan2`, `exp` or `pow`.

```text
python -B egp-validation/jolt-determinism/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --output <new folder> --host <host.json> [--steps 600] [--seed 1729] [--repeats 2]
python -B egp-validation/jolt-determinism/compare.py --linux <linux output>/hashes.txt --windows <windows output>/hashes.txt
```

`run.py` imports once and runs the scene `--repeats` times. Each run must exit 0 with no ERROR line
and no fallback to the dummy server, and must write a complete file. Every run's file must equal the
first run's file at every step. It keeps the first file as `<output>/hashes.txt` and ends its summary
with `JOLT_DET_FIXTURE PASS` or `FAIL`.

`compare.py` holds the two platforms' files against each other, exactly. It prints `JOLT_DET PASS`
or `JOLT_DET FAIL first difference at step <n> of <steps>: <hash> linux=<value> windows=<value>`.
It names every hash that differs at that step. Different seeds, step counts or scene lists, or a
short or malformed file, fail as well.

The engine test binary's single hashes (`EGP_JOLT2D_MATH_HASH`, `EGP_JOLT3D_TDET_STATE_HASH`,
gate `R6-jolt-determinism`) and the final hash of `physics-2d` T-DET stay as they are. This fixture
adds 3D, joints, areas and casts, and finds the first step that differs. `test_run.py` tests the
verdict and the comparison without an editor.

Gate `R6-jolt-determinism-steps` (release, `gates/registry.json`) runs `run.py` on both platforms. Its
summary ends with `4 of 4 passed` and `HASH EGP_JOLT_STEPS_FILE <sha256 of hashes.txt>`. The parity step
fails when the two platforms' values differ; `compare.py` then names the step.
