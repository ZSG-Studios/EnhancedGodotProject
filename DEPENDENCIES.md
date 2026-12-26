# Dependencies and source identity

This document separates historical source pins and staging observations from the current reviewed source registry and verified local artifacts. [MODULES.md](MODULES.md) explains how to resolve current gitlinks and records earlier selections. GitHub Actions are intentionally disabled. Hosted CI is neither required nor claimed.

## Historical staging bases

The table preserves the original staging observations and upstream credit. Its status column describes that historical snapshot, not current worktree cleanliness or a qualified release. Both physics wrappers started from the Godot Box2D wrapper. The canonical binding checkout is `egp-gde/godot-cpp`.

| Workspace path | Base revision | Upstream | Status recorded at staging |
| --- | --- | --- | --- |
| egp-engine | 277de86547d2db2477cf1c3bc4135c801bb064d0 | https://github.com/godotengine/godot | Local changes |
| egp-gde/godot-cpp | 327ba4aadfd28837d46d7524e8e69283b9af0c62 | https://github.com/godotengine/godot-cpp | Local changes |
| egp-gde/gde-box2d | c5f55cb7dbc7362cb1941526a7d82b596cbb9b67 | https://github.com/erincatto/godot-box2d | Local changes |
| egp-gde/gde-box2d/box2d | a394b5b698e40bdd3e14f005018deb44d7630f6c | https://github.com/erincatto/box2d | Clean locally |
| egp-gde/gde-box3d | c5f55cb7dbc7362cb1941526a7d82b596cbb9b67 | https://github.com/erincatto/godot-box2d | Local changes |
| egp-gde/gde-box3d/box3d | c49bcc63b0a4adabab43042cdcafd6cf9d5cedf3 | https://github.com/erincatto/box3d | Unmodified upstream checkout; the EGP changes are in `egp-gde/gde-box3d` around it |
| egp-gde/gde-limboai/limboai | 267f061c97f3a3f49115fbac24847cf0323ffef1 | https://github.com/limbonaut/limboai | Unmodified upstream checkout; the EGP build files and bindings are in `egp-gde/gde-limboai` around it |
| egp-gde/gde-friflo-ecs/Friflo.Engine.ECS | 3929d8ea29c1f80baa48fc21866969a198f321c9 | https://github.com/friflo/Friflo.Engine.ECS | Clean locally |
| egp-gde/gde-litenet/LiteNetLib | f5a2ed752597b45e16e4afc575a98d331dfbbe2f | https://github.com/RevenantX/LiteNetLib | Clean locally |
| egp-gde/gde-litenet/LiteEntitySystem | 81d047aaa7c379983564cec9d07d435b54fb282b | https://github.com/RevenantX/LiteEntitySystem | Clean locally |
| egp-gde/gde-opus/opus | 20d68ddd27e124a046f77b27c9cc7b97e9605044 | https://github.com/xiph/opus | Clean locally |
| egp-gde/gde-glaze/glaze | bc55f19d8d55a62b7d491eb3cb79e8de63970f5f | https://github.com/stephenberry/glaze | Clean locally |
| egp-gde/gde-fastnoise2/FastNoise2 | c35d6041ce7efc05bc84e26d762f6a38d2dcc71e | https://github.com/Auburn/FastNoise2 | Clean locally |

## xmake and pinned dependencies

Published advisories that match a pinned dependency, and the known limits of this release, are listed in [SECURITY-ADVISORIES.md](SECURITY-ADVISORIES.md).

First-party engine, GodotSharp SDK, EGP-CPP, addons, consumers and packaging use the root `xmake.lua` graph. Select explicit targets such as `egp-editor`, `egp-base` and `egp-addon-bindings`; see [README.md](README.md). Retired first-party SCons/CMake/Make/Rake orchestration is excluded. The .NET compiler and product metadata remain required behind xmake.

Genuine third-party libraries retain their own build files and exact pins behind xmake adapters. CMake/Ninja are vendor backends. FastNoise2 retains [FastSIMD](https://github.com/Auburn/FastSIMD/tree/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a) at `f7e9ce6fca475731c0a3c115ec29dcfd36886b2a`; the vendor build extracts that exact source itself from a hash-pinned commit archive and never downloads during a build. `runner.py fastnoise2 --fetch-dependencies` is the one command that downloads the archive; see the [vendor notes](egp-tools/xmake/dependencies/README.md#fastsimd-acquisition).

[EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP) preserves its [godotengine/godot-cpp upstream](https://github.com/godotengine/godot-cpp). Its historical published GDE pin is `327ba4aadfd28837d46d7524e8e69283b9af0c62`; the xmake migration introduced reviewed EGP-CPP commit `fdc751a87d4741e35b6fdaeda116f18f0ec0d5b1`; the current selected source commit is recorded in MODULES.md. The matching editor generates the API consumed by bindings; a historical commit alone does not establish a new editor/API relation.

## LiteNetLib package and source

The tested managed runtime uses NuGet LiteNetLib **2.1.5**, whose recorded source is `aa6d03e548b8d23308905431be6f2273a5c0f363`, also the recovered published GDE gitlink. Retain that tested package/pin and matching notices. The preserved local reference checkout `f5a2ed752597b45e16e4afc575a98d331dfbbe2f` is seventeen commits ahead and was not used to build that accepted NuGet runtime. No reset or dependency upgrade is implied.

Opus is pinned to exact upstream commit `02ba31e11009478dfde4a0604f2e56a8cefd7548`. Its qualified input policy distinguishes the preserved working-byte tree, canonical Git blob tree and upstream-attribute checkout representation. EOL-only qualification does not authorize arbitrary whitespace/content changes, extra files or pin upgrades.

The same policy applies to FastNoise2 `c35d6041ce7efc05bc84e26d762f6a38d2dcc71e`.
Earlier builds also qualified Box2D `1b7aa84014e40caeb90cd80523d08f1473a2ebbc`
and Box3D `804557eb957ae77454c33f09b34a23bd4ffb0708`. The Jolt build requires
neither checkout. A reviewed pin update
records new hashes, computed the same way from the new commit. Qualification accepts only the listed complete
raw identities; it does not normalize arbitrary input text.

## Jolt Physics

Both physics servers use the engine vendor tree. The managed `gde-joltln-compat` addon uses the matching engine API and the LiteNet integration. For offline restore, provide the matching GodotSharp and Godot.SourceGenerators packages, LiteNetLib 2.1.5, LiteEntitySystem 1.3.0 and their transitive dependencies in the local feeds.

Jolt Physics is vendored in `egp-engine/thirdparty/jolt_physics` at upstream commit `9ef191427303adda58f500b016ff8f4874e85556` (5.7.0+git), with EGP patches listed in `thirdparty/README.md`. It is built with `JPH_CROSS_PLATFORM_DETERMINISTIC`, `JPH_USE_SSE4_1` and `JPH_USE_SSE4_2`. Scope of that define: the same Jolt source, patches, defines and EGP compiler flags (no FMA, GCC `-ffp-contract=off`, MSVC `/fp:precise`), with the same physics calls made in the same order and with the same inputs, give the same Jolt simulation state on x86-64 Linux and x86-64 Windows. It does not cover different Jolt versions or defines, other architectures, Godot-side code outside Jolt, or the order of query results, listener callbacks and active-body lists. Upstream verifies the mode on AVX2 builds, not on EGP's SSE4.2 build; EGP claims it only after its own Linux-against-Windows state-hash gate passes.

## Local evidence and publication refs

[README.md](README.md) describes how local xmake builds and the editor, SDK, template, package, GPU and portable-proof checks are run; it does not contain their results. Named receipts bind exact source/configuration/dependencies and artifact hashes. These hashes are not Git commit IDs, and local passes do not qualify arbitrary inputs or broader gameplay.

[MODULES.md](MODULES.md) records the exact current selected commits and preserves recovered historical integration pins. Upstream engine content base `277de86547d2db2477cf1c3bc4135c801bb064d0` is a verified ancestor of fork baseline `cab6a34bc964c8a02826ebb274bcae42e46f0513`. Migration engine commit `8b7ca1e99b3d8c44ef2bed8c79d89f2622452fe7` preserves that fork baseline as its sole parent; the old integration engine pin is a separate historical identity. This does not reconstruct missing original workspace metadata or assert the original root/GDE parent. Current selected engine and CPP commits contain genuine official history through
`1d0a6fe97e8e19781f4915dafa6f745f795ce73e` and
`7d69bf214ce5f4bd2a75ce9047f606bdd536e679`, respectively. New source acceptance
and previously qualified artifact cohorts remain separate. Root/nested gitlinks bind genuine child commits; preserve unchanged verified vendor pins, licenses and upstream attribution. GitHub Actions remain disabled; no hosted execution, website deployment or live project activation is implied by source publication.
