#Requires -Version 7.2
[CmdletBinding()]
param(
    [ValidateSet('base','all')][string]$Profile = 'base',
    [ValidateSet('debug','release')][string]$Configuration = 'debug',
    [ValidateRange(1,32)][int]$Jobs = 4,
    [switch]$ReuseMatchingEngine
)

$ErrorActionPreference = 'Stop'
$root = (Get-Location).Path
$engine = Join-Path $root 'egp-engine'
$gde = Join-Path $root 'egp-gde'
$project = Join-Path $root 'egp-project'
$build = Join-Path $root '.egp-data/build'
$managedConfig = if ($Configuration -eq 'release') { 'Release' } else { 'Debug' }
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'

$modules = @('box2d','box3d','litenet','friflo-ecs','boxln-compat','limboai','opus')
if ($Profile -eq 'all') {
    $modules += @('glaze','fastnoise2')
    $gpuiDir = "$gde/gde-gpui"
    $distFiles = @('gpui.cpp','gpui.h','quickjs/quickjs.c','quickjs/quickjs.h')
    if (!(Test-Path -LiteralPath "$gpuiDir/CMakeLists.txt" -PathType Leaf)) {
        Write-Host 'Skipping GPUI: The separately distributed GPUI module is required at egp-gde/gde-gpui.'
    } else {
        $missing = @($distFiles | Where-Object { !(Test-Path -LiteralPath "$gpuiDir/gpui-kit-cpp-dist/$_" -PathType Leaf) })
        if ($missing) {
            Write-Host "Skipping GPUI: Install the complete gpui-kit-cpp-dist under egp-gde/gde-gpui. Missing $($missing -join ', ')."
        } else {
            $modules += 'gpui'
        }
    }
    $modules += 'duckdb'
}

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE) { throw "$Program returned $LASTEXITCODE" }
}

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$vsRoot = (& $vswhere -latest -products '*' -version '[18.0,19.0)' `
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1)
if ($LASTEXITCODE -or !$vsRoot) { throw 'Visual Studio 2026 with x64 C++ tools is unavailable' }
$vsDevCmd = Join-Path $vsRoot 'Common7/Tools/VsDevCmd.bat'
$environment = & $env:ComSpec /d /c ('call "{0}" -no_logo -arch=x64 -host_arch=x64 >nul && set' -f $vsDevCmd)
if ($LASTEXITCODE) { throw 'Could not initialize the Visual Studio x64 environment' }
foreach ($line in $environment) {
    if ($line -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($Matches[1],$Matches[2],'Process') }
}
$cmakeTools = Join-Path $vsRoot 'Common7/IDE/CommonExtensions/Microsoft/CMake'
$llvm = Join-Path $vsRoot 'VC/Tools/Llvm/x64/bin'
$env:PATH = "$env:ProgramFiles/dotnet;$cmakeTools/CMake/bin;$cmakeTools/Ninja;$llvm;$env:PATH"
if (-not $env:DOTNET_ROOT) { $env:DOTNET_ROOT = Join-Path $env:ProgramFiles 'dotnet' }
$selectedSdkHeader = "$env:WindowsSdkDir/Include/$env:WindowsSDKVersion/ucrt/stddef.h"
if (!(Test-Path -LiteralPath $selectedSdkHeader -PathType Leaf)) {
    $sdkRoot = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10'
    $sdkVersion = Get-ChildItem -LiteralPath "$sdkRoot/Include" -Directory | Where-Object Name -Match '^10\.\d+\.\d+\.\d+$' |
        Sort-Object { [version]$_.Name } -Descending | Where-Object {
            (Test-Path -LiteralPath "$($_.FullName)/ucrt/stddef.h") -and
            (Test-Path -LiteralPath "$sdkRoot/Lib/$($_.Name)/um/x64/kernel32.lib") -and
            (Test-Path -LiteralPath "$sdkRoot/bin/$($_.Name)/x64/rc.exe")
        } | Select-Object -First 1 -ExpandProperty Name
    if (!$sdkVersion) { throw 'No usable x64 Windows SDK was found' }
    $env:WindowsSdkDir = "$sdkRoot\"
    $env:WindowsSDKVersion = "$sdkVersion\"
    $env:INCLUDE = "$env:INCLUDE;$sdkRoot/Include/$sdkVersion/ucrt;$sdkRoot/Include/$sdkVersion/shared;$sdkRoot/Include/$sdkVersion/um;$sdkRoot/Include/$sdkVersion/winrt"
    $env:LIB = "$env:LIB;$sdkRoot/Lib/$sdkVersion/ucrt/x64;$sdkRoot/Lib/$sdkVersion/um/x64"
    $env:PATH = "$sdkRoot/bin/$sdkVersion/x64;$env:PATH"
}
Get-Command rc.exe,python,cmake,ninja,dotnet | Select-Object Name,Source
$msvcCompiler = "$env:VCToolsInstallDir/bin/Hostx64/x64/cl.exe"
if (!(Test-Path -LiteralPath $msvcCompiler -PathType Leaf)) { throw "Visual Studio x64 compiler not found at $msvcCompiler" }
$msvcCompiler = (Resolve-Path -LiteralPath $msvcCompiler).Path
$fastNoiseCompiler = $null
if ($modules -contains 'fastnoise2') {
    $fastNoiseCompiler = (Get-Command clang-cl.exe -CommandType Application).Source
}
$sdks = & dotnet --list-sdks
if ($LASTEXITCODE -or !($sdks -match '^10\.')) { throw 'The .NET 10 SDK is unavailable' }
$sdks
Invoke-Checked cmake @('--version')
Invoke-Checked ninja @('--version')

$editor = Join-Path $engine 'bin/godot.windows.editor.x86_64.mono.console.exe'
$sdk = Join-Path $engine 'bin/GodotNuGetPackages'
if (!$ReuseMatchingEngine) {
    $sconsCache = [IO.Path]::GetFullPath((Join-Path $root '.egp-data/cache/scons'))
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $sconsCache))
    Push-Location $engine
    try {
        Invoke-Checked python @('-m','pip','install','scons','zstandard')
        Invoke-Checked python @('misc/scripts/install_d3d12_sdk_windows.py')
        Invoke-Checked python @('misc/scripts/install_accesskit.py')
        Invoke-Checked python @('-m','SCons','platform=windows','target=editor','arch=x86_64',
            'module_mono_enabled=yes','d3d12=yes','accesskit=yes',"cache_path=$sconsCache","-j$Jobs")
        Invoke-Checked $editor @('--headless','--generate-mono-glue',"$engine/modules/mono/glue")
        Invoke-Checked python @('modules/mono/build_scripts/build_assemblies.py','--godot-output-dir=./bin','--godot-platform=windows')
        New-Item -ItemType Directory -Path $sdk -Force | Out-Null
        Get-ChildItem -LiteralPath "$engine/bin/GodotSharp/Tools/nupkgs" -Filter '*.nupkg' -File | Copy-Item -Destination $sdk
    } finally {
        Pop-Location
    }
}
Get-FileHash -LiteralPath $editor
Get-ChildItem -LiteralPath $sdk -Filter '*.nupkg' -File | Get-FileHash

$preset = "windows-$Configuration"
foreach ($module in $modules) {
    $binaryDir = "$build/gdext/gde-$module/$preset"
    # Keep ordinary Windows modules on MSVC even when LLVM is first on PATH.
    $compiler = if ($module -eq 'fastnoise2') { $fastNoiseCompiler } else { $msvcCompiler }
    $configure = @('--preset',$preset,'-S',"$gde/gde-$module",'-B',$binaryDir,"-DGDE_PROJECT_DIR=$project",
        "-DCMAKE_C_COMPILER:FILEPATH=$compiler","-DCMAKE_CXX_COMPILER:FILEPATH=$compiler")
    Write-Host "gde-$module compiler: $compiler"
    if ($module -eq 'duckdb' -and $env:EGP_DUCKDB_ARCHIVE) { $configure += "-DEGP_DUCKDB_ARCHIVE:FILEPATH=$env:EGP_DUCKDB_ARCHIVE" }
    Invoke-Checked cmake $configure
    Invoke-Checked cmake @('--build',$binaryDir,'--parallel',"$Jobs")
}

$friflo = "$project/addons/gde_friflo_ecs"
Invoke-Checked pwsh @('-NoProfile','-File',"$gde/gde-friflo-ecs/managed/install.ps1",'-Configuration',$managedConfig,
    '-AddonPath',$friflo,'-ArtifactsPath',"$build/managed/gde-friflo-ecs/$Configuration")
Invoke-Checked dotnet @('build',"$gde/gde-friflo-ln-compat/src/FrifloLiteNet.csproj",'-c',$managedConfig,
    '--artifacts-path',"$build/managed/gde-friflo-ln-compat",'--nologo','-p:InstallFrifloAddon=true',
    "-p:GdeProjectDir=$project","-p:FrifloEcsAddonPath=$friflo")
