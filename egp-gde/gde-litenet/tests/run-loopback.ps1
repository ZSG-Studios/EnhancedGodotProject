param([switch]$SkipBuild)
$ErrorActionPreference = 'Stop'
$module = Split-Path -Parent $PSScriptRoot
$workspace = Split-Path -Parent (Split-Path -Parent $module)
$testProject = Join-Path $PSScriptRoot 'loopback'
$installed = Join-Path $workspace 'egp-project/addons/gde_litenet/bin'
$localBin = Join-Path $testProject 'addons/gde_litenet/bin'
$extensionList = Join-Path $testProject '.godot/extension_list.cfg'
$log = Join-Path $workspace '.egp-data/logs/litenet/loopback.log'
$engine = Join-Path $workspace 'egp-engine/bin/godot.windows.editor.x86_64.mono.console.exe'

New-Item -ItemType Directory -Force (Join-Path $localBin 'windows'), (Split-Path -Parent $extensionList), (Split-Path -Parent $log) | Out-Null
Copy-Item -LiteralPath (Join-Path $installed 'gde_litenet.gdextension') $localBin
Copy-Item -LiteralPath (Join-Path $installed 'windows/gde-litenet.windows.template_debug.x86_64.dll') (Join-Path $localBin 'windows')
Set-Content -LiteralPath $extensionList -Value 'res://addons/gde_litenet/bin/gde_litenet.gdextension' -Encoding ascii

if (!$SkipBuild) {
    & dotnet build (Join-Path $testProject 'LiteNetLoopback.csproj') --nologo
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

& $engine --headless --path $testProject --log-file $log --quit-after 3000
$code = $LASTEXITCODE
if ($code -ne 0) { exit $code }
$lines = Get-Content -LiteralPath $log
if (!$($lines -match '^LiteNet loopback: (\d+)/\1 passed$') -or $($lines -match '^(SCRIPT )?ERROR:')) { exit 1 }
