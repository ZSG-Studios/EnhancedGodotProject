# Fixed broker10 composition. No resource limits, client permit or signing key.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{64}$')][string]$RequestSha256,
    [switch]$Detach
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Broker = 'C:/DevBuild/pipeline/releases/egp-audit-20261208-custody13-770097bd07fa/server_run.py'
$BrokerSha = '770097bd07fad99e45d2fb986bd7dfdf51f324b8acbd39a2269dc5ef1c3e290d'
# Exact PRIMARY-qualified Windows terminal-v1 implementation pin.
$DwpWindowsTerminalBroker = 'C:/DevBuild/pipeline/terminal-controls-primary01/broker-source12-7c1550f9f0d1/server_run.py'
$DwpWindowsTerminalBrokerSha = '7c1550f9f0d1121d9dc41dc371650e2683f4529fc11e355e17ff09fd5f45dec7'
$DwpWindowsTerminalQualified = $true
$Python = 'C:/EGPTools/python/python.exe'
$PythonSha = '727b92dc55e1ac0f17a48cbd20557427fdb8d9f50731de0355c4fd4c08d2f473'
function Write-Json($Path, $Value) {
    $tmp = $Path + '.tmp'
    [IO.File]::WriteAllText($tmp, ($Value | ConvertTo-Json -Depth 30), [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}
function Assert-Hash($Path, $Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Expected) {
        throw "Pinned input hash mismatch: $Path"
    }
}
# Validate the raw request binding before detached or direct dispatch.
function Assert-DirectRequestBinding($Value) {
    if ($Value.owner -isnot [string] -or $Value.owner -cnotmatch '^(EGP|DWP)-') {
        throw 'Explicit EGP- or DWP- owner required'
    }
    $project = 'egp'
    if ($Value.owner -clike 'DWP-*') { $project = 'dwp' }
    if ($null -ne $Value.project -and ($Value.project -isnot [string] -or $Value.project -ine $project)) {
        throw 'Request project does not match owner'
    }
    if ($project -ceq 'dwp' -and $Value.platform -ceq 'windows') {
        $paths = @()
        foreach ($name in @('source','output')) {
            $path = $Value.$name
            if ($path -isnot [string] -or $path -notmatch '^[cC]:[/\\]') {
                throw ('DWP Windows absolute C: path required: '+$name)
            }
            $parts = @($path.Replace('\','/').Split([char[]]@('/'), [StringSplitOptions]::RemoveEmptyEntries))
            # Reject traversal and Windows aliases rather than canonicalizing custody.
            if ($parts.Count -lt 4 -or $parts[0] -ine 'C:' -or $parts[1] -ine 'DevBuild' -or $parts[2] -ine 'dwp') {
                throw ('DWP Windows path outside C:/DevBuild/dwp: '+$name)
            }
            foreach ($part in $parts[1..($parts.Count-1)]) {
                if ($part -in @('.','..') -or $part -match '[ .]$|[<>:"|?*\x00-\x1f]') {
                    throw ('DWP Windows ambiguous path component: '+$name)
                }
            }
            $paths += $parts -join '/'
        }
        if ($paths[0].Equals($paths[1], [StringComparison]::OrdinalIgnoreCase) -or
            $paths[0].StartsWith($paths[1]+'/', [StringComparison]::OrdinalIgnoreCase) -or
            $paths[1].StartsWith($paths[0]+'/', [StringComparison]::OrdinalIgnoreCase)) {
            throw 'DWP Windows source/output overlap'
        }
    }
}
if ($env:COMPUTERNAME -cne 'DEV-SERVER-WIN') { throw 'dev-server Windows only; no fallback' }
if ($Root -cnotmatch '^C:/DevBuild/pipeline/submissions/secondary-dispatch-[0-9a-f]{32}$') { throw 'New owned namespace required' }
$Request = $Root + '/request.json'
Assert-Hash $Request $RequestSha256
$PinnedRequest = Get-Content -Raw -LiteralPath $Request | ConvertFrom-Json
Assert-DirectRequestBinding $PinnedRequest
if ($PinnedRequest.platform -ceq 'linux') {
    # Root-owned Fedora trust config binds this same shared broker10 authority.
    $Broker = 'C:/DevBuild/pipeline/releases/egp-audit-20261208-custody13-770097bd07fa/server_run.py'
}
# DWP Windows has its own terminal authority; Linux keeps the qualified broker11.
if ($PinnedRequest.owner -clike 'DWP-*' -and $PinnedRequest.platform -cin @('windows','linux')) {
    if ($PinnedRequest.platform -ceq 'windows') {
        if (-not $DwpWindowsTerminalBroker -or -not $DwpWindowsTerminalBrokerSha) {
            throw 'DWP Windows terminal broker/verifier successor not installed; no fallback'
        }
        $Broker = $DwpWindowsTerminalBroker
        $BrokerSha = $DwpWindowsTerminalBrokerSha
    } else {
        $Broker = 'C:/DevBuild/pipeline/runs/broker-controls-source11-f07329666d0f/server_run.py'
        $BrokerSha = 'd046d87e74d911ccedd7398fab332f48c4b414f45d3671c97bec5be9c1a139d2'
    }
}
# Keep the qualification gate before both detached and direct dispatch.
if ($PinnedRequest.owner -clike 'DWP-*' -and $PinnedRequest.platform -ceq 'windows' -and -not $DwpWindowsTerminalQualified) {
    throw 'DWP Windows terminal broker/verifier successor not qualified; production held; no fallback'
}
if ($Detach) {
    Assert-Hash $Broker $BrokerSha
    Assert-Hash $Python $PythonSha
    Assert-Hash $Request $RequestSha256
    if (Test-Path -LiteralPath ($Root+'/submission.json')) { throw 'Already submitted; collect without resubmission' }
    # WMI creates the owned controller outside the OpenSSH session Job. A direct
    # Start-Process child is terminated when that SSH session closes on this host.
    $command = "& '$Root/windows-launch.ps1' -Root '$Root' -RequestSha256 '$RequestSha256' 1> '$Root/controller.stdout.log' 2> '$Root/controller.stderr.log'; exit `$LASTEXITCODE"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=('powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand '+$encoded)}
    if ($created.ReturnValue -ne 0) { throw ('Controller creation failed: '+$created.ReturnValue) }
    $p = Get-Process -Id $created.ProcessId
    $submission = [ordered]@{schema=1;pid=$p.Id;creation_filetime=$p.StartTime.ToUniversalTime().ToFileTimeUtc();request_sha256=$RequestSha256;root=$Root}
    Write-Json ($Root+'/submission.json') $submission
    $submission | ConvertTo-Json -Compress
    exit 0
}
$rc = 2
$started = $false
$result = [ordered]@{schema=1;state='CONTROLLER_FAILED';request_sha256=$RequestSha256;broker_sha256=$BrokerSha;exit=2;rejected_before_run=$false}
try {
    Assert-Hash $Broker $BrokerSha
    Assert-Hash $Python $PythonSha
    Assert-Hash $Request $RequestSha256
    $started = $true
    # All native arguments are fixed paths without spaces; product argv stays in raw JSON.
    # Direct redirection by Start-Process avoids PowerShell5 treating native
    # stderr as a terminating NativeCommandError before the remote exit is read.
    $brokerProcess = Start-Process -FilePath $Python -ArgumentList @('-I','-B',$Broker,'run','--request',$Request) -RedirectStandardOutput ($Root+'/broker.stdout.log') -RedirectStandardError ($Root+'/broker.stderr.log') -Wait -PassThru
    $rc = $brokerProcess.ExitCode
    if ($null -eq $rc) { throw 'Broker exit unavailable; preserve custody' }
    $rows = @(Get-Content -LiteralPath ($Root+'/broker.stdout.log') | ForEach-Object { try { $_ | ConvertFrom-Json } catch {} })
    $ack = @($rows | Where-Object { $_.state -eq 'WORKING' -and $_.run_id -cmatch '^[a-f0-9]{32}$' })
    if ($ack.Count -eq 1) {
        $run = 'C:/DevBuild/pipeline/runs/' + $ack[0].run_id
        Assert-Hash ($run+'/request.json') $RequestSha256
        $CollectFiles = @('state.json','permit.json','stdout.log','stderr.log','job-cleanup.json','linux-terminal.json')
        if ($PinnedRequest.owner -clike 'DWP-*' -and $PinnedRequest.platform -ceq 'windows') {
            # terminal-v1 binds request.json (copied below as broker-request.json)
            # and these five fixed artifacts; retain the separate signed envelope.
            $CollectFiles = @('state.json','permit.json','stdout.log','stderr.log','job-cleanup.json','terminal.json')
            foreach ($name in $CollectFiles) {
                if (-not (Test-Path -LiteralPath ($run+'/'+$name) -PathType Leaf)) { throw ('DWP Windows terminal artifact missing: '+$name) }
            }
        }
        foreach ($name in $CollectFiles) {
            if (Test-Path -LiteralPath ($run+'/'+$name)) { Copy-Item -LiteralPath ($run+'/'+$name) -Destination ($Root+'/'+$name) }
        }
        Copy-Item -LiteralPath ($run+'/request.json') -Destination ($Root+'/broker-request.json')
        $state = Get-Content -Raw -LiteralPath ($Root+'/state.json') | ConvertFrom-Json
        if ($state.request_sha256 -cne $RequestSha256 -or $state.broker_sha256 -cne $BrokerSha -or $state.exit -ne $rc -or $state.state -notin @('DONE','FAILED')) { throw 'Broker custody or identity not terminal' }
        $result.run_id = $ack[0].run_id
        $result.controller = $state.controller
    } elseif ($ack.Count -eq 0 -and $rc -ne 0) {
        $result.rejected_before_run = $true
    } else { throw 'Broker acknowledgement missing or ambiguous' }
    $result.state = 'TERMINAL'
    $result.exit = $rc
} catch {
    $result.error = $_.Exception.Message
    $result.rejected_before_run = -not $started
} finally {
    Write-Json ($Root+'/result.json') $result
}
exit $result.exit
