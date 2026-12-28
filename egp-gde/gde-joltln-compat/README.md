# gde-joltln-compat

The C# shim connects Jolt Physics 2D and 3D spaces to LiteEntitySystem sessions. The host simulates the world. An owning client predicts its own pawns, and remote bodies follow the host through LiteEntitySystem interpolation.

## Bind a session

Register the same entity types and IDs on every peer. Use `JoltLNPhysicsTicker` for either dimension. For 2D, use `JoltLNBodyEntity`, derive your pawn from `JoltLNPawn`, and call `Bind(session, space)`. For 3D, use `JoltLNBodyEntity3D`, derive from `JoltLNPawn3D`, and call `Bind3D(session, world3D.Space)`. Use one driver and one space per session. The driver disables the engine's automatic step for that space and creates the required tickers. Set the project's physics engine to `Jolt Physics` and turn off separate-thread physics for the bound dimension. Run session updates on the main thread, outside physics server callbacks.

Bodies can be registered before `Host()` or `Join()`. Each peer registers its local RID with the same game-assigned `netId`. Put the body in the driven space before registering it. Call `UnregisterBody(netId)` or `pawn.DetachBody()` before freeing a registered RID.

On the host, create the pawn, attach its local body, and create its controller in `PlayerJoined`. On the client, subscribe for pawn construction in `Connected` and attach a local body to each pawn when its entity arrives. Call `session.Update()` once per frame.

```csharp
session.PlayerJoined += player =>
{
    var pawn = session.Server!.AddEntity<MyPawn>(e => e.NetId.Value = NextId());
    pawn.AttachBody(driver, MakeHostBody());
    session.Server.AddController<MyController>(player, pawn);
};

session.Connected += () => session.Client!.GetEntities<MyPawn>()
    .SubscribeToConstructed(pawn => pawn.AttachBody(driver, MakeClientBody(pawn)), callOnExisting: true);
```

In `ApplyCurrentInput()`, read the controller's `CurrentInput` and apply it to the body. The driver calls this immediately before each live or replayed step. Keep the function deterministic and replay-safe. Drive one-shot sounds, effects, and gameplay notifications from confirmed events. Physics and Area callbacks can run during replay.

## Session compatibility

JoltLN retains the LiteNetLib transport, LiteEntitySystem entity registration, and packet layouts. The default session key is `joltln` and the standalone transport key is `gde-joltln`. Update all peers together and keep entity IDs and custom keys consistent. Closing a session clears its local prediction and snapshot history. On reconnect, the host's current entities and authoritative states populate the new session.

The driver exposes `JoltLNRollbackApi` for both dimensions. `GetInstance()` selects 2D and `GetInstance(is3D: true)` selects 3D. The API exposes local snapshots as byte arrays and returns a success flag from `SpaceStep` and `SpaceRestore`.

## Corrections

The client keeps world snapshots, pawn states, and follower targets in a 128-slot ring so it can retain the acknowledged tick alongside all 64 pending inputs. When the host acknowledges a tick, matching predictions keep the existing world. For a mismatch, the driver restores the matching snapshot, applies the host's pawn poses and velocities, and replays pending input. Followers keep the kinematic targets the client used on those ticks. The host unwraps 2D angles and keeps consecutive 3D quaternions in the same hemisphere for short-arc follower interpolation.

If a snapshot is missing or its topology changed, the client applies the acknowledged pawn error to its current prediction and rebases the retained pawn history. A pawn with no historical prediction uses the host's state directly. This corrects the pawn immediately with the current bodies still present. Interactions across the topology change are approximate because they cannot be replayed exactly. The next compatible snapshots resume exact rollback.

The correction reaches physics immediately. To smooth rendering, apply the pawn's world-space `PresentationTransform` (2D) or `PresentationTransform3D` (3D) to a separate visual node after `session.Update()`. Keep the physics body driven by the driver. `CorrectionSmoothingSeconds` is the time for the visual error to shrink to 1% of its starting value. It defaults to 0.15 seconds. Set it to zero for an immediate visual correction.

`Steps` counts live and replayed steps. `Rollbacks` counts exact rewinds. `Corrections` counts changes to the predicted pawn state. `ConfirmedRollbacks` counts skipped rewinds and `UnresolvedRollbacks` counts ticks without a usable exact rewind. `FallbackCorrections` counts corrections applied in the live world when it is ahead of the acknowledged tick. `PositionTolerance` and `VelocityTolerance` control confirmation. Enable `ReplayConfirmedTicks` if replayed game logic needs to observe each physics tick even when the prediction matched.

Snapshots belong to their original local space and stay on that peer. The snapshot ring captures the whole space, so its memory and capture cost scale with world size. Keep simulation configuration stable while replaying. The shim reproduces the recorded pawn inputs and follower poses. Other changes made between physics steps need their own deterministic input or event history.

## Verify

The scenes below live in the validation project overlay, `egp-validation/project-overlay/tests/`.

- `tests/test_joltln.tscn` runs a 2D host and client over loopback. It checks a preregistered crate, spinning followers, authority correction during body churn, and visual smoothing.
- `tests/test_joltln_3d.tscn` checks Jolt 3D snapshot restore with joints, areas, and concave shapes, then runs 3D prediction, correction, and follower interpolation over loopback.
- `Gde.JoltLN.JoltLNEcsSimulationChecks.Run2D(Action<string, bool>)` and `Run3D` run synchronously inside Godot and report each assertion through the callback. Each fixture owns two isolated physics spaces and their Friflo entity stores. Friflo systems apply input, step the space, synchronize poses, and apply authoritative corrections. The checks cover spawn and despawn, snapshot restore, input replay against an independent authority, and fallback correction after a topology change.

Build `xmake build -j32 egp-addon-joltln-compat` to stage C# sources into the isolated install project. Run a scene headless with `egp-tools/run-test.ps1 -Scene tests/test_joltln_3d.tscn`; see the [validation guide](../../egp-validation/README.md).
