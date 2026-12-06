# xmake validation

All targets are explicit and keep generated data under `.egp-data`. The root's default help build does not execute fixtures. Use the selected xmake tool and lane configuration directory from the workspace environment; use `-j1` for this validation lane.

## Native and generator consumers

`xmake build -j1 egp-native-tests` compiles and executes the twelve socket-free native fixtures. `xmake build -j1 egp-validation` also checks all eight readiness registrations and all twenty-one scenario-matrix source scenes. Real game, GPU, network and packaged scenario execution has separate gates.

Configure `--egp_validation_bindings=<xmake-built-gde-csgen.dll>` to test generated typed wrappers, exclusion of engine classes, deterministic output and preservation after core-only/malformed input. `xmake build -j1 egp-validation-bindings` runs that consumer independently of native/runtime tests. Build the producer with `egp-managed-csgen`; validation never silently substitutes an installed generator.

## Prepared runtime checks

The public `egp-validation` runtime callback requires explicit `egp_validation_project`, `egp_validation_editor` and comma-separated `egp_validation_checks`. Prepare and build/import the disposable project through its owning targets first; its path must be under the selected workspace's `.egp-data/tests`. Supply the matching qualified editor/SDK/addon cohort. Only socket-free readiness IDs (`ecs-physics`, `rollback-2d`, `limboai`, `opus`) are accepted here; network, GPU and packaged scenarios keep their separate gates.

`egp_validation_pwsh` selects an explicit PowerShell executable; otherwise the adapter uses `pwsh` on PATH. `egp_validation_runtime_only` defaults to false. Opt in with `=y` only when the authored fixture requires its runtime-only contract; it forwards `-RuntimeOnly` through readiness/run-test and `-- --runtime-only` to the native scene. It is not inferred from Release mode and does not add skips. Use `=n` when clearing a prior opt-in in a reused configuration.

For an already prepared Release LimboAI consumer, use this component-only runtime route with the selected xmake executable and isolated workspace/configuration:

```text
xmake f -P "<workspace>" -F "<workspace>/egp-tools/xmake/validation/xmake.lua" -m release --egp_native_profile=glaze --egp_validation_project="<workspace>/.egp-data/tests/<prepared-release-project>" --egp_validation_editor="<matching-editor>" --egp_validation_checks=limboai --egp_validation_pwsh="<pwsh-executable>" --egp_validation_runtime_only=y --policies=run.autobuild:n
xmake run -P "<workspace>" -F "<workspace>/egp-tools/xmake/validation/xmake.lua" egp-validation
```

For mutable validation receipts in a shared source checkout, configure the existing `egp_generated_root` option to a fresh absolute isolated directory whose final component is `.egp-data`. The adapter also accepts `--generated-root` directly. Build, runtime and bindings callbacks forward the explicit setting; leaving it unset preserves the existing output location. Keep each chosen output with its owner and preserve earlier receipts.

The explicit `run.autobuild:n` policy is required for this prepared runtime-only route: default `xmake run` can otherwise build native fixture dependencies before invoking the callback. The `glaze` native profile loads the unused native fixture graph in this recipe; it does not replace the consumer's matching runtime payload. The runtime callback runs the strict PowerShell readiness/run-test chain without building or importing the project. This component invocation is not a root aggregate/native-build qualification.

Success requires real assertions/completion markers, native exit zero, stable controller/helper/launcher sources, physical engine/stdout/stderr logs, complete verbose cleanup and no engine errors or orphan/unclaimed StringNames. The owned launcher retains root/descendant custody through termination and writes an owned-tree receipt; lifecycle evidence is recorded separately. The adapter's native runtime deadline defaults to 120 seconds with separate bounded cleanup grace. Timeout or forced descendant cleanup is failure, not natural lifecycle acceptance. Retain failed attempts and use fresh evidence paths.

Run Linux builds and runtime checks locally. Run all Windows compilation and headless CPU/import/managed/network/package checks on the explicitly qualified Windows Server build host. Windows desktop/laptop hosts are physical GPU-test-only and receive immutable matching artifacts; no CPU-validation fallback or helper compilation there. Linux runtime acceptance does not establish Windows kernel/consumer acceptance, and neither headless route establishes physical GPU or packaged-runtime acceptance.

## Public optional fixtures

Configure `--egp_validation_optional=gpui|fastnoise2|duckdb`. `egp-validation-optional` builds the existing Worker2 public fixture target, with no duplicate core/fixture compilation definition and no execution. `egp-validation-optional-check` explicitly delegates to `egp-gpui-check`, `egp-fastnoise2-check` or `egp-duckdb-check`.

GPUI uses its native C11 QuickJS/C++20 core/platform contract. Its headless checks run on Linux; Windows window-opening checks remain separately scheduled. DuckDB requires the qualified pinned Windows x64, single-precision SDK. `x64` normalizes to `x86_64`. The public fixture stages its DLL; validation additionally verifies and stages the qualified DLL/license receipt, honors the selected generated root, and rejects corrupted or escaping artifacts. Windows import-link/runtime acceptance is separate from Linux SDK-byte staging. `none` selects no optional fixture.

`native-tests.json` version1 is the native-registration reader contract, including target/source/platform/status/acceptance. `manifest.json` documents the validation target/options/scenario interfaces without parsing obsolete CMake files.

## Compatibility fixture and CI

Configure explicit `--egp_compatibility_editor=<matching editor>` and `--egp_compatibility_references=<offline manifest>`. The shared `egp_editor` option is a fallback only when explicitly configured. The manifest is:

```json
{"version":1,"references":[{"name":"reviewed-reference","path":"/absolute/local/extension_api.json","sha256":"<64 lowercase hex characters>"}]}
```

No reference API is downloaded. Historical releases without supplied local inputs remain unverified. Build with `xmake build -j1 egp-compatibility-test`, then explicitly execute with `xmake run egp-compatibility-test`. Building alone never runs the fixture.

The build directly compiles the unchanged existing compatibility C source as `egp-compatibility-native`. Its interface header is generated by the explicit editor and verified in `.egp-data/cache/godot-api/<editor-sha256>/compatibility-interface`. Library, objects, dependencies, staged projects, generated reference tables and execution evidence live in `.egp-data/build/xmake/<plat>/<arch>/<mode>/compatibility`.

Execution uses a generated empty native Node scene and extension list with the same library entry point/startup callback, in non-editor headless mode. It does not start editor plugins or debugger/IDE listeners. Linux seccomp blocks socket creation, connections and listeners; .NET diagnostics are disabled and user data stays in the scratch evidence directory. Exit zero, `Outcome = SUCCESS`, `COMPATIBILITY TEST FINISHED.` and absence of errors are all required. An engine exit zero with `Outcome = FAILURE` propagates failure. Current implementation is qualified for Linux x86_64; Windows compatibility-C ABI acceptance remains separate. A preserved editor proves engineering compatibility behavior, not new xmake-native editor provenance.
