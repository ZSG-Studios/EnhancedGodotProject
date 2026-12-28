# Friflo ECS and LiteNet for Godot

`FrifloNetSession` is a C# Godot node that connects an existing Friflo `EntityStore` to the transport from `gde-litenet`. Add a project reference to `src/FrifloLiteNet.csproj`. For the normal workspace build, run `xmake build egp-managed-addon-gde-friflo-ln-compat` from the configured integration root. It consumes the qualified LiteNet/Friflo prerequisites and stages the assembly into the shared isolated install prefix. Direct project installation via `InstallFrifloAddon` is an explicit standalone integration path, not the default build.

For the normal xmake route, let `<managed-root>` be `<generated-root>/build/xmake/<plat>/<arch>/<mode>/managed`; `<generated-root>` is the selected `egp_generated_root`, or `<workspace>/.egp-data` by default. The prepared library sources are `<managed-root>/addon-source/friflo-ln-compat`, build output is `<managed-root>/addon-build/friflo-ln-compat`, and compiler intermediates are `<managed-root>/addon-intermediates/friflo-ln-compat`. The generated Godot package feed and restore configuration are `<managed-root>/feed` and `<managed-root>/NuGet.Config`. Managed commands default to `<managed-root>/nuget-packages`; addon-source and consumer builds use the feed-keyed `<managed-root>/consumer-packages/<feed-digest>` cache instead. The installer stages `FrifloLiteNet.dll` under `<install-prefix>/addons/gde_friflo_ln_compat/managed`.

The separate standalone `.csproj` route uses the defaults in `Directory.Build.props`: `.egp-data/build/managed/gde-friflo-ln-compat` for `ArtifactsPath` when neither it nor `GodotProjectDir` is set, and its `packages` subdirectory for `RestorePackagesPath` when neither that property nor `NUGET_PACKAGES` is set. Explicit caller settings override those defaults; they are not the normal xmake output/cache layout. The standalone Godot check uses its own `.godot` runtime directory.

```csharp
using Friflo.Engine.ECS;
using Gde.FrifloLN;

var session = new FrifloNetSession();
AddChild(session);

// Host process
var store = new EntityStore();
if (session.Host(store, port: 7777) == Godot.Error.Ok)
{
    Entity entity = store.CreateEntity();
    long id = session.Publish(entity, new byte[] { 10 });
    session.PublishState(id, new byte[] { 20 });
}
```

On a client, subscribe to `ReplicaSpawned`, `ReplicaStateChanged`, and `ReplicaDespawned` before calling `Join(store, address, port)`. Use those events to initialize and update the replica's components and scene nodes. A client may already have local entities in its store. `TryGetEntity` maps network IDs to the local Friflo entities on either endpoint.

- The host chooses the authoritative entities, optional client owners, and byte representation of state. The latest complete payload for each published entity is sent to late joiners. Payloads can be up to 32 KiB.
- `PeerReady` provides the authenticated peer ID for assigning ownership. The owner may call `SendMessage` to send a typed message to the host. The host can direct messages to a ready peer or broadcast to all ready peers. Handle incoming messages with `MessageReceived`.
- `Unpublish` withdraws a network identity while keeping the host entity. Deleting the host entity withdraws the identity on the next process tick. An owner disconnect also withdraws its network identities. `Close` and tree exit release the transport and delete client replicas. Use `SessionClosed` to clean up views that outlive a client session.
- Call the session and mutate its ECS store from the Godot main thread. The session polls its own transport node and uses one reliable ordered channel for lifecycle, state, and messages. Application code defines component serialization and message behavior.

## Loopback check

Stage the qualified `gde-litenet` and `gde-friflo-ecs` addons into the isolated fixture before building. Pass `GdeProjectDir` for a different installed project, or override the individual addon roots with `LiteNetAddonPath` and `FrifloEcsAddonPath`.

Prepare a disposable fixture with the matching EGP 4.8 Mono editor, .NET 11 SDK (11.0.101/latestPatch), matching runtime (11.0.1 baseline), qualified Godot package feed and mode-matched addon prefix, then build its net11.0 C# project. This check starts a host and two clients on loopback. All compilation and headless transport checks run on the build host: Linux targets on Linux, Windows targets on native Windows. Physical GPU hosts receive immutable artifacts and do not run this loopback check. Example on the build host for that platform after preparation:

```sh
/absolute/qualified/editor --headless --rendering-method dummy --rendering-driver dummy --path /absolute/isolated/friflo-net-check --quit-after 1200
```

Visible EGP runs use Vulkan and Forward+ on Windows/Linux; this dummy-rendered transport fixture is a separate CPU/network gate.
