# Pure post-exit evidence classifier; never launches or changes a process.
function Get-EgpLifecyclePolicy { return 'verbose-stringname-v1' }

function Get-EgpLifecycleEvidence {
    param([Parameter(Mandatory)][string[]]$LogPath, [switch]$RequireVerbose)
    $files = [Collections.Generic.List[object]]::new()
    $issues = [Collections.Generic.List[string]]::new()
    $diagnostics = [Collections.Generic.List[object]]::new()
    $verboseProof = $false
    foreach ($path in $LogPath) {
        $row = [ordered]@{ name = [IO.Path]::GetFileName($path); path = [IO.Path]::GetFullPath($path); sha256 = $null; bytes = $null; verboseStarts = 0; verboseFinishes = 0; readError = $null }
        try {
            $bytes = [IO.File]::ReadAllBytes($row.path)
            $row.bytes = $bytes.LongLength
            $row.sha256 = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
            $text = [Text.UTF8Encoding]::new($false, $true).GetString($bytes)
            $startLine = 0; $finishLine = 0; $lineNumber = 0
            foreach ($raw in ($text -split '\r?\n')) {
                ++$lineNumber
                # Match uncoloured text but retain the exact raw diagnostic below.
                $line = [regex]::Replace($raw, '\x1B\[[0-?]*[ -/]*[@-~]', '').TrimStart([char]0xFEFF)
                if ($line.Contains('Unloading: Disposing tracked instances...')) { ++$row.verboseStarts; if (!$startLine) { $startLine = $lineNumber } }
                if ($line.Contains('Unloading: Finished disposing tracked instances.')) { ++$row.verboseFinishes; $finishLine = $lineNumber }
                if ($line -match '^\s*Orphan StringName:') {
                    $diagnostics.Add([ordered]@{ file = $row.name; line = $lineNumber; kind = 'orphan-string-name'; raw = $raw })
                }
                $unclaimed = [regex]::Match($line, '^\s*StringName:\s*([0-9]+)\s+unclaimed string names at exit\.', [Text.RegularExpressions.RegexOptions]::IgnoreCase)
                if ($unclaimed.Success -and [long]$unclaimed.Groups[1].Value -gt 0) {
                    $diagnostics.Add([ordered]@{ file = $row.name; line = $lineNumber; kind = 'unclaimed-string-names'; count = [long]$unclaimed.Groups[1].Value; raw = $raw })
                }
            }
            if ($row.verboseStarts -gt 0 -and $row.verboseStarts -eq $row.verboseFinishes -and $finishLine -gt $startLine) { $verboseProof = $true }
        } catch {
            $row.readError = $_.Exception.GetBaseException().Message
            $issues.Add('Missing/unreadable lifecycle log: ' + $row.name)
        }
        $files.Add($row)
    }
    if ($RequireVerbose -and !$verboseProof) { $issues.Add('No complete runtime verbose cleanup banners in role logs.') }
    if ($diagnostics.Count) { $issues.Add('Role logged orphan/unclaimed StringNames.') }
    return [ordered]@{ version = 1; policy = (Get-EgpLifecyclePolicy); passed = ($issues.Count -eq 0); verboseProof = $verboseProof; logFiles = $files.ToArray(); diagnostics = $diagnostics.ToArray(); failures = $issues.ToArray() }
}

# Physical diagnostics are line-prefix records, not arbitrary words in fixture
# descriptions. "[PASS] expected ERROR: ..." and quoted negative samples remain
# ordinary text; an actual native ERROR:/SCRIPT ERROR:/FAIL record is never waived.
function ConvertFrom-EgpPhysicalLine([string]$Line) {
    $plain = [regex]::Replace($Line, '\x1B\[[0-?]*[ -/]*[@-~]', '')
    $plain = [regex]::Replace($plain, '\x1B\][^\x07\x1B]*(?:\x07|\x1B\\)', '')
    return [regex]::Replace($plain, '^[\s\uFEFF]+', '')
}

function Test-EgpPhysicalInteger($Value, [long]$Minimum, [long]$Maximum = [long]::MaxValue) {
    return ($Value -is [int] -or $Value -is [long]) -and $Value -ge $Minimum -and $Value -le $Maximum
}

function Test-EgpPhysicalResultMatch($Physical, $Recorded) {
    if ($Physical -isnot [Collections.IDictionary] -or $Recorded -isnot [Collections.IDictionary]) { return $false }
    $numeric = @('version','seed','passed','failed','elapsedMs')
    $text = @('caseId','mode','role','runId','status','fingerprint','message')
    if ($Physical.Count -ne 12 -or $Recorded.Count -ne 12) { return $false }
    foreach ($key in @($numeric + $text)) {
        if ($Physical.Keys -cnotcontains $key -or $Recorded.Keys -cnotcontains $key) { return $false }
        if ($key -cin $numeric) {
            if (!(Test-EgpPhysicalInteger $Physical[$key] ([long]::MinValue)) -or
                !(Test-EgpPhysicalInteger $Recorded[$key] ([long]::MinValue)) -or $Physical[$key] -ne $Recorded[$key]) { return $false }
        } else {
            if ($null -eq $Physical[$key] -or $null -eq $Recorded[$key]) {
                if ($null -ne $Physical[$key] -or $null -ne $Recorded[$key]) { return $false }
            } elseif ($Physical[$key] -isnot [string] -or $Recorded[$key] -isnot [string] -or
                      ![string]::Equals($Physical[$key], $Recorded[$key], [StringComparison]::Ordinal)) { return $false }
        }
    }
    return $true
}

function Get-EgpPhysicalEvidence {
    param([Parameter(Mandatory)][string[]]$LogPath, [switch]$Matrix, [string]$ResultPath)
    $files = [Collections.Generic.List[object]]::new()
    $issues = [Collections.Generic.List[string]]::new()
    $diagnostics = [Collections.Generic.List[object]]::new()
    $lines = [Collections.Generic.List[string]]::new()
    $stdout = [Collections.Generic.List[string]]::new()
    if ($Matrix -and !$ResultPath) {
        $candidates = @($LogPath | Where-Object { [IO.Path]::GetFileName($_).EndsWith('stdout.log', [StringComparison]::OrdinalIgnoreCase) })
        if ($candidates.Count -eq 1) { $ResultPath = $candidates[0] }
        else { $issues.Add('Matrix requires exactly one designated physical stdout log.') }
    }
    $resultFullPath = if ($ResultPath) { [IO.Path]::GetFullPath($ResultPath) } else { $null }
    $resultStreams = 0
    foreach ($path in $LogPath) {
        $row = [ordered]@{ name = [IO.Path]::GetFileName($path); path = [IO.Path]::GetFullPath($path); sha256 = $null; bytes = $null; readError = $null }
        try {
            $rawBytes = [IO.File]::ReadAllBytes($row.path)
            $row.bytes = $rawBytes.LongLength
            $row.sha256 = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($rawBytes)).ToLowerInvariant()
            $rawText = [Text.UTF8Encoding]::new($false, $true).GetString($rawBytes)
            $isResult = $Matrix -and $row.path -ceq $resultFullPath
            if ($isResult) { ++$resultStreams }
            $number = 0
            foreach ($raw in ($rawText -split '\r?\n')) {
                ++$number
                $line = ConvertFrom-EgpPhysicalLine $raw
                $lines.Add($line)
                if ($isResult) { $stdout.Add($line) }
                if ($line -match '^(?:(?:SCRIPT\s+)?ERROR(?:\s|:|$)|\[(?:ERROR|FAIL)\](?:\s|:|$)|FAIL(?:\s|:|$))') {
                    $diagnostics.Add([ordered]@{ file = $row.name; line = $number; raw = $raw; kind = 'runtime-error-or-failure' })
                }
            }
        } catch {
            $row.readError = $_.Exception.GetBaseException().Message
            $issues.Add('Missing/unreadable physical log: ' + $row.name)
        }
        $files.Add($row)
    }
    if ($diagnostics.Count) { $issues.Add('Physical role logs contain native error/failure diagnostics.') }
    $result = $null; $passes = 0; $fails = 0
    if ($Matrix) {
        if ($resultStreams -ne 1) { $issues.Add('Designated physical result stdout is missing or duplicated.') }
        $markers = [Collections.Generic.List[object]]::new()
        $assertions = [Collections.Generic.List[object]]::new()
        for ($i = 0; $i -lt $stdout.Count; ++$i) {
            $line = $stdout[$i]
            if ($line -match '^EGP_TEST_RESULT(?:\s|$)') {
                try {
                    $marker = $line.Substring('EGP_TEST_RESULT'.Length).TrimStart() | ConvertFrom-Json -AsHashtable -ErrorAction Stop
                    $markers.Add([ordered]@{ index = $i; value = $marker })
                } catch { $issues.Add('Invalid physical EGP_TEST_RESULT JSON.') }
            }
            $assertion = [regex]::Match($line, '^\[(PASS|FAIL)\] ([a-z][a-z0-9-]*)/(local|server|client):\s+(.+)$')
            if ($assertion.Success) {
                $assertions.Add([ordered]@{ index = $i; status = $assertion.Groups[1].Value; caseId = $assertion.Groups[2].Value; role = $assertion.Groups[3].Value })
            }
        }
        if ($markers.Count -ne 1) { $issues.Add('Expected exactly one physical EGP_TEST_RESULT marker in stdout.') }
        else {
            $result = $markers[0].value
            if ($result -isnot [Collections.IDictionary] -or !(Test-EgpPhysicalResultMatch $result $result) -or
                !(Test-EgpPhysicalInteger $result.version 1 1) -or
                $result.caseId -cnotmatch '^[a-z][a-z0-9-]*$' -or $result.mode -cnotin 'local','listen','dedicated' -or
                $result.role -cnotin 'local','server','client' -or $result.runId -isnot [string] -or [string]::IsNullOrWhiteSpace($result.runId) -or
                !(Test-EgpPhysicalInteger $result.seed ([int]::MinValue) ([int]::MaxValue)) -or
                !(Test-EgpPhysicalInteger $result.passed 0) -or !(Test-EgpPhysicalInteger $result.failed 0) -or
                !(Test-EgpPhysicalInteger $result.elapsedMs 0) -or $result.status -cnotin 'passed','failed','skipped' -or
                ($null -ne $result.fingerprint -and $result.fingerprint -cnotmatch '^[0-9A-F]{64}$')) {
                $issues.Add('Invalid physical final-result schema/counters/identity.')
            } else {
                foreach ($assertion in $assertions) {
                    if ($assertion.caseId -cne $result.caseId -or $assertion.role -cne $result.role) { $issues.Add('Physical assertion identity differs from final result.') }
                    if ($assertion.index -ge $markers[0].index) { $issues.Add('Physical assertion appears after final result.') }
                    if ($assertion.status -ceq 'PASS') { ++$passes } else { ++$fails }
                }
                if ($passes -ne $result.passed -or $fails -ne $result.failed) { $issues.Add('Physical assertion counts differ from final result.') }
                if ($result.status -ceq 'failed' -or $result.failed -ne 0 -or ($result.status -ceq 'passed' -and $passes -lt 1)) { $issues.Add('Physical result failed or passed without assertions.') }
                if ($result.status -ceq 'skipped' -and ($result.message -isnot [string] -or [string]::IsNullOrWhiteSpace($result.message))) { $issues.Add('Physical skip lacks authored reason.') }
            }
        }
    }
    return [ordered]@{ version = 1; policy = 'physical-role-v1'; passed = ($issues.Count -eq 0); logFiles = $files.ToArray(); diagnostics = $diagnostics.ToArray(); failures = $issues.ToArray(); lines = $lines.ToArray(); result = $result; assertionPassed = $passes; assertionFailed = $fails }
}
