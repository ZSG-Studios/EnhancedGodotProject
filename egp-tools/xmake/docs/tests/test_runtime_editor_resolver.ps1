[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ResolverPath,
    [Parameter(Mandatory = $true)][string]$Scratch
)
$ErrorActionPreference = 'Stop'
$ResolverPath = (Resolve-Path -LiteralPath $ResolverPath).Path
if (![IO.Path]::IsPathRooted($Scratch)) { throw 'Use an absolute assigned server scratch directory.' }
$run = Join-Path $Scratch ('resolver-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -Force | Out-Null
$platform = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { 'windows' } else { 'linux' }
$architecture = if ($platform -eq 'windows') { 'x64' } else { 'x86_64' }
$results = [Collections.Generic.List[object]]::new()

function New-BundleFixture([string]$Name, [string]$Arch = $architecture) {
    $workspace = Join-Path $run $Name
    $base = Join-Path $workspace ".egp-data/build/xmake/$platform/$Arch/debug/editor"
    $bundle = Join-Path $base 'frozen-fixture'
    $bin = Join-Path $bundle 'bin'
    $sharp = Join-Path $bin 'GodotSharp'
    New-Item -ItemType Directory -Path $sharp -Force | Out-Null
    $executable = if ($platform -eq 'windows') { 'godot.exe' } else { 'godot' }
    $editor = Join-Path $bin $executable
    # Hash-only fixture: this file is never executed.
    [IO.File]::WriteAllText($editor, 'qualified resolver fixture; never executable')
    $artifact = Join-Path $sharp 'fixture.txt'
    [IO.File]::WriteAllText($artifact, 'matching SDK fixture')
    $digest = (Get-FileHash -LiteralPath $editor -Algorithm SHA256).Hash.ToLowerInvariant()
    $receipt = @{
        editor = "bin/$executable"; editor_sha256 = $digest; native_xmake_provenance = $true
        artifacts = @(
            @{path = "bin/$executable"; sha256 = $digest},
            @{path = 'bin/GodotSharp/fixture.txt'; sha256 = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()}
        )
    }
    $receiptPath = Join-Path $bundle 'bundle-receipt.json'
    $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath
    $pointer = Join-Path $base 'current.json'
    @{bundle = $bundle; editor = $editor; native_xmake_provenance = $true} |
        ConvertTo-Json | Set-Content -LiteralPath $pointer
    return @{workspace = $workspace; editor = $editor; artifact = $artifact; bundle = $bundle;
             receipt = $receipt; receipt_path = $receiptPath; pointer = $pointer}
}

function Assert-Rejected([scriptblock]$Action) {
    $rejected = $false
    try { & $Action | Out-Null } catch { $rejected = $true }
    if (!$rejected) { throw 'Invalid bundle unexpectedly accepted.' }
}

function Case([string]$Name, [scriptblock]$Action) {
    try {
        & $Action
        $results.Add(@{name = $Name; passed = $true})
    } catch {
        $results.Add(@{name = $Name; passed = $false; error = $_.Exception.Message})
    }
}

Case 'canonical-default-bundle' {
    $f = New-BundleFixture 'default'
    $actual = & $ResolverPath -Workspace $f.workspace
    if ($actual -cne $f.editor) { throw 'Resolver returned another editor.' }
}
Case 'explicit-qualified-override' {
    $f = New-BundleFixture 'explicit'
    $actual = & $ResolverPath -Workspace $f.workspace -EditorPath $f.editor
    if ($actual -cne $f.editor) { throw 'Explicit editor override changed.' }
}
Case 'reject-missing-default' {
    $f = New-BundleFixture 'missing'
    Remove-Item -LiteralPath $f.pointer
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
Case 'reject-wrong-architecture-tree' {
    $other = if ($platform -eq 'windows') { 'x86_64' } else { 'x64' }
    $f = New-BundleFixture 'wrong-arch' $other
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
Case 'reject-corrupted-sdk-artifact' {
    $f = New-BundleFixture 'corrupt-sdk'
    [IO.File]::WriteAllText($f.artifact, 'corrupted')
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
Case 'reject-engineering-provenance' {
    $f = New-BundleFixture 'engineering'
    $f.receipt.native_xmake_provenance = $false
    $f.receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $f.receipt_path
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
Case 'reject-escaped-bundle-pointer' {
    $f = New-BundleFixture 'escape-source'
    $other = New-BundleFixture 'escape-destination'
    @{bundle = $other.bundle; editor = $other.editor; native_xmake_provenance = $true} |
        ConvertTo-Json | Set-Content -LiteralPath $f.pointer
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
Case 'reject-empty-artifact-manifest' {
    $f = New-BundleFixture 'empty-artifacts'
    $f.receipt.artifacts = @()
    $f.receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $f.receipt_path
    Assert-Rejected { & $ResolverPath -Workspace $f.workspace }
}
$failed = @($results | Where-Object { !$_.passed }).Count
$report = @{platform = $platform; architecture = $architecture; resolver = $ResolverPath;
            scratch = $run; total = $results.Count; failed = $failed; cases = @($results.ToArray())}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $run 'result.json')
$report | ConvertTo-Json -Depth 8
if ($failed) { exit 1 }
