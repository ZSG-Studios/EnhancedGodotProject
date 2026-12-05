#Requires -Version 7.2
[CmdletBinding()]
param([switch]$SkipImport)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$production = Join-Path $root 'egp-project'
$overlay = Join-Path $root 'egp-validation/project-overlay'
$runs = Join-Path $root '.egp-data/tests/validation-projects'
foreach ($path in $production, $overlay, (Join-Path $overlay 'tests')) {
    if (!(Test-Path -LiteralPath $path -PathType Container)) { throw "Validation staging needs a directory at $path" }
}

function Assert-PhysicalPath([string]$Path) {
    for ($current = $Path; $current; $current = Split-Path -Parent $current) {
        $item = Get-Item -LiteralPath $current -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Validation staging requires physical files and directories: $current"
        }
    }
}

function Copy-ValidationTree([string]$Source, [string]$Destination, [string[]]$SkipRoot = @()) {
    New-Item -Path $Destination -ItemType Directory -Force | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $Source -Force) {
        if ($item.Name -in $SkipRoot -or $item.Name -in '.git', '.godot', '.vs' -or
            (!$item.PSIsContainer -and $item.Extension -in '.ilk', '.pdb')) { continue }
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Validation staging cannot copy a linked file or directory: $($item.FullName)"
        }
        $target = Join-Path $Destination $item.Name
        if ($item.PSIsContainer) {
            Copy-ValidationTree $item.FullName $target
        } else {
            Copy-Item -LiteralPath $item.FullName -Destination $target -Force
        }
    }
}

foreach ($path in $production, $overlay, $runs) { Assert-PhysicalPath $path }
foreach ($item in Get-ChildItem -LiteralPath $overlay -Force) {
    if (!$item.PSIsContainer -or $item.Name -notin 'tests', 'demos') {
        throw "Validation overlay accepts only tests/ and demos/: $($item.FullName)"
    }
}
foreach ($name in 'project.godot', 'egp-project.csproj') {
    if (!(Test-Path -LiteralPath (Join-Path $production $name) -PathType Leaf)) {
        throw "Production project is missing $name."
    }
}

$run = Join-Path $runs ([Guid]::NewGuid().ToString('N'))
$project = Join-Path $run 'egp-project'
Copy-ValidationTree $production $project @('tests', 'godot', 'obj', 'bin', 'export_presets.cfg')
Copy-ValidationTree $overlay $project

$validationTargets = 'tests/ValidationOnly.targets'
if (Test-Path -LiteralPath (Join-Path $project $validationTargets)) {
    $csproj = Join-Path $project 'egp-project.csproj'
    $document = [xml](Get-Content -LiteralPath $csproj -Raw)
    $import = $document.CreateElement('Import', $document.DocumentElement.NamespaceURI)
    $import.SetAttribute('Project', $validationTargets)
    [void]$document.DocumentElement.AppendChild($import)
    $document.Save($csproj)
}

# The copied NuGet config retains the same feeds even though the project moves deeper into the checkout.
$nugetPath = Join-Path $project 'NuGet.Config'
if (Test-Path -LiteralPath $nugetPath) {
    $nuget = [xml](Get-Content -LiteralPath $nugetPath -Raw)
    foreach ($source in $nuget.SelectNodes('/configuration/packageSources/add[@value]')) {
        $value = $source.GetAttribute('value')
        if (![IO.Path]::IsPathRooted($value) -and ![Uri]::IsWellFormedUriString($value, [UriKind]::Absolute)) {
            $source.SetAttribute('value', [IO.Path]::GetFullPath($value, $production))
        }
    }
    $nuget.Save($nugetPath)
}

if (Test-Path -LiteralPath (Join-Path $project 'tests/index/test_level_index.tscn')) {
    & (Join-Path $PSScriptRoot 'stage-test-level-index.ps1') -ProjectPath $project | Out-Null
}
if (!$SkipImport) {
    & (Join-Path $PSScriptRoot 'initialize-gde-import.ps1') -ProjectPath $project *> (Join-Path $run 'initialize.log')
    $roaming = Join-Path $run 'userdata/roaming'
    $local = Join-Path $run 'userdata/local'
    New-Item -Path $roaming, $local -ItemType Directory -Force | Out-Null
    $previousRoaming = $env:APPDATA
    $previousLocal = $env:LOCALAPPDATA
    $console = Join-Path $run 'import.console.log'
    try {
        $env:APPDATA = $roaming
        $env:LOCALAPPDATA = $local
        $engine = Join-Path $root 'egp-engine/bin/godot.windows.editor.x86_64.mono.console.exe'
        & $engine --headless --path $project --log-file (Join-Path $run 'import.engine.log') --import *> $console
        if ($LASTEXITCODE) { throw "Validation project import failed. See $console" }
    } finally {
        $env:APPDATA = $previousRoaming
        $env:LOCALAPPDATA = $previousLocal
    }
}
Write-Output $project
