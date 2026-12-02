# Enhanced Godot Project

Enhanced Godot Project is a Windows-first Godot 4.8 Mono workspace with a C# game project, the playable Signal Recovery demo, and a separate validation project. The base integrates Box2D and Box3D physics, Friflo ECS, LiteNet transport and replication, LimboAI, and Opus. Glaze, FastNoise2, GPUI, and DuckDB are optional.

Signal Recovery is the game project entry scene. The [validation project guide](egp-validation/README.md) covers the separate test overlay and headless checks.

See the [workspace module registry](MODULES.md) for the engine, documentation, and website source forks, as well as exact public dependency pins. See the [game project guide](egp-project/README.md) for scenes and readiness checks, and the [GDExtension guide](https://github.com/ZSG-Studios/EGP-GDE/tree/master) for the addon build layout.

## Source boundaries

| Area | Owner in this workspace |
| --- | --- |
| Engine, editor, and .NET SDK | The Enhanced Godot engine fork |
| Gameplay state | Friflo ECS and the game project |
| Godot physics registration, native adapters, and C# physics bindings | `gde-box2d` and `gde-box3d` |
| Transport, entity replication, and physics rollback | `gde-litenet`, `gde-friflo-ln-compat`, and `gde-boxln-compat` |
| Optional bindings and game-facing APIs | Their EGP-owned GDExtension modules |

Vendor libraries use exact upstream commits where the code is clean. EGP-owned compatibility code and binding inputs live with the relevant extensions. If an upstream change is unavoidable, the intended build applies the smallest reviewed patch to disposable source. The [registry](MODULES.md) identifies the older comparison branches and current activation status.

Development takes place on the `master` branch across the workspace and the EGP forks.

EGP tools and GDExtensions target the matching EGP engine and .NET SDK. Stock Godot falls outside the supported build and test matrix. The component licenses permit downstream adaptation.

## Build inputs

A Windows build needs .NET 10, an x64 Visual Studio Developer Command Prompt, Python with SCons and zstandard, CMake, and Ninja. The project expects the modified Godot 4.8 Mono editor and its matching NuGet packages under egp-engine/bin, and the EGP-GDE source under egp-gde. EGP-GDE owns the nested [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP), a fork of [godotengine/godot-cpp](https://github.com/godotengine/godot-cpp), and the upstream vendor submodules. The [dependency inventory](DEPENDENCIES.md) records the starting revisions. A fresh clone needs the recursive submodules and a build of the matching editor and SDK before it can run readiness.

On Windows x64, opt in to DuckDB with `egp-tools\build-gdext.bat duckdb debug` from the x64 Visual Studio Developer Command Prompt. The [DuckDB module guide](https://github.com/ZSG-Studios/EGP-GDE/tree/master/gde-duckdb) covers Release, the checksum-verified offline SDK, and the standalone Godot .NET fixture.

Use `egp-tools\build-gdext.bat all debug` to build the base addons plus Glaze, FastNoise2, and DuckDB from a public clone. The selector also builds GPUI when the separately distributed module and complete `gpui-kit-cpp-dist` are installed under `egp-gde/gde-gpui`. Otherwise it reports why it skipped GPUI. Selecting `gpui` directly requires both inputs.

Initialize the engine, GDExtension source, and nested vendor pins from the root repository.

~~~sh
git clone --recurse-submodules=egp-engine --recurse-submodules=egp-gde https://github.com/ZSG-Studios/EnhancedGodotProject.git
~~~

For an existing clone, the bootstrap initializes the base submodules and their nested dependencies. Use `-IncludeReference` to include the documentation and website submodules.

```powershell
.\egp-tools\bootstrap-public.ps1 -Plan
.\egp-tools\bootstrap-public.ps1 -AvailableOnly
.\egp-tools\bootstrap-public.ps1 -AvailableOnly -IncludeReference
```

Add `-IncludeReference` for the official documentation and website source forks. The bootstrap checks out exact commits and stops if an existing checkout differs from its pin.

Run PowerShell from the x64 Visual Studio Developer Command Prompt. Use the [EGP-Engine build notes](https://github.com/ZSG-Studios/EGP-Engine/blob/master/README.md#windows-mono-build) for its Windows dependencies. A first build needs access to the engine dependency downloads and to the NuGet packages. Set `DOTNET_ROOT` to your .NET installation directory if it differs from the default below, and check that `dotnet --list-sdks` lists a 10.0 SDK.

From the workspace root, install the D3D12 and AccessKit inputs and build the editor and SDK.

```powershell
Push-Location .\egp-engine
python -m pip install scons zstandard
python misc/scripts/install_d3d12_sdk_windows.py
python misc/scripts/install_accesskit.py
Pop-Location

.\egp-tools\build-editor.bat d3d12=yes accesskit=yes
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --generate-mono-glue .\egp-engine\modules\mono\glue
# Give the .NET 10 CLI priority over standalone MSBuild.
$env:DOTNET_ROOT = Join-Path $env:ProgramFiles 'dotnet'
$env:PATH = "$env:DOTNET_ROOT;$env:PATH"
dotnet --list-sdks
.\egp-tools\build-glue.bat
New-Item -ItemType Directory -Force .\egp-engine\bin\GodotNuGetPackages | Out-Null
Copy-Item .\egp-engine\bin\GodotSharp\Tools\nupkgs\*.nupkg .\egp-engine\bin\GodotNuGetPackages\
```

Build the base extensions, import the game project to register the extensions, and run readiness.

```powershell
.\egp-tools\build-gdext.bat base debug
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path .\egp-project --import
.\egp-tools\run-readiness.ps1
```

### Windows SDK detection

If the Visual Studio developer prompt misses the SDK even though it is installed, set the SDK environment in that same prompt. The fresh Windows build used SDK `10.0.28000.0`. Choose an installed version with x64 libraries and tools on your machine.

```powershell
$sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10'
$version = '10.0.28000.0'
$include = Join-Path $sdk "Include\$version"
$lib = Join-Path $sdk "Lib\$version"
$tools = Join-Path $sdk "bin\$version\x64"
if (!(Test-Path "$include\um\Windows.h") -or !(Test-Path "$lib\um\x64\kernel32.lib") -or
    !(Test-Path "$tools\rc.exe")) { throw "Select an installed Windows SDK with x64 tools." }
$env:WindowsSdkDir = "$sdk\"
$env:WindowsSDKVersion = "$version\"
$env:INCLUDE = "$env:INCLUDE;$include\ucrt;$include\shared;$include\um;$include\winrt"
$env:LIB = "$env:LIB;$lib\ucrt\x64;$lib\um\x64"
$env:PATH = "$tools;$env:PATH"
```

## Verification and published scope

The matching Windows engine and native build inputs passed 162 checks across all eight readiness scenes in isolated validation. A recursive clone reconstructs the pinned source workspace. Full build verification used isolated Windows staging with the matching editor and SDK.

The publication contains source, license and attribution files, and build inputs. Private or paid asset packs, prebuilts, installed binaries, caches, archives, logs, and local test output are outside the public repository. The official website fork preserves the website source without a deployment.

## License

[MIT](LICENSE) covers first-party Enhanced Godot Project code. Third-party code, artwork, and other material retain their original licenses. See the component notices and license files, including the [Opus notice](https://github.com/ZSG-Studios/EGP-GDE/blob/master/gde-opus/NOTICE.md), the [LiteNet addon licenses](egp-project/addons/gde_litenet/licenses), the [LimboAI notices](third-party/limboai), and the [Friflo demo license](egp-validation/project-overlay/demos/friflo_ecs/LICENSE). External dependencies are covered by their own upstream licenses.

## Generated workspace data

Scripts store readiness and test logs under `.egp-data/logs`, binding-generator scratch projects under `.egp-data/tests`, and the editor build cache under `.egp-data/cache`. Git ignores the entire `.egp-data` tree. The editor, SDK, and installed runtime addons use the paths in the project guide.

Run `egp-tools/archive-generated-data.ps1` to preview a reversible move of recognized legacy outputs. Add `-Apply` to archive them. The command prints a restore command when it moves files.
