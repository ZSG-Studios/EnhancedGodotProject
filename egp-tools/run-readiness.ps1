param(
  [ValidateSet('ecs-physics', 'rollback-2d', 'joltln-2d', 'joltln-3d', 'litenet', 'ecs-litenet', 'limboai', 'opus')]
  [string[]]$Check,
  [switch]$SkipBuild,
  [switch]$RuntimeOnly,
  [ValidateRange(1, 86400)][int]$TimeoutSeconds = 120,
  [string]$Python = $(if ($env:OS -eq "Windows_NT") { "python" } else { "python3" }),
  [switch]$NoRestore,
  [string]$ProjectPath,
  [string]$EditorPath,
  [string]$Xmake,
  [switch]$ScheduledImport,
  [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')][string]$RuntimeNamespace
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'xmake/validation/lifecycle.ps1')
$runtimeBuild = $null
try {
if ($NoRestore -and !$ProjectPath) { throw 'Pass -ProjectPath to an existing staged project for -NoRestore.' }
$project = & (Join-Path $PSScriptRoot 'resolve-test-project.ps1') -ProjectPath $ProjectPath -SkipBuild:$SkipBuild -NoRestore:$NoRestore -Packaged:(!$SkipBuild)
$scenes = [ordered]@{
  'ecs-physics' = @{ Path = 'tests/test_ecs_physics.tscn'; Cap = 600; Success = '^\[ecs-physics\] ([1-9]\d*)/\1 passed\s*$' }
  'rollback-2d' = @{ Path = 'tests/test_rollback.tscn'; Cap = 1200; Success = '^\[rollback\] ALL PASSED\s*$' }
  'joltln-2d' = @{ Path = 'tests/test_joltln.tscn'; Cap = 1800; Success = '^\[joltln\] ALL PASSED\s*$' }
  'joltln-3d' = @{ Path = 'tests/test_joltln_3d.tscn'; Cap = 1800; Success = '^\[joltln3d\] ([1-9]\d*)/\1 passed\s*$' }
  'litenet' = @{ Path = 'tests/test_litenet.tscn'; Cap = 1200; Success = '^\[litenet\] ([1-9]\d*)/\1 passed\s*$' }
  'ecs-litenet' = @{ Path = 'tests/test_ecs_litenet.tscn'; Cap = 1800; Success = '^\[ecs-litenet\] ([1-9]\d*)/\1 passed\s*$' }
  'limboai' = @{ Path = 'tests/test_limboai.tscn'; Cap = 600; Success = '^LimboAI: [1-9]\d* checks passed, exit 0\s*$' }
  'opus' = @{ Path = 'tests/test_opus.tscn'; Cap = 600; Success = '^\[opus\] ([1-9]\d*)/\1 passed\s*$' }
}
if (-not $Check) {
  $Check = @($scenes.Keys)
}

$logRoot = Join-Path $root ('.egp-data/logs/readiness/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
Write-Host "Readiness logs: $logRoot"
if (-not $SkipBuild) {
  try {
    $buildOptions = @{}
    if ($RuntimeNamespace) { $buildOptions.RuntimeNamespace = $RuntimeNamespace }
    if ($ScheduledImport) { $buildOptions.ScheduledImport = $true }
    $runtimeBuild = & (Join-Path $PSScriptRoot 'xmake/docs/build-runtime-project.ps1') -ProjectPath $project -EditorPath $EditorPath -Xmake $Xmake -NoRestore:$NoRestore @buildOptions
    $project = $runtimeBuild.RuntimeProject
    $EditorPath = $runtimeBuild.Editor
    Copy-Item -LiteralPath (Join-Path $runtimeBuild.LogPath 'build.log') -Destination (Join-Path $logRoot 'build.log')
  } catch { Write-Warning $_; exit 2 }
}

$failures = 0
$assertions = 0
foreach ($id in $Check) {
  $scene = $scenes[$id]
  $logPath = Join-Path $logRoot "$id.log"
  Write-Host "`n=== $id ==="
  try {
    & (Join-Path $PSScriptRoot 'run-test.ps1') -Scene $scene.Path -FrameCap $scene.Cap -LogPath $logPath -ProjectPath $project -SkipBuild -EditorPath $EditorPath -RuntimeOnly:$RuntimeOnly -TimeoutSeconds $TimeoutSeconds -Python $Python
    $code = $LASTEXITCODE
  } catch {
    Write-Warning $_
    $code = 1
  }
  $lines = @()
  if (Test-Path -LiteralPath $logPath) {
    $lines = @(Get-Content -LiteralPath $logPath)
  }
  $lifecycle = Get-EgpLifecycleEvidence -LogPath @($logPath, ($logPath + '.stdout.log'), ($logPath + '.stderr.log')) -RequireVerbose
  $physical = Get-EgpPhysicalEvidence -LogPath @($logPath, ($logPath + '.stdout.log'), ($logPath + '.stderr.log'))
  $passed = @($lines -match '^(?:PASS |\[PASS\] )').Count
  if ($code -eq 0 -and $lifecycle.passed -and $physical.passed -and $passed -gt 0 -and
      ($lines -match $scene.Success)) {
    $assertions += $passed
    Write-Host "[readiness] $id passed ($passed checks)"
  } else {
    $failures++
    Write-Warning "$id failed or did not finish (engine exit $code)"
  }
}

$passedScenes = $Check.Count - $failures
Write-Host "[readiness] $passedScenes/$($Check.Count) scenes passed ($assertions checks in passing scenes)"
if ($failures -gt 0) { exit 1 }
exit 0

} finally {
  if ($null -ne $runtimeBuild) { $runtimeBuild.Lease.Dispose() }
}
