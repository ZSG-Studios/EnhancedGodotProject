#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$RequestPath,
    [ValidateSet('plan','execute')][string]$Action = 'plan',
    [string]$XmakePath
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$request = (Resolve-Path -LiteralPath $RequestPath).Path
if (!$XmakePath) {
    $asset = $IsWindows ? 'xmake-bundle-v3.1.3.win64.exe' : 'xmake-bundle-v3.1.3.linux.x86_64'
    $XmakePath = Join-Path $root ".egp-data/cache/xmake/tool/$asset"
}
if (!(Test-Path -LiteralPath $XmakePath -PathType Leaf)) { throw 'The pinned isolated xmake tool is required.' }
# A Windows execute is admitted by export.py itself (execution_host: managed/runner_eligibility.py), only on a native
# Windows server named in the request; a desktop (NT product type 1) is refused there, so no editor runs on a desktop.
$identity = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($request))).Substring(0,24).ToLowerInvariant()
$scratch = Join-Path $root ".egp-data/tests/export-driver/$identity"
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$packaging = (Join-Path $PSScriptRoot 'xmake/packaging/export.lua').Replace('\','/')
$lua = "set_project(`"EGP receipt export`")`nincludes(`"$packaging`")`n"
$entry = Join-Path $scratch 'xmake.lua'
if (Test-Path $entry) {
    if ([IO.File]::ReadAllText($entry) -ne $lua) { throw 'Existing export driver differs; preserve its evidence.' }
} else { [IO.File]::WriteAllText($entry,$lua,[Text.UTF8Encoding]::new($false)) }
$env:XMAKE_CONFIGDIR = Join-Path $root ".egp-data/cache/xmake/export-$identity"
$env:XMAKE_GLOBALDIR = Join-Path $root '.egp-data/cache/xmake/export-global'
& $XmakePath f -P $scratch -y "--egp_export_request=$request"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $XmakePath build -P $scratch "egp-export-$Action"
exit $LASTEXITCODE
