#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InventoryPath,
    [Parameter(Mandatory)][string]$OutputPath,
    [string]$Workspace = (Split-Path -Parent $PSScriptRoot),
    [string]$CatalogPath = (Join-Path $PSScriptRoot 'gde-coverage-catalog.json'),
    [string[]]$SummaryPath = @(),
    [string[]]$EvidenceManifestPath = @(),
    [string]$EvidencePath,
    [string]$RuntimeApiPath,
    [switch]$RequireRuntimeBinary,
    [ValidateSet('base','supported')][string]$Profile = 'supported',
    [ValidateSet('linux','windows')][string]$Platform = 'windows',
    [ValidateSet('debug','release')][string]$Mode = 'debug',
    [ValidateSet('editor','export')][string]$NativeContext = 'editor',
    [ValidateSet('single','double')][string]$Precision = 'single'
)

$ErrorActionPreference = 'Stop'
function Read-Json([string]$Path) {
    Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
}
function Test-EvidenceFileHash([string]$Directory, [string]$RelativePath, [string]$Expected) {
    if (!$RelativePath -or $Expected -notmatch '^[a-fA-F0-9]{64}$') { return $false }
    $path = Join-Path $Directory $RelativePath
    (Test-Path -LiteralPath $path -PathType Leaf) -and
        (Get-FileHash -LiteralPath $path).Hash -eq $Expected
}
# Match the engine's explicit [libraries] selection: most matching tags;
# equal-specificity ties retain the first declared entry. Never fall back to
# a different profile merely because the selected payload is absent.
function Resolve-SelectedNativeLibrary([string]$Manifest, [string]$ProjectRoot) {
    if (!$Manifest -or !(Test-Path -LiteralPath $Manifest -PathType Leaf)) { return $null }
    $features = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($tag in @($Platform, 'pc', 'x86_64', 'x86', '64', $Precision, 'threads')) { [void]$features.Add($tag) }
    if ($Platform -eq 'linux') { [void]$features.Add('linuxbsd') }
    if ($NativeContext -eq 'editor') {
        foreach ($tag in @('editor','editor_runtime','debug')) { [void]$features.Add($tag) }
    } else {
        foreach ($tag in @('template', $Mode, "template_$Mode")) { [void]$features.Add($tag) }
    }
    # Tags outside this source-qualified cohort are uncertain, not false. If
    # such an entry could outrank the known winner, refuse a general fallback.
    $knownTags = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($tag in @('linux','windows','linuxbsd','pc','macos','android','ios','web','bsd','freebsd','openbsd','netbsd',
        'x86_64','x86_32','x86','arm64','arm32','arm','32','64','single','double',
        'editor','editor_hint','editor_runtime','embedded_in_editor','debug','release',
        'template','template_debug','template_release','threads','nothreads')) { [void]$knownTags.Add($tag) }
    $inLibraries = $false; $best = $null; $bestCount = 0; $bestUnknown = $false
    $libraryKeys = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($line in Get-Content -LiteralPath $Manifest) {
        if ([string]::IsNullOrWhiteSpace($line) -or $line -match '\A\s*[;#]') { continue }
        if ($line -match '\A\s*\[([^\]]+)\]\s*(?:[;#].*)?\z') { $inLibraries = $Matches[1] -ceq 'libraries'; continue }
        if (!$inLibraries) { continue }
        # ConfigFile replaces repeated identical keys before library selection.
        # This qualified subset rejects duplicates instead of choosing a value;
        # distinct equal-specificity keys still retain their declaration order.
        if ($line -notmatch '\A\s*(?:"(?<quoted>[A-Za-z0-9_. -]+?)"|(?<bare>[A-Za-z0-9_. -]+?))\s*=\s*"(?<value>[^"\r\n]+)"\s*(?:[;#].*)?\z') { return $null }
        $key = if ($Matches.ContainsKey('quoted')) { $Matches['quoted'] } else { $Matches['bare'] }
        $value = $Matches['value']
        if (!$libraryKeys.Add($key)) { return $null }
        $tags = @($key.Split('.') | ForEach-Object { $_.Trim() })
        if (@($tags | Where-Object { $knownTags.Contains($_) -and !$features.Contains($_) }).Count -or $tags.Count -le $bestCount) { continue }
        $best = $value; $bestCount = $tags.Count
        $bestUnknown = @($tags | Where-Object { !$knownTags.Contains($_) }).Count -gt 0
    }
    if (!$best -or $bestUnknown) { return $null }
    $path = if ($best.StartsWith('res://', [StringComparison]::Ordinal)) {
        [IO.Path]::GetFullPath((Join-Path $ProjectRoot $best.Substring(6)))
    } elseif ($best.Contains('://') -or [IO.Path]::IsPathRooted($best)) { return $null } else {
        [IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $Manifest) $best))
    }
    $relative = [IO.Path]::GetRelativePath($ProjectRoot, $path).Replace('\','/')
    if ($relative -eq '..' -or $relative.StartsWith('../') -or [IO.Path]::IsPathRooted($relative)) { return $null }
    return $path
}

$inventory = Read-Json $InventoryPath
$catalog = Read-Json $CatalogPath
$manifest = Read-Json (Join-Path $Workspace 'egp-tools/test-matrix.json')
$fixtureRoot = Join-Path $Workspace 'egp-validation/project-overlay'
if (!(Test-Path -LiteralPath $fixtureRoot -PathType Container)) {
    $fixtureRoot = Join-Path $Workspace 'egp-project'
}
if ($inventory.schema_version -ne 1 -or $catalog.version -ne 1 -or $manifest.version -ne 1) {
    throw 'Expected version 1 inventory, catalog and matrix manifest.'
}
$modules = @{}
$addons = @{}
foreach ($row in $catalog.modules) {
    if ($row.id -cnotmatch '^[a-z][a-z0-9-]*$' -or $modules.ContainsKey($row.id) -or
        $row.tier -cnotin 'base','optional' -or $row.suite -cnotin 'matrix','standalone') {
        throw "Invalid coverage module '$($row.id)'."
    }
    $modules.Add($row.id,$row)
    if ($row.addon) { $addons.Add($row.addon,$row.id) }
}
$registrations = @{}
foreach ($case in $manifest.cases) { $registrations.Add($case.id,$case) }
$evidenceRegistrations = @{}
foreach ($entry in $manifest.cases) { $evidenceRegistrations.Add($entry.id,$entry) }
foreach ($path in $EvidenceManifestPath) {
    $externalManifest = Read-Json $path
    if ($externalManifest.version -ne 1) { throw "Unsupported evidence manifest $path." }
    foreach ($entry in $externalManifest.cases) {
        if ($entry.id -cnotmatch '^[a-z][a-z0-9-]*$' -or
            $entry.scene -cnotmatch '^res://[^\\]+\.tscn$' -or $entry.optional -isnot [bool]) {
            throw "Invalid evidence registration in $path."
        }
        $previous = $evidenceRegistrations[$entry.id]
        if ($previous -and ($previous.scene -cne $entry.scene -or $previous.optional -ne $entry.optional)) {
            throw "Conflicting evidence registration for $($entry.id)."
        }
        $evidenceRegistrations[$entry.id] = $entry
    }
}
$passes = @{}
$passingLogs = @{}
foreach ($path in $SummaryPath) {
    $summary = Read-Json $path
    if ($summary.version -ne 1 -or $summary.status -cne 'passed' -or
        ($null -ne $summary.buildExit -and $summary.buildExit -ne 0)) { continue }
    foreach ($run in $summary.runs) {
        $entry = $evidenceRegistrations[$run.caseId]
        if ($run.status -cne 'passed' -or !$entry -or $entry.scene -cne $run.scene -or $entry.optional -ne $run.optional -or
            $run.mode -cnotin 'local','listen','dedicated' -or
            ($run.mode -ne 'local' -and ($run.portReleased -isnot [bool] -or !$run.portReleased))) { continue }
        $roles = @($run.roles)
        $expectedRoles = if ($run.mode -eq 'local') { 'local' } else { 'client','server' }
        if (($roles.role | Sort-Object) -join ',' -cne ($expectedRoles -join ',')) { continue }
        if (@($roles | Where-Object {
            $null -eq $_.exitCode -or $_.exitCode -ne 0 -or $_.terminated -eq $true -or $_.result.status -cne 'passed' -or $_.result.failed -ne 0 -or
            $_.result.passed -lt 1 -or $_.result.seed -cne $summary.seed -or
            $_.result.caseId -cne $run.caseId -or $_.result.mode -cne $run.mode -or
            $_.result.role -cne $_.role
        }).Count) { continue }
        if (!$passes.ContainsKey($run.caseId)) { $passes[$run.caseId] = @{} }
        $passes[$run.caseId][$run.mode] = $true
        $runRoot = Split-Path -Parent (Resolve-Path -LiteralPath $path).Path
        foreach ($role in $roles) {
            $log = Join-Path $runRoot "$($run.caseId)/$($run.mode)/$($run.iteration)/$($role.role).stdout.log"
            $passingLogs[$log] = $role.result
        }
    }
}
$claims = @{}
if ($EvidencePath) {
    $evidenceFile = Get-Item -LiteralPath $EvidencePath
    $evidence = Read-Json $evidenceFile.FullName
    if ($evidence.version -ne 1) { throw 'Expected version 1 exact-member evidence.' }
    foreach ($claim in $evidence.claims) {
        if (!$claim.id -or $claims.ContainsKey($claim.id)) { throw "Missing or duplicate member claim '$($claim.id)'." }
        if ($claim.status -cnotin 'verified','unsupported') { throw "Invalid claim status for $($claim.id)." }
        if ([string]::IsNullOrWhiteSpace($claim.reason)) { throw "Claim requires a reason for $($claim.id)." }
        $claims.Add($claim.id,$claim)
    }
}

function Resolve-Module([string]$Path) {
    if ($Path -match '^egp-project/addons/([^/]+)/') { return $addons[$Matches[1]] ?? 'unclassified' }
    if ($Path -match '^egp-gde/gde-([^/]+)/') {
        if ($modules.ContainsKey($Matches[1])) { return $Matches[1] }
    }
    if ($Path -like 'egp-gde/csharp/*') { return 'shared' }
    return 'unclassified'
}

$runtimeRecords = @(if ($RuntimeApiPath) {
    $runtimePath = (Resolve-Path -LiteralPath $RuntimeApiPath).Path
    $dump = Read-Json $runtimePath
    if (!$dump.classes -or !$dump.header) { throw 'Expected a Godot extension API dump.' }
    foreach ($class in $dump.classes | Where-Object api_type -in 'extension','editor_extension') {
        $owner = @($catalog.modules | Where-Object { $_.runtime_class -and $class.name -cmatch $_.runtime_class })
        if ($owner.Count -gt 1) { throw "Ambiguous runtime class $($class.name)." }
        $classModule = if ($owner.Count) { $owner[0].id } else { 'unclassified' }
        $prefix = "runtime:$($class.name)"
        [ordered]@{ id=$prefix; path=$runtimePath; module=$classModule; api_type=$class.api_type }
        foreach ($kind in 'methods','properties','signals','constants','enums') {
            foreach ($member in $class[$kind]) {
                $signature = if ($kind -in 'methods','signals') {
                    '(' + ($member.arguments.type -join ',') + ')' + $(if ($member.return_value) { '->' + $member.return_value.type })
                } else { '' }
                $id = "${prefix}:${kind}:$($member.name)$signature"
                [ordered]@{ id=$id; path=$runtimePath; module=$classModule; api_type=$class.api_type }
                if ($kind -eq 'enums') {
                    foreach ($value in $member.values) {
                        [ordered]@{ id="${id}:$($value.name)"; path=$runtimePath; module=$classModule; api_type=$class.api_type }
                    }
                }
            }
        }
    }
})
# Source declaration sites, assembly signatures and native registration sites are distinct surfaces.
$records = @(
    $runtimeRecords
    foreach ($row in $inventory.source_members) {
        $id = "cs:$($row.path):$($row.owner):$($row.kind):$($row.name)"
        if ($row.kind -in 'Class','Struct','Interface','Record','Delegate','Method') { $id += "``$($row.arity)" }
        if ($null -ne $row.parameters) { $id += "($($row.overload))" }
        [ordered]@{ id=$id; path=$row.path; line=$row.line }
    }
    foreach ($row in $inventory.managed_members) {
        [ordered]@{ id="pe:$($row.path):$($row.type):$($row.kind):$($row.name):$($row.signature)"; path=$row.path }
    }
    foreach ($row in $inventory.native_bindings) {
        [ordered]@{ id="native-site:$($row.path):$($row.line):$($row.kind):$($row.name)"; path=$row.path; line=$row.line }
    }
)
if (!$records) { throw 'The inventory contains no members.' }
$problems = [Collections.Generic.List[string]]::new()
if (!$runtimeRecords.Count) { $problems.Add('Missing loaded ClassDB extension API inventory.') }
$scenarios = @{}
foreach ($module in $catalog.modules) {
    $id = $module.id
    $inScope = $Profile -eq 'supported' -or $module.tier -eq 'base'
    $entry = $registrations[$module.case]
    $registered = if ($module.suite -eq 'matrix') {
        $entry -and (Test-Path -LiteralPath (Join-Path $fixtureRoot ($entry.scene -replace '^res://','')) -PathType Leaf)
    } else { Test-Path -LiteralPath (Join-Path $Workspace $module.scene) -PathType Leaf }
    $sourcePresent = if ($id -eq 'shared') {
        Test-Path -LiteralPath (Join-Path $Workspace 'egp-gde/csharp') -PathType Container
    } else { Test-Path -LiteralPath (Join-Path $Workspace "egp-gde/gde-$id") -PathType Container }
    $installed = if ($module.addon) {
        $addonPath = Join-Path $Workspace "egp-project/addons/$($module.addon)"
        if ($module.native) {
            $addonManifest = Join-Path $addonPath "bin/$($module.addon).gdextension"
            if (Test-Path -LiteralPath $addonManifest -PathType Leaf) {
                $selected = Resolve-SelectedNativeLibrary $addonManifest (Join-Path $Workspace 'egp-project')
                $selected -and (Test-Path -LiteralPath $selected -PathType Leaf)
            } else { $false }
        } else { Test-Path -LiteralPath $addonPath -PathType Container }
    } else {
        Test-Path -LiteralPath (Join-Path $Workspace 'egp-gde/gde-friflo-ecs/Friflo.Engine.ECS/src/ECS/Friflo.Engine.ECS.csproj') -PathType Leaf
    }
    $passedModes = @($passes[$module.case].Keys | Sort-Object)
    $matrixPass = $module.suite -eq 'matrix' -and $passedModes.Count -eq 3
    $runtimeSeen = $id -in $runtimeRecords.module
    if ($inScope -and $module.native -and !$runtimeSeen) { $problems.Add("No loaded ClassDB surface for $id.") }
    $scenarios[$id] = [ordered]@{
        id=$id; tier=$module.tier; suite=$module.suite; scenario=$module.case; registered=[bool]$registered
        evidence_cases=@($module.case)+@($module.evidence_cases | Where-Object { $_ }); source_present=$sourcePresent; workspace_addon_present=$installed; runtime_class_seen=$runtimeSeen; matrix_pass=$matrixPass; passed_modes=$passedModes
        in_scope=$inScope; limitation=$module.limitation
    }
    if ($inScope -and (!$sourcePresent -or !$registered)) { $problems.Add("Missing module source or registered scenario for $id.") }
    if ($inScope -and $module.suite -eq 'matrix' -and (!$matrixPass -or !$installed)) {
        $problems.Add("Missing passing matrix evidence or workspace addon for $id.")
    }
}
foreach ($path in $inventory.extension_manifests) {
    if ((Resolve-Module $path) -eq 'unclassified') { $problems.Add("Unclassified extension manifest $path.") }
}

$seen = @{}
$standalonePasses = @{}
$logCache = @{}
$sourceHashes = @{}
$resolved = foreach ($record in $records) {
    $id = $record.id
    if ($seen.ContainsKey($id)) { continue }
    $seen.Add($id,$true)
    $module = $record.module ?? (Resolve-Module $record.path)
    $scenario = $scenarios[$module]
    $claim = $claims[$id]
    $state = if (!$scenario) { 'unclassified' } elseif (!$scenario.in_scope) { 'out-of-profile' } else { 'missing' }
    $reason = switch ($state) {
        missing { 'No accepted behavioral assertion for this exact member.' }
        unclassified { 'No reviewed module owner matches this surface.' }
        out-of-profile { 'Optional coverage is outside the selected base profile.' }
    }
    if ($state -eq 'missing' -and $claim) {
        $reason = $claim.reason
        if ($claim.status -eq 'unsupported') {
            $state = 'unsupported'
        } elseif ($scenario.registered -and ($scenario.matrix_pass -or $scenario.suite -eq 'standalone') -and
                $claim.assertion -is [string] -and $claim.assertion -match '^\[PASS\] .+$' -and
                $claim.completion -is [string] -and $claim.completion -ne $claim.assertion -and
                $claim.sha256 -match '^[a-fA-F0-9]{64}$') {
            $log = [IO.Path]::GetFullPath((Join-Path $evidenceFile.DirectoryName $claim.log))
            $sourcePath = if ([IO.Path]::IsPathRooted($record.path)) { $record.path } else { Join-Path $Workspace $record.path }
            if (!$sourceHashes.ContainsKey($record.path)) {
                $sourceHashes[$record.path] = (Get-FileHash -LiteralPath $sourcePath).Hash
            }
            $boundToScenario = if ($scenario.suite -eq 'matrix') {
                $proofCase = $claim.case ?? $scenario.scenario
                $recordedRole = $passingLogs[$log]
                $completionRole = if ($claim.completion -cmatch '^EGP_TEST_RESULT (.+)$') {
                    try { $Matches[1] | ConvertFrom-Json -AsHashtable } catch { $null }
                }
                $proofCase -cin $scenario.evidence_cases -and $recordedRole -and $completionRole -and
                    $recordedRole.caseId -ceq $proofCase -and $completionRole.caseId -ceq $proofCase -and
                    $completionRole.runId -ceq $recordedRole.runId -and $completionRole.seed -ceq $recordedRole.seed -and
                    $completionRole.role -ceq $recordedRole.role -and $completionRole.mode -ceq $recordedRole.mode -and
                    $completionRole.status -ceq 'passed' -and $completionRole.passed -ceq $recordedRole.passed -and
                    $completionRole.failed -ceq 0
            } else {
                $claim.completion -cmatch ('^\[' + [regex]::Escape($scenario.scenario) + '\] ([1-9]\d*)/\1 passed$')
            }
            if ($boundToScenario -and $claim.source_sha256 -eq $sourceHashes[$record.path] -and
                (Test-Path -LiteralPath $log -PathType Leaf)) {
                if (!$logCache.ContainsKey($log)) {
                    $logCache[$log] = @{ sha=(Get-FileHash -LiteralPath $log).Hash; lines=@(Get-Content -LiteralPath $log) }
                }
                $artifact = $logCache[$log]
                if ($artifact.sha -eq $claim.sha256 -and
                    (!$claim.fixture -or (Test-EvidenceFileHash $evidenceFile.DirectoryName $claim.fixture $claim.fixture_sha256)) -and
                    ((!$RequireRuntimeBinary -and !$claim.runtime_binary) -or
                        (Test-EvidenceFileHash $evidenceFile.DirectoryName $claim.runtime_binary $claim.runtime_binary_sha256)) -and
                    $claim.assertion -cin $artifact.lines -and
                    $claim.completion -cin $artifact.lines -and !$($artifact.lines -cmatch '^(?:\[FAIL\]|SCRIPT ERROR:|ERROR:)')) {
                    $state = 'verified'
                    if ($scenario.suite -eq 'standalone') { $standalonePasses[$module] = $true }
                }
            }
        }
        if ($state -eq 'missing') { $problems.Add("Unverified exact-member evidence for $id.") }
    }
    $record.module = $module
    $record.status = $state
    $record.reason = $reason
    if ($claim) { $record.evidence = $claim }
    $record
}
foreach ($id in $claims.Keys) {
    if (!$seen.ContainsKey($id)) { $problems.Add("Claim references unknown member $id.") }
}
foreach ($scenario in $scenarios.Values | Where-Object in_scope) {
    $scenario.standalone_pass = $standalonePasses.ContainsKey($scenario.id)
    if ($scenario.suite -eq 'standalone' -and !$scenario.standalone_pass) {
        $problems.Add("Missing passing standalone evidence for $($scenario.id).")
    }
    if (!$($resolved | Where-Object module -eq $scenario.id)) { $problems.Add("No indexed members for $($scenario.id).") }
}
$counts = [ordered]@{}
foreach ($group in $resolved | Group-Object {$_.status}) { $counts[$group.Name] = $group.Count }
[ordered]@{
    version=1; profile=$Profile; platform=$Platform; mode=$Mode; native_context=$NativeContext; precision=$Precision; counts=$counts; problems=@($problems.ToArray())
    modules=@($scenarios.Values | Sort-Object {$_.id}); members=@($resolved)
} | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $OutputPath -Encoding utf8
$counts | ConvertTo-Json -Compress
$problems | ForEach-Object { Write-Warning $_ }
if ($problems.Count -or $counts.missing -or $counts.unclassified) { exit 1 }








