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
$validationProject = pwsh -File egp-tools/stage-validation-project.ps1 -SkipImport
.\egp-tools\initialize-gde-import.ps1 -ProjectPath $validationProject | Out-Null
.\egp-tools\run-test-matrix.ps1 -ProjectPath $validationProject `
    -Case glaze-codec,glaze-query -Mode local -Repeat 2
```

Use an isolated test runner for listen and dedicated modes.

Every gate installs Glaze in the validation project, so the `glaze`,
`glaze-codec` and `glaze-query` cases fail, not skip, when its classes or JSON
query methods are missing.

## Opt-in variant wire regression

Run this standalone check from the workspace root in PowerShell 7.2 or
later. It requires the installed Glaze addon and runs locally without sockets.

```powershell
$validationProject = pwsh -File egp-tools/stage-validation-project.ps1 -SkipImport
.\egp-tools\initialize-gde-import.ps1 -ProjectPath $validationProject | Out-Null
dotnet build (Join-Path $validationProject 'egp-project.csproj') --nologo
if ($LASTEXITCODE -ne 0) { throw 'The validation project failed to build.' }
$engine = '.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe'
$log = Join-Path $validationProject '.godot/glaze-variant-wire.log'
& $engine --headless --audio-driver Dummy --path $validationProject --log-file $log --quit-after 220 `
    res://tests/glaze/test_glaze_variant_wire.tscn -- --egp-case=glaze-variant-wire `
    --egp-mode=local --egp-role=local --egp-run=glaze-variant-wire-standalone
```

Expect exit code 0 and an `EGP_TEST_RESULT` with 73 passed checks. The
negative cases verify that the native codecs return an empty result and set
`get_last_error()` to `Unsupported Godot Variant type: Object.` or
`Unsupported Godot Variant type: Quaternion.` The C# serializers surface
those messages as caught `FormatException`s. These diagnostics are asserted
as API results. The verified runs report them through `[PASS]` lines.
The same scene checks JSON validation, the managed query and patch APIs,
and packed BEVE encoding and decoding, including invalid-input behavior.

Run the standalone benchmark scene with the matching Godot Mono executable.

```powershell
& $engine --headless --path $project --log-file $log res://tests/glaze/benchmark_glaze.tscn
```

The fixture contains 512 synthetic actors with positions and inventories.
Each reported number is the median of five samples after warmup, with 12
operations per sample. The variant-based codecs start with prebuilt Godot
collections. System.Text.Json starts with a prebuilt typed .NET model.
The timing includes the format and managed conversion performed by each API.
