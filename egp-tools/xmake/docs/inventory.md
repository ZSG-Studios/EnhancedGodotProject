# First-party build inventory and reference map

This map covers the integration checkout, engine/editor/Mono SDK, EGP-GDE and
EGP-CPP, shared tools, production project, validation overlays, documentation,
website and their visible CI. It distinguishes authored orchestration from
compiler/package metadata, external ecosystem tools and vendored source. Local
archives, cached packages, exported addon binaries and historical public staging
copies are not first-party source targets. A missing checkout/provenance cannot
be treated as a verified dependency pin.

## Historical migration build families

The numbered-worker ownership and checkpoint receipts below document the earlier migration, not current dispatch or platform acceptance. Current supported targets are Linux x86_64 and Windows x64 with common Vulkan/Forward+; macOS is removed. Current ownership is recorded in the coordination board.

| Source family | Legacy inputs/calls | Migration boundary and owner |
| --- | --- | --- |
| Root integration | `dev-env.sh`, root entrypoints/docs, module wiring | Coordinator; root `xmake.lua` includes lane graphs |
| Engine native | `egp-engine/SConstruct`, first-party `SCsub`, `methods.py`, platform/module generator/config helpers, `misc` scripts | Worker1 owns replacement graph; Worker6 removed exact191 graphs at finish-now checkpoint, plus separately qualified compatibility graph; helpers retained |
| Engine managed | Retired exact Mono `build_assemblies.py`, `mono_configure.py` and empty `build_scripts/__init__.py` after matching native1bf6603f SDK/bundle acceptance and caller verification | Worker 4 completed bounded retirement; `egp-engine-glue` / `egp-sdk` / `egp-editor` own orchestration; .NET compiler, shipped SDK/package metadata and IDE contracts retained |
| Engine CI | Linux/Windows workflows (historical Mac workflow removed), composite build/dependency/cache/compat actions, `.github/changed_files.yml`, pre-commit SCons dependency | Worker 6 owns assigned workflows/actions plus changed-files/CODEOWNERS/precommit build metadata; existing owner memberships/pins/type stubs retained |
| EGP-GDE common | `cmake/gde.cmake`, shared presets and helper `.cmake` files | Worker 2; replace native graph and generate a source-of-truth test manifest |
| EGP modules | `CMakeLists.txt`/`CMakePresets.json` in box2d, box3d, boxln-compat, duckdb, fastnoise2, friflo-ecs, glaze, gpui, limboai, litenet, opus; managed friflo-ln-compat project | Worker 2 native graph; Worker 4 managed orchestration; module sources/manifests remain |
| EGP-CPP fork | `godot-cpp/SConstruct`, CMake files, tools/generators and test build definitions | Worker 2, with pinned fork provenance; not a blanket vendor exclusion |
| Managed tools | `egp-tools/gde-csgen/*.csproj`, binding dump/generator wrapper | Worker 4 target interface; Worker 6 wrapper call-site after acceptance |
| Production project | `egp-project.csproj`, solution, NuGet source, addon reference `.props` and required addon reference guard (product metadata retained) | Worker 4 orchestration/consumer metadata; no game features |
| Validation | Native fixtures, staged project overlays, swarm project, project-overlay `ValidationOnly.targets`, readiness/matrix runners | Worker 3 fixtures/runtime target; Worker 6 named runtime helper build call-sites; keep platform/socket gates |
| Documentation | `egp-docs/Makefile`, `make.bat`, Sphinx config/requirements, CI `make` calls, tutorial sample build systems | External Sphinx compiler retained; source Makefile/make.bat removed at accepted coordinator checkpoint; `egp-docs` uses Sphinx Make-mode directly, not authored Make; tutorial Linux Debug direct compile/link accepted; tutorial SConstruct removed at approved checkpoint after snapshot recheck, Windows/runtime separate |
| Engine reference | `egp-engine/doc/Makefile`: rst/xml-check/doxygen/rstjs | Makefile retired after XML/RST/Doxygen real-tool acceptance; `egp-engine-doc-*` directly calls retained generators/external tools under selected generated root; rstjs explicitly unsupported (removed web) |
| FBX converter | `egp-tools/fbx2gltf` authored first-party tooling | Worker2 owns real xmake port; not a vendor/reference-checkout exemption |
| Website | `build.sh`, `build-and-watch.sh`, `build-and-serve.sh`, Gemfile/lock, Jekyll configs and CI build actions | External Bundler/Jekyll retained; `egp-website` exposes frozen-lock static builds; no theme/vendor changes or deployment |

## Tool wrapper disposition

These are candidates and retained helpers, not a deletion manifest approval.
All current root tool wrappers were snapshotted with their original bytes and
mode before any owned edits. Runtime/helper retention does not waive migration
of embedded build orchestration.

| `egp-tools/` file(s) | Disposition | Replacement dependency |
| --- | --- | --- |
| `build-editor.bat`, `build-windows.ps1` | Removed at bounded finish-now checkpoint with byte/mode snapshots | Canonical root egp-editor/egp-engine/egp-sdk; actual Windows acceptance remains open |
| `build-linux.sh` | Removed at approved Linux engine/SDK checkpoint, exact snapshot verified | Direct `egp-engine`/`egp-sdk`/`egp-editor`; source/generated roots remain explicit |
| `build-glue.bat` | Retained thin product SDK selector | Routes ci.py target egp-sdk to generated output; no direct build_assemblies.py/legacy/live bin writes |
| `build-gde.bat`, `build-gdext.bat` | Removed at bounded finish-now checkpoint; no compatibility shim retained | Direct root egp-base/egp-addon-* and managed targets; Windows actual qualification remains separate |
| `build-addons-linux.sh` | Removed at approved final Linux base checkpoint, exact snapshot verified | `egp-base` / individual `egp-addon-*`, bindings and physical consumer accepted separately |
| `gen-csharp-bindings.bat` | Retained thin generated-only xmake router | `egp-addon-bindings` produces generated prefix/addons/gde_shared/csharp/GdeGenerated.cs; rejects live project/output, no direct dotnet/editor/compiler; Windows command execution remains separate |
| `run-test.ps1`, `run-readiness.ps1`, `run-test-matrix.ps1` | Retain runtime checks; replace embedded `dotnet build` | `egp-project` with explicit project, no-incremental and no-restore semantics and failure propagation |
| `check-gde-project-completeness.ps1`, `export-gde-coverage-triage.ps1` | Retain evidence reports; replace CMake registration parsing | Shared test manifest agreed by native/addon and validation owners |
| `run-test.bat` | Retain runtime launcher | Caller still resolves migrated PowerShell runtime helper |
| `resolve-test-project.ps1`, `stage-validation-project.ps1`, `stage-test-level-index.ps1`, `initialize-gde-import.ps1` | Retain staging/import/resource resolution | No implicit compilation or live install; verify before any later cleanup |
| `check-gde-coverage.ps1`, `check-gde-managed-pe-evidence.ps1`, `check-test-matrix.ps1` | Retain evidence/QC tools | Their schemas/evidence are not build systems |
| `export-gde-api-inventory.ps1`, `export-test-package.ps1` | Retain API/export helpers | Explicit matching editor/project/packaged context; do not conflate export with build acceptance |
| `dumpbin.bat`, `archive-generated-data.ps1` | Retain inspection/recovery tools | No blanket extension deletion; preserve recovery state |

## Third-party exceptions

The following boundaries contain upstream implementation and build files; do not
modify, reformat, delete or advance pins while changing first-party orchestration.
Keep licences and required attribution. xmake adapters configure isolated output
trees and record exact inputs, options and artifacts.

| Boundary | Upstream tool/build inputs to preserve |
| --- | --- |
| `egp-engine/thirdparty/` | Bundled native sources and their upstream build metadata; engine-owned integration outside this directory is Worker 1 scope |
| `gde-box2d/box2d`, `gde-box3d/box3d` | Physics CMake and supporting source; owned snapshot patches only in verified disposable build trees |
| `gde-fastnoise2/FastNoise2` | CMake and nested dependency recipe inputs; preserve exact FastSIMD pin/cache contract |
| `gde-glaze/glaze` | Header source, CMake, upstream tests/examples |
| `gde-opus/opus` | CMake/Make/Meson/Autotools and upstream tests |
| `gde-limboai/limboai` | Upstream SCons/CMake and generation helpers; EGP `gde-limboai` wrapper remains first-party |
| `gde-gpui/gpui-kit-cpp`, `gpui-kit-cpp-dist` | Upstream library/distribution inputs and Rust/native toolchain metadata |
| `gde-friflo-ecs/Friflo.Engine.ECS` | Upstream managed projects/package metadata; first-party managed host remains in EGP scope |
| `gde-litenet/LiteNetLib`, `LiteEntitySystem` | Upstream managed/native projects and source; EGP packaging/host remains in EGP scope |
| DuckDB pinned archive/SDK recipe | Verified archive source and hash; EGP `gde-duckdb` native graph remains first-party |
| `egp-tools/python`, `references` | Bundled tool distributions/reference checkouts; not migration source or a reason to copy their build systems |

GDE-relative paths above are under `egp-gde/`. Reference exclusion is an inventory
classification, not a verified Git pin receipt. Worker 5 owns adapter provenance
and Worker 8 checks it independently.

## Reference map

| Incoming caller/reference | Dependency that must be resolved before removal |
| --- | --- |
| Root `AGENTS.md` Windows instructions, root/developer docs | Coordinator/MAIN ownership; updated command guidance after replacement acceptance |
| `egp-gde/README.md` and module READMEs | CMake layout/presets, `build-gde`, `build-gdext`, `gen-csharp-bindings`, CTest examples; route edits to addon/coordinator owner |
| `egp-project/egp-project.csproj` `CheckBaseAddonReferences` error | Replace obsolete wrapper hint through managed owner; keep required addon-reference guard |
| Retired build-gde/build-gdext wrapper names | No executable wrapper remains; source docs must name root xmake targets and explicit generated activation |
| Runtime helper → explicit managed build → engine invocation | Preserve project staging, no-restore choice, no-incremental build, log paths, exit checks, success markers and socket restrictions |
| `check-gde-project-completeness.ps1` CMake scan | Now consumes version1 `validation/native-tests.json`; registered native tests stay visible even when unsupported/pending |
| `export-gde-coverage-triage.ps1` CMake scan | Now consumes shared manifest, preserving module/source/target/platform/status/provenance; no filename inference |
| Engine platform workflows → local `godot-build`, `godot-deps`, cache actions | Exact workspace/engine staging; production selects egp-editor and verifies bundled editor+GodotSharp hashes; internal tests keep separate godot-tests; matrix capabilities retained |
| Engine Linux workflow → `godot-cpp-build`, compatibility action, Mono scripts and `dotnet test` | Pin EGP-CPP, move first-party test/managed orchestration to xmake; contextual API compatibility coverage remains separately owned |
| Engine `changed_files.yml`, `.pre-commit-config.yaml` and docs/misc scripts | Recognize `.lua` graph inputs, remove obsolete SCons dependencies after generator migration; filter/CODEOWNERS/precommit metadata now assigned to Worker6; obsolete engine graph ownership/lint patterns retired; pinned SCons typing dependency remains for retained helper stubs |
| Docs CI `ci.yml` and `build_offline_docs.yml` | Now call `egp-docs` directly, preserve dummy/html/epub builders, require exact `egp_workspace_ref`, relocate output; GitHub execution remains pending pin |
| Website `build-website.yml` / `build-pr.yml` → external build action | Now call `egp-website` with exact graph pin and frozen dependency cache; preserve deploy step except relocated artifact path; no workflow executed |

The machine-readable scan is kept locally under
`.egp-data/logs/xmake-migration/EGP-WORKER-6/`: `inventory.json`,
`inventory.tsv`, `references.txt`, and the reproducible `inventory.py` scanner.
It records source hashes, modes and exact reference lines, including hidden CI.
It skips cached/generated/vendor trees and retains historical/documentation
mentions for contextual review. A nonzero reference count is not automatically
an executable legacy call. A zero count alone cannot prove a migration complete.
Rerun after lane integration; concurrent graph edits can change counts.
