param(
  [Parameter(Mandatory = $true)][string]$Scene,
  [ValidateRange(1, 2147483647)][int]$FrameCap = 3000,
  [switch]$SkipBuild,
  [string]$LogPath,
  [string]$ProjectPath,
  [string]$EditorPath,
  [string]$Xmake
)

# Build the C# project and run a scene in the resolved project.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtimeBuild = $null
try {
$project = & (Join-Path $PSScriptRoot 'resolve-test-project.ps1') -ProjectPath $ProjectPath -SkipBuild:$SkipBuild -Packaged:(!$SkipBuild)
$scenePath = [IO.Path]::GetFullPath((Join-Path $project $Scene))
$projectPrefix = $project + [IO.Path]::DirectorySeparatorChar

if (-not $scenePath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase) -or
    -not (Test-Path -LiteralPath $scenePath -PathType Leaf) -or
    [IO.Path]::GetExtension($scenePath) -ne '.tscn') {
  throw "Scene must be a .tscn file under the resolved project: $Scene"
}
if (-not $SkipBuild) {
  try {
    $runtimeBuild = & (Join-Path $PSScriptRoot 'xmake/docs/build-runtime-project.ps1') -ProjectPath $project -EditorPath $EditorPath -Xmake $Xmake
    $project = $runtimeBuild.RuntimeProject
    $EditorPath = $runtimeBuild.Editor
    $projectPrefix = $project + [IO.Path]::DirectorySeparatorChar
    $scenePath = [IO.Path]::GetFullPath((Join-Path $project $Scene))
    if (!$scenePath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase) -or
        !(Test-Path -LiteralPath $scenePath -PathType Leaf)) { throw 'Built scratch project does not contain the selected scene.' }
  } catch { Write-Warning $_; exit 3 }
}
$engine = & (Join-Path $PSScriptRoot 'xmake/docs/resolve-runtime-editor.ps1') -EditorPath $EditorPath -Workspace $root
if (!(Test-Path -LiteralPath $engine -PathType Leaf)) { throw "Matching EGP editor is missing; pass -EditorPath: $engine" }
if (-not $LogPath) {
  $LogPath = Join-Path (Join-Path $root '.egp-data/logs/tests') (([IO.Path]::GetFileNameWithoutExtension($Scene)) + '-engine.log')
}
$LogPath = [IO.Path]::GetFullPath($LogPath)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $LogPath) | Out-Null
$resource = 'res://' + $scenePath.Substring($projectPrefix.Length).Replace('\', '/')
# A staged checkout keeps Godot's user:// alongside its own project, including when passed explicitly.
$stagedPrefix = (Join-Path $root '.egp-data') + [IO.Path]::DirectorySeparatorChar
$previousRoaming = $env:APPDATA
$previousLocal = $env:LOCALAPPDATA
$previousXdgData = $env:XDG_DATA_HOME
$previousXdgConfig = $env:XDG_CONFIG_HOME
$previousXdgCache = $env:XDG_CACHE_HOME
try {
  if ($project.StartsWith($stagedPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    $run = Join-Path $project '.godot/egp-userdata'
    $env:APPDATA = Join-Path $run 'userdata/roaming'
    $env:LOCALAPPDATA = Join-Path $run 'userdata/local'
    $env:XDG_DATA_HOME = Join-Path $run 'data'
    $env:XDG_CONFIG_HOME = Join-Path $run 'config'
    $env:XDG_CACHE_HOME = Join-Path $run 'cache'
    New-Item -ItemType Directory -Path $env:APPDATA, $env:LOCALAPPDATA, $env:XDG_DATA_HOME, $env:XDG_CONFIG_HOME, $env:XDG_CACHE_HOME -Force | Out-Null
  }
# Keep native diagnostic output visible in Windows PowerShell as well as in the engine log.
  $ErrorActionPreference = 'Continue'
  & $engine --headless --path $project --log-file $LogPath --quit-after $FrameCap $resource
  $exitCode = $LASTEXITCODE
} finally {
  $env:APPDATA = $previousRoaming
  $env:LOCALAPPDATA = $previousLocal
  $env:XDG_DATA_HOME = $previousXdgData
  $env:XDG_CONFIG_HOME = $previousXdgConfig
  $env:XDG_CACHE_HOME = $previousXdgCache
}
exit $exitCode

} finally {
  if ($null -ne $runtimeBuild) { $runtimeBuild.Lease.Dispose() }
}
