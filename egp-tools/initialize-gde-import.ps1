#Requires -Version 7.2
[CmdletBinding()]
param(
    [string]$ProjectPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'egp-project')
)

$ErrorActionPreference = 'Stop'
$project = Get-Item -LiteralPath $ProjectPath
if ($project -isnot [IO.DirectoryInfo] -or ($project.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'ProjectPath must point to a directory containing project.godot.'
}
$settings = Join-Path $project.FullName 'project.godot'
$projectFile = Get-Item -LiteralPath $settings -ErrorAction SilentlyContinue
if ($projectFile -isnot [IO.FileInfo] -or ($projectFile.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw "Project file not found at $settings"
}

$section = ''
$cacheName = '.godot'
foreach ($line in [IO.File]::ReadLines($settings)) {
    if ($line -match '^\s*\[([^\]]+)\]\s*(?:;.*)?$') {
        $section = $Matches[1]
    } elseif ($section -eq 'application' -and
              $line -match '^\s*config/use_hidden_project_data_directory\s*=\s*(true|false)\s*(?:;.*)?$') {
        $cacheName = if ($Matches[1] -eq 'true') { '.godot' } else { 'godot' }
    }
}
$cache = Join-Path $project.FullName $cacheName
$list = Join-Path $cache 'extension_list.cfg'
foreach ($path in @($cache, $list)) {
    $existing = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Refusing to write through a linked project cache path: $path"
    }
}

$pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
$pending.Push($project)
$manifests = [Collections.Generic.SortedSet[string]]::new([StringComparer]::Ordinal)
while ($pending.Count) {
    $directory = $pending.Pop()
    foreach ($file in $directory.EnumerateFiles()) {
        if ($file.Name.StartsWith('.') -or $file.Extension -ine '.gdextension' -or
            ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) { continue }
        $relative = [IO.Path]::GetRelativePath($project.FullName, $file.FullName).Replace('\', '/')
        if ($relative.Contains("`n") -or $relative.Contains("`r")) {
            throw "A GDExtension path contains a line break: $relative"
        }
        [void]$manifests.Add("res://$relative")
    }
    foreach ($child in $directory.EnumerateDirectories()) {
        if ($child.Name.StartsWith('.') -or $child.FullName -eq $cache -or
            ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            [IO.File]::Exists((Join-Path $child.FullName '.gdignore')) -or
            [IO.File]::Exists((Join-Path $child.FullName 'project.godot'))) { continue }
        $pending.Push($child)
    }
}

if ($manifests.Count -eq 0 -and ![IO.File]::Exists($list)) {
    Write-Output 'No GDExtension manifests found.'
    return
}

[void][IO.Directory]::CreateDirectory($cache)
$contents = ($manifests -join "`n")
if ($manifests.Count) { $contents += "`n" }
if (![IO.File]::Exists($list) -or [IO.File]::ReadAllText($list) -cne $contents) {
    $temporary = Join-Path $cache ([IO.Path]::GetRandomFileName())
    try {
        [IO.File]::WriteAllText($temporary, $contents)
        [IO.File]::Move($temporary, $list, $true)
    } finally {
        [IO.File]::Delete($temporary)
    }
}
Write-Output "Prepared $($manifests.Count) GDExtension manifest paths in $list"
