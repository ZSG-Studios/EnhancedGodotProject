#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string[]]$SummaryPath,
    [Parameter(Mandatory)][int[]]$Seed,
    [ValidateSet('local','listen','dedicated')][string[]]$Mode = @('local','listen','dedicated'),
    [ValidateRange(1,50)][int]$Repeat = 1,
    [string]$ManifestPath = (Join-Path $PSScriptRoot 'test-matrix.json'),
    [string[]]$AllowOptionalSkip = @(),
    [hashtable]$StressPass = @{},
    [AllowEmptyString()][AllowNull()][string]$ExpectedCandidateSha256
)

$ErrorActionPreference = 'Stop'
if (!$Mode -or @($Mode).Count -eq 0) { throw 'Mode must select at least one supported matrix mode.' }
$strictCandidate = $PSBoundParameters.ContainsKey('ExpectedCandidateSha256')
if ($strictCandidate -and $ExpectedCandidateSha256 -cnotmatch '\A[0-9a-f]{64}\z') {
    throw 'ExpectedCandidateSha256 must be exactly 64 lowercase hexadecimal characters.'
}
$lifecycleHelper = Join-Path $PSScriptRoot 'xmake/validation/lifecycle.ps1'
. $lifecycleHelper
$lifecyclePolicy = Get-EgpLifecyclePolicy
$lifecycleHelperSha256 = (Get-FileHash -LiteralPath $lifecycleHelper -Algorithm SHA256).Hash.ToLowerInvariant()
$controllerSha256 = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'run-test-matrix.ps1') -Algorithm SHA256).Hash.ToLowerInvariant()
function Read-Evidence([string]$Path) {
    Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
}
function Test-Integer($Value, [long]$Minimum, [long]$Maximum = [long]::MaxValue) {
    ($Value -is [int] -or $Value -is [long]) -and $Value -ge $Minimum -and $Value -le $Maximum
}
function Test-CandidateIdentity($Value) {
    if ($Value -isnot [Collections.IDictionary]) { return $false }
    foreach ($key in @('schema','id','sha256','platform','arch','mode')) {
        if ($Value.Keys -cnotcontains $key) { return $false }
    }
    return (Test-Integer $Value.schema 1 1) -and
        $Value.id -is [string] -and ![string]::IsNullOrWhiteSpace($Value.id) -and $Value.id -notmatch '[\r\n]' -and
        $Value.sha256 -is [string] -and $Value.sha256 -cmatch '\A[0-9a-f]{64}\z' -and
        $Value.platform -is [string] -and $Value.platform -cin @('linux','windows') -and
        $Value.arch -is [string] -and $Value.arch -ceq 'x86_64' -and
        $Value.mode -is [string] -and $Value.mode -cin @('debug','release')
}

# Freeze parsed summary objects before coverage accounting. Cohort validation
# must finish for the entire input set, never derive an expectation from row 1.
$summaryRecords = [Collections.Generic.List[object]]::new()
$candidateScope = $null
$candidateIdentity = $null
foreach ($path in $SummaryPath) {
    $file = Get-Item -LiteralPath $path
    $summary = Read-Evidence $file.FullName
    if ($summary.runs -isnot [array] -or $summary.runs.Count -eq 0) {
        throw "Summary $path must contain a nonempty runs array."
    }
    $present = $null -ne $summary.candidate
    if ($strictCandidate -and !$present) { throw "Summary $path lacks the caller-selected candidate identity." }
    $scope = if ($present) { 'candidate' } else { 'legacy' }
    if ($null -ne $candidateScope -and $candidateScope -cne $scope) { throw 'Mixed legacy/current candidate summaries are not accepted.' }
    $candidateScope = $scope
    if ($present) {
        if (!(Test-CandidateIdentity $summary.candidate)) { throw "Summary $path has malformed candidate identity." }
        $candidate = $summary.candidate
        if ($strictCandidate -and $candidate.sha256 -cne $ExpectedCandidateSha256) { throw "Summary $path differs from ExpectedCandidateSha256." }
        if ($null -eq $candidateIdentity) {
            $candidateIdentity = $candidate
        } else {
            foreach ($key in @('schema','id','sha256','platform','arch','mode')) {
                $different = if ($key -ceq 'schema') { $candidate[$key] -ne $candidateIdentity[$key] }
                    else { ![string]::Equals($candidate[$key], $candidateIdentity[$key], [StringComparison]::Ordinal) }
                if ($different) { throw "Mixed candidate identity field: $key." }
            }
        }
    }
    $summaryRecords.Add([ordered]@{ file = $file; summary = $summary })
}

$manifest = Read-Evidence $ManifestPath
if ($manifest.version -ne 1 -or !$manifest.cases) { throw 'Expected a version 1 matrix manifest.' }
$cases = @{}
foreach ($entry in $manifest.cases) {
    if ($entry.id -cnotmatch '^[a-z][a-z0-9-]*$' -or $cases.ContainsKey($entry.id) -or
        $entry.optional -isnot [bool] -or $entry.scene -cnotmatch '^res://.+\.tscn$') {
        throw "Invalid manifest case '$($entry.id)'."
    }
    if ($entry.Contains('platforms') -and (!$entry.optional -or @($entry.platforms).Count -eq 0 -or
            @($entry.platforms | Where-Object { $_ -cnotin 'linux','windows' }).Count -or
            $entry.platformContract -isnot [string] -or [string]::IsNullOrWhiteSpace($entry.platformContract))) {
        throw "Invalid platform scope for manifest case '$($entry.id)'."
    }
    $cases.Add($entry.id, $entry)
}
foreach ($id in $AllowOptionalSkip) {
    if (!$cases[$id].optional) { throw "Skip policy names a case that is not optional: $id" }
}
foreach ($id in $StressPass.Keys) {
    if (!$cases.ContainsKey($id) -or !@($StressPass[$id]).Count) { throw "Invalid stress policy for '$id'." }
    foreach ($label in $StressPass[$id]) {
        if ($label -isnot [string] -or [string]::IsNullOrWhiteSpace($label) -or $label -match '[\r\n]') {
            throw "Invalid stress assertion label for '$id'."
        }
    }
}

$errors = [Collections.Generic.List[string]]::new()
$rows = @{}
$runIds = @{}
$fingerprints = @{}
$timings = [Collections.Generic.List[object]]::new()
foreach ($record in $summaryRecords) {
    $file = $record.file
    $path = $file.FullName
    $summary = $record.summary
    $runId = $summary.runId
    if ($summary.version -ne 1 -or $runId -cnotmatch '^[a-f0-9]{32}$' -or $runIds.ContainsKey($runId) -or
        !(Test-Integer $summary.seed ([int]::MinValue) ([int]::MaxValue)) -or $summary.seed -notin $Seed) {
        $errors.Add("Invalid or duplicate summary identity in $path.")
        continue
    }
    $runIds.Add($runId, $true)
    if ($summary.lifecyclePolicy -cne $lifecyclePolicy -or $summary.lifecycleHelperSha256 -cne $lifecycleHelperSha256 -or $summary.controllerSha256 -cne $controllerSha256) {
        $errors.Add("Summary $runId lacks matching strict verbose lifecycle controller/helper evidence.")
    }
    if ($summary.status -cne 'passed' -or ($null -ne $summary.buildExit -and
            !(Test-Integer $summary.buildExit 0 0))) {
        $errors.Add("Summary $runId ended with status '$($summary.status)' or a failed build.")
    }
    foreach ($row in $summary.runs) {
        $id = $row.caseId
        $label = "$id/$($row.mode)/seed $($summary.seed)/iteration $($row.iteration)"
        if (!$id -or !$cases.ContainsKey($id) -or $id -cne $cases[$id].id -or
            $row.mode -cnotin 'local','listen','dedicated' -or
            !(Test-Integer $row.iteration 1 50) -or $row.scene -cne $cases[$id].scene -or
            $row.optional -isnot [bool] -or $row.optional -ne $cases[$id].optional) {
            $errors.Add("Invalid matrix row $label.")
            continue
        }
        $key = "$id/$($row.mode)/$($summary.seed)/$($row.iteration)"
        if ($rows.ContainsKey($key)) { $errors.Add("Duplicate evidence for $label."); continue }
        $rows.Add($key, $false)
        $before = $errors.Count
        if (!(Test-Integer $row.elapsedMs 0)) { $errors.Add("Invalid elapsed time for $label.") }
        $skip = $row.status -ceq 'skipped'
        # An authored manifest platform scope, not a caller waiver, permits skips on the runner-recorded unsupported platform.
        $platformSkip = $skip -and $cases[$id].Contains('platforms') -and $summary.platform -cin 'linux','windows' -and
            $summary.platform -cnotin $cases[$id].platforms -and ($null -eq $summary.candidate -or $summary.candidate.platform -ceq $summary.platform)
        if ($skip -and !$platformSkip -and ($id -cnotin $AllowOptionalSkip -or $row.reason -isnot [string] -or
                [string]::IsNullOrWhiteSpace($row.reason) -or $StressPass.ContainsKey($id))) {
            $errors.Add("Unexpected skip for $label.")
        } elseif ($platformSkip -and ($row.reason -isnot [string] -or [string]::IsNullOrWhiteSpace($row.reason) -or $StressPass.ContainsKey($id))) {
            $errors.Add("Unexpected skip for $label.")
        } elseif (!$skip -and $row.status -cne 'passed') {
            $errors.Add("Failed or incomplete evidence for $label. $($row.reason)")
            continue
        }
        $expected = if ($row.mode -eq 'local') { @('local') } elseif ($skip) { @('server') } else { @('server','client') }
        if ($row.mode -ne 'local' -and !$skip) {
            if (!(Test-Integer $row.launchedPort 1 65535) -or $row.portReleased -isnot [bool] -or !$row.portReleased) {
                $errors.Add("Missing UDP listener cleanup proof for $label.")
            }
        } elseif ($null -ne $row.launchedPort -or $null -ne $row.portReleased) {
            $errors.Add("Unexpected listener for $label.")
        }
        if (@($row.roles).Count -ne @($expected).Count) { $errors.Add("Wrong role count for $label.") }
        $seen = @{}
        $proof = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        foreach ($role in $row.roles) {
            $name = $role.role
            $result = $role.result
            if ($name -cnotin $expected -or $seen.ContainsKey($name)) {
                $errors.Add("Unexpected or duplicate role for $label.")
                continue
            }
            $seen.Add($name, $true)
            if (!(Test-Integer $role.exitCode 0 0) -or $role.terminated -isnot [bool] -or $role.terminated -or
                $result.version -ne 1 -or $result.caseId -cne $id -or $result.mode -cne $row.mode -or
                $result.role -cne $name -or $result.runId -cne "$runId-$id-$($row.mode)-$($row.iteration)" -or
                !(Test-Integer $result.seed $summary.seed $summary.seed) -or $result.status -cne $row.status -or
                !(Test-Integer $result.elapsedMs 0) -or !(Test-Integer $result.failed 0 0) -or
                !(Test-Integer $result.passed 0) -or (!$skip -and $result.passed -lt 1) -or
                ($skip -and $result.message -cne $row.reason)) {
                $errors.Add("Invalid $name role evidence for $label.")
            }
            $roleDirectory = Join-Path $file.DirectoryName "$id/$($row.mode)/$($row.iteration)"
            $roleLogPaths = @(
                (Join-Path $roleDirectory "$name.engine.log"),
                (Join-Path $roleDirectory "$name.stdout.log"),
                (Join-Path $roleDirectory "$name.stderr.log"))
            $actualLifecycle = Get-EgpLifecycleEvidence -LogPath $roleLogPaths -RequireVerbose
            $physical = Get-EgpPhysicalEvidence -LogPath $roleLogPaths -Matrix -ResultPath (Join-Path $roleDirectory "$name.stdout.log")
            if (!$physical.passed) {
                $errors.Add("Failed physical matrix evidence for $name/$label. $($physical.failures -join ' ')")
            }
            if (!(Test-EgpPhysicalResultMatch -Physical $physical.result -Recorded $result)) {
                $errors.Add("Physical final result differs from recorded summary for $name/$label.")
            }
            if ($role.arguments -cnotcontains '--verbose' -or !$actualLifecycle.passed) {
                $errors.Add("Missing actual verbosity or failed physical lifecycle logs for $name/$label. $($actualLifecycle.failures -join ' ')")
            }
            if (!$role.lifecycle -or $role.lifecycle.version -ne 1 -or $role.lifecycle.policy -cne $lifecyclePolicy -or
                    $role.lifecycle.passed -isnot [bool] -or !$role.lifecycle.passed -or
                    $role.lifecycle.verboseProof -isnot [bool] -or !$role.lifecycle.verboseProof -or
                    @($role.lifecycle.logFiles).Count -ne 3 -or @($role.lifecycle.diagnostics).Count -ne 0 -or @($role.lifecycle.failures).Count -ne 0) {
                $errors.Add("Missing or failed recorded lifecycle evidence for $name/$label.")
            } else {
                foreach ($actualFile in $actualLifecycle.logFiles) {
                    $recorded = @($role.lifecycle.logFiles | Where-Object name -CEQ $actualFile.name)
                    if ($recorded.Count -ne 1 -or $recorded[0].sha256 -cne $actualFile.sha256 -or $recorded[0].bytes -ne $actualFile.bytes) {
                        $errors.Add("Lifecycle log identity mismatch for $($actualFile.name)/$label.")
                    }
                }
            }
            if ($result.fingerprint -cne $row.fingerprint) {
                $errors.Add("Role fingerprint mismatch for $label.")
            }
            if ($StressPass.ContainsKey($id) -and !$skip) {
                $log = Join-Path $file.DirectoryName "$id/$($row.mode)/$($row.iteration)/$name.stdout.log"
                if (Test-Path -LiteralPath $log -PathType Leaf) {
                    foreach ($line in Get-Content -LiteralPath $log) {
                        if ($line.StartsWith('[PASS] ', [StringComparison]::Ordinal)) {
                            [void]$proof.Add($line.Substring(7))
                        }
                    }
                }
            }
        }
        if ($null -ne $row.fingerprint) {
            $fingerprintKey = "$id/$($summary.seed)"
            if ($row.fingerprint -cnotmatch '^[0-9A-F]{64}$' -or
                ($fingerprints.ContainsKey($fingerprintKey) -and $row.fingerprint -cne $fingerprints[$fingerprintKey])) {
                $errors.Add("Invalid or inconsistent fingerprint for $label.")
            } else { $fingerprints[$fingerprintKey] = $row.fingerprint }
        }
        foreach ($assertion in $StressPass[$id]) {
            if (!$proof.Contains($assertion)) { $errors.Add("Missing stress assertion '$assertion' for $label.") }
        }
        if ($errors.Count -eq $before) {
            $rows[$key] = $true
            if (!$skip) { $timings.Add([pscustomobject]@{ caseId = $id; mode = $row.mode; elapsedMs = $row.elapsedMs }) }
            if ($platformSkip) { Write-Host "Allowed platform skip for $label on $($summary.platform). $($cases[$id].platformContract)" }
            elseif ($skip) { Write-Host "Allowed skip for $label. $($row.reason)" }
        }
    }
}
foreach ($id in ($cases.Keys | Sort-Object)) {
    foreach ($modeName in $Mode | Sort-Object -Unique) {
        foreach ($seedValue in $Seed | Sort-Object -Unique) {
            foreach ($iteration in 1..$Repeat) {
                $key = "$id/$modeName/$seedValue/$iteration"
                if (!$rows[$key]) { $errors.Add("No accepted coverage for $key.") }
            }
        }
    }
}

$timings | Group-Object caseId,mode | Sort-Object Name | ForEach-Object {
    $values = @($_.Group.elapsedMs | Sort-Object)
    [pscustomobject]@{
        caseId = $_.Group[0].caseId
        mode = $_.Group[0].mode
        samples = $values.Count
        minMs = $values[0]
        p50Ms = $values[[int][Math]::Ceiling(0.50 * $values.Count) - 1]
        p95Ms = $values[[int][Math]::Ceiling(0.95 * $values.Count) - 1]
        maxMs = $values[-1]
    }
} | Format-Table -AutoSize

if ($errors.Count) {
    foreach ($issue in $errors) { [Console]::Error.WriteLine($issue) }
    exit 1
}
Write-Host "QC passed for $($rows.Count) case/mode/seed/iteration rows."
if ($strictCandidate) {
    Write-Host "Candidate scope: caller-selected digest matched all $($summaryRecords.Count) summaries."
} elseif ($candidateScope -ceq 'candidate') {
    Write-Host 'Candidate scope: consistency only; no caller-selected digest was supplied.'
} else {
    Write-Host 'Candidate scope: legacy/unbound evidence; no current candidate acceptance claimed.'
}
