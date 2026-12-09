# Box2D changed-boundary regression

The maintained QualityAddons runner selects this suite with `--cases box2d`.
It requires a named frozen test addon containing `box2d_contract_probe.cpp` in
addition to the production `egp-addon-box2d` source set. This export is test-only:
never include it in release payloads or replace a loaded addon. All compilation,
import and headless execution run on the build host through an owned broker request.

Compile the probe with the exact same compiler, EGP-CPP headers/archive,
Box2D vendor headers/library, precision, debug/release and ABI flags as that
frozen addon. Keep probe object and replacement addon in private output.
`quality_box2d_contract_probe()` calls real `_free_rid` and shape filter methods;
it does not replace or extract their implementations. It returns six result bits:
owner immediate free, foreign queued free, owner drain, transformed one-way filter,
opposite side control, unrotated control. The predecessor safely frees an unattached
shape on a foreign thread, so the missing queue is deterministic without racing a
live world. This models the same native entry point reached by managed finalizers.

Run the permanent `runner/run.py run` command with explicit frozen `--source`,
private addon `--prefix`, production `--gde-object`, qualified `.NET11 --dotnet`,
matching `--editor`/`--feed`, fresh `--output`, `--cases box2d`, and
`--box2d-library` pointing at the exact copied addon library. The runner sets the
isolated project's Box2D physics selection and compiles the actual C# callback test.
The output must be a fresh child of the broker output (for example `<output>/case`),
leaving broker custody files untouched.

The predecessor invocation supplies four `--expect-failed-check` arguments:

- `box2d/foreign_thread_free_waits_for_owner`
- `box2d/rotated_scaled_one_way_filters_both_paths`
- `box2d/rotated_scaled_one_way_opposite_side_control`
- `box2d/nested_manual_step_rejected`

The successor supplies no expected failures. Nine assertions run in each version.
The callback attempts only one nested step, avoiding unbounded predecessor recursion.
The following outer step and rejected zero step are independent positive controls.
Do not send NaN into the predecessor physics world. Runtime finalizer stress,
Windows qualification and broad product matrices remain separate integration gates.

Keep exact predecessor/successor source, producer commands and accepted/rejected
results with each independently frozen native fixture run.

## Deeper lifetime and direction residuals

The suite now additionally checks all shape-local direction modes, normalization,
body/local transform composition, explicit move construction/assignment, raw
LocalVector growth, ordered removal/shift, resource replacement, slot release/reuse
and owner isolation. The initial transform-order control passes the documented
API default `(0, 1)`; opposite directions have separate expectations.

Manual and active query callbacks each request an unattached shape free and verify
that it remains owned throughout the callback and is reclaimed after iteration.
A destructive current-space free proceeds only if this harmless generic deferral
preflight succeeds. This bounds predecessor execution: the old implementation
fails the preflight and reports three negative lifetime checks per mode, without
being allowed to dereference a freed live space. The repaired source must retain
body/area/joint memberships during callbacks, then detach surviving members and
clear joints after the complete query loop unwinds. Both modes verify one callback
and clean disposal.

These additions bring the suite to31 assertions. The residual predecessor already
contains the first-pass fixes; its expected negatives are10 direction checks and
six manual/active lifetime checks (16 total), with15 controls. The residual successor
must pass31/31. These are distinct from the original9-check predecessor cohort
above; preserve each named source, binary and evidence set. Reuse compatible common
native objects, rebuilding only the two changed production cpp objects and probe.
The test-only export remains excluded from release artifacts.

## Attached-shape probe

`box2d_attached_probe.cpp` is a second test-only export, built into the frozen
test addon the same way as the contract probe. `quality_box2d_attached_probe()`
attaches shapes to bodies in a real space and returns seven result bits: the
native shape's user data points at its owner (1); the owner array was observed
to move while growing (2); the native shape stayed valid (4) and its user data
followed the moved owner (8); after removing an earlier shape the remaining
native shape stayed valid (16) and points at its shifted owner (32); and the
same holds for removal by shape resource (64). A pass is 127. No case in
`Box2DCases.cs` calls it; the caller loads the export from the test addon.
