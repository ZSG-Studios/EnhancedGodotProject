# ScrollContainer emulated touch regression

Run every compile, import and CPU check on the build host from immutable inputs.
Do not build, import or execute this fixture on the development PC or GPU laptop.
The coordinator owns the frozen candidate and run outputs. These commands document
execution; they do not authorize rerunning an already owned/completed job.

## Native changed-boundary check

`source_boundary.py` extracts the complete actual `ScrollContainer::gui_input`
and `_cancel_drag` methods unchanged. It compiles them with minimal event,
vector, signal and scrollbar stubs. The expected predecessor result is exactly
one failing case (device -1 touch drag); native touch and wheel controls must
remain working. The successor must pass all cases.

The first frozen packet is `EGP-CORE-repair-c8077cd5fdc9`. Its remote source layout
is `before/scroll_container.cpp`, `after/scroll_container.cpp` and
`tests/scroll/source_boundary.py`. Exact standalone Fedora server commands are:

```bash
candidate=/srv/devbuild/egp/quality-core/EGP-CORE-repair-c8077cd5fdc9
python3 -I -B "$candidate/source/tests/scroll/source_boundary.py" \
  --compiler /usr/bin/g++ \
  --source "$candidate/source/before/scroll_container.cpp" \
  --work "$candidate/boundary-doc-predecessor" --expect fail
python3 -I -B "$candidate/source/tests/scroll/source_boundary.py" \
  --compiler /usr/bin/g++ \
  --source "$candidate/source/after/scroll_container.cpp" \
  --work "$candidate/boundary-doc-successor" --expect pass
```

Both `--work` paths must be new; the helper refuses to reuse them. For a later
candidate, replace only the candidate root after its manifest is verified. The
predecessor SHA256 must be
`8380805c9994ff0fca23693c0185a8ed3997bf9403558fcc872fa571435d3b62` and the
successor SHA256 must be
`664118c8b1f8aa6c8974988350f9b399f37b0883e94c845e2cd13367002dab61`.

`result.json` records source/generated-C++ hashes, compile/run exits and case
observations; compile and run stdout/stderr are retained. Wrapper exit 0 requires
both the expected executable exit and exact expected case observations, with
empty runtime stderr. In `--expect fail` mode, native touch must report scroll224,
start1/end1/pass1, emulated touch must report scroll200/start0/end0/pass0, and the
wheel control must pass. In `--expect pass` mode, both touch devices must report
scroll224/start1/end1/pass1 and the wheel control must pass. Missing, duplicate,
additional or changed lines fail. `expected_observations`, `observations_match`,
`expected_run_exit`, `run_exit_match` and `run_stderr_empty` explain the result.
Predecessor executable exit1 by itself never qualifies the expected negative.

The original frozen packet above contains the older helper. Its private
`run_all.py` separately checked exact observations, so its recorded evidence is
preserved. To use this maintained stricter oracle, freeze the current helper in
a new coordinator-owned packet and use that packet root in both commands; do
not modify the original immutable packet. The wrapper's predecessor-negative
classification is evidence of the intended regression, not a passing predecessor
product. Nearest server controls must also reject mutants that break native
end-signaling or wheel behavior in `--expect fail` mode.

The helper proves only the changed native method boundary. Stubs do not establish
Viewport transport, engine allocation, native ABI, rendering, packaging, GPU or
whole-product correctness. No full native producer is needed for this check.

## Real managed product fixture

The standalone entrypoint is directly maintained and reachable:
`project.godot` registers `res://main.tscn`, which attaches
`res://ScrollRegression.cs`. No central engine test registration is required.
Copy this entire directory into a new coordinator-owned disposable server
project; never import or build the maintained source directory in place.

Use the qualified matching EGP Godot.NET.Sdk `4.8.0-rc` feed and a Mono editor
built from the named engine candidate. The consumer targets .NET 11; select
SDK `11.0.100` and runtime `11.0.0` through the qualified private toolchain.
A historical fixed editor may check the fixture itself but cannot qualify a
new engine-source repair. Do not substitute stock Godot SDK/native artifacts.

On the Fedora build host, set these absolute paths from the owning artifact/SDK
receipts: `EGP_DOTNET` (qualified dotnet executable), `EGP_EDITOR` (matching
candidate Mono editor), `EGP_NUGET_CONFIG` (qualified restore configuration
containing its matching EGP SDK feed), `EGP_SCROLL_PROJECT` (disposable frozen
project directory) and `EGP_SCROLL_OUTPUT` (nonexistent result JSON file under
that run's owned output). Then run:

```bash
"$EGP_DOTNET" --version
"$EGP_DOTNET" restore "$EGP_SCROLL_PROJECT/ScrollRegression.csproj" \
  --configfile "$EGP_NUGET_CONFIG"
"$EGP_DOTNET" build "$EGP_SCROLL_PROJECT/ScrollRegression.csproj" \
  --no-restore --configuration Debug --disable-build-servers -m:32
"$EGP_EDITOR" --headless --rendering-method dummy --rendering-driver dummy \
  --path "$EGP_SCROLL_PROJECT" --editor --import
export EGP_SCROLL_OUTPUT
"$EGP_EDITOR" --headless --rendering-method dummy --rendering-driver dummy \
  --path "$EGP_SCROLL_PROJECT"
```

Verify the reported SDK is `11.0.100` before restore/build. Preserve each exit and
log under the named run; stop on restore/build/import failure. Both dummy flags
are required for the CPU-only run; headless alone does not choose the renderer.
Use the owning server wrapper's bounded process-tree cleanup/deadline contract.
Do not auto-launch a GPU run or replace accepted artifacts.

The fixture sends touch press/drag/cancel through `SubViewport.PushInput` and
requires all three events to reach `ScrollContainer.GuiInput`, a positive scroll
delta and exactly one start/end. It covers native device 0 and mouse-emulated
device -1, plus native wheel behavior and retained emulated-mouse suppression.
Cancellation avoids inertial-timing dependence. Expected predecessor product:
native touch passes, emulated touch fails; expected repaired product: all three
cases pass. Success requires process exit 0, `SCROLL_REGRESSION_PASS` and result
JSON `success: true`; a missing result or timeout never passes.

## Maintained oracle rejection regression

Freeze `test_source_boundary.py`, original/repaired `source_boundary.py`, and the
exact original/repaired scene sources into a new owned server packet. Run on
The build host only, using the packet manifest for `ORACLE_SOURCE` and a new output
for `ORACLE_WORK`:

```bash
python3 -I -B "$ORACLE_SOURCE/test_source_boundary.py" \
  --before-helper "$ORACLE_SOURCE/before/source_boundary.py" \
  --after-helper "$ORACLE_SOURCE/after/source_boundary.py" \
  --before-source "$ORACLE_SOURCE/before/scroll_container.cpp" \
  --after-source "$ORACLE_SOURCE/after/scroll_container.cpp" \
  --compiler /usr/bin/g++ --work "$ORACLE_WORK"
```

The seven cases prove the old helper accepts native-only and wheel-only failed
controls, the repaired helper rejects both, the actual scene predecessor is
classified as precisely the intended emulated-touch failure, and the fixed scene
passes only the positive expectation. Require exit0, `summary.json` success and
all seven case checks. Mutants exist only in the owned output copy. This tests
the oracle with extracted actual code and stubs; it does not rebuild or qualify
an engine, GPU, package, export or shared cohort. Preserve earlier packet proof.
