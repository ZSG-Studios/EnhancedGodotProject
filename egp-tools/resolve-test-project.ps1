[CmdletBinding()]
param(
    [string]$ProjectPath,
    [switch]$SkipBuild,
    [switch]$NoRestore,
    [switch]$Packaged
)

$ErrorActionPreference = 'Stop'
if ($ProjectPath) {
    (Resolve-Path -LiteralPath $ProjectPath).Path
    return
}

$root = Split-Path -Parent $PSScriptRoot
if (!(Test-Path -LiteralPath (Join-Path $root 'egp-validation/project-overlay/tests') -PathType Container)) {
    throw 'The validation overlay is missing. Restore egp-validation/project-overlay/tests or pass -ProjectPath to a prepared validation project.'
}
if (!$Packaged -and ($SkipBuild -or $NoRestore)) {
    throw 'Pass -ProjectPath to an existing staged project for -SkipBuild or -NoRestore. Automatic staging creates a fresh project.'
}

$stage = Join-Path $PSScriptRoot 'stage-validation-project.ps1'
if ($PSVersionTable.PSVersion -ge [version]'7.2') {
    & $stage -SkipImport:$Packaged
} else {
    $arguments = @('-NoProfile', '-File', $stage)
    if ($Packaged) { $arguments += '-SkipImport' }
    & pwsh @arguments
    if ($LASTEXITCODE) { throw "Validation staging failed (exit $LASTEXITCODE)." }
}
