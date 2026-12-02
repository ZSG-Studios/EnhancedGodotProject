#Requires -Version 7.2
[CmdletBinding()]
param([Parameter(Mandatory)][string]$EnginePath)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$engine = (Resolve-Path -LiteralPath $EnginePath).Path
$patch = Join-Path $PSScriptRoot 'patches/engine-serializer-8bcb7986.patch'
$baseCommit = '64659649c6cb6c48d828199752a258cb8991b74a'
$baseTree = 'a76da1096cde99069b0831e26567846116d1f597'
$patchedTree = 'c3a4557ca73660043f2da868a1e73e2177ccca4d'
$patchHash = '21A591041F0FEA4761E20AC510FA4C875C765679E99786032B49E10469D15D0E'

function Invoke-EngineGit {
    & git -C $engine @args
}

if ((Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash -cne $patchHash) {
    throw 'The checked-in serializer patch failed its SHA-256 check.'
}
if ((Invoke-EngineGit rev-parse HEAD) -cne $baseCommit -or
    (Invoke-EngineGit rev-parse 'HEAD^{tree}') -cne $baseTree -or
    (Invoke-EngineGit write-tree) -cne $baseTree -or
    @(Invoke-EngineGit status --porcelain=v1 --untracked-files=all).Count -ne 0) {
    throw 'The engine checkout is not the pristine pinned serializer preimage.'
}
$tab = [char]9
$expectedScope = @(
    "M$($tab)README.md"
    "M$($tab)scene/resources/resource_format_text.cpp"
    "M$($tab)scene/resources/resource_format_text.h"
    "D$($tab)tests/core/io/test_scenes.cpp"
)
$declaredScope = @(Invoke-EngineGit apply --summary $patch)
if ($declaredScope.Count -ne 1 -or $declaredScope[0].Trim() -cne 'delete mode 100644 tests/core/io/test_scenes.cpp') {
    throw 'The serializer patch declares an unexpected mode or path operation.'
}
Invoke-EngineGit apply --index --check --whitespace=error $patch
Invoke-EngineGit apply --index --whitespace=error $patch

$actualScope = @(Invoke-EngineGit diff --cached --name-status --no-renames --)
if (($actualScope -join [char]10) -cne ($expectedScope -join [char]10) -or
    (Invoke-EngineGit write-tree) -cne $patchedTree -or
    @(Invoke-EngineGit diff --name-only --).Count -ne 0 -or
    @(Invoke-EngineGit ls-files --others --exclude-standard).Count -ne 0) {
    throw 'The serializer patch produced an unexpected engine tree or worktree.'
}
Write-Host "Engine serializer base $baseCommit tree $baseTree"
Write-Host "Engine serializer candidate tree $patchedTree patch SHA-256 $patchHash"
