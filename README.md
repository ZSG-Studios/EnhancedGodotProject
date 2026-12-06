# EnhancedGodotProject — Vulkan-only branch

EnhancedGodotProject (EGP) is a desktop Godot fork with C#/.NET 10, shared native
addons and integration tools. First-party engine, SDK, addon and packaging work
uses the root `xmake.lua` entrypoint. Third-party libraries retain their own build
systems behind pinned xmake adapters.

This guide accompanies the reviewed xmake source selection. [MODULES.md](MODULES.md)
records its exact engine, addon, binding, documentation and website revisions;
the integration Git tree binds the corresponding child gitlinks. Historical refs
and artifact hashes are not replacement commit IDs. GitHub Actions are
intentionally disabled. Hosted CI is not a release requirement and no hosted-CI
result is claimed.

## Build entrypoints

Use the project-pinned xmake 3.1.3 and the matching .NET SDK/package inputs.
Linux requires its native C/C++ toolchain; Windows requires x64 Visual Studio C++
tools and the matching Windows SDK. Python and zstandard support source staging;
CMake/Ninja are vendor backend prerequisites. Sphinx and frozen Jekyll dependencies
are needed only for their explicit documentation/website targets.

A published EGP baseline host used GCC 16.2.1, CMake 4.3.0, Ninja 1.13.2, .NET SDK
10.0.115, Python 3.15.2 and zstandard 0.25.0. These are recorded host versions,
not evidence that another platform or arbitrary toolchain is qualified. Follow
exact source/package pins rather than upgrading dependencies to match examples.

Build an explicit target. The default prints help instead of starting every
expensive build.

| Target | Responsibility |
| --- | --- |
| `egp-editor` | Hash-verified matching editor and GodotSharp bundle; no live installation |
| `egp-engine` | Native Mono editor or explicitly selected Debug/Release template |
| `egp-engine-console` | Matching Windows console launcher |
| `egp-export-plan` / `egp-export-execute` | Receipt-bound Linux/Windows Mono package planning / isolated export |
| `egp-sdk` | Matching managed API assemblies, editor tooling and .NET SDK packages |
| `egp-base` | Required addon profile in an isolated destination |
| `egp-addon-<module>` | One addon and its pinned native dependencies |
| `egp-native-tests` | Socket-free native fixtures |
| `egp-validation` | Explicit validation selection; platform gates still apply |
| `egp-project` | Managed project consumer build |
| `egp-project-import` | Build and import an isolated managed consumer |
| `egp-addon-bindings` | Generate native addon wrappers with the matching editor |
| `egp-sdk-source-generator-tests` | Explicit Linux SDK generator tests |
| `egp-docs` / `egp-website` | Sphinx / frozen Jekyll build; no deployment |

For a qualified source/configuration, build `egp-editor`, then `egp-base` and
`egp-addon-bindings`. The editor target composes the matching native editor and
GodotSharp bundle. A bare native engine binary is insufficient for managed/API
consumers. Use the bundle, SDK and addon-prefix receipts to select physical
matching artifacts; a populated output directory alone is not acceptance.

First-party orchestration must not invoke retired SCons/CMake/Make/Rake graphs.
The .NET compiler and product metadata (`.csproj`, `.props`, `.targets` and pinned
package manifests) remain required; xmake owns their orchestration.

## Templates

`egp_engine_target=editor` is the default. Select `template_debug` with
`-m debug`, or `template_release` with `-m release`. Both template profiles are
Mono builds with tools disabled and separate native output directories.

From the workspace root, with the pinned xmake executable available:

```bash
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export XMAKE_CONFIGDIR="$PWD/.egp-data/cache/xmake/template-release"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/global"
export NUGET_PACKAGES="$PWD/.egp-data/cache/nuget/packages"
xmake f -p linux -a x86_64 -m release --egp_engine_target=template_release --egp_graphics=vulkan --egp_mono=y --egp_generated_root="$PWD/.egp-data/tests/template-release/.egp-data"
xmake build -j2 egp-engine
```

Use separate configuration and output namespaces for each platform/mode. Windows
uses `-p windows -a x64 --egp_graphics=vulkan` and also builds
`egp-engine-console`; its native and console artifacts must share a qualified
producer receipt. Template production does not rebuild or qualify a matching SDK
by itself.

Remote orchestration requires explicit `--egp_remote_ssh_host=<alias-or-DNS-host>`
and `--egp_remote_ssh_config=/absolute/path/to/ssh_config` options. Direct Python
invocation uses `--ssh-host` and `--ssh-config`. Keep user/port/key settings in the
external SSH configuration; strict host-key checking remains enabled. There is
no fallback to a developer's personal host or configuration.

## Receipt-bound Mono export

Configure `--egp_export_request=/absolute/path/request.json`, then run
`xmake build egp-export-plan` before `xmake build egp-export-execute`.
The wrapper `egp-tools/export-test-package.ps1` accepts
`-RequestPath /absolute/path/request.json -Action plan`; execution is explicit.
Import/export execution uses an eligible Linux scratch runner for Linux or
Windows packages, rather than launching a Windows desktop editor.

Every Mono request, including same-platform inputs, requires a hash-pinned
`compatibility_receipt`. It binds the actual editor, matching SDK, template,
profile, source/Mono inputs and native method/type evidence. Matching version
strings or source labels alone do not establish compatibility. Windows requests
also bind the matching console launcher.

Supply a physical project manifest, native platform/mode producer receipts,
genuine mode-matched libraries, the exact offline NuGet package hash manifest and
required redistribution notices. Debug libraries must not be renamed as Release
inputs. Use only an immutable, qualified proof/helper cohort. Export planning,
compilation, package contents and actual packaged runtime are separate checks.

## Generated data and platform boundaries

Keep builds in `.egp-data/build`, dependency/package caches in `.egp-data/cache`,
scratch consumers in `.egp-data/tests` and logs in `.egp-data/logs`. For an isolated
build, `egp_generated_root` names an absolute project `.egp-data` directory;
source paths remain separate. Match the explicit `-o` build directory and keep
configuration, global, temporary and restore state under the generated namespace.
Verify evaluated callback paths before remote addon or SDK operations. No default
target installs into a running game.

Graphical projects use Forward+ (`renderer/rendering_method="forward_plus"`) with
one Vulkan driver (`rendering_device/driver="vulkan"`). Mobile and alternate
graphics backends are unsupported. The common project settings apply to every
platform; redundant platform driver overrides are unnecessary.

Linux and Windows are the only supported platforms and use Vulkan exclusively.
macOS platform support and KosmicKrisp packaging are removed.
Slang will target SPIR-V after the fresh Vulkan baseline is tested.
The headless dummy driver remains available for dedicated servers and fixtures.

Use socket-free checks on a user's Windows desktop, including localhost, unless
a network run is explicitly scheduled. Import and network checks belong on an
eligible isolated runner. Preserve active sessions and immutable loaded binaries;
use verified physical copies for downstream projects. Independent isolated tests
may run alongside builds when actual resources permit. Shared source/output
mutation still has one owner and requires a safe handoff.

## Qualification status

This branch starts from published EGP root `bb4093fee816dbb3a40ac311e843749e6c9212fa`,
engine `8b7ca1e99b3d8c44ef2bed8c79d89f2622452fe7`, and GDE
`2c41e1579d3c66fc29c1e4151a8cc96c5f52ee9c`, with the recorded exact nested pins.
The NRI experiment, caches, generated binaries and reports are discarded.

The Vulkan-only source/configuration changes need fresh Linux and Windows
compile, native validation, presentation/resize/cleanup, matched SDK/addon and
consumer checks. Earlier EGP results document baseline inputs and procedures;
they do not qualify this changed branch.
No new runtime, performance, export or release acceptance is claimed yet.
GitHub Actions remain disabled; no publication or deployment is assigned.

## Source layout and future architecture

`egp-engine` owns engine/editor/SDK source; `egp-gde` owns addons and bindings;
`egp-tools` owns shared integration tools; `egp-project` owns Signal Recovery;
`egp-docs` and `egp-website` own documentation and website source.

The xmake replacement covers the existing engine/SDK/addon profile. A future
built-in-module/ECS/scene architecture is a separate implementation plan. Changing
build entrypoints does not implement or qualify that architecture. Preserve
accepted profiles until a separately qualified replacement exists.
