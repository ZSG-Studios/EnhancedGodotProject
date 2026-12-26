#Requires -Version 7.2
[CmdletBinding()]
param(
    [string]$Workspace = $PSScriptRoot,
    [string]$LogDirectory,
    [switch]$IsolatedRunner,
    [switch]$VerifyOnly
)

$ErrorActionPreference = 'Stop'
if (!$VerifyOnly -and !$IsolatedRunner) {
    throw 'Use -IsolatedRunner only on a separate Windows VM or hosted runner. Use -VerifyOnly to inspect a bundle without launching the engine.'
}
if (!$IsWindows) { throw 'This gate requires Windows x64.' }
[string]$root = (Resolve-Path -LiteralPath $Workspace).Path
$runner = Join-Path $root 'egp-tools/run-readiness.ps1'
$editor = Join-Path $root 'egp-engine/bin/godot.windows.editor.x86_64.mono.console.exe'
foreach ($required in $runner, $editor, (Join-Path $root 'egp-project/project.godot')) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing verified build input: $required" }
}

$manifestPath = Join-Path $root 'candidate-inputs.json'
$frozen = Test-Path -LiteralPath $manifestPath -PathType Leaf
if ($frozen) {
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $prefix = $root.TrimEnd('\') + '\'
    if ($manifest.candidate -ne '8bcb7986fa6b08727bac7d1db32920af445bf508' -or !$manifest.files.Count) {
        throw 'Expected the complete 8bcb7986 loopback candidate manifest.'
    }
    foreach ($file in $manifest.files) {
        $path = [IO.Path]::GetFullPath((Join-Path $root $file.path))
        if (!$path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or
            !(Test-Path -LiteralPath $path -PathType Leaf) -or
            (Get-FileHash -LiteralPath $path).Hash -cne $file.sha256) {
            throw "Frozen input is missing or its SHA-256 differs: $($file.path)"
        }
    }
    Write-Host "Verified $($manifest.files.Count) frozen files for $($manifest.candidate)."
} elseif ($VerifyOnly) {
    throw 'VerifyOnly requires the exact candidate bundle and candidate-inputs.json.'
}
if ($VerifyOnly) { return }

if (!$LogDirectory) { $LogDirectory = Join-Path $root ('.egp-data/logs/loopback-gate/' + [Guid]::NewGuid().ToString('N')) }
$logs = (New-Item -ItemType Directory -Force -Path $LogDirectory).FullName
$script = @'
$ErrorActionPreference = 'Stop'
$checks = @('joltln-2d','joltln-3d','litenet','ecs-litenet')
if ($env:EGP_LOOPBACK_FROZEN -eq 'true') {
    $project = Join-Path $env:EGP_LOOPBACK_WORKSPACE 'egp-project'
    & $env:EGP_LOOPBACK_READINESS -Check $checks -ProjectPath $project -SkipBuild
} else {
    & $env:EGP_LOOPBACK_READINESS -Check $checks
}
exit $LASTEXITCODE
'@
$child = [Diagnostics.ProcessStartInfo]::new((Join-Path $PSHOME 'pwsh.exe'))
$child.WorkingDirectory = $root
$child.UseShellExecute = $false
$child.CreateNoWindow = $true
$child.RedirectStandardOutput = $true
$child.RedirectStandardError = $true
foreach ($arg in '-NoProfile','-NonInteractive','-EncodedCommand',([Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script)))) {
    $child.ArgumentList.Add($arg)
}
$child.Environment['EGP_LOOPBACK_FROZEN'] = $frozen.ToString().ToLowerInvariant()
$child.Environment['EGP_LOOPBACK_WORKSPACE'] = $root
$child.Environment['EGP_LOOPBACK_READINESS'] = $runner
$child.Environment['APPDATA'] = (New-Item -ItemType Directory -Force -Path "$logs/userdata/roaming").FullName
$child.Environment['LOCALAPPDATA'] = (New-Item -ItemType Directory -Force -Path "$logs/userdata/local").FullName
$process = [Diagnostics.Process]::Start($child)
try {
    $stdout = $process.StandardOutput.ReadToEndAsync()
    $stderr = $process.StandardError.ReadToEndAsync()
    $timedOut = !$process.WaitForExit(600000)
    if ($timedOut) {
        if (!$process.HasExited) { $process.Kill($true) }
        $process.WaitForExit()
    }
    $output = $stdout.GetAwaiter().GetResult()
    $errors = $stderr.GetAwaiter().GetResult()
    $output | Set-Content -LiteralPath "$logs/readiness.log"
    $errors | Set-Content -LiteralPath "$logs/readiness.stderr.log"
    $output | Write-Host
    if ($errors) { $errors | Write-Host }
    $passed = !$timedOut -and $process.ExitCode -eq 0 -and $output -match '(?m)^\[readiness\] 4/4 scenes passed \(([1-9][0-9]*) checks in passing scenes\)\s*$'
    $assertions = if ($passed) { [int]$Matches[1] } else { 0 }
    [ordered]@{
        status = if ($passed) { 'passed' } else { 'failed' }
        frozenCandidate = $frozen
        candidate = if ($frozen) { $manifest.candidate }
        checks = @('joltln-2d','joltln-3d','litenet','ecs-litenet')
        assertions = $assertions
        exitCode = $process.ExitCode
        timedOut = $timedOut
    } | ConvertTo-Json | Set-Content -LiteralPath "$logs/result.json"
    if (!$passed) { throw "Four-scene loopback gate failed. See $logs." }
} finally {
    $process.Dispose()
}
