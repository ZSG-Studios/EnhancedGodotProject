# Enhanced Godot Project

<p align="center">
  <img src="editor/icons/Logo.svg" width="283" alt="Enhanced Godot Project">
</p>

EGP is a desktop fork of Godot for C# and .NET 11 only. The supported desktop profile is Windows x64 and Linux x86_64 with Vulkan and Forward+. Dummy rendering is reserved for CPU/headless checks; native D3D12, Metal, OpenGL, mobile and Web are outside this profile.

Frozen qualification uses SDK **11.0.101**, runtime **11.0.1** and managed product target **net11.0**. Production admission requires stable major 11 (SDK >=11.0.101, runtime >=11.0.1), with SDK `latestPatch` and runtime `LatestPatch` policy. There is no fallback to .NET 10. Installed older SDKs used by other projects may coexist. Use matching source/API/SDK/template and package receipts; documentation does not qualify a rebuilt binary.

The native engine xmake graph does not select a .NET SDK or generate managed target frameworks: the matching integration managed lane and `modules/mono` own those operations. The exact shared build-tool contract is recorded in [`xmake/dotnet-contract.json`](xmake/dotnet-contract.json). The formatter validates the selected stable-major-11 SDK and runtime before invoking any managed tool. Set `EGP_DOTNET` to an absolute qualified dotnet host path when selecting an isolated installation.

## EGP 0.1

This repository is the engine and editor of [EnhancedGodotProject](https://github.com/ZSG-Studios/EnhancedGodotProject). Releases, install steps and the full feature list live there; see the [0.1 quick start](https://github.com/ZSG-Studios/EnhancedGodotProject#release-01-quick-start).

What EGP changes in the engine:
- **Rendering:** one shared Vulkan RenderingDevice with Forward+ (including SDFGI) on Windows x64 and Linux x86_64. Dummy rendering is for headless use only.
- **Managed runtime:** CLR 11 / .NET 11 only, with GodotSharp, the editor tooling, source generators and the matching SDK NuGet packages.
- **Removed for this profile:** GDScript, OpenGL/Compatibility, Direct3D 12, Metal, mobile and web platforms, and built-in multiplayer.
- **Build:** xmake (`xmake.lua`, `xmake/`) orchestrated from the integration repository; there is no SCons entrypoint.
- **EGP fixes:**
  - managed strings that start with U+FEFF or U+FFFE now reach native code intact
  - SDFGI falls back to the regular jump flood on devices with small compute workgroups
  - `Godot.Collections.Array` can be disposed repeatedly
  - lifetime, rendering and editor diagnostic repairs

Policies:
- [AI policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/AI-POLICY.md): AI tools may write code and open PRs; every AI-assisted commit must be useful, disclosed and reviewed line by line by a human maintainer.
- [Upstream sync](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/UPSTREAM-SYNC.md): this repository tracks Godot `master` with a 24-hour commit sync, and EGP releases follow Godot releases 1–2 weeks behind.
  A [daily workflow](.github/upstream_sync/README.md) merges upstream `master` into a sync branch and opens a pull request for review, or an issue when the merge conflicts. It never pushes to `main`.
- [Contributing](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/CONTRIBUTING.md).

## Upstream Godot Engine

The following describes upstream history and broader capabilities, not additional EGP platform support.

**[Godot Engine](https://godotengine.org) is a feature-packed, cross-platform
game engine to create 2D and 3D games from a unified interface.** It provides a
comprehensive set of [common tools](https://godotengine.org/features), so that
users can focus on making games without having to reinvent the wheel. Games can
be exported with one click to a number of platforms, including the major desktop
platforms (Linux, macOS, Windows), mobile platforms (Android, iOS), as well as
Web-based platforms and [consoles](https://godotengine.org/consoles).

## Free, open source and community-driven

Godot is completely free and open source under the very permissive [MIT license](https://godotengine.org/license).
No strings attached, no royalties, nothing. The users' games are theirs, down
to the last line of engine code. Godot's development is fully independent and
community-driven, empowering users to help shape their engine to match their
expectations. It is supported by the [Godot Foundation](https://godot.foundation/)
not-for-profit.

Before being open sourced in [February 2014](https://github.com/godotengine/godot/commit/0b806ee0fc9097fa7bda7ac0109191c9c5e0a1ac),
Godot had been developed by [Juan Linietsky](https://github.com/reduz) and
[Ariel Manzur](https://github.com/punto-) for several years as an in-house
engine, used to publish several work-for-hire titles.

![Screenshot of a 3D scene in the Godot Engine editor](https://raw.githubusercontent.com/godotengine/godot-design/master/screenshots/editor_tps_demo_1920x1080.jpg)

## Getting the engine

### Binary downloads

Official binaries for the Godot editor and the export templates can be found
[on the Godot website](https://godotengine.org/download).

### Compiling from source

[See the official docs](https://docs.godotengine.org/en/latest/engine_details/development/compiling)
for compilation instructions for every supported platform.

## Community and contributing

Godot is not only an engine but an ever-growing community of users and engine
developers. The main community channels are listed [on the homepage](https://godotengine.org/community).

The best way to get in touch with the core engine developers is to join the
[Godot Contributors Chat](https://chat.godotengine.org).

To get started contributing to the project, see the [contributing guide](CONTRIBUTING.md).
This document also includes guidelines for reporting bugs.

## Documentation and demos

The official documentation is hosted on [Read the Docs](https://docs.godotengine.org).
It is maintained by the Godot community in its own [GitHub repository](https://github.com/godotengine/godot-docs).

The [class reference](https://docs.godotengine.org/en/latest/classes/)
is also accessible from the Godot editor.

We also maintain official demos in their own [GitHub repository](https://github.com/godotengine/godot-demo-projects)
as well as the [Asset Store](https://store.godotengine.org/).

There are also a number of other
[learning resources](https://docs.godotengine.org/en/latest/community/tutorials.html)
provided by the community, such as text and video tutorials, demos, etc.
Consult the [community channels](https://godotengine.org/community)
for more information.

[![Code Triagers Badge](https://www.codetriage.com/godotengine/godot/badges/users.svg)](https://www.codetriage.com/godotengine/godot)
[![Translate on Weblate](https://hosted.weblate.org/widgets/godot-engine/-/godot/svg-badge.svg)](https://hosted.weblate.org/engage/godot-engine/?utm_source=widget)
