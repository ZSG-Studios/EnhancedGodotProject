# EGP upstream sync

The engine fork lives in `egp-engine`. Its authoritative upstream is `https://github.com/godotengine/godot.git` on `master`. The checkout currently has an upstream commit as its Git HEAD and carries the EGP changes locally. Use the last applied revision below when checking for new upstream work. A clean status or equality with the cached remote ref is insufficient to establish the applied revision.

## Sync procedure

1. Compare upstream `master` with the last applied revision in a scratch checkout. Review the full patch against the live engine status before applying changes.
2. Preserve the fork changes described in [engine-layout.html](../engine-layout.html). Skip edits confined to removed features, including GDScript, built-in multiplayer and physics backends, OpenGL, and removed platform targets. Review shared-file changes individually for effects on the retained code.
3. Apply clean changes without disturbing existing work. Compare applied paths with upstream blobs, then update this record. Keep blocked changes visible and leave the applied revision at the last revision fully accounted for.
4. Rebuild affected components and run the readiness suite against a [prepared validation project](../egp-validation/README.md). Coordinate with active editor and preview sessions before replacing engine or SDK binaries. Record source application and runtime validation separately.

Preserve the renderer mapping in `egp-engine/xmake.lua`, `egp-engine/xmake` and the shared xmake platform/dependency lanes during each sync. EGP ships Direct3D 12 on Windows, Vulkan on Linux, and Metal on Apple Silicon macOS. Downstream projects should target the native driver for their OS. Compatibility/OpenGL and alternate graphics drivers are outside the EGP support matrix. Headless validation and dedicated servers can use the dummy driver.

## Last applied upstream revision

- Checked and applied on December 2, 2026. Previous base `277de86547d2db2477cf1c3bc4135c801bb064d0`, applied revision `40be60ed71f431c4907e4e3f82607fd2d62f4387`.
- `8b027cc06d` / `71e588df8d` revert the change that stopped clearing the Variant object pointer. `40be60ed71` / `964a323c9b` fix .NET trampoline fallback for legacy classes.
- Applied only `core/variant/variant.cpp` and `modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators/ExtensionMethods.cs`. No upstream changes involved a removed feature. Both applied files matched the upstream Git blob IDs and passed `git diff --check`.
- Isolated verification compiled the changed Variant source as a Windows x64 Mono editor object and passed all 43 managed source-generator tests. Logs are in [build-logs/egp-upstream-40be60ed](build-logs/egp-upstream-40be60ed). The isolated object build disabled AccessKit and D3D12 because their installer dependencies were unavailable in that environment.
- The full editor link, installed SDK refresh, and project readiness run with the resulting binaries are pending. Existing binaries remain available for the ongoing preview. No EGP publishing remote is configured.
