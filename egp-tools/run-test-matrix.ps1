#Requires -Version 7.2
[CmdletBinding()]
param(
  [string[]]$Case,
  [ValidateSet('local', 'listen', 'dedicated')][string[]]$Mode = @('local', 'listen', 'dedicated'),
  [int]$Seed = 1729,
  [ValidateRange(1, 50)][int]$Repeat = 1,
  [ValidateRange(1, 1800)][int]$TimeoutSeconds = 90,
  [string]$ProjectPath,
  [string]$ManifestPath = (Join-Path $PSScriptRoot 'test-matrix.json'),
  [switch]$SkipBuild,
  [switch]$NoRestore,
  [switch]$RequireAddonCoverage,
  [switch]$List,
  [string]$PackagedRuntime,
  [string]$EditorPath,
  [string]$CandidateManifestPath,
  [string]$Xmake,
  [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')][string]$RuntimeNamespace
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$lifecycleHelper = Join-Path $PSScriptRoot 'xmake/validation/lifecycle.ps1'
. $lifecycleHelper
$lifecyclePolicy = Get-EgpLifecyclePolicy
$runtimeBuild = $null
function Get-CandidateFileDigest([string]$Path) {
  (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Assert-CandidatePhysicalPath([string]$Path) {
  # Prepared cohorts use physical paths; refusing all links also prevents a
  # parent-directory junction from silently moving a listed file out of scope.
  for ($current = $Path; $current; $current = Split-Path -Parent $current) {
    $item = Get-Item -LiteralPath $current -Force -ErrorAction Stop
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Candidate path contains a link/reparse point: $current" }
  }
}
function Test-CandidateAbsolutePath($Path) {
  $Path -is [string] -and ![string]::IsNullOrWhiteSpace($Path) -and
    $Path -cnotmatch '[\r\n]' -and [IO.Path]::IsPathFullyQualified($Path)
}
function Assert-CandidateFiles($Files, [string]$Root, [bool]$Required) {
  if ($Files -isnot [array] -or ($Required -and !$Files.Count)) { throw 'Candidate closure must be an array; project closure must be nonempty.' }
  $comparer = if ([OperatingSystem]::IsWindows()) { [StringComparer]::OrdinalIgnoreCase } else { [StringComparer]::Ordinal }
  $seen = [Collections.Generic.HashSet[string]]::new($comparer)
  foreach ($file in $Files) {
    if ($file -isnot [Collections.IDictionary] -or $file.path -isnot [string] -or
        $file.path -cnotmatch '\A[^\\:/\r\n]+(?:/[^\\:/\r\n]+)*\z' -or
        @($file.path.Split('/') | Where-Object { $_ -in '.','..' }).Count -or
        !$seen.Add($file.path) -or $file.sha256 -isnot [string] -or $file.sha256 -cnotmatch '\A[a-f0-9]{64}\z') {
      throw 'Invalid or duplicate candidate relative file/hash.'
    }
    if ([OperatingSystem]::IsWindows() -and @($file.path.Split('/') | Where-Object {
        $_ -match '[. ]$|[<>"|?*]' -or $_ -match '^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)'
      }).Count) { throw 'Candidate path has a Windows alias or reserved component.' }
    $path = [IO.Path]::GetFullPath((Join-Path $Root $file.path))
    $relative = [IO.Path]::GetRelativePath($Root, $path).Replace('\','/')
    if ($relative -eq '..' -or $relative.StartsWith('../') -or [IO.Path]::IsPathRooted($relative)) { throw 'Candidate file escapes its declared root.' }
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Candidate file is absent: $path" }
    Assert-CandidatePhysicalPath $path
    if ((Get-CandidateFileDigest $path) -cne $file.sha256) { throw "Candidate file hash changed: $path" }
  }
}
function Get-ValidatedCandidate([string]$Path, [string]$ExpectedDigest, [string]$SelectedEngine, [string]$PreparedProject, [string]$RequiredPackage = '') {
  if (!(Test-CandidateAbsolutePath $Path) -or $ExpectedDigest -cnotmatch '\A[a-f0-9]{64}\z') { throw 'Candidate manifest requires an absolute host path and lowercase SHA256.' }
  Assert-CandidatePhysicalPath $Path
  $raw = [IO.File]::ReadAllBytes($Path)
  $digest = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($raw)).ToLowerInvariant()
  if ($digest -cne $ExpectedDigest) { throw 'Candidate manifest raw bytes changed.' }
  $candidate = [Text.UTF8Encoding]::new($false, $true).GetString($raw) | ConvertFrom-Json -AsHashtable
  if ($candidate -isnot [Collections.IDictionary] -or
      !(($candidate.schema -is [int] -or $candidate.schema -is [long]) -and $candidate.schema -eq 1) -or
      $candidate.kind -isnot [string] -or $candidate.kind -cne 'egp-validation-candidate' -or
      $candidate.id -isnot [string] -or [string]::IsNullOrWhiteSpace($candidate.id) -or $candidate.id -cmatch '[\r\n]' -or
      $candidate.platform -isnot [string] -or $candidate.platform -cnotin 'linux','windows' -or
      $candidate.arch -isnot [string] -or $candidate.arch -cne 'x86_64' -or
      $candidate.mode -isnot [string] -or $candidate.mode -cnotin 'debug','release' -or
      $candidate.engine -isnot [Collections.IDictionary] -or $candidate.project -isnot [Collections.IDictionary] -or
      !(Test-CandidateAbsolutePath $candidate.engine.path) -or !(Test-CandidateAbsolutePath $candidate.project.root) -or
      $candidate.engine.sha256 -isnot [string] -or $candidate.engine.sha256 -cnotmatch '\A[a-f0-9]{64}\z') { throw 'Malformed candidate identity or root descriptors.' }
  $comparison = if ([OperatingSystem]::IsWindows()) { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
  $enginePath = [IO.Path]::GetFullPath($candidate.engine.path)
  $projectPath = [IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetFullPath($candidate.project.root))
  if (!(Test-CandidateAbsolutePath $SelectedEngine) -or !(Test-CandidateAbsolutePath $PreparedProject) -or
      ![string]::Equals($enginePath, [IO.Path]::GetFullPath($SelectedEngine), $comparison) -or
      ![string]::Equals($projectPath, [IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetFullPath($PreparedProject)), $comparison)) { throw 'Candidate differs from final selected engine/prepared project.' }
  if (!(Test-Path -LiteralPath $enginePath -PathType Leaf) -or !(Test-Path -LiteralPath $projectPath -PathType Container)) { throw 'Candidate engine/project is absent.' }
  Assert-CandidatePhysicalPath $enginePath
  Assert-CandidatePhysicalPath $projectPath
  if ((Get-CandidateFileDigest $enginePath) -cne $candidate.engine.sha256) { throw 'Candidate engine bytes changed.' }
  Assert-CandidateFiles $candidate.project.files $projectPath $true
  if ($candidate.engine.Contains('files')) { Assert-CandidateFiles $candidate.engine.files (Split-Path -Parent $enginePath) $false }
  if ($RequiredPackage) {
    if (!(Test-CandidateAbsolutePath $RequiredPackage) -or !$candidate.engine.Contains('files') -or
        !@($candidate.engine.files | Where-Object {
          [string]::Equals([IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $enginePath) $_.path)), [IO.Path]::GetFullPath($RequiredPackage), $comparison)
        }).Count) { throw 'Candidate engine closure must include the actual selected package PCK.' }
  }
  # Also detect a manifest replacement while the closure hashes were read.
  if ((Get-CandidateFileDigest $Path) -cne $digest) { throw 'Candidate manifest changed during closure validation.' }
  return [ordered]@{ schema=1; id=$candidate.id; sha256=$digest; platform=$candidate.platform; arch=$candidate.arch; mode=$candidate.mode }
}
$candidateDigest = $null
if ($CandidateManifestPath) {
  if (!(Test-CandidateAbsolutePath $CandidateManifestPath)) { throw 'CandidateManifestPath must be absolute on this execution host.' }
  Assert-CandidatePhysicalPath $CandidateManifestPath
  $candidateDigest = Get-CandidateFileDigest $CandidateManifestPath
}
try {
$manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json -AsHashtable
if ($manifest.version -ne 1 -or !$manifest.cases) {
  throw 'Expected a version 1 EGP test matrix with at least one case.'
}

$registered = [ordered]@{}
foreach ($entry in $manifest.cases) {
  if ($entry.id -cnotmatch '^[a-z][a-z0-9-]*$' -or $registered.Contains($entry.id) -or
      $entry.scene -notmatch '^res://[^\\]+\.tscn$' -or $entry.optional -isnot [bool] -or
      ($entry.extension -and $entry.extension -cnotmatch '^res://addons/(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)+[A-Za-z0-9_][A-Za-z0-9_.-]*\.gdextension$')) {
    throw "Invalid test matrix entry: $($entry.id)"
  }
  # An authored platform scope (e.g. a Windows-only vendor SDK) must cite its contract and stay optional.
  if ($entry.Contains('platforms') -and (!$entry.optional -or @($entry.platforms).Count -eq 0 -or
      @($entry.platforms | Where-Object { $_ -cnotin 'linux','windows' }).Count -or
      $entry.platformContract -isnot [string] -or [string]::IsNullOrWhiteSpace($entry.platformContract))) {
    throw "Invalid platform scope for test matrix entry: $($entry.id)"
  }
  $registered.Add($entry.id, $entry)
}
if ($List) {
  $registered.Values | ConvertTo-Json -Depth 6
  return
}
if (!$Case) { $Case = @($registered.Keys) }
$Mode = @($Mode | ForEach-Object { $_.ToLowerInvariant() })
foreach ($id in $Case) {
  if (!$registered.Contains($id)) { throw "Unknown case '$id'. Use -List to see the cases." }
}
if (@($Case | Sort-Object -Unique).Count -ne $Case.Count -or
    @($Mode | Sort-Object -Unique).Count -ne $Mode.Count) {
  throw 'Specify each case and mode at most once.'
}

if (!$PackagedRuntime -and $NoRestore -and !$ProjectPath) { throw 'Pass -ProjectPath to an existing staged project for -NoRestore.' }
$project = & (Join-Path $PSScriptRoot 'resolve-test-project.ps1') -ProjectPath $ProjectPath -SkipBuild:$SkipBuild -NoRestore:$NoRestore -Packaged:([bool]$PackagedRuntime -or !$SkipBuild)
$stagedPrefix = (Join-Path $root '.egp-data/tests') + [IO.Path]::DirectorySeparatorChar
$validationProject = $project.StartsWith($stagedPrefix, [StringComparison]::OrdinalIgnoreCase)
function Get-SelectedAddonCoverage([string]$project) {
$addonCoverage = $null
if ($RequireAddonCoverage) {
  $addonDirectory = Join-Path $project 'addons'
  if (!(Test-Path -LiteralPath $addonDirectory -PathType Container)) { throw 'The project has no addons directory.' }
  $installed = @(Get-ChildItem -LiteralPath $addonDirectory -Recurse -Filter '*.gdextension' -File |
    ForEach-Object { 'res://' + [IO.Path]::GetRelativePath($project, $_.FullName).Replace('\', '/') } | Sort-Object)
  $selected = @($Case | ForEach-Object { $registered[$_] } | Where-Object extension)
  $unmapped = @($installed | Where-Object { $_ -cnotin $selected.extension })
  $missingRequired = @($selected | Where-Object { !$_.optional -and $_.extension -cnotin $installed })
  if ($unmapped.Count) { throw "Installed manifests lack selected cases: $($unmapped -join ', ')" }
  if ($missingRequired.Count) { throw "Required manifests are absent: $($missingRequired.extension -join ', ')" }
  $addonCoverage = [ordered]@{
    installed = $installed
    casesByExtension = @($selected | Select-Object id, extension, optional)
    absentOptional = @($selected | Where-Object { $_.optional -and $_.extension -cnotin $installed } | ForEach-Object id)
  }
}
  return $addonCoverage
}
$addonCoverage = Get-SelectedAddonCoverage $project
if ($PackagedRuntime) { $engine = (Resolve-Path -LiteralPath $PackagedRuntime).Path } else {
  $engine = & (Join-Path $PSScriptRoot 'xmake/docs/resolve-runtime-editor.ps1') -EditorPath $EditorPath -Workspace $root
}
$workingDirectory = $project
if ($PackagedRuntime) {
  $engine = (Resolve-Path -LiteralPath $PackagedRuntime).Path
  $workingDirectory = Split-Path -Parent $engine
  $pack = $engine -replace '(?:\.console)?\.exe$', '.pck'
  if ($engine -eq $pack -or !(Test-Path -LiteralPath $engine -PathType Leaf) -or !(Test-Path -LiteralPath $pack -PathType Leaf)) {
    throw "PackagedRuntime must point to an exported Windows executable beside its separate PCK: $engine"
  }
  if (Test-Path -LiteralPath (Join-Path $workingDirectory 'project.godot')) {
    throw 'Run the test package from an export directory without a loose project.godot.'
  }
} elseif (!(Test-Path -LiteralPath $engine -PathType Leaf)) {
  throw "EGP Mono editor is missing: $engine"
}
$runId = [guid]::NewGuid().ToString('N')
$logRoot = Join-Path $root ".egp-data/logs/test-matrix/$runId"
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
Write-Host "Test matrix logs: $logRoot"

$summary = [ordered]@{
  version = 1; runId = $runId; project = $project; seed = $Seed; platform = ($IsWindows ? 'windows' : 'linux')
  candidate = $null
  lifecyclePolicy = $lifecyclePolicy
  lifecycleHelperSha256 = (Get-FileHash -LiteralPath $lifecycleHelper -Algorithm SHA256).Hash.ToLowerInvariant()
  controllerSha256 = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
  status = 'running'; buildExit = $null; runs = [Collections.Generic.List[object]]::new()
  addonCoverage = $addonCoverage; packagedRuntime = ($PackagedRuntime ? $engine : $null)
}
function Save-Summary {
  $summary | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $logRoot 'summary.json') -Encoding utf8
}
Save-Summary

if (!$SkipBuild -and !$PackagedRuntime) {
  try {
    $buildOptions = @{}
    if ($RuntimeNamespace) { $buildOptions.RuntimeNamespace = $RuntimeNamespace }
    $runtimeBuild = & (Join-Path $PSScriptRoot 'xmake/docs/build-runtime-project.ps1') -ProjectPath $project -EditorPath $EditorPath -Xmake $Xmake -NoRestore:$NoRestore @buildOptions
    $project = $runtimeBuild.RuntimeProject
    $engine = $runtimeBuild.Editor
    $workingDirectory = $project
    $validationProject = $true
    $addonCoverage = Get-SelectedAddonCoverage $project
    $summary.project = $project
    $summary.addonCoverage = $addonCoverage
    $summary.buildExit = 0
    Copy-Item -LiteralPath (Join-Path $runtimeBuild.LogPath 'build.log') -Destination (Join-Path $logRoot 'build.log')
    Save-Summary
  } catch {
    $summary.buildExit = if ($_.Exception.Data.Contains('ExitCode')) { $_.Exception.Data['ExitCode'] } else { 1 }
    $summary.status = 'build-failed'
    Save-Summary
    Write-Warning $_
    exit 2
  }
}

$requiredCandidatePackage = if ($PackagedRuntime) { $pack } else { $null }
# Final build/staging resolution above may replace both inputs. Bind only now,
# before any physical role, and preserve a terminal rejection summary on drift.
if ($CandidateManifestPath) {
  try {
    $summary.candidate = Get-ValidatedCandidate $CandidateManifestPath $candidateDigest $engine $project $requiredCandidatePackage
    Save-Summary
  } catch {
    $summary.status = 'candidate-failed'
    Save-Summary
    throw
  }
}

function Start-Role($directory, $test, [string]$mode, [string]$role, [string]$token, [int]$port) {
  $info = [Diagnostics.ProcessStartInfo]::new()
  $info.FileName = $engine
  $info.WorkingDirectory = $workingDirectory
  $info.UseShellExecute = $false
  $info.CreateNoWindow = $true
  $info.RedirectStandardOutput = $true
  $info.RedirectStandardError = $true
  if ($validationProject) {
    $userdata = Join-Path $directory "$role-userdata"
    $roaming = Join-Path $userdata 'roaming'
    $local = Join-Path $userdata 'local'
    New-Item -ItemType Directory -Path $roaming, $local -Force | Out-Null
    $info.Environment['APPDATA'] = $roaming
    $info.Environment['LOCALAPPDATA'] = $local
    foreach ($kind in @('DATA','CONFIG','CACHE')) {
      $path = Join-Path $userdata $kind.ToLowerInvariant()
      New-Item -ItemType Directory -Path $path -Force | Out-Null
      $info.Environment['XDG_' + $kind + '_HOME'] = $path
    }
  }
  $child = @{
    role = $role; process = $null; streams = @(); copies = @()
    result = $null; exitCode = $null; processId = $null; terminated = $false
    arguments = @(); lifecycle = $null
    engineLog = (Join-Path $directory "$role.engine.log")
    stdout = (Join-Path $directory "$role.stdout.log"); stderr = (Join-Path $directory "$role.stderr.log")
    readyFile = Join-Path $directory "$role.ready.json"
    readyReadRetries = 0
  }
  $common = @('--headless', '--verbose', '--rendering-method', 'dummy', '--rendering-driver', 'dummy', '--audio-driver', 'Dummy', '--max-fps', '120', '--log-file', $child.engineLog)
  $scene = if ($PackagedRuntime) { @('--', "--egp-test-scene=$($test.scene)") } else { @('--path', $project, $test.scene, '--') }
  foreach ($arg in ($common + $scene + @("--egp-case=$($test.id)", "--egp-mode=$mode", "--egp-role=$role",
      "--egp-run=$token", "--egp-seed=$Seed", "--egp-port=$port", "--egp-ready-file=$($child.readyFile)",
      "--egp-timeout-seconds=$TimeoutSeconds"))) {
    $info.ArgumentList.Add($arg)
  }
  $child.arguments = @($info.ArgumentList)
  try {
    foreach ($path in $child.stdout, $child.stderr) {
      $child.streams += [IO.FileStream]::new($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::ReadWrite, 1)
    }
    $child.process = [Diagnostics.Process]::Start($info)
    $child.processId = $child.process.Id
    $child.copies = @(
      $child.process.StandardOutput.BaseStream.CopyToAsync($child.streams[0])
      $child.process.StandardError.BaseStream.CopyToAsync($child.streams[1])
    )
    return $child
  } catch {
    Close-Role $child
    throw
  }
}

function Close-Role($child) {
  try {
    if ($null -ne $child.process) {
      if (!$child.process.HasExited) {
        try {
          $child.process.Kill($true)
          $child.terminated = $true
        }
        catch [InvalidOperationException] { if (!$child.process.HasExited) { throw } }
      }
      if (!$child.process.WaitForExit(5000)) { throw "Timed out cleaning up the $($child.role) role." }
      if ($child.copies.Count -and ![Threading.Tasks.Task]::WaitAll($child.copies, 5000)) {
        throw "Timed out draining the $($child.role) logs."
      }
      $child.exitCode = $child.process.ExitCode
    }
  } finally {
    foreach ($stream in $child.streams) { $stream.Dispose() }
    $child.streams = @()
    if ($null -ne $child.process) { $child.process.Dispose(); $child.process = $null }
  }
}

function Read-Marker($child, [string]$prefix, [switch]$Final) {
  $found = @()
  foreach ($line in @(Get-Content -LiteralPath $child.stdout)) {
    if (!$line.StartsWith($prefix, [StringComparison]::Ordinal)) { continue }
    try {
      $found += $line.Substring($prefix.Length) | ConvertFrom-Json -AsHashtable
    } catch {
      if ($Final) { throw "Invalid $prefix JSON from the $($child.role) role." }
    }
  }
  if ($found.Count -gt 1) { throw "The $($child.role) role emitted $prefix more than once." }
  if ($found.Count -eq 1) { return $found[0] }
}

function Confirm-Marker($marker, $test, [string]$mode, [string]$role, [string]$token) {
  if (!$marker -or $marker.version -ne 1 -or $marker.caseId -cne $test.id -or $marker.mode -cne $mode -or
      $marker.role -cne $role -or $marker.runId -cne $token) {
    throw "The $role role returned a missing or mismatched protocol marker."
  }
}

function Read-ReadyFile($child) {
  $stream = $null
  $reader = $null
  try {
    $share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
    $stream = [IO.File]::Open($child.readyFile, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
    $reader = [IO.StreamReader]::new($stream, [Text.UTF8Encoding]::new($false, $true))
    $json = $reader.ReadToEnd()
  } catch [IO.IOException] {
    $code = $_.Exception.GetBaseException().HResult -band 0xffff
    if ($code -notin 2,3,32,33) { throw }
    $child.readyReadRetries++
    return
  } finally {
    if ($reader) { $reader.Dispose() }
    if ($stream) { $stream.Dispose() }
  }
  try {
    $marker = $json | ConvertFrom-Json -AsHashtable
    if (!$marker) { throw 'Empty readiness marker.' }
    return $marker
  } catch {
    throw "Invalid server readiness file: $($child.readyFile)"
  }
}

function Complete-Role($child, $test, [string]$mode, [string]$token) {
  if ($child.copies.Count -and ![Threading.Tasks.Task]::WaitAll($child.copies, 5000)) {
    throw "Timed out draining the completed $($child.role) logs."
  }
  foreach ($stream in $child.streams) { $stream.Flush() }
  # All copy tasks are terminal: close writers before strict Windows log reads.
  foreach ($stream in $child.streams) { $stream.Dispose() }
  $child.streams = @()
  $child.exitCode = $child.process.ExitCode
  $child.lifecycle = Get-EgpLifecycleEvidence -LogPath @($child.engineLog, $child.stdout, $child.stderr) -RequireVerbose
  $result = Read-Marker $child 'EGP_TEST_RESULT ' -Final
  $child.result = $result
  Confirm-Marker $result $test $mode $child.role $token
  if ($result.seed -ne $Seed -or $result.elapsedMs -lt 0 -or
      $result.passed -lt 0 -or $result.failed -lt 0 -or $result.status -cnotin 'passed','failed','skipped' -or
      ($null -ne $result.fingerprint -and $result.fingerprint -cnotmatch '^[0-9A-F]{64}$')) {
    throw "The $($child.role) role returned an invalid result."
  }
  if ($child.exitCode -ne 0 -or $result.status -eq 'failed' -or $result.failed -gt 0) {
    $detail = (($result.message ?? '') -split "\r?\n",2)[0]
    if (!$detail) {
      $detail = Get-Content -LiteralPath $child.stdout | Where-Object { $_ -match '^\[FAIL\] ' } | Select-Object -First 1
    }
    throw "The $($child.role) role failed ($($result.failed) failed assertions, exit $($child.exitCode)). $detail"
  }
  if ($result.status -eq 'passed' -and $result.passed -lt 1) { throw "The $($child.role) role passed without asserting anything." }
  if ($result.status -eq 'skipped' -and (!$test.optional -or [string]::IsNullOrWhiteSpace($result.message))) {
    throw "Unexpected skip from the $($child.role) role. $($result.message)"
  }
  if ($test.Contains('platforms') -and $summary.platform -cnotin $test.platforms -and $result.status -ne 'skipped') {
    throw "The $($test.id) case ran on an unsupported platform ($($summary.platform)). $($test.platformContract)"
  }
  if ($RequireAddonCoverage -and $test.extension) {
    $absent = $test.id -cin $addonCoverage.absentOptional
    if ($result.status -eq 'skipped' -and !$absent) {
      throw "The installed extension $($test.extension) was skipped. $($result.message)"
    }
    if ($result.status -eq 'passed' -and $absent) {
      throw "The scenario passed with its declared extension absent: $($test.extension)"
    }
  }
  $errorLines = Get-Content -LiteralPath $child.stdout,$child.stderr | Where-Object { $_ -match '^\s*(?:SCRIPT )?ERROR:' }
  if ($errorLines) { throw "The $($child.role) role logged engine errors. $(@($errorLines)[0])" }
  if (!$child.lifecycle.passed) { throw "The $($child.role) role failed lifecycle evidence: $($child.lifecycle.failures -join ' ')" }
  return $result
}

function Confirm-PortReleased([int]$port) {
  $socket = [Net.Sockets.Socket]::new([Net.Sockets.AddressFamily]::InterNetwork,
    [Net.Sockets.SocketType]::Dgram, [Net.Sockets.ProtocolType]::Udp)
  try {
    $socket.ExclusiveAddressUse = $true
    $socket.Bind([Net.IPEndPoint]::new([Net.IPAddress]::Loopback, $port))
  } finally {
    $socket.Dispose()
  }
}

function Invoke-Case($test, [string]$mode, [int]$iteration) {
  $directory = Join-Path $logRoot "$($test.id)/$mode/$iteration"
  New-Item -ItemType Directory -Path $directory -Force | Out-Null
  $token = "$runId-$($test.id)-$mode-$iteration"
  $outcome = [ordered]@{
    caseId = $test.id; scene = $test.scene; mode = $mode; iteration = $iteration; optional = $test.optional
    status = 'failed'; reason = $null; roles = @(); launchedPort = $null; portReleased = $null
    plannedRoles = $mode -eq 'local' ? @('local') : @('server','client')
  }
  $children = @()
  $finished = @{}
  $timer = [Diagnostics.Stopwatch]::StartNew()
  try {
    $relative = $test.scene.Substring(6)
    $scenePath = [IO.Path]::GetFullPath((Join-Path $project $relative))
    if (!$scenePath.StartsWith($project+[IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
      throw "Scene is outside the project: $($test.scene)"
    }
    if (!(Test-Path -LiteralPath $scenePath -PathType Leaf)) { throw "Registered scene is missing: $($test.scene)" }
    $mainRole = $mode -eq 'local' ? 'local' : 'server'
    $children += $main = Start-Role $directory $test $mode $mainRole $token 0
    if ($mainRole -eq 'server') {
      while (!$outcome.launchedPort) {
        if ($timer.Elapsed.TotalSeconds -ge $TimeoutSeconds) {
          throw "Timed out waiting for the server readiness marker ($($main.readyReadRetries) transient read retries)."
        }
        if ($main.process.HasExited) {
          $result = Complete-Role $main $test $mode $token
          if ($result.status -ne 'skipped') { throw 'The server exited before publishing its ready port.' }
          $outcome.status = 'skipped'
          $outcome.reason = $result.message
          return $outcome
        }
        $marker = if (Test-Path -LiteralPath $main.readyFile -PathType Leaf) {
          Read-ReadyFile $main
        }
        if ($marker) {
          Confirm-Marker $marker $test $mode 'server' $token
          if ($marker.port -isnot [ValueType] -or $marker.port -lt 1 -or $marker.port -gt 65535 -or
              $marker.port -ne [int]$marker.port) { throw 'Server sent an invalid UDP port.' }
          $outcome.launchedPort = [int]$marker.port
        } else {
          Start-Sleep -Milliseconds 35
        }
      }
      $children += Start-Role $directory $test $mode 'client' $token $outcome.launchedPort
    }

    while ($finished.Count -lt $children.Count) {
      if ($timer.Elapsed.TotalSeconds -ge $TimeoutSeconds) { throw "Timed out after $TimeoutSeconds seconds." }
      foreach ($child in $children) {
        if ($finished.ContainsKey($child.role) -or !$child.process.HasExited) { continue }
        $finished[$child.role] = Complete-Role $child $test $mode $token
        if ($finished[$child.role].status -eq 'skipped' -and $mode -ne 'local') {
          throw 'A role skipped after its server had published readiness.'
        }
      }
      if ($finished.Count -lt $children.Count) { Start-Sleep -Milliseconds 35 }
    }
    $mainResult = $finished[$mainRole]
    if ($finished.Values | Where-Object { $_.fingerprint -cne $mainResult.fingerprint }) {
      throw 'The roles reported different fixture fingerprints.'
    }
    $outcome.status = $mainResult.status
    $outcome.reason = $mainResult.message
    $outcome.fingerprint = $mainResult.fingerprint
  } catch {
    $outcome.status = 'failed'
    $outcome.reason = $_.Exception.Message
  } finally {
    foreach ($child in $children) {
      try { Close-Role $child }
      catch {
        $outcome.status = 'failed'
        $outcome.reason = (@($outcome.reason, $_.Exception.Message) | Where-Object { $_ }) -join ' '
      }
      try {
        if (!$child.result) { $child.result = Read-Marker $child 'EGP_TEST_RESULT ' -Final }
      } catch {
        $outcome.status = 'failed'
        $outcome.reason = (@($outcome.reason, $_.Exception.Message) | Where-Object { $_ }) -join ' '
      }
      if (!$child.lifecycle) {
        $child.lifecycle = Get-EgpLifecycleEvidence -LogPath @($child.engineLog, $child.stdout, $child.stderr) -RequireVerbose
      }
      if (!$child.lifecycle.passed) {
        $outcome.status = 'failed'
        $outcome.reason = (@($outcome.reason, ($child.lifecycle.failures -join ' ')) | Where-Object { $_ }) -join ' '
      }
      $outcome.roles += [ordered]@{
        role = $child.role; processId = $child.processId; terminated = $child.terminated
        exitCode = $child.exitCode; result = $child.result
        arguments = $child.arguments; lifecycle = $child.lifecycle
        engineLog = $child.engineLog; stdout = $child.stdout; stderr = $child.stderr
        readyFile = (Test-Path -LiteralPath $child.readyFile -PathType Leaf) ? $child.readyFile : $null
        readyReadRetries = $child.readyReadRetries
      }
    }
    if ($outcome.launchedPort) {
      try {
        Confirm-PortReleased $outcome.launchedPort
        $outcome.portReleased = $true
      } catch {
        $outcome.portReleased = $false
        $outcome.status = 'failed'
        $outcome.reason = (@($outcome.reason, 'The loopback UDP port could not be rebound after process cleanup.') | Where-Object { $_ }) -join ' '
      }
    }
    $outcome.elapsedMs = $timer.ElapsedMilliseconds
  }
  return $outcome
}

$fingerprints = @{}
foreach ($id in $Case) {
  foreach ($modeName in $Mode) {
    for ($iteration = 1; $iteration -le $Repeat; ++$iteration) {
      $result = Invoke-Case $registered[$id] $modeName $iteration
      if ($result.status -eq 'passed' -and $result.fingerprint) {
        if ($fingerprints.ContainsKey($id) -and $fingerprints[$id] -cne $result.fingerprint) {
          $result.status = 'failed'
          $result.reason = 'Fixture fingerprint changed across modes or repeats with the same seed.'
        } else {
          $fingerprints[$id] = $result.fingerprint
        }
      }
      $summary.runs.Add($result)
      Write-Host "[matrix] $id $modeName #$iteration $($result.status) $($result.reason)"
      Save-Summary
    }
  }
}

# Invoke-Case has completed role cleanup for every row. No successful terminal
# summary may outlive a changed manifest, engine or reviewed project closure.
if ($CandidateManifestPath) {
  try {
    $terminalCandidate = Get-ValidatedCandidate $CandidateManifestPath $candidateDigest $engine $project $requiredCandidatePackage
    if (($terminalCandidate | ConvertTo-Json -Compress) -cne ($summary.candidate | ConvertTo-Json -Compress)) { throw 'Candidate identity changed during execution.' }
  } catch {
    $summary.status = 'candidate-failed'
    Save-Summary
    throw
  }
}

$passed = @($summary.runs | Where-Object status -eq 'passed').Count
$failed = @($summary.runs | Where-Object status -eq 'failed').Count
$skipped = @($summary.runs | Where-Object status -eq 'skipped').Count
$passingRoles = @($summary.runs | Where-Object status -eq 'passed' | ForEach-Object { $_.roles })
$checks = ($passingRoles | ForEach-Object { $_.result.passed } | Measure-Object -Sum).Sum
$summary.status = $failed ? 'failed' : 'passed'
$summary.counts = [ordered]@{ passed = $passed; failed = $failed; skipped = $skipped; checksInPassingRuns = [int]$checks }
Save-Summary
Write-Host "[matrix] $passed passed, $failed failed, $skipped skipped"
exit [int]($failed -gt 0)

} finally {
  if ($null -ne $runtimeBuild) { $runtimeBuild.Lease.Dispose() }
}
