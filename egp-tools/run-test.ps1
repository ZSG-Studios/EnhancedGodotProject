param(
  [Parameter(Mandatory = $true)][string]$Scene,
  [ValidateRange(1, 2147483647)][int]$FrameCap = 3000,
  [switch]$SkipBuild,
  [string]$LogPath,
  [string]$ProjectPath
)

# Build the C# project and run a scene in the resolved project.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$project = & (Join-Path $PSScriptRoot 'resolve-test-project.ps1') -ProjectPath $ProjectPath -SkipBuild:$SkipBuild
$scenePath = [IO.Path]::GetFullPath((Join-Path $project $Scene))
$projectPrefix = $project + [IO.Path]::DirectorySeparatorChar

if (-not $scenePath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase) -or
    -not (Test-Path -LiteralPath $scenePath -PathType Leaf) -or
    [IO.Path]::GetExtension($scenePath) -ne '.tscn') {
  throw "Scene must be a .tscn file under the resolved project: $Scene"
}
if (-not $SkipBuild) {
  # An addon build can copy sources with older timestamps than the current assembly.
  & dotnet build (Join-Path $project 'egp-project.csproj') -nologo -v q --no-incremental
  if ($LASTEXITCODE -ne 0) { exit 3 }
}
if (-not $LogPath) {
  $LogPath = Join-Path (Join-Path $root '.egp-data/logs/tests') (([IO.Path]::GetFileNameWithoutExtension($Scene)) + '-engine.log')
}
$LogPath = [IO.Path]::GetFullPath($LogPath)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $LogPath) | Out-Null
$resource = 'res://' + $scenePath.Substring($projectPrefix.Length).Replace('\', '/')
# A staged checkout keeps Godot's user:// alongside its own project, including when passed explicitly.
$stagedPrefix = (Join-Path $root '.egp-data/tests/validation-projects') + [IO.Path]::DirectorySeparatorChar
$previousRoaming = $env:APPDATA
$previousLocal = $env:LOCALAPPDATA
try {
  if ($project.StartsWith($stagedPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    $run = Split-Path -Parent $project
    $env:APPDATA = Join-Path $run 'userdata/roaming'
    $env:LOCALAPPDATA = Join-Path $run 'userdata/local'
    New-Item -ItemType Directory -Path $env:APPDATA, $env:LOCALAPPDATA -Force | Out-Null
  }
# Keep native diagnostic output visible in Windows PowerShell as well as in the engine log.
  $ErrorActionPreference = 'Continue'
  & (Join-Path $root 'egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe') --headless --path $project --log-file $LogPath --quit-after $FrameCap $resource
  $exitCode = $LASTEXITCODE
} finally {
  $env:APPDATA = $previousRoaming
  $env:LOCALAPPDATA = $previousLocal
}
exit $exitCode
