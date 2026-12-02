#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [Parameter(Mandatory)][string]$ReleaseTemplatePath,
    [string]$ManifestPath = (Join-Path $PSScriptRoot 'test-matrix.json'),
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$project = (Resolve-Path -LiteralPath $ProjectPath).Path
if (!(Test-Path -LiteralPath $project -PathType Container)) { throw 'ProjectPath must identify a project directory.' }
$live = Join-Path $root 'egp-project'
for ($directory = Get-Item -LiteralPath $project; $directory; $directory = $directory.Parent) {
    if ($directory.FullName -eq $live -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Use a physical, isolated copy of the game project for a test export.'
    }
}
$settingsPath = Join-Path $project 'project.godot'
$presetPath = Join-Path $project 'export_presets.cfg'
$stagedManifest = Join-Path $project 'tests/index/test-matrix.json'
$launchScene = 'res://tests/harness/release_test_entry.tscn'
if (!(Test-Path -LiteralPath (Join-Path $project $launchScene.Substring(6)) -PathType Leaf)) {
    throw "Copy the repository's test scenes into the isolated project before exporting. Missing $launchScene"
}
foreach ($path in $settingsPath,$presetPath,$stagedManifest) {
    $file = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
    if ($file -and ($file -isnot [IO.FileInfo] -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
        throw "Expected a physical file at $path"
    }
}
$template = (Resolve-Path -LiteralPath $ReleaseTemplatePath).Path.Replace('\','/')
if (!(Test-Path -LiteralPath $template -PathType Leaf) -or $template -notmatch '\.exe$') {
    throw 'ReleaseTemplatePath must point to the matching Windows x64 Mono Release template executable.'
}
$editor = Join-Path $root 'egp-engine/bin/godot.windows.editor.x86_64.mono.exe'
if (!(Test-Path -LiteralPath $editor -PathType Leaf)) { throw "Matching EGP Mono editor is missing: $editor" }
$runId = [Guid]::NewGuid().ToString('N')
$logDirectory = Join-Path $root ".egp-data/logs/test-package/$runId"
$outputPath = $OutputDirectory ? $OutputDirectory : (Join-Path $root ".egp-data/tests/exported-packages/$runId")
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($outputPath)
if ($output -eq $project -or $output.StartsWith($project + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Place the package outside the source project directory.'
}
if (Test-Path -LiteralPath $output) {
    if (!(Test-Path -LiteralPath $output -PathType Container) -or (Get-ChildItem -LiteralPath $output -Force | Select-Object -First 1)) {
        throw "Choose an empty package output directory: $output"
    }
}
New-Item -ItemType Directory -Path $output,$logDirectory -Force | Out-Null
$roaming = Join-Path $logDirectory 'userdata/roaming'
$local = Join-Path $logDirectory 'userdata/local'
New-Item -ItemType Directory -Path $roaming,$local -Force | Out-Null
Write-Host "Test package logs: $logDirectory"

function Invoke-HeadlessEditor([string]$Stage, [string[]]$Arguments) {
    $info = [Diagnostics.ProcessStartInfo]::new($editor)
    $info.WorkingDirectory = $project
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.Environment['APPDATA'] = $roaming
    $info.Environment['LOCALAPPDATA'] = $local
    $engineLog = Join-Path $logDirectory "$Stage.engine.log"
    foreach ($argument in (@('--headless','--path',$project,'--log-file',$engineLog) + $Arguments)) {
        $info.ArgumentList.Add($argument)
    }
    $process = [Diagnostics.Process]::Start($info)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (!$process.WaitForExit(300000)) {
            $process.Kill($true)
            throw "The isolated editor did not complete $Stage in five minutes. See $logDirectory"
        }
        $consoleLog = Join-Path $logDirectory "$Stage.console.log"
        @($stdout.GetAwaiter().GetResult(),$stderr.GetAwaiter().GetResult()) | Set-Content -LiteralPath $consoleLog -Encoding utf8
        if ($process.ExitCode -ne 0 -or ($Stage -eq 'export' -and (Select-String -LiteralPath $consoleLog,$engineLog -Pattern '^(?:SCRIPT )?ERROR:'))) {
            throw "The isolated editor reported an error during $Stage. See $logDirectory"
        }
    } finally {
        $process.Dispose()
    }
}

$original = @{}
foreach ($path in $settingsPath,$presetPath,$stagedManifest) {
    $original[$path] = [IO.File]::Exists($path) ? [IO.File]::ReadAllBytes($path) : $null
}
$settings = [IO.File]::ReadAllText($settingsPath)
if ($settings -match '(?m)^\s*ReleaseTestEntry\s*=') { throw 'The isolated project already defines the ReleaseTestEntry autoload.' }
$entry = "ReleaseTestEntry=`"*$launchScene`""
$header = [regex]::Match($settings, '(?m)^\[autoload\][\t ]*\r?$')
if ($header.Success) {
    $settings = $settings.Insert($header.Index + $header.Length, "`n$entry")
} else {
    $settings += "`n[autoload]`n`n$entry`n"
}
$package = Join-Path $output 'egp-test.exe'
try {
    [IO.File]::WriteAllText($settingsPath,$settings)
    & (Join-Path $PSScriptRoot 'stage-test-level-index.ps1') -ProjectPath $project -ManifestPath $ManifestPath |
        Format-List | Out-String | Set-Content -LiteralPath (Join-Path $logDirectory 'index-manifest.log')
    @"
[preset.0]
name="EGP Windows Release tests"
platform="Windows Desktop"
runnable=true
dedicated_server=false
custom_features=""
export_filter="all_resources"
include_filter="tests/index/test-matrix.json"
exclude_filter=""
script_export_mode=2

[preset.0.options]
custom_template/release="$template"
debug/export_console_wrapper=2
binary_format/embed_pck=false
binary_format/architecture="x86_64"
application/modify_resources=false
dotnet/include_scripts_content=false
dotnet/embed_build_outputs=false
"@ | Set-Content -LiteralPath $presetPath -Encoding utf8
    & (Join-Path $PSScriptRoot 'initialize-gde-import.ps1') -ProjectPath $project | Set-Content -LiteralPath (Join-Path $logDirectory 'initialize.log')
    Invoke-HeadlessEditor 'import' @('--import')
    Invoke-HeadlessEditor 'export' @('--export-release','EGP Windows Release tests',$package)
} finally {
    foreach ($path in $settingsPath,$presetPath,$stagedManifest) {
        if ($null -eq $original[$path]) { [IO.File]::Delete($path) } else { [IO.File]::WriteAllBytes($path,$original[$path]) }
    }
}

$files = @(Get-ChildItem -LiteralPath $output -Recurse -File)
foreach ($name in 'egp-test.exe','egp-test.console.exe','egp-test.pck','egp-project.dll','GodotSharp.dll','hostfxr.dll') {
    if ($name -cnotin $files.Name) { throw "Export did not package $name. See $logDirectory" }
}
foreach ($extension in Get-ChildItem -LiteralPath (Join-Path $project 'addons') -Recurse -File -Filter '*.gdextension') {
    $slot = Select-String -LiteralPath $extension.FullName -Pattern '^windows\.release\.x86_64\s*=\s*"res://([^\"]+\.dll)"' | Select-Object -First 1
    if (!$slot) { throw "Installed addon has no Windows x64 Release mapping: $($extension.FullName)" }
    $nativeSource = Join-Path $project $slot.Matches[0].Groups[1].Value
    $nativeName = Split-Path -Leaf $nativeSource
    $nativePackage = @($files | Where-Object Name -CEQ $nativeName)
    if ($nativePackage.Count -ne 1 -or (Get-FileHash -LiteralPath $nativePackage[0].FullName).Hash -ne (Get-FileHash -LiteralPath $nativeSource).Hash) {
        throw "Export did not package the matched native DLL $nativeName. See $logDirectory"
    }
}
$inventory = $files | Get-FileHash | Select-Object Hash,Path
$inventory | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $logDirectory 'package-sha256.json') -Encoding utf8
Write-Output (Join-Path $output 'egp-test.console.exe')
