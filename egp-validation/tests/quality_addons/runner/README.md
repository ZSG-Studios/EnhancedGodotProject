# Quality addons regression entry point

This maintained fixture calls production APIs through the matching Godot .NET SDK,
engine and selected native addon prefix. It does not scan source text or replace
Godot APIs with stubs. `run.py` is the explicit suite registration and selects
`ownership`, `glaze`, `box2d`, or `gpui`. Default CPU selection is ownership/glaze.
The sibling case files own assertions; a selected missing case or zero assertions
fails. Every check and the actual runtime version go into `runtime-result.json`.

Ownership cases also use the runner's asynchronous scene/frame callback. An owned
Node remains wrapper-owned after parenting; disposal queues native deletion and
the fixture observes native IDs after two real scene frames. Borrowed parented
Nodes survive wrapper disposal, while parent destruction and prequeued deletion
remain safe. RefCounted cleanup retains its immediate control. The predecessor's
leaked test Nodes are recovered and queued only after their failed observations.

Freeze this directory, selected sibling cases, production `GdeObject.cs`, matching
editor/SDK feed, and both selected addon prefixes before the coordinator submits
the server request. Use separate new output paths for predecessor and successor.
The runner copies only selected addon modules into its own project; ownership
needs only the real engine API and loads no addon DSO. It compiles exactly one
production GdeObject copy, rather than also globbing installed copies.

All compilation, import and CPU execution use the dev-server broker. The Python
entry point refuses `run`/`build` outside server paths/host. A coordinator request
must use kind `compile`, jobs32, the explicit CLR11 managed contract and unique
source/output custody. Pass a fresh `case` child of the broker output directory,
because the broker root already contains resource custody files. Example argv
inside that immutable Linux request:

```text
/usr/bin/python3 -I -B <frozen-source>/egp-validation/tests/quality_addons/runner/run.py run
  --source <frozen-source>
  --prefix <qualified-addon-project-prefix>
  --gde-object <frozen-production-GdeObject.cs>
  --editor <qualified-SDK-backed-editor>
  --dotnet /srv/devbuild/egp/toolchains/dotnet/11.0.100/dotnet
  --feed <matching-qualified-SDK-feed>
  --output <new-owned-output>
  --cases ownership
```

Submit via the ordinary dispatcher:

```sh
python3 -B egp-tools/xmake/remote/server_pipeline.py run --platform linux \
  --request <frozen-request.json> --receipts <own-report-directory>/dispatcher
```

For a negative predecessor case add one `--expect-failed-check` for each exact
expected failing predicate (the runner prepends `suite/` to case names). Success
requires precisely that set, corresponding runtime exit1, passing clean controls,
and CLR11. The successor omits those options and requires runtime exit0 and all
checks passing. Unexpected exceptions and missing runtime evidence fail acceptance.
Keep original failed harness runs with their logs; correct only a new frozen case.

`box2d` requires `--box2d-library <frozen-instrumented-addon>` for the native
contract export supplied by its sibling fixture. It selects the Box2D physics
server. The native fixture's owner freezes/builds that instrumentation separately;
this runner never starts an engine or addon producer.

The Box2D guard controls intentionally emit diagnostics. Supply one
`--expect-engine-error` per exact occurrence. The only accepted texts are
`Condition "p_step <= 0.0f" is true.` (predecessor zero step),
`Condition "!Math::is_finite(p_step) || p_step <= 0.0f" is true.` (successor
zero step), and `Condition "flushing_queries" is true.` (successor reentry).
The runner compares the complete runtime ERROR multiset against the explicit
expectation, including counts, and rejects import errors. These options are
available only when Box2D is selected. Ownership/Glaze retain strict no-ERROR
acceptance. Preserve the complete expected diagnostics and source identities;
do not broaden the allowlist to hide an unrelated failure.

GPUI is explicit and excluded from headless execution. Use `build --cases gpui`
on the assigned server with the Windows qualified prefix/editor/SDK. Transfer the
matching compiled project and immutable inputs to the assigned physical Windows
GPU host. The external NoFocus/exact-target/socket-free guard owns launch and
cleanup. It sets `EGP_QUALITY_ADDONS_CASES=gpui`,
`EGP_QUALITY_ADDONS_GPU_GUARDED=1`, `EGP_QUALITY_ADDONS_RESULT` and
`EGP_QUALITY_ADDONS_PIXELS` to absolute owned evidence paths, then launches the
same scene with Vulkan/Forward+ explicitly. That flag records external admission;
it does not implement or replace the guard. The case checks real child bounds and
pixels. A compile or headless result does not qualify GPUI child pixels.

The `prepare` action assembles a disposable project without executing compilers or
Godot. It still requires real declared inputs and never writes the frozen input
prefix. `build` only compiles and never claims runtime acceptance. The runner uses
the exact local SDK feed, .NET11 SDK/runtime, diagnostics disabled, no compiler
servers and all32 build workers. It never installs into a live game.
