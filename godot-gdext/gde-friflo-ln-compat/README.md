# Friflo ECS and LiteNet for Godot

`FrifloNetSession` is a C# Godot node that connects an existing Friflo `EntityStore` to the transport from `gde-litenet`. Add a project reference to `src/FrifloLiteNet.csproj`. The addon node source is built into that assembly from `addons/gde_friflo_ln_compat/FrifloNetSession.cs`. To install the assembly into this workspace's Godot project, run `dotnet build src/FrifloLiteNet.csproj -c Release -p:InstallFrifloAddon=true` from this module directory.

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

From this module directory, build the test project and run it using the workspace's Godot Mono editor. It starts a host and two clients on loopback.

```powershell
dotnet build tests/FrifloNetCheck.csproj
& ../../egodot/bin/godot.windows.editor.x86_64.mono.console.exe --headless --path tests --quit-after 1200
```
