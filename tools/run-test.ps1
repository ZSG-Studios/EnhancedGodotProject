param(
  [Parameter(Mandatory = $true)][string]$Scene,
  [ValidateRange(1, 2147483647)][int]$FrameCap = 3000,
  [switch]$SkipBuild,
  [string]$LogPath,
  [string]$ProjectPath
)

# Build the C# project and run a scene without changing the project settings or importing assets.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$project = if ($ProjectPath) { (Resolve-Path -LiteralPath $ProjectPath).Path } else { Join-Path $root 'egodot-project' }
$scenePath = [IO.Path]::GetFullPath((Join-Path $project $Scene))
$projectPrefix = $project + [IO.Path]::DirectorySeparatorChar

if (-not $scenePath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase) -or
    -not (Test-Path -LiteralPath $scenePath -PathType Leaf) -or
    [IO.Path]::GetExtension($scenePath) -ne '.tscn') {
  throw "Scene must be a .tscn file under egodot-project: $Scene"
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
# Keep native diagnostic output visible in Windows PowerShell as well as in the engine log.
$ErrorActionPreference = 'Continue'
& (Join-Path $root 'egodot\bin\godot.windows.editor.x86_64.mono.console.exe') --headless --path $project --log-file $LogPath --quit-after $FrameCap $resource
exit $LASTEXITCODE
