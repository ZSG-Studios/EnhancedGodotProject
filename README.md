# EnhancedGodotProject

EnhancedGodotProject (EGP) is a desktop Godot fork and integration workspace for C# and native C++ applications. It combines a Vulkan renderer, a matching .NET SDK, physics and gameplay integrations, and receipt-bound build and validation tools.

The current code integrates these systems through the engine, GDExtensions and managed libraries. A separate architecture plan moves first-party features into engine-owned modules and services. This README distinguishes those implemented foundations from that planned migration.

## Supported profile

| Area | Current contract |
| --- | --- |
| Platforms | Linux x86_64 and Windows x64 |
| Graphics | Vulkan with Forward+ |
| Headless work | Explicit dummy rendering method and driver |
| Managed applications | Godot 4.8 Mono, .NET SDK 11.0.101 and CLR 11.0.1; stable 11.0 patch policy |
| First-party build entrypoint | Root `xmake.lua`, using the pinned xmake 3.1.3 tool |
| Languages | C# and native C++; Luau integration belongs to the planned core architecture |

Mobile, web, macOS, OpenGL/Compatibility, Direct3D 12 and Metal are outside this profile. GDScript and the retired rendering/networking paths are not application dependencies of this fork. Headless results and graphical results have separate acceptance gates.

A source commit identifies code. A usable editor or exported application also needs compatible native binaries, GodotSharp assemblies, SDK packages, generated addon bindings, runtime dependencies and their verification receipts. Qualification belongs to that exact cohort and platform.

## Release 0.1 quick start

EGP 0.1.0 is the first tagged release. It is based on Godot 4.8 (`master`, after 4.8-rc2). Download it from the [Releases page](https://github.com/ZSG-Studios/EnhancedGodotProject/releases).

| Asset | Contents |
| --- | --- |
| `EGP-0.1.0-editor-windows-x86_64.zip` | Windows x64 Mono editor with matching GodotSharp |
| `EGP-0.1.0-editor-linux-x86_64.tar.xz` | Linux x86_64 Mono editor with matching GodotSharp |
| `EGP-0.1.0-export-templates.tpz` | Windows and Linux debug/release export templates |
| `EGP-0.1.0-sdk-nuget-windows-x86_64.zip`, `EGP-0.1.0-sdk-nuget-linux-x86_64.zip` | GodotSharp, GodotSharpEditor, Godot.NET.Sdk and Godot.SourceGenerators packages. Each zip matches the packages bundled in that platform's editor; do not mix the two in one NuGet cache |
| `EGP-0.1.0-addons-windows-x86_64.zip` | The Windows addon set: the eight addons (Box2D, Box3D, FastNoise2, Friflo ECS, Glaze, LimboAI, LiteNet, Opus), the BoxLN and Friflo-LiteNet bridges and the shared C# wrapper they need, with licenses |
| `EGP-0.1.0-addons-linux-x86_64.zip` | The same set for Linux. Each zip holds the debug and release builds |
| `EGP-0.1.0-THIRD-PARTY-NOTICES.txt` | License notices for the engine, the SDK and every addon |
| `SHA256SUMS` | Checksums for every asset |

1. Install the [.NET SDK 11.0.101](https://dotnet.microsoft.com/download) or a later 11.0 patch, plus a current Vulkan GPU driver.
2. Download the editor for your platform, the export templates and `SHA256SUMS` into one folder. Verify them with `sha256sum -c SHA256SUMS --ignore-missing` on Linux (without `--ignore-missing` every asset you did not download is reported as failed). On Windows, compare the output of `Get-FileHash <file> -Algorithm SHA256` with that file's line in `SHA256SUMS`.
3. Extract the editor and start it. Create a C# project with the Forward+ renderer.
4. Install the export templates from **Editor → Manage Export Templates → Install from File**, selecting the `.tpz`.
5. If a C# project cannot restore `Godot.NET.Sdk`, extract the `EGP-0.1.0-sdk-nuget` zip for your platform and add it as a local NuGet source:
   `dotnet nuget add source /path/to/egp-sdk-nuget --name egp-0.1`
6. To use the EGP addons, extract the addon zip for your platform into your project root (it adds `addons/`). The one zip holds the debug and release builds; the editor and both exports pick the right one. The C# bindings are prebuilt; regenerating them requires a source build. To use only some addons, keep `addons/gde_shared` beside them (the C# wrappers build on it). To build the addons yourself, see [Build and validation pipeline](#build-and-validation-pipeline).

Release notes list fixes, validation results and known limits for each release.

## Policies

- [AI policy](AI-POLICY.md):
  - AI tools may write code and open pull requests.
  - Every AI-assisted commit must be useful.
  - A human maintainer reviews it line by line before merge.
  - AI assistance is disclosed.
- [Upstream sync](UPSTREAM-SYNC.md):
  - EGP tracks Godot `master`, with upstream commits synced within 24 hours.
  - EGP releases follow Godot releases on a similar schedule, 1–2 weeks behind.
- [Contributing](CONTRIBUTING.md): where changes go, how they are tested and reviewed.

## Features at a glance

The source tree uses Jolt Physics and JoltLN. The 0.1.0 archives above retain their original physics addons. Build the editor, SDK and addons from the same source revision for JoltLN.

- **Engine and editor:** Godot 4.8 Mono with a single shared Vulkan RenderingDevice and Forward+ (including SDFGI), on Windows x64 and Linux x86_64.
- **Managed runtime:** CLR 11 / .NET 11 (`net11.0`), with GodotSharp, the editor tooling, source generators and the matching SDK NuGet packages.
- **Physics:** Select `Jolt Physics` for both 2D and 3D. The engine provides both servers.
- **Required addons:**
  - LimboAI behaviour trees and state machines
  - Opus audio
  - LiteNetLib/LiteEntitySystem transport and replication
  - Friflo ECS
  - the Friflo-LiteNet replication bridge
  - JoltLN prediction and rollback over LiteNet (`joltln-compat`)
- **Optional addons:**
  - Glaze (JSON, JSONB and BEVE)
  - FastNoise2
- **Native extensions:** C++ GDExtensions through the pinned EGP-CPP bindings, generated from the matching engine API. The installed addon set gets generated C# wrappers (`Gde.Generated`).
- **Demo:** [Signal Recovery](egp-project/demos/egp_demo/README.md), a C# rover game using the physics, ECS and transport integrations. It includes a loopback multiplayer swarm.
- **Validation:** [validation suites](egp-validation/README.md) covering:
  - core, addon, render and tooling quality checks
  - Vulkan core and window-lifecycle fixtures
  - an editor/demo test matrix
  - signal-recovery transport checks
  - packaged-export runs on physical and software Vulkan

The sections below describe each system and the build in detail.

## Implemented systems

The existing integration separates rendering, simulation, state and transport so that projects can compose them explicitly:

| System | Present implementation and boundary |
| --- | --- |
| Engine and rendering | Godot scene/resource/editor infrastructure and the shared Vulkan RenderingDevice path. Platform code supplies native windows and surfaces. |
| Managed runtime and tooling | Mono hosting, GodotSharp, editor tooling, SDK packages and source generators. Compiler, analyzer and runtime products keep their own identities. |
| Physics | The engine owns 2D and 3D simulation. The managed JoltLN bridge connects prediction and rollback to LiteEntitySystem. |
| ECS | Friflo ECS and its Godot integration provide managed entity/state facilities. Projects retain explicit simulation and scene-projection responsibilities. |
| Transport and replication | LiteNetLib/LiteEntitySystem integration and the Friflo-LiteNet bridge connect transport, entity replication and project logic. |
| Behaviour and audio | LimboAI and Opus are part of the required base addon profile. |
| Optional integrations | Glaze and FastNoise2 have explicit prerequisites and checks. |
| Native addon interfaces | The pinned EGP-CPP fork, generated from the matching engine API, supports GDExtensions. The addon API dump feeds the C# wrapper generator. |

These are present integration layers. Their existence does not make them engine-core ECS services or establish every optional feature on every platform. The module inventories and individual contracts live in [EGP-GDE](https://github.com/ZSG-Studios/EGP-GDE) and [DEPENDENCIES.md](DEPENDENCIES.md).

Godot Nodes and resources continue to provide scene/editor behaviour. ECS data, physics stepping, replication and scene projection require explicit ownership and ordering; an addon host Node is not an engine-wide world scheduler. Native object, RID, managed wrapper and callback lifetimes remain part of those boundaries.

## Workspace architecture

| Path | Responsibility |
| --- | --- |
| `egp-engine` | Engine, editor, Mono templates and managed SDK sources |
| `egp-gde` | First-party addons, managed bridges, addon tests and nested vendor pins |
| `egp-gde/godot-cpp` | Pinned EGP-CPP native binding fork |
| `egp-tools` | Build orchestration, dependency adapters, code generation, validation and packaging |
| `egp-project` | Integration application and demos |
| `egp-validation` | Isolated fixture projects, validation overlays and source-backed checks |
| `egp-docs` / `egp-website` | Documentation and website source |
| `.egp-data` | Local generated build, cache, API, glue, log and disposable consumer data |

The root Git tree records exact child gitlinks. [MODULES.md](MODULES.md) records their source roles and selected revisions; [DEPENDENCIES.md](DEPENDENCIES.md) retains dependency history and attribution. Keep these source identities separate from artifact content hashes and runtime receipts.

## Why xmake owns orchestration

Root xmake targets coordinate first-party native compilation, SDK generation, addon installation, managed consumers, documentation and export packaging. Explicit targets keep a small consumer change from implicitly rebuilding every engine and vendor product.

Third-party libraries retain their native build systems behind pinned adapters. CMake and Ninja remain valid vendor backends; the .NET compiler, `.csproj`, `.props`, `.targets`, analyzers and package manifests remain product inputs. This preserves upstream build behaviour and license boundaries while giving first-party work one dependency graph and one place to select outputs.

Build outputs, generated bindings and private caches stay outside source trees. A matching editor generates the engine API and Mono glue; the installed addon profile generates its own extension API and wrappers. Generated files from another platform, feature profile or SDK version cannot be substituted merely because their filenames match.

| Public target | Purpose |
| --- | --- |
| `egp-help` | List explicit build entrypoints |
| `egp-engine` | Native Mono editor or selected template profile |
| `egp-editor` | Matching editor and GodotSharp bundle |
| `egp-sdk` | Managed API, tooling, analyzers and SDK packages |
| `egp-base-native` / `egp-base` | Required native profile and complete managed/native base profile |
| `egp-addon-bindings` | Wrappers for the selected installed addon profile |
| `egp-project` | Managed consumer compilation and package checks |
| `egp-project-import` | Explicit isolated consumer import |
| `egp-native-tests` / `egp-quality-regressions` | Selected native fixtures and registered source/tool checks |
| `egp-export-plan` / `egp-export-execute` | Export one game from a receipt-bound request (`make_export_request.py`, `export_game.py`) |
| `egp-docs` / `egp-website` | Documentation/site builds; publication and deployment are separate |

## Build and validation pipeline

Development and Git operations use the working checkout. Native compilation, SDK/addon/helper builds, editor import, headless CPU tests, transport tests and exports run on the configured build server. The build server runs two containerd containers, one per platform: a Fedora container for Linux builds and a Windows container with the native Windows x64 toolchain. Each container keeps its source, build and cache trees on its own filesystem and receives source only through Git. This preserves each toolchain's path, case, permission and file-update semantics and never compiles one platform's tree through the other's filesystem. Both containers provide software Vulkan (lavapipe) for headless GPU tests.

Each job receives frozen source and dependency selectors, isolated configuration/cache/output directories and a recorded owner. Results retain command arguments, tool/configuration identities, logs, exit status and artifact hashes. Compatible incremental objects can be reused when their inputs match. An active producer or loaded artifact stays with its owner through completion or a safe handoff.

The supported build-server profile exposes all 32 logical CPUs and OS-managed memory; each container retains its observed OS ceilings. This workflow imposes no fixed single-linker limit, application memory cap or synthetic memory-reservation gate. Toolchain and dependency changes remain explicit, separately qualified changes.

Run configuration commands on the selected build host. For example, a Linux editor profile uses a private generated root:

```sh
export XMAKE_CONFIGDIR="$PWD/.egp-data/config/linux-debug"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/global"
xmake f -p linux -a x86_64 -m debug \
  -o "$PWD/.egp-data/work/linux-debug/build" \
  --egp_graphics=vulkan --egp_mono=y \
  --egp_generated_root="$PWD/.egp-data/work/linux-debug/.egp-data"
xmake build -j"$(getconf _NPROCESSORS_ONLN)" egp-editor
```

Use a separate configuration/output namespace for Windows, with `-p windows -a x64`, and its qualified x64 compiler/SDK environment. Keep the Windows build directory under about 70 characters (for example C:\src\EGP), or enable long paths; prebuilt release assets are unaffected. Build `egp-base` and `egp-addon-bindings` against the matching editor/API/bundle when preparing an application cohort. No target installs into a live application by default.

### Build environment prerequisites

The release build was produced from a clean environment set up as follows. A source build needs the same pieces:

- **Tools on `PATH`.** xmake 3.1.3, the .NET SDK 11.0.101 (or a later 11.0 patch), CMake, Ninja and Python 3 must be found before any older system copies. The Windows addon build also needs the LLVM tools (`bin` directory) on `PATH`. The release used LLVM 23.1.3 and Ninja 1.13.2. Configuration stops if CMake is not found.
- **Isolated .NET and NuGet state.** Point `DOTNET_ROOT` at the selected SDK and set `DOTNET_MULTILEVEL_LOOKUP=0` so no other installed SDK or runtime is picked up. Give the build its own `DOTNET_CLI_HOME` and `NUGET_PACKAGES` directories so cached packages from other projects cannot satisfy a restore. Set `DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER=1` and build with `-p:UseSharedCompilation=false` so no long-lived compiler server keeps files open or carries state between builds.
- **Fresh xmake directories.** Use a new `XMAKE_CONFIGDIR` and `XMAKE_GLOBALDIR` for each platform and profile, as in the example above, and a new output directory. For a reproducible from-scratch build also pass `--ccache=n`.
- **Physical output root.** The engine source generator refuses an output root that is, or sits under, a symlink or a Windows junction. Pass the resolved physical path (for example the output of `realpath`) as the output and generated root.
- **Short Windows roots.** Keep the Windows source and output roots short (a few characters under the drive root, for example `C:\src\EGP`). Deep generated paths otherwise exceed the 260-character `MAX_PATH` limit and the compile or link fails. Enabling Windows long-path support is an alternative, but the release build did not rely on it.

For an existing qualified bundle, the public managed-consumer path can avoid another native/SDK producer:

```sh
export XMAKE_CONFIGDIR="$PWD/.egp-data/config/consumer"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/global"
xmake f -p linux -a x86_64 -m debug \
  -o "$PWD/.egp-data/work/consumer/build" \
  --egp_editor=/absolute/verified/bundle/bin/godot \
  --egp_managed_bundle_receipt=/absolute/verified/bundle/bundle-receipt.json \
  --egp_generated_root="$PWD/.egp-data/work/consumer/.egp-data"
xmake build -j"$(getconf _NPROCESSORS_ONLN)" egp-project
```

The receipt must authenticate the selected editor and current SDK package family. Same-version package caches are isolated and their extracted compiler inputs are checked. Source builds of the managed addons that use the qualified Friflo export (`egp_managed_friflo_input=qualified-export`) restore NuGet packages only from the build's local package feed (`<managed output>/feed`). Seed that feed with the Friflo third-party packages before building; otherwise restore fails with NU1101. Prebuilt release assets are unaffected. Changing a package, native API, selected addon or prepared consumer requires a new input identity and the affected checks.

Template profiles use `egp_engine_target=template_debug` with debug mode or `template_release` with release mode. Their genuine outputs, selected platform dependencies and managed package closure enter the export receipt. A native template build alone is not an exported application's runtime acceptance.

### Physical graphics acceptance

Physical GPU hosts consume immutable server-built binaries, matching symbols, managed/runtime files, addons, fixtures and guard helpers. Linux graphics runs use the designated Linux GPU host; Windows graphics runs use the designated Windows GPU host. They do not compile helpers, import projects, run CPU suites or create exports as a shortcut.

Visible runs select `--rendering-method forward_plus --rendering-driver vulkan`. Guarded tests require NoFocus before window creation, denial/observation of sockets including loopback, exact executable identity and owned process/window cleanup. Numerical pixel/readback checks, Vulkan validation, native-window lifecycle and full diagnostic logs are separate from a process returning zero.

Headless CPU work selects `--headless --rendering-method dummy --rendering-driver dummy`. RenderingDevice fixtures that create an explicit software Vulkan device record that device separately. Neither dummy execution nor software-device success replaces physical Vulkan qualification.

Native compilation, SDK compilation, helper checks, managed consumers, normal-editor graphics, genuine export and packaged runtime/GPU checks retain distinct receipts. Reuse unchanged evidence with an explicit input join; keep required changed-boundary and product gates open until they actually pass. Authored platform skips remain visible. GitHub Actions is intentionally disabled for this workflow; source pushes do not imply hosted validation, site deployment or downstream activation.

## Planned engine-core foundations

The next architecture target is to make first-party features engine-owned built-in modules and services, with shared world/lifetime/scheduling contracts. It is a design and migration programme, not a feature obtained by renaming an addon or changing the build graph.

| Foundation | Planned responsibility |
| --- | --- |
| Core types and capability registry | Typed handles, generation/epoch rules, feature identity, error/value/buffer ownership and readiness states |
| World and runtime services | Engine-owned world lifecycle, service instances, command buffers and explicit simulation phases |
| ECS/scene integration | Stable entity/object relationships, scene projection, prefab/persistence/streaming and fixed-step ownership |
| Built-in feature modules | A single canonical registration/implementation for migrated first-party features while preserving vendor APIs, pins and notices |
| Public C ABI | A versioned engine-wide service boundary with explicit capability, handle, allocator and lifetime contracts |
| Generated language frontends | Consistent Luau, C# and C++ interfaces/types from one reviewed operation/type description |

The existing GDExtension C interface and generated addon wrappers remain current integration mechanisms. The planned public C ABI is a broader engine-service contract. Current GodotSharp/source generation and EGP-CPP bindings do not establish that future ABI or a shipped Luau runtime.

The rationale is shared authority: one simulation scheduler, one physics owner per world, one feature/type registry and explicit native/managed lifetimes. Scene, editor, rendering, serialization, exported startup and language bindings must agree on those contracts. A C boundary alone cannot turn managed ECS/transport implementations into a native backend or remove their runtime dependencies.

Migration therefore needs per-feature implementation, generated API compatibility, lifecycle/reload and persistence checks, and supported platform/package qualification. Existing scene/rendering behaviour and required attribution remain constraints. The current addon/runtime profile remains separately usable while those foundations are implemented and verified.

## Checkout and worktree boundaries

Work in the repository/worktree assigned to the change. Check `git rev-parse --show-toplevel`, `git status` and `git worktree list` before editing. Keep canonical development sources, isolated source-review worktrees and immutable build snapshots distinct; preserve their starting changes and active consumers.

Publish child commits before advancing root gitlinks. A downstream application owns physical installation, application acceptance, activation and retirement of its previous inactive installation. Repository publication does not switch a running application or qualify a different artifact.

## Attribution and redistribution

The integration repository's [LICENSE](LICENSE) applies to its owned source. Engine, binding, addon, managed package and vendor components retain their respective licenses and notices. Keep upstream history, exact dependency pins and required attribution with redistributed outputs. Optional or locally available dependencies can carry additional redistribution conditions.

Keep generated binaries, caches, credentials, private host configuration, paid/private assets and internal coordination records outside public source. Website source publication and website deployment have separate scopes.
