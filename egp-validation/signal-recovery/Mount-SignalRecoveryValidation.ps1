param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [string]$WorkspaceRoot = (Get-Location).Path
)

$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path -LiteralPath $WorkspaceRoot).Path
$scratch = (Resolve-Path -LiteralPath "$workspace/.egp-data/tests").Path
$project = (Resolve-Path -LiteralPath $ProjectPath).Path
$scratchPrefix = [IO.Path]::TrimEndingDirectorySeparator($scratch) + [IO.Path]::DirectorySeparatorChar
if (!$project.StartsWith($scratchPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Mount Signal Recovery validation into a project copy under .egp-data/tests.'
}

$demo = "$project/demos/egp_demo"
$harness = "$project/tests/harness"
$inputs = @("$PSScriptRoot/EgpDemo.Smoke.cs", "$PSScriptRoot/EgpDemo.Smoke.cs.uid",
    "$harness/EgpTestHarness.cs", "$harness/EgpTestReplication.cs")
foreach ($inputFile in $inputs) {
    if (!(Test-Path -LiteralPath $inputFile -PathType Leaf)) { throw "Validation input missing $inputFile" }
}
if (Test-Path -LiteralPath "$demo/EgpDemo.Smoke.cs") { throw 'This project already contains the smoke partial.' }

$wiring = Join-Path $PSScriptRoot 'runtime-wiring.patch'
Push-Location -LiteralPath $project
try {
    git -c core.autocrlf=false apply --check $wiring
    if ($LASTEXITCODE) { throw 'Validation wiring no longer matches the copied gameplay source.' }
    git -c core.autocrlf=false apply $wiring
    if ($LASTEXITCODE) { throw 'Could not apply validation wiring.' }
} finally { Pop-Location }

Copy-Item -LiteralPath $inputs[0],$inputs[1] -Destination $demo
