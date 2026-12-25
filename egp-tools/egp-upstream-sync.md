# EGP upstream sync

The sync commitments are in [UPSTREAM-SYNC.md](../UPSTREAM-SYNC.md): Godot `master` commits are synced within 24 hours, and EGP releases follow Godot releases 1–2 weeks behind. This page describes the engine merge procedure.

The engine fork lives in `egp-engine`. Its authoritative upstream is `https://github.com/godotengine/godot.git` on `master`. EGP main selects the merged Vulkan-only source with explicit EGP commits. The record below describes an earlier upstream-sync checkpoint; compare the current engine ancestry and source before selecting new upstream work. A clean status or equality with the cached remote ref is insufficient to establish the applied revision.

## Sync procedure

1. Compare upstream `master` with the last applied revision in a scratch checkout. Review the full patch against the live engine status before applying changes.
2. Preserve the fork changes described in [engine-layout.html](../engine-layout.html). Skip edits confined to removed features, including GDScript, built-in multiplayer and physics backends, OpenGL, and removed platform targets. Review shared-file changes individually for effects on the retained code.
3. Apply clean changes without disturbing existing work. Compare applied paths with upstream blobs, then update this record. Keep blocked changes visible and leave the applied revision at the last revision fully accounted for.
4. Rebuild affected components and run the readiness suite against a [prepared validation project](../egp-validation/README.md). Coordinate with active editor and preview sessions before replacing engine or SDK binaries. Record source application and runtime validation separately.

Preserve the renderer mapping in `egp-engine/xmake.lua`, `egp-engine/xmake` and the shared xmake platform/dependency lanes during each sync. This checkout supports Linux x86_64 and Windows x64, both using the common Vulkan driver and Forward+. macOS support is removed. Native D3D12, Metal, NRI, Compatibility/OpenGL and alternate rendering backends are outside the support matrix. Headless validation and dedicated servers can use the dummy driver.

## Historical upstream-sync checkpoint

This historical source/validation record does not establish current checkout or artifact readiness.

- December 24, 2026: engine, addons, bindings and documentation. Nothing here has been compiled, tested or gated yet.
  - Engine: Godot `master` through `1d0a6fe97e8e19781f4915dafa6f745f795ce73e` as a true merge (`226c5558`, parents `b7b32fee` and `1d0a6fe9`), previous base `b05456ca`; 675 upstream commits. Files EGP removed stay removed. `version.py` and the C# package versions stay at 4.8, while upstream is 4.9-dev. OpenXR moves to 1.1.65 and `r128` to 1.6.3. The merge commit message lists the rest.
  - Vendored engine files: `engine-modules.json` and the engine rows of `inventory.json` are refreshed at `226c5558`. 99 recorded files changed, 6 were added and 2 are gone. Of these, 12 come from this merge; the others were already out of date at `b7b32fee`. Every file of the eight affected libraries (doctest, graphite, harfbuzz, misc, openxr, tinyexr, ufbx, vhacd) was rebuilt from Godot's version plus EGP's recorded patches and matched the committed bytes. V-HACD patches 0010 and 0011 (`e14a3550`, `47298fc7`) still need a row in `thirdparty/README.md`.
  - EGP-CPP: godot-cpp `master` through `7d69bf214ce5f4bd2a75ce9047f606bdd536e679` as a true merge (`8d1af3a2`, parents `e2f03e0e` and `7d69bf21`), previous base `8f5fd84d`. No conflict. One upstream commit: the 4.8 API reference changes its label from rc2 to stable.
  - EGP-Docs: godot-docs `master` through `a272665d44635ec24da0d73835198b3273c58053` as a true merge (`cb9d0ed4`), one file: `about/release_policy.rst`.
  - Addon libraries, old to new: Box2D `a394b5b6` to `1b7aa840` (3.3.0), Box3D `c49bcc63` to `804557eb`, Opus `20d68ddd` to `02ba31e1`, Glaze `bc55f19d` to `ee58258b`, LimboAI `267f061c` to `fb3ff803`. FastNoise2, Friflo ECS and LiteEntitySystem were already at the upstream head. LiteNetLib stays at release 2.1.5; see the [proposal](egp-extension-upstream.md#proposal-litenetlib-216).
  - Vendor pins: `xmake/dependencies/provenance.py` and `inventory.json` carry the new commits, file counts and hashes. The hashes were computed from the committed sources with the project's own functions. The same method reproduced the recorded old hashes of Box2D, Box3D, Opus and Glaze from their old commits. LimboAI's old record matched no form of its old commit (803 files recorded, 721 in Git); its new record is the hash of the Git blobs.
  - Glaze's record is checked in every build that uses the library, like those of Box2D, Box3D and Opus. LimboAI's record is read only by `inventory.py`.
  - To check with a build: all five libraries on both platforms and their tests. Watch the wind changes in Box2D and Box3D. Box2D's snapshot format went from version 14 to 15, so snapshots stored by an older build will not load.
- Merged on December 10, 2026: Godot `master` through `b05456ca643b6c2cff572a2e25b95a94de5a6b51` as a true merge (engine `240a554a`, parents `67c3572e` and `b05456ca`), previous base `300b860be5d5fed0432169c1e11aad66e3b73500`. Four upstream commits, nine files: `scene/gui/subviewport_container.cpp` and eight under `modules/visual_shader/`. No conflict. Not yet built or gated when written.
- Documentation, December 10, 2026: godot-docs `master` is `acb0b193659c4274f9fc01ad2d0e961cc70dc588`, the merge commit of the one change EGP-Docs `122c7080` already carries (its tree equals that of `b6db7030`). EGP-Docs is level with it in content and stays at `122c7080`; no commit was made for it.
- Merged on December 10, 2026: Godot `master` through `300b860be5d5fed0432169c1e11aad66e3b73500` as a true merge (engine `dc28540c`), previous base `a87a55fe557a764fdf1f9f9f4e952e02b9b4342a`.
- Applied: `scene/resources/3d/mesh_library.cpp` (upstream `a2aa2050`; blob equal to upstream's). Skipped as removed features: `modules/gdscript/gdscript_vm.cpp` and `modules/gdscript/tests/scripts/runtime/errors/for_loop_iterator_array_size.notest.gd` (upstream `687b6bd5`).
- EGP divergences from upstream to carry through future syncs:
  - `editor/editor_node.cpp` (engine `1337802b`): a command-line export exits with failure when an export step reported an error-level message, even if the export call returned OK. Upstream exits 0 with "completed with warnings".
  - `drivers/vulkan/rendering_device_driver_vulkan.cpp` and `.h` (engine `7f529d07`, `86847f07`): after a failed present (other than out of date) the swap chain is marked for recreation, at most three times in a row; upstream only prints the error. May be reduced to the message after its gates.
  - `xmake/internal_tests.py` and `xmake/generate.py` (engine `a2f67cff`): sources are read as UTF-8. These are EGP's own build scripts, not upstream files.
- Not yet built or gated when written.
- Checked and applied on December 2, 2026. Previous base `277de86547d2db2477cf1c3bc4135c801bb064d0`, applied revision `40be60ed71f431c4907e4e3f82607fd2d62f4387`.
- `8b027cc06d` / `71e588df8d` revert the change that stopped clearing the Variant object pointer. `40be60ed71` / `964a323c9b` fix .NET trampoline fallback for legacy classes.
- Applied only `core/variant/variant.cpp` and `modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators/ExtensionMethods.cs`. No upstream changes involved a removed feature. Both applied files matched the upstream Git blob IDs and passed `git diff --check`.
