# xmake validation

Current engine consumers support Windows x64 and Linux x86_64 only. Graphical
execution uses `--rendering-method forward_plus --rendering-driver vulkan`;
CPU-only editor invocations use
`--headless --rendering-method dummy --rendering-driver dummy`. Dummy results
do not establish GPU acceptance; historical evidence keeps its original scope.

All targets are explicit and keep generated data under `.egp-data`. The root's default help build does not execute fixtures. Run the build and headless examples below on the owning build-host platform with its selected xmake tool and isolated lane configuration directory. From the developer workstation, source `dev-env.sh` for server dispatch; do not invoke a local compiler or headless product-test fallback. New managed consumers require the matching Godot 4.8 Mono editor, .NET 11 SDK/runtime and qualified addon cohort. Select only the assigned fixture or frozen aggregate.

## Native and generator consumers

For a native change, build only its target, for example `xmake build egp-test-opus`, then run `xmake run -w /absolute/path/to/owned/scratch egp-test-opus` using an existing, writable scratch directory. The aggregate is for a frozen candidate or a regression across fixtures.

`xmake build egp-native-tests` compiles and executes the three socket-free native fixtures (Opus, Glaze, and Glaze formats). `xmake build egp-validation` also checks all eight readiness registrations and the scenario-matrix source scenes. Real game, GPU, network and packaged scenario execution has separate gates.

`validate.py` reports each of its parts (catalog, bindings, runtime) as PASS, FAIL or NOT RUN with the reason, and passes only when every part named by `--require` ran and passed; a required part that did not run fails the result by name. Called directly, it requires all three. The xmake targets name their own scope: `egp-validation` builds require the catalog, plus bindings when `--egp_validation_bindings` is configured; its runtime run requires catalog and runtime (plus bindings when configured); `egp-validation-bindings` requires catalog and bindings. The scenario-matrix cases are run by gate R6-matrix, not by `validate.py`.

Configure `--egp_validation_bindings=<xmake-built-gde-csgen.dll>` to test generated typed wrappers, exclusion of engine classes, deterministic output and preservation after core-only/malformed input. `xmake build egp-validation-bindings` runs that consumer independently of native/runtime tests. Build the producer with `egp-managed-csgen`; validation never silently substitutes an installed generator.

## Prepared runtime checks

The public `egp-validation` runtime callback requires explicit `egp_validation_project`, `egp_validation_editor` and comma-separated `egp_validation_checks`. Prepare and build/import the disposable project through its owning targets first; its path must be under the selected workspace's `.egp-data/tests`. Supply the matching qualified editor/SDK/addon cohort. Only socket-free readiness IDs (`ecs-physics`, `rollback-2d`, `limboai`, `opus`) are accepted here; network, GPU and packaged scenarios keep their separate gates.

`egp_validation_pwsh` selects an explicit PowerShell executable; otherwise the adapter uses `pwsh` on PATH. `egp_validation_runtime_only` defaults to false. Opt in with `=y` only when the authored fixture requires its runtime-only contract; it forwards `-RuntimeOnly` through readiness/run-test and `-- --runtime-only` to the native scene. It is not inferred from Release mode and does not add skips. Use `=n` when clearing a prior opt-in in a reused configuration.

For an already prepared Release LimboAI consumer, use this component-only runtime route with the selected xmake executable and isolated workspace/configuration:

```text
xmake f -P "<workspace>" -F "<workspace>/egp-tools/xmake/validation/xmake.lua" -m release --egp_native_profile=glaze --egp_validation_project="<workspace>/.egp-data/tests/<prepared-release-project>" --egp_validation_editor="<matching-editor>" --egp_validation_checks=limboai --egp_validation_pwsh="<pwsh-executable>" --egp_validation_runtime_only=y --policies=run.autobuild:n
xmake run -P "<workspace>" -F "<workspace>/egp-tools/xmake/validation/xmake.lua" egp-validation
```

The explicit `run.autobuild:n` policy is required for this prepared runtime-only route: default `xmake run` can otherwise build native fixture dependencies before invoking the callback. The `glaze` native profile loads the unused native fixture graph in this recipe; it does not replace the consumer's matching runtime payload. The runtime callback runs the strict PowerShell readiness/run-test chain without building or importing the project. This component invocation is not a root aggregate/native-build qualification.

Success requires real assertions/completion markers, native exit zero, stable controller/helper/launcher sources, physical engine/stdout/stderr logs, complete verbose cleanup and no engine errors or orphan/unclaimed StringNames. The owned launcher retains root/descendant custody through termination and writes an owned-tree receipt; lifecycle evidence is recorded separately. The adapter's native runtime deadline defaults to 120 seconds with separate bounded cleanup grace. Timeout or forced descendant cleanup is failure, not natural lifecycle acceptance. Retain failed attempts and use fresh evidence paths.

Run all Linux compilation and headless CPU/import/managed/network/package checks in the build server's Fedora container, and the Windows equivalents in its Windows container. Physical GPU checks run only on a GPU host with the assigned guards and immutable matching artifacts. GPU hosts do not provide a CPU-validation fallback or helper compilation. Linux runtime acceptance does not establish Windows kernel/consumer acceptance, and neither headless route establishes physical GPU or packaged-runtime acceptance.

## Owned generated-root receipts

The canonical root already declares `egp_generated_root`; there is no new validation-specific config key. When that existing option is explicitly set, all three validation callbacks (catalog/bindings build, runtime run, and independent bindings build) forward it as `validate.py --generated-root`. The directory must follow the existing absolute isolated `.egp-data` contract. Mutable validation scratch and `receipt.json` stay at `<generated-root>/tests/xmake-migration/worker-3/validation`; when the option is absent, the legacy `<workspace>/.egp-data/tests/xmake-migration/worker-3/validation` default is unchanged. An owned generated root leaves an existing legacy worker-3 receipt untouched.

For the canonical root route, use the selected tool and an isolated xmake configuration directory, with the already declared option and prepared consumer:

```text
xmake f -P "<canonical-workspace>" -m release --egp_generated_root="<owned-run>/.egp-data" --egp_validation_project="<canonical-workspace>/.egp-data/tests/<prepared-release-project>" --egp_validation_editor="<matching-editor>" --egp_validation_checks=limboai --egp_validation_pwsh="<pwsh-executable>" --egp_validation_runtime_only=y --policies=run.autobuild:n
xmake run -P "<canonical-workspace>" egp-validation
```

This root route retains the existing prepared-project eligibility guard and does not launch builds or change source/catalog/assertion contracts. The component-only example above remains valid without the root's explicit generated-root option.

## Canonical private entrypoint compatibility

The canonical `run-test.ps1` retains `#Requires -Version 7.2`. Both canonical PowerShell runners retain the validated `-RuntimeNamespace` build option and forward it through `build-runtime-project.ps1`; it isolates generated build/import outputs and does not change the published prepared-runtime xmake options. Supplying `-SkipBuild` uses the already prepared project without creating another build namespace.

Direct canonical `run-test.ps1` and `run-readiness.ps1` calls have a bounded `-TimeoutSeconds 120` default (explicit range 1–86400). The selected Python owned launcher enforces that native deadline and its bounded cleanup grace; PowerShell waits for that single owner rather than adding a second native tree-kill controller. `-RuntimeOnly` and explicit `-Python` remain supported. A caller's exact `-LogPath` identifies the native engine log, companion stdout/stderr logs, owned-tree receipt and lifecycle receipt; existing evidence is never overwritten.

## Public optional fixtures

Configure `--egp_validation_optional=fastnoise2`. `egp-validation-optional` builds the existing Worker2 public fixture target, with no duplicate core/fixture compilation definition and no execution. `egp-validation-optional-check` explicitly delegates to `egp-fastnoise2-check`.

`x64` normalizes to `x86_64`. `none` selects no optional fixture.

`native-tests.json` version1 is the native-registration reader contract, including target/source/platform/status/acceptance. `manifest.json` documents the validation target/options/scenario interfaces without parsing obsolete CMake files.

## Compatibility fixture and CI

Configure explicit `--egp_compatibility_editor=<matching editor>` and `--egp_compatibility_references=<offline manifest>`. The shared `egp_editor` option is a fallback only when explicitly configured. The manifest is:

```json
{"version":1,"references":[{"name":"reviewed-reference","path":"/absolute/local/extension_api.json","sha256":"<64 lowercase hex characters>"}]}
```

No reference API is downloaded. Historical releases without supplied local inputs remain unverified. Build with `xmake build egp-compatibility-test`, then explicitly execute with `xmake run egp-compatibility-test`. Building alone never runs the fixture.

The build directly compiles the unchanged existing compatibility C source as `egp-compatibility-native`. Its interface header is generated by the explicit editor and verified in `.egp-data/cache/godot-api/<editor-sha256>/compatibility-interface`. Library, objects, dependencies, staged projects, generated reference tables and execution evidence live in `.egp-data/build/xmake/<plat>/<arch>/<mode>/compatibility`.

Execution uses a generated empty native Node scene and extension list with the same library entry point/startup callback, in non-editor headless mode. It does not start editor plugins or debugger/IDE listeners. Linux seccomp blocks socket creation, connections and listeners; .NET diagnostics are disabled and user data stays in the scratch evidence directory. Exit zero, `Outcome = SUCCESS`, `COMPATIBILITY TEST FINISHED.` and absence of errors are all required. An engine exit zero with `Outcome = FAILURE` propagates failure. Current implementation is qualified for Linux x86_64; Windows compatibility-C ABI acceptance remains separate. A preserved editor proves engineering compatibility behavior, not new xmake-native editor provenance.
