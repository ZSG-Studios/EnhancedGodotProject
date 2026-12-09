# Building EGP with xmake

Migration is in progress. The root `xmake.lua` composes the native engine,
managed SDK, addon, dependency, platform, remote and validation lanes. A target
that invokes the first-party SCons or CMake graph is still a legacy build.
Read the target's acceptance receipt before replacing an existing build input.

Run commands from the integration workspace root. Use its exact engine,
EGP-GDE, EGP-CPP and vendor revisions together. Missing Git provenance must be
reported; running xmake does not establish published source provenance.

## Toolchain and platform

Use the isolated xmake executable supplied by the platform/bootstrap lane.
Record `xmake --version`, the compiler, Python and `.NET --info` with each build.
The bootstrap receipt supplies its executable path; do not hardcode a host's
installation into source or upgrade global tools during a build.

| Host | Native target | Required graphics | Other tools |
| --- | --- | --- | --- |
| Linux | x86_64 | Vulkan | C/C++ compiler and platform development headers, Python, .NET 11 |
| Windows | x86_64 | Vulkan | x64 Visual Studio developer environment, Windows SDK, Vulkan inputs, Python, .NET 11 |

Linux and Windows share the Vulkan core and Forward+ renderer. macOS support is removed. Windows builds, SDK generation and headless CPU checks run only on the build host; the Windows GPU host consumes immutable server-built artifacts for GPU checks.

CMake, Ninja, Make or another upstream build tool can still be required by a
vendor adapter. This exception applies inside its named third-party source
boundary. It does not permit running first-party `CMakeLists.txt` or SCons
through an xmake wrapper. xmake also does not replace Microsoft compilers,
.NET SDK/MSBuild package semantics, Sphinx or Jekyll.

## Select a lane explicitly

These are shared target names. A missing or incomplete lane must fail clearly;
the target table is an interface map, not evidence that every target has built.
The default target prints workspace help rather than launching all builds.

| Target | Purpose | Owner |
| --- | --- | --- |
| `egp-engine` | Native Mono editor and input-tracked generators | Engine lane |
| `egp-sdk` | Matching managed API, tools and SDK orchestration | Managed lane |
| `egp-base` | Required native/managed addons in isolated output | Addon lane |
| `egp-addon-<module>` | Individual extension, such as `egp-addon-box2d` | Addon lane |
| `egp-native-tests` | Build and execute registered native fixtures | Validation lane |
| `egp-validation` | Validation inventory; runtime only with explicit inputs | Validation lane |
| `egp-project` | Build an explicitly selected managed project consumer | Managed lane |
| `egp-engine-glue` | Generate matching Mono glue in disposable managed source | Managed lane |
| `egp-project-import` | Build and explicitly import the exact scratch consumer; emit runtime receipt | Managed lane |
| `egp-managed-csgen` | Compile the typed C# wrapper generator; no implicit API dump | Managed lane |
| `egp-managed-addons` | Build the required managed addon adapters into an isolated prefix | Managed lane |
| `egp-addon-bindings` | Dump the staged extension API and invoke the compiled wrapper generator | Addon/managed lanes |
| `egp-docs` | Compile documentation with Sphinx | Ecosystem lane |
| `egp-website` | Compile the static website with frozen-lock Bundler/Jekyll | Ecosystem lane |

After bootstrap, use the executable reported by the bootstrap lane in place of
`xmake` below. Shared configuration follows this pattern:

```sh
# Linux shell, from the workspace root
export XMAKE_CONFIGDIR="$PWD/.egp-data/cache/xmake/developer-config"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/developer-global"
xmake f -p linux -a x86_64 -m debug
xmake build -j4 egp-engine
xmake build -j1 egp-sdk
xmake build -j2 egp-base
xmake build -j1 egp-native-tests
```

```powershell
# Windows x64 developer PowerShell, from the isolated workspace root
$env:XMAKE_CONFIGDIR = Join-Path $PWD ".egp-data/cache/xmake/developer-config"
$env:XMAKE_GLOBALDIR = Join-Path $PWD ".egp-data/cache/xmake/developer-global"
xmake f -p windows -a x86_64 -m debug
xmake build -j2 egp-engine
xmake build -j1 egp-sdk
xmake build -j2 egp-base
xmake build -j1 egp-native-tests
```

These full-lane sequences remain pending fresh-build acceptance. Check lane
options with `xmake f --help` before selecting an editor, API dump, project,
SDK package cache, vendor archive or install prefix. Do not reuse undocumented
SCons variables or CMake preset names as xmake options. Debug/release, compiler
ABI, architecture and graphics must agree across the editor, EGP-CPP and addons.
Keep the configuration cache under `.egp-data/cache/xmake` using the platform
lane's configured invocation. Do not allow a fallback `.xmake` or restored
package directory in source. Generated output must stay under `.egp-data`.

The current native fixture graph includes `egp-test-glaze` and
`egp-test-glaze-formats`. It reads pinned Glaze headers directly, compiles EGP's
test sources and runs the resulting binaries through `egp-native-tests`.
This subset does not certify every addon or the engine.

## Validation and installation

Native fixtures, static manifest checks, compilation, headless runtime, visible
GPU output and packaged entrypoint acceptance are separate results. A pass
marker followed by a crash is a failure. Runtime requires an explicit isolated
project, matching editor and selected checks; `egp-validation` must not quietly
launch a live game. The validation lane exposes `egp_validation_project`,
`egp_validation_editor`, `egp_validation_checks` and `egp_validation_bindings`.
Do not infer a successful consumer build from a static manifest check.

The PowerShell runtime helpers accept `-EditorPath` and `-Xmake`. Their build
phase uses xmake `egp-project-import` with a forced rebuild and optional
`-NoRestore`, verifies a fresh input/editor/import receipt, then runs that exact
scratch project. They reject stale receipts, paths outside generated output and
missing assemblies. `-SkipBuild` remains an explicit prepared-project choice.
The default editor is the hash-verified native `egp-editor` bundle (including adjacent GodotSharp), never the bare native targetfile. Build that bundle first; select a preserved engineering editor explicitly with `-EditorPath` when testing a baseline. Helpers isolate
Windows APPDATA and Linux XDG runtime state under generated data. Finish other
managed lane builds before using these helpers: direct xmake builds and runtime
checks must have a single owner for their mutable managed output.

Generate the engine API from the matching editor and key its cache to the editor
binary hash. Preserve binding generator implementation helpers; remove their
SCons runtime dependence. Build a staged addon set before dumping the loaded
extension API and regenerating C# wrappers. Verify that the generated bindings
compile in the nearest affected project consumer.

No default build installs into `egp-project` or a consumer game project. Select an isolated staging
prefix, verify its manifests and runtime dependencies, then obtain the owning
coordinator's activation handoff. Keep licences, notices, managed references and
analyzers with the addon. A consumer project must validate physical copies under its own data
root. An adjacent EGP build is an input, not consumer activation evidence.

Windows laptop runtime stays socket-free, including localhost, unless the
coordinator separately schedules networking. Native compilation via existing
strict-host-verified SSH does not authorize game servers, debugger listeners,
xmake servers or website watch/serve tasks. Linux runtime uses Vulkan.

## Retained managed product metadata

Keep the following contracts while moving their orchestration to xmake:

- Engine Mono `Directory.Build.props`, `Directory.Build.targets`,
  `SdkPackageVersions.props`, solution/project files and package metadata.
- `modules/mono/editor/Godot.NET.Sdk/Godot.NET.Sdk/Sdk/Sdk.props` and
  `Sdk.targets`, source-generator package props and GodotTools package-version
  generation targets. Platform-specific SDK metadata requires the SDK owner's
  review; extension-based deletion is unsafe.
- The project's `.csproj`, `.sln` and `NuGet.Config`, including the matching
  Godot.NET.Sdk version, `net11.0`, addon references and restore-source contract.
- EGP addon bridge/native-host managed `.csproj`, `.props`, analyzers and NuGet
  source metadata; the csgen project; fixture projects and validation targets.

Generated `GeneratedIncludes.props` files are observed generated inputs, not a
reason to erase their generators or product imports. Redirect newly generated
metadata, package caches and compilation intermediates under `.egp-data`.
Avoid stale packages when separate engine builds share an SDK version: use a
fresh restore cache or verify package hashes.

## Vendor boundary and source inventory

The [inventory](inventory.md) lists the first-party graph and metadata families,
the wrapper disposition, third-party exclusions and reference map. EGP-CPP is
an explicitly owned fork lane, so its first-party glue/build orchestration is
reviewed rather than excluded as a generic vendor. Third-party source and native
build definitions stay unchanged, at exact pins, behind reusable xmake adapters.
An essential EGP-owned patch applies only to verified disposable build sources.

`egp-docs` invokes Sphinx directly and `egp-website` invokes Bundler/Jekyll build.
`egp_docs_builder` selects any valid Sphinx Make-mode builder, including help/clean/html/epub/gettext/latex; `egp_docs_werror`
treats Sphinx warnings as errors. `egp_sphinx` and `egp_bundle` select isolated
executables. `egp_docs_source` and `egp_website_source` select explicit source
checkouts. No authored Make/Rake orchestration is invoked. Sphinx PDF builders may invoke third-party tools from generated LaTeX output. These targets do not install packages, serve or deploy.
Existing requirements and Gemfile.lock inputs remain intact. Sphinx full HTML fresh/incremental, dummy and deliberate failure propagation passed. Six isolated builder checks (help/dummy/html/gettext/latex/pseudoxml) also passed. The source Makefile and make.bat were removed at the coordinator checkpoint; [docs build instructions](../../../egp-docs/README.md#build-with-xmake-on-the-build-server) retain options and output mappings.

The docs/website build workflows require manual `egp_workspace_ref` or repository
variable `EGP_WORKSPACE_REF` containing a full 40-character integration commit.
They reject an absent or malformed pin, stage the exact graph, verify the pinned
xmake binary hash, and direct artifacts to the isolated output. Set this input
after the coordinator qualifies an integration revision; do not substitute a
moving branch. Local use does not require a published CI pin. Existing deployment
steps consume the relocated website output; this migration does not execute a
deployment. Watch/serve tasks require separate runtime scope.

## Transition and removal checkpoint

Legacy entrypoints remain until their actual replacement passes fresh native,
generator and affected-consumer checks and the coordinator resolves all incoming
references. Use the [reference map](inventory.md#reference-map) before changing
a caller. Keep runtime/evidence/archival helpers; move only their build calls.
Do not delete files by extension.

Before modifying or removing a legacy file, save its exact bytes, executable
mode and SHA-256 in `.egp-data/archive/xmake-migration/<worker>/` with a manifest.
Recheck that active builds do not use it. Engine legacy build deletion belongs
to the engine lane, addon CMake deletion to the addon lane, and tool wrapper
cleanup to the entrypoint lane after the coordinator checkpoint. Source changes
in other lanes require their owners.

Acceptance records must include exact source receipts, command/cwd/configuration,
versions, input/artifact hashes, expected and observed result, exit code and logs.
Fresh, incremental and deliberate-failure runs must be distinguished. Report
unsupported matrix cases, missing toolchains and untouched references explicitly.
Never use an old SCons/CMake build receipt as xmake replacement acceptance.

Ecosystem outputs follow `.egp-data/build/xmake/<platform>/<arch>/<mode>/docs/<builder>`
and `.../website`, with host/configuration-specific compiler caches under
`.egp-data/cache/xmake`. Older migration-run outputs are retained as evidence.

## CI capability profiles

Linux and Windows workflows each add an explicit xmake Mono editor profile:
`linux-mono-editor` (Vulkan) and `windows-mono-editor` (Vulkan). Both use single
precision and the supported native graph. Linux additionally selects SDK and
source-generator checks; Windows selects SDK compilation and never runs the
source-generator testhost on the laptop. Native identity smoke is `--version`,
not engine runtime acceptance. Historical migration retained the original capability rows,
including their development, compilation database, sanitizer, IDE, template and
platform requirements. Unported requirements fail explicitly; they are not
translated into a reduced successful profile. No action-version pins changed.
Hosted build acceptance still needs a reviewed full integration commit and real
platform runs; declaring a profile or passing a guard is not compiler acceptance.

GitHub Actions are intentionally disabled; do not enable or dispatch workflows.
The historical hosted-qualification interface used
`linux_builds.yml` and `windows_builds.yml` with `egp_ci_scope=supported` and the
reviewed full40hex `egp_workspace_ref`. Linux selects the Mono editor plus separate
compile-only internal-test variant and Debug/Release templates; Windows selects
the Mono editor plus Debug/Release templates. Empty
`egp_internal_cpu_filters` schedules no internal runtime. Ordinary push/PR/merge-group, reusable calls and default dispatch now select
`supported`. Explicit `all` retains every original capability row and fails
usefully for unported requirements; it does not reduce them to passing profiles.
A versioned matrix producer selects rows before job expansion. The original
capability tables are retained in `egp-engine/.github/actions/godot-build/profiles.json`.
Unsupported variants are not qualified by supported scope. macOS is removed, with no Mac build or acceptance gate. Action pins are unchanged.
Production `godot-build` already builds `egp-editor` and its matching SDK: workflows
do not repeat glue/SDK production. Bundle uploads include `bundle-receipt.json`.
Before native production, the CI action invokes `ci_prerequisites.py`: verifies
actual root/current-engine full40hex identities and recursive gitlink status;
checks Linux C++/Wayland tools; provisions only the existing hash-pinned Windows
Mesa NIR archive into integration `.egp-data` (source/generated includes/library
and manifest receipt); and preloads the 72 qualified external SDK packages from `ci-nuget-inputs.json`
using exact HTTPS URLs/SHA256/SHA512/size checks into the generated feed,
and writes generated `.NET11` SDK selection using the unchanged product version
with CI `rollForward=disable` before checking SDK/feed availability. Product
The engine product `global.json` requests stable11.0.100 with `latestPatch`; generated CI `rollForward=disable` prevents selecting
a newer preinstalled SDK for these CI producers. No host bulk Mesa/PIX/Agility install
is used by supported rows. Product metadata retains package restore through the
shared managed backend: generated NuGet.Config clears inherited sources and adds
the generated SDK feed plus nuget.org, with isolated cache and actual restore
identity/sha512 evidence. A preflight/feed reachability check is not a successful
package restore or compiler run. Clean hosted execution still must prove those.
The helper's read-only `verify-artifact --workspace <producer-root> --platform
linux|windows` verifies exact immutable bundle bytes without starting a build or
runtime. Windows configuration, lookup and bundle ABI use canonical xmake `x64`.

The tutorial target `egp-docs-cpp-example` directly compiles the authored example
sources. It requires explicit matching `egp_example_cpp_library` and
`egp_example_cpp_generated` inputs from the qualified `egp-cpp-tutorial` profile,
including Sprite2D and matching ABI definitions. Linux Debug fresh/incremental,
strict shared link, deliberate compiler failure and recovery passed. The addon-only
profile remains insufficient. Standalone `build.sh`/`build.ps1` establish generated
configuration/global caches and source cwd; the entrypoint sets an explicit generated
builddir, dependency/object defaults and disabled compiler caching. All six evaluated
build/output/cache paths stay below workspace `.egp-data`. The tutorial now documents
Linux/Windows selectors, mode-matched receipts, isolated staging and the tested IDE
compilation database command. Windows/Release/runtime remain separate gates.
The old tutorial SConstruct was removed at the approved checkpoint after verified snapshots and Linux compile/link acceptance. Windows/Release/runtime remain separate gates.

## Production website validation

Production needs the documented native `minify`/`gominify` tool in addition to
frozen Bundler/Jekyll. `egp_minify` selects an explicit executable. The adapter
runs unchanged Jekyll plugins in a generated working directory with `_site`
output, since the upstream minification hook resolves that path relative to cwd.
A second explicit native minifier call checks its exit; a plugin shell failure
cannot become a successful build. Jekyll's standard disk-marshaling cache is
disabled because its sanitized cache paths otherwise write below the source;
content validation, asset magic checks and production minification remain active.

Only a complete successful static build replaces the target output. Previous
output is preserved in the generated run directory; failures leave accepted
output intact. Each successful run records a complete SHA256/size/mode manifest
and command receipt under `.egp-data/cache/xmake/website/<platform>/<arch>/<mode>/production/runs/`.
Exact-HEAD production, deliberate minifier failure propagation and recovery have
passed locally; this does not deploy or serve the site. Sparse checkouts require
an explicitly prepared exact-revision source override containing referenced
tracked assets; keep checkout/sparse state unchanged and retain licenses/hashes.

`egp-cpp-tests` is the CPP **compile/link test-extension** target. Its CI action
does not execute the GDScript test suite or claim extension runtime acceptance.

## Opt-in Linux internal engine tests

The separate `linux-mono-internal-tests` CI profile configures
`egp_engine_tests=y`, Linux x86_64 Debug, then builds the existing `egp-engine`
target. It produces `engine-tests/bin/godot-tests` with separate source,
objects/dependencies and per-profile CI configuration. It does not build the
product SDK/bundle or run tests by default. Production profiles explicitly set
`egp_engine_tests=n`; no settings leak into the editor profile. Windows/Release
internal-test profiles remain unsupported.

For a separate local configuration, select an unused generated configuration
cache before configuring the test variant:

```sh
export XMAKE_CONFIGDIR="$PWD/.egp-data/cache/xmake/internal-tests-config"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/internal-tests-global"
xmake f -p linux -a x86_64 -m debug --egp_engine_tests=y
xmake build -j4 egp-engine
```

Runtime requires an explicit `egp_internal_cpu_filters` workflow input; empty
keeps CI compile-only. The authored helper
`egp-tools/xmake/docs/internal_cpu.py` permits only explicit comma-separated
subsets of `[Vector2]*,[AABB]*,[Math]*`. It requires Linux libseccomp, first
proves inherited socket creation is denied, then runs with dummy rendering from
the matching generated source directory. It creates isolated XDG parents,
requires nonzero case/assertion summaries and clean successful exit, and keeps
full evidence in a new generated directory. No report-directory runner, default
full suite, editor import, game/scene/GPU run or Windows testhost is used.
Native `ci.py --run` is rejected; native build never schedules runtime implicitly.

The selected preserved-binary check passed112 cases/763 assertions, with1281
registered cases unrun. This is scoped CPU evidence, not full-suite or hosted CI
acceptance. CI still requires the reviewed exact integration ref and real runner
build. Existing unsupported legacy feature rows remain visible and fail their
explicit guards; they are not silently replaced by this narrower profile.

## Linux entrypoint cleanup and binding compatibility command

The obsolete `egp-tools/build-linux.sh` and `build-addons-linux.sh` were removed
after the explicit Linux engine/SDK/final-base checkpoint and byte/mode snapshots.
Use the native/SDK/editor/base xmake targets above. The later bounded finish-now checkpoint also retired obsolete Windows wrapper
names; actual Windows qualification remains separate.

`egp-tools/gen-csharp-bindings.bat` remains a thin selector for authored
`xmake/docs/bindings_entry.py`, which configures and builds `egp-addon-bindings`.
It neither invokes dotnet/engine/compiler directly nor copies live addons. The
only output is `<generated-prefix>/addons/gde_shared/csharp/GdeGenerated.cs`.
The optional legacy output argument must name that generated layout under
`.egp-data`; live `egp-project` destinations and redirected/symlink escapes fail.
`--prefix`, `--data-root` (a selected nested `.egp-data`), `--editor`, `--mode`
and `--xmake` select explicit qualified inputs; `--plan` prints calls without
building. A missing matching editor uses the normal product graph bundle;
an explicit preserved editor is an engineering input for this binding target.
The wrapper does not activate or modify any EGP or consumer game. Coordinate one writer
for the selected generated namespace; Windows CMD execution remains unqualified
by the Linux routing tests. External GDE docs that formerly described live
output must be updated by their owning writer.

Production Mono CI now builds `egp-editor`, verifies every immutable bundle
artifact/hash plus matching GodotSharp API/tools, and exports that bundle editor
for API/CPP consumers. Uploads preserve the complete `bin/` tree. SDK/glue/test
producer calls use graph defaults and reject `egp_editor` overrides; fresh
per-invocation configuration prevents stale override reuse. The Linux internal
test profile instead builds `egp-engine`/godot-tests and uploads only its separate
variant `bin/`; runtime remains explicit, selected and socket-blocked. An absent,
baseline, corrupt or escaping product bundle fails with no bare-native fallback.
Both artifact routes have plan/guard receipts; hosted builds remain pin/platform
gated.

Engine build-change metadata recognizes xmake.lua, xmake/** (including JSON),
Python/Lua generators and build-only CI metadata. CODEOWNERS assigns recursive
xmake/tests ownership and preserves retained-source owner memberships. The
finish-now checkpoint retired only obsolete declarative-file owner/lint rules.
Precommit repository/dependency pins stay unchanged: the exact pinned SCons
dependency is still needed for retained TYPE_CHECKING stubs and is not an
orchestration invocation. No type-stub file is removed by extension.

## Completed engine graph retirement

The bounded finish-now checkpoint removed exact191 first-party engine graph
files (root SConstruct +190 SCsub), plus the separately xmake-qualified
compatibility fixture SConstruct. Current bytes/modes were verified against
fresh reversible snapshots, and all191 matched the earlier owner manifest.
No generator/config/helper, .NET project/props/targets, vendor source/build input
or pin was deleted. Linux/Windows generator descriptions still resolve157jobs
under a NoSCons import guard with all retired files absent; root configure/help
pass without a heavy rebuild.

Old `build-editor.bat`, `build-windows.ps1`, `build-gde.bat` and
`build-gdext.bat` entrypoints were also removed; no obsolete compatibility shim
is retained just for stale documentation. Use canonical root xmake targets:
`egp-editor` for editor+matching SDK, `egp-sdk` for SDK orchestration,
`egp-base` for the required complete addon composition, or named native/managed
targets. The historical `build-glue.bat` SDK product interface is a thin
`ci.py target --target egp-sdk` selector, not a direct build script invocation;
set the isolated EGP_XMAKE_EXECUTABLE or pass --xmake. Product IDE compiler hooks
and pinned type-stub dependencies remain intact.

Obsolete graph-only CODEOWNERS/change-filter/precommit patterns were retired;
remaining source owner memberships/pins and typing stubs stay intact. Historical
provenance labels and unused retained helper callbacks may still name SCsub or
SCons; they are not xmake execution dependencies. In particular, the independent
generator methods alias is its own support module, not legacy detect_modules.

The historical graph-removal checkpoint did not qualify its Windows/unsupported
variants, post-upstream source binaries, game/GPU or networking. Its e588/e832/consumer
payloads and receipts remain historical evidence, not current acceptance. Current
Linux/Windows source, GPU and packaged gates require their named candidate;
macOS is removed and has no acceptance gate. Never invoke a retired first-party graph through an
adapter; vendor-native builders remain allowed only inside their exact upstream
boundaries.

## Released Mono template CI

Supported defaults additionally compile Linux/Windows Mono `template_debug` in
Debug and `template_release` in Release. Explicit `*-mono-template-debug|release`
profiles configure `egp_engine_target`; they build `egp-engine`, plus the separate
`egp-engine-console` on Windows. They do not build editor/SDK targets or run a
template as an editor smoke. Native variant outputs use `engine-template-debug`
and `engine-template-release`, with canonical Windows x64. Artifact verification
requires the proper variant/mode, authored source snapshot, template/console
hashes and `template-receipt.json`; editor bundles never substitute for templates.
Compile evidence and runtime/export qualification remain separate.

Linux-only receipt-bound cross-export consumes released physical editor/SDK,
Windows template+console, scratch project/addon files, exact .NET executable,
complete offline NuGet archive manifest and redistribution notices. Export plan
and execute targets have no engine/SDK producer dependencies. Transport preparation
must preserve the original source identity and per-file hashes; no request from
synthetic guard fixtures may be executed. Publication preparation retains tested
LiteNet2.1.5/published aa6d03 pin; local f5 checkout is unchanged.

### Hosted receipt-only cross-export

`mono_export.yml` is Linux-only and explicitly dispatched. Supply a reviewed
integration40hex, released input-artifact run ID/name, exact SHA256 of the contained
`export-inputs.zip`, and `action=plan|execute` (default plan). No Windows editor
import/export or automatic engine/SDK rebuild occurs. The ZIP transport is a CI
adapter; the released packaging `export.py` request contract remains authoritative.

`inputs.json` inside the ZIP declares `schema=1`, `synthetic=false`,
`state="RELEASED_EXPORT_INPUTS"`, `request` and `files:[{path,sha256,mode}]`.
Modes are decimal420 (0644) or493 (0755). Request artifact `path` fields,
`project.root`, `nuget_feed` and notice paths are ZIP-relative; all source/variant,
per-file, SDK-receipt, template/console, .NET and package hashes are unchanged.
The adapter materializes immutable physical inputs below integration `.egp-data`,
sets an isolated `data_root` and validates the original request before invoking
only `egp-export-plan|execute`. ZIP and complete per-file manifests must match;
extra/missing/linked/escaping files and changed existing inputs fail. A synthetic
or unreleased transport may be planned and is rejected for execution.

The releasing owner must include all adjacent matching GodotSharp files, the
complete runnable Linux .NET SDK tree, prepared scratch project/addons, exact
Windows templates/console, complete offline NuGet feed (including win-x64 publish
runtime packages) and license inputs. The earlier72SDK-package provisioning list
is not an export/runtime feed closure. Real export still must pass its actual
consumer-build/import/publish/package checks; a plan or compile alone is not
export/runtime acceptance. Evidence survives failure; package upload occurs only
when actually produced. No real input release, upload or dispatch is implied by
these workflow declarations.
