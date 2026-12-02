# Gameplay library test levels

Open a scene in the EGP editor to see its local result. The LimboAI, Opus,
and FastNoise2 scenes show samples from the fixture. The GPUI scene exposes
manual open, close, and notify controls when a desktop display is available.

| Case | Scene | Assertions |
| --- | --- | --- |
| `limboai` | `test_limboai_level.tscn` | Behavior tree status signals, manual ticks, transition guards, repeated activation and reset, and blackboard updates. |
| `opus` | `test_opus_level.tscn` | Five sample rates, mono and stereo, 10 and 20 ms packets, PCM shape, packet metadata, concealment, and in-band forward error correction. |
| `glaze` | `test_glaze_level.tscn` | 512 nested records round-trip through compact and pretty JSON. Includes Unicode, escapes, numbers, booleans, nulls, and malformed input. |
| `fastnoise2` | `test_fastnoise2_level.tscn` | Four basic node types, seed variation and repeatability, point and position sampling, grids, tileable samples, encoded tree loading, extrema, SIMD reporting, and invalid configuration and dimensions. |
| `gpui` | `test_gpui_level.tscn` | Host construction, notification, idempotent close and disposal, and rejection of a native window on a headless display. |

The shared matrix runs each fixture in Local, Listen Server and Dedicated
Server modes. The external client runs the same fixture and compares its
semantic result with the host result over LiteNet. The Listen Server also
checks its in-process client connection.

```powershell
.\egp-tools\run-test-matrix.ps1 -Case limboai,opus,glaze,fastnoise2,gpui -Seed 1729
```

LimboAI and Opus are required. Glaze, FastNoise2, and GPUI skip when their
extension classes are unavailable.

## Local desktop and debugger checks

Run the GPUI desktop scene on Windows with the GPUI addon installed and a
windowed display. It checks the native child window, including its ready
signal, resize and visibility updates, close, and reopen. C# can request
repaints and change the host geometry. Custom GPUI widget content is
available through a C++ adapter.

```powershell
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --path .\egp-project --resolution 800x480 res://tests/gameplay_libraries/test_gpui_desktop.tscn -- --egp-run=gpui-desktop
```

The LimboAI debugger scene verifies the editor plugin registration exposed by
the Debug DLL and feeds live behavior tree data to the debugger control.
Its control smoke runs headlessly. The `--require-editor-tools` flag makes
the test fail if editor tools are absent, which is useful for Debug validation.

```powershell
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path .\egp-project res://tests/gameplay_libraries/test_limboai_debugger.tscn -- --egp-run=limboai-debugger --require-editor-tools
```

Both feature smokes are local-only. The network matrix continues to exercise
the runtime and headless behavior.

The [Glaze codec and query matrix](../glaze/README.md) also exercises BEVE,
SQLite JSONB compatibility, JSON Pointer, JMESPath, Patch and Merge Patch.
