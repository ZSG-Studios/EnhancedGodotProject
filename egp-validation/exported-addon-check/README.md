# Exported-game addon check

A small C# game that is exported with each template and run headless. It proves that the eight addon natives of a package load and work in an exported game. It is the only test of the release addon natives, because no editor can load the release package.

**Status.** The eight addon rows ran on candidate r1 on 2026-12-10, Linux and Windows: debug 8 of 8, release 8 of 8, control 0 of 8 with exit code 1. Observed values, identical in all four runs: `box2d x=60.00`, `fastnoise2 sum=87.385 simd=AVX512`, `glaze json=832 beve=818`, bridge version `1.0.0.0`. **The loopback case for the two bridges is not yet compiled or run.**

Expected counts are in `../tests/expected/addon-counts.json` (gate `R8-exported-game`). Per run the runner adds the custom template paths to the preset and a `NuGet.Config`; nothing else differs by platform.

## Files

| File | What it is |
|---|---|
| `project.godot` | Project: main scene `check.tscn`, 2D physics Box2D, 3D physics Box3D |
| `check.tscn` | One `Node3D` with the driver script |
| `ExportedAddonCheck.cs` | The driver. Every addon call is copied from an existing fixture; the comment above each block names the file and lines |
| `addon-export-check.csproj` | References the LiteNet and Friflo assemblies and the Friflo-LiteNet bridge; defines `EGP_OPTIONAL_GLAZE` and `EGP_OPTIONAL_FASTNOISE2` |
| `export_presets.cfg` | Presets `Linux` and `Windows Desktop`; each is exported once per template |
| `addon-export-check.sln` | Solution file; the export refuses C# without one. Configurations Debug, ExportDebug, ExportRelease |

## What it needs, and what it does not

- The EGP editor, the Godot SDK packages and both export templates of the same build, and the platform's addon zip (one zip, both modes).
- **No socket by default.** The LiteNet row uses `LiteEntitySessionNode.StartDirectLocal`, which connects a server and a client entity manager in memory inside one process; the driver asserts `session.NetManager == null` (no UDP manager exists) and that the native transport bridge reports local port 0. No `Host`, `Join`, `CreateClient` or `CreateServer` call is made anywhere.
- **No rendering device.** The driver creates no mesh, material, camera, light, viewport texture or shader; the Box3D row uses collision shapes only. Run the game with `--headless`. It therefore does not depend on lavapipe or any Vulkan device in the containers. The project file still names Forward+ and Vulkan, as every EGP project does; with `--headless` they are not used.
- No window, no input, no files written.

## Steps (per platform; shown for Linux, release)

`<editor>` is the EGP editor binary, `<work>` an empty scratch folder. The option names were checked against `egp-engine/main/main.cpp`.

1. Copy the five files into `<work>/release`.
2. Extract the platform's addon zip into `<work>/release`, so that `<work>/release/addons` exists.
3. Import: `<editor> --headless --path <work>/release --import`
   The editor loads the debug library of all eight, also before a release export. No `ERROR:` line is expected.
   **Gate check after the import:** `<work>/release/.godot/extension_list.cfg` must exist and hold eight lines, one per descriptor (`res://addons/gde_<name>/bin/gde_<name>.gdextension`). An exported game loads only what this file names. From the source it is written with every descriptor the file scan finds, whether or not it loaded (`egp-engine/core/extension/gdextension_manager.cpp`, `ensure_extensions_loaded`, lines 370-400), and last night's logs agree: the `Error loading extension: '<path>'` lines come from reading that list. If it has fewer than eight lines, stop and report that; do not export.
4. Build the C#: `dotnet build <work>/release/addon-export-check.csproj -c ExportRelease`
   The generated wrapper `addons/gde_shared/csharp/GdeGenerated.cs` comes with the addon package (written by the build's bindings step for that mode); no editor has to generate anything, and the C# build does not need the natives to be loaded. NuGet packages: restore from the build's package feed and the runtime-pack folder only, with a `NuGet.Config` that the runner writes per run (none is in the draft, so that the source is the gate's choice).
   If the build fails for a missing generated type, see "Known risks", item 1.
5. Export: `<editor> --headless --path <work>/release --export-release "Linux" <work>/out-release/addon-export-check.x86_64`
6. Run: `<work>/out-release/addon-export-check.x86_64 --headless`, keep stdout, stderr and the exit code.

For **debug**: the same in `<work>/debug` with the same zip, `-c ExportDebug`, `--export-debug`, output in `<work>/out-debug`.

For Windows: preset name `"Windows Desktop"`, output `addon-export-check.exe`.

## Expected output

Release (`<plat>` is `linux` or `windows`):

```
ADDON-CHECK start mode=release platform=<plat>
ADDON box2d OK x=60.00
ADDON box3d OK rests=1 falls=1 area=1/0
ADDON fastnoise2 OK sum=<number> simd=<level>
ADDON friflo_ecs OK ticks_match=1
ADDON glaze OK json=<number> beve=<number>
ADDON limboai OK ticks=2 status=SUCCESS
ADDON litenet OK direct=1 replica=1 udp=0
ADDON opus OK packets=8 samples=7680
BRIDGE boxln_compat COMPILED Gde.BoxLN.BoxLNSession
BRIDGE friflo_ln_compat LOADED <version>
EXPORTED ADDON CHECK: 8 of 8 mode=release
```

Exit code 0. No line containing `ERROR` or `No GDExtension library found` in stdout or stderr.

Debug: the same twelve lines with `mode=debug` in the first and last line.

**Comparing the two modes on one platform.** These must be identical: the `box3d`, `friflo_ecs`, `glaze`, `limboai`, `litenet` and `opus` values and both `BRIDGE` lines. These are compared with a tolerance, because they are floating-point results of differently optimised builds:

| Value | Tolerance | Also checked inside the driver |
|---|---|---|
| `box2d x` | 0.01 | within 0.01 of 60, y within 0.001 of 0 |
| `fastnoise2 sum` | 0.001 | not against a fixed number: the first run sets it |
| `box3d` rest and fall heights | not printed on success | rest y between 0.4 and 0.6, fall y below -1 |

`fastnoise2 simd=` must be the same in both modes on one machine. Between Linux and Windows, or between machines, a different SIMD level is not a failure; the sum should still agree within the tolerance. `glaze json=` and `beve=` are byte counts and must be equal everywhere. The values seen on r1 are in the status paragraph at the top.

## The control: a release game without the release lines

**Pass rule for the control:** exit code not 0, and no line `EXPORTED ADDON CHECK: 8 of 8`. The exact text below is what the source leads me to expect and is to be observed, not required.

Run once on purpose, to show the check can fail. In `<work>/control`: the five files and the addon zip; delete the `<plat>.release.x86_64` line from all eight `.gdextension` files; then import, `dotnet build -c ExportRelease`, `--export-release`, run.

Expected:

```
ADDON-CHECK start mode=release platform=<plat>
ADDON box2d FAIL extension not loaded
ADDON box3d FAIL extension not loaded
ADDON fastnoise2 FAIL extension not loaded
ADDON friflo_ecs FAIL extension not loaded
ADDON glaze FAIL extension not loaded
ADDON limboai FAIL extension not loaded
ADDON litenet FAIL extension not loaded
ADDON opus FAIL extension not loaded
BRIDGE boxln_compat COMPILED Gde.BoxLN.BoxLNSession
BRIDGE friflo_ln_compat LOADED <version>
EXPORTED ADDON CHECK: 0 of 8 mode=release
```

Exit code 1. The engine will also print its own `No GDExtension library found` errors at start. The export itself does not stop: for an extension with no matching library the exporter only adds a warning, `No "<os>" library found for GDExtension` (`editor/export/gdextension_export_plugin.h`, about line 190), so expect eight of those in the export output.

## The scene check

`../addon-scene-export-check/run.py` exports a project whose scene holds a LimboAI behavior tree, with the editor, for debug and release, and fails on any `ERROR:` line, a changed scene or a library of the wrong mode. This driver builds its addon objects in code, so it cannot see data lost from a scene. Run both:

```sh
python egp-validation/addon-scene-export-check/run.py --editor <editor> --template-debug <template> --template-release <template> --addons <addon zip> --work <new folder>
```

## The loopback case for the two bridges (opt-in)

**Not yet compiled or run.** Run the game with `--headless -- --loopback`. After the eight rows, each bridge runs as a host and a client in this one process:

- `BRIDGE boxln_compat OK connected=1 joined=1 replica=1`: two `BoxLNSession`; the client connects and receives one entity the host adds.
- `BRIDGE friflo_ln_compat OK replica=1 state=1`: two `FrifloNetSession`; the client receives one published ECS entity with its four bytes of state.
- The last line becomes `EXPORTED ADDON CHECK: 8 of 8 bridges 2 of 2 mode=<mode>`; exit code 0 needs both.

Rules it keeps: both hosts are started with `loopbackOnly: true`, which binds `127.0.0.1` and `::1` only; the port is picked by the system (port 0); the clients join `127.0.0.1`. Nothing leaves the machine. Run it in the build containers only, never in the physical-GPU run on a workstation.

Without the argument no socket is opened and the two bridges get presence lines only (`BRIDGE boxln_compat COMPILED`, `BRIDGE friflo_ln_compat LOADED`).

## What is not exercised

- Without `--loopback`: both bridges (presence only).
- Real UDP transport between machines, the LimboAI editor tools, rendering, and everything the editor rows and the demo cover with the debug addons.
