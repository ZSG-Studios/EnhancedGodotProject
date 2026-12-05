# EGP validation

The versioned overlay in `project-overlay/` supplies fixture scenes, scripts,
and retained legacy demos. Stage it on top of a disposable physical copy of
the game under `.egp-data/tests`. Preserve the paths relative to the project
root, so existing `res://tests` and `res://demos` references, Godot UID
sidecars, and fixture IDs resolve in the staged project.

Use the matching EGP Mono editor, SDK, and native addon profile. Preserve or
resolve the SDK feed for the staged copy and initialize its native addon
manifests before import. Use the same staged project for the matrix, isolated
test package export, and editor test launcher. Follow the
[scenario matrix guide](../egp-tools/test-matrix.md) for test roles,
registration, and release validation.

## Stage and run

From the workspace root in PowerShell 7.2 or later, run the staging command.
It returns the project path under
`.egp-data/tests/validation-projects/<id>/egp-project`.

~~~powershell
$validationProject = pwsh -File egp-tools/stage-validation-project.ps1
.\egp-tools\run-readiness.ps1 -ProjectPath $validationProject -Check ecs-physics,rollback-2d,limboai,opus
~~~

Unfiltered readiness and the scenario matrix can open loopback sockets.
Run them on a separate runner or during a network run scheduled by the EGP
coordinator.

~~~powershell
.\egp-tools\run-readiness.ps1 -ProjectPath $validationProject
.\egp-tools\run-test-matrix.ps1 -ProjectPath $validationProject
~~~

The editor test launcher, readiness runner, and matrix runner stage the
overlay automatically for their default project when the canonical overlay
exists. Pass `-ProjectPath` to reuse a prepared copy. To browse fixtures in
the editor, open that copy and run
`res://tests/index/test_level_index.tscn` as the current scene.

## Optional Signal Recovery smoke

The Signal Recovery smoke files live in `egp-validation/signal-recovery/`,
outside the default overlay. From the workspace root, stage a fresh copy,
mount the smoke files into that copy, and rebuild it.

~~~powershell
$validationProject = pwsh -File egp-tools/stage-validation-project.ps1
pwsh -File egp-validation/signal-recovery/Mount-SignalRecoveryValidation.ps1 -ProjectPath $validationProject
dotnet build (Join-Path $validationProject 'egp-project.csproj') --nologo
~~~

After the build succeeds, run the headless solo smoke or use its separate
matrix manifest.

~~~powershell
$godot = '.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe'
& $godot --headless --max-fps 120 --path $validationProject 'res://demos/egp_demo/egp_demo.tscn' -- --demo-smoke
.\egp-tools\run-test-matrix.ps1 -ProjectPath $validationProject -ManifestPath .\egp-validation\signal-recovery\smoke-matrix.json -SkipBuild
~~~

The smoke matrix also uses the scheduled network-run rule above. The solo
smoke can run independently.

## Preserve earlier evidence

Keep historical summaries and their relative per-role logs with their source
pins, build profile, and original manifest. Old absolute paths in those
records identify the original execution location. The move preserves the
fixture IDs and relative resource paths for comparisons. The
[matrix evidence guide](../egp-tools/test-matrix-qc.md) explains which
artifacts the checker needs, and the
[upstream tracker](../egp-tools/egp-extension-upstream.md) records the
earlier Friflo compatibility and Signal Recovery results.
