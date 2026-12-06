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
