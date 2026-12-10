# Actual managed Array disposal regression

`ArrayDisposeProbe.cs` is the actual Godot scene leaf. `run.py` is its maintained
runner. The runner creates a fresh owned project/runtime under the `.egp-data` of
the Dev-Linux or Dev-Windows container, consumes hash-qualified received bundles, and either reuses an exact
compiled probe project or compiles the probe once. It never builds an SDK/native
engine or changes an input bundle, source tree or sealed SDK. Windows execution
uses the same runner: a timed-out child is stopped with its whole tree by
`tests/process_group.py` (process group on Linux, job object on Windows).

```
python3 -I -B egp-validation/managed-array-dispose/run.py \
  --request <scratch>/<owned>/request.json \
  --request-sha256 <independently-reviewed-64-lowercase-hex> \
  --output <scratch>/<owned>/fresh-run \
  --host <host.json of this container>
```

The expected request SHA is optional only when a parent broker/quality registry
already pins the request artifact independently. The runner always records and
rechecks raw request bytes. The host is the build home declared by `--host` (see `tests/host_identity.py`); `<root>` is the
`root` it declares, `/work` in Dev-Linux and `C:\e` in Dev-Windows;
request and output lie under its root, and the output must be fresh and contain `.egp-data`.

## Request inputs

Use schema integer1, kind `egp-array-dispose-probe`, and a nonempty `owner`.
Every artifact descriptor is `{ "path": "/absolute/file", "sha256": "<64 hex>" }`.
Every relative file closure is a nonempty array of `{ "path": "safe/slash/path",
"sha256": "<64 hex>" }`, resolved beneath its explicit `root`. These are frozen
physical files; symlink artifacts, path traversal and duplicate members reject.

Required fields:

- `probe`: descriptor for the exact maintained `ArrayDisposeProbe.cs`.
- `dotnet`: descriptor for a qualified existing SDK11 host executable.
- `sdk_version`: exact stable selected `11.0.1xx` version; `--version` is checked.
- `cohorts`: nonempty array of unique lowercase names, each with the fields below.
- Either `prepared_project` (recommended reuse) or `feed` plus `package_version`.

`prepared_project` is `{ "root": "/absolute/prepared-project", "files": [...] }`.
Pin its full ready scene/managed runtime closure, including the exact probe
source, `project.godot`, `main.tscn`, `.godot/mono/temp/bin/Debug/ArrayDisposeProbe.dll`,
its deps/runtimeconfig and required assembly/runtime dependencies. It is copied
only; no compiler runs. `probe_bin` optionally selects another safe relative bin
directory; default is `.godot/mono/temp/bin/Debug`. Prepared scene must execute
the pinned `ArrayDisposeProbe` and preserve assembly identity `ArrayDisposeProbe`.

Without `prepared_project`, `feed` is `{ "root": "/absolute/offline-feed",
"files": [...] }` containing only flat nupkg entries needed for restore, and
`package_version` is the Godot.NET.Sdk version. The runner deterministically
writes `Probe.csproj`, `global.json`, `project.godot` and `main.tscn` in owned
output, copies the pinned probe, then builds only that probe once with32 workers,
`--disable-build-servers`, `-nr:false` and the copied offline feed. No scene or
project templates need separate maintained files; runner bytes identify them.

Each cohort requires:

```
{
  "name": "fixed",
  "bundle": {
    "root": "/absolute/received-bundle",
    "receipt": {"path": "/absolute/received-bundle/bundle-receipt.json", "sha256": "<receipt hash>"}
  },
  "expected_api_sha256": "<actual GodotSharp.dll hash>",
  "expected_exit": 0,
  "expected_failures": 0,
  "expected_failed_cases": []
}
```

Bundle receipt must provide `editor` as a safe relative path, `editor_sha256`
and a nonempty `artifacts` relative path/hash array. These exact files are copied
into an owned runtime. Default API directory is `bin/GodotSharp/Api/Debug`;
`api_directory` may explicitly select another safe relative directory. The copied
receipt is called `input-bundle-receipt.json`; a separate `runtime-derivative.json`
records what was actually selected, without rewriting original receipt claims.

An optional `api_overlay` supports the isolated Array fix derivative:

```
"api_overlay": {
  "source": {"path": "/absolute/frozen/Array.cs", "sha256": "<source hash>"},
  "producer_receipt": {"path": "/absolute/frozen/api-build-result.json", "sha256": "<receipt hash>"},
  "files": [
    {"path": "GodotSharp.dll", "artifact": {"path": "/absolute/fixed-api/GodotSharp.dll", "sha256": "<binary hash>"}}
  ]
}
```

Only `GodotSharp.dll`, `.pdb`, `.xml` are allowed overlay members; the DLL is
required. Source/producer receipt/binary pins are checked and recorded. This
runner does not independently certify compilation/native provenance from that
receipt; the caller reviews that bridge. Overlay bytes replace only files in the
owned runtime derivative. The received bundle remains untouched.

For **every** cohort, including baseline without an overlay, the selected runtime
`GodotSharp.dll` is explicitly copied into the owned compiled-probe bin directory.
The compiler/feed reference DLL is not assumed identical to a runtime API DLL.
The scene must report actual loaded assembly location and SHA matching the exact
selected API; loaded location must belong to the owned runtime/project copy.

A predecessor comparison uses `expected_exit:1`, `expected_failures:7` and these
exact `expected_failed_cases`:

```
["public-dispose-twice", "dispose-false-true", "dispose-true-false",
 "dispose-false-false", "dispose-true-true", "managed-alias-cleanup",
 "native-reference-alias-lifetime"]
```

A single fixed cohort is sufficient for an ordinary future regression run; two
cohorts provide an explicit preserved-predecessor comparison. No existing result
is deleted or relabeled. Runner success means all **expected** scene outcomes
matched; a reproduced failing baseline remains failed inside its result.

## Results and ownership

`result.json` records owner, PID, request/runner/probe identity, every child argv,
PID/log/exit and each physical `ARRAY_DISPOSE_RESULT`. Fourteen unique controls,
exact named failures/status, loaded API hash and natural expected terminal are
required. Timeout/product/teardown errors fail. On Linux timeout only the owned
child session group is killed; no global build-server/service shutdown is used.
Original bundle/overlay/probe/tool/prepared-project or feed bytes are rechecked
after terminal. Failed output and logs remain in place for its owner.

This is a sequential Array/native/tracker lifetime regression. It does not claim
concurrent disposal safety, final native allocation/refcount instrumentation,
SDK package/native producer provenance, GPU behavior or broader release acceptance.
Compilation/runtime executions belong in the Dev-Linux or Dev-Windows container under an explicit
coordinator-owned frozen request. Registry integration belongs to its owner;
this leaf does not edit a registry or authorize a run by being present.

For a registered **current acceptance** gate, provide only repaired/current
cohorts with `expected_exit:0`, `expected_failures:0`, `expected_failed_cases:[]`.
The registry/executor owner must pin this reviewed disposition and the maintained
probe/released API identities. Historical before/fixed comparison is a separate
use: its runner exit0 confirms the expected failing baseline, not all-current
scene acceptance.
