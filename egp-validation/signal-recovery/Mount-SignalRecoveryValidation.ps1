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
# The copy lives inside the workspace repository. There git apply treats the patch paths as outside the
# current directory, prints "Skipped patch" and exits 0 without changing anything. Hide the parent repository
# for these calls so git applies the patch to the files in this folder, then prove that it did.
$ceiling = $env:GIT_CEILING_DIRECTORIES
$env:GIT_CEILING_DIRECTORIES = Split-Path -Parent $project
Push-Location -LiteralPath $project
try {
    git -c core.autocrlf=false apply --check $wiring
    if ($LASTEXITCODE) { throw 'Validation wiring no longer matches the copied gameplay source.' }
    git -c core.autocrlf=false apply $wiring
    if ($LASTEXITCODE) { throw 'Could not apply validation wiring.' }
    if (!(Select-String -LiteralPath "$demo/EgpDemo.cs" -Pattern '_autopilot' -SimpleMatch -Quiet)) { throw 'Validation wiring was not applied to the copied gameplay source.' }
} finally { Pop-Location; $env:GIT_CEILING_DIRECTORIES = $ceiling }

Copy-Item -LiteralPath $inputs[0],$inputs[1] -Destination $demo
