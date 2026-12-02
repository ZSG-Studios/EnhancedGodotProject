# Enhanced Godot Project

Enhanced Godot Project is a Windows-first Godot 4.8 Mono workspace with a C# game project, a playable preview, and headless readiness scenes. The base integrates Box2D and Box3D physics, Friflo ECS, LiteNet transport and replication, LimboAI, and Opus. Glaze, FastNoise2, and GPUI are optional.

See the [workspace module registry](MODULES.md) for the engine, documentation, and website source forks, as well as exact public dependency pins. See the [game project guide](egodot-project/README.md) for scenes and readiness checks, and the [GDExtension guide](https://github.com/ZSG-Studios/EGP-GDE/tree/master) for the addon build layout.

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

A Windows build needs .NET 10, an x64 Visual Studio Developer Command Prompt, Python with SCons, CMake, and Ninja. The project expects the modified Godot 4.8 Mono editor and its matching NuGet packages under egodot/bin, and the EGP-GDE source under godot-gdext. EGP-GDE owns the nested [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP), a fork of [godotengine/godot-cpp](https://github.com/godotengine/godot-cpp), and the upstream vendor submodules. The [dependency inventory](DEPENDENCIES.md) records the starting revisions. A fresh clone needs the recursive submodules and a build of the matching editor and SDK before it can run readiness.

Initialize the engine, GDExtension source, and nested vendor pins from the root repository.

~~~sh
git clone --recurse-submodules https://github.com/ZSG-Studios/EnhancedGodotProject.git
~~~

For an existing clone, run `git submodule update --init --recursive`. The PowerShell bootstrap also supports optional documentation and website reference checkouts.

```powershell
.\tools\bootstrap-public.ps1 -Plan
.\tools\bootstrap-public.ps1 -AvailableOnly
.\tools\bootstrap-public.ps1 -AvailableOnly -IncludeReference
```

Add `-IncludeReference` for the official documentation and website source forks. The bootstrap checks out exact commits and stops if an existing checkout differs from its pin.

Run PowerShell from the x64 Visual Studio Developer Command Prompt. Use the [EGP-Engine build notes](https://github.com/ZSG-Studios/EGP-Engine/blob/master/README.md#windows-mono-build) for its Windows dependencies. A first build needs access to the engine dependency downloads and to the NuGet packages.

From the workspace root, install the D3D12 and AccessKit inputs and build the editor and SDK.

```powershell
Push-Location .\egodot
python -m pip install scons
python misc/scripts/install_d3d12_sdk_windows.py
python misc/scripts/install_accesskit.py
Pop-Location

.\tools\build-editor.bat d3d12=yes accesskit=yes
.\egodot\bin\godot.windows.editor.x86_64.mono.console.exe --headless --generate-mono-glue .\egodot\modules\mono\glue
.\tools\build-glue.bat
New-Item -ItemType Directory -Force .\egodot\bin\GodotNuGetPackages | Out-Null
Copy-Item .\egodot\bin\GodotSharp\Tools\nupkgs\*.nupkg .\egodot\bin\GodotNuGetPackages\
```

Build the base extensions, import the game project to register the extensions, and run readiness.

```powershell
.\tools\build-gdext.bat base debug
.\egodot\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path .\egodot-project --import
.\tools\run-readiness.ps1
```

## Verification and published scope

The matching Windows engine and native build inputs passed 162 checks across all eight readiness scenes in isolated validation. A recursive clone reconstructs the pinned source workspace. Full build verification used isolated Windows staging with the matching editor and SDK.

The publication contains source, license and attribution files, and build inputs. Private or paid asset packs, prebuilts, installed binaries, caches, archives, logs, and local test output are outside the public repository. The official website fork preserves the website source without a deployment.

## License

[MIT](LICENSE) covers first-party Enhanced Godot Project code. Third-party code, artwork, and other material retain their original licenses. See the component notices and license files, including the [Opus notice](https://github.com/ZSG-Studios/EGP-GDE/blob/master/gde-opus/NOTICE.md), the [LiteNet addon licenses](egodot-project/addons/gde_litenet/licenses), the [LimboAI notices](third-party/limboai), and the [Friflo demo license](egodot-project/demos/friflo_ecs/LICENSE). External dependencies are covered by their own upstream licenses.

## Generated workspace data

Scripts store readiness and test logs under `.egp-data/logs`, binding-generator scratch projects under `.egp-data/tests`, and the editor build cache under `.egp-data/cache`. Git ignores the entire `.egp-data` tree. The editor, SDK, and installed runtime addons use the paths in the project guide.

Run `tools/archive-generated-data.ps1` to preview a reversible move of recognized legacy outputs. Add `-Apply` to archive them. The command prints a restore command when it moves files.
