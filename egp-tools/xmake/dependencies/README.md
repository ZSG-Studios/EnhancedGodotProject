# Pinned vendor boundary

This lane owns vendor adapters and source receipts. It never downloads during a
build, changes a pin, invokes first-party CMake/SCons, or installs live addons.
The existing vendor sources and build descriptions remain untouched.

Import `adapter` from this directory inside xmake callbacks. `plan(id, options)`
returns a deterministic `prefix` and `receipt` without building, probing tools,
or requiring optional inputs. `build(id, options)` configures, compiles and
installs into that prefix. `attach(target, id, options)` adds public include and
library paths, library names and ABI definitions. Add `egp-vendor-<id>` as a
dependency when using the standard global mode/precision options.

```lua
on_load(function (target)
    local adapter = import("adapter", {rootdir = recipe_root})
    local opt = {root = workspace, plat = target:plat(), arch = target:arch(),
                 mode = "debug", precision = "single", jobs = 1}
    adapter.attach(target, "box2d", opt)
    target:add("deps", "egp-vendor-box2d")
end)
```

Explicit custom ABI options require a matching build callback; changing only
`attach` does not change an independently configured standard vendor target.
Options include `root`, `data_root`, `plat`, `arch` (`x64` normalizes to `x86_64`), `mode`,
`precision`, `disable_simd`, `runtime`, `cc`, `cxx`, `cflags`, `cxxflags`, `jobs`,
`defines`, and explicit backend executables. Defaults are static, PIC, float,
native SIMD and one job. Windows uses nondebug `MultiThreaded` CRT. Debug
physics validation cannot be disabled through the adapter.

`attach_private` additionally exposes physics private `src` includes, validation
defines and matching C floating-point flags for EGP-owned snapshot bridges.
Compile `box3d_live_snapshot.c` in a first-party xmake object/static target. Do
not inject that EGP source into vendor CMake. No disposable Box3D patch is
present in this checkout; the bridge is the actual current integration seam.

## Backends and inputs

| ID | Boundary | Requirement |
| --- | --- | --- |
| box2d, box3d | Copied vendor CMake/Ninja | Existing hash-matched source, CMake, Ninja, native compiler |
| opus | Copied vendor CMake/Ninja | Same; DRED/OSCE/Deep PLC remain off |
| glaze | Copied headers | Hash-matched source |
| fastnoise2 | Copied vendor CMake/Ninja | Exact clean FastSIMD cache revision from inventory; offline CPM |
| gpui | Hash-qualified source and installed headers | Native C11/C++20/host compilation and platform links owned by GDE lane |
| duckdb | Local pinned binary SDK | Windows x64; `archive` or `EGP_DUCKDB_ARCHIVE`, exact existing archive SHA256 |

The SDK adapter safely extracts the existing exact-hash archive, verifies the
AMD64 PE32+ DLL/version marker and every COFF import object, and installs all
public SDK headers, import library, DLL and retained license. Pure SDK staging
can run on Linux for a Windows target; it does not certify Windows linking or
execution. Linux addon selection fails explicitly. The one-time exact pinned
archive acquisition was separately assigned; ordinary builds never download it.

`egp-vendor-gpui` qualifies and snapshots the existing amalgam/QuickJS inputs and
installs headers/license. `plan` returns `source_dir` and `source_files` for the
native GDE graph. Its receipt says `native_compiled=false`: qualification is not
native compilation. `attach` adds headers only, without invented native archives.
The GDE lane owns separate QuickJS C11 and amalgam/host C++20 native targets and
their private flags/platform links. The earlier `gpui.lua` candidate is retained
for the coordinator's removal checkpoint and is not invoked by this adapter.

FastNoise accepts the exact clean FastSIMD checkout or the explicitly qualified
exact-commit archive plus its provenance receipt. Archive acceptance verifies
the pinned revision/upstream URL, archive digest and complete source-tree digest;
it never fabricates `.git` metadata or skips source qualification. The assigned
archive was compared byte-for-byte with the genuine exact-revision checkout.
Windows selects
installed clang-cl explicitly and rejects an MSVC cl.exe fallback. Successful
producer receipts must qualify all three ordered transitive targets (FastNoise,
FastSIMD_FastNoise, FastSIMD); `attach` consumes actual installed archive paths.
An interface-only target is accepted only from the vendor's installed export.
An absent pin/tool fails before configure, without network acquisition.

The qualified pin exports one static FastNoise archive containing its FastSIMD
object inputs and two interface-only transitive targets. Producer receipts
validate actual exports and all four consumer definitions, including
FASTSIMD_STATIC_LIB and FASTSIMD_IS_RELAXED. The native consumer test compiles,
links and runs against these installed headers/archives through xmake.

## Separate generated root

`adapter.options` reads shared `egp_generated_root` through `layout.generated_root`
and passes `--data-root` to Python. Explicit options may set `data_root` directly.
The default remains `root/.egp-data`. An override must be absolute, end with
`.egp-data`, and name an isolated project directory. Source/helper/vendor paths
stay rooted at `root`; all mutable snapshots, configure trees, objects, CPM
cache, install outputs, logs, locks and receipts use `data_root`. Result files
cannot escape that selected root, including through symlinks.

Pinned cache inputs prefer the selected generated root and may fall back to the
source workspace's existing cache read-only. Transferred exact archives and
qualification receipts therefore work on C: while authored staging remains on
D:. Ordinary builds still perform no dependency acquisition. Real Windows
drive/toolchain acceptance belongs to the remote lane; Linux checks exercise
the same callback with separate read-only source and generated directories.

Every immutable source+ABI identity has a `build.lock`. An overlapping process
fails with owner details and leaves that lock/receipt untouched. Only the
matching owner token removes its own lock. A crash leaves a lock for an explicit
owner handoff; the adapter never guesses that a lock is stale. Build receipts
record commands, exits, options, backend version, source and output hashes.

## Engine extracts

`engine.source_groups(source_root, plat, arch, mode, opt)` supplies native
groups to the engine lane, including separate JPEG8/12 objects, text/ICU ABI,
SDL private configuration, codecs and platform render inputs. Metadata resolves
from this module location or `opt.workspace` / `opt.recipe_root`; `source_root`
can be an isolated engine mirror. The engine lane owns generated source inputs,
object/static targets and mirror remapping. Worker3 owns the supplemental
`engine_modules.lua` and `engine-modules.json`; the aggregator merges once.
Groups expose their consumer `exports`, source flags and generator requirements.
No runtime code reads legacy SCsub or captured compiler commands.

`inventory.json` records current local source hashes and the engine upstream
README's declared versions/patches. Missing Git provenance is explicit; a local
content hash is not a clean published revision. `inventory.py` is an explicit
maintainer refresh after coordinator review, never a build-time pin updater.

Linux and Windows rendering use Vulkan. Windows source provisioning does not
acquire the former Mesa NIR/SPIR-V-to-DXIL archive, Direct3D SDKs, PIX or Agility.
The Windows compiler and Windows SDK remain explicit toolchain prerequisites.
Windows configuration/builds, SDK generation and headless CPU tests run on
`dev-server`; `dev-laptop-win` performs GPU checks using server-built artifacts.
Remote transport still verifies immutable source and artifact hashes.
