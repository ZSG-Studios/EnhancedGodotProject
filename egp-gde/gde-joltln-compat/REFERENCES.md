# References

## Jolt Physics rollback in the EGP engine

- `modules/jolt_physics/doc_classes/JoltPhysicsServer2D.xml` and `JoltPhysicsServer3D.xml` document each live singleton's `space_snapshot`, `space_restore`, and `space_step` methods.
- `modules/jolt_physics/2d/egp/jolt_rollback_2d.cpp` and `modules/jolt_physics/egp/jolt_rollback_3d.cpp` capture Jolt solver and Godot adapter state. Restore checks space identity and topology, which prevents applying a snapshot after objects or their configuration have changed.
- The native manual step runs physics callbacks. It must run on the physics server's thread outside a physics callback. The JoltLN driver uses main-thread physics and owns stepping for its bound space.

## LiteEntitySystem 1.3.0 (the package the game project compiles against; read in the vendored copy under `gde-litenet`)
- `docs/articles/getting-started/starting-a-server.html`, `starting-a-client.html`, `registering-entity-types.html`, `adding-a-player.html`, `first-synced-entity.html`: the canonical wiring the `JoltLNSession` and entity classes follow. `Deserialize` expects the header byte left in the buffer (the examples `PeekByte`, they do not consume).
- `docs/articles/netcode/prediction-and-rollback.html`: the rollback sequence (reset, catch-up replay, apply state, re-simulate) and the statement that full rigid-body physics does not work out of the box.
- `ClientEntityManager.cs` `GoToNextState()`: runs on every state received. For every entity with predicted changes it calls `OnBeforeRollback`, then resets the predicted fields to the last values the host confirmed. It then replays the stored inputs up to the host's newly acknowledged tick, applies the new state, and replays the rest; both loops call `Update()` only on entities that are `IsLocalControlled`. With no stored input nothing is replayed. This is why the ticker is owned by the player, marks itself changed every tick, and why the driver decides at the first replayed tick whether to rewind.
- `ClientEntityManager.cs`: `InputBufferSize = 64` bounds the stored inputs, so no replay reaches further back than 64 ticks. `PreferredBufferTimeLowest/Highest` and the measured jitter set how far remote entities are interpolated behind the host (about 0.13 s when both peers poll once per physics frame).
- `ServerEntityManager.cs` `OnLogicTick()`: each tick consumes one input frame per player, `ApplyIncomingInput` sets `CurrentInput` to it, and the state sent that tick reports it as `LastProcessedTick`. A state with acknowledged tick P is the result of applying input P once. `Reset()` destroys every entity. `Internal/StateSerializer.cs` `RefreshNewRPC`: a new entity is announced with every field that differs from zero, which is why `NetId` must be set once and never rewritten with the per-tick state.
- `ServerEntityManager.cs` `Deserialize` is the only caller of `AddIncomingInput`: other players' inputs never reach a client. Their pawns cannot be predicted there.
- `PawnLogic.cs`, `HumanControllerLogic.cs`, `ControllerLogic.cs`: `Controller`, `CurrentInput`, `ModifyPendingInput`, `BeforeControlledUpdate`.
