# Signal Recovery local successor fixture

**Case** `r0-successor.demo-wasm-signal-recovery` · **Gates** N3 and S3–S4 · **Status** specification pending implementation and execution.

Reauthor the scenario as a native EGP document with a public Wasm guest, installed through the normal public fixture manifest. Use the same scene, guest and typed input trace for the headless gameplay check and the graphical material check. The scenario below qualifies local gameplay, the player view of survey drones, and lifecycle behavior. All expected values and outcomes are assertions to implement and run.

## Typed input and observation contract

Use the planned public guest SDK's typed action, entity/query, committed outcome and presentation routes. The record names here describe fixture data; they are independent of the eventual export names. The native host owns the session clock, World and physics. The guest owns mission rules. Rendering consumes the committed presentation snapshot. Author and cook the drone mesh and Slang material under stable public asset IDs. Use approved fixture geometry and inputs. The comparison scene and its scripts are source anchors.

| Fixture record | Fields and meaning |
| --- | --- |
| Scenario input | Scenario version, fixture and guest IDs, content hashes, fixed tick duration in integer nanoseconds, initial state, stable IDs for rover, ordered relays and selected drones |
| Action | Sequence and target simulation tick, actor ID, enum variant `Drive`, `Interact`, `Pulse`, `CancelCalibration` or `SelectView`. Drive has two signed axes in [-1, 1], interact and pulse are edges, and view is rover or overview |
| Session control | Sequence and control boundary, ordered `Start`, `Pause`, `Resume` and `Stop` requests sent through the public session side. Record results even while simulation ticks are paused |
| World observation | Committed tick, stable active-site ID, rover position and velocity in metres and metres per second, three recovered flags and count, calibration state (`Closed`, `Waiting`, `InFlight`, `Missed`, `Calibrated`), completion flag and simulated run time |
| Drone and render observation | Stable drone and formation IDs, integer flight and formation phases, selected view, previous and current phase data, blend, material and pipeline IDs, snapshot revision and graphical capture ID |
| Lifecycle observation | Session state, step and action-commit counts, outcome order, and balanced session-owned entity, scheduled-work, physics, presentation and asset-reference counts. Compare each count against its opening baseline |

Check in a finite ordered action trace with the implemented fixture, including numeric steering samples and the chosen tick duration. Use normal movement to reach in-range and out-of-range samples and freeze those action ticks for replay. Setup may spawn the authored initial world. Observations come from committed public results. Use tolerances declared before testing for positions and colors, and exact equality for discrete state, identity, event order and counts.

## Local mission and player interactions

The original comparison spawns the rover on `Pad=(0,0,22)`, with visual-body lift 0.04 m, zero velocity, three uncollected relays and no calibration or completion flag. The order is West Array `(-16,0,10)`, Survey Lab `(16,0,-5)`, North Mast `(-12,0,-22)`, then Pad. Interaction uses horizontal X/Z distance and includes the 3.15 m boundary. The legacy drive speed is 9 m/s before terrain traction. Use those authored geometry and rules as inputs to the new target; derive the exact tick trace from the authored route and motion model.

1. Start once. Verify zero recovered cores, West Array active and a stationary rover. A second start request yields no duplicate world, clocks, or mission actors.
2. Interact at the pad before travelling. Verify zero recovery and the same active site. Send nonzero drive axes and verify actual X/Z approach, then interact while within 3.15 m of West Array. Verify only that core is collected and Survey Lab becomes active. A repeat at West Array and an approach to North Mast out of order leave flags and active site intact.
3. Interact in Survey Lab range while uncalibrated. Verify the rig opens, core count stays one, and drive input does not move the rover under player command while the rig owns input. The rig itself advances on simulation steps. Reopen after a cancel and check reset to the initial gate phase. Record one deterministic blocked pulse followed by a successful receiver contact. Anchors for the authored 2D track are gate X 150, half extents 7 by 13, travel 30, period 3.2 seconds, pulse speed 340 and receiver X 268 in rig coordinate units. Fix pulse timings against the authored geometry and record gate and puck samples. A miss cannot unlock the relay. A receiver catch closes the rig and sets calibrated; a fresh interaction at Survey Lab then collects the second core.
4. Recover North Mast, checking the third and final relay flag. Verify completion is false until a distinct in-range interaction at the pad. After pad interaction, verify completion once, zero commanded velocity, frozen run time and no extra recovery event on repeat.

## Survey drones and presentation

The original drone field contains 64 by 64 positions in eight altitude layers, with 4 by 4 squads in each horizontal grid and deterministic per-drone drift. Use a locally authored field seeded from `ResetSwarmEntities` and `AdvanceDrones`. Record the sampler tick origin, stable ID map and the round-robin update cursor. A correctness fixture may use the original field with observations for drone IDs 0 and 4096, which start in different update blocks. At seed, ID 0 has flight phase 0 and ID 4096 has flight phase 64. In the original first 4096-item update, ID 0 advances to 2 and ID 4096 stays at 64; in the next block ID 4096 advances to 68. Verify the formation phase also moves, that state advances on simulation ticks, and that view changes do not mutate the flight or mission state. This preserves the source-backed player-to-field interaction through view and appearance; drone contact gameplay has no local source anchor.

Capture matched rover and overview views of selected visible drones at fixed camera/framing and two committed snapshots. At the midpoint of a declared presentation blend, assert a position between the endpoints using the forward modulo phase advance from the original sampler, including a wrap sample from phase 127 to 0 in the 128-value flight domain. A new snapshot received mid-blend starts from the current displayed phase so the pose has no discontinuity. Compare authored material output with the original unshaded blue reference (linear albedo 0.42, 0.59, 0.87), distinct silhouettes and changed pose. Record reference color space, capture transform, tolerance, pipeline/asset IDs, camera, settings and native output resolution. Require a real material draw with a nonempty mask. Headless observations can qualify the source state and render inputs; graphical output needs its own capture.

## Pause, resume and clean stop

After one recovered core and with visible drone motion, pause at a committed boundary with the calibration rig closed. Compare pre- and post-pause snapshots across several presentation/control intervals. No simulation steps, recovery outcomes, rover movement, drone phase changes or run-time accumulation are permitted during the pause. Define paused input as ignored for this fixture and verify there is no buffered interact on resume. Resume explicitly; the next active fixed tick advances state once and preserves recovered flags. The original calibration modal suppresses rover drive; the global session pause and resume here are successor requirements with a separate test.

After completion, stop with a live drone presentation and then issue a second stop. Verify one terminal completion, no further ticks or late outcomes after the stop boundary, once-only release of the session-owned resources, and return to the opening resource counters. A second case stops while paused and has the same cleanup expectations with no resume. Record a final state and ordered lifecycle trace for each case. The original `_ExitTree` tick detachment and the calibration rig teardown supply the local source anchors; the successor adds explicit observable lifecycle assertions.

## Source anchors and remaining gates

Pinned original root `83e2c76c19d00b7154dda4cd055423f051367cf4`, under `egp-project/demos/egp_demo/`:

- `egp_demo.tscn:3–6` identifies the scenario entry. `EgpDemo.cs:11–32`, `55–75`, `101–119`, `217–273` and `291–319` anchor spawn, tick/drive, contact, order, modal and completion. `DemoPhysicsPanel.cs` anchors `Pulse`, `ResetCalibration`, `_PhysicsProcess` and the receiver contact logic. `EgpDemo.World.cs` anchors the marker update and camera controls.
- `EgpDemo.Swarm.cs:113–119` and `216–239` anchor the seed, phase advancement and per-drone observation. `EgpDemo.DroneVisuals.cs:9–51`, `59–115` and `150–179` anchor instance layout, wrapped blending, unshaded color and spatial field.
- Daybreak-only unresolved gates are transport/replication and remote session behavior, recipient filtering, impairment/rejoin, saturation and capacity, and sensitive validation. Track those separately under R4/N3. This fixture leaves the public guest headless trace, matched graphical capture and observed lifecycle run open. Legacy retirement remains open.
