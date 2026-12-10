# EGP validation

The versioned overlay in `project-overlay/` supplies fixture scenes, scripts,
and retained legacy demos. Stage it on top of a disposable physical copy of
the game under `.egp-data/tests`. Preserve the paths relative to the project
root, so existing `res://tests` and `res://demos` references, Godot UID
sidecars, and fixture IDs resolve in the staged project.

Use the matching EGP Mono editor, SDK, and native addon profile. Preserve or
resolve the SDK feed for the staged copy and initialize its native addon
manifests before import. Use the same staged project for the matrix, isolated
test package export, and editor test launcher. Follow the
[scenario matrix guide](../egp-tools/test-matrix.md) for test roles,
registration, and release validation.

## Current platform and renderer contract

Current EGP product validation targets Windows x64 and Linux x86_64 with
Vulkan and Forward+. Graphical launches explicitly use
`--rendering-method forward_plus --rendering-driver vulkan`. CPU-only launches
explicitly use `--headless --rendering-method dummy --rendering-driver dummy`.
Headless alone does not select the dummy renderer. The shared matrix supplies
both dummy flags; standalone commands must supply them too.

Run all builds, imports, headless CPU, managed, network and package checks in
the build containers: one build container per platform (Fedora for Linux, Windows Server for Windows), each with its own native workspace. A physical GPU check consumes immutable qualified
artifacts only, with NoFocus, exact-target guarding and socket-free cleanup.
Historical records and retained demos below keep their original platform claims.

The full current matrix is 19 cases across local, listen and dedicated modes,
seeds 1729/1730/1731 and two repeats: 342 rows. Full-profile Windows and Linux
expect no skips. Every gate installs all eight addons in the validation project,
so a missing addon fails its case rather than skipping it. Preserve per-role results, semantic comparisons, natural exits and
owned-port cleanup; a scenario row is not a process or role count. Socket-free
local fixtures require the local role and fail in any other.

## Stage and run

Use PowerShell 7.2 or later from the workspace root in the platform's build container, with SDK11.0.101/runtime11.0.1/net11.0 and the qualified matching addon cohort. Set `$editor` to the executable in the matching qualified bundle receipt. Reuse an owned prepared source with the changed files and required addon prefix. If a validation copy is needed, stage one using the command below. `-SkipImport` avoids importing before the runtime runner builds and imports the isolated consumer.

~~~powershell
$validationProject = & ./egp-tools/stage-validation-project.ps1 -SkipImport
~~~

The current single-scene `run-test.ps1` wrapper explicitly supplies both dummy
flags. Direct standalone CPU launches must supply both too. Do not infer
renderer selection from `--headless` alone.

For a single scene, `egp-tools/run-test.ps1` accepts `-Scene` and `-FrameCap`. Its runtime deadline defaults to 120 seconds. Set `-TimeoutSeconds` for a longer assigned scene. A timeout exits 124 and stops its owned process tree. Each run prints a fresh log, including when `-LogPath` also requests a copy.

For a change to Opus, select its single readiness check. Choose the fixture or case and role that exercise your own change. The runner selects a matching SDK and builds the managed consumer incrementally. Pass `-RuntimeNamespace` and a separately prepared addon input when another owner holds the default generated output.

~~~powershell
./egp-tools/run-readiness.ps1 -ProjectPath $validationProject -EditorPath $editor -Check opus
~~~

For network changes, use the [quick Signal Recovery test](../egp-project/demos/egp_demo/README.md#loopback-play) in disposable state on the assigned build-host platform. Some fixtures open sockets even in local mode. Both platforms' socket use and editor import belong on the build host; GPU hosts are not a CPU/network fallback. For frozen candidate qualification, run the required readiness checks and scenario matrix in their assigned environments. Reuse the same prepared copy when its inputs match. To browse fixtures, open the prepared game and select `res://tests/index/test_level_index.tscn`.

## Optional Signal Recovery smoke

The smoke files live in `egp-validation/signal-recovery/` outside the default overlay. Mount them once into a fresh owned validation copy, then complete its build/import and addon preparation before freezing the candidate. Reuse a matching mounted copy, or restage and issue a new manifest when inputs change. Set `$candidateManifest` to the absolute host path of the reviewed candidate manifest; the run below consumes the final prepared project with `-SkipBuild`. Mounting must finish before sealing that manifest. The mount command is preparation, not a repeat step against a frozen candidate.

~~~powershell
./egp-validation/signal-recovery/Mount-SignalRecoveryValidation.ps1 -ProjectPath $validationProject
~~~

Finish preparation, review/seal the manifest, then run the frozen inputs:

~~~powershell
./egp-tools/run-test-matrix.ps1 -ProjectPath $validationProject -EditorPath $editor -ManifestPath ./egp-validation/signal-recovery/smoke-matrix.json -Case signal-recovery -Mode local,listen,dedicated -Seed 1729 -Repeat 1 -SkipBuild -CandidateManifestPath $candidateManifest
~~~

The authored smoke is three scenario rows, with exact QC and actual role/network
cleanup evidence. It does not establish swarm, manual-play or endurance acceptance.

## Bind current matrix acceptance to a reviewed candidate

Current candidate-bound runs use `-CandidateManifestPath`; strict QC uses
`-ExpectedCandidateSha256`. The manifest has integer `schema: 1`, exact kind
`egp-validation-candidate`, a nonempty ID, `platform` (`linux` or `windows`),
`arch: x86_64`, `mode` (`debug` or `release`), an absolute `engine.path` and its
SHA256, and an absolute `project.root` with a nonempty relative file/hash closure.
Review includes actual managed payload, selected fixture/addon bytes and external
engine/runtime/PCK dependencies in `engine.files` where required. Keep generated
logs, userdata and evidence outside this immutable closure. Reject paths escaping
the declared roots, links/reparse escapes and duplicate relative paths.

The manifest binds the final prepared project and selected engine after build/staging
resolution. Current producer code checks inputs before roles and again after all
roles terminate. Changing inputs requires a separately reviewed manifest and run;
labels alone do not qualify configuration or closure completeness. Use the producer/QC schema and its focused
check receipts before accepting a new cohort implementation. This documentation
change does not qualify those implementations or an actual product candidate.

For QC, set `$summaryPaths` to the exact completed summaries and set
`$expectedCandidateSha256` independently from the reviewed manifest receipt
(64 lowercase hex characters), never from the first summary. For the smoke above:

~~~powershell
./egp-tools/check-test-matrix.ps1 -SummaryPath $summaryPaths -ManifestPath ./egp-validation/signal-recovery/smoke-matrix.json -Seed 1729 -Repeat 1 -Mode local,listen,dedicated -ExpectedCandidateSha256 $expectedCandidateSha256
~~~

The request-bound xmake matrix wrapper requires a candidate descriptor containing
an absolute manifest `path` and its raw-byte `sha256` for both run and QC requests.
Direct historical calls without the new parameters retain legacy/unbound scope;
they cannot establish caller-selected current candidate acceptance. Never combine
legacy and candidate-bound summaries, or different manifest identities. QC joins
recorded physical evidence; it does not rerun production or prove universal closure.

## Preserve earlier evidence

Keep historical summaries and their relative per-role logs with their source
pins, build profile, and original manifest. Old absolute paths in those
records identify the original execution location. The move preserves the
fixture IDs and relative resource paths for comparisons. The
[matrix evidence guide](../egp-tools/test-matrix-qc.md) explains which
artifacts the checker needs, and the
[upstream tracker](../egp-tools/egp-extension-upstream.md) records the
earlier Friflo compatibility and Signal Recovery results.

## Build-host settings for the runners

The quality-registry runner and the fixture runners refuse to run outside a declared build home. The rule is one module, [`tests/host_identity.py`](tests/host_identity.py), and it is the same on Linux and Windows.

A build home declares itself once in a `host.json` under its root:

```json
{"schema": 1, "name": "Dev-Linux", "platform": "linux", "root": "/work", "owner": "devbuild"}
```

Every runner takes it as `--host <file>`; the registry runner hands the same file to its children as `{host}`. Four checks are made:

| Check | Meaning |
| --- | --- |
| Declared host | The file is well formed and names the platform the process runs on |
| Root | The host file and every source, data and output path lie under `root`, with no link in any path |
| Owner | The current user is `owner` |
| Local disk | `root` is on a local filesystem, not a network or host-shared one |

No environment variable takes part. To check a home by hand: `python egp-validation/tests/host_identity.py --host <file> [paths]` prints `HOST OK: …` or `HOST REFUSED: <reason>`.
