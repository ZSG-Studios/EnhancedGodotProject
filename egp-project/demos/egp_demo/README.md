# Signal Recovery

Drive a salvage rover to the West Array, Survey Lab, and North Mast. Recover one relay core at each station, then bring all three back to the landing pad. The next station has an amber ring and the HUD gives its direction and range.

Open the game project in the matching EGP editor and press **F5**. From the workspace root on Windows, use the imported project and installed base addons described in the [project setup guide](../../README.md). See the [validation guide](../../../egp-validation/README.md) for testing.

Build an isolated consumer through `xmake build egp-project` after producing the
matching editor/SDK/addon bundle. Select the qualified bundle's physical editor
from its receipt and launch this game only after the owning physical-copy and
consumer handoff. Do not use retired `egp-engine/bin` outputs or a direct legacy
build wrapper. Manual loopback examples below use `$godot` set to that qualified
editor and `$demo` set to `res://demos/egp_demo/egp_demo.tscn`.

| Control | Action |
| --- | --- |
| W or Up | Drive toward the mouse |
| S or Down | Drive backward |
| A D or Left Right | Strafe relative to the mouse |
| Mouse | Aim the rover on the ground under the pointer |
| E | Use the active station or deliver the cores at the landing pad |
| C or Space | Fire a pulse while the calibration rig is open |
| Esc | Close the rig on the local or listen authority |
| R | Restart a local or listen run |
| M | Mute or unmute cues |
| Tab | Open or close the run inspection panel |

The Survey Lab core is locked until calibration. Press E in its ring, then press C when the gate indicator turns green. A pulse that hits the gate resets for another attempt. After the receiver catches a pulse, press E again to secure the core.

## Loopback play

Start a listen authority in one shell and connect a single driver in another. Set `$godot` and `$demo` as above in each shell.

```powershell
& $godot --path .\egp-project $demo -- --demo-host=33150
& $godot --path .\egp-project $demo -- --demo-join=33150
```

For a headless dedicated authority, use `--headless` and `--demo-dedicated=33150` in the first shell. The authority moves the rover, resolves collisions and calibration, and records completed runs. The driver receives rover, mission, gate, and puck state. Listen-host movement takes priority while the host is pressing a movement key. The session uses IPv4 loopback and supports one remote driver.

## Dedicated 250-player field test

Swarm mode runs the same recovery mission in a 512-meter field with one human pilot, up to 249 independently connected AI patrol rovers, and 32,768 survey drones in 256 moving formations. The dedicated server runs the rover positions, relay mission, formation routes, and each drone's individual flight path for a total of 33,021 Friflo ECS entities. The human client sends steering and interaction inputs and interpolates received poses for rendering. Press **F3** to switch between rover and overhead view. Scroll down to zoom out or up to zoom in in either view.

For an explicit LAN bind, set `EGP_DEMO_PILOT_TOKEN` to the same random 32-byte value encoded as 64 hex characters on the dedicated server and the human client. Keep it private. Bot seats use the existing bot connection protocol. This token reserves the pilot seat on a trusted private LAN. Transport encryption and protection against an on-path observer are outside this LAN demo.

The validation driver applies bidirectional delay, jitter, and loss to actual UDP datagrams. It defaults to 25 impaired bots with 190 ms nominal round-trip delay and 4% loss per direction. The other 224 bots and the human proxy use 46 ms nominal round-trip delay and 0.5% loss per direction. The driver reports observed latency and drop counts separately from the configured profiles.

The graphical client starts with VSync disabled and an unlimited frame rate. Its telemetry HUD shows average frame time and FPS, then the 1% and 0.1% lows when enough frames have been measured. The lows use the mean frame time of the slowest 1% or 0.1% of samples. Network telemetry includes client RTT, traffic, reliable-loss signals, and the dedicated server's peer count and physics tick rate.

Start the packaged console executable with `--headless -- --demo-swarm --demo-dedicated=33150 --demo-swarm-report`. The [swarm validation driver](../../../egp-validation/signal-recovery/swarm/Invoke-SignalRecoverySwarm.ps1) can attach to the server log and report the normal-profile UDP proxy port for the human. Start the separate graphical executable with `--max-fps 0 -- --demo-swarm --demo-join=<proxy-port> --demo-swarm-report`.

## Addon use

| Addon | Use in the run |
| --- | --- |
| Box3D and Friflo ECS | Godot moves the rover against the Box3D world. ECS tracks active stations, recovered cores, calibration, and completion. |
| Box2D | The calibration rig moves a physical puck across a moving gate to a receiver sensor. |
| LiteNet | The driver sends controls to the authority and receives mission and rig state. |
| LimboAI and Opus | A guide follows mission transitions. Feedback cues play after an Opus encode/decode round trip when the streams are available. |
| FastNoise2 | Terrain sampling varies rover traction. A built-in sampler covers the optional absence. |
| Glaze and DuckDB | Completed runs save a JSON summary under `user://`. The optional DuckDB addon also stores run history. The summary can use Godot JSON. |
| GPUI | The run inspection invokes the optional Windows native view check. Its in-game panel remains available without GPUI. |
