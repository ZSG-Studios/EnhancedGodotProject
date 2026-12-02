# Enhanced Godot Project

This repository contains the C# game project, demo and readiness scenes, and source for several integration extensions. See [the project guide](egodot-project/README.md) for the component map and runtime checks and [the extension guide](godot-gdext/README.md) for the native build layout. Component licenses and notices are included with the corresponding source.

## Build inputs

A Windows build needs .NET 10, an x64 Visual Studio Developer Command Prompt, Python with SCons, CMake, and Ninja. The project expects the modified Godot 4.8 Mono editor and its matching NuGet packages under egodot/bin, along with the corresponding godot-cpp and native addon sources at the locations listed in the project guide. The [dependency inventory](DEPENDENCIES.md) records the starting revisions. Matching published fork commits for the modified components are pending. A fresh clone cannot build or run readiness until those sources are provided.

When the matching sources are available, build the fork editor and the managed SDK with the scripts under tools. Follow the project guide to build the base extensions, import the project, then run tools/run-readiness.ps1.

The source snapshot excludes asset packs, prebuilts, editor and import caches, and local test output.
