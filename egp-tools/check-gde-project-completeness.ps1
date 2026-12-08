#Requires -Version 7.2
[CmdletBinding()]
param(
    [string]$Workspace = (Split-Path -Parent $PSScriptRoot),
    [string]$ManifestPath,
    [string]$OverlayPath,
    [string]$ValidationProjectPath,
    [ValidateSet('structure','editor','export')][string]$Context = 'structure',
    [string[]]$SummaryPath = @(),
    [int[]]$Seed = @(),
    [string]$FrozenInputs,
    [string[]]$AllowOptionalSkip = @(),
    [string]$PackageHashes,
    [string]$ExportNativeHashes,
    [string]$OutputPath,
    [ValidateSet('linux','windows')][string]$Platform = 'windows',
    [ValidateSet('debug','release')][string]$Mode = 'release',
    [ValidateSet('single','double')][string]$Precision = 'single'
)

$ErrorActionPreference = 'Stop'
$Workspace = (Resolve-Path -LiteralPath $Workspace).Path
$project = Join-Path $Workspace 'egp-project'
if (!$ManifestPath) { $ManifestPath = Join-Path $Workspace 'egp-tools/test-matrix.json' }
if (!$OverlayPath) {
    $candidate = Join-Path $Workspace 'egp-validation/project-overlay'
    if (Test-Path -LiteralPath $candidate -PathType Container) { $OverlayPath = $candidate }
}
if ($OverlayPath) { $OverlayPath = (Resolve-Path -LiteralPath $OverlayPath).Path }
if ($ValidationProjectPath) {
    $ValidationProjectPath = (Resolve-Path -LiteralPath $ValidationProjectPath).Path
    if (!(Test-Path -LiteralPath (Join-Path $ValidationProjectPath 'project.godot') -PathType Leaf)) {
        throw 'ValidationProjectPath must contain project.godot.'
    }
}
if ($OverlayPath -and $Context -ne 'structure' -and !$ValidationProjectPath) {
    throw 'Runtime verification with an overlay requires the materialized ValidationProjectPath.'
}
function Read-Json([string]$Path) {
    Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
}
function Resolve-ProjectResource([string]$Resource, [string]$Root = $project) {
    if ($Resource -cnotmatch '^res://[^\\:]+$') { return $null }
    $path = [IO.Path]::GetFullPath((Join-Path $Root $Resource.Substring(6)))
    $relative = [IO.Path]::GetRelativePath($Root,$path).Replace('\','/')
    if ($relative -eq '..' -or $relative.StartsWith('../') -or [IO.Path]::IsPathRooted($relative)) { return $null }
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    return $path
}
function Resolve-FixtureResource([string]$Resource) {
    if ($OverlayPath -and $Resource -cmatch '^res://(?:tests/|demos/(?:friflo_ecs|gde_bindings)/)') {
        return Resolve-ProjectResource $Resource $OverlayPath
    }
    Resolve-ProjectResource $Resource
}
function Verify-Hash([string]$Path,[string]$Hash) {
    (Test-Path -LiteralPath $Path -PathType Leaf) -and (Get-FileHash -LiteralPath $Path).Hash -ceq $Hash
}

$NativeContext = if ($Context -eq 'export') { 'export' } else { 'editor' }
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

$manifest = Read-Json $ManifestPath
if ($manifest.version -ne 1 -or !$manifest.cases.Count) { throw 'Expected a version 1 production matrix.' }
$issues = [Collections.Generic.List[string]]::new()
$config = Join-Path $project 'project.godot'
$frozen = @{}
if ($FrozenInputs) {
    foreach ($line in Get-Content -LiteralPath $FrozenInputs) {
        if ($line -notmatch '^([A-Fa-f0-9]{64}) (.+)$') { throw 'Malformed frozen source checksum.' }
        $relative = $Matches[2].Replace('\','/')
        if ($frozen.ContainsKey($relative)) { throw "Duplicate frozen source $relative." }
        $frozen[$relative] = $Matches[1].ToUpperInvariant()
    }
}

$cases = @{}
$knownScenes = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
foreach ($entry in $manifest.cases) {
    $id = $entry.id
    if ($id -cnotmatch '^[a-z][a-z0-9-]*$' -or $cases.ContainsKey($id) -or
        $entry.scene -cnotmatch '^res://tests/.+\.tscn$' -or $entry.optional -isnot [bool] -or
        ($entry.extension -and $entry.extension -cnotmatch '^res://addons/[^/]+/bin/.+\.gdextension$')) {
        throw "Invalid canonical registration '$id'."
    }
    [void]$knownScenes.Add($entry.scene)
    $scene = Resolve-FixtureResource $entry.scene
    $direct = [Collections.Generic.List[string]]::new()
    $attached = $false
    if (!$scene) {
        $issues.Add("Missing canonical case scene $($entry.scene).")
    } else {
        $content = Get-Content -LiteralPath $scene -Raw
        if ($content -cnotmatch '^\[gd_scene(?:\s|\])') { $issues.Add("Malformed Godot scene $($entry.scene).") }
        foreach ($ref in [regex]::Matches($content,'(?m)^\[ext_resource[^\r\n]*?path="(res://[^"]+)"[^\r\n]*?id="([^"]+)"')) {
            $resource = $ref.Groups[1].Value
            $rid = $ref.Groups[2].Value
            $direct.Add($resource)
            if (!(Resolve-FixtureResource $resource)) { $issues.Add("Missing scene dependency $resource for $id.") }
            if ($resource -cmatch '\.(?:cs|gd)$' -and $content.Contains('script = ExtResource("' + $rid + '")')) {
                $attached = $true
            }
        }
        if (!$attached) { $issues.Add("No directly attached test script in $($entry.scene).") }
        if ($FrozenInputs) {
            foreach ($resource in @($entry.scene)+@($direct | Where-Object { $_ -match '\.(?:cs|gd|tscn|tres)$' })) {
                $relative = $resource.Substring(6)
                $file = Resolve-FixtureResource $resource
                if (!$file -or !$frozen.ContainsKey($relative) -or !(Verify-Hash $file $frozen[$relative]) -or
                    ($ValidationProjectPath -and !(Verify-Hash (Join-Path $ValidationProjectPath $relative) $frozen[$relative]))) {
                    $issues.Add("Canonical source differs from frozen fixture evidence: $resource.")
                }
            }
        }
    }
    if (!$entry.optional -and $entry.extension -and !(Resolve-ProjectResource $entry.extension)) {
        $issues.Add("Required canonical addon manifest is missing for $id.")
    }
    $cases.Add($id,[ordered]@{ id=$id; scene=$entry.scene; extension=$entry.extension; attached_script=$attached; dependencies=$direct.ToArray() })
}
$supportFilesChecked = 0
if ($FrozenInputs) {
    foreach ($relative in ($frozen.Keys | Sort-Object)) {
        if ($relative -cnotmatch '^(?:tests|demos/(?:friflo_ecs|gde_bindings))/.+\.(?:cs|gd|tscn|tres)$' -or
            $relative -cmatch '^tests/(?:index(?:-audit)?/|addon_contracts/limbo_editor/)' -or
            $relative -cin @('tests/addon_contracts/test_opus_errors.tscn',
                'tests/gameplay_libraries/test_gpui_desktop.tscn','tests/gameplay_libraries/test_limboai_debugger.tscn',
                'tests/glaze/benchmark_glaze.tscn','tests/glaze/GlazeBenchmark.cs')) { continue }
        $supportFilesChecked++
        $file = Resolve-FixtureResource "res://$relative"
        if (!$file -or !(Verify-Hash $file $frozen[$relative]) -or ($ValidationProjectPath -and !(Verify-Hash (Join-Path $ValidationProjectPath $relative) $frozen[$relative]))) {
            $issues.Add("Canonical supporting test source differs from frozen fixture evidence: $relative.")
        }
    }
}
$installed = @(
    foreach ($file in Get-ChildItem -LiteralPath (Join-Path $project 'addons') -File -Filter '*.gdextension' -Recurse) {
        'res://' + [IO.Path]::GetRelativePath($project,$file.FullName).Replace('\','/')
    }
)
foreach ($extension in $installed) {
    if ($extension -cnotin @($manifest.cases.extension)) { $issues.Add("Installed addon has no canonical scene: $extension.") }
}
$catalog = Read-Json (Join-Path $PSScriptRoot 'gde-coverage-catalog.json')
foreach ($module in $catalog.modules | Where-Object { !$_.native -and $_.tier -eq 'base' }) {
    if (!$cases.ContainsKey($module.case)) { $issues.Add("Managed integration $($module.id) lacks a canonical fixture.") }
}
$mainScene = Select-String -LiteralPath $config -Pattern '^run/main_scene="([^"]+)"' | Select-Object -First 1
if (!$mainScene -or !(Resolve-ProjectResource $mainScene.Matches[0].Groups[1].Value)) {
    $issues.Add('Configured project entry scene is missing.')
} elseif ($FrozenInputs) {
    $mainResource = $mainScene.Matches[0].Groups[1].Value.Substring(6)
    $mainDirectory = (Split-Path -Parent $mainResource).Replace('\','/')
    $projectInputs = @('project.godot','egp-project.csproj',$mainResource) + @($frozen.Keys | Where-Object {
        $_.StartsWith("$mainDirectory/",[StringComparison]::Ordinal) -and $_ -cmatch '\.(?:cs|gd|tscn|tres)$'
    })
    foreach ($relative in $projectInputs | Sort-Object -Unique) {
        $file = Resolve-ProjectResource "res://$relative"
        if (!$file -or !$frozen.ContainsKey($relative) -or !(Verify-Hash $file $frozen[$relative]) -or
                    ($ValidationProjectPath -and !(Verify-Hash (Join-Path $ValidationProjectPath $relative) $frozen[$relative]))) {
            $issues.Add("Canonical project entry input differs from frozen evidence: $relative.")
        }
    }
}

$summaries = @($SummaryPath | ForEach-Object { Read-Json $_ })
$expectedSkips = @($AllowOptionalSkip)
$testedAddons = @()
if ($Context -ne 'structure') {
    if (!$SummaryPath.Count -or !$Seed.Count -or !$FrozenInputs) { throw 'Runtime verification requires summaries, seeds and frozen input hashes.' }
    foreach ($summary in $summaries) {
        if (!$summary.addonCoverage -or $summary.addonCoverage.installed.Count -eq 0) {
            $issues.Add("Summary $($summary.runId) lacks an installed addon inventory.")
            continue
        }
        if (($Context -eq 'export') -ne [bool]$summary.packagedRuntime) {
            $issues.Add("Summary $($summary.runId) does not prove the requested $Context context.")
        }
        foreach ($case in $manifest.cases | Where-Object extension) {
            $extensionPresent = $case.extension -cin $summary.addonCoverage.installed
            $matching = @($summary.runs | Where-Object caseId -CEQ $case.id)
            if (!$matching.Count -or ($extensionPresent -and @($matching | Where-Object status -CNE 'passed').Count) -or
                (!$extensionPresent -and (!$case.optional -or $case.id -cnotin $expectedSkips -or
                    @($matching | Where-Object status -CNE 'skipped').Count))) {
                $issues.Add("Addon role outcomes disagree with recorded installation for $($case.id), seed $($summary.seed).")
            }
        }
        foreach ($extension in $summary.addonCoverage.installed) {
            if ($extension -cnotin @($manifest.cases.extension)) { $issues.Add("Runtime installed addon lacks a canonical case: $extension.") }
        }
    }
    $testedAddons = @($summaries.addonCoverage.installed | Sort-Object -Unique)
    $global:LASTEXITCODE = 0
    & (Join-Path $PSScriptRoot 'check-test-matrix.ps1') -ManifestPath $ManifestPath -SummaryPath $SummaryPath -Seed $Seed -AllowOptionalSkip $expectedSkips | Out-Null
    if ($LASTEXITCODE -ne 0) { $issues.Add('Matrix evidence failed case/mode/seed QC.') }
}
if ($Context -eq 'export') {
    if (!$PackageHashes -or !$ExportNativeHashes) { throw 'Export evidence requires package and native file hash inventories.' }
    $package = @(Read-Json $PackageHashes)
    $native = @(Read-Json $ExportNativeHashes)
    $executables = @($summaries.packagedRuntime | Sort-Object -Unique)
    if ($executables.Count -ne 1) { $issues.Add('Expected one consistently identified executable per export profile.') }
    elseif ($executables[0]) {
        $app = $executables[0]
        $dir = Split-Path -Parent $app
        $pack = @($package | Where-Object { (Split-Path -Parent $_.Path) -eq $dir -and $_.Path -match '\.pck$' })
        $appHash = @($package | Where-Object Path -EQ $app)
        if ($pack.Count -ne 1 -or $appHash.Count -ne 1 -or !(Verify-Hash $app $appHash[0].Hash) -or
            !(Verify-Hash $pack[0].Path $pack[0].Hash)) { $issues.Add('Export executable or PCK does not match recorded package hashes.') }
        foreach ($extension in $testedAddons) {
            $manifestLeaf = Split-Path -Leaf $extension
            $rows = @($native | Where-Object { $_.manifest -ceq $manifestLeaf })
            $selected = Resolve-SelectedNativeLibrary (Resolve-ProjectResource $extension) $project
            $selectedRows = @($rows | Where-Object { $selected -and $_.file -ceq (Split-Path -Leaf $selected) })
            if (!$selected -or $selectedRows.Count -ne 1) {
                $issues.Add("No exact packaged $Platform $Mode $Precision library recorded for $extension.")
            }
            foreach ($row in $rows) {
                if ($row.file -ne (Split-Path -Leaf $row.file) -or !(Verify-Hash (Join-Path $dir $row.file) $row.sha256)) {
                    $issues.Add("Packaged native hash mismatch for $($row.file).")
                }
            }
        }
    }
}

$knownSpecial = [ordered]@{
    'res://tests/gameplay_libraries/test_gpui_desktop.tscn'='visible-desktop'
    'res://tests/gameplay_libraries/test_limboai_debugger.tscn'='editor-only'
    'res://tests/addon_contracts/test_opus_errors.tscn'='expected-error'
    'res://tests/glaze/benchmark_glaze.tscn'='benchmark'
    'res://tests/index/test_level_index.tscn'='manual-index'
    'res://tests/index-audit/audit_test_level_index.tscn'='audit-only'
}
$fixtureRoot = if ($OverlayPath) { $OverlayPath } else { $project }
$contextOnly = @(
    foreach ($file in Get-ChildItem -LiteralPath (Join-Path $fixtureRoot 'tests') -Filter '*.tscn' -File -Recurse -ErrorAction SilentlyContinue) {
        $resource = 'res://' + [IO.Path]::GetRelativePath($fixtureRoot,$file.FullName).Replace('\','/')
        if (!$knownScenes.Contains($resource)) {
            [ordered]@{ scene=$resource; context=$knownSpecial[$resource] ?? 'supplemental'; status='outside-this-gate' }
        }
    }
)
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
        !$test.platforms.Count -or @($test.platforms | Where-Object { $_ -cnotin 'linux','windows' }).Count) {
        throw "Invalid xmake native test registration '$($test.target)'."
    }
}
$nativeOnly = @($nativeManifest.tests | ForEach-Object { 'gde-' + $_.module } | Sort-Object -Unique)
$report = [ordered]@{
    version=1; context=$Context; platform=$Platform; mode=$Mode; precision=$Precision; status=if($issues.Count){'failed'}else{'passed'}
    canonical_cases=@($cases.Values | Sort-Object {$_.id}); frozen_test_files_checked=$supportFilesChecked; live_native_manifests=$installed
    runtime_native_manifests=$testedAddons; external_scene_contexts=$contextOnly; native_xmake_modules=$nativeOnly; native_test_manifest=$nativeManifestPath
    # Version 1 report compatibility alias: registration inventory, not CTest execution.
    native_ctest_modules=$nativeOnly
    issues=$issues.ToArray()
}
$json = $report | ConvertTo-Json -Depth 8
if ($OutputPath) { $json | Set-Content -LiteralPath $OutputPath -Encoding utf8 } else { $json }
if ($issues.Count) { exit 1 }
exit 0



