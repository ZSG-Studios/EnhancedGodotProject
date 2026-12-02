# Signal Recovery

Drive a salvage rover to the West Array, Survey Lab, and North Mast. Recover one relay core at each station, then bring all three back to the landing pad. The next station has an amber ring and the HUD gives its direction and range.

Open the game project in the matching EGP editor and press **F5**. From the workspace root on Windows, use the imported project and installed base addons described in the [project setup guide](../../README.md). See the [validation guide](../../../egp-validation/README.md) for testing.

```powershell
$godot = '.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe'
$demo = 'res://demos/egp_demo/egp_demo.tscn'
dotnet build .\egp-project\egp-project.csproj --nologo
& $godot --path .\egp-project $demo
```

| Control | Action |
| --- | --- |
| W A S D or arrow keys | Drive the rover |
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
