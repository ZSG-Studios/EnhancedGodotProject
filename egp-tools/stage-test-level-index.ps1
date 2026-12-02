#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [string]$ManifestPath = (Join-Path $PSScriptRoot 'test-matrix.json')
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath $ProjectPath).Path
$manifest = (Resolve-Path -LiteralPath $ManifestPath).Path
$index = Join-Path $project 'tests/index'
if (!(Test-Path -LiteralPath (Join-Path $project 'project.godot') -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $index 'test_level_index.tscn') -PathType Leaf)) {
    throw "Expected a Godot project containing the test-level index: $project"
}

$data = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
if ($data.version -ne 1 -or !$data.cases) {
    throw "Expected a version 1 EGP test matrix with registered cases: $manifest"
}

$destination = Join-Path $index 'test-matrix.json'
Copy-Item -LiteralPath $manifest -Destination $destination -Force
Get-FileHash -LiteralPath $destination
