#Requires -Version 7.2
[CmdletBinding(DefaultParameterSetName='Verify')]
param(
    [Parameter(Mandatory,ParameterSetName='List')][string]$AssemblyPath,
    [Parameter(Mandatory,ParameterSetName='List')][string]$TypeName,
    [Parameter(Mandatory,ParameterSetName='Verify')][string]$ClaimsPath,
    [Parameter(Mandatory,ParameterSetName='Verify')][string]$OutputPath,
    [Parameter(ParameterSetName='Verify')][string]$Workspace = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
function Read-AssemblyMethods([string]$Path, [string]$TypeName) {
    $stream = [IO.File]::OpenRead((Resolve-Path -LiteralPath $Path).Path)
    $pe = [System.Reflection.PortableExecutable.PEReader]::new($stream)
    try {
        $reader = [System.Reflection.Metadata.PEReaderExtensions]::GetMetadataReader($pe)
        $module = $reader.GetModuleDefinition()
        $assembly = $reader.GetAssemblyDefinition()
        $type = @(
            foreach ($handle in $reader.TypeDefinitions) {
                $definition = $reader.GetTypeDefinition($handle)
                $name = $reader.GetString($definition.Name)
                $ns = $reader.GetString($definition.Namespace)
                $fullName = if ($ns) { "$ns.$name" } else { $name }
                if ($fullName -ceq $TypeName -and !$definition.IsNested) { $definition }
            }
        )
        if ($type.Count -ne 1) { throw "Expected exactly one top-level type $TypeName in $Path." }
        if (($type[0].Attributes -band [Reflection.TypeAttributes]::VisibilityMask) -ne [Reflection.TypeAttributes]::Public) {
            throw "Expected a public type $TypeName in $Path."
        }
        $methods = @(
            foreach ($handle in $type[0].GetMethods()) {
                $method = $reader.GetMethodDefinition($handle)
                if (($method.Attributes -band [Reflection.MethodAttributes]::MemberAccessMask) -ne [Reflection.MethodAttributes]::Public) { continue }
                [ordered]@{
                    name=$reader.GetString($method.Name)
                    signature=[Convert]::ToHexString($reader.GetBlobBytes($method.Signature))
                    token=('0x{0:X8}' -f [System.Reflection.Metadata.Ecma335.MetadataTokens]::GetToken([System.Reflection.Metadata.Handle]$handle))
                }
            }
        )
        [ordered]@{
            type=$TypeName; assembly=$reader.GetString($assembly.Name); mvid=$reader.GetGuid($module.Mvid).ToString('D')
            sha256=(Get-FileHash -LiteralPath $Path).Hash; file=[IO.Path]::GetFileName($Path); methods=$methods
        }
    } finally { $pe.Dispose() }
}

if ($PSCmdlet.ParameterSetName -eq 'List') {
    Read-AssemblyMethods $AssemblyPath $TypeName | ConvertTo-Json -Depth 6
    return
}

$claimsFile = Get-Item -LiteralPath $ClaimsPath
$Workspace = (Resolve-Path -LiteralPath $Workspace).Path
$inputData = Get-Content -LiteralPath $claimsFile.FullName -Raw | ConvertFrom-Json -AsHashtable
if ($inputData.version -ne 1 -or !$inputData.claims.Count) { throw 'Expected at least one version 1 PE evidence claim.' }
$assemblies = @{}
$logs = @{}
$seen = @{}
$results = foreach ($claim in $inputData.claims) {
    $id = "$($claim.scope):$($claim.type):$($claim.method):$($claim.signature)"
    if ($seen.ContainsKey($id)) { throw "Duplicate PE claim $id." }
    $seen.Add($id,$true)
    if ($claim.scope -cnotin 'project-managed','installed-addon' -or
        $claim.assertion -cnotmatch '^\[PASS\] ' -or [string]::IsNullOrWhiteSpace($claim.reason)) {
        throw "Malformed PE claim $id."
    }
    $binary = Join-Path $claimsFile.DirectoryName $claim.binary
    $log = Join-Path $claimsFile.DirectoryName $claim.log
    $cacheKey = "$binary|$($claim.type)"
    if (!$assemblies.ContainsKey($cacheKey)) { $assemblies[$cacheKey] = Read-AssemblyMethods $binary $claim.type }
    $actual = $assemblies[$cacheKey]
    if (!$logs.ContainsKey($log)) {
        $logs[$log] = @{ hash=(Get-FileHash -LiteralPath $log).Hash; lines=@(Get-Content -LiteralPath $log) }
    }
    $proof = $logs[$log]
    $expectedMarker = "EGP_MANAGED_ASSEMBLY $($claim.type)|$($actual.assembly)|$($actual.mvid)|$($actual.sha256)|$($actual.file)|$($claim.provenance)"
    $memberRows = @($actual.methods | Where-Object {
        $_.name -ceq $claim.method -and $_.signature -ceq $claim.signature
    })
    $validCompletion = if ($claim.completion -cmatch '^EGP_TEST_RESULT (.+)$') {
        try {
            $role = $Matches[1] | ConvertFrom-Json -AsHashtable
            $role.status -ceq 'passed' -and $role.passed -is [ValueType] -and $role.passed -gt 0 -and $role.failed -ceq 0
        } catch { $false }
    } else {
        $claim.completion -cmatch '^\[[a-z0-9-]+\] ([1-9]\d*)/\1 passed$'
    }
    $overlap = $false
    if ($claim.scope -eq 'installed-addon' -and $claim.installed_binary) {
        $installed = Join-Path $claimsFile.DirectoryName $claim.installed_binary
        $installedFull = [IO.Path]::GetFullPath($installed)
        $installedRelative = [IO.Path]::GetRelativePath($Workspace,$installedFull).Replace('\','/')
        $overlap = $installedRelative -cmatch '^egp-project/addons/[^/]+/(?:managed|analyzers)/.+\.dll$' -and
            (Test-Path -LiteralPath $installedFull -PathType Leaf) -and
            (Get-FileHash -LiteralPath $installedFull).Hash -ceq $actual.sha256
    }
    $fixture = Join-Path $claimsFile.DirectoryName $claim.fixture
    $fixtureValid = $claim.fixture_sha256 -cmatch '^[A-F0-9]{64}$' -and
        (Test-Path -LiteralPath $fixture -PathType Leaf) -and
        (Get-FileHash -LiteralPath $fixture).Hash -ceq $claim.fixture_sha256
    $traceIndex = [Array]::IndexOf($proof.lines,$expectedMarker)
    $assertionIndex = [Array]::IndexOf($proof.lines,$claim.assertion)
    $completionIndex = [Array]::IndexOf($proof.lines,$claim.completion)
    $validProvenance = $claim.provenance -ceq 'location' -or
        ($claim.scope -ceq 'project-managed' -and $claim.provenance -ceq 'project-file')
    $valid = $memberRows.Count -eq 1 -and $claim.binary_sha256 -ceq $actual.sha256 -and $fixtureValid -and $validProvenance -and
        $traceIndex -ge 0 -and $traceIndex -lt $assertionIndex -and $assertionIndex -lt $completionIndex -and
        $claim.log_sha256 -ceq $proof.hash -and $expectedMarker -cin $proof.lines -and
        $claim.assertion -cin $proof.lines -and $claim.completion -cin $proof.lines -and
        $validCompletion -and !$($proof.lines -cmatch '^(?:\[FAIL\]|SCRIPT ERROR:|ERROR:)') -and
        ($claim.scope -eq 'project-managed' -or $overlap)
    [ordered]@{
        id=$id; scope=$claim.scope; status=if ($valid) {'verified'}else{'rejected'}
        assembly=$actual.assembly; mvid=$actual.mvid; binary_sha256=$actual.sha256
        member_token=if ($memberRows.Count -eq 1) {$memberRows[0].token}else{$null}
        assertion=$claim.assertion; reason=$claim.reason
    }
}
[ordered]@{version=1;results=@($results)} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $OutputPath -Encoding utf8
$results | Group-Object {$_.status} | Select-Object Name,Count
if ($results.status -contains 'rejected') { exit 1 }


exit 0

