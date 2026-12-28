# Friflo ECS GDE

The Godot addon combines the native `FrifloEcsHost` node with a managed `EntityStore` adapter. The library is built from the pristine, direct [Friflo.Engine.ECS upstream checkout](https://github.com/friflo/Friflo.Engine.ECS/tree/3929d8ea29c1f80baa48fc21866969a198f321c9). Update the upstream pin and the installer together when deliberately reviewing a new revision.

## Install and consume

Build and install the native GDE first. Then install the managed build into the same addon directory. Run the steps for the same build configuration.

```powershell
pwsh -File egp-gde/gde-friflo-ecs/managed/install.ps1 -Configuration Debug `
  -AddonPath egp-project/addons/gde_friflo_ecs
```

The installer builds outside the upstream checkout. It stages `Friflo.Engine.ECS.dll`, its three Friflo.Json runtime dependencies, and `GodotFrifloEcs.dll`. The installed `managed/friflo-provenance.json` records the source commit, assembly identities, SHA-256 hashes, and NuGet package hashes. The package contains upstream license and dependency attribution files. The upstream ECS library is MIT. The three Friflo.Json packages declare LGPL-3.0-only. See [NOTICE.txt](managed/NOTICE.txt) for the exact source pins and license texts. External binary distribution requires review.

The EGP C# SDK imports `addons/gde_friflo_ecs/FrifloEcs.References.props` by itself when the addon is at that path; a project needs no line for it. An addon elsewhere is imported from the C# project. The props resolve dependencies relative to their own physical addon directory. Game code, FrifloLiteNet, and JoltLN use the same installed `EntityStore` type. FrifloLiteNet uses `GdeProjectDir` to install into a separate game checkout and allows an explicit `FrifloEcsAddonPath` override.

Managed build outputs and the default NuGet package cache are under `.egp-data/build/managed/gde-friflo-ecs`. Pass `-ArtifactsPath` to isolate build outputs further or set `NUGET_PACKAGES` to reuse an existing package cache. The standalone Godot fixture uses its own `.godot` runtime directory.

## Godot lifecycle

```csharp
var world = new Gde.Friflo.FrifloEcsWorld();
world.PhysicsTick += (delta, tickIndex) => Step(world.Store, delta);
AddChild(world);
```

Add the world while constructing the game scene and subscribe before physics ticks begin. Use `ResetStore()` to create a fresh store on restart. Retain entity handles only while using their originating store. The adapter consumes one native callable invocation per selected physics tick. The native host detaches on tree exit and the adapter reattaches it on re-entry, restarting tick numbering while retaining the same store.

## Standalone verification

Copy `tests/` to an isolated Godot project, install the matching native and managed addons under `addons/gde_friflo_ecs`, and set the local Godot SDK package feed if the project moves outside this checkout. Build `FrifloEcsManagedSmoke.csproj`, import the Godot project, and run `res://managed_smoke.tscn` headlessly. The scene verifies native attach/detach, single delivery, accumulated physics delta, real ECS mutation, store reset, and re-entry. A passing run prints `FRIFLO_ECS_MANAGED_SMOKE PASS`.
