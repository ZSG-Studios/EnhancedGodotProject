# EGP extension upstream tracking

Initial audit: December 2, 2026. Current build entrypoints are modular xmake; dated CTest/build logs below remain historical evidence and do not qualify the replacement graph. No recurring review or publication job is created by these instructions. Paths in the inventory are relative to `egp-gde/` unless stated otherwise. A source revision identifies the inspected checkout or dependency pin. It does not establish what was built into the installed addon. Candidate refs were checked through GitHub without fetching into the workspace. Git status was read with optional locks disabled and repository-specific trust for the command.

## Source inventory

| Component and source directory | Upstream and watched ref | Local source revision or build pin | EGP integration and upstream exclusions | Focused verification before promotion |
|---|---|---|---|---|
| Friflo ECS, `gde-friflo-ecs/Friflo.Engine.ECS` | [friflo/Friflo.Engine.ECS](https://github.com/friflo/Friflo.Engine.ECS) `main` | `3929d8ea29c1f80baa48fc21866969a198f321c9` | Clean checkout from the direct upstream origin. EGP builds `FrifloEcsHost` for Windows x64 and installs the .NET 11 assemblies and MSBuild props. The managed adapter owns the entity store. | Required `friflo-ecs-host` matrix case, `ecs-physics`, `ecs-litenet`, and Base readiness |
| LiteNet, `gde-litenet` | No wrapper remote or commits; [RevenantX/LiteNetLib](https://github.com/RevenantX/LiteNetLib) and [RevenantX/LiteEntitySystem](https://github.com/RevenantX/LiteEntitySystem), `master` for source awareness and published NuGet releases for updates | Build uses LiteNetLib **2.1.5** and LiteEntitySystem **1.3.0** in `src/GodotLiteNet.csproj`. Clean reference checkouts at `f5a2ed752597b45e16e4afc575a98d331dfbbe2f` and `81d047aaa7c379983564cec9d07d435b54fb282b` respectively | Local native Godot transport node, managed transport adapter, installed assemblies and MSBuild references. Keep both managed release pins explicit. The game consumes installed managed references. | `litenet`, `ecs-litenet`, `joltln-2d`, `joltln-3d` |
| Friflo–LiteNet, `gde-friflo-ln-compat` | EGP-local; track Friflo ECS and LiteNet inputs above | Local source, no independent upstream pin | Managed host-authoritative replication bridge. The Base and All builds install it after LiteNet and Friflo ECS. | `ecs-litenet` |
| JoltLN, `gde-joltln-compat` | EGP-local; uses engine Jolt and LiteNet | Local source, no independent upstream pin | Managed prediction and rollback for Jolt Physics in 2D and 3D. | `rollback-2d`, `joltln-2d`, `joltln-3d` |
| LimboAI, `gde-limboai` | [limbonaut/limboai](https://github.com/limbonaut/limboai) `master` | `fb3ff803e97c0f0fd49f57c9b7ffb1f949f2c048` (1.10.0-dev, after the 1.9.0 release) | Local CMake preset/profile, addon manifest and entry symbol, relocated icon lookup, C# helpers and generated bindings. Upstream demo and platform tooling are present in the checkout and outside the EGP CMake integration. Coordinate with active LimboAI work. | `limboai`; generated bindings scene when API changes |
| Opus, `gde-opus/opus` | [xiph/opus](https://github.com/xiph/opus) `main` | `02ba31e11009478dfde4a0604f2e56a8cefd7548` | Clean vendor clone. EGP codec and stream wrappers with float API; DRED, OSCE and deep PLC are disabled, and MSVC uses the static runtime. See the separate installation status below. | Module xmake fixtures, `opus`; generated and hand-written binding scenes when API changes |
| Glaze, `gde-glaze/glaze` | [stephenberry/glaze](https://github.com/stephenberry/glaze) `main` | `ee58258b2dc940ee073d4661b0991181d6340589` | Clean vendor clone; local Godot JSON adapter and C# wrapper. | Module xmake fixtures and generated and hand-written binding scenes |
| FastNoise2, `gde-fastnoise2/FastNoise2` | [Auburn/FastNoise2](https://github.com/Auburn/FastNoise2) `master`; [Auburn/FastSIMD](https://github.com/Auburn/FastSIMD) default `HEAD` for awareness | FastNoise2 `c35d6041ce7efc05bc84e26d762f6a38d2dcc71e`; FastSIMD `f7e9ce6fca475731c0a3c115ec29dcfd36886b2a` pinned by FastNoise2 CMake | Clean FastNoise2 vendor clone; local generator and C# wrapper. Keep clang-cl on Windows and track FastSIMD through the parent pin. | Module xmake fixtures and generated and hand-written binding scenes |
| Shared ABI, nested `egp-gde/godot-cpp` | [godotengine/godot-cpp](https://github.com/godotengine/godot-cpp) `master` | `8d1af3a2228a9a89584bf688179102b9d5745b4c`, which contains upstream `7d69bf21` (4.8-stable API sync) | Keep the fork's regenerated 4.8 API JSON, CMake/build/CI adaptations, removed legacy API JSONs and Android/iOS/visionOS/web tooling removals. Shared EGP inputs include `cmake/gde.cmake`, `csharp/GdeObject.cs` and the generated bindings in `egp-project/addons/gde_shared`. | Rebuild affected native addons and run all applicable module, bindings and readiness checks |

## Retired physics addons

These rows preserve the previous source pins and verification scope.

| Component and source directory | Upstream and watched ref | Local source revision or build pin | EGP integration and upstream exclusions | Focused verification before promotion |
|---|---|---|---|---|
| Box2D, `gde-box2d` and `gde-box2d/box2d` | [erincatto/godot-box2d](https://github.com/erincatto/godot-box2d) `main`; [erincatto/box2d](https://github.com/erincatto/box2d) `main` | Integration `c5f55cb7dbc7362cb1941526a7d82b596cbb9b67`; native `1b7aa84014e40caeb90cd80523d08f1473a2ebbc` | Local CMake/addon layout, rollback snapshot/restore/manual stepping with topology checks, shape move ownership fix, native API and C# wrappers. Upstream demo, including GDScript, and upstream CI/project extras removed from integration. Native checkout clean. | Module xmake fixtures, `ecs-physics`, `rollback-2d`, `boxln-2d` |
| Box3D, `gde-box3d` and `gde-box3d/box3d` | [erincatto/godot-box2d](https://github.com/erincatto/godot-box2d) `main` as port reference; [erincatto/box3d](https://github.com/erincatto/box3d) `main` | Integration inherited `c5f55cb7dbc7362cb1941526a7d82b596cbb9b67`; native `804557eb957ae77454c33f09b34a23bd4ffb0708` | Local 3D physics port replaces the original 2D server and excludes its demo and CI/project extras. Retain the native API, C# wrappers, rollback, and live snapshots. The native tree contains modified `src/CMakeLists.txt` and untracked `src/live_snapshot.c` and `.h`, despite its notice describing an unmodified clone. | Module xmake fixtures, `ecs-physics`, `boxln-3d` |
| BoxLN, `gde-boxln-compat` | EGP-local; track Box2D, Box3D and LiteNet inputs above | Local source, no independent upstream pin | Managed prediction and rollback shim for both servers, including topology changes and visual smoothing. | `rollback-2d`, `boxln-2d`, `boxln-3d` |

## Friflo ECS build and distribution

Use the matching EGP Mono editor and .NET 11 SDK for Windows x64. From the
workspace root, configure xmake for the selected supported platform, x86_64 and
`debug` or `release`, then run `xmake build -j1 egp-managed-addon-gde-friflo-ecs`.
`egp-base` and `egp-addons-all` include the required native/managed host and
Friflo–LiteNet bridge, with a shared isolated staging prefix. These aggregates
require their complete profile acceptance; compilation alone does not activate a game. The upstream installer checks the direct origin,
the exact revision and a clean checkout before building.

The installed `addons/gde_friflo_ecs/FrifloEcs.References.props` resolves
the same `Friflo.Engine.ECS.dll` and JSON dependencies for managed consumers.
Projects that need only the ECS assemblies can set
`FrifloEcsIncludeAdapter=false` before importing the props. The live EGP
game project imports the installed props. The retained Friflo drone fixture
creates its own `EntityStore` from the managed assembly in the staged
validation project. Signal Recovery uses
`Gde.Friflo.FrifloEcsWorld` from `GodotFrifloEcs.dll` and receives physics
ticks from the native `FrifloEcsHost`.
[Signal Recovery instructions](../egp-project/demos/egp_demo/README.md) ·
[Godot scene](../egp-project/demos/egp_demo/egp_demo.tscn)

Friflo.Engine.ECS carries Ullrich Praetz's MIT notice. The restored NuGet
metadata for `Friflo.Json.Fliox`, `Friflo.Json.Fliox.Annotation`, and
`Friflo.Json.Burst` identifies version `1.0.4`, author Ullrich Praetz, and
`LGPL-3.0-only` for each DLL. The local installer records assembly hashes,
the package versions and NuGet hashes in `managed/friflo-provenance.json`
and supplies the ECS license and dependency notice. External distribution
of bundled binaries remains a separate review.
[Friflo JSON source](https://github.com/friflo/Friflo.Json.Fliox/tree/6ac89217ad3ea66f11abfd756a0af323d63315ff)
· [LGPL-3.0-only text](https://licenses.nuget.org/LGPL-3.0-only)

The isolated Windows x64 native Debug and Release builds linked the host
against the matching EGP editor API. Each build passed all 22 Godot host
checks, including attachment, tick divisor and accumulated delta, pause,
disable, detach and tree exit. The logs are under
`.egp-data/logs/friflo-ecs-native`. Isolated managed Debug and Release
installs built the adapter and produced provenance manifests. All five
installed DLLs in each configuration matched those manifests. The three
JSON DLLs in both installs also matched the restored NuGet packages'
`net8.0` assemblies byte for byte. Each installed combination passed
all nine managed Godot checks, covering ECS updates on native ticks,
store reset, runtime detach and reattachment. The managed install and
smoke logs are under `.egp-data/tests/friflo-gde-managed/logs`.

The Windows x64 compatibility runs against the installed assemblies passed
all 12 matrix rows and 4,936 assertions in each of Debug and ExportRelease.
Both Godot identity probes confirmed that the adapter and Friflo–LiteNet
bridge use the exact same `EntityStore` type and that only one
`Friflo.Engine.ECS` assembly is loaded. The focused matrix case
`friflo-ecs-host` is required and runs
`res://tests/friflo_ecs/test_friflo_ecs_host.tscn`. The compatibility and
identity logs are under `.egp-data/tests/friflo-gde-managed/logs`.

The Windows x64 serial Debug Base readiness run with the Friflo host passed
all eight scenes and 162 checks. Signal Recovery completed all three cores
in the Base, All, and Release solo profiles. Its Base mission matrix also
passed all three modes: solo, listen-server with clients, and dedicated-server
with a client. The run logs are under
`.egp-data/tests/signal-recovery/friflo-host-check`.

## Pin update, December 24, 2026

The inventory above lists the updated pins. Box2D, Box3D, Opus, Glaze and LimboAI moved to the upstream heads; FastNoise2, Friflo ECS and LiteEntitySystem were already there. The logs and results elsewhere in this file belong to the earlier pins. The new pins have not been built or tested yet. The commits, checks and open points are in the [sync record](egp-upstream-sync.md).

## Proposal: LiteNetLib 2.1.6

Not decided. LiteNetLib stays at 2.1.5 (`aa6d03e5`) until this is approved.

What it brings, read from the source changes: the connection accept packet is sent after the peer is added to the list; peer removal in `ManualUpdate` takes the lock; peers are found again in manual mode with native sockets; the merge buffer is flushed before a packet too large to merge; `NetSerializer` handles null arrays, lists and nested classes; arrays too long for their 16-bit length now throw instead of being cut off.

What it needs:

1. **Package.** `LiteNetLib` 2.1.6 from nuget.org is a download and needs approval. Then update version, sha256 and bytes in `xmake/managed/third-party-packages.lock.json`, and the DLL hash in `xmake/release/third-party-allowlist.json`.
2. **Pin.** The submodule `gde-litenet/LiteNetLib` must move to `e456764a8c3748e0a2112adf370fe648d07341b0`, the commit named in the 2.1.6 package. The lock file requires that match. The later fix `500a63c` (interrupted receive on native sockets) is not in the package.
3. **References.** `gde-litenet/src/GodotLiteNet.csproj` and its README, DEPENDENCIES.md, MODULES.md, SECURITY-ADVISORIES.md, and the version and commit in `test_package_cache.py` and `test_package_addons.py`. A lookup of 2.1.6 in the OSV database on December 24, 2026 found no advisory.
4. **Tests.** The package cache and addon package tests, a managed build, then `litenet`, `ecs-litenet`, `joltln-2d` and `joltln-3d`. LiteEntitySystem 1.3.0 must load with 2.1.6. Also test a 2.1.5 client against a 2.1.6 server: a null nested class is now written as a new instance, which changes the bytes sent.

## Initial remote comparison

- At the initial audit, Opus `main` was six commits ahead of the original vendor pin. The changes touch `src/opus_encoder.c`. They have since been promoted to the local source checkout. [Compare](https://github.com/xiph/opus/compare/ba1d664ca860a1154afa31081cd2a3f72fc8f2b1...20d68ddd27e124a046f77b27c9cc7b97e9605044)
- FastSIMD is eight commits ahead of the FastNoise2 transitive pin at `1059f95cfda54910c252a038eb52466253a740cc`. The comparison includes dispatch, SIMD implementations, and tests. FastNoise2's own watched ref matches its checkout. Track independently for visibility and review any proposed override through the FastNoise2 gate. [Compare](https://github.com/Auburn/FastSIMD/compare/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a...1059f95cfda54910c252a038eb52466253a740cc)
- The other 12 watched Git refs matched their observed checkout revisions. The LiteNet comparisons cover source refs only. Published NuGet release availability and installed binary provenance were outside this source audit.

## Opus and FastSIMD candidate follow-up

The logs named here were local scratch files and are not published.

### Opus

- Staged `20d68ddd27e124a046f77b27c9cc7b97e9605044` on `egp/opus-20d68ddd` in the isolated vendor checkout. The six upstream commits only change `src/opus_encoder.c`, including DTX, SILK bandwidth and CELT transitions. The diff passed `git diff --check`. The EGP build used its existing wrappers and codec options.
- Windows Debug native and managed builds passed. The module CTest log identifies libopus `1.6.1-117-g20d68ddd` and reports 1/1 passing. The upstream encoder CTest log reports 1/1 passing, including the encoder regression routine. The Godot Opus scene passed 17/17.
- The final base readiness run passed 8/8 scenes and 162 checks. The initial scratch import did not finish, so the test used copies of the existing LimboAI icon import artifacts. A BoxLN 3D interpolation assertion failed on two earlier runs. Four alternating baseline and candidate comparisons passed for each DLL, and the final base run passed the assertion.
- On December 2, 2026, the isolated Windows Release build passed module CTest (1/1) and the Godot Opus runtime gate (17/17). The runtime check temporarily mapped the scratch editor's Windows debug feature to the candidate Release DLL and then restored the scratch manifest.
- The main vendor checkout was fast-forwarded from `ba1d664ca860a1154afa31081cd2a3f72fc8f2b1` to `20d68ddd27e124a046f77b27c9cc7b97e9605044`. The installed Debug and Release DLL hashes matched before and after promotion. The running preview retained its current binaries. Candidate DLLs are in the isolated project's addon.

### FastSIMD

- Evaluated `1059f95cfda54910c252a038eb52466253a740cc` by overriding the dependency source only in the scratch build. The build resolved FastSIMD to that checkout, built with clang-cl, and passed module CTest on the host's AVX512 dispatch path. The generated and hand-written binding scenes both passed with both candidate DLLs loaded in the isolated project.
- The live FastSIMD pin stays at `f7e9ce6fca475731c0a3c115ec29dcfd36886b2a`. FastNoise2's watched revision still selects that exact commit. A committed override would detach the dependency from the parent's tested selection. Retest when FastNoise2 advances its pin or the coordinator approves an explicit EGP override.

## GitHub publisher handoff

The six-commit Opus source range above is reviewed and promoted locally. In a publishing checkout, include the Opus vendor revision or reviewed `godot-gdext/gde-opus/opus/src/opus_encoder.c` delta according to how that repository tracks vendor source, plus this tracker, `godot-gdext/gde-opus/NOTICE.md`, `godot-gdext/gde-opus/REFERENCES.md`, and the Opus source row in `egp-project/README.md`. Build logs and binaries live in the isolated workspace. GitHub commit and push belong to the separate 30-minute workflow.

## Assigned upstream review and promotion

1. Read the source directory, watched URL/ref, full baseline SHA or package version, downstream consumers, and focused gate from this inventory. For LiteNet, check published NuGet versions and watch its source refs separately. For FastSIMD, preserve awareness of the difference between its own default ref and the parent CMake pin.
2. Query refs without mutating the shared workspace. For movement, record UTC observation time, baseline and candidate revision, ahead/behind or unknown ancestry, relevant changed paths, overlap with EGP changes or exclusions, and the comparison URL. Include the active owner or coordination hold and any access or provenance gap. Report these findings to the coordinator for dispatch.
3. Prepare any approved update in a dedicated sync worktree or isolated checkout with the required nested source trees. Preserve the local integration delta and the fork's intentional feature removals. Coordinate binary installation, editor imports and shared binding generation before promotion.
4. Build affected modules through `xmake build -j2 egp-addon-<module>` from an explicitly configured matching workspace. Run the registered `egp-test-<fixture>` targets and `egp-native-tests` at `-j1`, keeping platform and optional-fixture qualification separate. Native test registrations live in `egp-tools/xmake/validation/native-tests.json`; no first-party CMake/CTest orchestration is needed. Third-party adapter tools and pinned build metadata remain intact. Run the full Base gate and the focused scenes above against a [staged validation project](../egp-validation/README.md). Run `tests/test_generated_bindings.tscn` and `demos/gde_bindings/gde_bindings_check.tscn` there with the required optional addons when applicable. Require the documented completion markers and successful exits. Run binding generation through its assigned owner after affected native builds.
5. Record the accepted upstream revision, retained EGP changes, source application state, build and test evidence paths, and the installed revision when known. Advance the applied baseline only after coordinator-approved promotion.
