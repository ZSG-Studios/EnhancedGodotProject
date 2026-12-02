# Glaze codec tests

Use a Godot C# project with the matching Glaze addon, its C# wrappers, LiteNet
and the test harness under `res://tests/harness`. The codec suite exercises
local execution, a listen server and a dedicated server through the shared
matrix runner. The clients independently run the assertions and compare the
server's deterministic result.

The query case covers JSON Pointer, the pinned Glaze JMESPath reader,
JSON Patch, JSON Merge Patch, and binary JSON compatibility with a
fixture from SQLite 3.49.1.

```powershell
.\egp-tools\run-test-matrix.ps1 -ProjectPath <test-project> -ManifestPath .\egp-project\tests\glaze\matrix.json -Repeat 2
```

The matrix treats Glaze as optional. Check the summary for passed tests when
verifying an installation that should include Glaze.

Run the standalone benchmark scene with the matching Godot Mono executable.

```powershell
& $engine --headless --path $project --log-file $log res://tests/glaze/benchmark_glaze.tscn
```

The fixture contains 512 synthetic actors with positions and inventories.
Each reported number is the median of five samples after warmup, with 12
operations per sample. The variant-based codecs start with prebuilt Godot
collections. System.Text.Json starts with a prebuilt typed .NET model.
The timing includes the format and managed conversion performed by each API.
