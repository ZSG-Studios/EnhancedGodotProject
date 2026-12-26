# EGP change ledger

What EGP changes relative to upstream Godot, and what that means for the next upstream merge.

| | |
| --- | --- |
| EGP engine | `b7b32feed8bfd1e895ccd9285bfc207341cf5497` (before the merge) |
| Upstream base | `b05456ca643b6c2cff572a2e25b95a94de5a6b51` |
| Upstream target | `1d0a6fe97` (`refs/remotes/upstream/master`, December 22, 2026) |
| Size of EGP's change | 7,058 files: 376 added, 3,380 deleted, 3,302 modified; 1,072 non-merge commits of its own |
| New upstream | 675 commits (343 non-merge) not in EGP |

Sources: `git diff`/`git log` on those commits and a trial merge (`git merge-tree`, objects written outside the repository). Nothing was built or run. "Inferred" marks a judgement that was not checked in code. Fix descriptions come from commit subjects unless stated; the diffs were not each re-reviewed. The clone is shallow, so `git log b05456ca..<ref>` counts include old history; exclude `b7b32feed8` (`upstream/master ^b7b32feed8`) to count new upstream commits.

## Merge now: read this first

1. **Use `-X renormalize`.** `platform/windows/display_server_windows.cpp` and three `.csproj` files (`Godot.NET.Sdk`, `Godot.SourceGenerators`, `GodotSharpEditor`) are committed with CRLF, so each conflicts as one whole-file hunk (17,082 lines for the display server). With renormalize all four merge cleanly and content conflicts drop from 133 to 129. Then commit them as LF.
2. **Trial result with renormalize:** 129 content, 154 modify/delete, 6 rename/delete, 4 file-location and 1 directory-rename-split conflicts.
3. **Upstream is now 4.9-dev** (`51f9f28a8`). `version.py` merges cleanly to EGP's name with `minor = 9`, `status = "dev"`. Docs that say 4.8, SDK package versions, consumer projects and the API-compatibility folder names need to follow.
4. **Style sweep `8cf512939`** (`std`-style and bare calls to `Math::`) collides with EGP's MSVC `/W4` casts. Resolve by taking `Math::` and keeping the `static_cast`. Likewise, where upstream changed a signature that EGP marked `[[maybe_unused]]` (`physics_server_3d_dummy.h`), take upstream's new methods and re-mark or unname the parameters.

### Riskiest files

| File | Why |
| --- | --- |
| `editor/export/editor_export_platform.cpp` (9 hunks), `export_template_manager.cpp`, `project_zip_packer.cpp`, `project_manager/project_dialog.cpp` (7 hunks, 255 lines), `core/io/zip_io.{cpp,h}`, `file_access_zip.cpp`, `modules/zip/*` | Upstream added its own ZIP64 (`d9945fac6`) over EGP's. See "Fixes upstream now makes". |
| `scene/gui/code_edit.cpp` (11 hunks) | 82 EGP commits of warning fixes against upstream completion changes. |
| `scene/gui/{tree,text_edit,rich_text_label,control,progress_bar}.cpp`, `editor/themes/theme_{modern,classic}.cpp` | Many upstream feature commits over `/W4` casts; EGP's cluster-splitting flag is in `rich_text_label.cpp`. |
| `modules/jolt_physics/jolt_physics_server_3d.{cpp,h}`, `servers/physics_3d/physics_server_3d_dummy.h` | Upstream added joint force/torque getters (`1ef2b1761`); EGP added rollback, move events and shape casts. |
| `core/variant/variant_parser.cpp` | Upstream rewrote packed-array parsing (`a08a34d23`) and fixed a `StringName` leak (`9079362a6`). |
| `core/string/optimized_translation.cpp` | Upstream added plurals/context and changed compression (`9657a10c4`); EGP has `CharString` resize checks there. |
| `servers/rendering/rendering_device.cpp`, `renderer_scene_cull.cpp`, forward clustered | Upstream render-thread and culling rework; EGP scratch-buffer checks and size widening. |
| `servers/audio/effects/*`, `main/main_timer_sync.cpp` | Mechanical: casts against `Math::`. |

### Merges cleanly but still needs work

- **C# interop names.** Upstream's `NodePath.Slice` (`336edf370`) brings old names (`godot_node_path`, `godotsharp_node_path_slice`) into `NodePath.cs` and `NativeFuncs.cs`; they will not compile until renamed. Its covariant-return test data (`9d74bd7be`, `CovariantReturnCallback_ScriptMethods.generated.cs`) also uses `godot_variant` and `godot_variant_call_error`.
- **Removed things coming back.** Merging keeps new upstream files that EGP does not want: `editor/export/keychain/`, `misc/dist/macos_tools.app`, new `SCsub` files. `removed_paths.txt` covers most of them, but not `editor/export/keychain/` or `editor/export/editor_export_platform_apple_embedded.*`.
- **Misplaced files.** Git's directory-rename guess puts upstream's `platform/web/js/libs/library_godot_editor.js` under `modules/jolt_physics/2d/spaces/`; delete it.
- **API validation folder.** Upstream renamed `misc/extension_api_validation/4.7-stable/` to `4.7-stable_4.8-stable/`; move EGP's three `EGP-*-int64.txt` files there.
- **New upstream sources** (`core/object/object_gdtype.cpp`, `core/variant/type_helpers.cpp`, `editor/gui/resizable_scroll_bar.cpp`, `editor/project_manager/project_operations.cpp`, `modules/mono/editor/csharp_editor_language.cpp`). xmake globs `.cpp` files, so they should be picked up (inferred). They have not been through EGP's warning set (inferred: expect warnings). Upstream `SCsub` edits (`core/SCsub`) do not apply to EGP's xmake graph; check them by hand.
- **Raycast.** Upstream deleted `lightmap_raycaster_embree.*` and `static_raycaster_embree.*` (`92d476dc3`). EGP had edited them; take the deletion.
- **EGP-fix files that auto-merged** and deserve a diff read: `drivers/vulkan/rendering_device_driver_vulkan.cpp`, `main/main.cpp`, `modules/mono/csharp_script.cpp`, `modules/mono/glue/runtime_interop.cpp`, `modules/mono/editor/bindings_generator.cpp`, `core/extension/gdextension_manager.cpp`, `scene/main/http_request.cpp`, `core/string/ustring.cpp`, `core/object/{object,class_db}.cpp`, `modules/raycast/raycast_occlusion_cull.cpp`. 611 paths changed on both sides in all.

## Removed subsystems

`.github/upstream_sync/removed_paths.txt` in the engine is the list the sync uses.

| Area | Removed |
| --- | --- |
| Scripting | `modules/gdscript` (1,450 files) |
| Platforms | Android, iOS, visionOS, macOS, web; BSD, MinGW and Apple/Android/web branches in shared code |
| Rendering | D3D12, Metal, GLES3/EGL/ANGLE, Forward Mobile renderer; NRI |
| Physics | `godot_physics_2d`, `godot_physics_3d` (Jolt is now 3D and 2D default) |
| Networking | `enet`, `multiplayer`, `webrtc`, `websocket`, `webxr`, `upnp`, `jsonrpc`, UDP/DTLS classes (`core/io/udp_server`, `packet_peer_udp`, `packet_peer_dtls`, `dtls_server`, mbedTLS DTLS) |
| Other modules | `text_server_fb`, `mobile_vr`, `visionos_xr` |
| Editor/export | Apple and Android export tooling (`codesign`, `lipo`, `macho`, `plist`, Android SDK manager), touch actions panel, XR-editor defaults |
| Drivers | Apple, CoreAudio, CoreMIDI, backtrace |
| Third party | angle, enet, glad, miniupnpc, swappy, wslay, d3d12ma, directx_headers, metal-cpp, spirv-cross, offset_allocator, libbacktrace, mingw-std-threads, Vulkan-Hpp headers, basis_universal `jpgd` |
| Build | SCons (`SConstruct`, `SCsub`) |

## EGP additions

- **xmake build graph** (`xmake.lua`, `xmake/`): source graph, vendor groups, warning set, .NET contract, internal tests.
- **Jolt Physics 2D server** (`modules/jolt_physics/2d/`, about 119 added files in the module): the 2D default, with rollback snapshots (format version 9 or later), determinism math (`JoltMath2D`), one-way collision, surface velocity, Godot joint solver (Chipmunk2D notice).
- **Jolt 3D rollback API**: state hooks, move events, shape casts (`c3577b3a8`, `f7013180f`); BVH state save/restore (`a516dc685`).
- **Determinism decision D1**: Jolt built cross-platform deterministic with SSE4.1/4.2 (`20df13986`).
- **.NET 11** required (`d2c3d392d`, `ed7ba93dc`), matching-package binding (`a2e9971ba`), AccessKit wired into xmake (`17ed1c915`), Windows console launcher (`e4b5046e3`).
- **Editor switches**: `--gpu-validation` in tests, opt-in `NoFocus` for X11 and Windows (`399e01142`, `f624c06c9`, `069dd9138`).
- **Automation and docs**: `.github/upstream_sync/`, `.github/actions/`, `modules/mono/COMPAT_OVERLOADS.md`, three API-validation entries, class reference rewritten for C#, Windows and Linux.

## EGP fixes to upstream files

Candidates to keep through every merge. Test-only, warning-only and Jolt 2D commits are left out.

### Vulkan and rendering (`drivers/vulkan/`, `servers/rendering/`)

| File | Commit | Why |
| --- | --- | --- |
| `rendering_device_driver_vulkan.{cpp,h}` | `7f529d07c`, `86847f070` | Recreate the swap chain after a failed present, at most three times |
| same | `67c3572e4` | Give back the semaphore when image acquire fails |
| same | `265accd32`, `c40ba72dc` | No acceleration structure without its buffer; 64-bit scratch sizes |
| same | `74cdafb6b`, `50e15117f` | No HDR claim on Windows; respect transfer granularity and Float16 |
| `renderer_rd/shader_rd.*`, `rendering_shader_container_vulkan.cpp`, shader baker | `1c8873056`, `c983f9947` | Shader cache compression/strip settings take effect, also on export |
| `renderer_rd/environment/gi.cpp` | `7f2819a85` | SDFGI fallback without 8×8×8 workgroups |
| `rendering_device.cpp` | `2a4e15418`, `f81330a34` | Refuse or check oversized scratch buffers |
| `shader_language.cpp` | `1d28958ad`, `cf6635f77`, `c6d97f4b6` | Range-check literals and case labels; correct float negation folding |

### Core and untrusted input

| File | Commit | Why |
| --- | --- | --- |
| `core/string/ustring.*`, `core/templates/vset.h` | `5509a32fd`, `a72990fc6`, `330dde2e9`, `7a97096cb` | Checked resizes, INT32_MAX caps, null splitter, URL port |
| `core/variant/variant_op.h`, `variant_setget.cpp`, `variant_construct.h` | `36ea3d017`, `b1ebc06ea`, `104ab1490`, `510ea756d`, `a0c146e52`, `675c84e05` | Division, index and conversion range checks |
| `core/math/math_funcs.h`, `color.cpp`, `random_pcg.h` | `e894694bc`, `6c1217f3c`, `f519ad91b`, `2dd4d022f` | Defined overflow cases, hex parsing, draw order |
| `core/io/resource_uid.cpp` | `e99b3dc99` | Reject negative path lengths |
| `core/os/os.*`, `drivers/unix/os_unix.cpp` | `a2bfa4fc1`, `fc80967a1` | 64-bit process ids |
| `core/extension/gdextension_manager.cpp` | `427635559` | Load extensions on the editor's first open of a project |
| `core/object/script_language_extension.h` | `e1039c68c` | Read public constants as name/value pairs |
| `main/main.cpp` | `401284cef`, `345a940d8`, `632a54000` | Clamp CLI integers, stop on .NET start failure, dummy physics selection |

### Editor and export

| File | Commit | Why |
| --- | --- | --- |
| `editor/editor_node.cpp` | `1337802bd` | Command-line export exits with failure after an error |
| export platform, template manager, `zip_io`, `modules/zip` | `a6c9b5915`, `5f2db9971`, `2fbcab15b`, `0a5300787`, `25aab1dc1` | ZIP entries of 4 GiB and more |
| same | `0a82d68b1`, `551ecc827`, `cf8cf5009`, `10f83fff5`, `238e027d5` | Fail on ZIP and write errors, clean up temporaries |
| `editor_export_platform.cpp` | `99b2a5a71` | PCK padding past 2 GiB |
| Windows export plugin | `7e2b18a37`, `cbac4f14c`, `d719b75e0` | Section names, version parts |
| `debug_adapter_protocol.cpp` | `369cab42d`, `ccae4e3dd` | Heap overflow on oversized messages; IPC isolation |
| animation editors | `418b51c4e`, `3ded7b284`, `3ff7f02fb` | Divide-by-zero, precision, hang at 2048 s |
| docks, dialogs | `7924d5383`, `046a7e5de`, `075677a2f`, `a21ccd61f`, `5d49a2886`, `9f7c808bd` | Fractional-scale layout (`1c81678e3` reverted two once; reapplied in `6042a8d3e`) |
| importers, inspector | `1c81678e3`, `50370247b` | Out-of-range and `.ctex` size checks |
| `doc/editor_help.cpp` | `a532c9021` | Cold-import documentation sync |

### Scene, servers, modules, platform

| File | Commit | Why |
| --- | --- | --- |
| `scene/main/http_request.*` | `43fedd4e5`, `a8d246347`, `dd89fdd5d`, `27ee3dc1d` | Bodies past 2 GiB without wrapping |
| `scene/gui/label.cpp`, `rich_text_label.cpp` | `00c69d027`, `0a571fd47`, `03769d0d3`, `03545481a`, `7643a594f` | NaN and out-of-int values |
| text server, `rich_text_label.cpp` | `1d28958ad`, `7a199876e`, `d7f12a6c1`, `5ae1701da` | Clusters over 255 glyphs; line breaking |
| `polygon_path_finder.cpp`, navigation geometry 2D | `248afcf26`, `41dece2dc` | Restore the saved graph; append outlines correctly |
| `grid_map.cpp`, `tile_set*`, `soft_body_3d.cpp` | `b1a2b1f4e`, `b878213bc`, `f8449a8de`, `ae4d07338` | Coordinate and index limits |
| `modules/mono` (C++) | `f7843dc8a`, `4644d9689`, `72c9ba4cf`, `904a92e2d`, `d6eba9d10`, `af9b3bbef` | Binding lifetime at quit, safe start-up, keep leading U+FEFF |
| GodotSharp (C#) | `92957a295`, `641fa344f`, `b11e02a54`, `223840c2e` | Double dispose, comparison and hashing, disposable typed containers |
| `modules/lightmapper_rd`, `dds` | `16d827514`, `09e50cdbf`, `7599927d8`, `e60445272` | PFM byte swap, supersample overflow, DDS save |
| `modules/jolt_physics` (3D) | `5b8dbbcd5`, `41930a62f`, `80c88ba54`, `777f854c3`, `e3d3c37e5`, `5303eefc8`, `879ab775d` | Freed bodies in joints and exceptions, job-system lifetime, decompose |
| camera, Linux, Windows | `fa1fb292e`, `418f73395`, `5b826862a` | Feed list lock, portal query, invalid focus window id |
| many | `e5911b6f2` | Audited lifetime, rendering and managed-boundary repairs (large commit) |

Broad sweeps that explain most modified files: unused parameters per directory, GCC extra warnings, MSVC `/W4` conversions (with many follow-ups restoring `double` math), removal of warning suppressions, C# XML docs and class reference text.

## Fixes upstream now makes itself

| Upstream | EGP | Action |
| --- | --- | --- |
| `27466bc06` PCK alignment past 2 GB | `99b2a5a71` | Take upstream's. `pad` helper results are equivalent (read in the conflict hunk). |
| `d9945fac6` ZIP64 | `a6c9b5915`, `5f2db9971`, `2fbcab15b`, `0a5300787`, `25aab1dc1`, `551ecc827` | Take upstream's API (`zipio_create_io` 64, `godot_zip_write_file`), then re-check EGP's extras. Upstream picks ZIP64 by raw size (`> UINT_MAX`); EGP used the worst-case deflated size. Upstream writes "version made by" 4.5. |
| `b04b18cf1` STORE for uncompressed ZIPPacker entries | none found | Keep with the ZIP merge. |
| `4acfbf747` AudioStreamWAV out-of-bounds read | `52b5fc850` (QOA header, loop sentinel) | Probably different defects (inferred). |
| `945e147c2` mbedTLS argument UB | EGP test-stop changes in the same tests | Not compared. |

No upstream commit was found for the other fixes above; this rests on commit subjects and the conflict list (inferred).

## Vendored libraries

**Bumps by EGP:** Jolt 5.6.0 → `9ef191427303` (5.7.0+git), `69b3697ce`. Upstream has not touched Jolt since the base.

**Bumps arriving from upstream:** ENet `5a9c537` (EGP removed ENet: delete), r128 1.6.3 (drops `r128-0001`), OpenXR 1.1.65 (`thirdparty/openxr/src/loader/manifest_file.cpp` conflicts with EGP's edits). Update `SECURITY-ADVISORIES.md` and `thirdparty/README.md` afterwards. smaz is still used upstream.

**EGP patches** (in each library's `patches/`; a library re-import that skips them loses these):

| Library | Added patches | Behaviour fixes (the rest are warnings or silencer removal) |
| --- | --- | --- |
| harfbuzz | 0001–0020 | 0003–0005 truncation, 0007–0015 fallback, kerx, bounds, saturation, overflow |
| manifold | 0002–0016 (0001 index line regenerated) | 0004, 0006–0011, 0013 index, size and input checks |
| embree | 0007–0019 | 0012 empty scheduler list, 0014 free Morton arrays, 0016 ID init |
| graphite | 0001–0011 | 0003, 0004, 0006, 0007, 0011 widths and range |
| libtheora | 0001–0008 | 0002–0004 VP3 flag, size and comment limits |
| libvorbis | 0001–0006 | 0003–0005 64-bit trim and seek, comment length; `malloc(0)` fix `1bf3d3c02` |
| thorvg | 0002–0006 | 0004 opacity clamp, 0005 stop count |
| SDL | 0008–0017 | 0017 bit-field types |
| icu4c | 0003–0008 | 0006 UText length limit |
| glslang | 0004–0011 | 0005, 0006, 0008, 0011 |
| jolt_physics | 0001–0003 | 0002 contact cache validation, 0003 vehicle tester lock check |
| vhacd | 0006–0011 | 0010 OFF header bound |
| tinyexr | 0003–0006 | 0004 save error returns 0 |
| mbedtls | 0002–0006 | 0003 `set_cid` check |
| Others | amd-fsr2 0006–0009, basis_universal 0008–0012, brotli, cvtt 0002–0004, doctest, dr_libs, etcpak 0002–0003, freetype, gamepadmotionhelpers, libjpeg-turbo 0004–0006, libktx, libpng, libwebp, minizip 0002–0003, misc (incl. FastNoiseLite), msdfgen, openxr, pcre2, re-spirv, rvo2, spirv-reflect (member count check), ufbx, volk, vulkan, zlib, zstd | cvtt also fixed two BC7 bugs (`6e9c02e87`) |

## Renames that will keep conflicting

- **C# interop layer** (`89f6f5bd3` … `2aab38217`, reverted, reapplied `7fc1baa40` … `3892a3324`, documented in `b7b32feed`): `godot_*` structs became `Godot*` (`godot_ref` → `GodotRef`), `godotsharp_*` partial methods in `NativeFuncs` became PascalCase (`godotsharp_method_bind_get_method` → `MethodBindGetMethod`), Variant members and the Ttr/message constants too. The public C# API keeps Godot names. Every upstream change under `modules/mono/glue`, the source generators, `bindings_generator.cpp` output and generator test data must be renamed by hand, even when it merges cleanly.
- Interop parameters in camelCase (`29e80ea59`).
- Two Jolt enumerators (`5053a97f6`); Embree shadowed declarations (`df72b5e62`).
- `new` and `[Obsolete]` handling changed in generated script members (`23ed6c2da`, `172eed5d8`, `4930a1546`, `de314ea01`), so expected generator output differs from upstream.
