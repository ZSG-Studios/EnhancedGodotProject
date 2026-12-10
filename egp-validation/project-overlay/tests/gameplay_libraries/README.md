# Gameplay library test levels

Open a scene in the EGP editor to see its local result. The LimboAI, Opus,
and FastNoise2 scenes show samples from the fixture.

| Case | Scene | Assertions |
| --- | --- | --- |
| `limboai` | `test_limboai_level.tscn` | Behavior tree status signals, manual ticks, transition guards, repeated activation and reset, and blackboard updates. |
| `opus` | `test_opus_level.tscn` | Five sample rates, mono and stereo, 10 and 20 ms packets, PCM shape, packet metadata, concealment, and in-band forward error correction. |
| `glaze` | `test_glaze_level.tscn` | 512 nested records round-trip through compact and pretty JSON. Includes Unicode, escapes, numbers, booleans, nulls, and malformed input. |
| `fastnoise2` | `test_fastnoise2_level.tscn` | Four basic node types, seed variation and repeatability, point and position sampling, grids, tileable samples, encoded tree loading, extrema, SIMD reporting, and invalid configuration and dimensions. |

The shared matrix runs each fixture in Local, Listen Server and Dedicated
Server modes. The external client runs the same fixture and compares its
semantic result with the host result over LiteNet. The Listen Server also
checks its in-process client connection.

```powershell
.\egp-tools\run-test-matrix.ps1 -Case limboai,opus,glaze,fastnoise2 -Seed 1729
```

Every gate installs all four libraries in the validation project, so a scenario
whose extension classes are unavailable fails; none is skipped.

## Local debugger check

The LimboAI debugger scene verifies the editor plugin registration exposed by
the Debug DLL and feeds live behavior tree data to the debugger control.
Its control smoke runs headlessly. The `--require-editor-tools` flag makes
the test fail if editor tools are absent, which is useful for Debug validation.

```powershell
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path .\egp-project res://tests/gameplay_libraries/test_limboai_debugger.tscn -- --egp-run=limboai-debugger --require-editor-tools
```

This feature smoke is local-only. The network matrix continues to exercise
the runtime and headless behavior.

The [Glaze codec and query matrix](../glaze/README.md) also exercises BEVE,
SQLite JSONB compatibility, JSON Pointer, JMESPath, Patch and Merge Patch.
