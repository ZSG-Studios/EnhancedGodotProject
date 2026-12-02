param(
  [ValidateSet('ecs-physics', 'rollback-2d', 'boxln-2d', 'boxln-3d', 'litenet', 'ecs-litenet', 'limboai', 'opus')]
  [string[]]$Check,
  [switch]$SkipBuild,
  [switch]$NoRestore,
  [string]$ProjectPath
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$project = & (Join-Path $PSScriptRoot 'resolve-test-project.ps1') -ProjectPath $ProjectPath -SkipBuild:$SkipBuild -NoRestore:$NoRestore
$scenes = [ordered]@{
  'ecs-physics' = @{ Path = 'tests/test_ecs_physics.tscn'; Cap = 600; Success = '^\[ecs-physics\] ([1-9]\d*)/\1 passed\s*$' }
  'rollback-2d' = @{ Path = 'tests/test_rollback.tscn'; Cap = 1200; Success = '^\[rollback\] ALL PASSED\s*$' }
  'boxln-2d' = @{ Path = 'tests/test_boxln.tscn'; Cap = 1800; Success = '^\[boxln\] ALL PASSED\s*$' }
  'boxln-3d' = @{ Path = 'tests/test_boxln_3d.tscn'; Cap = 1800; Success = '^\[boxln3d\] ([1-9]\d*)/\1 passed\s*$' }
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
  $buildArgs = @('build', (Join-Path $project 'egp-project.csproj'), '-nologo', '-v', 'minimal', '--no-incremental')
  if ($NoRestore) {
    $buildArgs += '--no-restore'
  }
  & dotnet @buildArgs | Tee-Object -FilePath (Join-Path $logRoot 'build.log')
  if ($LASTEXITCODE -ne 0) { exit 2 }
}

$failures = 0
$assertions = 0
foreach ($id in $Check) {
  $scene = $scenes[$id]
  $logPath = Join-Path $logRoot "$id.log"
  Write-Host "`n=== $id ==="
  try {
    & (Join-Path $PSScriptRoot 'run-test.ps1') -Scene $scene.Path -FrameCap $scene.Cap -LogPath $logPath -ProjectPath $project -SkipBuild
    $code = $LASTEXITCODE
  } catch {
    Write-Warning $_
    $code = 1
  }
  $lines = @()
  if (Test-Path -LiteralPath $logPath) {
    $lines = @(Get-Content -LiteralPath $logPath)
  }
  $passed = @($lines -match '^(?:PASS |\[PASS\] )').Count
  if ($code -eq 0 -and $passed -gt 0 -and
      ($lines -match $scene.Success) -and -not ($lines -match '^(?:FAIL |\[FAIL\] |(?:SCRIPT )?ERROR:)')) {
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
