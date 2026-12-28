# Build the EGP editor and .NET SDK

Run these commands from the EnhancedGodotProject workspace root, using the
project-pinned xmake executable and .NET 11.0.101 (runtime 11.0.1; major 11 only). First-party build orchestration
lives in `egp-tools/xmake/managed`; Microsoft .NET remains the compiler and
NuGet SDK/package toolchain. The shipped `.csproj`, `.props`, `.targets` and
IDE interfaces remain product contracts.

## Isolated build

For Linux, select a fresh generated namespace and workspace-local xmake state:

```sh
export EGP_XMAKE="$PWD/.egp-data/cache/xmake/tool/xmake-bundle-v3.1.3.linux.x86_64"
export XMAKE_GLOBALDIR="$PWD/.egp-data/cache/xmake/global"
export XMAKE_CONFIGDIR="$PWD/.egp-data/cache/xmake/mono-sdk"
"$EGP_XMAKE" f -p linux -a x86_64 -m debug -y \
    --egp_generated_root="$PWD/.egp-data/tests/mono-sdk/.egp-data"
"$EGP_XMAKE" -j1 egp-sdk
"$EGP_XMAKE" -j1 egp-editor
```

`egp-sdk` depends on `egp-engine-glue` and the matching `egp-engine` binary.
The managed lane captures that binary by content hash, snapshots managed source
into the selected generated root, generates matching glue with explicit dummy
rendering flags, and builds API assemblies, editor tools, SDK and source-generator
packages. `egp-editor` packages the matching native editor with adjacent
`GodotSharp`. Build the editor bundle directly when both products are needed.

The supported graphics driver is Vulkan with Forward+ on both Linux and Windows.
For Windows, use the isolated pinned Windows xmake executable from an x64 Visual
Studio tools environment, workspace-local config/global directories, and
`-p windows -a x64`; retain the same generated-root and target selection.
Editor import/runtime checks require separate scheduling: headless editor mode
can open debugger and IDE listeners and is disabled by default on the Windows
laptop. These SDK build commands do not establish runtime or GPU acceptance.

## Local packages and identity

Under the selected generated root, managed output is
`build/xmake/<plat>/<arch>/<mode>/managed`. Its `sdk/GodotSharp` contains API
assemblies and tools; `feed` contains local NuGet packages. `sdk-receipt.json`,
`glue-receipt.json` and `editor-input-receipt.json` bind output hashes to the
captured native editor. The packaged editor has its own `bundle-receipt.json`.
Use those receipts for the exact output paths and matching native identity.

`egp-project` builds a scratch consumer using the local feed, a cache isolated by
feed content, and verified restored package hashes. Set `--egp_project` to copy
an authored project into scratch output; its consumer receipt records the exact
built project and runtime output. A changed SDK with the same version requires
a distinct verified package cache. Do not clear global caches or register a
machine-wide NuGet source as part of this build. No target installs into a live
game by default.

## Double precision

Configure `--egp_precision=double` before building both the native editor and
SDK in a separate generated namespace. This selects matching native precision
and the SDK's `GodotFloat64` product property. Do not mix single- and
double-precision editor/API artifacts. The accepted Linux SDK evidence covers
single precision; other configurations require their own qualification.
