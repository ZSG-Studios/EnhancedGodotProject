[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [string]$EditorPath,
    [string]$Xmake,
    [switch]$NoRestore,
    # Windows blocks the editor import unless a runner that was scheduled for it says so (managed/README.md).
    [switch]$ScheduledImport
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$inputPath = (Resolve-Path -LiteralPath $ProjectPath).Path
if (Test-Path -LiteralPath $inputPath -PathType Container) {
    $choices = @(Get-ChildItem -LiteralPath $inputPath -File -Filter '*.csproj')
    if ($choices.Count -ne 1) { throw 'Select one managed consumer .csproj explicitly.' }
    $inputPath = $choices[0].FullName
}
if ([IO.Path]::GetExtension($inputPath) -ne '.csproj') { throw 'Expected a managed consumer project.' }
$platform = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { 'windows' } else { 'linux' }
# Visual Studio is only found under the name x64; the folders of a build carry the same name.
$arch = if ($platform -eq "windows") { "x64" } else { "x86_64" }
$managed = Join-Path $root ".egp-data/build/xmake/$platform/$arch/debug/managed"
$EditorPath = & (Join-Path $PSScriptRoot 'resolve-runtime-editor.ps1') -EditorPath $EditorPath -Workspace $root
# The build copies the editor program by itself and imports with it, so a Windows console starter is no use to it:
# it looks for the program beside itself. The caller keeps the starter, because PowerShell's redirection does not
# wait for the program (a window program).
$program = $EditorPath
if ($platform -eq 'windows' -and $EditorPath -match '[._ ]console\.exe$') {
    $program = $EditorPath -replace '[._ ]console\.exe$', '.exe'
    if (!(Test-Path -LiteralPath $program -PathType Leaf)) {
        throw "$EditorPath is a console starter and there is no editor beside it: $program"
    }
}
if (!$Xmake) { $Xmake = $env:EGP_XMAKE_EXECUTABLE }
if (!$Xmake) {
    $command = Get-Command xmake -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { $Xmake = $command.Source }
}
if (!$Xmake) {
    $toolReceipt = Join-Path $root '.egp-data/cache/xmake/tool/receipt.json'
    if (Test-Path -LiteralPath $toolReceipt -PathType Leaf) {
        $Xmake = (Get-Content -LiteralPath $toolReceipt -Raw | ConvertFrom-Json).executable
    }
}
if (!$Xmake -or !(Test-Path -LiteralPath $Xmake -PathType Leaf)) {
    throw 'Pass -Xmake or set EGP_XMAKE_EXECUTABLE to the isolated host-compatible xmake executable.'
}
$run = Join-Path $root ('.egp-data/logs/xmake/runtime/' + [guid]::NewGuid().ToString('N'))
$cache = Join-Path $root '.egp-data/cache/xmake'
New-Item -ItemType Directory -Path $run,$cache -Force | Out-Null
# One helper writer holds the lease until its caller has finished runtime checks.
$lease = [IO.File]::Open((Join-Path $cache 'runtime-consumer.lock'), [IO.FileMode]::OpenOrCreate,
    [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
$oldConfig = $env:XMAKE_CONFIGDIR
$oldGlobal = $env:XMAKE_GLOBALDIR
$oldRoot = $env:XMAKE_ROOT
$oldLeasePid = $env:EGP_MANAGED_LEASE_PID
$oldLeaseToken = $env:EGP_MANAGED_LEASE_TOKEN
$markerPath = Join-Path $cache 'runtime-consumer.lease.json'
$leaseToken = [guid]::NewGuid().ToString('N')
try {
    if (Test-Path -LiteralPath $markerPath) { throw 'Existing managed lease marker requires owner resolution; no takeover.' }
    $temporaryMarker = $markerPath + '.' + $PID + '.' + $leaseToken + '.tmp'
    $marker = [ordered]@{ schema=1; version=1; parent_pid=$PID; token=$leaseToken; lock_path=(Join-Path $cache 'runtime-consumer.lock') }
    [IO.File]::WriteAllText($temporaryMarker, ($marker | ConvertTo-Json -Compress))
    [IO.File]::Move($temporaryMarker,$markerPath)
    $lease = [pscustomobject]@{ Handle=$lease; Marker=$markerPath; Token=$leaseToken; ParentPid=$PID; LockPath=$marker.lock_path }
    $lease | Add-Member -MemberType ScriptMethod -Name Dispose -Value {
        try {
            if (Test-Path -LiteralPath $this.Marker) {
                $current = Get-Content -LiteralPath $this.Marker -Raw | ConvertFrom-Json
                if ($current.token -ceq $this.Token -and $current.parent_pid -eq $this.ParentPid -and $current.lock_path -ceq $this.LockPath) {
                    Remove-Item -LiteralPath $this.Marker
                }
            }
        } finally { $this.Handle.Dispose() }
    }
    $env:EGP_MANAGED_LEASE_PID = [string]$PID
    $env:EGP_MANAGED_LEASE_TOKEN = $leaseToken
    $env:XMAKE_CONFIGDIR = Join-Path $cache ('runtime-' + (Split-Path -Leaf $run))
    $env:XMAKE_GLOBALDIR = Join-Path $cache 'runtime-global'
    $env:XMAKE_ROOT = 'y'
    # Only per-profile receipts participate; the managed-root alias is never read.
    $previousReceipts = @{}
    foreach ($profiles in @((Join-Path $managed 'consumers'), (Join-Path $managed 'consumer'))) {
        if (Test-Path -LiteralPath $profiles -PathType Container) {
            foreach ($item in Get-ChildItem -LiteralPath $profiles -Recurse -File -Filter 'consumer-receipt.json') {
                $previousReceipts[$item.FullName] = $item.LastWriteTimeUtc
            }
        }
    }
    $started = [DateTime]::UtcNow
    $configure = @('f','-P',$root,'-p',$platform,'-a',$arch,'-m','debug','-y',
        "--egp_project=$inputPath", "--egp_editor=$program", '--egp_rebuild=y',
        ('--egp_no_restore=' + $(if ($NoRestore) { 'y' } else { 'n' })),
        ('--egp_managed_import_scheduled_runner=' + $(if ($ScheduledImport) { 'y' } else { 'n' })))
    # Where the hash-locked package cache is named, restore from it only, as the build does: never a download.
    if ($env:EGP_MANAGED_PACKAGE_SOURCE) {
        $configure += @('--egp_managed_offline=y', "--egp_managed_package_source=$env:EGP_MANAGED_PACKAGE_SOURCE")
    }
    [ordered]@{ configure=@($Xmake)+$configure; build=@($Xmake,'build','-P',$root,'-j1','egp-project-import'); input=$inputPath; editor=$program } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run 'commands.json') -Encoding utf8
    New-Item -ItemType File -Path (Join-Path $run 'configure.log'),(Join-Path $run 'build.log') -Force | Out-Null
    & $Xmake @configure 2>&1 | Tee-Object -FilePath (Join-Path $run 'configure.log') | Out-Host
    $code = $LASTEXITCODE
    $code | Set-Content -LiteralPath (Join-Path $run 'configure.exit')
    if ($code -ne 0) {
        $failure = [Exception]::new("xmake consumer configure failed ($code); see $run")
        $failure.Data['ExitCode'] = $code
        throw $failure
    }
    & $Xmake build -P $root -j1 egp-project-import 2>&1 | Tee-Object -FilePath (Join-Path $run 'build.log') | Tee-Object -Variable buildOutput | Out-Host
    $code = $LASTEXITCODE
    $code | Set-Content -LiteralPath (Join-Path $run 'build.exit')
    if ($code -ne 0) {
        $failure = [Exception]::new("xmake consumer build/import failed ($code); see $run")
        $failure.Data['ExitCode'] = $code
        throw $failure
    }
    $receiptCandidates = @($buildOutput | ForEach-Object {
        $line = ([string]$_) -replace '\x1b\[[0-9;]*m',''
        if ($line -match '^Imported consumer receipt:\s*(.+?)\s*$') { $Matches[1] }
    } | Select-Object -Unique)
    if ($receiptCandidates.Count -ne 1) { throw 'xmake must print exactly one imported per-profile consumer receipt.' }
    $receiptPath = [IO.Path]::GetFullPath($receiptCandidates[0])
    $comparison = if ($platform -eq 'windows') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
    if (!$receiptPath.StartsWith($managed + [IO.Path]::DirectorySeparatorChar,$comparison) -or
        [string]::Equals($receiptPath,(Join-Path $managed 'consumer-receipt.json'),$comparison) -or
        [IO.Path]::GetFileName($receiptPath) -ne 'consumer-receipt.json') {
        throw 'Rejecting an alias or escaping consumer receipt path.'
    }
    if (!(Test-Path -LiteralPath $receiptPath -PathType Leaf)) { throw 'xmake produced no per-profile consumer receipt.' }
    $previous = if ($previousReceipts.ContainsKey($receiptPath)) { $previousReceipts[$receiptPath] } else { [DateTime]::MinValue }
    $written = (Get-Item -LiteralPath $receiptPath).LastWriteTimeUtc
    if ($written -le $previous -or $written -lt $started.AddSeconds(-1)) { throw 'Rejecting a stale xmake consumer receipt.' }
    $receipt = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
    $comparison = if ($platform -eq 'windows') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
    $runtime = (Resolve-Path -LiteralPath $receipt.runtime_project).Path
    $projectFile = (Resolve-Path -LiteralPath $receipt.project_file).Path
    if (![string]::Equals([IO.Path]::GetFullPath($receipt.project),$inputPath,$comparison) -or
        !$runtime.StartsWith($managed + [IO.Path]::DirectorySeparatorChar,$comparison) -or
        ![string]::Equals((Split-Path -Parent $projectFile),$runtime,$comparison) -or
        [string]::Equals((Split-Path -Parent $inputPath),$runtime,$comparison) -or
        $receipt.imported_state -ne 'prepared' -or !$receipt.assemblies.Count -or
        $receipt.import_editor_sha256 -ine (Get-FileHash -LiteralPath $program -Algorithm SHA256).Hash) {
        throw 'Consumer receipt does not prove this input and matching editor were built/imported into an isolated runtime project.'
    }
    foreach ($assembly in $receipt.assemblies) {
        $path = [IO.Path]::GetFullPath((Join-Path $managed $assembly))
        if (!$path.StartsWith($runtime + [IO.Path]::DirectorySeparatorChar,$comparison) -or
            !(Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Consumer receipt contains an absent or escaping assembly.' }
    }
    Copy-Item -LiteralPath $receiptPath -Destination (Join-Path $run 'consumer-receipt.json')
    [pscustomobject]@{ RuntimeProject=$runtime; Editor=$EditorPath; ReceiptPath=$receiptPath; LogPath=$run; Lease=$lease }
} catch {
    $lease.Dispose()
    throw
} finally {
    $env:XMAKE_CONFIGDIR = $oldConfig
    $env:XMAKE_GLOBALDIR = $oldGlobal
    $env:XMAKE_ROOT = $oldRoot
    $env:EGP_MANAGED_LEASE_PID = $oldLeasePid
    $env:EGP_MANAGED_LEASE_TOKEN = $oldLeaseToken
}
