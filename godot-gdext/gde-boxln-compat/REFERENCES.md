# References

## Box2D snapshot API (local, read)
- `gde-box2d/box2d/include/box2d/box2d.h`, "Snapshot" group: `b2World_GetSnapshot`, `b2World_RestoreFromSnapshot`, `b2CreateWorldFromSnapshot`.
  - Documented as "Useful for rollback, undo, and deterministic save games", to be called at a step boundary. Marked experimental.
  - "User data on shapes, bodies, and joints is nulled" on restore; ids stay valid. Hence the re-bind pass in `Box2DPhysicsServer2D::space_restore`.
- `gde-box2d/box2d/src/snapshot.c`, `b2SerializeWorld`: an image is the whole world (id pools, solver sets, every body, shape and joint, contacts, islands). Its layout hash covers the compiled struct layouts, not which objects the world held, and a restore replaces all of them. That is why `space_snapshot` ends each image with a stamp of the space (counts and a hash of the RIDs this server keeps in it) and `space_restore` refuses an image whose stamp no longer matches: restoring across a spawn or a free would drop or resurrect bodies and leave RIDs pointing at nothing.
- `b2World_RestoreFromSnapshot` returns false on a rejected image and leaves the world unchanged. A corrupt payload found after the rebuild begins leaves it unusable; nothing in this shim produces one.
- `gde-box2d/src/box2d_physics_server_2d.cpp`: `_step` and `_flush_queries` show what the engine does to a space per physics frame; `space_step` repeats that sequence so a manual step is a full tick.
- Vendored Box2D moved from `v3.2.0` (`178495b`) to `v3.2.0-6-ga394b5b` during this work. The snapshot functions are identical in both.

## Box2D shape instances (local, read; crash observed locally)
- `gde-box2d/src/bodies/box2d_collision_object_2d.cpp` `add_shape`, `shapes/box2d_shape_instance.cpp`: an instance was pushed into the body's `LocalVector` by move, and with only the implicit move constructor the temporary's destructor unregistered the instance from the shape and left no registration behind. A shape therefore never knew which objects held it, and freeing it while a body did left that body a dangling pointer, which crashed when the body was deleted a frame later. `egodot-project/tests/test_rollback.tscn` frees a body and then its shape, the usual order, and crashed at the next physics frame. Fixed by giving `Box2DShapeInstance` a move constructor and a move assignment that hand everything over and empty the source. The same code is in the upstream copy under `tools/references/godot-box2d-original-src`.

## LiteEntitySystem 1.3.0 (the package the game project compiles against; read in the vendored copy under `gde-litenet`)
- `docs/articles/getting-started/starting-a-server.html`, `starting-a-client.html`, `registering-entity-types.html`, `adding-a-player.html`, `first-synced-entity.html`: the canonical wiring the `BoxLNSession` and entity classes follow. `Deserialize` expects the header byte left in the buffer (the examples `PeekByte`, they do not consume).
- `docs/articles/netcode/prediction-and-rollback.html`: the rollback sequence (reset, catch-up replay, apply state, re-simulate) and the statement that full rigid-body physics does not work out of the box.
- `ClientEntityManager.cs` `GoToNextState()`: runs on every state received. For every entity with predicted changes it calls `OnBeforeRollback`, then resets the predicted fields to the last values the host confirmed. It then replays the stored inputs up to the host's newly acknowledged tick, applies the new state, and replays the rest; both loops call `Update()` only on entities that are `IsLocalControlled`. With no stored input nothing is replayed. This is why the ticker is owned by the player, marks itself changed every tick, and why the driver decides at the first replayed tick whether to rewind.
- `ClientEntityManager.cs`: `InputBufferSize = 64` bounds the stored inputs, so no replay reaches further back than 64 ticks. `PreferredBufferTimeLowest/Highest` and the measured jitter set how far remote entities are interpolated behind the host (about 0.13 s when both peers poll once per physics frame).
- `ServerEntityManager.cs` `OnLogicTick()`: each tick consumes one input frame per player, `ApplyIncomingInput` sets `CurrentInput` to it, and the state sent that tick reports it as `LastProcessedTick`. A state with acknowledged tick P is the result of applying input P once. `Reset()` destroys every entity. `Internal/StateSerializer.cs` `RefreshNewRPC`: a new entity is announced with every field that differs from zero, which is why `NetId` must be set once and never rewritten with the per-tick state.
- `ServerEntityManager.cs` `Deserialize` is the only caller of `AddIncomingInput`: other players' inputs never reach a client. Their pawns cannot be predicted there.
- `PawnLogic.cs`, `HumanControllerLogic.cs`, `ControllerLogic.cs`: `Controller`, `CurrentInput`, `ModifyPendingInput`, `BeforeControlledUpdate`.

## What was verified where
- **Run locally:** `egodot-project/tests/test_boxln.tscn` (host and client over loopback in one process), `egodot-project/tests/test_rollback.tscn`, `tools/_test-projects/boxln-tests`. Run them with `tools\run-test.bat`.
- **Run locally, then undone:** the same `test_boxln.tscn` with the re-anchoring and the angle unwrapping disabled in the installed copy, to see the checks fail (`tools/build-logs/boxln-mutation.log`).
- **Read only:** the documentation pages above.
