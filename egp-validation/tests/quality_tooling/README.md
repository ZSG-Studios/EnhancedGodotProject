# Permanent quality-tooling regressions

This is the self-registered offline suite for VAL-MATRIX-001/002 and
TESTS-QC-001. `registry.json` is read by `run.py`; `test_physical_evidence.py`
is also reachable by standard `unittest discover`. It invokes the actual appended
shared helper and public archive-QC CLI on synthetic physical logs. It does not
launch an editor, engine, game, compiler, matrix producer or remote dispatcher.

The suite covers each physical stream's anchored diagnostics; clean quoted and
`[PASS]` expected-error text; ANSI/whitespace normalization; unreadable logs;
exactly one stdout final result; typed12-field equality, assertion scope/counts/
ordering; physical/summary case, role, seed, status and counter mismatch; authored
optional skips; and retained native-exit/lifecycle/termination failures. Positive
archive fixtures contain real physical `[PASS]` and `EGP_TEST_RESULT` lines.
Negative summaries deliberately retain passing metadata with hash-consistent
physical logs so semantic reparsing, rather than merely hashes, must reject them.

## Parent-owned server invocation

Stage a frozen workspace containing the current helper/callers and this directory.
The source closure is the new suite plus these read-only files:

- `egp-tools/xmake/validation/lifecycle.ps1`
- `egp-tools/check-test-matrix.ps1`
- `egp-tools/run-test-matrix.ps1` (identity only; not executed)
- `egp-tools/run-test.ps1` and `run-readiness.ps1` (identity only; not executed)

Use the verified native Windows tool paths; no PATH assumption:

```powershell
& 'C:/EGPTools/python/python.exe' -I -B `
  'FROZEN_WORKSPACE/egp-validation/tests/quality_tooling/run.py' `
  --workspace 'FROZEN_WORKSPACE' `
  --pwsh 'C:/EGPFull20261206/tools/pwsh-7.4.6/portable/pwsh.exe' `
  --output 'C:/DevBuild/egp/tests/quality-tooling-NEW_SCOPE' `
  --host 'C:/DevBuild/host.json'
```

The output must be NEW. `result.json` records tests/failures/errors/skips, registry
and helper/controller identities, source-stability outcome, PID, and every real
PowerShell command plus stdout/stderr logs. Missing PowerShell/helper/API is an
error, not an authored skip. All synthetic evidence is retained under the owned
output directory. To select a bounded family, add one or more
`--suite physical-streams`, `--suite matrix-physical`, `--suite result-match`,
`--suite archive-qc` arguments. No selection means all registered suites.

Fedora execution is also supported only on build-host WSL2, with the parent
supplying an explicit qualified absolute `--pwsh` path. No local fallback.

For standard discovery on the same eligible server, provide the fixture context:

```powershell
$env:EGP_QUALITY_WORKSPACE = 'FROZEN_WORKSPACE'
$env:EGP_QUALITY_OUTPUT = 'C:/DevBuild/egp/tests/quality-tooling-NEW_DISCOVERY_SCOPE'
$env:EGP_QUALITY_PWSH = 'C:/EGPFull20261206/tools/pwsh-7.4.6/portable/pwsh.exe'
& 'C:/EGPTools/python/python.exe' -B -m unittest discover `
  -s 'FROZEN_WORKSPACE/egp-validation/tests/quality_tooling' -p 'test_*.py' -v
```

Discovery has the same fail-closed host/tool/input checks. The explicit registry
runner additionally emits the aggregated `result.json`. Neither command has been
executed locally by this implementation lane. Parent owns server focused checks.

`--helper-script` and `--qc-script` permit exact frozen predecessor/successor
inputs for before/after evidence. Preserve the scripts' real sibling layout:
PowerShell `$PSScriptRoot` still resolves helper paths. Parent should stage an old
checker at its proper `egp-tools/check-test-matrix.ps1` location in an isolated
workspace, not point an old script in an unrelated reports directory at a missing
helper. A prior predecessor01 tool-path failure is not a regression-test result;
retain it and use the verified PowerShell path for the bounded parent retry.

## Registration boundary and exact follow-up

Existing `egp-tools/test-matrix.json` registers Godot scenario scenes, not offline
Python/PowerShell regressions. It is unchanged. This suite's actual registry is
`egp-validation/tests/quality_tooling/registry.json`, consumed directly by the
permanent runner above. No root xmake/controller/profile/packaging registration
was edited or claimed. Optional aggregation into a root target is a separate
VALIDATION-owned change; direct registry/discovery already reaches these tests.

Required legacy follow-up is outside this lane: VALIDATION must migrate
`egp-tools/xmake/validation/test_matrix_lifecycle.py`,
`MatrixLifecycleTests.fixture()`. It currently fabricates a passing summary while
its physical logs contain cleanup banners only. The positive case needs one
scoped `[PASS]` plus exactly one matching physical `EGP_TEST_RESULT`; the explicit
optional skip needs a physical skipped result with zero assertions and its
nonempty reason. Do not weaken the repaired checker to preserve that false-green
fixture. This file is not modified here.

No producer/cohort schema expansion (VAL-MATRIX-003), remote-subtree changes,
engine/game build, old evidence rewrite or classifier implementation is included.
