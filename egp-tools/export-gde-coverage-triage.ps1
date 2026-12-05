#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$LedgerPath,
    [Parameter(Mandatory)][string]$OutputPath,
    [string]$Workspace = (Split-Path -Parent $PSScriptRoot),
    [string]$CatalogPath = (Join-Path $PSScriptRoot 'gde-coverage-catalog.json')
)

$ErrorActionPreference = 'Stop'
$Workspace = (Resolve-Path -LiteralPath $Workspace).Path
$projectDirectory = Join-Path $Workspace 'egp-project'
$fixtureRoot = Join-Path $Workspace 'egp-validation/project-overlay'
if (!(Test-Path -LiteralPath $fixtureRoot -PathType Container)) { $fixtureRoot = $projectDirectory }
function Read-Json([string]$Path) {
    Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
}
function Test-ProjectResource([string]$Resource, [string]$Root = $projectDirectory) {
    $Resource -cmatch '^res://' -and
        (Test-Path -LiteralPath (Join-Path $Root $Resource.Substring(6)) -PathType Leaf)
}

$ledger = Read-Json $LedgerPath
$catalog = Read-Json $CatalogPath
$manifest = Read-Json (Join-Path $Workspace 'egp-tools/test-matrix.json')
if ($ledger.version -ne 1 -or $catalog.version -ne 1 -or $manifest.version -ne 1) {
    throw 'Expected version 1 ledger, catalog and matrix manifest.'
}
$surfaceNames = [ordered]@{
    'native-site' = 'native_registration_declaration'
    'runtime' = 'classdb_runtime_surface'
    'cs' = 'managed_source_declaration'
    'pe' = 'installed_managed_metadata'
}
$grouped = $ledger.members | Group-Object module -AsHashTable -AsString
$modules = foreach ($module in $catalog.modules | Sort-Object id) {
    $members = @($grouped[$module.id] | Where-Object { $_ })
    foreach ($surface in $surfaceNames.Keys) {
        $records = @($members | Where-Object { $_.id.StartsWith("${surface}:",[StringComparison]::Ordinal) })
        if (!$records.Count) { continue }
        $missing = @($records | Where-Object status -eq 'missing')
        [ordered]@{
            module=$module.id; tier=$module.tier; surface=$surfaceNames[$surface]; total=$records.Count
            verified=@($records | Where-Object status -eq 'verified').Count; missing=$missing.Count
            outside_profile=@($records | Where-Object status -eq 'out-of-profile').Count
            unsupported=@($records | Where-Object status -eq 'unsupported').Count
            sample_missing=@($missing | Select-Object -First 8 -ExpandProperty id)
        }
    }
}
$owners = @{}
foreach ($module in $catalog.modules) {
    foreach ($id in @($module.case)+@($module.evidence_cases | Where-Object { $_ })) {
        if (!$owners.ContainsKey($id)) { $owners[$id] = [Collections.Generic.List[string]]::new() }
        $owners[$id].Add($module.id)
    }
}
$cases = foreach ($case in $manifest.cases) {
    $caseOwners = @($owners[$case.id] | Where-Object { $_ })
    [ordered]@{
        id=$case.id; surface='project_matrix_entry'; modules=$caseOwners; optional=$case.optional
        scene=$case.scene; scene_present=Test-ProjectResource $case.scene $fixtureRoot
        extension=$case.extension; installed_manifest_present=if ($case.extension) { Test-ProjectResource $case.extension } else { $null }
    }
}
$standalone = foreach ($module in $catalog.modules | Where-Object suite -eq 'standalone') {
    [ordered]@{
        id=$module.case; module=$module.id; surface='standalone_project_entry'; scene=$module.scene
        scene_present=Test-Path -LiteralPath (Join-Path $Workspace $module.scene) -PathType Leaf
    }
}
$addonsPath = Join-Path $projectDirectory 'addons'
$installed = foreach ($file in Get-ChildItem -LiteralPath $addonsPath -Filter '*.gdextension' -File -Recurse) {
    $part = [IO.Path]::GetRelativePath($addonsPath,$file.FullName).Replace('\','/')
    $folder = $part.Split('/')[0]
    $module = $catalog.modules | Where-Object addon -CEQ $folder | Select-Object -First 1
    [ordered]@{ path="egp-project/addons/$part"; module=$module.id; cataloged=[bool]$module }
}
$registeredScenes = @($cases.scene)
$testDirectory = Join-Path $fixtureRoot 'tests'
$supplemental = if (Test-Path -LiteralPath $testDirectory -PathType Container) {
    foreach ($file in Get-ChildItem -LiteralPath $testDirectory -File -Filter '*.tscn' -Recurse) {
        $scene = 'res://' + [IO.Path]::GetRelativePath($fixtureRoot,$file.FullName).Replace('\','/')
        if ($scene -cnotin $registeredScenes) { $scene }
    }
}
$nativeManifestPath = Join-Path $Workspace 'egp-tools/xmake/validation/native-tests.json'
$nativeManifest = Read-Json $nativeManifestPath
if ($nativeManifest.version -ne 1 -or !$nativeManifest.ContainsKey('tests')) {
    throw 'Expected version 1 xmake native test manifest with explicit registrations.'
}
$nativeTargets = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
foreach ($test in $nativeManifest.tests) {
    if ($test.module -cnotmatch '^[a-z][a-z0-9-]*$' -or
        $test.target -cnotmatch '^egp-test-[a-z0-9_-]+$' -or !$nativeTargets.Add($test.target) -or
        $test.source -cnotmatch '^egp-gde/gde-[a-z0-9-]+/tests/[^\\:]+$' -or
        $test.source.Split('/') -contains '..' -or
        !$test.source.StartsWith("egp-gde/gde-$($test.module)/tests/", [StringComparison]::Ordinal) -or
        !(Test-Path -LiteralPath (Join-Path $Workspace $test.source) -PathType Leaf) -or
        $test.status -cnotin 'implemented','pending','unsupported' -or
        !$test.platforms.Count -or @($test.platforms | Where-Object { $_ -cnotin 'linux','windows','macosx' }).Count) {
        throw "Invalid xmake native test registration '$($test.target)'."
    }
}
$nativeTests = foreach ($test in $nativeManifest.tests) {
    [ordered]@{
        module=$test.module; path='egp-tools/xmake/validation/native-tests.json'; line=$null
        declaration=$test.target; target=$test.target; source=$test.source
        platforms=$test.platforms; status=$test.status; acceptance=$test.acceptance
    }
}
[ordered]@{
    version=1; profile=$ledger.profile; evidence_status=$ledger.counts
    surfaces=@($modules); project_entries=@($cases); standalone_entries=@($standalone)
    installed_manifests=@($installed); supplemental_project_scenes=@($supplemental); native_test_declarations=@($nativeTests)
    uncataloged_manifests=@($installed | Where-Object { !$_.cataloged } | ForEach-Object path)
    unowned_matrix_entries=@($cases | Where-Object { !$_.modules.Count } | ForEach-Object id)
    absent_project_scenes=@($cases | Where-Object { !$_.scene_present } | ForEach-Object id)
    unclassified_member_count=@($grouped['unclassified'] | Where-Object { $_ }).Count
} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $OutputPath -Encoding utf8

