# Box2D public attached-shape ordering

Build-home regression for Linux and Windows using the supported C#/.NET11 SDK04 editor. The
fixture uses public PhysicsServer2D only: a static body joins an active native
space before growing to128 separated circle shapes. After normal engine physics
frames, every centre must return the correct body RID and shape index. Removing
middle index63 must leave that location empty and shift every later index.
Normal body/shape/space RID frees are followed by three real physics frames and
verbose engine cleanup observation. There are262 actual functional assertions.

Build `ShapeOrder.csproj` with the admitted SDK04 private feed and SDK11.0.101,
compiler servers disabled and32workers, then stage the same compiled fixture
with the exact selected immutable Box2D loader/library. Preserve original
install receipts; predecessor substitution belongs only in a separately
identified isolated project. No canonical native implementation changes or
native private methods are part of this maintained test.

Runtime invocation (through the assigned build-host broker):

```text
python -B run.py --variant successor --editor <SDK04-editor> --project <isolated-built-project> --output <fresh-owned-output> --host <host.json of the build home> --owned-runtime <qualified-owned_runtime.py>
```

Use `--variant predecessor` for the isolated product differing only in the
saved reindex/rebind implementation. The runner records actual import/runtime
exits, all assertion details and cleanup. A full predecessor pass is explicitly
reported as nonreproduction; compilation or source inspection never satisfies
regression acceptance. Both variants must use identical fixture assembly bytes
and source/config/native/API/toolchain identities pinned by the producer.
The historical internal-address probe remains unexecuted; this is a new public
functional test. Runtime/GPU/platform matrices remain separately owned gates.

The predecessor may emit the exact native point-query negative-index guard.
`classify.py` admits that diagnostic only when its count equals observed failed
queries with missing centre hits, all262 labels/results and six independent
controls are present, and the native process exits1 with natural cleanup.
Every diagnostic and original raw classification remains recorded. Other
errors/exceptions are rejected; the successor must have zero diagnostics.
Postprocessing a preserved first-run result with this verifier does not rerun
or rewrite its original runtime evidence.
