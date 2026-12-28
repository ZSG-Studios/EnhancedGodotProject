#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Debug', 'Release')][string]$Configuration,
    [Parameter(Mandatory)][string]$AddonPath,
    [string]$ArtifactsPath = (Join-Path $PSScriptRoot '../../../.egp-data/build/managed/gde-friflo-ecs')
)

$ErrorActionPreference = 'Stop'
$upstream = Join-Path (Split-Path -Parent $PSScriptRoot) 'Friflo.Engine.ECS'
$url = 'https://github.com/friflo/Friflo.Engine.ECS.git'
$revision = '3929d8ea29c1f80baa48fc21866969a198f321c9'
$git = Get-Command git -CommandType Application | Select-Object -First 1
$actual = & $git.Source -C $upstream rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $actual -cne $revision) { throw "Expected Friflo.Engine.ECS at $revision." }
$remote = & $git.Source -C $upstream remote get-url origin
if ($LASTEXITCODE -ne 0 -or $remote -cne $url) { throw "Expected the direct upstream origin $url." }
$changes = & $git.Source -C $upstream status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Expected a pristine Friflo.Engine.ECS checkout.' }

$artifacts = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ArtifactsPath)
$addon = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($AddonPath)
$checkout = [IO.Path]::GetFullPath($upstream)
foreach ($path in $artifacts, $addon) {
    if ($path -eq $checkout -or $path.StartsWith($checkout + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Build and install outside the pristine Friflo.Engine.ECS checkout.'
    }
}
$run = Join-Path $artifacts ([Guid]::NewGuid().ToString('N'))
$upstreamOutput = Join-Path $run 'upstream'
$adapterOutput = Join-Path $run 'adapter'
$dotnet = Get-Command dotnet -CommandType Application | Select-Object -First 1
$sdkVersion = & $dotnet.Source --version
if ($LASTEXITCODE -ne 0 -or $sdkVersion -cne '11.0.101') { throw 'The Friflo installer requires the qualified .NET 11 SDK.' }
$restore = @()
if (!$env:NUGET_PACKAGES) {
    $packageCache = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../.egp-data/build/managed/gde-friflo-ecs/packages'))
    $restore = @("-p:RestorePackagesPath=$packageCache")
}

& $dotnet.Source publish (Join-Path $upstream 'src/ECS/Friflo.Engine.ECS.csproj') -c $Configuration -f net11.0 `
    -p:TargetFrameworks=net11.0 -p:ContinuousIntegrationBuild=true `
    --artifacts-path (Join-Path $run 'msbuild-upstream') -o $upstreamOutput --nologo @restore
if ($LASTEXITCODE -ne 0) { throw 'Friflo.Engine.ECS publish failed.' }

$names = @('Friflo.Engine.ECS.dll', 'Friflo.Json.Burst.dll', 'Friflo.Json.Fliox.dll', 'Friflo.Json.Fliox.Annotation.dll')
$actualNames = @(Get-ChildItem -LiteralPath $upstreamOutput -Filter '*.dll' -File | ForEach-Object Name)
if (Compare-Object $names $actualNames -CaseSensitive) { throw 'Unexpected Friflo ECS runtime assembly set.' }
$ecsAssembly = Join-Path $upstreamOutput 'Friflo.Engine.ECS.dll'
& $dotnet.Source build (Join-Path $PSScriptRoot 'GodotFrifloEcs.csproj') -c $Configuration `
    "-p:FrifloEcsAssemblyPath=$ecsAssembly" --artifacts-path (Join-Path $run 'msbuild-adapter') -o $adapterOutput --nologo @restore
if ($LASTEXITCODE -ne 0) { throw 'GodotFrifloEcs adapter build failed.' }

$dependencies = Get-Content -LiteralPath (Join-Path $upstreamOutput 'Friflo.Engine.ECS.deps.json') -Raw | ConvertFrom-Json -AsHashtable
$packages = @($dependencies.libraries.Keys | Where-Object { $_ -like 'Friflo.Json.*/*' } | Sort-Object)
$expected = @('Friflo.Json.Burst/1.0.4', 'Friflo.Json.Fliox/1.0.4', 'Friflo.Json.Fliox.Annotation/1.0.4')
if (Compare-Object $expected $packages -CaseSensitive) { throw 'Unexpected Friflo.Json dependency versions.' }
$assemblies = @($names | ForEach-Object { Join-Path $upstreamOutput $_ })
$assemblies += Join-Path $adapterOutput 'GodotFrifloEcs.dll'
$metadata = [ordered]@{
    version = 1
    upstream = $url
    revision = $revision
    framework = 'net11.0'
    configuration = $Configuration
    assemblies = @($assemblies | ForEach-Object {
        [ordered]@{
            file = [IO.Path]::GetFileName($_)
            identity = [Reflection.AssemblyName]::GetAssemblyName($_).FullName
            sha256 = (Get-FileHash -LiteralPath $_).Hash
        }
    })
    runtimePackages = @($packages | ForEach-Object {
        [ordered]@{ idAndVersion = $_; nugetSha512 = $dependencies.libraries[$_].sha512 }
    })
}
$managed = Join-Path $addon 'managed'
New-Item -ItemType Directory -Path $managed -Force | Out-Null
Copy-Item -LiteralPath $assemblies -Destination $managed -Force
Copy-Item -LiteralPath (Join-Path $upstream 'LICENSE') -Destination (Join-Path $managed 'Friflo.Engine.ECS.LICENSE.txt') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'NOTICE.txt') -Destination $managed -Force
$metadata | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $managed 'friflo-provenance.json') -Encoding utf8
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'FrifloEcs.References.props') -Destination $addon -Force
Write-Output (Join-Path $managed 'friflo-provenance.json')
