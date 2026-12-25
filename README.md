# EGP-GDE build and integration

Supported runtime targets are **Windows x64 and Linux x86_64, Vulkan, Forward+**, using the matching EGP 4.8 Mono editor and .NET 11 SDK. macOS/Metal, Direct3D 12, Compatibility/OpenGL and GDScript are outside this product contract. Use C# or native C++; keep upstream and historical platform material as reference. Headless CPU fixtures use the dummy method/driver and do not qualify Vulkan rendering.

Use the integration workspace root `xmake.lua` for all first-party native, managed and binding orchestration. EGP-CPP is the pinned fork under `egp-gde/godot-cpp`; native vendor build systems remain behind the dependency adapters. Retired first-party CMake/SCons files are not supported entrypoints.

## EGP 0.1 at a glance

EGP-GDE holds the first-party addons of [EnhancedGodotProject](https://github.com/ZSG-Studios/EnhancedGodotProject). Install steps for the 0.1 release are in the [quick start](https://github.com/ZSG-Studios/EnhancedGodotProject#release-01-quick-start).

| Profile | Addons |
| --- | --- |
| Required base (`egp-base`) | Box2D and Box3D physics servers, LimboAI, Opus, LiteNet (LiteNetLib/LiteEntitySystem), Friflo ECS, the Friflo-LiteNet bridge, BoxLN rollback |
| Optional (`egp-addons-all`) | Glaze (JSON/JSONB/BEVE), FastNoise2 |

C# wrappers for the installed addon set are generated into `Gde.Generated`. The addons' own C# classes build on `addons/gde_shared`, so copy that folder with any addon you take on its own. Native addons use the pinned EGP-CPP bindings generated from the matching engine API. Prebuilt addon packages are 0.1 release assets: one zip per platform (Windows x64 and Linux x86_64), with the debug and release builds of the eight native addons, their C# wrappers and licenses. The [release quick start](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/README.md#release-01-quick-start) lists them. The targets below build the same addons from source.

Contributions follow the EGP [contributing guide](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/CONTRIBUTING.md) and [AI policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/AI-POLICY.md). AI tools may write code and open PRs. Every AI-assisted commit must be useful, disclosed, and reviewed line by line by a human maintainer. Vendor libraries keep their upstream pins and licenses. EGP's [upstream sync policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/UPSTREAM-SYNC.md) covers the engine and bindings these addons build against.

## Configure and build

Use xmake 3.1.3 or the qualified isolated tool documented by the workspace. Set a private `XMAKE_CONFIGDIR` and `XMAKE_GLOBALDIR` under `.egp-data/cache/xmake`; do not share mutable configurations between active builds.

```sh
xmake f -p linux -a x86_64 -m debug --egp_graphics=vulkan --egp_generated_root="$PWD/.egp-data/tests/addons/.egp-data" --egp_editor=/absolute/verified/editor
xmake build -j32 egp-base
xmake build -j32 egp-addon-bindings
```

On Windows use the same targets from the x64 compiler/SDK environment with `-p windows -a x64`. Linux and Windows require their own qualification; macOS is unsupported. Without an explicit editor/API override, generators depend on the matching `egp-editor` bundle. An override is an engineering input; verify its exact native/API/SDK provenance. Never point migration output at a live game or DWP payload.

`egp-base-native` builds six required native addons and stages BoxLN source. `egp-base` adds the three managed libraries, retaining pristine Friflo and package checks. `egp-addons-all` includes Glaze and FastNoise2 and fails on unsupported/missing prerequisites. Build individual `egp-addon-<name>` targets for modular selection. No dependency acquisition or upgrades occur implicitly.

Visible editor/game runs select `--rendering-method forward_plus --rendering-driver vulkan` on both supported platforms. Windows builds and CPU/import/network checks run on the assigned build server; a GPU-only host consumes qualified artifacts. Use `--headless --rendering-method dummy --rendering-driver dummy` for isolated CPU fixtures.

## Managed .NET 11 contract

First-party managed adapters and C# fixtures target only net11.0. Consume the
matching privately qualified Godot 4.8 SDK11/editor packages in an isolated feed
and output namespace. Existing net10 artifacts and package caches retain their
original identities; the unchanged package ID/version does not authorize
overwriting an old feed. Prebuilt bindings requires a declared stable
Microsoft.NETCore.App 11.0.1 runtime, net11.0 and explicit LatestPatch policy
for csgen. Other versions/policies and prereleases are rejected.
The generator project lives in integration-owned egp-tools/gde-csgen; its
migration and SDK output are dependencies, not GDE-owned source.

Godot.SourceGenerators is a compiler-host analyzer, not a game runtime assembly.
Keep OutputItemType=Analyzer / ReferenceOutputAssembly=false and the producer's
justified netstandard host target. LiteEntitySystemAnalyzer is a pinned
third-party compiler plugin; its package bytes and target remain unchanged.
There is no GDE-owned analyzer csproj to retarget. Actual analyzer loading and
generation must pass under SDK11; old compiler results do not qualify it.
No analyzer suppression is added.

Friflo's owned installer selects net11 output from pristine pinned upstream and
builds the net11 adapter. The optional LiteEntity reset-overlay recipe selects
net11 in a disposable source copy under exact SDK11.0.101 and its11.0.1 reference
pack; old net8 reference-package hashes are neither reused nor invented.
Reviewed vendor source/patch/package pins remain; the actual reference assembly
hash enters its receipt. Default published-package packaging stays separate.
The workspace managed producer owns reference/package qualification and must
supply matching SDK11 inputs before actual consumers are accepted.

## Module layout and dependency rules

```
gde-<name>/
├── xmake.lua             first-party source/dependency declaration
├── build_profile.json    engine classes consumed by EGP-CPP
├── src/                  first-party native/managed implementation
├── tests/                fixture sources
├── csharp/               optional authored compatibility wrappers
├── doc_classes/          optional class reference XML
├── NOTICE.md             vendor pins/attribution where supplied
└── <vendor>/             pinned vendor tree, its build and license unchanged
```

`egp_gde_addon` in `xmake/addons.lua` provides shared compilation, docs and isolated installation. Vendor targets `egp-vendor-<id>` provide qualified include/library paths; native tool invocation is permitted only inside those vendor adapters. Keep the selected precision, compiler ABI and Windows MT CRT aligned. Create Godot values only after extension initialization. Generic Python API/profile/interface/docs/header generators and .NET product metadata are retained.

## Outputs and consumers

| Output | Default destination |
|---|---|
| Native libraries/objects/generated API/docs | `.egp-data/build/xmake/<plat>/<arch>/<mode>/gde/` |
| Installed native/managed/BoxLN/bindings payload | `.egp-data/build/xmake/<plat>/<arch>/<mode>/install/project/addons/` |
| Editor-hash keyed engine-only API cache | `.egp-data/cache/godot-api/<editor-sha256>/` |

`egp_generated_root` relocates all GDE callback output and `egp_install_prefix` overrides the isolated installation project. Shared `GdeObject.cs` has one producer, `egp-gde-shared`. Preserve runtime `.gdextension` manifests, authored build profiles, fixture data, managed csproj/props/targets/analyzers and licenses. These product interfaces are not obsolete build graphs.

`egp-addon-bindings` dumps the selected installed set in a scratch project with headless dummy renderer arguments and runs `egp-tools/gde-csgen`. Normal production emits `addons/gde_shared/csharp/GdeGenerated.cs` in namespace `Gde.Generated`. The explicit prebuilt-input path instead writes `<data-root>/build/xmake/<plat>/<arch>/<mode>/bindings/prebuilt/<manifest-sha256>/GdeGenerated.cs`, outside the immutable input prefix; see the [prebuilt consumer contract](xmake/README.md#prebuilt-public-binding-consumer). Rebuild the managed consumer after changing extension API. Engine-only API/profile generation uses `egp-cpp-generate`; compiler-only SDK consumer targets are `egp-cpp-tutorial` and `egp-cpp-tests`.

## Modules

| Module | Wraps | Kind |
|---|---|---|
| `gde-glaze` | Glaze (JSON) | C++ GDExtension |
| `gde-fastnoise2` | FastNoise2 | C++ GDExtension |
| `gde-opus` | libopus | C++ GDExtension |
| `gde-limboai` | LimboAI at commit `fb3ff803` | C++ GDExtension |
| `gde-box2d` | Box2D v3.3.0 (godot-box2d) | C++ GDExtension, 2D physics server, with snapshot and restore for rollback |
| `gde-box3d` | Box3D (on a godot-box2d base) | C++ GDExtension, 3D physics server, with the Box3D-native API behind `Box3DNative` |
| `gde-litenet` | LiteNetLib and LiteEntitySystem | Native extension and managed assemblies |
| `gde-friflo-ecs` | Friflo.Engine.ECS | Native Godot host and managed assemblies |
| `gde-friflo-ln-compat` | Friflo ECS entity replication over LiteNet | Managed bridge |
| `gde-boxln-compat` | Box2D and Box3D prediction and rollback over LiteEntitySystem | C# sources |


## Validation

```sh
xmake build -j32 egp-native-tests
xmake build -j32 egp-cpp-tests
```

Native fixture aggregation is socket-free; CPP tests compile/link the extension only and do not execute the unsupported GDScript suite. The optional target `egp-fastnoise2-check` retains its actual platform gate. Scene/game/GPU/network tests are separate scheduled acceptance and must use isolated payloads. Windows editor import remains gated because debugger/IDE initialization can open listeners.

See [xmake details](xmake/README.md) for target/receipt contracts and qualified consumer usage. Platform/source provenance and current acceptance evidence are recorded locally; documentation changes do not establish Debug/Release compilation, runtime or clean published-build acceptance.
