# Signal Recovery

Drive a salvage rover to the West Array, Survey Lab, and North Mast. Recover one relay core at each station, then bring all three back to the landing pad. The next station has an amber ring and the HUD gives its direction and range.

After the owning project has activated its matching editor and addons, open the game in that editor and press **F5**. The current graphical scope is **Windows/Linux x86_64, Vulkan Forward+**; use the matching qualified platform artifact. Historical results retain their original source, product and platform scope. For development, use the [project setup guide](../../README.md) and an owned, compiled and imported scratch game with the required base addons. In PowerShell from the workspace root, set `$project` to that prepared game directory and `$godot` to the executable in its matching editor bundle receipt.

```powershell
$demo = 'res://demos/egp_demo/egp_demo.tscn'
& $godot --rendering-method forward_plus --rendering-driver vulkan --path $project $demo
```

On Linux, set `project` to the prepared game and `godot` to the matching bundle executable:

```bash
demo='res://demos/egp_demo/egp_demo.tscn'
"$godot" --rendering-method forward_plus --rendering-driver vulkan --path "$project" "$demo"
```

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

For a transport edit, run one dedicated server, a headless human client and two bot clients through the real UDP delay, jitter, loss and reconnect path in an owned disposable namespace on `dev-server`: native Windows for Windows checks or Fedora WSL2 for Linux checks. The [swarm driver](../../../egp-validation/signal-recovery/swarm/README.md) records the observed results. All builds, imports, headless and network checks use that server. Physical Windows GPU runs on `dev-laptop-win` remain socket-free, including loopback; physical Linux GPU runs remain on the source PC. The PowerShell driver below requires PowerShell 7.2 or later on the selected server platform.

```powershell
./egp-validation/signal-recovery/swarm/Invoke-SignalRecoverySwarm.ps1 -Quick -GameExecutable $godot -PreparedProject $project
```

For a separately assigned interactive network session, start a listen authority in one shell and connect one driver in another on the approved network host. These commands describe graphical launch arguments; they do not authorize laptop sockets or a new GPU acceptance run. Set the three variables above in each shell, and set `$port` to the same owned, available UDP port in the range 1–65535. Do not reuse another session’s port.

```powershell
& $godot --rendering-method forward_plus --rendering-driver vulkan --path $project $demo -- "--demo-host=$port"
& $godot --rendering-method forward_plus --rendering-driver vulkan --path $project $demo -- "--demo-join=$port"
```

For a headless dedicated authority, replace the graphical renderer options with `--headless --rendering-method dummy --rendering-driver dummy` and use `--demo-dedicated=<owned-port>` after `--` in the first shell. A CPU-only driver or bot uses the same headless dummy selectors. These runs do not qualify Vulkan rendering. The authority moves the rover, resolves collisions and calibration, and records completed runs. The driver receives rover, mission, gate, and puck state. Listen-host movement takes priority while the host is pressing a movement key. The session uses IPv4 loopback and supports one remote driver.

## Dedicated 250-player field test

Swarm mode runs the same recovery mission in a 512-meter field with one human pilot, up to 249 independently connected AI patrol rovers, and 32,768 survey drones in 256 moving formations. The dedicated server runs the rover positions, relay mission, formation routes, and each drone's individual flight path for a total of 33,021 Friflo ECS entities. The human client sends steering and interaction inputs and interpolates received poses for rendering. Press **F3** to switch between rover and overhead view. Scroll down to zoom out or up to zoom in in either view.

For an explicit LAN bind, set `EGP_DEMO_PILOT_TOKEN` to the same random 32-byte value encoded as 64 hex characters on the dedicated server and the human client. Keep it private. Bot seats use the existing bot connection protocol. This token reserves the pilot seat on a trusted private LAN. Transport encryption and protection against an on-path observer are outside this LAN demo.

The validation driver applies bidirectional delay, jitter, and loss to actual UDP datagrams. It defaults to 25 impaired bots with 190 ms nominal round-trip delay and 4% loss per direction. The other 224 bots and the human proxy use 46 ms nominal round-trip delay and 0.5% loss per direction. The driver reports observed latency and drop counts separately from the configured profiles.

The graphical client starts with VSync disabled and an unlimited frame rate. Its telemetry HUD shows average frame time and FPS, then the 1% and 0.1% lows when enough frames have been measured. The lows use the mean frame time of the slowest 1% or 0.1% of samples. Network telemetry includes client RTT, traffic, reliable-loss signals, and the dedicated server's peer count and physics tick rate.

For a server-owned capacity check, the [swarm validation driver](../../../egp-validation/signal-recovery/swarm/Invoke-SignalRecoverySwarm.ps1) starts the packaged console authority and headless human with explicit dummy renderer flags and ephemeral loopback ports. For an assigned attach session, start the authority with `--headless --rendering-method dummy --rendering-driver dummy --log-file <owned-log> -- --demo-swarm --demo-dedicated=0 --demo-swarm-report`, then attach the driver to that log. Read `humanProxyPort` from its `saturated.json` for a client on that same host; `hostPort` is the authority port, not the human proxy. A separately assigned graphical client uses `--rendering-method forward_plus --rendering-driver vulkan --max-fps 0 -- --demo-swarm --demo-join=<humanProxyPort> --demo-swarm-report` on an approved network host. Keep GPU-laptop runs socket-free.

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
