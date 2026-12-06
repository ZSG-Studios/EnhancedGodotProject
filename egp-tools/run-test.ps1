param(
  [Parameter(Mandatory = $true)][string]$Scene,
  [ValidateRange(1, 2147483647)][int]$FrameCap = 3000,
  [switch]$SkipBuild,
  [switch]$RuntimeOnly,
  [ValidateRange(0, 2147483)][int]$TimeoutSeconds = 0,
  [string]$Python = $(if ($env:OS -eq "Windows_NT") { "python" } else { "python3" }),
  [string]$LogPath,
  [string]$ProjectPath,
  [string]$EditorPath,
  [string]$Xmake
)

# Build the C# project and run a scene in the resolved project.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$lifecycleHelper = Join-Path $PSScriptRoot 'xmake/validation/lifecycle.ps1'
$ownedLauncher = Join-Path $PSScriptRoot 'xmake/validation/owned_runtime.py'
. $lifecycleHelper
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
  $LogPath = Join-Path (Join-Path $root ('.egp-data/logs/tests/' + [guid]::NewGuid().ToString('N'))) 'engine.log'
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
# Drain both native streams to immutable physical logs before classifying shutdown.
  $stdoutPath = $LogPath + '.stdout.log'
  $stderrPath = $LogPath + '.stderr.log'
  $receiptPath = $LogPath + '.lifecycle.json'
  $treeReceiptPath = $LogPath + '.owned-tree.json'
  foreach ($path in @($LogPath, $stdoutPath, $stderrPath, $receiptPath, $treeReceiptPath)) {
    if (Test-Path -LiteralPath $path) { throw "Preserve existing test evidence: $path" }
  }
  $info = [Diagnostics.ProcessStartInfo]::new()
  $info.FileName = $Python; $info.UseShellExecute = $false
  $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
  $info.WorkingDirectory = $project
  $nativeArguments = [Collections.Generic.List[string]]::new()
  foreach ($arg in @('--headless', '--verbose', '--path', $project, '--log-file', $LogPath, '--quit-after', "$FrameCap", $resource)) { $nativeArguments.Add($arg) }
  if ($RuntimeOnly) { $nativeArguments.Add('--'); $nativeArguments.Add('--runtime-only') }
  foreach ($arg in @($ownedLauncher, '--timeout-seconds', "$TimeoutSeconds", '--receipt', $treeReceiptPath, '--', $engine)) { $info.ArgumentList.Add($arg) }
  foreach ($arg in $nativeArguments) { $info.ArgumentList.Add($arg) }
  $sources = [ordered]@{ controller = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant(); helper = (Get-FileHash -LiteralPath $lifecycleHelper -Algorithm SHA256).Hash.ToLowerInvariant(); launcher = (Get-FileHash -LiteralPath $ownedLauncher -Algorithm SHA256).Hash.ToLowerInvariant() }
  $process = [Diagnostics.Process]::new(); $process.StartInfo = $info
  $streams = @()
  $started = $false
  $timedOut = $false
  try {
    $streams += [IO.File]::Open($stdoutPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    $streams += [IO.File]::Open($stderrPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    if (!$process.Start()) { throw 'Unable to start test editor.' }
    $started = $true
    $copies = @($process.StandardOutput.BaseStream.CopyToAsync($streams[0]), $process.StandardError.BaseStream.CopyToAsync($streams[1]))
    if ($TimeoutSeconds -gt 0 -and !$process.WaitForExit(($TimeoutSeconds + 30) * 1000)) {
      $timedOut = $true
      # Terminate only this runner's owned native process and its descendants.
      try { $process.Kill($true) } catch [InvalidOperationException] { if (!$process.HasExited) { throw } }
      if (!$process.WaitForExit(10000)) { throw 'Timed-out native process did not terminate.' }
    } else {
      $process.WaitForExit()
    }
    if (![Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]$copies, 10000)) { throw 'Owned-runtime streams did not drain after launcher terminal.' }
    $ownedExit = $process.ExitCode
  } finally {
    if ($started -and !$process.HasExited) {
      $process.Kill($true)
      if (!$process.WaitForExit(10000)) { throw 'Owned native process did not terminate during cleanup.' }
    }
    foreach ($stream in $streams) { $stream.Dispose() }
    $process.Dispose()
  }
  foreach ($path in @($stdoutPath, $stderrPath)) { Get-Content -LiteralPath $path | ForEach-Object { Write-Host $_ } }
  $lifecycle = Get-EgpLifecycleEvidence -LogPath @($LogPath, $stdoutPath, $stderrPath) -RequireVerbose
  $sourceStable = $sources.controller -ceq (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant() -and $sources.helper -ceq (Get-FileHash -LiteralPath $lifecycleHelper -Algorithm SHA256).Hash.ToLowerInvariant() -and $sources.launcher -ceq (Get-FileHash -LiteralPath $ownedLauncher -Algorithm SHA256).Hash.ToLowerInvariant()
  $tree = Get-Content -LiteralPath $treeReceiptPath -Raw | ConvertFrom-Json
  $nativeExit = $tree.root_exit
  $treePassed = $tree.state -eq 'DONE' -and $tree.source_stable -and @($tree.remaining_pids).Count -eq 0
  $timedOut = $timedOut -or $tree.reason -eq 'timeout'
  $exitCode = $ownedExit
  if (!$treePassed) { $exitCode = 1 }
  if (!$lifecycle.passed -or !$sourceStable) { $exitCode = 1 }
  if ($timedOut) { $exitCode = 124 }
  [ordered]@{ version = 1; policy = (Get-EgpLifecyclePolicy); arguments = @($nativeArguments); ownedTree = $tree; ownedExit = $ownedExit; timeoutSeconds = $TimeoutSeconds; timedOut = $timedOut; nativeExit = $nativeExit; exit = $exitCode; sourceStable = $sourceStable; sources = $sources; lifecycle = $lifecycle } | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $receiptPath -Encoding utf8
  if (!$lifecycle.passed -or !$sourceStable) { Write-Warning "Test lifecycle/source gate failed: $($lifecycle.failures -join ' ')" }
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
