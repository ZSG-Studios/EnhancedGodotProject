# EGP · Embedded services source audit and removal plan

Draft 11 · Static review of EnhancedGodotProject · 26 December 2026 · [Master plan](EGP-Master-Plan.md) · [Technical specification](EGP-Technical-Specification.md)

**Use this alongside the [shader package specification](EGP-Shader-Packs.md).** Section 9 traces the shader pipeline from editor input to Vulkan.

**Scope.** This document identifies ownership conflicts, the consumers that make removals risky and the evidence required to retire old code. No repository edits, builds, editor launches, library installations or deletions are part of this review. Source evidence establishes where to work. It cannot establish runtime parity.

## 1 · Decision summary

1. **Build EGP features into the engine.** The current first-party addon build creates shared libraries and managed wrapper payloads. Replace their registration, installation and discovery paths. A native service must start without any extension descriptors or extension library initialization.
2. **Retire duplicate gameplay authority.** One C++ World owns the ECS, gameplay hierarchy, fixed-step scheduling, saves, streaming, replication and prediction. Route bodies through Jolt. Move consumers before removing the old paths.
3. **Keep shared infrastructure with surviving callers.** Editor and viewport services still use Node. Keep Controls operational while each UI workload qualifies, then finish the entire editor conversion before public launch. Debug tools still use TCP. glTF still calls the engine JSON API. Track each caller before removing a backend.
4. **Close every installation path.** A module can reappear through project scanning, the resource loader, export plugins, generated source, a prebuilt input, copied demo assets or old installers. Validate an upgrade from a used installation as well as a fresh install.
5. **Require evidence for “better.”** API overlap earns a comparison. A performance claim requires equal inputs, matched quality, representative hardware and a measurement. Different seeded terrain, altered save contents or loss of accessibility are material differences.

6. **New project formats only.** Rebuild the owned scenarios against the EGP format and public API once. Give incompatible legacy data an explicit rejection path. A conversion receipt records the test case that replaced an old consumer. It never requires a Godot scene importer, a legacy seed compatibility mode or hidden script execution.
7. **Separate development tools from published content.** Add an explicitly trusted native C++ extension manager only to the editor. Keep first-party services built in. No game or addon loader can resolve a tool or supply gameplay API changes. Verify this independently of removal of GDExtension (§5, C5).

## 2 · Audited inputs

The workspace at review was the `EnhancedGodotProject` repository root. The paths below are relative to the named repository. Use the revision column for reproducible line numbers. Check current revisions again before implementation.

| Scope | Git tree reviewed | Notes |
|---|---|---|
| R · integration root | `10aa1924ad219848b57e6eea74eedcb85095c432` | Includes egp-project, egp-tools and egp-validation. Local contributor instructions and a shader-cache test had independent working changes. |
| E · egp-engine | `65e26adf6eca811a2ba42346f2630131afc8c92e` | Root records `92284c3851e740913ad5eb8b18bb4258e0e6631d`. |
| G · egp-gde | `697ccc159fa2074e4ef0cc161e1ea1986589aab0` | Root records `4da6983edb9034d6767b728612aec139df46df9e`. |
| L · LimboAI source | `fb3ff803e97c0f0fd49f57c9b7ffb1f949f2c048` | Checked the selected vendor source for native-module integration. |

No pin changes are implied. The combined checkout is not a single released build. Before N0, record the intended root and child commits together and reconcile the old Mono, Friflo, LiteNet and external addon instructions with the selected architecture. Preserve independent work. Earlier test receipts cannot qualify this combination.

### Later source check and drift

The earlier R, E and G revisions remain the basis of the original line references below. A second static review used the immutable trees in this table. R-new, E-new and G-new below name **sources**. Removal steps R0–R6 in §7 describe **work**.

| Repository | Later source checked | Integration status |
|---|---|---|
| Root R-new | `476bac5d01a59cafa36aae1d14ed1247bfe541cb` | Still records engine `92284c3851e740913ad5eb8b18bb4258e0e6631d` and GDE `4da6983edb9034d6767b728612aec139df46df9e`. |
| Engine E-new | `b4965cd94770afcce4220e6ac74649752b58fb24` | Read independently. Vendor revisions, CSG, image transforms, Mono tools and other module files changed since E. |
| GDE G-new | `e1002b81cb30532a1c82578c95a908f4df1e7415` | Read independently. FastNoise2 notices and the LiteNetLib comparison input changed. |

**N0 decision.** Use the source combination selected below as the proposed baseline. The root’s recorded children do not satisfy its build inputs. The candidate is verified at the source level only. N0 stays open until an isolated integration revision, a complete dependency record and baseline behavior evidence exist. Preserve unrelated work. The selected pair also leaves a stale path in the validation registry. Correct the registry in the integration revision before claiming the baseline can be exercised. See §11.

**Rechecked scope.** Tracked paths at these revisions under engine, GDE, project, tools and validation still total 450 C# and 39 C# project files, excluding nested repositories. The E-new graph still selects 46 editor, 42 debug template and 41 release template module candidates. Only the three legacy profiles appear in `xmake/target_profiles.json`. R-new has one project and 46 validation `.tscn` files plus the validation fixture `project-overlay/tests/addon_contracts/limbo_plan.tres`. Map the 47 scene inputs individually to a replacement behavior or retirement record. Recreate the AI fixture in the EGP schema. These are path counts and static observations. None proves linked or executable coverage.

**Revision-sensitive inputs.** These short IDs are lookup aids from R-new `egp-tools/xmake/dependencies/inventory.json`, E-new `thirdparty/README.md` and G-new’s gitlinks. Use full source and patched-content hashes in the release lock.

| Input | Later declaration | Impact |
|---|---|---|
| Jolt and Recast | `cdd8a157`, `9f4ce644` | Requalify state restore, contact handling, agent queries and matching compile flags. Older physics traces cannot establish equivalence. |
| Shader tooling | Vulkan headers 1.4.372 `b32b336a`, SPIRV-Headers `ce4f29cd`, SPIRV-Reflect `add6af02`, glslang `9ca251cd` | Requalify the whole Slang, validator, headers and reflection set. Isolate the §9 trial validator and its declared headers. |
| Archives and textures | zstd `9943ea1f` with 1.6.0 header, minizip from zlib `99623ef7`, libktx `186a0b4a` | R-new’s advisory file describes earlier zstd and minizip versions. Reconcile actual patch contents and linked implementations before accepting untrusted data. No conclusion about a fix from names alone. |
| LiteNet comparison | G-new `gde-litenet/LiteNetLib` points to `9a9308eb9c5ad7bbc23bb4f7d55948236b0393e6`. LiteEntitySystem stays at `81d047aa`. | G-new’s README identifies a source-built LiteNetLib 2.1.6. Its adapter project also names a 2.0.1 restore dependency with assets excluded. Record the actual runtime assembly separately from restore metadata. Neither ships with EGP. |

R-new also changes acquisition recipes, package staging, managed locks, vendor tests and release notices under `egp-tools/xmake/`. Recheck these producers together during R1 and R5. A clean source directory alone cannot establish an old dependency is absent from upgraded installations.

**Draft 09 spot check.** Root `f5e32ebb328b015a078003db62228853093e089f` updates the engine input hashes and inventory, retaining the same engine and GDE gitlinks as R-new. The observed engine `b29b57a0ca0872ed631283cea8ef99001a962f20` changes vendor inputs and xmake rules for Basis Universal, glslang, HarfBuzz, libjpeg-turbo and TinyEXR relative to E-new. Observed GDE remains G-new. Recheck texture import, text shaping, shader baselines and build receipts together. These are separate source observations. No combined build, integration pin change or runtime result follows.

### Selected inputs for the baseline

Use this combination in an isolated integration checkout. Do not reset the active shared workspace. Use these as comparison inputs. They have no release approval. Preserve the root’s other two gitlinks.

| Repository | Selected commit | Why |
|---|---|---|
| Integration root | `f5e32ebb328b015a078003db62228853093e089f` | Defines the xmake inputs and inventory tested below. A future integration commit must record the selected children. |
| Engine | `b29b57a0ca0872ed631283cea8ef99001a962f20` | Every vendor file digest and all 56 inventory receipts match. |
| GDE comparison build | `e1002b81cb30532a1c82578c95a908f4df1e7415` | Matches the required JoltLN fixture and transport source. Only the comparison build needs these legacy bridges. |
| Documentation | `b70a2196206feff7df3ab7db198dcafe9754c50b` | Matches the root. Migrate current instructions at R5. |
| Website | `08884a14be98a5e01aae093901e64367129af6d8` | Matches the root. This is distinct from the parallel manual workspace. |

**Reproduced static comparison.** Read the root’s `egp-tools/xmake/dependencies/engine-modules.json` and `inventory.json` at the exact commit above. Compare SHA-256 of committed Git blob bytes, without checkout newline conversions, to the per-file list. Check selected group sources, headers and transcoders plus both optional ThorVG loaders. Reconstruct folder receipts in the directory traversal order and file-kind format in `inventory.py`. No installed build, dynamic load or license status is implied.

| Engine revision | Matching recorded files | Different bytes | Missing recorded files | Extra vendor files | Absent selected or optional inputs | Matching library receipts |
|---|---:|---:|---:|---:|---:|---:|
| Root pin `92284c38` | 3,203 / 4,891 | 1,456 | 232 | 70 | 30 | 12 / 56 |
| Selected `b29b57a0` | 4,891 / 4,891 | 0 | 0 | 0 | 0 | 56 / 56 |

**GDE comparison.** All eight nested Git revisions in the selected graph matched their local child HEADs. All five GDE dependency rows matched their recorded committed-tree representations and file counts, including the explicitly qualified Git representations for Opus and FastNoise2. The same five third-party rows cannot identify the correct bridge revision. The deciding evidence is the integration contract.

- Root `egp-tools/xmake/build/core.py:361–362` expects `gde_joltln-compat/csharp/JoltLNSession.cs`. The recorded GDE pin `4da6983e` carries BoxLN. The selected GDE carries `gde-joltln-compat/csharp/JoltLNSession.cs`. Its `xmake/install.py:44–46` maps that source folder to the required installed spelling. The release stage checks the same destination in `egp-tools/xmake/release/check_stage.py:49,183`.
- Root `egp-tools/xmake/managed/metadata.py:1104–1135` requires transport gitlink `9a9308eb9c5ad7bbc23bb4f7d55948236b0393e6` with package and assembly version 2.1.6. The selected GDE and transport project agree. The older `aa6d03e5` and 2.1.5 references in `MODULES.md` and `DEPENDENCIES.md` describe a different snapshot. Preserve provenance and update active guidance with the integration change. Neither LiteNetLib version is a shipping runtime choice.
- **Closure.** In a separate clean tree, record the engine and GDE references together, verify all nested checkouts and dependency receipts again, reconcile generated files, toolchain, notices and instructions, and check the §11 registry inputs and capture the supported comparison fixtures on both platforms. Inspect the actual transport assembly and installed JoltLN files. Save the integration commit, complete per-profile manifests and restore point. A hash mismatch, stale install, untracked input, or missing baseline blocks promotion. Keep any new source drift separate and compare it explicitly before adoption.

### First integration handoff

Use a separate integration revision for the comparison build. Preserve upstream history and local work. Record the integration root, all child and nested commits, actual dirty state, inventory generator, acquisition inputs and exact toolchains together. The digest comparison covers vendor inputs. It cannot substitute for a clean build or prove that a particular feature was linked.

| Order | Work in the approved build environments | Accept only with |
|---|---|---|
| N0 / R0 | Pin the selected children together and reconcile the §11 input lists. Keep old binaries and data separate. Reconcile repository guidance and capture the legacy editor, both templates, owned fixture behavior and Vulkan references on Windows and Linux. | A reproducible source manifest, successful artifact identities and representative traces. For new features name the expected behavior and independent fixture. Do not require an old implementation of a new feature. |
| N1 / 0A | Create an isolated native graph with no managed or addon prerequisites. Start the editor, debug and release templates and a distinct headless executable. Run the first headless World transaction in [technical §8](EGP-Technical-Specification.md). | The selected target alone determines inputs and outputs. Native startup, shutdown and the transaction succeed without Mono, NuGet, GDE, an installed guest SDK or old generated files. The server also works with no graphics runtime. |
| N2 / 0B | Bring the §8 EGP-Wasm reference cases through the private broker. Build the priority guests externally and run them on both targets. | Match permitted and denied results, wire bytes, recovery and peer progress. Record each adapter’s exact allowed imports. Keep differences in runtime internals separate from gameplay rights. No claim of scene or export parity. |

Use separate output roots keyed by integration revision, toolchain, OS, architecture, mode and profile. Carry a machine-readable manifest of expected targets, commands, input digests, module selection, generated files, linked dependencies, installed paths and test results. Tie every receipt to a specific artifact. A sign-off includes the build owner, reviewer, observed failures and rollback location. A skipped target stays open. Keep long runs subject to [master §12](EGP-Master-Plan.md).

**Manual consumers.** At `egp-docs` revision `b70a2196206feff7df3ab7db198dcafe9754c50b`, `egp/overview.rst`, `egp/getting_started.rst` and `egp/extensions.rst` still describe Mono, C# host setup and native extension packages. R5 must replace the active instructions, sample exports and references to previous networking and physics owners. The parallel EGP-WEB-DOCS `PLAN.md` at `b150f5d1a3794c13d2928979007ba6a18fcc106d` distinguishes public EGP content from upstream reference output. Recheck generated help, guides, class search, redirects, notices, signed release metadata and stale cached pages against the same SDK. No website edit or release is part of this audit.

**Source labels.** The tracked diff from R-new to the selected `f5e32ebb` under `egp-project/`, `egp-validation/` and `egp-tools/` is limited to `engine-modules.json` and `inventory.json` under `egp-tools/xmake/dependencies/`. The fixtures, launch metadata and registry in §§10–11 match both roots. The engine diff from E-new to `b29b57a0` outside `thirdparty/` is confined to `xmake/vendors.lua`. Use the selected vendor recipes and recheck their consumers after integration.

### Inventory method and limits

At E, mirror the module discovery predicate in `xmake/graph.lua:34–38`. Count immediate module directories containing both `register_types.h` and `config.py`, then subtract `xmake/target_profiles.json` exclusions. This yields **46 editor candidates, 42 debug-template candidates and 41 release-template candidates**. These are source selections before platform and link checks. The inventory has three profiles. Add the dedicated headless build profile defined by technical §1 to the new graph. A display flag on the existing binary cannot supply that evidence.

The following counts are distinct tracked C++ source/header files with a case-sensitive whole-word match at E. Exclude thirdparty, top-level tests and nested tests. Definitions, comments and conditional code can match. Columns partition the files within a row. A single file can match several rows. For reproduction, run the following read-only query from the engine checkout, substituting the symbol.

```text
git grep -I -l -w -e SceneTree 65e26adf6 -- '*.cpp' '*.h' ':!thirdparty/**' ':!tests/**' ':!**/tests/**'
```

| Symbol | Total | editor | scene | core | modules | Other |
|---|---:|---:|---:|---:|---:|---:|
| `SceneTree` | 84 | 24 | 39 | 7 | 10 | 4 |
| `PackedScene` | 67 | 47 | 11 | 1 | 7 | 1 |
| `GDExtensionManager` | 15 | 4 | 0 | 10 | 0 | 1 |
| `GDExtension` | 49 | 8 | 2 | 24 | 11 | 4 |
| `GodotSharp` | 10 | 0 | 0 | 0 | 10 | 0 |
| `FastNoiseLite` | 7 | 1 | 1 | 0 | 5 | 0 |
| `Noise` | 12 | 0 | 0 | 1 | 11 | 0 |
| `JSON` | 30 | 12 | 0 | 10 | 6 | 2 |
| `HTTPClient` | 11 | 1 | 2 | 6 | 2 | 0 |
| `HTTPRequest` | 8 | 4 | 3 | 1 | 0 | 0 |
| `TCPServer` | 8 | 4 | 0 | 4 | 0 | 0 |
| `StreamPeerTCP` | 15 | 3 | 0 | 11 | 1 | 0 |
| `ZipArchive` | 3 | 0 | 0 | 2 | 0 | 1 |
| `WorkerThreadPool` | 59 | 5 | 6 | 9 | 24 | 15 |
| `AudioServer` | 52 | 8 | 15 | 1 | 6 | 22 |
| `Crypto` | 8 | 0 | 0 | 5 | 2 | 1 |
| `HashingContext` | 7 | 0 | 0 | 5 | 2 | 0 |
| `NavigationServer3D` | 34 | 3 | 10 | 1 | 12 | 8 |
| `PhysicsServer3D` | 58 | 3 | 37 | 1 | 6 | 11 |
| `MODULE_MONO_ENABLED` | 5 | 3 | 0 | 1 | 0 | 1 |
| `GDExtensionInterface` | 1 | 0 | 0 | 1 | 0 | 0 |

These counts locate review work. Zero text matches alone cannot establish that an exported build lacks a capability. Check generated registration, link inputs, artifacts and runtime behavior separately.

## 3 · Engine integration seams

| Evidence | What a narrow change would miss | Required change and proof |
|---|---|---|
| R `xmake.lua:20–42`, G `xmake.lua:5–25,35–70` | The root expects both the managed and GDE graphs. Even the default native group asks for addon targets. | Introduce an engine-owned dependency graph and typed receipts before removing legacy includes. A clean native configure must work with the old graph absent. |
| E `xmake/graph.lua:34–38,74–82`, `xmake/generate.py:115–143,175–182` | Sources are collected by module discovery and broad C++ globs. Initialization order is generated separately. | Put built-in sources under selected engine modules. Update inclusion, dependency order, generated registration, test headers and vendor flags together. Avoid compiling one implementation through two globs. |
| E `xmake/target_profiles.json`, `xmake/graph.lua:129–139` | Today the template exclusions alone do not remove Mono. The editor define set includes managed hot reload. | Emit one effective feature manifest per profile before compilation. Validate it against linked objects, registered services and shipped files. |
| E `xmake.lua:43,187`, R `egp-tools/xmake/packaging/xmake.lua:3–15` | Non-Mono is explicitly rejected. The editor bundle expects an SDK receipt. | Implement an actual native configuration and new bundle contract. Fail a native build if it tries to resolve hostfxr, runtime packs or GodotSharp. |
| E-new `xmake.lua:97,142`, `xmake/templates.lua:8`, `xmake/vendors.lua:12,38`, G-new `gde-glaze/xmake.lua:2` | The core and templates request C++17. The external Glaze recipe requests C++23. Some targets disable exceptions. Moving the sources under a glob can silently change flags or fail compilation. | Give built-in C++23 services explicit static targets in the same xmake graph. Hide C++23-only headers and vendor types behind private adapters. Keep existing language requirements for unaffected targets. Qualify C ABI layout, allocator ownership, exceptions, runtime linkage and generated command checks under MSVC and Linux toolchains. |
| G `xmake/addons.lua:29–44,70–81,121–126`, `xmake/bindings.py:76` | The helper sets shared-library output, GDEXTENSION defines and managed wrapper dependencies. A private DLL with this initialization contract is still an extension. | Split vendor recipes from extension wrappers. Call native service registration in the engine. Generate the SDK from the new schema independently of csgen. |
| E `main/main.cpp:724–775,2178,3065–3066,3606–3631,5052–5151` | Multiple startup and teardown paths initialize modules and extensions. | Cover normal start, minimal tools, export, failure unwind and shutdown. Count one registration and one balanced teardown per applicable service. |
| E `main/main.cpp:4173–4245,4752–4824` | SceneTree construction and direct 2D/3D physics steps occur outside an EGP world object. A second loop can advance physics twice. | Separate presentation from simulation. One authoritative step per active space per tick. Keep editor preview spaces isolated. Confirm with per-space counters during pause, catch-up and rollback. |
| E `core/register_core_types.cpp:311,377,406–417,444`, `core/extension/gdextension_manager.cpp:355–409` | A manager singleton, startup list and reload path remain even if addon files disappear. | Close project-driven loading before package activation. Verify no project-provided native code runs on cold boot, refresh, join or world load. |
| E `core/extension/gdextension_resource_format.cpp:41,73–76`, `editor/file_system/editor_file_system.cpp:348,3715` | A resource open or editor rescan can request native loading independently of normal game startup. | Reject native project descriptors before import or preview. Never run unsupported projects during inspection. Test a harmless marker fixture and confirm no native initialization. |
| E `editor/export/editor_export_platform.cpp:1095,1650,1722`, `editor/export/gdextension_export_plugin.h:44–53,127,172` | Export can propagate lists, shared objects and dependencies. | Validate staged files against the profile manifest. Reject descriptors and package-supplied libraries, including stale entries in a previously used directory. |
| E `core/object/object.h:33,70–76`, `core/object/class_db.h:115,178,283,308–328`, `xmake/generate.py:157–158` | Internal types and generated interface headers are referenced by Object and ClassDB. | Separate internal type dependencies from the executable loader. Replace surviving type dependencies with private equivalents before removing extension headers. Rebuild Object, ClassDB, editor help and all template variants. |
| E `core/extension/gdextension_library_loader.cpp:207`, `main/steam_tracker.cpp:63`, `modules/mono/mono_gd/gd_mono.cpp:262,311,473` | The OS loader is shared by unrelated features. | Remove guest/project loading and Mono probing independently. Retain a narrow engine-controlled native dependency path with fixed identities for approved runtimes. Verify missing and wrong-version runtime errors. |

### Current build and release consumers

These anchors refer to the selected root `f5e32ebb` and engine `b29b57a0`. Root helper paths below are relative to `egp-tools/xmake/` unless otherwise stated. Preserve each legacy check in the comparison build. Give its successor a positive fixture and an intentional failure before removing the former path.

| Source | Existing assumption | Replacement and decisive check |
|---|---|---|
| Root `xmake.lua:21–42,45–62`, `platforms/options.lua:29,48,63–66` | GDE and managed build scripts are required inputs, Mono defaults on and only three engine targets are accepted. | N1 selects the native graph before loading components. Update options, help, required components and supported profile names together. Configure from a clean tree without a managed feed, GDE checkout or prebuilt SDK. Reject an unknown or partial profile. |
| Engine `xmake.lua:43,187`, `xmake/target_profiles.json`, `xmake/graph.lua:38,46–47,75–109,129–146` | The non-Mono path is rejected. Changing module selection alone leaves graphical drivers, flags and broad source globs. Internal engine tests assume the editor. | Give each profile its own source, define, vendor, registration and link closure. Run the headless World fixture in the actual server binary or a harness linked to the same core. Verify the server starts without Vulkan, display, audio or editor services. Reject cross-profile objects. |
| Engine `xmake/generate.py:157–161,177,211,224–233` | Version branding, interface headers, registration, Mono templates and GLSL builders have independent producers. | N1 emits native version and profile metadata. Remove managed templates and registrations from native inputs. Replace private extension-dependent types before deleting generated headers. Keep old shader generation solely during S0–S5 conversion. Validate both clean and incremental output after switching profiles. |
| `build/core.py:128–136,236–273,332–375,382–420,536–549,720–767,830` | The wrapper forces Mono and a NuGet source, checks C# support, packages managed feeds, builds addons and appends a Mono template suffix. | Replace the wrapper and target graph together at N1. Validate native identity, launch probes and selected service manifests. Separate engine versions, SDK versions, public API ranges, templates and product release labels. Reject a stale managed receipt or mismatched template. |
| `packaging/xmake.lua:11–15`, `packaging/bundle.py:45–57` | Editor packaging requires a matching managed SDK and runtime configuration. | Replace the input with the native editor, verified private dependency set and explicit SDK references. A fresh editor bundle must open without the creator compilers. Detect an omitted required helper before use. |
| `validation/xmake.lua:25–70,119–124`, `validation/validate.py:89–103`, `build/core.py:41,608–633` | Native fixtures use GDE paths, bindings demand a DLL, runtime preflight requires `project.godot` and the specific native-test loop names only Opus. | Rediscover fixtures by the new owners, require an EGP project for project tests and run project-free World tests independently. Compare expected, selected, executed and passed IDs. A successful Opus build cannot stand in for ECS, Glaze, networking or package coverage. |
| `release/stage_build.py:60,177–189`, `release/check_stage.py:35–56,129–153,178–194`, `release/build_notices.py:20,45–79,124–154`, `release/check_provenance.py:4–19` | Old archives, version suffixes, GodotSharp, addon DLL pairs, GDE origins and notices are embedded in the release contract. | N1 defines the new artifact inventory. R5 switches staging, provenance, symbols, version checks, third-party notices and error fixtures to that inventory. Verify the same installed bytes on N4 and again after retirement. A stale addon, missing worker, missing attribution or mismatched origin must fail. |

### Build and validation workflows

At the selected engine revision, `.github/actions/godot-build/profiles.py:8–14` filters `profiles.json` by supported profile names. Of 11 Linux and seven Windows rows, **seven** are supported. Each platform has a Mono editor and debug and release templates. Linux also has a Mono internal-tests row. All seven select `module_mono_enabled=yes` and `accesskit=no`. The additional 11 preserved rows are outside the default set. Neither a supported name nor a compile-only test job proves runtime behavior.

| Existing path | Conversion and evidence |
|---|---|
| Engine `.github/workflows/runner.yml:8–17,42–56`, `linux_builds.yml:53–94,133–168,191–238` and `windows_builds.yml:46–75,92–114,134` | Split comparison from native jobs at N1. Select native editor, debug and release templates and dedicated executable on both systems. Exercise the World fixture on both. Keep external guest compiler setup separate. Verify the exact expected job set, executable profiles and invoked tests. A missing row, incorrect profile or compile-only result leaves an execution gate pending. |
| Engine `.github/actions/godot-build/action.yml:50–101` and root `docs/ci_prerequisites.py:67–106,140–177` under `egp-tools/xmake/` | Preserve the reviewed full integration commit, recursive checkout and explicit engine under test. The current checker permits an engine override and rejects a mismatched GDE. A local child checkout cannot repair the published root. Current editor jobs require the managed SDK and NuGet. Template and internal rows carry Mono configuration even without that setup. Remove managed metadata, imports and SDK requirements from the native path. |
| Root `docs/ci.py:21–53,149,162–219,286`, `ci_checks.py`, `ci_defaults_checks.py`, `ci_nuget_checks.py` and `ci_template_checks.py` in the same directory | Replace Mono-only targets, options, output names, artifact routes and receipts together. Match jobs to native manifests and reject a stale restored artifact. Keep feed checks scoped to the external C# SDK. Trace every old capability to a retained, replaced or retired case. Exclude retired conversion and extension checks from product acceptance. |
| Engine `xmake/graph.lua:85–86` and root `docs/ci.py:52–53` | The existing CI flags cannot establish accessibility. Exercise the actual selected accessibility backend on each OS with a real focus change, text editing, screen reader output and modal dismissal in the installed game and editor. Check that trusted prompts remain reachable. Include absence and startup failure of a required backend. |

No workflow run or change to hosted settings is implied. Recheck the project’s actual enabled jobs separately before relying on their results.

### Startup and clock ownership at the selected engine

- **Choose the product before opening a project.** `main/main.cpp:1722,1787,2007,3912` and `core/config/project_settings.cpp:698–805,980–990` still contain command-line, embedded, adjacent pack, directory, text, binary and override paths. Route editor documents, player startup, standalone and dedicated manifests through their own typed inputs before legacy discovery. Confirm a neighboring pack, `project.godot`, `project.binary`, `override.cfg` or old CLI argument cannot change the startup choice, policy, service registry or resource roots. Keep any engine-owned resources behind the installation manifest.
- **Remove the competing tick source.** `main/main.cpp:2149–2151,4679–4721,4752,4770–4792` computes, caps and applies legacy physics steps. `scene/main/scene_tree.cpp:637–681,704–720` also advances processing, timers and interpolation. Hand gameplay time, pending debt, timers, constraints, navigation and authoritative Jolt steps to the EGP clock. Retain presentation and editor events under their own clocks. Trace a render stall, two frames without a gameplay tick, multiple catch-up ticks, a paused world, a preview and replay. Count one step per active authoritative space per committed simulation tick. Never silently drop debt at the old per-frame cap.

## 4 · First-party addons to migrate or retire

The G tree has eight `gde-*` directories. The R build driver lists six native addon names at `egp-tools/xmake/build/core.py:37`. The two compatibility paths and shared bindings also need explicit disposition. Names below identify **future** module owners. Existing wrappers can contribute logic and test vectors. They cannot be dropped directly into the engine while they consume the GDExtension ABI.

| Current G input | Built-in destination and replacement work | Remove after acceptance | Examples to carry forward |
|---|---|---|---|
| `gde-fastnoise2` | `egp_terrain` owns the pinned FastNoise2/FastSIMD backend. Replace the `godot::RefCounted` wrapper with native engine code and batched grid sampling. Keep generator identity in world metadata. | `gde_fastnoise2_init` in `src/register_types.cpp:27`, wrapper shared target and copied C# facade. Retain the vendor recipe. | `tests/test_fastnoise2.cpp`, including encoded graphs, seed cases, tile edges and CPU-dispatch comparisons. |
| `gde-glaze` | `egp_data` owns typed manifests and scene documents. Move useful validation, BEVE and query behavior into the native adapter with explicit compatibility decisions. | `gde_glaze_init` at `src/register_types.cpp:30`, shared target and managed wrappers once all consumers have a documented route. | `tests/test_glaze*.cpp`, validation `glaze/GlazeCodecLevel.cs`, query, variant wire and benchmark fixtures. |
| `gde-opus` | `egp_voice` uses the pinned Opus codec. Preserve stateful encoder and decoder semantics, cancellation and reset. Keep mixing and device ownership in the existing audio service. | `gde_opus_init` at `src/register_types.cpp:31`, codec extension payload and C# wrappers. | `tests/test_opus.cpp`, `TestOpus.cs`, `addon_contracts/OpusContractLevel.cs`, packet loss and mute scenarios. |
| `gde-friflo-ecs` | `egp_world` owns archetypes, lifetime, transforms, query execution and tracking. Map owned Friflo fixture behaviors to new EGP entities. Reject old gameplay projects. | `FrifloEcsHost` at `src/friflo_ecs_host.cpp:10,152–157`, managed host, old registration, targets and runtime copies. | `friflo_ecs/FrifloWorldFixture.cs`, `TestEcsPhysics.cs` and `scene-integration/FrifloMainScene.cs`. |
| `gde-litenet` | `egp_transport` owns GameNetworkingSockets. `egp_replication` owns packet schemas, per-peer baselines, visibility, rollback and recovery. | `LiteNetTransportBridge` at `src/litenet_transport_bridge.cpp:9,81–87`, managed transports, bootstrap DLLs and install props. Archive LiteEntitySystem as reference source separately. | `TestLiteNet.cs`, `network-impairment/`, `networking/`, `socket_free_network_contracts/` and native loopback with a real connection. |
| `gde-friflo-ln-compat` | Derive views from changed ECS columns and schema-defined audience rules. Stop maintaining a second entity identity map for the old runtime. | Native/managed bridge build aliases, references and package metadata. Preserve reference attribution. | `TestEcsLiteNet.cs`, private-field checks, destroyed entity and full resync cases. |
| `gde-joltln-compat` | `egp_world` owns tick time. `egp_transport` owns links. `egp_replication` owns protocol/history. `egp_physics` captures and restores Jolt state. | The install-only target, ten managed driver files and the ten copies under project addons. Keep native Jolt and required state capture. | `TestJoltLN.cs`, `TestJoltLNRollback3D.cs`, `TestRollback.cs`, `joltln_support/` and physics boundary tests. |
| `gde-limboai` | Remove LimboAI. Rebuild navigation, sensing, behavior trees and state machines with game decisions in Wasm. Run their fixtures under the EGP AI service and public guest SDK. Eliminate the old dependency, generated helpers, scripts, editor integration and runtime types. | `LIMBOAI_GDEXTENSION` build and descriptor. Preserve the vendor license and distinguish the optional logo license. | `TestLimboAI.cs`, `addon_contracts/LimboContractLevel.cs`, the editor fixture, state transition and cancellation tests. |

In the last column, relative C# paths refer to R `egp-validation/project-overlay/tests/`. The examples name existing tests to translate and scenarios to extend. Passing old tests alone cannot qualify new code. L `register_types.cpp:119–132,246–248` distinguishes module and extension configurations. G `gde-limboai/xmake.lua:6–12` currently selects the extension configuration. Neither integration belongs to the target. This check prevents accidental reintroduction through the module build.

**Shared cleanup.** Replace the `egp-gde-shared`, `egp-addon-*`, `egp-base-native`, `egp-base`, `egp-addons-all`, managed addon, csgen and old binding targets only after callers have moved. Preserve the new SDK generator and native test coverage. Remove old install scripts, prebuilt extension manifests, copied bridge props, project startup paths and generated wrapper payloads. Update R `egp-tools/xmake/build/core.py:359–377,511–515` and `egp-tools/xmake/dependencies/inventory.py:228–229` so feature tests and licensing follow the new owners. Rehome vendor pins, patches, notices and associated tests before retiring their old container paths. Check upstream authorship and references when moving a submodule.

## 5 · Where replacement libraries overlap

**Decisions apply to specific responsibilities.** A faster parser for one data format does not establish compatibility with every editor format. The final column defines what would justify deletion or prevent it.

| Candidate | Source evidence and concrete use | Decision and deletion condition |
|---|---|---|
| FastNoise2 vs FastNoiseLite | E `modules/noise/fastnoise_lite.h:35–41` includes the legacy header. `modules/noise/register_types.cpp:50–53` also owns NoiseTexture2D/3D and the Noise base. `scene/register_scene_types.cpp:1130` maps an old name. G's current generator is a different class. [FastNoise2 graph design](https://github.com/Auburn/FastNoise2) | Prefer batched FastNoise2 for new procedural data. Keep the abstract Noise and texture consumers. Remove the alias and switch owned resources before retiring `fastnoise_lite.*` and the old header. |
| Glaze vs Godot JSON | E `modules/gltf/gltf_document.cpp:6838,6855,6897,7047` and `editor/project_manager/engine_update_label.cpp:70` use Godot JSON. [Glaze](https://github.com/stephenberry/glaze) | Use Glaze for EGP schema records. Remove duplicate EGP codec wrappers. Port the remaining Variant, glTF and editor clients, then retire the old parser after error reporting, numeric precision and round-trip tests pass. |
| GameNetworkingSockets vs network code | E `core/debugger/remote_debugger_peer.cpp:104–249` and `editor/debugger/editor_debugger_server.cpp:60` use StreamPeerTCP and TCPServer. No ENet or high-level multiplayer module appears in the audited candidate set. | Remove LiteNet transport and the managed session layer after migration. Retain debugger TCP and unrelated IP/TLS clients. Never recreate a removed network stack to replace it again. |
| Native downloader vs HTTPClient | E `editor/asset_library/asset_library_editor_plugin.cpp:58` and `scene/main/http_request.cpp` depend on the current HTTP service. | Centralize platform package downloads in the supervised updater. Move the retained HTTP callers to libcurl. Retire the old client after proxy, certificate, timeout and cancellation tests. Keep unrelated TLS users. |
| sherpa-onnx vs platform speech | E `servers/display/display_server.cpp:430–447,1432–1435`, `platform/windows/tts_driver_onecore.cpp`, `tts_driver_sapi.cpp` and `platform/linuxbsd/tts_linux.cpp` expose system voices. | sherpa-onnx adds local synthesis and recognition. Replace OS TTS callers and drivers after locale, accessibility, cancellation and device tests. Preserve captions and screen-reader integration. |
| Opus vs Godot audio and other codecs | G `gde-opus/src/register_types.cpp:19–21` registers codec and stream classes. E has separate Ogg, Vorbis, MP3 and interactive audio modules. [Opus](https://opus-codec.org/) | Embed the voice codec once. Retain AudioServer, device drivers and media format support. Voice compression cannot replace mixing, other decoders or speech inference. |
| DuckDB vs resource and file storage | E `core/config/project_settings.cpp:583–601` uses PackedData. E `core/io/resource_loader.cpp` and `resource_uid.cpp` serve retained engine assets. | Move EGP state and indexes behind the storage service. Keep resource identity, trusted asset loading and filesystem services. SQLite and PostgreSQL were planning alternatives. No active engine module of either name appeared in the inventory. |
| EGP packages vs PCK, ZIP and compression | E `main/main.cpp:682,1078–1089` and `core/io/file_access_zip.cpp:150–198` cover archive support. Editor and engine resources have separate packaging needs. | Do not mount community packages as Godot projects or archives. Audit trusted pack readers separately. Removing the zip module alone still leaves core ZIP sources and defines. Recheck zstd and minizip advisories against the actual linked build. |
| BLAKE3, signatures and TLS | E `core/crypto/hashing_context.cpp`, R dependency inventory and mbedTLS serve existing hashes and transport clients. | Keep separate domain rules for content IDs, signed release metadata, source receipts and TLS. Preserve old digest readers. Remove only a duplicate implementation of the same algorithm and purpose after interoperability tests. |
| EGP scheduling vs worker pools | E `core/object/worker_thread_pool.h`, `modules/jolt_physics/spaces/jolt_job_system.cpp` and `main/main.cpp:4752–4813` have distinct responsibilities. | Replace gameplay phase scheduling. Preserve workers for other consumers. Test saturation with Jolt, streaming, downloads and inference together before selecting another executor. |
| ECS vs Node, SceneTree and PackedScene | E `editor/editor_node.h:115` derives EditorNode from Node. `scene/gui/control.h:45` and `scene/main/canvas_item.h:47` link Controls to Node. `scene/main/scene_tree.h:92` derives SceneTree from MainLoop. | Remove gameplay authority from those objects. Keep necessary non-game editor lifecycle, engine-owned resources and viewport. Replace all Controls-based editor interfaces under C6 before launch. Never mirror every entity as a second gameplay Node. |
| Jolt vs older solvers | E `modules/jolt_physics/register_types.cpp:57–77` and `2d/register_types_2d.cpp:101` confirm the current default. `2d/jolt_project_settings_2d.cpp:102–105` handles old settings. | Keep Jolt and its 2D adapter. Retire only obsolete bridges and loaders. Remove obsolete Box compatibility settings after first-party projects stop reading them. No separate Box runtime appears in the inspected G addon tree. |
| Tracy vs debugger and profiler | E has objectdb_profiler, core/debugger and editor debugger consumers. | Use Tracy to measure native phases. Keep inspections, editor stepping and source diagnostics. Exclude remote performance capture from public builds by default. |
| Recast, steering and AI | E exposes navigation servers and separate navigation modules. A path query, crowd avoidance and deciding when to move have distinct owners. | Preserve navigation and steering. The behavior service submits bounded requests. Never run a second path solver merely because AI is changing. |

**What performance comparison means.** For noise, benchmark scalar calls and complete grids, hold cell dimensions and sample counts fixed and record seams, output equivalence and hardware dispatch. For JSON, use real manifests and nested prefabs, including malformed cases. Measure allocations, peak memory, latency and round-trip behavior. For transport, replay the same application inputs and link conditions through distinct harnesses. For storage, hold durability guarantees fixed. Run warm and cold trials, record distributions, and reject a faster result that changes a required outcome.

### Required conversion work for shared callers

**C1 · JSON.** The replacement owner is `egp_data`. Keep an internal, typed conversion surface for Variant callers where the editor needs it. Retire the old parser and writer after every remaining path uses Glaze. Do not expose raw Variant construction or a generic object deserializer to guests.

- Route E `core/variant/variant.cpp:1770`, `core/io/json_resource_format.*`, editor help (`editor/doc/editor_help.cpp:4513,4745`), settings, feature profiles, script text editing commands and benchmark output through the new adapter or retire their obsolete commands.
- Preserve debugger request sequencing. E `editor/debugger/debug_adapter/debug_adapter_protocol.cpp:857–862` explicitly deals with integer sequence values. Verify exact integers, large IDs represented as strings, finite floats, escaped UTF-8, duplicate keys, depth and size limits, error offsets and deterministic field order.
- Cover `modules/gltf/gltf_document.cpp`, `modules/csg/csg_shape.cpp:396`, OpenXR editor settings if retained and project-manager metadata. Retire Mono API dumps and native extension command lines with their consumers. A source mention inside a comment is not a parser call.
- Remove duplicate serializer logic in `core/io/json.cpp` after parity. A tiny internal adapter can remain if callers require those method shapes. Verify the old implementation is absent from the link map and the new SDK exposes only schema-described operations.

**C2 · HTTP.** Move platform downloads, package catalog, update checks and any surviving editor HTTP clients to a single engine-owned libcurl adapter. It supplies typed request purposes and bounded streaming results. Guests receive no URL fetch primitive.

- E `editor/project_manager/engine_update_label.cpp:70,328` combines HTTP with JSON. Move both together. Replace the old editor asset installer and addon discovery UI with EGP’s local package flow and Workshop browser. Use the Steamworks provider for Workshop delivery and libcurl only for intended HTTPS consumers. Do not install community ZIPs or project plugins via `editor/asset_library/editor_asset_installer.cpp:126,519–562`.
- E `modules/gltf/editor/editor_import_blend_runner.cpp:210–272` uses HTTP for a Blender RPC. If supported, separate this author-invoked local conversion into an isolated cooking operation with a private, narrowly scoped endpoint. It must not turn a downloaded asset into an instruction to start an external program. Otherwise remove that import route and accept exported glTF.
- Test HTTPS certificate handling, approved redirects, resume, cancellation, response-size limits and status mapping. Retire `core/io/http_client_tcp.*`, the old HTTP client implementation and `scene/main/http_request.*` plus old registrations once remaining consumers have ported. Preserve unrelated TCP debugging and transport security.
- E `core/io/compression.cpp`, `core/io/file_access_zip.cpp` and `editor/export/editor_export_platform.cpp:421,1853` show why removing the installer does not remove all archive dependencies. Restrict any retained exporter to trusted artifacts. Do not carry over community project mounting.

**C3 · Speech.** Route requests through the built-in speech service backed by sherpa-onnx. Reproduce required text reading, voice enumeration, locale selection, volume, rate, pause/resume, stop, current status and events with new EGP IDs. Preserve screen-reader interfaces and captions. Those are separate from TTS.

- Migrate `servers/display/display_server.*`, the headless stub, Windows display code, Linux X11 and Wayland display integrations. Ensure the dedicated profile never needs a sound device or inference model.
- After acceptance retire Windows `tts_windows.*`, `tts_driver.*`, `tts_driver_onecore.*`, `tts_driver_sapi.*` and Linux `tts_linux.*`. Remove the obsolete speechd wrapper and `SPEECHD_ENABLED` at E `xmake/graph.lua:94–95,131`, plus unused link and install inputs. Keep fontconfig, D-Bus and audio drivers with surviving consumers.
- Require at least one licensed offline voice for each advertised speech locale. Block unsupported locale claims, surface missing models and offer text without switching to another speech implementation. Test voice removal, audio device changes, focus loss and repeated cancellation.

**C4 · Terrain.** Implement FastNoise2 grid sampling and preserve the abstract resource hooks needed by the texture pipeline. Remove the old generator, `thirdparty/misc/FastNoiseLite.h`, obsolete mapping at E `scene/register_scene_types.cpp:1130`, project-upgrade rename entries, stale inspector parameters and old vendor flags once no surviving include uses them. Inspect E `xmake/graph.lua:206` before removing its directory-level rule. Regenerate terrain only from a matching new-world generator identity. No automatic substitution for a different seed implementation.

**C5 · Native loading and editor trust.** Close all project-directed native loading in both editor and player. Remove project-directed startup at E `main/main.cpp:725,2179`, extension discovery, resource loaders, library lookup, extension export, old help flags (`main/main.cpp:646–648`), project autoload (`4313–4328`) and legacy project plugin activation (`editor/editor_node.cpp:1232–1268`). Keep built-in editor panels registered by the engine. Convert the extension-specific parameter on the OS library loader (`core/os/os.h:203`, `drivers/unix/os_unix.h:96`, `platform/windows/os_windows.h:174`) to engine-private dependency data before removing its type. Only installed host identities can select native dependencies. Do not leave a runtime toggle that restores plugin loading.

**C5a · New editor-only path.** Build a separate C++ authoring interface and local approval store solely for the editor. Never reuse GDExtension discovery, executable project scans, host service tables, gameplay imports or old EGP-CPP exports. Compile the tool manager and Git command integration out of runtime, play, launcher, server and worker targets. Protect ordinary Windows and Linux host dependency resolution independently. Require a clean plugin-free mode, independent validation and the [technical §10 tests](EGP-Technical-Specification.md). Treat the in-process editor as trusted development software. No claim of isolation within that process.

**C5b · Evidence.** Compare the stock operation manifest, generated guest ABI, allowed imports and capability descriptors with tools installed and absent. Inspect every shipped dependency and registration plus actual startup loads. Prove no editor dependency after clean or incremental export, upgrade from an installation containing old extensions, server sync or Workshop delivery. Reject hidden or renamed tool components by validated package type and contents. Rebuild and launch the authored project without the tool. Record a separate failed result for any unexpected load, privilege or gameplay API difference.

**C5c · Project addon workflow.** Rechecked at `b29b57a0`. Keep familiar controls requested for this workflow while replacing the loading mechanism. [Godot plugin installation](https://docs.godotengine.org/en/stable/tutorials/plugins/editor/installing_plugins.html) · [Plugin creation](https://docs.godotengine.org/en/stable/tutorials/plugins/editor/making_plugins.html)

| Current editor consumer | EGP disposition | Verification |
|---|---|---|
| `editor/plugins/plugin_config_dialog.cpp:56,64–75,102,156` and `editor/plugins/editor_plugin_settings.cpp:76,154,207` | Rebuild Create, Install, Enable and Disable in EGP UI. List inert EGP manifests under `addons/<tool-id>/`. Replace script templates and `plugin.cfg` recognition. | Create a C++ tool, reopen the project on another machine and verify that discovery alone runs nothing. |
| `editor/editor_node.cpp:1232–1237,1255–1268,4370–4383,4481,6187` | Retire saved `editor_plugins/enabled`, delayed activation and path-based loading. Bind explicit local approval to the exact installed binary closure and project. | A clone, pending activation, changed library or copied setting never auto-enables code. Exercise disable and plugin-free recovery. |
| `editor/asset_library/asset_library_editor_plugin.cpp` and `editor/asset_library/editor_asset_installer.cpp:119,511,584` | Retire the old public feed and direct project extraction. Accept explicit folder or archive imports from creator sharing through the separate editor-only path. | Reject linked paths, conflicting filenames, install hooks and native payloads in game packages. Future sharing or sales confer no execution rights. |

**C6 · Graphics and editor boundaries.** Keep native Vulkan Forward+, the existing platform event pump, window integration and Jolt. Remove gameplay scheduling from the old loop. Route retained editor previews and game spaces separately. Cut project script support. Test project creation, save, close, restart, export, accessibility and isolated guest hot reload.

**Full editor UI conversion.** The same whole-word query as §2 against E-new for `Control` returned 372 distinct tracked C++ source/header files, including 230 under editor, 85 scene, 50 modules, four core, two platform and one servers. This can count comments and miss derived classes. Expand the work list using inheritance, registered types, UI resources, construction paths and actual opened windows. The following are confirmed examples, not the complete surface list.

| E-new path and source line | Dependency to replace | Required check |
|---|---|---|
| `editor/project_manager/project_manager.h:54`, `editor/gui/editor_file_dialog.h:37`, `editor/settings/editor_settings_dialog.h:47` | Control, FileDialog and AcceptDialog | Create and reopen an EGP project, browse authorized inputs, cancel changes, test keyboard focus, scaling and screen-reader labels. |
| `editor/docks/editor_dock.h:40`, `editor/inspector/editor_inspector.h:756`, `editor/docks/scene_tree_dock.h:53`, `editor/docks/filesystem_dock.h:90` | MarginContainer, ScrollContainer and inherited docks | Resize and redock across monitors, edit nested prefabs, preserve selection and undo history, restore layout and reject stale asset references. |
| `editor/scene/3d/node_3d_editor_plugin.h:66`, `editor/animation/animation_player_editor_plugin.h:46`, `editor/debugger/editor_debugger_node.h:47`, `editor/script/script_editor_plugin.h:516` | Viewport, animation, debugging and text editors inherit EditorDock | Keep viewport input, preview playback, Slang source diagnostics, Wasm stepping and hot reload operational. No second input consumer. |
| `editor/gui/editor_toaster.h:39`, `editor/doc/editor_help.h:85`, `editor/run/editor_run_bar.h:45` | Notifications, help and run controls depend on containers | Exercise a failed build, help, launch, pause, error navigation and protected modal dismissal. |
| `editor/editor_node.h:115`, `scene/main/window.h:42`, `scene/gui/control.h:45` | EditorNode derives from Node, Window from Viewport and Control from CanvasItem | Keep platform lifecycle, window, viewport and useful rendering services. Remove obsolete widget registrations and resources after all consumers switch. |

Before launch, inventory all main windows, secondary windows, menus, popups, tools, debug panels, importer options, accessibility flows, publishing, Git, tool approval, extension surfaces, safe mode, preferences and error states. Each row needs a named EGP view, test, platform result and legacy retirement receipt. Detect lazy creation of old widgets as well as startup use. Zero active Controls-based editor paths is mandatory. Remove the old widget implementation after the last consumer passes. Neither an Inspector-only proof nor a file count closes the gate.

## 6 · Complete candidate register for E

Each of the 46 names appears once in this table. **Keep or profile** means preserve today’s functionality in its existing supported targets, then prove whether a leaner dedicated or worker target can exclude it. It does not authorize a feature deletion. These are dispositions for the audited tree, before new EGP modules are added.

| Existing engine modules | Disposition | Rule |
|---|---|---|
| `mono` | Retire | Remove from all active profiles at N5. Replace runtime, generation, export and editor dependencies at N1–N4. |
| `noise` | Migrate backend | Retain the shared Noise resource surface. Remove the old generator after first-party fixtures switch. |
| `jolt_physics` | Keep | Use the existing 2D and 3D implementation, with an EGP integration for snapshots and single-step ownership. |
| `navigation_2d`, `navigation_3d` | Keep | Preserve navigation servers and agent interfaces. Separate the path query implementation from AI policy. |
| `freetype`, `msdfgen`, `text_server_adv`, `svg` | Keep | Required by text, font and vector workflows in retained UI and editor. Verify fallback fonts, scaling and icons. |
| `astcenc`, `basis_universal`, `bcdec`, `betsy`, `cvtt`, `dds`, `etcpak`, `ktx`, `texture_streaming` | Keep or profile | Preserve relevant cook and runtime paths. Texture streaming and world-cell streaming solve different tasks. Maintain existing template exclusions. |
| `bmp`, `hdr`, `jpg`, `tga`, `tinyexr`, `webp` | Keep or profile | Preserve importer and presentation compatibility. Only remove a decoder from a profile after catalog and runtime format coverage is proven. |
| `csg`, `fbx`, `gltf`, `gridmap`, `meshoptimizer`, `vhacd`, `xatlas_unwrap` | Keep or profile | Existing geometry imports, editing and collision preparation stay. Verify generated dependency ordering and clean consumer export. |
| `glslang` | Retire after shader parity | Move every retained engine and editor producer to Slang direct SPIR-V. Replace both compilation call paths, code generation, tests and dependency manifests in §9. Enforce an artifact check for transitive glslang. |
| `lightmapper_rd`, `raycast` | Keep or profile | Port active lightmapping shaders to direct Slang. Preserve required editor ray queries. |
| `visual_shader` | Retire | No visual shader graph or authoring tool. Remove all graph-specific types, conversion plugins, defaults, compatibility names and generators after retained shader behavior has direct Slang coverage. |
| `interactive_music`, `mp3`, `ogg`, `theora`, `vorbis` | Keep or profile | Maintain current media behavior, with voice on a separate Opus path. Validate playback dependencies before headless trimming. |
| `mbedtls` | Keep pending callers | Preserve retained HTTPS and certificate users. Audit other TLS dependencies before consolidation. |
| `zip` | Constrain | Trusted tooling only where required. Track core pack mounting, ZIP sources and linked minizip separately. |
| `objectdb_profiler` | Keep for development | Preserve current debug and release distinctions. Validate diagnostic behavior after the native transition. |
| `tilemap`, `camera`, `openxr` | Separate review | These have no accepted replacement in this work. Test profile-specific need and retained editor behavior before any removal. |

Current template exclusions at E are `betsy`, `cvtt`, `lightmapper_rd` and `xatlas_unwrap`. Release templates also exclude `objectdb_profiler`. Preserve those distinctions until the new profile matrix explicitly supersedes them. Do not infer absence of a feature from a module list alone. Core, platform, driver, scene and server sources have additional compilation paths.

## 7 · Ordered removal plan

| Order | Change and consumer switch | Evidence permitting the old path to go | Rollback |
|---|---|---|---|
| R0 · Baseline | Integrate and qualify the selected §2 revisions in isolation. Inventory project resources, package receipts, vendor sources, old install paths, licenses and all active profiles. Resolve the known registry failures in §11 and preserve earlier fixture inputs read-only. | Reproducible existing behaviors plus separate acceptance specifications for capabilities absent from the baseline. | Preserve the baseline outside the shipping product. |
| R1 · Graph | Create native module discovery, lifecycle, capability manifests, dependency receipts and a non-Mono profile. Separate guest compiler acquisition from host build. | Native editor, templates and a headless World start without CLR or GDE addon payloads. Verify import and export at R3 and R5 when the EGP formats exist. Present and absent runtime dependencies produce the expected results. | Return to a separate comparison build in development. Never combine old generated headers with new binaries. |
| R2 · Utility services | Rehome FastNoise2, Glaze and Opus, then replace old wrappers and copied consumer files. Preserve native authoring documentation and input validation. | Each service registers once in the correct profile. A clean standalone game and a reauthored first-party fixture both pass their feature tests without an addon folder. | Use an isolated previous development artifact with its source assets. |
| R3 · World | Move hierarchy, scheduling, simulation, prefabs, persistence and streaming into EGP. Recreate first-party fixtures and reject unsupported behavior. | Require isolated asset import, EGP document creation and export with no legacy project route. Round-trip scenes, new-generator identity and rejected legacy seed checks, deterministic state, physics, undo, save recovery and viewport tests pass. Old gameplay nodes cannot tick or own bodies. | Revert the development change. Do not write an old format or add runtime format switching. |
| R4 · Network | Switch an entire session to GameNetworkingSockets and the custom ECS protocol. Port bridge behavior into the responsible services. | Pass loss, jitter, resync, visibility, ownership and rollback cases. Report the required 128-player result. Carry host-transfer, guest admission and loss-of-authority cases into steps 3–5. Confirm no runtime LiteNet, Friflo, LiteEntitySystem or JoltLN driver. | Return an isolated test environment to its original matched build. Never mix protocols or write a save from two builds. |
| R5 · Tooling | Replace old generator, project templates, managed editor features, active manual, exporter, demo, tests, install recipes and default package checks. | Clean SDK journey for C++, C# Wasm and Luau, external C# build only, stale-install upgrade, no managed host lookup, preserved notices, Git conflict recovery and C5c project addon controls, local trust and clean export checks. | Revert the entire host, SDK, tools and package manifest cohort. |
| R6 · Removal | Delete only superseded source, loader paths, descriptors, generated targets and bootstrap hooks after all consumers pass. Migrate remaining trusted internal dependencies first. Complete all editor surfaces on EGP UI. Remove retired project-facing settings after conversion. | Search source and generated outputs, inspect links, simulate startup with old files present, run integration tests on both platforms and review upstream-sync rules. No feature depends on the retired path. | Revert the scoped deletion commit or restore the last validated release. Preserve archives and provenance. |

### Removal receipt for every candidate

Record the old symbol, path and producer target, replacement owner, current callers, migration fixture, required behavior, approved differences, before/after source revisions, build profiles, actual package contents, result and restoration point. A retirement is blocked if any current consumer is unaccounted for. Where two paths legitimately remain, state their distinct users and prevent both from owning the same action.

**Required checks before deletion**

- **Source and build.** Inspect C++, C#, scripts, reflection strings, generated headers, vendor recipes, configuration keys, install paths, submodule references and documentation. Confirm active profiles do not request the old producer or stale prebuilt inputs.
- **Binary and package.** Compare the link map, imports, actual dynamic loads and installed file manifest with the profile allowlist. Static linking still requires attribution. Reject extra native payloads and duplicate service registrations.
- **Behavior.** Confirm expected editor, export, player, dedicated server, private worker and unsupported-project rejection. Include startup failure, cancellation, reload where supported and teardown. Verify no orphan process retains the world or file handles. Re-run applicable historical failure cases in the [roadmap register](EGP-Roadmap-Coverage.md).
- **Upgrades.** Test an existing installation, missing dependencies and rollback. Old project artifacts cannot reactivate legacy code. Cleanup targets only files owned by prior installation receipts. Never delete authored assets or unrelated directories.
- **Upstream maintenance.** Select individual fixes relevant to EGP. Compare affected modules, registration, startup, templates, editor consumers and pins against the retirement list. Reject unintended reintroductions. Preserve upstream provenance, notices, generated API reports and migration guidance.

  **Existing conflict.** The selected root’s `README.md:54–55` and `UPSTREAM-SYNC.md:9–17,33–39` describe reviewing full upstream changes on a 24-hour cadence. The engine’s `.github/workflows/upstream_sync.yml:7–9,42–69` and `.github/upstream_sync/sync.sh:83–84,128–138` prepare a merge of upstream master on a review branch. This is a proposed merge, with no automatic merge into the default branch. The published instructions say Actions were disabled for that publication. The current hosting setting was not inspected.

  **Cutover.** Before enabling the new build jobs, review the trigger and separate upstream inspection from integration. Replace wholesale merge preparation with selection of applicable fixes. Trace a retained renderer fix through its upstream revision, local adaptation, dependent patches, notices, paired tests and updated parent pin. Reject a change restoring a removed loader even if the merge would be clean. Align the root policy, README, contribution and advisory guidance, `egp-tools/egp-upstream-sync.md`, engine workflow notes and removed-path list. Preserve prompt review of relevant security fixes without requiring wholesale synchronization.

**Release rule.** A design decision to replace a system is distinct from permission to delete its current implementation. Registration, consumers, tests and distribution all need a viable successor. This audit supplies the sequence and proof requirements. Runtime outcomes remain unmeasured.

## 8 · Source selections for qualification

**Candidate records for trials.** Upstream Git refs were queried directly on 2026-12-26. Each link identifies source for a reproducible trial. Annotated tags use their peeled commit. The compiler branch is a snapshot at the listed commit. These are candidate source identifiers from the earlier review. They do not demonstrate compatible builds or approve a release. Use §2 for legacy inputs. For guest reproduction use the EGP-Wasm receipts below. Where these earlier proposals differ, test them only as separately identified comparisons.

| Library | Upstream ref | Candidate commit | First gate and purpose |
|---|---|---|---|
| [Wasmtime](https://github.com/bytecodealliance/wasmtime/tree/f2806c6e85233af950703a0b7df4a804458563ed) | v52.0.1 | `f2806c6e85233af950703a0b7df4a804458563ed` | 0B · Private guest worker, C API |
| [WASI SDK](https://github.com/WebAssembly/wasi-sdk/tree/cd0673eeb91c404ee808e4215dbc157ee9a5cca4) | wasi-sdk-35 | `cd0673eeb91c404ee808e4215dbc157ee9a5cca4` | Later comparison only. Reproduce WASI SDK 29 first. |
| [NativeAOT-LLVM](https://github.com/dotnet/runtimelab/tree/527a565752062b20bb9693eea6c884b34ecce7bf) | feature/NativeAOT-LLVM | `527a565752062b20bb9693eea6c884b34ecce7bf` | Historical comparison only. Use .NET 11 Mono inside Wasm for the managed path. |
| [Luau](https://github.com/luau-lang/luau/tree/658989e5a686c2983fc47bbf28c20a4733aef232) | 0.751 | `658989e5a686c2983fc47bbf28c20a4733aef232` | Later comparison only. Reproduce the 0.710 compiler and Wasm interpreter first. |
| [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets/tree/d534c19aa760df3fb75fd20db13ba1932b8a5463) | v1.6.1 | `d534c19aa760df3fb75fd20db13ba1932b8a5463` | 2A · Native client/server transport |
| [BLAKE3](https://github.com/BLAKE3-team/BLAKE3/tree/3d2992d47ca48a023da9f20dd458d1dadc3ab895) | 1.8.9 | `3d2992d47ca48a023da9f20dd458d1dadc3ab895` | 0A · Content IDs and replay hashes |
| [Tracy](https://github.com/wolfpld/tracy/tree/460c346d4ffae20469ce628e102ba13aace947e7) | v0.15.1 | `460c346d4ffae20469ce628e102ba13aace947e7` | 0A · Development instrumentation |
| [libsodium](https://github.com/jedisct1/libsodium/tree/b31e16007ab367999aa20228e6e47bb069dd0693) | 1.0.23-RELEASE | `b31e16007ab367999aa20228e6e47bb069dd0693` | 1 · Package signatures |
| [DuckDB](https://github.com/duckdb/duckdb/tree/8d78114e90a53823803660bf821f6073ac87da8c) | v2.0.1 | `8d78114e90a53823803660bf821f6073ac87da8c` | 1B · Local storage, separate Quack qualification |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/tree/4d40f91e0ddedf4bc7937aee5a2ca5862785a745) | v2.0.4 | `4d40f91e0ddedf4bc7937aee5a2ca5862785a745` | 0B · Native C speech interface |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime/tree/fab30a46491a40f5e4c968b80e8a59acbbb91b53) | v1.32.0 | `fab30a46491a40f5e4c968b80e8a59acbbb91b53` | 0B · Private CPU inference dependency |
| [libcurl](https://github.com/curl/curl/tree/e84766b621302deca6061aa5687a24e73bfaabbe) | curl-8_24_0 | `e84766b621302deca6061aa5687a24e73bfaabbe` | 2–5 · HTTPS service, license review required |
| [Drogon](https://github.com/drogonframework/drogon/tree/3aae769cc405cf5abb9d477675c6430924f02c7c) | v1.9.14 | `3aae769cc405cf5abb9d477675c6430924f02c7c` | 5 · Candidate for independent C++ backend |
| [EnTT](https://github.com/skypjack/entt/tree/d4014c74dc3793aba95ae354d6e23a026c2796db) | v3.15.0 | `d4014c74dc3793aba95ae354d6e23a026c2796db` | 0A · Reference only |
| [Slang](https://github.com/shader-slang/slang/tree/b657bfa7263315a1e9da6777027cfa59f603987e) | v2026.24.2 | `b657bfa7263315a1e9da6777027cfa59f603987e` | S1 · Direct SPIR-V, Slang API reflection, offline compiler package and constrained worker |
| [SPIRV-Tools](https://github.com/KhronosGroup/SPIRV-Tools/tree/262bdab48146c937467f826699a40da0fdfc0f1a) | vulkan-sdk-1.4.335.0 | `262bdab48146c937467f826699a40da0fdfc0f1a` | S1 · Trial with its declared grammar revision below. The renderer’s later headers require separate qualification. |
| [SPIRV-Headers for the validator](https://github.com/KhronosGroup/SPIRV-Headers/tree/b824a462d4256d720bebb40e78b9eb8f78bbb305) | [Validator DEPS](https://github.com/KhronosGroup/SPIRV-Tools/blob/262bdab48146c937467f826699a40da0fdfc0f1a/DEPS) | `b824a462d4256d720bebb40e78b9eb8f78bbb305` | S1 · Isolated validator inputs only. Do not overwrite the renderer headers. |

### EGP-Wasm reference evidence for 0B

Read the separate, local-only `EGP-Wasm` reference checkout. The accepted LAB-05 Windows x64 run used base commit `3bfc9906e51768a224bf5fa8292262059f71ab80` **plus working files**. The checkout advanced toward LAB-06 during this review. Git HEAD alone cannot reproduce the run. Locations below are relative to its local `.egp-data/v2/evidence/`. Hash prefixes identify records for lookup. Compare full SHA-256 values before reusing an artifact. Preserve the recorded manifests with the matching source snapshot, toolchain and outputs before attempting a rebuild. If any input is unavailable, report the reproduction gap and take a new named baseline.

| Reference | Exact local record and SHA-256 prefix | What it establishes |
|---|---|---|
| LAB-05 inputs | `G5-INTEGRATE/source-hashes.csv` · `49831d584f328a42` and `output-hashes.csv` · `4d0d38296cea565a` | 57 source entries. The suite `b4d6aea9fa7a1c0e`, dashboard `d3523867438a3ac0` and C++ module `9d211b6983405bf2` identify the tested artifacts. The seven-entry catalog was `9a7b3955ccdc1b4f`. A later catalog cannot validate an old dashboard. |
| ABI, lifecycle and builds | `G5-INTEGRATE/suite.log` · `8859a581a33ccbdf`, `commands.log`, `cpp-node.log`, `soak.log`, `soak-cached.log`, `staged-headless.log`, `verifier.log` | The suite passed 12 variants including controls. Per variant it exercised all eight capability masks with 147 positives, 191 rejections and 191 retries. It also recorded 252 policy checks, 169 group rejection checks and 71 replies per mode across five modes. The two 36,000-tick runs had seven owners and zero skips. Only the separate GPU result records seven contacts. |
| Measured cost | `G5-COST/20261226153104852-cost/language-costs.csv` · `cce55af537326b79` with matching `inputs.json`, status files and raw logs | Eight launcher jobs exited successfully. The seven rows below were independently recalculated from the three memory and three timing logs. The other two jobs covered group and residency controls. |
| Managed comparison | `G5-GC/run-g5-gc-20261226150708942-direct/decision.json` · `f727a8c88fd2a8fd` and `G5-MONO/run/RESULT.md` · `2c74d67b511371c4` | The NativeAOT trials and the trimmed Mono split-load experiment in [master §20](EGP-Master-Plan.md) concern older runtimes. Check `G5-MONO/run/build-05/dual01.log` against `hashes.txt`. No untrimmed .NET 11 performance result follows. |
| Signed assets | `V2-P/PackMemory/inventory.json`, `V3/pack-20261226-153351-88608174f0164c36828a8d107bcd8105/summary.json` · `4341f29c65592dab` and `G5-GPU/capture-hashes.csv` | Matched the recorded file sizes and hashes for 15 staged files, six release files, 18 installed files and eight image files representing four views. See [shader §5](EGP-Shader-Packs.md) for the limits of the result. |

**Pinned comparison environment.** Windows x64 build 26300, Wasmtime 52.0.1, WASI SDK 29, Zig 0.17.1, Rust 1.90.0, Luau 0.710, QuickJS 2026-06-04, TypeScript 5.9.3 and Node 26.15.1. Use `v2/tools/toolchain.lock.json`, `v2/tools/rust-tools.lock.json` and `lab/deps.lock.json` with the actual input receipts. The lab used Box3D `804557e`, EnTT 3.16.0, SDL 3.2.16 and Slang 2026.24.2. Record these as comparison dependencies. They do not change EGP’s ECS, physics or renderer decisions.

**Measured movement exchange.** Private commit in bytes is the median across three fresh processes per language, rounded to the nearest byte. Within each process subtract the baseline from the first touched owner and divide the change from one to 16 touched owners by 15 for the incremental cost. Warm elapsed time is the median of three process medians. Each used seven samples of 65,536 checked ticks with 512 contact events per sample. The range spans the three medians. Do not use these times as engine, IPC, multiplayer or frame budgets.

| LAB-05 guest | First owner (B) | Each additional owner (B) | Warm ns/tick | Range (ns) |
|---|---:|---:|---:|---:|
| C | 2,543,616 | 75,366 | 470.29 | 470.22–561.68 |
| C++ | 2,621,440 | 75,913 | 536.53 | 522.65–763.54 |
| JavaScript | 12,382,208 | 413,423 | 2160.05 | 1969.35–2659.44 |
| Luau | 9,740,288 | 543,130 | 1553.50 | 1306.39–2227.86 |
| Rust | 2,314,240 | 76,732 | 466.74 | 445.69–793.57 |
| TypeScript | 13,164,544 | 418,611 | 3637.08 | 2918.23–4212.13 |
| Zig | 2,494,464 | 77,005 | 463.49 | 449.06–773.78 |

**Resource accounting.** Compare cold compilation, cached start, private state, parked owners and restored owners separately. Keep logical pages, guest residency, process working set, private commit, load deltas and file sizes in distinct columns. Count interpreter heaps once. Split shared code and runtime spans by actual users and leave unassigned bytes visible. The staged headless sample reconciled 12,299,006 attributed bytes plus 25,249,026 unassigned to 37,548,032 bytes of working set. Its 26,628,096 bytes of private commit are a different measure. Preserve compiler concurrency and sampling intervals with each run. The 12 runs in `G5-WORKERS/20261226152833151-workers/aggregates.json` compare default, four and one compiler workers with uneven sample counts. They do not select EGP’s scheduler.

**LAB-06 inputs.** Use SDK `11.0.101`, target `net11.0`, reference assemblies `11.0.1` and the three version `11.0.1` packs recorded in `G6-FETCH/manifest.json` (SHA-256 prefix `2f3b09ddc825cc6c`). The three archives and all 385 extracted files matched the local receipts. The runtime pack contains 180 framework DLLs under `lib/net11.0` plus CoreLib, totaling 181 assemblies and 23,150,640 bytes. Reserve all 181 names. The input inventory and the linked module have separate checks.

| NuGet input | Archive bytes | SHA-256 |
|---|---:|---|
| `Microsoft.NETCore.App.Runtime.Mono.wasi-wasm` | 28,071,915 | `d3e8cf12aa9392e056c644e33765b036486eb9d2e54d34cf88cbe3634048d629` |
| `Microsoft.NET.Runtime.WebAssembly.Wasi.Sdk` | 4,774,371 | `094191dff69e77c5c8c2915af08bec9323cec772a10a3e25d7353d4089a9b600` |
| `Microsoft.NET.Runtime.MonoTargets.Sdk` | 439,712 | `113917266516a97f8f580843438474925a26575c6c49013ae59ef3c9e6f0d5af` |

**G6-RUNTIME11 · runtime build and static inventory passed.** At the same Git base with its own working inputs, `v2/runtimes/dotnet/build.ps1 -Tools $tools -RuntimeOnly` completed offline with exit 0 and no compiler or linker diagnostics. The output `dotnet.wasm` measured 24,762,855 bytes with SHA-256 `4d37d864fa47719fc410e8d5300761c18318c819cead62e154a2aa5fa6b79347`. The 181 non-overlapping ranges in `G6-RUNTIME11/inventory.json` matched all 181 framework image hashes in the pack. This check uses physical byte offsets from the module data segments. Linker symbol addresses alone cannot identify those ranges.

Use `G6-RUNTIME11/RESULT.txt`, `inputs.txt`, `outputs.txt`, `build-01.log` and `abi.json` together. The inspection records 22 typed Preview 1 imports, eight exported functions and one exported memory, 361 initial pages with a 1,024-page maximum, a fixed 1,612-entry table and no implicit start. Verify the exact signatures and controlled host implementation. No ambient rights follow from an import name. A runtime-only build cannot prove addon execution, actual managed features, elapsed startup, private commit, a complete dashboard or EGP compatibility.

**G6-BUNDLE11 · managed payload built.** See `G6-BUNDLE11/summary.json`, `exits.txt` and `build-04.stdout.log`. Build 04 exited successfully after three failed attempts. Its 31,324-byte `csharp.egpnet` has SHA-256 `15a1d37ecfd32013c11cbf8a9bc68bfb2b61b0dee6c034a2e7ad7858faea4d29`. The version 1 envelope, order, padding and length checked out. The three records matched the compiled `Egp.Addon.dll` (18,432 bytes), `Egp.Gameplay.dll` (4,608) and `Egp.Managed.Sdk.dll` (8,192). The first independent verifier stopped on a syntax error in `v2/tests/dotnet.mjs` before inspecting the data. Require a successful corrected run on the exact pair. Keep that evidence separate from host execution, GC and eight-owner acceptance.

### Local sources and disposition

| Input from the reviewed trees | Exact revision or declared upstream commit | Destination |
|---|---|---|
| Jolt | `9ef191427303adda58f500b016ff8f4874e85556` | Historical E input. Qualify the selected Jolt tree, deterministic flags, patches and both physics adapters against §2. |
| Recast | `6dc1667f580357e8a2154c28b7867bea7e8ad3a7` | Historical E input. Reconcile the newer navigation source in §2. |
| FastNoise2 | `c35d6041ce7efc05bc84e26d762f6a38d2dcc71e` | Move the recipe and pinned FastSIMD acquisition to the embedded terrain owner. |
| Glaze | `ee58258b2dc940ee073d4661b0991181d6340589` | Engine build input for EGP records and the JSON adapter. |
| Opus | `02ba31e11009478dfde4a0604f2e56a8cefd7548` | Voice codec compiled into the appropriate engine profiles. |
| LiteEntitySystem | `81d047aaa7c379983564cec9d07d435b54fb282b` | Reference and licensed adaptation only. No runtime project dependency. |
| LiteNetLib | `aa6d03e548b8d23308905431be6f2273a5c0f363` | Earlier G comparison only. G-new has a different source pin in §2. Remove the shipping dependency. |
| Friflo | `3929d8ea29c1f80baa48fc21866969a198f321c9` | Test comparator only. No new runtime storage. |
| LimboAI | `fb3ff803e97c0f0fd49f57c9b7ffb1f949f2c048` | Retire integration, dependency, UI and generated inputs after replacement checks. |
| Existing EGP-CPP | `8d1af3a2228a9a89584bf688179102b9d5745b4c` | Remove extension-side build dependency once native and guest generators are independent. |

R `egp-tools/xmake/dependencies/inventory.json` records vendor-specific hashes and patches. G `.gitmodules` and the gitlinks at the reviewed commit identify addon inputs. A vendor tree with local patches requires its own content receipt. An upstream commit alone cannot stand in for that receipt.

### What is still needed for a production lock

For each approved Windows and Linux profile, the release lock must include source identity, actual archive and patch digests, license texts, compiler and target features, ABI switches, transitive versions, build recipe, link mode, installed artifact hashes and the exact consumer that passed. Check the following before publishing.

- **Transport.** Pin the GameNetworkingSockets dependency closure, including the selected crypto provider and protobuf tool/runtime. Review Steamworks SDK access and redistributables separately. Keep provider-specific binaries outside unrelated profiles.
- **Guest workers.** Match Wasmtime headers and library. Preserve the EGP-Wasm baseline pins above. Check the C++ sysroot and the linked Mono WASI guest’s actual imports, private payloads and export signatures before trying upgrades. A changed runtime, toolchain, framework or contract needs matching evidence. No host .NET requirement.
- **Speech.** Check the pinned engine, inference backend, locale models, tokenizers and voice-data terms individually. Ship only approved resources. No implicit downloads or developer cache dependencies.
- **Database.** Compare a C++ service owning embedded DuckDB with a separate pinned Quack client/server trial. Use the DuckDB C API in EGP. Disable on-demand extension installation and loading for local stores. Trial Quack only inside the operated service. No project can supply or select a database extension. [Quack component](https://duckdb.org/docs/current/core_extensions/quack) · [DuckDB security guidance](https://duckdb.org/docs/current/operations_manual/securing_duckdb/overview) The [upstream FAQ](https://duckdb.org/quack/faq) describes Quack as beta with an unstable protocol. Block deployment of an unqualified pair. Engineering may qualify a replacement on the same workload under master §1. Escalate feature, compatibility, cost and release changes. Never switch silently.
- **HTTP and services.** Verify libcurl's license, chosen TLS provider and certificate policy. Confirm backend-only dependencies never enter game redistribution. Never silently switch to a second HTTP path after a certificate or policy failure.
- **Shaders.** Pin Slang's core modules, compiler data, build tools, transitive libraries, SPIRV-Tools, SPIRV-Headers, SPIRV-Reflect and any retained optimizer as one tested set. Inspect license notices, generated artifacts and dynamic loads. Reject a packaged dependency on glslang, an alternate target compiler, a shell invocation or uncontrolled plugin discovery. Do not infer library compatibility from aligned tag names. Keep the validator build’s exact grammar inputs separate from the renderer includes. Record both in the S1 receipt and verify their shared target as described in [shader §3](EGP-Shader-Packs.md).

A release must fail closed on a missing lock entry for a selected feature. Source selection is complete enough to start qualification. Build-dependent digests, service credentials and model distribution rights remain explicitly unresolved.

## 9 · Shader delivery audit

**Key finding.** Current resources accept shader text, resolve includes and feed generated code into the same renderer that owns built-in shader variants. Wasmtime resource limits end at the guest boundary. GPU work needs separate admission. Keep Vulkan Forward+ and its render passes. Move both trusted engine producers and restricted creator content to Slang direct SPIR-V. Require a tested replacement for each retained route before removing glslang.

| Source at E | Current role | Required boundary |
|---|---|---|
| `editor/shader/text_shader_language_plugin.cpp:37–42,131–133`, `editor/script/script_editor_plugin.cpp:4506` | Creates text shaders and recognizes shader file types. | Adapt authoring, highlighting, completion, preview and errors to the EGP shader profile. Editor preview uses the production checks. |
| `scene/resources/shader_resource_format.cpp:36–66`, `shader_include_resource_format.cpp:38–68` in the same directory | Loads text resources. The shader loader calls `set_code`. | Leave internal engine resources private. Community packs cannot enter the raw resource loader or the global resource namespace. |
| `scene/resources/shader.cpp:83–130`, `scene/resources/shader_include.cpp:41–56` | Preprocesses source and updates renderer state. | Replace addon-facing text mutation with validated shader asset IDs and typed parameter handles. Remove direct source assignment from all guest bindings. |
| `servers/rendering/shader_preprocessor.cpp:712–749` | Includes use ResourceLoader and track cycles. | Resolve only declared logical imports and includes in the worker’s bounded virtual tree at preview, cook and local compilation on load. Reject cycles, undeclared inputs and ambient filesystem search. |
| `servers/rendering/shader_language.cpp:362,399–401`, `shader_types.cpp:81,273,372,465,516` | Existing language exposes loop and texture features and five Godot shader families. | Add a versioned creator profile with per-stage built-ins, bounded control flow, allowed outputs and reflected types. Never automatically inherit new host capabilities. |
| `servers/rendering/shader_compiler.cpp:546–548,1499–1501,1570–1579` | Parses source and emits render-stage code, including privileged features. | Retire the legacy grammar and code generator. Compile direct Slang with EGP stage contracts. Enforce policy on the final expanded module and actual bound resources. A text filter is insufficient. |
| `editor/import/resource_importer_shader_file.cpp:41–57,102–109` | Separate GLSL import route produces RDShaderFile resources. | Remove this entry from creator projects. Restrict engineering-only compilation to trusted build inputs. Reject raw GLSL or RDShaderFile payloads even inside another asset. |
| E-new `modules/visual_shader/register_types.cpp:48–67`, `scene/register_scene_types.cpp:1271` and following aliases | A graph module registers editor conversion and authoring and resource types. Compatibility names survive elsewhere. | Remove graph authoring, graph-specific conversion, registrations and aliases. Retain unrelated graph-shaped UI such as behavior tree tooling. No visual shader input or secondary text language. |
| `servers/rendering/renderer_rd/storage_rd/material_storage.cpp:882,1182,2243`, `forward_clustered/scene_shader_forward_clustered.cpp:53,938`, `renderer_canvas_render_rd.cpp:1565,2081` under renderer_rd | Builds material bindings and renderer-owned defaults. | Bind EGP-approved material layouts to the existing Forward+ and canvas passes. Preserve built-in debug, shadow, clipping and default materials. |
| `modules/glslang/register_types.cpp:41–120`, `servers/rendering/renderer_rd/shader_rd.cpp:291,428–432,1179` | GLSL compilation and SPIR-V processing feed renderer variants. | Run untrusted material parsing and local shader compilation in a limited private worker. Supply engine-owned templates and compiler flags. Validate final, transformed output before use. |
| `servers/rendering/rendering_shader_container.cpp:322`, `servers/rendering/rendering_device.cpp:278–295,4289–4309,9481–9484` | Reflection and bytecode APIs exist, including ClassDB bindings. | Keep raw RenderingDevice operations out of all guest tables. Compare final reflection with allowed bindings and interface declarations. Never accept package-provided binding layouts as authoritative. |
| `servers/rendering/renderer_rd/shader_rd.cpp:633–745,801`, `editor/export/shader_baker/shader_baker_export_plugin.cpp:221–236` | Runtime caches and export-time baked caches are both present. | Give addon artifacts a separate local namespace. Exclude baked bytecode and driver caches from all creator packs and from the executable package path. Check a cache hit as rigorously as a fresh admission. |
| `drivers/vulkan/rendering_device_driver_vulkan.cpp:1612–1615,4463,6218,6285,6823` | Vulkan module and pipeline creation, including the pipeline cache UUID. | Only the existing renderer creates final objects. A worker must never receive the live device. Keep a single RenderingDevice. Validate device compatibility and pipeline policy before creation. |
| `servers/rendering/rendering_device.cpp:47–50,278–284` and `rendering_device_binds.cpp:33–35,200–208` | Two paths call `compile_glslang_shader` directly, including a separate path for shader-source resources. | Move internal callers to one compile service. Remove the creator-facing source and binary APIs, module guards and old failure strings. Test both call sites independently. |
| `xmake/generate.py:224–230,332`, `xmake/tests/test_shader_paths.py:36,68` | Shader discovery, generated headers, dependency graphs and tests refer to GLSL builders. | Generate Slang modules, dependency records and fixed entry-point metadata. Test incremental rebuilds after modifying a common include and when changing tools versus player profiles. |
| `xmake/vendor.lua:79`, `xmake/vendors.lua:6`, `xmake/graph.lua:193`, R `egp-tools/xmake/dependencies/engine-lists.json:5` | Registration, vendor enumeration, compile flags and an external source list reference glslang. | Remove all active edges, installed libraries and generated targets after S5. Review `platform/linuxbsd/detect.py:537–539` for system linking even when this path is dormant in xmake. |
| `drivers/vulkan/rendering_device_driver_vulkan.cpp:1916,4430–4447,6185–6234` | Statistics label glslang. re-spirv may transform the module, including after specialization. | Rename counters. Disable unvalidated transforms for creator shaders. If retained, validate the exact output and bindings again before module creation. A check on compiler input alone cannot cover this. |
| R `egp-project/demos/egp_demo/EgpDemo.DroneVisuals.cs:29` | The demo embeds spatial shader source for drone formation and pose blending. | Port the fixture to a source-bearing Slang asset in the guest custom section plus a typed `pose_blend` parameter. Compare vertex trajectories, instancing and color. Remove the C# host source after its replacement passes. |
| R `egp-validation/vulkan-core/VulkanCoreSmoke.cs:131–137`, `compute.glsl`, `validate.py:42` and `source-manifest.json:7` | The managed test compiles source and checks both SPIR-V and bytecode routes. | Port to a native renderer harness using Slang, validate device output on cold and warm pipelines, refresh the test manifest and expected route labels. Add a separate public-API compute fixture and reject public binary injection. |

### Compiler inputs and evidence

The engine's `thirdparty/README.md` records [glslang](https://github.com/KhronosGroup/glslang/tree/b5782e52ee2f7b3e40bb9c80d15b47016e008bc9), [SPIRV-Headers](https://github.com/KhronosGroup/SPIRV-Headers/tree/b824a462d4256d720bebb40e78b9eb8f78bbb305) and [SPIRV-Reflect](https://github.com/KhronosGroup/SPIRV-Reflect/tree/ef913b3ab3da1becca3cf46b15a10667c67bebe5) from Vulkan SDK 1.4.335.0. These historical pins differ from E-new in §2. Use the old compiler only to collect development baselines. Keep final SPIR-V reflection independent of Slang source reflection. Update the pinned SDK set if qualification requires it. E `xmake/graph.lua:193` defines `ENABLE_OPT=0` for this module. That switch is not evidence of a completed validity or policy check.

The earlier trial selected the corresponding [SPIRV-Tools validator](https://github.com/KhronosGroup/SPIRV-Tools/tree/262bdab48146c937467f826699a40da0fdfc0f1a) as a candidate worker input. The candidate commit was resolved from `vulkan-sdk-1.4.335.0`. The validator [declares its header revision](https://github.com/KhronosGroup/SPIRV-Tools/blob/262bdab48146c937467f826699a40da0fdfc0f1a/DEPS). It differs from the N0 engine’s `ce4f29cd`. This is a build-input mismatch. Runtime compatibility still requires the complete S1 test and project advisory review. The validator checks structural rules. EGP must additionally enforce allowed operations, bindings, graphics state and cost. [Khronos validator guidance](https://github.com/KhronosGroup/SPIRV-Tools#validator) · [Vulkan pipeline cache compatibility](https://docs.vulkan.org/spec/latest/chapters/pipelines.html)

**Static starting inventory.** E and E-new both contain 126 tracked GLSL paths with no change to those files between the two trees. At E-new a documented scan of embedded source markers matched 116 lines in 38 C++ source or header paths. This is a search scope, not a count of shaders. R-new separately contains the compute test and embedded drone shader. The [Slang migration inventory](EGP-Shader-Packs.md) lists paths, scan boundaries, exclusions, UI bindings, upscaling removal and S0–S6 exit tests. File counts cannot establish runtime parity.

At E, extend `tests/servers/rendering/test_shader_language.cpp` and `test_shader_preprocessor.cpp`. At R, preserve the separate CPU worker and race coverage in `egp-validation/tests/quality_render/shader_cache_concurrency.py`. Its local edits were left intact. Neither parser tests nor CPU-only cache tests qualify GPU behavior. The shader specification defines the required cooking, admission, packaged rendering and hardware tests.

## 10 · First-party scene and resource dispositions

The following path inventory covers every tracked `.tscn` and `.tres` under `egp-project/` and `egp-validation/` at R-new. Each target is a proposed replacement scenario. Before retiring a fixture, inspect its referenced scripts, assets, expected failures and runner assertions. Record the successor test ID and actual result or a specific retirement reason. The list is a migration plan for first-party behaviors. No old scene loader or format converter is required.

| Area | Exact root-relative inputs | Replacement and first gate |
|---|---|---|
| Demo and construction | `egp-project/demos/egp_demo/egp_demo.tscn` | Rebuild the Signal Recovery demo as a public Wasm consumer. Reproduce entity interactions and the drone material with no host script. N3, S3–S4. |
| Export and clean install | `egp-validation/addon-scene-export-check/main.tscn`, `egp-validation/exported-addon-check/check.tscn`, `egp-validation/tests/quality_addons/runner/QualityAddons.tscn` | Exercise engine services and signed game packs in clean and upgraded exports. Reject stale extension descriptors, libraries and old addon discovery. R5–R6. |
| Guest bindings | `egp-validation/csharp-glue/main.tscn`, `egp-validation/project-overlay/demos/gde_bindings/gde_bindings_check.tscn`, `egp-validation/project-overlay/tests/test_generated_bindings.tscn` | Replace managed glue and GDE assertions with generated schema, three-language ABI and bounded handle tests. Archive extension ABI cases. N2. |
| Physics baseline | `egp-validation/jolt-default-physics/main.tscn`, `egp-validation/jolt-determinism/main.tscn`, `egp-validation/physics-2d/main.tscn`, `egp-validation/project-overlay/tests/physics_api_boundaries/test_physics_api_boundaries.tscn`, `egp-validation/project-overlay/tests/test_ecs_physics.tscn` | Verify single-step Jolt ownership, 2D and 3D queries, contact ordering, frame restoration, permissions and matching deterministic inputs. 0A, 1B. |
| Project and test harness | `egp-validation/new-project-check/main.tscn`, `egp-validation/project-overlay/tests/harness/harness_smoke.tscn`, `egp-validation/project-overlay/tests/harness/release_test_entry.tscn`, `egp-validation/project-overlay/tests/index/test_level_index.tscn`, `egp-validation/quit-crash-check/main.tscn` | Create a native EGP project, discover fixtures by ID, start a clean packaged game, shut down after failure and confirm one teardown per service. N1, N4. |
| World and presentation | `egp-validation/project-overlay/demos/friflo_ecs/test_multi_mesh.tscn`, `egp-validation/project-overlay/tests/friflo_ecs/test_friflo_ecs_host.tscn`, `egp-validation/project-overlay/tests/scene-integration/friflo_main_scene.tscn` | Replace Friflo hosting and scene traversal with ECS lifetime, hierarchy and batched render snapshots. Confirm no duplicate simulation tree. 0A, 1A. |
| AI | `egp-validation/project-overlay/tests/addon_contracts/limbo_plan.tres`, `egp-validation/project-overlay/tests/addon_contracts/test_limbo_contracts.tscn`, `egp-validation/project-overlay/tests/gameplay_libraries/test_limboai_debugger.tscn`, `egp-validation/project-overlay/tests/gameplay_libraries/test_limboai_level.tscn`, `egp-validation/project-overlay/tests/test_limboai.tscn` | Rewrite the behavior data, transitions, sensing, navigation, interruption and debug view through the ECS service and Wasm tasks. No LimboAI types or resources. R3, R5. |
| Voice | `egp-validation/project-overlay/tests/addon_contracts/test_opus_contracts.tscn`, `egp-validation/project-overlay/tests/addon_contracts/test_opus_errors.tscn`, `egp-validation/project-overlay/tests/gameplay_libraries/test_opus_level.tscn`, `egp-validation/project-overlay/tests/test_opus.tscn` | Use embedded Opus for normal, malformed and lost frames. Test state reset, muted recipients and cancellation. R2, step 4. |
| Terrain | `egp-validation/project-overlay/tests/gameplay_libraries/test_fastnoise2_level.tscn` | Verify new FastNoise2 identity, bounded grid samples and seams. Unsupported legacy seeds are rejected explicitly. R2. |
| Data | `egp-validation/project-overlay/tests/gameplay_libraries/test_glaze_level.tscn`, `egp-validation/project-overlay/tests/glaze/benchmark_glaze.tscn`, `egp-validation/project-overlay/tests/glaze/test_glaze_codec.tscn`, `egp-validation/project-overlay/tests/glaze/test_glaze_query.tscn`, `egp-validation/project-overlay/tests/glaze/test_glaze_variant_wire.tscn` | Use native Glaze on typed documents. Compare queries, malformed records, round trips and host-only Variant adapters. Retire the public Variant wire route. C1, R2. |
| Transport and replication | `egp-validation/project-overlay/tests/network-impairment/network_impairment.tscn`, `egp-validation/project-overlay/tests/networking/network_contracts.tscn`, `egp-validation/project-overlay/tests/networking/network_scenarios.tscn`, `egp-validation/project-overlay/tests/socket_free_network_contracts/test_socket_free_network_contracts.tscn`, `egp-validation/project-overlay/tests/test_ecs_litenet.tscn`, `egp-validation/project-overlay/tests/test_litenet.tscn` | Port safe contract cases without sockets, then test actual GameNetworkingSockets sessions, impairment, audience filtering and late join on ECS data. 2A, R4. |
| Prediction | `egp-validation/project-overlay/tests/test_joltln.tscn`, `egp-validation/project-overlay/tests/test_joltln_3d.tscn`, `egp-validation/project-overlay/tests/test_rollback.tscn` | Replace managed JoltLN drivers with canonical tick history, 2D and 3D recovery, input replay and resync. Verify effects once. 2A, R4. |
| UI | `egp-validation/tests/quality_core/scroll/main.tscn` | Recreate scrolling, selection, focus, keyboard access and resizing with the EGP UI under both display backends supported by Linux and on Windows. R5. |
| Vulkan | `egp-validation/vulkan-core/main.tscn`, `egp-validation/vulkan-resize-recreation/main.tscn`, `egp-validation/vulkan-window-lifecycle/main.tscn` | Maintain startup, surface resize, swapchain recreation, window lifecycle and compute result coverage in a native harness with Slang. S0, S5–S6. |

Keep old source in version history and preserve reusable test expectations. After parity, remove obsolete launch entries, script glue, manifests and packaging paths alongside the old fixtures. A file that appears in this table still needs a completed removal receipt under §7.

### Project files, test drivers and export presets

At the selected root the same roots contain 35 additional launch and build inputs below. Each of the 14 `project.godot` files names a main scene and indicates C# or .NET. Thirteen have an adjacent C# project. Include the remaining two C# test projects, two solutions, two export presets and the props and targets files in the consumer review. The scene list alone misses these dependencies.

| Directory | Files reviewed |
|---|---|
| `egp-project/addons/gde_litenet/` | `GodotLiteNet.References.props` |
| `egp-project/` | `egp-project.csproj`, `egp-project.sln`, `project.godot` |
| `egp-validation/addon-scene-export-check/` | `export_presets.cfg`, `project.godot` |
| `egp-validation/csharp-glue/` | `GlueCheck.csproj`, `project.godot` |
| `egp-validation/exported-addon-check/` | `addon-export-check.csproj`, `addon-export-check.sln`, `export_presets.cfg`, `project.godot` |
| `egp-validation/jolt-default-physics/` | `JoltDefaultPhysics.csproj`, `project.godot` |
| `egp-validation/jolt-determinism/` | `JoltDeterminism.csproj`, `project.godot` |
| `egp-validation/new-project-check/` | `FirstProject.csproj`, `project.godot` |
| `egp-validation/physics-2d/` | `Physics2DFixture.csproj`, `project.godot` |
| `egp-validation/project-overlay/tests/` | `ValidationOnly.targets` |
| `egp-validation/quit-crash-check/` | `QuitCrashCheck.csproj`, `project.godot` |
| `egp-validation/signal-recovery/swarm/` | `SignalRecoverySwarm.csproj` |
| `egp-validation/tests/managed-package-cache/` | `CacheCheck.csproj` |
| `egp-validation/tests/quality_addons/runner/` | `QualityAddons.csproj`, `project.godot` |
| `egp-validation/tests/quality_core/scroll/` | `ScrollRegression.csproj`, `project.godot` |
| `egp-validation/vulkan-core/` | `VulkanCoreSmoke.csproj`, `project.godot` |
| `egp-validation/vulkan-resize-recreation/` | `VulkanResizeRecreation.csproj`, `project.godot` |
| `egp-validation/vulkan-window-lifecycle/` | `VulkanWindowLifecycle.csproj`, `project.godot` |

- Replace the two `all_resources` export presets for Windows and Linux with explicit EGP target manifests. Test the scene-export project even though it has no adjacent C# project. Remove managed script export options. Verify the actual payload against the manifest. Keep editor tool folders, server-private content, build inputs, user data, caches and legacy startup settings out of client exports.
- Follow the staging chain through `egp-tools/stage-validation-project.ps1:46–67,80,94`, `egp-tools/run-test.ps1:16–47`, the validation overlay and `egp-validation/tests/quality_addons/runner/run.py:50–76,109–115,128`. Move launch selection, tests and export assertions to explicit EGP inputs. Prove they run without the old project file, MSBuild import, extension list or managed SDK before removing their producers.
- The Signal Recovery swarm project uses .NET 11, LiteNetLib and the demo protocol. Its README describes 249 bots plus one human, at least 32,768 entities and simulated impairment. Preserve distinct identities, recipient filtering, rejoin, impairment and refusal under saturation as protocol regressions. Neither a bot seat count nor an entity count qualifies the shared physics yard or proves WAN behavior.
- The managed cache project imports `NuGetPackagePolicy.cs` from the engine Mono editor tree. Archive the old policy assertion with the comparison build. Test the external C# guest compiler with a clean offline feed and prove the native host starts with neither feed nor SDK installed.

## 11 · Validation registry and baseline repairs

**Open N0 blocker.** At the selected root `f5e32ebb`, `egp-validation/tests/quality_registry.json` contains 45 distinct entries, comprising 33 source checks, four native tests and eight product runtime gates. All except the Linux shader sanitizer entry cover both platforms. Six runtime gates still request .NET and the SDK feed. Preserve those inputs for the isolated comparison where needed. Give each successor its own requirements and result.

Across the selected Git trees, 154 of the 155 distinct declared input paths exist, covering 213 of 215 references. `recipes/physics.py` was removed in `e1dffb39bc45257aee043e82823c5bc5da096216` but remains at registry lines 281 and 867. The path check in `egp-validation/tests/run_quality_registry.py:163–169` rejects an affected selection before execution, including during plan preparation. Changing the two child pins alone cannot repair this.

### First integration revision

Apply these input corrections under `egp-tools/xmake/dependencies/` except where a repository path is given. Keep existing live dependencies. Do not recreate the deleted recipe or skip a missing file.

| Entry | Proposed change to declared inputs | Source to check |
|---|---|---|
| `libraries-inventory` | Remove `recipes/physics.py` and add `acquire.py`. Keep provenance and both active recipes. | `inventory.py:22–23` imports the runner. `runner.py:17–23` imports provenance, acquisition, audio and optional recipes. |
| `build-adapter-flag-argv` | Make the same change and add `egp-engine/xmake/warnings.lua`. | Check `adapter.lua:11–25,40` and `tests/test_adapter_flag_argv.py:89–99` with its Lua helper. |
| `build-vendor-patches` | Add `provenance.py`, `acquire.py` and `recipes/audio.py`. Keep the optional recipe and patch. | `tests/test_vendor_patches.py:17–23` loads the same runner. |

A static projection of those edits resolves all 219 references to 155 distinct tracked paths with the selected children. This checks path existence and the imports above. It does not prove every transitive dependency or execute any gate. Recheck Jolt through the engine inventory. On both target systems validate the real registry, prepare every applicable entry and run the affected checks. Confirm a deliberately missing input still fails, a changed consumed input invalidates prior evidence, and unrelated entries retain their identities. Capture the revised input list, comparison results and exceptions against the clean integration commit.

### Successors for all 45 entries

Use the order in §7 and [technical §8](EGP-Technical-Specification.md). A row identifies where to carry the test intent. R6 still requires a linked case, result and retirement decision for every affected consumer. A new test name alone cannot close the old entry.

| Existing entries | Gate | Replacement and proof |
|---|---|---|
| `build-engine-generator`, `build-cpp-cache`, `build-generator-cli-ownership` | N1 / R1 and R5 | Regenerate native registration and guest bindings under clean and warm inputs. Retire GDE cache tests after replacement. |
| `build-ci-evidence`, `build-ecosystem-output`, `build-registry-contract`, `tests-internal-cpu-contract`, `secondary-physical-evidence` | N0 / R0, then R5 | Retain build receipts, input ownership, physical execution evidence and generator failures. Never grant a pass to a missing fixture. |
| `build-adapter-python`, `build-windows-resolver`, `build-adapter-flag-argv`, `build-adapter-link-plan` | N1 / R1 | Check flag propagation, tool discovery, warning policy and link plans per target without implicit host SDK discovery. |
| `libraries-inventory`, `libraries-engine-profile`, `build-module-input-hashes`, `build-vendor-patches`, `build-offline-driver` | N0 / R0, then R2 | Check inventory, hashes, patches, explicit acquisitions, offline use and the new profile split. Update the input lists below. |
| `managed-dotnet-contract`, `tooling-package-cache`, `managed-received-sdk-policy` | N2 and N4 | Restrict .NET setup and feed tests to the separate C# creator compiler. Test a host with those inputs absent. Archive old Godot SDK assertions. |
| `validation-native-export-contract`, `validation-export-request`, `validation-compatibility-retention`, `validation-host-identity`, `validation-matrix-lifecycle`, `validation-matrix-wrapper-candidate`, `validation-quality-tooling-pwsh` | R3 and R5 | Keep export identity, platform, compatibility, staging and lifecycle checks using EGP projects and manifest-bound runners. |
| `core-scroll-boundary`, `core-editor-help` | R5 | Move scrolling, help, CLI and diagnostics checks to native EGP UI and current launch flags. |
| `render-vulkan-boundary`, `render-shader-cache-stress`, `render-shader-cache-tsan` | S0–S6 | Preserve the Vulkan boundary, parallel cache and race checks through Slang conversion. Keep the sanitizer entry Linux-specific. |
| `addons-ownership-runtime`, `addons-jolt-rollback-runtime`, `jolt-default-physics`, `physics-2d` | N3 / R3–R4 | Migrate ownership, default physics, 2D and correction tests to the embedded Jolt adapters and isolated prediction spaces. |
| `managed-array-dispose`, `managed-quit-crash`, `managed-new-project` | N1–N4 | Replace CLR disposal assumptions with handle lifetime, failed startup, shutdown and fresh project checks. Preserve old disposal evidence separately. |
| `tooling-gde-coverage-all-rows`, `tooling-packaged-runtime-name`, `tooling-windows-resource`, `tooling-friflo-patch`, `tooling-friflo-patch-source` | R2, R5 and R6 | Replace GDE coverage with service coverage. Verify runtime names and OS resources. Retire Friflo patch checks with their last consumer. |
| `release-stage` | R5 / N4, then R6 / N5 | Verify installed products from clean inputs and after upgrade. Reject stale members, incorrect notices, wrong targets and missing artifacts. |
