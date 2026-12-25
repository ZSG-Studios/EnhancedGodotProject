# gde-litenet

Godot 4.8 .NET integration for LiteNetLib UDP and LiteEntitySystem. The module builds a native Godot GDExtension and installs the managed networking assemblies that run the transport.

## Build and install

From the configured workspace build `xmake build -j32 egp-addon-litenet` and `xmake build -j32 egp-managed-addon-gde-litenet`. Both consume the shared isolated install prefix. Select debug or release explicitly; no live game installation is automatic. The native library and `gde_litenet.gdextension` are under `bin/`. The managed runtime includes `GodotLiteNet.dll`, LiteNetLib 2.1.5, LiteEntitySystem 1.3.0, RefMagic, and K4os.Compression.LZ4. The C# analyzer is under `analyzers/`. The managed build uses the workspace Godot 4.8.0-rc packages.

The EGP C# SDK imports the installed reference file by itself; a project needs no line for it. With another SDK, import it from the C# project. It supplies all managed references and the LiteEntitySystem analyzer. Remove separate package references to LiteNetLib and LiteEntitySystem when switching to the installed assemblies.

```xml
<Import Project="addons/gde_litenet/GodotLiteNet.References.props" />
```

Register `res://addons/gde_litenet/bin/gde_litenet.gdextension` with the project. Godot discovers it during an editor import. Headless runs that skip import need that path in the extension list.

The standalone `src/GodotLiteNet.csproj` remains available as a project reference for C# projects that use the managed API directly. Managed library builds and the default NuGet package cache are under `.egp-data/build/managed/gde-litenet`. The xmake managed lane stages runtime dependencies into the shared isolated install project. The standalone Godot fixture uses its own `.godot` runtime directory. The local upstream checkouts remain available for development and reference.

### Opt in to the LiteEntitySystem reset fix

The reset fix removes destroyed entities from the client and server lookup tables when a session restarts before replica cleanup. Build the reviewed overlay from the pinned LiteEntitySystem 1.3.0 checkout using PowerShell 7.2+, Git, .NET SDK 11.0.101 (including its 11.0.1 reference pack), and the local NuGet archive cache. From the workspace root, with the normal Windows build prerequisites loaded, use a fresh output directory and an isolated Godot project.

The historical CMake reset-overlay selector is retired. The authored reset patch and overlay builder are retained as source algorithms and recovery inputs. Default xmake managed packaging uses the pinned published package. A custom reset DLL override is not implemented in the current portable managed xmake lane; do not claim that passing an old CMake variable selects it.



The recipe verifies its source and package inputs and records the output hash. The retained overlay recipe preserves the `LiteEntitySystem.dll` assembly identity; integration of a custom override into xmake requires its own hash/provenance contract. The default install still uses the published package. The default xmake target does not accept the retired `GDE_LITEENTITYSYSTEM_RESET_DLL` variable. Isolate each configuration's build directory. The two-file source patch and its changes are identified in `packaging/liteentity-reset`. Retain the installed upstream Apache-2.0 license and NOTICE if redistributing a modified build.

## Choose a Godot entry point

Use `GodotLiteNet.LiteNetTransport` directly from C#. Add it to the scene tree for automatic polling, or call `Poll()` yourself. Use `CreateServer`, `CreateLoopbackServer`, or `CreateClient` to start. `Send` and `GetNextPacket` carry the payload, peer ID, channel, and transfer mode.

Use the native ClassDB `LiteNetTransportBridge` for nodes that need the Godot method and signal API. Call `NativeLiteNetTransport.Bind(node)` from C# startup for an authored bridge, or add the node returned by `NativeLiteNetTransport.Create()` to the tree. The .NET project loads the managed DLLs and the bind installs a Godot `Callable`. Both entry points run the same managed UDP transport. A native bridge instantiated before binding reports `ERR_UNCONFIGURED` for socket operations.

The native methods are `is_bound`, `create_server(port, max_clients=32, connection_key="GodotLiteNet", channels=4, loopback_only=false)`, `create_client(address, port, connection_key="GodotLiteNet", channels=4)`, `send(data, target, channel=0, transfer_mode=0)`, `get_next_packet`, `get_available_packet_count`, `get_unique_id`, `get_local_port`, `get_status`, and `close`. The bridge emits `peer_connected(peer_id)` and `peer_disconnected(peer_id)`.

`get_next_packet` returns a dictionary with `data`, `sender_id`, `channel`, and `transfer_mode`. An empty queue returns an empty dictionary. Status values are 0 for disconnected, 1 for connecting and 2 for connected. Transfer modes are 0 for reliable ordered, 1 for unreliable, and 2 for sequenced. The server ID is 1. Target 0 broadcasts and a negative target excludes that peer. Client-to-client traffic goes through the host if server relay is enabled. The reliable payload limit is 65,535 bytes, matching the packet length field. Unreliable sends use channel 0 and, along with sequenced sends, must fit the connection's unfragmented packet size.

## C# entity sessions

`LiteEntitySessionNode` remains the C# session API for LiteEntitySystem over UDP or `DirectConnection`. `GodotLiteNetBootstrap` registers Godot value types and forwards library logging. Code that already uses LiteNetLib directly, such as BoxLN, can keep its API calls when it switches to the installed assemblies.

## Verify

Run `powershell -File egp-gde\gde-litenet\tests\run-loopback.ps1` from the workspace root after the default build. The fixture uses the installed native DLL and managed references in the actual headless Godot runtime. It covers ClassDB registration, native-to-C# interoperation, peer IDs, payload limits, relay, and socket cleanup.
