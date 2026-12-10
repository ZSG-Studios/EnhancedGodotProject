#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$RequestPath,
    [ValidateSet('plan','execute')][string]$Action = 'plan',
    [string]$XmakePath,
    [string]$WorkPath
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$request = (Resolve-Path -LiteralPath $RequestPath).Path
if (!$XmakePath) {
    $asset = $IsWindows ? 'xmake-bundle-v3.1.3.win64.exe' : 'xmake-bundle-v3.1.3.linux.x86_64'
    $XmakePath = Join-Path $root ".egp-data/cache/xmake/tool/$asset"
}
if (!(Test-Path -LiteralPath $XmakePath -PathType Leaf)) { throw 'The pinned isolated xmake tool is required.' }
# A Windows execute is admitted by export_game.py itself (execution_host: managed/runner_eligibility.py), only on the
# Windows server named in the request; a desktop (NT product type 1) is refused there, so no editor runs on a desktop.
# The request is written by xmake/packaging/make_export_request.py.
$identity = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($request))).Substring(0,24).ToLowerInvariant()
$scratch = Join-Path $root ".egp-data/tests/export-driver/$identity"
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$packaging = (Join-Path $PSScriptRoot 'xmake/packaging/export_game.lua').Replace('\','/')
$lua = "set_project(`"EGP receipt export`")`nincludes(`"$packaging`")`n"
$entry = Join-Path $scratch 'xmake.lua'
if (Test-Path $entry) {
    if ([IO.File]::ReadAllText($entry) -ne $lua) { throw 'Existing export driver differs; preserve its evidence.' }
} else { [IO.File]::WriteAllText($entry,$lua,[Text.UTF8Encoding]::new($false)) }
$env:XMAKE_CONFIGDIR = Join-Path $root ".egp-data/cache/xmake/export-$identity"
$env:XMAKE_GLOBALDIR = Join-Path $root '.egp-data/cache/xmake/export-global'
if (!$WorkPath) { $WorkPath = Join-Path $root ".egp-data/tests/exported-games/$identity" }
$work = [IO.Path]::GetFullPath($WorkPath)
& $XmakePath f -P $scratch -y "--egp_export_request=$request" "--egp_export_work=$work"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $XmakePath build -P $scratch "egp-export-$Action"
exit $LASTEXITCODE
