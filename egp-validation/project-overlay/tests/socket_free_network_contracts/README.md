# Socket-free network contracts

Run `res://tests/socket_free_network_contracts/test_socket_free_network_contracts.tscn` in a staged EGP validation project as case `socket-free-network-contracts`. It uses the installed LiteNet, Box2D, and Box3D extensions and the installed BoxLN C# sources. The fixture uses only the local harness role. It never starts a UDP manager, and it skips other roles.

| Installed entry points | Runtime assertions |
| --- | --- |
| `LiteNetTransport.CreateBoundIpv4Server` and `CreateBoundIpv4Client` | Reject wildcard, broadcast, or IPv6 bind and destination choices. An invalid port or channel is rejected before starting. |
| `LiteNetTransport.CreateServer`, `CreateLoopbackServer`, `CreateClient`, `Send`, `GetNextPacket`, `DisconnectPeer`, `Poll` and `Close` | Invalid starts leave the queue, identity, role and manager at defaults. Unstarted send returns `Unconfigured`. Empty packet outputs reset to their sentinels. |
| `NativeLiteNetTransport.Bind` and native `bind_transport`, `send`, `close` and `get_local_port` | The installed ClassDB bridge refuses an invalid callable and negative channel. Closing leaves its managed backend at UDP port zero. |
| `GodotLiteNetBootstrap.RegisterGodotPacketTypes` | Separate packet processors round-trip Vector2 and Vector2I, Vector3 and Vector3I, Vector4 and Vector4I, Quaternion, Color, Basis, Transform2D, and Transform3D. |
| `LiteEntitySessionNode.StartDirectLocal` and `Stop` | A real LiteEntitySystem server/client pair replicates a Godot transform, a changed transform, and destruction and reclamation. Restart replaces both managers. Tree exit and repeated stop clear both sides. No `NetManager` is allocated. |
| `BoxLNBodyState2D.ToWire`, `FromWire`, `WrapAngle`, `UnwrapAngle` and `Matches` | Preserve unwrapped rotation and a high unsigned ID, accept equivalent angles at the turn boundary, and reject angular velocity outside tolerance. |
| `BoxLNPhysicsDriver.Bind`, `Bind3D`, `RegisterBody`, `UnregisterBody` and `Unbind` | Bind before startup, reject a body from another space, preserve caller-owned RIDs, restore prior stepping when rebinding, and respect inactive spaces on tree exit. |
| `BoxLNRollback2D.Capture`, `TryGetOldestTick`, `TryGetNewestTick`, `Restore` and `DropBefore` | Validate empty bounds, eviction, refusal to restore an evicted tick, restore of the retained image, and storage reclamation. |

The existing `network-contracts` and `network-impairment` cases cover live UDP packet routes, fragmentation, channels, disconnect and rejoin, and selected unreliable, ordered and reliable behaviors. The BoxLN scenes cover gameplay prediction and correction. [Network test matrix guide](../../../../egp-tools/test-matrix.md)

## Hosted follow-up

- Verify current `CreateBoundIpv4Server` and `CreateBoundIpv4Client` with successful explicit binds and a non-owning interface. Test a LAN endpoint as well as loopback when the runner has both interfaces.
- Exercise `LiteEntitySessionNode.StartServer` and `StartClient` over real UDP, including `SendPacket`, `SendPacketToServer`, `CustomPacketReceived`, player lifecycle callbacks, and teardown with a connected peer.
- Cover the standalone `LiteNetLibTransport` behind `IBoxLNTransport` if there are consumers of that adapter. It has a separate implementation from `BoxLNSession`.
- Confirm the intended `BoxLNSession.Host(maxPlayers: ...)` contract. The current declaration accepts the parameter, and the connection callback does not use it to cap admissions.
- Check immediate `StartDirectLocal` restart one frame earlier than the normal reclamation assertion. Installed LiteEntitySystem emits an entity-removal warning if the old client is reset after destruction becomes visible and before the replica is removed from storage.
