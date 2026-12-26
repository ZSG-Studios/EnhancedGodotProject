# Third party libraries

Please keep categories (`##` level) listed alphabetically and matching their
respective folder names. Use two empty lines to separate categories for
readability.


## accesskit

- Upstream: https://github.com/AccessKit/accesskit-c
- Version: 0.23.1 (8b6ed37c20ed4c59390e253407983333053662ba, 2026)
- License: MIT (upstream offers MIT or Apache-2.0); parts derive from Chromium under a BSD-3-Clause license

Files extracted from upstream source:

- `include/accesskit.h`
- `LICENSE-MIT`
- `LICENSE.chromium`

The prebuilt static library (godot-accesskit-c-static 0.23.1) compiles in the Rust crates from accesskit-c's `Cargo.lock`: 17 crates on Windows and 68 on Linux. Their copyright notices and licences (MIT, Apache-2.0, Zlib and Unicode-DFS-2016) are listed in `COPYRIGHT.txt` under AccessKit.


## amd-fsr

- Upstream: https://github.com/GPUOpen-Effects/FidelityFX-FSR
- Version: 1.0.2 (a21ffb8f6c13233ba336352bdff293894c706575, 2021)
- License: MIT

Files extracted from upstream source:

- `ffx_a.h` and `ffx_fsr1.h` from `ffx-fsr`
- `license.txt`


## amd-fsr2

- Upstream: https://github.com/GPUOpen-Effects/FidelityFX-FSR2
- Version: 2.2.1 (1680d1edd5c034f88ebbbb793d8b88f8842cf804, 2023)
- License: MIT

Files extracted from upstream source:

- `ffx_*.cpp` and `ffx_*.h` from `src/ffx-fsr2-api`
- `shaders` folder from `src/ffx-fsr2-api` with `ffx_*.hlsl` files excluded
- `LICENSE.txt`

Patches:

- `0001-build-fixes.patch` ([GH-81197](https://github.com/godotengine/godot/pull/81197))
- `0002-godot-fsr2-options.patch` ([GH-81197](https://github.com/godotengine/godot/pull/81197))
- `0003-storage-format-fix.patch` ([GH-119342](https://github.com/godotengine/godot/pull/119342))
- `0004-remove-unused-srv-binding.patch` ([GH-84976](https://github.com/godotengine/godot/pull/84976))
- `0005-missing-force16-includes.patch` ([GH-125150](https://github.com/godotengine/godot/pull/125150))
- `0006-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0007-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0008-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0009-remove-warning-silencers.patch` (EGP: removes the MSVC off-by-default warning disables and the leaking GCC `-Wunused-function` ignore in `ffx_types.h`; the HLSL-only pragmas under `FFX_GPU`/`FFX_HLSL` stay, as no EGP compiler reads them, and so do the clang-only `diagnostic ignored` lines (`ffx_types.h` beside the removed GCC ignore, and `-Wunused-variable` in `ffx_fsr2.cpp`, `shaders/ffx_core_cpu.h` and `shaders/ffx_fsr1.h`), which neither MSVC nor GCC reads, see the commit)


## astcenc

- Upstream: https://github.com/ARM-software/astc-encoder
- Version: 6.0.0 development snapshot (506714d329c53eeb0904fa1cfb41910e184f4a99, main)
- License: Apache 2.0

Files extracted from upstream source:

- `astcenc.h` and `astcenc_*.cpp` / `astcenc_*.h` from `Source`. The CLI is excluded.
- `LICENSE.txt`


## basis_universal

- Upstream: https://github.com/BinomialLLC/basis_universal
- Version: 2.50 (c0a6c16fdc2bc1e0c8478d5834fec88af3550e6a, master)
- License: Apache 2.0

Files extracted from upstream source:

- The stripped `encoder/` and `transcoder/` subsets. Omit bundled Wuffs,
  JPEG, QOI, TinyDDS, TinyEXR, and astcenc copies. Build against EGP zstd
  and TinyEXR. Templates build the shared transcoder only.
- `LICENSE`

Patches:

- `0001-external-zstd-pr344.patch` ([GH-73441](https://github.com/godotengine/godot/pull/73441))
- `0002-external-tinyexr.patch` ([GH-97582](https://github.com/godotengine/godot/pull/97582))
- `0003-remove-tinydds-qoi.patch` ([GH-97582](https://github.com/godotengine/godot/pull/97582))
- `0004-clang-warning-exclude.patch` ([GH-111346](https://github.com/godotengine/godot/pull/111346))
- `0005-unused-typedef.patch` ([GH-111445](https://github.com/godotengine/godot/pull/111445))
- `0007-unused-value.patch` ([GH-125561](https://github.com/godotengine/godot/pull/125561))
- `0008-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0009-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0010-remove-warning-silencers.patch` (EGP: removes the C4127, C4204, C4505, C4530 and GCC fallthrough/unused-function/class-memaccess silencers and fixes their causes: constant conditions use `if constexpr` or `#if BASISU_SUPPORT_SSE`, `[[fallthrough]]`, assert-only helpers under `#ifndef NDEBUG`; also a behaviour fix: `vec::set(v0, v1, v2, v3)` cleared from element 5 instead of 4, leaving a stale element 4 in vectors of five or more; see the commit)
- `0011-remove-jpgd.patch` (EGP: removes the jpgd JPEG decoder (`encoder/jpgd.cpp`, `jpgd.h`) and basisu's `load_jpg`; EGP never reads source images through basisu's loaders, so `load_image` and `load_image_hdr` now return false for JPEG input like any other unsupported format. Removing it also removes jpgd's setjmp/longjmp error handling and its C4611 pragma, see the commit)
- `0012-named-color-channels.patch` (EGP: removes the `#pragma warning(disable : 4201)` from `basisu.h` and names the three nameless r/g/b/a structs (`color32`, `color_rgba`, `color_rgba_i16`) `ch`, so accesses read `.ch.r`; layout unchanged, with size static_asserts, see the commit)
- `0013-maintain-stripped-loader-profile.patch` (EGP: retains the stripped loader profile with external dependencies)
- `0014-exr-adapter-contract.patch` (EGP: preserves Basis file limits before decoding,
  checks the TinyEXR adapter status and size bounds, and passes typed save planes)
- `0015-omit-unused-tinydds-format-names.patch` (EGP: remove the unused CLI formatter for stripped TinyDDS format names)

## brotli

- Upstream: https://github.com/google/brotli
- Version: 1.2.1 (db24a98aed38a16de78cc05ca15cdd8dc2a0d92d, 2026)
- License: MIT

Files extracted from upstream source:

- `common/`, `dec/` and `include/` folders from `c/`,
  minus the `dictionary.bin*` files
- `LICENSE`

Patches:

- `0001-n-bits-unused.patch` (EGP: MSVC C4100 in `dec/bit_reader.h` `BrotliFillBitWindow`: `n_bits` only selects a faster path through `BROTLI_IS_CONSTANT`, which MSVC folds away, so it is marked with brotli's own `BROTLI_UNUSED` under the coordinator's brotli ruling (TRACKER X253: `BROTLI_UNUSED` or `(void)` where another configuration uses the parameter or the function is public, otherwise drop the parameter). The commit message (2ca2e023e) cites the C23 vendor ruling instead, which does not cover brotli, see the commit)


## certs

- Upstream: https://github.com/bagder/ca-bundle
- Version: git (c4d4f0b9ed23c6ef1d19ad2565598cf0c2b24112, 2026)
- License: MPL 2.0

Files extracted from upstream source:

- `ca-bundle.crt`


## clipper2

- Upstream: https://github.com/AngusJohnson/Clipper2
- Version: 2.0.1 (4be4655694d7e15e76ac6bfe9024fa534eed3428, main)
- License: BSL 1.0

Files extracted from upstream source:

- `CPP/Clipper2Lib/` folder
- `LICENSE`

Patches:

- `0001-disable-exceptions.patch` ([GH-80796](https://github.com/godotengine/godot/pull/80796))
- `0002-llvm-21-header.patch` ([GH-113857](https://github.com/godotengine/godot/pull/113857))


## cvtt

- Upstream: https://github.com/elasota/ConvectionKernels
- Version: git (350416daa4e98f1c17ffc273b134d0120a2ef230, 2022)
- License: MIT

Files extracted from upstream source:

- All `.cpp` and `.h` files except the folders `MakeTables` and `etc2packer`
- `LICENSE.txt`

Patches:

- `0001-revert-bc6h-reorg.patch` ([GH-73715](https://github.com/godotengine/godot/pull/73715))
- `0002-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0003-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0004-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)


## doctest

- Upstream: https://github.com/onqtam/doctest
- Version: 2.5.3 (2d0a9359a60c51affe2a9bebb1be1dca47868151, 2026)
- License: MIT

Files extracted from upstream source:

- `doctest/doctest.h`
- `LICENSE.txt`

Patches:

- `0001-remove-warning-silencers.patch` (EGP: removes doctest's whole warning-suppression layer: the MSVC, GCC and clang push/pop/suppress macros, the public and private suppression sets and the comparison-warning blocks, so `DOCTEST_CONFIG_NO_COMPARISON_WARNING_SUPPRESSION` no longer does anything. doctest's own code is fixed instead: standard headers replace the forward declarations in `namespace std`, `String`'s buffer is value-initialised, size_t lengths are kept or cast where the value fits, `_isatty`/`_fileno` on Windows, `[[maybe_unused]]` for parameters other configurations use, and no void casts. The user-facing comparison templates are unchanged, so mixed-sign or int/bool checks in tests now warn at the test line, see the commit)


## dr_libs

- Upstream: https://github.com/mackron/dr_libs
- Version: dr_mp3 0.7.5 development snapshot (dfbebc36e7a17a0f9511798c1bd77d96f0e74413, master)
- License: Public Domain or Unlicense or MIT-0

Files extracted from upstream source:

- `dr_mp3.h`
- `LICENSE`

`dr_bridge.h` is a Godot file and should be preserved on updates.

Patches:

- `0001-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0002-remove-warning-silencers.patch` (EGP: removes the GCC `-Wlong-long` and `-Wstringop-overflow` silencers in `dr_mp3.h`; long long is standard in the C17 and C++17 it is built as, and a `-Wstringop-overflow` report from GCC 16 gets a fix, see the commit)

## embree

- Upstream: https://github.com/RenderKit/embree
- Version: 4.5.0 (cee974a7c2b7d281c00165ecfc530f3dde4405e6, master snapshot)
- License: Apache 2.0

Files extracted from upstream:

- All `.cpp` files listed in `modules/raycast/godot_update_embree.py`
- All header files in the directories listed in `modules/raycast/godot_update_embree.py`
- All config files listed in `modules/raycast/godot_update_embree.py`
- `LICENSE.txt`

Patches:

- `0001-disable-exceptions.patch` ([GH-48050](https://github.com/godotengine/godot/pull/48050))
- `0002-godot-config.patch` ([GH-88783](https://github.com/godotengine/godot/pull/88783))
- `0003-emscripten-nthreads.patch` ([GH-69799](https://github.com/godotengine/godot/pull/69799))
- `0004-mingw-no-cpuidex.patch` ([GH-92488](https://github.com/godotengine/godot/pull/92488))
- `0007-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0008-shadowing.patch` (EGP: GCC warning set, see the commit. Its rename of `TriangleMi`'s constructor parameters to `geomIDs_`/`primIDs_` missed the non-`EMBREE_COMPACT_POLYS` initialiser, the one EGP builds, which then initialised the geometry and primitive IDs from themselves; `0016-trianglemi-id-init.patch` fixes it)
- `0009-defaulted-copy.patch` (EGP: GCC warning set, see the commit)
- `0010-virtual-destructors.patch` (EGP: GCC warning set, see the commit)
- `0011-remaining-warnings.patch` (EGP: GCC warning set, see the commit)
- `0012-empty-scheduler-list.patch` (EGP: GCC warning set, see the commit)
- `0013-unused-names.patch` (EGP: GCC warning set, see the commit)
- `0014-rtcbuildbvh-free-morton-arrays.patch` (EGP: bug fix, see the commit)
- `0015-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0016-trianglemi-id-init.patch` (EGP: bug fix: `TriangleMi` initialises its geometry and primitive IDs from the constructor arguments again, instead of from themselves as `0008-shadowing.patch` left it; found by MSVC C4100)
- `0017-msvc-w5d.patch` (EGP: MSVC warning set (W5d), see the commit)
- `0018-remove-warning-silencers.patch` (EGP: removes the warning silencers in `common/sys/platform.h`: MSVC `#pragma warning(disable)` for 4180, 4244, 4258, 4267, 4503 and 4800, the Intel compiler and pre-VS2017 entries, the GCC `diagnostic ignored` lines for -Wattributes, -Wmaybe-uninitialized, -Wmisleading-indentation, -Wparentheses, -Wpragmas and -Wsign-compare, and `_CRT_SECURE_NO_WARNINGS` there and in `bvh_builder_twolevel.cpp`. Fixes for what they hid are added here as the Linux and Windows builds report them. Kept, because EGP's x86-64 GCC and MSVC builds never act on them: the clang-only lines in `platform.h`, the Intel oneAPI (`__INTEL_LLVM_COMPILER`) clang lines in `sysinfo.cpp` and `tasking/taskschedulertbb.h`, the ARM `sse2neon.h` pragmas, the SYCL-only one in `device.cpp`, and the pragma lines upstream already left commented out in `platform.h`. The unused `DISABLE_DEPRECATED_WARNING` and `ENABLE_DEPRECATED_WARNING` macros, which 42fd45ec4's message did not name, are removed by 0019)
- `0019-remove-deprecated-warning-macros.patch` (EGP: removes the never-used `DISABLE_DEPRECATED_WARNING` and `ENABLE_DEPRECATED_WARNING` macros from `common/sys/platform.h`, which disabled MSVC C4996, GCC/clang `-Wdeprecated-declarations` and ICC 1478, see the commit)
- `0020-preserve-final-newlines.patch` (EGP: preserves final newlines in the retained files)
- `0021-guard-empty-packet-hit.patch` (EGP: returns an empty triangle packet hit mask before evaluating hit fields in the intersection and filtered occlusion epilogs)

The updater at `modules/raycast/godot_update_embree.py` selects the exact
revision above and applies the retained patches in order.


## etcpak

- Upstream: https://github.com/wolfpld/etcpak
- Version: git after 2.1 (c1339e71a19687ea02536c491ec6fc8493c58e80, master)
- License: BSD-3-Clause

Files extracted from upstream source:

- Only the files relevant for compression (i.e. `Process*.cpp` and their deps):
  ```
  Dither.{cpp,hpp} ForceInline.hpp Math.hpp ProcessCommon.hpp ProcessRGB.{cpp,hpp}
  ProcessDxtc.{cpp,hpp} Tables.{cpp,hpp} Vector.hpp
  ```
- The files `DecodeRGB.{cpp,hpp}` are based on the code from the original repository.
- `AUTHORS.txt` and `LICENSE.txt`

Patches:

- `0001-remove-bc7enc.patch` ([GH-101362](https://github.com/godotengine/godot/pull/101362))
- `0002-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0003-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)


## fonts

- `DroidSansFallback.woff2`:
  * Upstream: https://android.googlesource.com/platform/frameworks/base/+/master/data/fonts/
  * Version: 2.31 (97be1549ce65e01584483aec6b0b40537605db4d, 2010)
  * License: Apache 2.0
- `DroidSansJapanese.woff2`:
  * Upstream: https://android.googlesource.com/platform/frameworks/base/+/master/data/fonts/
  * Version: 1.20 (3a084af2e90849aaa8beb3a610189e3399c63ea0, 2012)
  * License: Apache 2.0
- `Inter*.woff2`:
  * Upstream: https://github.com/rsms/inter
  * Version: v4.1 (e3a3d4c57d5ecc01453a575621882a384c1995a3, 2024)
  * License: OFL-1.1
- `JetBrainsMono_Regular.woff2`:
  * Upstream: https://github.com/JetBrains/JetBrainsMono
  * Version: 2.304 (cd5227bd1f61dff3bbd6c814ceaf7ffd95e947d9, 2023)
  * License: OFL-1.1
- `NotoSansBengali*.woff2`:
  * Upstream: https://github.com/notofonts/bengali
  * Version: 3.011 (85d80394cbbbb798ca0a41c983902e6cf77be3a3, 2026)
  * License: OFL-1.1
- `NotoSansDevanagari*.woff2`:
  * Upstream: https://github.com/notofonts/devanagari
  * Version: 2.006 (bb8d2566a1708ef2dcc6396ee2eb261a18967f76, 2024)
  * License: OFL-1.1
- `NotoSansGeorgian*.woff2`:
  * Upstream: https://github.com/notofonts/georgian
  * Version: 2.005 (c02e5483c2dd63c5cf223845010ebd6e6dc56aec, 2024)
  * License: OFL-1.1
- `NotoSansHebrew*.woff2`:
  * Upstream: https://github.com/notofonts/hebrew
  * Version: 3.001 (036f3206f67caac235cf8546a7751d3440771a7e, 2024)
  * License: OFL-1.1
- `NotoSansMalayalam*.woff2`:
  * Upstream: https://github.com/notofonts/malayalam
  * Version: 2.104 (0fd65e553a6af3dc1c09ed39dfe8933e01c17b32, 2023)
  * License: OFL-1.1
- `NotoSansOriya*.woff2`:
  * Upstream: https://github.com/notofonts/oriya
  * Version: 2.006 (97abab82ec512f8a4a98c389352f194a03385ce2, 2024)
  * License: OFL-1.1
- `NotoSansSinhala*.woff2`:
  * Upstream: https://github.com/notofonts/sinhala
  * Version: 3.000 (032355e96de5bac83fd996535af3d13b1fbfeccf, 2025)
  * License: OFL-1.1
- `NotoSansTamil*.woff2`:
  * Upstream: https://github.com/notofonts/tamil
  * Version: 2.004 (f34a08d1ae3fa810581f63410296d971bdcd62dc, 2023)
  * License: OFL-1.1
- `NotoSansTelugu*.woff2`:
  * Upstream: https://github.com/notofonts/telugu
  * Version: 2.005 (e97c3409a8347d68cccd06a82a68b418c315ee0c, 2023)
  * License: OFL-1.1
- `NotoSansThai*.woff2`:
  * Upstream: https://github.com/notofonts/thai
  * Version: 2.002 (f8b482c158650260bba5d5edba9da3e8bb7185b4, 2023)
  * License: OFL-1.1
- `OpenSans_SemiBold.woff2`:
  * Upstream: https://github.com/googlefonts/opensans
  * Version: git (bd7e37632246368c60fdcbd374dbf9bad11969b6, 2023)
  * License: OFL-1.1
- `Vazirmatn*.woff2`:
  * Upstream: https://github.com/rastikerdar/vazirmatn
  * Version: 33.003 (83629f877e8f084cc07b47030b5d3a0ff06c76ec, 2022)
  * License: OFL-1.1

All fonts are converted from the unhinted `.ttf` sources using the
`https://github.com/google/woff2` tool.

Use UI font variant if available, because it has tight vertical metrics and good
for UI.


## freetype

- Upstream: https://gitlab.freedesktop.org/freetype/freetype
- Version: 2.15.0 development snapshot (7f8530a61d4619cccd20009ad41bcd578703d71f, master)
- License: FreeType License (BSD-like)

Files extracted from upstream source:

- `src/` folder, minus the `dlg` and `tools` subfolders
  * These files can be removed: `.cin`, `.dat`, `.diff`, `.hin`, `.mk`, `.rc`, `README*`
  * In `src/gzip/`, keep only `ftgzip.c`
- `include/` folder, minus the `dlg` subfolder
- `LICENSE.TXT` and `docs/FTL.TXT`

Patches:

- `0001-pcf-duplicate-format-test.patch` (EGP: GCC warning set, see the commit)
- `0002-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0003-remove-warning-silencers.patch` (EGP: removes the C4127, C4244 and GCC strict-prototypes/fallthrough/redundant-decls/pedantic silencers: the SDF squared-distance switch is an `#if`, and the dynamic-HarfBuzz provider check uses unions to convert the `dlsym` result to a function pointer and the function pointer back for `dladdr`)
- `0004-explicit-validator-padding.patch` (EGP: removes the C4324 silencers: `FT_ValidatorRec` names its 8 bytes of MSVC x64 tail padding, with compile-time checks that size, alignment and offsets are unchanged on MSVC x64 and GCC x86_64; `gray_TWorker` has no over-aligned member, so its pragma hid nothing, see the commit)

## gamepadmotionhelpers

- Upstream: https://github.com/JibbSmart/GamepadMotionHelpers
- Version: git (f1a76007ec058122a4bb6f19c816c6c0c7b7f12a, main)
- License: MIT

Files extracted from upstream source:

- `GamepadMotion.hpp`
- `LICENSE`

Patches:

- `0001-fix-warnings.patch` ([GH-111679](https://github.com/godotengine/godot/pull/111679))
- `0002-unused-parameters.patch` (EGP: GCC warning set, see the commit)


## glslang

- Upstream: https://github.com/KhronosGroup/glslang
- Version: 16.7.0 development snapshot (9ca251cdc6cc97f1e464eae7f2a5bf152ca0bcb6, main)
- License: glslang

Keep the selected snapshot compatible with the Vulkan headers and SPIR-V
headers (see `vulkan`).

Files extracted from upstream source:

- `glslang/` folder (except the `glslang/HLSL` and `glslang/ExtensionHeaders`
  subfolders), `SPIRV/` folder
  * Remove C interface code: `CInterface/` folders, files matching `"*_c[_\.]*"`
  * Remove `glslang/stub.cpp`
  * Remove `SPIRV/spirv.hpp11` (should use copy from `thirdparty/spirv-headers`)
- Generate `glslang/build_info.h` from upstream `build_info.h.tmpl` using the
  version in `CHANGES.md`, as upstream CMake does.
- `LICENSE.txt`
- Unnecessary files like `CMakeLists.txt` or `updateGrammar` removed

Patches:

- `0001-apple-disable-absolute-paths.patch` ([GH-92010](https://github.com/godotengine/godot/pull/92010))
- `0002-apple-m1-msaa-fix.patch` ([GH-116225](https://github.com/godotengine/godot/pull/116225))
- `0003-preprocessor-token-name-memcpy.patch` ([GH-123319](https://github.com/godotengine/godot/pull/123319))
- `0004-warning-set-shadowing.patch` (EGP: GCC warning set, see the commit)
- `0005-implicit-array-size-bound.patch` (EGP: bug fix, see the commit)
- `0007-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0008-tolower-unsigned-char.patch` (EGP: MSVC warning set, see the commit)
- `0009-remove-warning-silencers.patch` (EGP: removes the obsolete or off-by-default C4786/C4514 pragmas and the preprocessor sources' `_CRT_SECURE_NO_WARNINGS` defines, which hid no deprecated calls, see the commit)
- `0010-remove-c4201-pragma.patch` (EGP: removes the `#pragma warning(disable : 4201)` in `Include/Common.h`, which had no push/pop; glslang has no anonymous structs, only anonymous unions, which are standard C++, so no code changes, see the commit)
- `0011-bison-initialized-yylval.patch` (EGP: removes the bison skeleton's GCC `_Pragma` silencers in `glslang_tab.cpp` (`-Wuninitialized`, `-Wmaybe-uninitialized`, `-Wuseless-cast`): `yylval` always starts from the zeroed `yyval_default`, which non-GCC compilers already did, so there is no uninitialized read to hide, see the commit)
- `0012-physical-storage-access-chain-type.patch` (EGP: read the result type from the SPIR-V access-chain instruction)


## graphite

- Upstream: https://github.com/silnrsi/graphite
- Version: 1.3.15 (ca8d821e60a15b6c24e404c9086992c975d8e1cf, 2026)
- License: MIT

Files extracted from upstream source:

- The `include` folder
- The `src` folder (minus `CMakeLists.txt` and `files.mk`)
- `COPYING`

Patches:

- `0001-warning-set-fixes.patch` (EGP: GCC warning set; `Vector<T>` relocates non-trivially-copyable elements by move-construction instead of `realloc`/`memmove`, and `SlotJustify` is copied field by field)
- `0002-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0003-pass-bits-32.patch` (EGP: bug fix: a font's glyph attribute aPassBits sets bit i to let pass i (i < 32) be skipped, and `Silf::runGraphite` skips the pass when bit i of `Segment::passBits()` is set (unless it is a collision pass). The segment kept those bits in a uint8 and merged the high 16-bit half as zero, so passes 8-31 were never skipped; the bits are now uint32 and both halves merge as one value. The commit message (155f88419) states the skip rule the wrong way round; the code and this row are right, see the commit)
- `0004-feature-index-16.patch` (EGP: bug fix, see the commit)
- `0005-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit; its `Silf::findClassIndex` hunk, which ed28256c6 committed with it, is recorded separately as 0011)
- `0006-saturating-stores.patch` (EGP: bug fix, see the commit)
- `0007-feature-value-width.patch` (EGP: bug fix, see the commit)
- `0008-maybe-unused-cleanup.patch` (EGP: maybe_unused cleanup, see the commit)
- `0009-unsigned-slot-attributes.patch` (EGP: bug fix, see the commit)
- `0010-remove-warning-silencers.patch` (EGP: removes the MSVC C4800/C4355 (off by default at /W4) and GCC `-Wunused-parameter` pragmas, which hid nothing, see the commit)
- `0011-find-class-index-in-range.patch` (EGP: bug fix, committed inside ed28256c6: `Silf::findClassIndex` returns a uint16, but a linear class longer than 65535 entries could match at an index that wrapped; the search now stops at index 65534, so a found index always fits and 0xFFFF (the value -1 had) means not found)

## grisu2

- Upstream: https://github.com/simdjson/simdjson/blob/667d0ed3c77f55cbda2082b034168d69898d1f88/src/to_chars.cpp
- Version: git (667d0ed3c77f55cbda2082b034168d69898d1f88, 2025)
- License: Apache and MIT

Files extracted from upstream source:

- Extract `src/to_chars.cpp` as `grisu2.h`, preserving its missing final newline
  before applying the Godot patch. The final upstream revision containing
  Grisu2 (`c78380911e56c78e027030ddec67fcc8f0bf25c6`) has the same source blob.

`LICENSE` and `README.md` are Godot files and should be preserved on updates.

Patches:

- `0001-godot-changes.patch` ([GH-98750](https://github.com/godotengine/godot/pull/98750))


## harfbuzz

- Upstream: https://github.com/harfbuzz/harfbuzz
- Version: 15.2.0 (6cbd05a78cee04c96406203628c89ce052074264, main)
- License: MIT

Files extracted from upstream source:

- `AUTHORS`, `COPYING`, `THANKS`
- From the `src` folder, recursively:
  - All the `.cc`, `.h`, `.hh` files
  - Except `main.cc`, `harfbuzz*.cc`, `harfrust.cc`, `failing-alloc.c`, `test*.cc`, `hb-gpu*.*`, `hb-wasm*.*`, `hb-harfrust.cc`, `wasm/*`, `ms-use/*`, `rust/*`

Patches:

- `0001-warning-set-fixes.patch` (EGP: GCC warning set, see the commit)
- `0002-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0003-truncation-ot-tables.patch` (EGP: real bugs found by MSVC /W4, see the commit)
- `0004-truncation-ot-graph.patch` (EGP: real bugs found by MSVC /W4, see the commit)
- `0005-truncation-cff-aat-api.patch` (EGP: real bugs found by MSVC /W4, see the commit)
- `0006-msvc-warning-set.patch` (EGP: MSVC /W4 warning set, see the commit)
- `0008-kerx-unattached-mark-offsets.patch` (EGP: checks the direction-aware attachment distance in a wider integer before changing the existing attachment and offsets)
- `0009-glyph-array-byte-size.patch` (EGP: real bug found in review, see the commit)
- `0011-math-connector-overlap-unsigned.patch` (EGP: real bug found in review, see the commit)
- `0012-instancing-16-bit-overflow.patch` (EGP: real bug found in review, see the commit)
- `0013-graph-split-limit-before-change.patch` (EGP: bug found in review, see the commit)
- `0014-check-assign-class-targets.patch` (EGP: MSVC /W4 warning set follow-up, build fix, see the commit)
- `0015-check-assign-copy-only-wrappers.patch` (EGP: MSVC /W4 warning set follow-up, build fix, see the commit)
- `0016-remove-warning-silencers.patch` (EGP: removes every MSVC `#pragma warning(disable)` and GCC `diagnostic ignored` line (`hb.hh` 4068, -Wpragmas, the TODO and "ignored intentionally" lists, -Wmaybe-uninitialized and -Wuninitialized; -Wcast-align in `hb-algs.hh`, `hb-bit-set.hh`, `hb-machinery.hh` and `hb-mutex.hh`; 4200 and 4800; -Wunused-macros; the ICU, CoreText, kbts and Uniscribe blocks). The upstream error and warning lists stay, with the names GCC does not know for C++ moved under `__clang__`; Uniscribe casts `GetProcAddress` results through `void (*) ()`, see the commit)
- `0017-hb-unused-standard-attribute.patch` (EGP: `HB_UNUSED` is the standard `[[maybe_unused]]` for every compiler instead of MSVC's `__pragma(warning(suppress: 4100 4101 4189))`, which silenced the whole next statement, see the commit)
- `0018-unused-parameter-as-warning.patch` (EGP: `-Wunused-parameter` is reported as a warning, not an error, under hb.hh's `error "-Wunused"`, so an unused parameter no longer stops the GCC build, see the commit)
- `0019-hb-unused-only-where-conditional.patch` (EGP: parameters no configuration uses are unnamed; `HB_UNUSED` stays only on names some configuration leaves unused and stands at the front of a declaration or right after its name, see the commit)
- `0020-gcc-warning-set.patch` (EGP: fixes the GCC warnings the removed ignore lists hid: shadowing parameters renamed, a missing initializer, `>>` in template argument lists, unused parameters, and `-Wmissing-prototypes` moved under `__clang__`, see the commit)
- `0021-lookup-variation-table-tag.patch` (EGP: use the renamed table-tag array in feature-variation lookup)

## icu4c

- Upstream: https://github.com/unicode-org/icu
- Version: 80.0.1 (37111b824325da8a7d0500c7073372d2d65c0334, main)
- License: Unicode

Files extracted from upstream source:

- The `common` folder, except `BUILD.bazel`, `Makefile.in`, `common.rc`,
  `common*.vcxproj*`, `rbbicst.pl`, `rbbirpt.txt` and `sources.txt`
- `scriptset.*`, `ucln_in.*`, `uspoof.cpp` and `uspoof_impl.*` from the `i18n` folder
- `uspoof.h` from the `i18n/unicode` folder
- `LICENSE`

Generate `icudt_godot.dat` from the full source and data in the same pinned
archive. The development snapshot does not need a separate data archive.
Use the eight additive filters in `godot_data.json` in strict JSON form if
Python has no Hjson reader.

1. In a separate native Linux build directory, run the pinned source
   `icu4c/source/runConfigureICU Linux/gcc` and `make` to build the tools.
2. Reconfigure the same directory with `ICU_DATA_FILTER_FILE` set to the
   absolute filter path and add `--with-data-packaging=common`. Move the
   bootstrap `data/out` aside.
3. With `LD_LIBRARY_PATH="$PWD/lib:$PWD/stubdata"`, run `make -C data` and
   inspect `data/out/icudt80l.dat` with the matching `bin/icupkg --list`.
   Copy the little-endian package to `thirdparty/icu4c/icudt_godot.dat`.

The committed package has 60 entries, 4,400,336 bytes, and SHA-256
`4f0f0c028c641f5bf08b40c0413d902aa0f52efd62d9548cd9a79b31dc52665a`.
ICU 80 embeds core Unicode properties in the common library. Its data
filter reports `uprops` as unknown when using the existing filter.

Patches:

- `0001-ustr-literals.patch` ([GH-124792](https://github.com/godotengine/godot/pull/124792))
- `0002-tuple-include.patch` ([GH-124792](https://github.com/godotengine/godot/pull/124792))
- `0003-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0004-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0005-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0006-utext-length-limit.patch` (EGP: bug fix: `RuleBasedBreakIterator` keeps break positions in int32_t, so `setText(UText*)` and `refreshInputText(UText*)` reject text longer than INT32_MAX with U_INDEX_OUTOFBOUNDS_ERROR instead of letting the positions overflow. Cost: both now call `utext_nativeLength` when the text is set, which for a UText whose length is not yet known (such as NUL-terminated UTF-8) scans the whole text once; accepted to rule out the int32 overflow, see the commit)
- `0007-remove-warning-silencers.patch` (EGP: removes the never-called `uprv_UnicodeStringDummy` and its GCC `-Wunused-function` pragma, see the commit)
- `0008-memcpy-null-check-without-pragma.patch` (EGP: removes the clang/GCC `-Waddress` `_Pragma` silencers from `uprv_memcpy` and `uprv_memmove` in `cmemory.h`: the debug NULL asserts go through `uprv_isNonNull(const void *)`, so an array argument converts to a pointer first and there is no always-true address comparison, see the commit)


## jolt_physics

- Upstream: https://github.com/jrouwe/JoltPhysics
- Version: 5.7.0+git (cdd8a157201ff4268b6d7158fcc42004a1b81b3b, master)
- License: MIT

Files extracted from upstream source:

- All files in `Jolt/`, except `Jolt/Jolt.cmake`, any files dependent on `ENABLE_OBJECT_STREAM` as seen in `Jolt/Jolt.cmake` and the `Jolt/Physics/Hair/`, `Jolt/Compute/` and `Jolt/Shaders/` folders.
- `LICENSE`

Patches:

- `0001-warning-set.patch` (EGP: removes Jolt's GCC and MSVC warning suppression so EGP's warning set, see warnings.lua, applies to Jolt; fixes for the warnings this exposes are added to this patch as the Linux and Windows builds report them. Public API changes: `EPathRotationConstraintType::Free` is `Unconstrained` and `EStateRecorderState::Constraints` is `ConstraintStates` (GCC -Wshadow against `JPH::Free` and the `Constraints` array type); `Color` holds its channels as plain members, without the `mU32` union member (MSVC C4201))
- `0002-validate-contact-cache.patch` (EGP: adds `PhysicsSystem::ValidateContactCacheForAllBodies()`, which resets every body's InvalidateContactCache flag as the end of a step does. Jolt's SaveState does not record that flag, so the 2D adapter's rollback restore clears it and puts back its own record of the pending invalidations.)
- `0003-vehicle-tester-lock-check.patch` (EGP: the vehicle collision testers skip a hit whose body cannot be locked, instead of only asserting that the lock succeeded. Jolt main has no such check; GCC reported -Wstringop-overflow on the possibly null body.)

Build settings (EGP):

- Jolt, `modules/jolt_physics` and the 2D adapter are built with `JPH_CROSS_PLATFORM_DETERMINISTIC`, `JPH_USE_SSE4_1` and `JPH_USE_SSE4_2` (see `jolt_defines()` in `xmake/graph.lua`), by the owner's decision PLAN-C D1; upstream Godot sets none of them. The SSE4.2 paths need no new CPU: the engine already refuses to start without SSE4.2.
- What this gives: with the same Jolt source and patches, the same defines and EGP's compiler flags (GCC `-ffp-contract=off`, MSVC default `/fp:precise`, no FMA), the same physics calls made in exactly the same order with the same inputs and step sizes produce the same Jolt simulation state on x86-64 Linux (GCC) and x86-64 Windows (MSVC).
- What it does not give: equal results across different Jolt versions, patches or defines, or on other CPU architectures; determinism of Godot-side code outside Jolt; a stable order of broad-phase query results, narrow-phase query hits, contact and other listener callbacks, or active-body lists. Jolt calls this mode less tested than the default and verifies it upstream on AVX2 builds, not on EGP's SSE4.2 build. EGP does not claim the guarantee until its own Linux-against-Windows state-hash gate passes.


## libjpeg-turbo

- Upstream: https://github.com/libjpeg-turbo/libjpeg-turbo
- Version: 3.2.3 (a09e1684e478f24a7d37b2413e4e4367b0157541, main)
- License: BSD-3-Clause and IJG

Files extracted from upstream source:

- `src/*.{c,h}` except for:
  * `bmpsizetest.c cdjpeg.c cjpeg.c djpeg.c example.c jcdiffct.c jclhuff.c jclossls.c jcstest.c jddiffct.c jdlhuff.c jdlossls.c jlossls.h jpegtran.c rdbmp.c rdcolmap.c rdgif.c rdjpgcom.c rdpng.c rdppm.c rdswitch.c rdtarga.c strtest.c tjbench.c tjcomp.c tjdecomp.c tjtran.c tjunittest.c tjutil.c wrbmp.c wrgif.c wrjpgcom.c wrpng.c wrppm.c wrtarga.c`
- `simd/{jsimd.h,jsimdconst.h,jsimddct.h}`
- `LICENSE.md`
- `README.ijg`

Patches:

- `0001-cmake-generated-headers.patch` ([GH-104347](https://github.com/godotengine/godot/pull/104347))
  * Compare with CMake-generated headers to bump version and added potential new config values.
- `0002-disable-16bitlossless.patch` ([GH-104347](https://github.com/godotengine/godot/pull/104347))
- `0003-remove-bmp-ppm-support.patch` ([GH-104347](https://github.com/godotengine/godot/pull/104347))
- `0004-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0005-msvc-warning-set.patch` (EGP: MSVC /W4 warning set, see the commit)
- `0006-named-unused-parameters.patch` (EGP: MSVC C compiler build fix, see the commit)


## libktx

- Upstream: https://github.com/KhronosGroup/KTX-Software
- Version: git after 4.4.2 (186a0b4a3a02f4c3606344f83c4e246033799a63, main)
- License: Apache 2.0

Files extracted from upstream source:

- `LICENSE.md`
- `lib/include/{ktx.h,ktxvulkan.h}` staged in `include/`. Keep the
  copy of `external/dfdutils/KHR/khr_df.h` in `include/KHR/`.
- `external/dfdutils/LICENSE.adoc` as `LICENSE.dfdutils.adoc`
- `external/dfdutils/LICENSES/Apache-2.0.txt`
- `external/dfdutils/{KHR/,dfd.h,colourspaces.c,createdfd.c,interpretdfd.c,printdfd.c,queries.c,dfd2vk.inl,vk2dfd.*}`
- The following `lib/src/` files staged directly in `lib/`:
  `basis_sgd.h`, `basis_transcode.cpp`, `checkheader.c`, `filestream.*`,
  `formatsize.h`, `gl_format.h`, `hashlist.c`, `ktxint.h`, `memstream.*`,
  `miniz_wrapper.cpp`, `swap.c`, `texture*`, `uthash.h`, `vk_format.h`,
  `vkformat_check*.c`, `vkformat_enum.h`, and `vkformat_typesize.c`.
  Keep the external Basis Universal 2.50 integration. Omit bundled Basis
  and the optional ETC decoder.
- `other_include/KHR/`
- `utils/unused.h`

Patches:

- `0001-external-basisu.patch` ([GH-76572](https://github.com/godotengine/godot/pull/76572))
- `0002-disable-astc-block-ext.patch` ([GH-76572](https://github.com/godotengine/godot/pull/76572))
- `0004-printdfd-identical-branches.patch` (EGP: GCC warning set, see the commit)
- `0005-remove-warning-silencers.patch` (EGP: removes the GCC fallthrough/-Wextra pragmas (uthash `HASH_JEN` marks its fall-throughs with `UTHASH_FALLTHROUGH`) and the `_CRT_SECURE_NO_WARNINGS` defines; KTX1 orientation parsing uses `sscanf_s` under MSVC, see the commit)
- `0006-vendored-source-layout.patch` (EGP: adjusts the dfdutils include for the retained flat source layout)


## libogg

- Upstream: https://github.com/xiph/ogg
- Version: 1.3.6 development snapshot (06a5e0262cdc28aa4ae6797627a783b5010440f0, main)
- License: BSD-3-Clause

Files extracted from upstream source:

- `src/*.{c,h}`
- `include/ogg/*.h` in `ogg/` (run `configure` to generate `config_types.h`)
- `COPYING`


## libpng

- Upstream: https://github.com/pnggroup/libpng
- Version: 1.6.60.git (ee7100989ae8d66b35ba400ee489d9cfb8d72dc2, master)
- License: libpng/zlib

Files extracted from upstream source:

- All `.c` and `.h` files of the main directory, apart from `example.c` and `pngtest.c`
- `arm/`, `intel/`, `loongarch/`, and `powerpc/` folders, except `arm/filter_neon.S` and `.editorconfig` files
- `scripts/pnglibconf.h.prebuilt` as `pnglibconf.h`
- `LICENSE`

Patches:

- `0001-plte-identical-branches.patch` (EGP: GCC warning set, see the commit)
- `0002-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)

## libtheora

- Upstream: https://github.com/xiph/theora
- Version: 1.2.0 development snapshot (28fd5ec77f0ad0e07a371cef1047828116f6bd8a, main)
- License: BSD-3-Clause

Files extracted from upstream source:

- All `.c` and `.h` files in `lib/`, except `arm/` and `c64x/` folders
- `include/theora/` minus `Makefile.am`
- `COPYING` and `LICENSE`

Patches:

- `0001-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0002-vp3-compatible-nonzero.patch` (EGP: real bug found by MSVC /W4, see the commit)
- `0003-compat-config-size.patch` (EGP: real bug found by MSVC /W4, see the commit)
- `0004-comment-length.patch` (EGP: real bug found by MSVC /W4, see the commit)
- `0005-msvc-warning-set.patch` (EGP: MSVC /W4 warning set, see the commit)
- `0006-named-unused-parameters.patch` (EGP: MSVC C compiler build fix, see the commit)
- `0007-named-unused-parameters-x86.patch` (EGP: MSVC C compiler build fix, see the commit)
- `0008-remove-warning-silencers.patch` (EGP: removes the MSVC 4799 and 4554 and GCC `-Wparentheses` silencers in `internal.h` and adds the parentheses those warnings ask for (443 pairs in 25 files), which only spell out the precedence C already applies, see the commit)


## libvorbis

- Upstream: https://github.com/xiph/vorbis
- Version: 1.3.7 development snapshot (1b75110b5a2754ba1931d82dd83cb822b266a21d, main)
- License: BSD-3-Clause

Files extracted from upstream source:

- `lib/*` except from: `CMakeLists.txt`, `lookups.pl`, `Makefile.*`, `misc.c`
- `include/vorbis/` minus `Makefile.am`
- `COPYING`

Patches:

- `0001-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0002-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0003-granule-trim-int64.patch` (EGP: real bug found by MSVC /W4, see the commit)
- `0004-fseek-64-bit-on-windows.patch` (EGP: real bug found by MSVC /W4: 64-bit seeks in the stdio callbacks on Windows. Files over 2 GB still do not open through ov_open/ov_fopen there, because the public tell_func returns long. EGP does not use vorbisfile)
- `0005-refuse-oversized-comment.patch` (EGP: real bug found by MSVC /W4, see the commit)
- `0006-msvc-warning-set.patch` (EGP: MSVC /W4 warning set, see the commit)


## libwebp

- Upstream: https://chromium.googlesource.com/webm/libwebp/
- Version: 1.6.0 development snapshot, SharpYUV 0.4.2 (7dbad401961690e1803006f638add386ac38e6c4, main)
- License: BSD-3-Clause

Files extracted from upstream source:

- `src/` and `sharpyuv/` except for `.am`, `.rc` and `.in` files. Include
  `src/utils/bounds_safety.h` and compile `sharpyuv/sharpyuv_avx2.c` when
  the target enables WebP AVX2.
- `AUTHORS`, `COPYING`, `PATENTS`

Patches:

- `0001-msvc-node-debug-rename.patch` ([GH-75769](https://github.com/godotengine/godot/pull/75769))
- `0002-msvc-arm64-fpstrict.patch` ([GH-94655](https://github.com/godotengine/godot/pull/94655))
- `0005-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0006-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)


## linuxbsd_headers

The following table records the current pins for the refreshed header
subsets. See `linuxbsd_headers/README.md` for the remaining subsets.

| Subset | Version | Upstream revision |
| --- | --- | --- |
| ALSA | 1.2.17pre1 | `8b5f6c1a6c36646c4efd749c7a4f5103e7f669af` |
| PulseAudio | v17.0-139-g5ec2a | `5ec2aec56abe49d114238f45d20ef1cebcf9b75c` |
| speech-dispatcher | 0.12.0 | `019abfa67049a40656f44396eedcc51fced56f4b` |
| D-Bus | 1.16.99-alpha | `02ed952ed07d1264a94fc4e4a6e7d6186b51ab8b` |
| fontconfig | 2.19.0 project, 2.18.3 header | `e29313a189b7f87ce49c37ef4b64182abdb8b161` |
| libudev (systemd) | Git snapshot | `edac1094f1fda563ca173a78371957876b708c35` |
| xkbcommon | 1.14.0-beta2 | `7968fccc6a5631a5f045d3fb33064f5e67135e91` |
| xorgproto | 2026.1 | `cf372ed67f95eefd607c5648cbee8bd3f053246c` |
| Xlib | 1.8.14 | `1b169059efaf9d52f31bf5f25a3f9eece2c2e955` |
| Xcursor | 1.2.3 | `984085b74e04a47d1f1376744d3da570cbdfb4fb` |
| Xext | 1.3.7 | `870ee96a104713501a4b4db312f7cbf6f4bba7e3` |
| Xfixes | 6.0.2 | `993a1d37014fdcd0c89791927219a0daa759e77b` |
| Xi | 1.8.4 | `579d6ad3315382889d1801b55acbfa77869ab2c4` |
| Xrandr | 1.5.5 | `4f326b30f780413efdbc06f7baa2e7f7d6b1a87c` |
| Xrender | 0.9.13 | `7f64a04488203ad2058453f209b7a115f73e5ceb` |

The refreshed subset adds `X11/Xresource.h` for Xutil and
`xkbcommon/xkbcommon-status.h`. D-Bus uses the x86_64 LP64 values in its
generated header and retains the Ubuntu AppArmor error constant. Xcursor
uses the version from upstream `configure.ac`. Fontconfig uses the cache
constants from upstream Meson metadata.

For ALSA, preserve `global.h`, `alisp.h`, and `sound/` from the 1.1.3
snapshot `7e86c8c56fba6fd8cdb57ee97aaa731c351a8892` for the loader ABI.
The new subset adds UMP headers and regenerates `asoundlib.h` and
`version.h` from upstream release inputs. Keep
`0002-freebsd-sys-endian.patch`; the musl include fix is upstream.
Generate PulseAudio `version.h` for 17.0.0, API 12, protocol 35, and
speech-dispatcher `libspeechd_version.h` from its configure version.
Keep the libdecor 0.2.5 and Wayland client header 1.21.0 pins.


## manifold

- Upstream: https://github.com/elalish/manifold
- Version: 4.1.0-alpha.0 (0f6bf5200da9ead9f194d1dd2042d76df1dded94, master)
- License: Apache 2.0

Files extracted from upstream source:

- `src/` and `include/`, including `cross_section.h` and excluding `CMakeLists.txt`
- `AUTHORS` and `LICENSE`

Apply `0001-egp-manifold.patch` from the engine root to the clean subset.
It includes the version header derived from upstream `cmake/version.h.in`
and `CMakeLists.txt`, along with the EGP warning and input-validation fixes.


## mbedtls

- Upstream: https://github.com/Mbed-TLS/mbedtls
- Version: 4.1.2 maintenance snapshot (1ecd682e5f6f10fa12edd9d8c076d181c3b3f4c9, mbedtls-4.1)
- License: Apache 2.0

Matching inputs from the upstream Git links:

- TF-PSA-Crypto: `e4b190bb89eaba02483da3b2865197263d38662a`
- Mbed TLS framework: `f186224369e079d1934fa3d1e7ee1c97feed5c5a`
- TF-PSA-Crypto nested framework: `ced31491c5ec907a6be533512f19dc1779230ac1`

Update instructions:

- If you are updating from git sources and not an official release tarball you must first
  run the following scripts from the mbedTLS source directory:
  - `scripts/make_generated_files.py`
  - `tf-psa-crypto/scripts/generate_config_checks.py`
  - `tf-psa-crypto/scripts/generate_driver_wrappers.py`

Files extracted from the prepared upstream source tree:

- Relevant headers and library files via the script in `thirdparty/mbedtls/extract_mbedtls_sources.py`
- `LICENSE` (edited to keep only the Apache 2.0 variant)
- Added 3 headers `godot_mbedtls_config.h`, `godot_psa_config.h` and `threading_alt.h` in `thirdparty/mbedtls/godot` for build configuration
- Added `thirdparty/mbedtls/godot/godot_mbedtls_platform.cpp` to implement some mbedTLS platform functions using Godot-native APIs

Patches:

- `0001-fix-msvc-light.patch` ([GH-124014](https://github.com/godotengine/godot/pull/124014))
- `0002-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0003-ssl-set-cid-enable-check.patch` (EGP: bug fix, see the commit)
- `0004-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0005-remove-warning-silencers.patch` (EGP: removes the C4146, `-Wredundant-decls` and `-Wvla` pragmas (`mbedtls_ct_bool` negates as `0 - x`) and both `_CRT_SECURE_NO_DEPRECATE` defines; under MSVC files open through `mbedtls_fopen` (`_fsopen` with `_SH_DENYNO`, as `fopen` does) and `mbedtls_setbuf` uses `setvbuf`, and `x509write_crt.c` copies the length-checked times with `memcpy`, see the commit)
- `0006-gcm-assume-and-msvc-maybe-unused.patch` (EGP: removes the GCC `-Wstringop-overflow=0` pragmas in `gcm.c` in favour of `MBEDTLS_ASSUME(use_len <= 16)`, as `cmac.c` already does, and the MSVC `MBEDTLS_MAYBE_UNUSED` `__pragma(warning(suppress:4189))`, which can only act on C4189 (an unused local variable), while the macro marks file-scope tables and variables, `static inline` functions in `ecp.c` and three `static` functions in `aes.c`, none of which C4189 covers; if MSVC reports C4505 for one of those `aes.c` functions in a configuration that leaves it unused, the old pragma never hid that either, see the commit)


## meshoptimizer

- Upstream: https://github.com/zeux/meshoptimizer
- Version: 1.3 (67a14bf4845963b35b67f857234ab3baf62260d9, master)
- License: MIT

Files extracted from upstream repository:

- All files in `src/`
- `LICENSE.md`


## minizip

- Upstream: https://github.com/madler/zlib
- Version: 1.1 (64-bit) from zlib 1.4 (99623ef7097352da7993ba614161fd6a311e046e, master)
- License: zlib

Files extracted from the upstream source:

- From `contrib/minizip`:
  `{crypt.h,ints.h,ioapi.{c,h},skipset.h,unzip.{c,h},zip.{c,h}}`
  `MiniZip64_info.txt`

Patches:

- `0001-godot-seek.patch` ([GH-10428](https://github.com/godotengine/godot/pull/10428))
- `0002-seek-sign-compare.patch` (EGP: GCC warning set; behaviour change: `unzSeekCurrentFile` rejects a negative position with `UNZ_PARAMERROR`)
- `0003-remove-crt-secure-no-warnings.patch` (EGP: removes the `_CRT_SECURE_NO_WARNINGS` define; its only `fopen` users are already under `#if 0`, see the commit)


## misc

Collection of single-file libraries used in Godot components.

- `bcdec.h`
  * Upstream: https://github.com/iOrange/bcdec
  * Version: git (80859ed3b7afb1c527a2a99d70c61457bea72d0c, 2026)
  * License: MIT or Unlicense
- `cubemap_coeffs.h`
  * Upstream: https://research.activision.com/publications/archives/fast-filtering-of-reflection-probes
    Files https://www.activision.com/cdn/research/coeffs_const_8.txt (`low_quality_coeffs`)
    and https://www.activision.com/cdn/research/coeffs_quad_32.txt (`high_quality_coeffs`)
    (retrieved February 2020)
  * Modifications: HLSL `float4` arrays converted to C++ `float` arrays.
  * License: MIT
- `fastlz.{c,h}`
  * Upstream: https://github.com/ariya/FastLZ
  * Version: 0.5.0 (b1342dabcf5257ab303743c9332fe75e9147a011, master)
  * License: MIT
- `FastNoiseLite.h`
  * Upstream: https://github.com/Auburn/FastNoiseLite
  * Version: 1.1.1 (785f37a9ad76e283586a379675085f2063ae03f7, master)
  * License: MIT
  * Patches:
    - `FastNoiseLite-0001-namespace-warnings.patch` ([GH-88526](https://github.com/godotengine/godot/pull/88526))
    - `FastNoiseLite-0002-wrapping-prime-steps.patch` (EGP: removes 0001's GCC `-Waggressive-loop-optimizations` pragma and fixes its cause: FastNoiseLite's hashing overflows `int` by design, which is undefined behaviour for signed arithmetic. Every such step now goes through `WrapAdd`, `WrapSub`, `WrapMul` and `WrapShl`, which compute in `unsigned int` and convert back: the hash multiplies and shift, the coordinate priming and prime offsets in every noise type and the domain warp, and the fractal seed steps. The engine is C++17, where that conversion is implementation-defined; GCC and MSVC define it as modulo 2^32, so the noise is unchanged)
- `ok_color.h`
  * Upstream: https://github.com/bottosson/bottosson.github.io/blob/master/misc/ok_color.h
  * Version: git (7561fbab5c8b982020ed212aebb0b8620c44b228, 2025)
  * License: MIT
  * Patches:
    - `ok_color-0001-godot-changes.patch` ([GH-59786](https://github.com/godotengine/godot/pull/59786), [GH-77036](https://github.com/godotengine/godot/pull/77036))
    - `ok_color-0002-srgb_to_okhsl_precision.patch` ([GH-104112](https://github.com/godotengine/godot/pull/104112))
- `ok_color_shader.h`
  * https://www.shadertoy.com/view/7sK3D1
  * Version: 2021-09-13
  * License: MIT
- `pcg.{cpp,h}`
  * Upstream: https://www.pcg-random.org/download.html (minimal C implementation)
    and https://github.com/imneme/pcg-c-basic
  * Version: git (bc39cd76ac3d541e618606bcc6e1e5ba5e5e6aa3, 2014)
  * License: Apache 2.0
  * Modifications: `pcg32_random_r` from the minimal C implementation, `pcg32_srandom_r`
    and `pcg32_boundedrand_r` from `pcg_basic.c`, Godot-specific header guard and includes.
- `polypartition.{cpp,h}`
  * Upstream: https://github.com/ivanfratric/polypartition
  * Version: git (b000a4a2a72b46e1305fb6e95b080448d7c12049, master)
  * License: MIT
  * Patches:
    - `polypartition-0001-godot-types.patch` (2185c018f, keeps Godot point and container types, the configured square root, and safe copy assignment)
    - `polypartition-0002-shadow-warning.patch` ([GH-66808](https://github.com/godotengine/godot/pull/66808))
- `qoa.{c,h}`
  * Upstream: https://github.com/phoboslab/qoa
  * Version: git (e01e0657aa2759c920c13515b98aec67c712168a, master)
  * License: MIT
  * Modifications: Added implementation through `qoa.c` with `QOA_NO_STDIO`.
- `r128.{c,h}`
  * Upstream: https://github.com/fahickman/r128
  * Version: 1.6.4 (4d01317f4d7bb8dfc08a0acd3379a7c06cffcf54, main)
  * License: Public Domain or Unlicense
  * Modifications: Added implementation through `r128.c`.
- `smaz.{c,h}`
  * Upstream: https://github.com/antirez/smaz
  * Version: git (2f625846a775501fb69456567409a8b12f10ea25, 2012)
  * License: BSD-3-Clause
  * Modifications: License included in header.
  * Patches:
    - `smaz-0001-write-string-warning.patch` ([GH-8572](https://github.com/godotengine/godot/pull/8572))
    - `smaz-0002-decompress-input-bounds.patch` ([GH-124701](https://github.com/godotengine/godot/pull/124701))
- `smolv.{cpp,h}`
  * Upstream: https://github.com/aras-p/smol-v
  * Version: git (6303e979b59153ee7007fd14e06d3fed8687b64c, main)
  * License: Public Domain or MIT
- `stb_rect_pack.h`
  * Upstream: https://github.com/nothings/stb
  * Version: 1.02 (21866938dc8288aec83f31bb02e655a0d3847cd7, master)
  * License: Public Domain or Unlicense or MIT
- `yuv2rgb.h`
  * Upstream: http://wss.co.uk/pinknoise/yuv2rgb/ (`yuv2rgb003.zip`)
  * Version: 003 (2011)
  * License: BSD
  * Modifications: Table from `yuv2rgb16tab.c` and C implementations from
    `yuv4*rgb8888c.c` combined in a single header, with byte-wise pixel stores.

Patches:

- `0001-unused-parameters.patch` (EGP: GCC warning set, including SMOL-V)
- `0002-warning-set.patch` (EGP: GCC warning set: const string tables, fallthrough annotations, and shadowing)
- `0003-msvc-warning-set.patch` (EGP: MSVC warning set, including FastLZ alignment-safe loads and copies, bounded casts, and preservation of short literal blocks. The rebased patch also normalizes two QOA whitespace lines.)

## msdfgen

- Upstream: https://github.com/Chlumsky/msdfgen
- Version: 1.13.1 (231498ffac0961fb444197c438363e5364aba200, master)
- License: MIT

Files extracted from the upstream source:

- `msdfgen.h`
- Files in `core/` folder, minus `export-svg.*` and `save-*.*` files
- `LICENSE.txt`

Patches:

- `0001-remove-unused-save-features.patch` ([GH-113965](https://github.com/godotengine/godot/pull/113965))
- `0002-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0003-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0004-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0005-remove-crt-secure-no-warnings.patch` (EGP: removes the `_CRT_SECURE_NO_WARNINGS` define; shape-description parsing uses `fscanf_s` under MSVC, see the commit)


## openxr

- Upstream: https://github.com/KhronosGroup/OpenXR-SDK
- Version: 1.1.65 (85a39376e484b31e36e5dc54f956715fd2b10596, main, retained files byte-identical to the prior pin)
- License: Apache 2.0

Files extracted from upstream source:

- `include/`
- `src/common/`
- `src/loader/`
- `src/*.{c,h}`
- `src/external/jsoncpp/include/`
- `src/external/jsoncpp/src/lib_json/`
- `src/external/jsoncpp/{AUTHORS,LICENSE}`
- `LICENSE` and `COPYING.adoc`

Exclude:

- `src/external/android-jni-wrappers` and `src/external/jnipp` (not used yet)
- Obsolete `src/xr_generated_dispatch_table.{c,h}`
- All CMake stuff: `cmake/`, `CMakeLists.txt` and `*.cmake`
- All Gradle stuff: `*gradle*`, `AndroidManifest.xml`
- All following files (and their `.license` files):
  `*.{def,expsym,in,json,map,pom,rc,txt}`
- All dotfiles

Additional:
- Update `openxrLoaderVersion` in `platform/android/java/app/config.gradle`

Patches:

- `0001-remove-try-catch.patch` ([GH-123123](https://github.com/godotengine/godot/pull/123123))
- `0002-remove-warning-silencers.patch` (EGP: removes the warning pragmas in the bundled jsoncpp (C4251/C4275 cannot fire in the static build; C4996 and C4702 had nothing to hide) and the loader's `_CRT_SECURE_NO_WARNINGS` defines; `strncpy` becomes a zero-padding copy helper with the same bytes, and `sscanf` uses `sscanf_s` under MSVC, see the commit)


## pcre2

- Upstream: https://github.com/PCRE2Project/pcre2
- Version: 10.51-DEV (4f51bb7a506f8e2c7b89cfe08a8c07c832f5ad50, main)
- License: BSD-3-Clause WITH PCRE2-exception

Files extracted from upstream source:

- Files listed in the file `NON-AUTOTOOLS-BUILD` steps 1-4
- All `.h` files in `src/` apart from `pcre2posix.h`, `pcre2_printint_inc.h`, `pcre2test_inc.h`
- `src/pcre2_compile_cgroup.c`
- `src/pcre2_match_next.c`
- `src/pcre2_{jit_char,jit_match,jit_misc,jit_simd,ucptables}_inc.h`
- `deps/sljit/sljit_src` from the PCRE2 gitlink to https://github.com/zherczeg/sljit
  at `901c3dc5d3d8c3636d445b8e787d4a2115f981a0`
- `AUTHORS.md` and `LICENCE.md`

Patches:

- `0001-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)


## recastnavigation

- Upstream: https://github.com/recastnavigation/recastnavigation
- Version: 1.6.0 (9f4ce64458dfae86e1239c525ddc219c4e9e06f1, main)
- License: zlib

Files extracted from upstream source:

- `Recast/` folder without `CMakeLists.txt`
- `License.txt`


## re-spirv

- Upstream: https://github.com/renderbag/re-spirv
- Version: git (29a77fca357567d00aa37b8ffde19c19cfe477c4, 2026)
- License: MIT

Files extracted from upstream source:

- `re-spirv.cpp`
- `re-spirv.h`
- `LICENSE`

Patches:

- `0001-warning-set.patch` (EGP: GCC warning set, see the commit)
- `0002-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0003-source-extension.patch` handles source extension strings as debug metadata.


## rvo2

For 2D in `rvo2_2d` folder

- Upstream: https://github.com/snape/RVO2
- Version: 2.0.3+git (9f741bbed308086f835abc9c3d44c612798a9962, main)
- License: Apache 2.0

For 3D in `rvo2_3d` folder

- Upstream: https://github.com/snape/RVO2-3D
- Version: 1.1.0+git (c824c3ffb3737cda9a3a4b862fec1779ec799911, main)
- License: Apache 2.0

Files extracted from each upstream source:

- `src/*.cc` and `src/*.h`, except `RVO.h`
- `LICENSE`

Rename `.cc` to `.cpp` and suffix the basenames with `2d` or `3d`,
except `Vector2` and `Vector3`. Omit `Export.h.in`. Apply
`0001-egp-navigation.patch` from the engine root to the renamed files.
It adds both `Definitions.h` compatibility headers and preserves
the EGP navigation ownership, filtering, and stepping behavior.

## sdl

- Upstream: https://github.com/libsdl-org/SDL
- Version: 3.4.22 (4efb4a0d95e8187a77f2574d197e6843e483c5bf, release-3.4.22)
- License: Zlib
- Vendored: hidapi 0.14.0, license BSD-3-Clause

Files extracted from upstream source:

- See `thirdparty/sdl/update-sdl.sh`

Patches:

- `0001-remove-unnecessary-subsystems.patch` ([GH-106218](https://github.com/godotengine/godot/pull/106218))
- `0002-fix-libudev-dbus.patch` ([GH-108373](https://github.com/godotengine/godot/pull/108373))
- `0003-fix-cs-environ.patch` ([GH-109283](https://github.com/godotengine/godot/pull/109283))
- `0004-ios-accelerometer.patch` ([GH-120373](https://github.com/godotengine/godot/pull/120373))
- `0005-ios-link.patch` ([GH-123903](https://github.com/godotengine/godot/pull/123903))
- `0006-ios-iostream-no-prefpath.patch` ([GH-123899](https://github.com/godotengine/godot/pull/123899))
- `0007-fix-linux-getenv-unsafe.patch` ([GH-124017](https://github.com/godotengine/godot/pull/124017))
- `0008-warning-set-core.patch` (EGP: GCC warning set, see the commit)
- `0009-warning-set-core-linux.patch` (EGP: GCC warning set, see the commit)
- `0010-warning-set-hidapi.patch` (EGP: GCC warning set, see the commit)
- `0011-warning-set-joystick.patch` (EGP: GCC warning set, see the commit)
- `0012-warning-set-joystick-hidapi.patch` (EGP: GCC warning set, see the commit)
- `0013-msvc-warning-set.patch` (EGP: MSVC /W4 warning set, see the commit)
- `0014-named-unused-parameters.patch` (EGP: MSVC C compiler build fix, see the commit)
- `0015-named-unused-parameters-rest.patch` (EGP: MSVC C compiler build fix, see the commit)
- `0016-remove-warning-silencers.patch` (EGP: removes the MSVC `#pragma warning(disable)` lines (/analyze-only 6326 and 6255, 4028 and 4113 for old WGI headers, 4146, 4200, 4201, 4214, 4723, 4756) and the GCC `diagnostic ignored` lines (SDL_log.c, hidapi). Unsigned negations in `SDL_malloc.c` are written as subtractions from zero; libm constants that divide by zero or overflow on purpose are volatile, so the same results and flags come at run time; the hidapi preparsed data ends in one flexible array member instead of a union of two; `GetProcAddress` results go through `void (*)(void)`; hidapi no longer defines `_CRT_SECURE_NO_WARNINGS`, since `SDL_hidapi_windows.h` already maps its CRT string calls to SDL's. `SDL_begin_code.h` and `SDL_close_code.h` leave out the pack(8) push and pop on 64-bit MSVC, whose default is 16 but where no SDL public struct has a member aligned above 8, so no C4103 arises and no layout changes; static asserts in `SDL.c` check public struct layouts, see the commit)
- `0017-hidapi-standard-bitfields.patch` (EGP: hidapi bit-fields use standard types with the same layout (`unsigned int` for the link collection node's ULONG fields, `_Bool` for the `hid_pp_cap` flags), with size and offset asserts, instead of MSVC C4214; also corrects 0016's note on x64 packing, see the commit)


## smaa

- Upstream: https://github.com/iryoku/smaa
- Version: git (71c806a838bdd7d517df19192a20f0c61b3ca29d, 2013)
- License: MIT

Files extracted from upstream source:

- `LICENSE.txt`
- Textures generated using the Python scripts in the `Scripts` folder


## spirv-headers

- Upstream: https://github.com/KhronosGroup/SPIRV-Headers
- Version: SPIR-V 1.6, header revision 1 (ce4f29cd5a7b810166292fcf2bb0f7fb9918c60e, main)
- License: MIT

Files extracted from upstream source:

- `include/spirv/unified1/spirv.{h,hpp,hpp11}` with the same folder structure
- `LICENSE` (edited to keep only relevant license)


## spirv-reflect

- Upstream: https://github.com/KhronosGroup/SPIRV-Reflect
- Version: git (add6af02277f4dbe88319e90612cdc1721bf9815, main)
- License: Apache 2.0

Keep the selected snapshot compatible with the SPIR-V headers (see `vulkan`).

Files extracted from upstream source:

- `spirv_reflect.h`, `spirv_reflect.c`
- `LICENSE`

Patches:

- `0001-zero-size-for-sc-sized-arrays.patch` ([GH-94985](https://github.com/godotengine/godot/pull/94985))
- `0002-spirv-headers.patch` ([GH-111452](https://github.com/godotengine/godot/pull/111452))
- `0004-member-count-before-calloc.patch` (EGP: GCC warning set, see the commit)


## thorvg

- Upstream: https://github.com/thorvg/thorvg
- Version: 1.2.0 development snapshot (50714efbd91e8f9e973adb4468537ca3c616495b, main)
- License: MIT

Files extracted from upstream source:

- See `thorvg/update-thorvg.sh` for the pinned extraction of CPU/common
  code and the raw, SVG, and external PNG, JPEG, and WebP modules.
  Keep ThorVG allocator overrides disabled in the EGP build.

Patches:

- `0001-egp-integration.patch` (EGP: rebases warning fixes,
  OpenMP guards, opacity bounds, gradient counts, and external loaders)


## tinyexr

- Upstream: https://github.com/syoyo/tinyexr
- Version: 3.5.0 (973cb2caf1a19353790a744abbe1e87377d7cca4, release)
- License: BSD-3-Clause

Files extracted from upstream source:

- The hosted C subset from `include/`, `src/`, and `deps/math/`. The
  `tinyexr` group in `egp-tools/xmake/dependencies/engine-lists.json` records the exact units. Optional
  C11 worker pools, GPU adapters, libdeflate linkage, and JPEG XL stay disabled.
- Upstream `LICENSE` and `NOTICE`, plus the license texts in `licenses/`
  for the retained LLVM Safe C header, libdeflate-derived code, and
  spectral-compress-derived code.

Keep the EGP-owned `egp_exr.h` and `tinyexr.{cc,h}` adapter for Basis Universal.
Build the hosted C sources as C17 and the adapter as C++17. Link the
engine zlib and zstd and set `EXR_USE_EGP_ZLIB`.

Patches:

- `0001-external-zlib.patch` (EGP: use the engine zlib)
- `0002-msvc-thread-counter.patch` (EGP: MSVC compatibility for the thread counter)
- `0003-windows-utf8-file-paths.patch` (EGP: preserve UTF-8 file paths on Windows)
- `0004-msvc-safec-pointer-move.patch` (EGP: preserve Safe C fallback ownership transfer with MSVC)
- `0005-remove-unused-piz-release-wrapper.patch` (EGP: remove an unused wrapper that requires C23 attribute syntax)
- `0006-guard-safe-c-link-tokens.patch` (EGP: compile GNU-style Safe C linkage tokens only on compatible compilers)
- `0007-msvc-jph-bit-scans.patch` (EGP: use native MSVC intrinsics for HTJ2K SIMD bit scans)


## ufbx

- Upstream: https://github.com/ufbx/ufbx
- Version: 0.25.0 (29903ab594e6c569e41ec1bf683aff23a5356116, main)
- License: MIT

Files extracted from upstream source:

- `ufbx.{c,h}`
- `LICENSE`

Patches:

- `0001-remove-warning-silencers.patch` (EGP: removes the MSVC `#pragma warning(disable)` and GCC `diagnostic ignored` blocks at the top of `ufbx.c` and `ufbx.h`, and their pops, keeping the clang-only blocks. Fixes for what they hid are added here as the Linux and Windows builds report them)
- `0002-cpp-named-members.patch` (EGP: in C++, declares the types that C builds from a union with a nameless struct (`ufbx_vec2/3/4`, `ufbx_quat`, `ufbx_matrix`, `ufbx_edge`, the material map and feature tables, and `ufbx_scene`'s element lists) with plain named members instead, which standard C++ allows (MSVC C4201), with `static_assert`s that each layout equals the C array alias that `ufbx.c` fills. The 42 element types (`ufbx_node`, `ufbx_mesh` and the rest), whose header is a union of `ufbx_element element` and a nameless struct of its leading fields, declare only `ufbx_element element` in C++, reached as `element.name` and so on; the layout is the same. C keeps the unions, standard since C11. With this patch `ufbx.c` builds only as C, not as C++ (upstream allows both; EGP builds it as C17), and C++ users such as `modules/fbx` use the named members)


## vhacd

- Upstream: https://github.com/kmammou/v-hacd
- Version: 4.1 (f900e42361491f525262d4825e758845e4969897, master)
- Legacy solver: 2.3 (1a49edf29c69039df15286181f2f27e17ceb9aef, 2020)
- License: BSD-3-Clause

Files extracted from upstream source:

- 4.1: `include/VHACD.h`. Keep the EGP `src/VHACD4.cpp` implementation unit.
- 2.3: `inc`, `public`, and `src` from `src/VHACD_Lib/` for legacy settings.
- `LICENSE`

Patches:

- `0001-bullet-namespace.patch` ([GH-27929](https://github.com/godotengine/godot/pull/27929))
- `0002-fpermissive-fix.patch` ([GH-27929](https://github.com/godotengine/godot/pull/27929))
- `0003-fix-musl-build.patch` ([GH-34250](https://github.com/godotengine/godot/pull/34250))
- `0004-fix-msvc-arm-build.patch` ([GH-34331](https://github.com/godotengine/godot/pull/34331))
- `0005-gcc13-include-fix.patch` ([GH-61310](https://github.com/godotengine/godot/pull/61310), [GH-77949](https://github.com/godotengine/godot/pull/77949))
- `0006-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0007-warning-set.patch` (EGP: GCC warning set; also makes `VHACD_VERIFY` run its call when `NDEBUG` is defined, so the cancel mutex is really initialised and locked; see the commit)
- `0008-msvc-warning-set.patch` (EGP: MSVC warning set, see the commit)
- `0009-remove-warning-silencers.patch` (EGP: removes upstream's MSVC `#pragma warning(disable)` lines and `_CRT_SECURE_NO_WARNINGS` defines, and fixes what they hid: an assignment in `MakeConeFace`'s condition, `fopen` in `saveAsObj` (`fopen_s` under MSVC) and an unbounded `sprintf` into the 256-byte log buffer (`snprintf`))
- `0010-bound-off-header-read.patch` (EGP: bounds the legacy OFF header read)
- `0011-msvc-warnings-from-build.patch` (EGP: legacy MSVC warning fixes)
- `0012-vhacd4-compatibility.patch` (EGP: isolates the 4.1 symbols and preserves
  legacy concavity scaling, with thread-safe hull IDs and degenerate-input handling)


## volk

- Upstream: https://github.com/zeux/volk
- Version: Vulkan header 372 (d1d31f1adb443dcfcc11123e54e093d9b612fc29, master)
- License: MIT

Keep `VOLK_HEADER_VERSION` aligned with the selected Vulkan-Headers revision.

Files extracted from upstream source:

- `volk.h`, `volk.c`
- `LICENSE.md`

Patches:

- `0001-dlsym-without-pedantic-pragma.patch` (EGP: removes the GCC `-Wpedantic` `_Pragma` around `dlsym` in the upstream loaders for Apple platforms, Android, and Linux; the symbol is copied into the function pointer with `memcpy`, so there is no object-to-function pointer cast, see the commit)


## vulkan

- Upstream: https://github.com/KhronosGroup/Vulkan-Headers
- Version: 1.4.372 (b32b336a4e540ca06c830c48deee337b6f5bca20, main)
- License: Apache 2.0 or MIT for Vulkan-Headers

For tagged SDK updates, use matching SDK tags. For the recorded branch snapshots,
Vulkan-Headers, volk, and the enum helper share Vulkan header version 1.4.372.
The compatible glslang, SPIRV-Headers, and SPIRV-Reflect inputs are pinned in
their own sections.

Files extracted from upstream source:

- `include/`, except the Vulkan-Hpp C++ headers (`include/vulkan/*.hpp`, `*.cppm`):
  EGP uses only the C headers (through volk and VMA)
- `LICENSE.md`

`vk_enum_string_helper.h` is from https://github.com/KhronosGroup/Vulkan-Utility-Libraries
1.4.372 (`eae39c3f058eca50fcb69cc7aa53e59c547d82e5`, main), extracted from
`include/vulkan/` under Apache 2.0.

`vk_mem_alloc.h` is taken from https://github.com/GPUOpen-LibrariesAndSDKs/VulkanMemoryAllocator
Version: 3.5.0 (0f1a757da579831283413295cc7f3b47eb521c77, master), MIT.
`vk_mem_alloc.cpp` is a Godot file and should be preserved on updates.

Patches:

- `0001-VKEnumStringHelper-godot-vulkan.patch` ([GH-97510](https://github.com/godotengine/godot/pull/97510))
- `0002-VMA-godot-vulkan.patch` ([GH-97510](https://github.com/godotengine/godot/pull/97510))
- `0003-VMA-add-vmaCalculateLazilyAllocatedBytes.patch` ([GH-99257](https://github.com/godotengine/godot/pull/99257))
- `0004-VMA-ignore-maxMemoryAllocationCount.patch` ([GH-125146](https://github.com/godotengine/godot/pull/125146))
- `0005-unused-parameters.patch` (EGP: GCC warning set, see the commit)
- `0006-warning-set.patch` (EGP: GCC warning set, see the commit)


## wayland

- Upstream: https://gitlab.freedesktop.org/wayland/wayland
- Version: 1.26.90 (f2ecaa61a3a82944ae069de5413104ab7ba2109f, main)
- License: MIT

Files extracted from upstream source:

- `protocol/wayland.xml`
- `COPYING`


## wayland-protocols

- Upstream: https://gitlab.freedesktop.org/wayland/wayland-protocols
- Version: 1.50 (18c75ca1ac8eb1aaa5f9ef0bb0ceaf01bf4fec95, main)
- License: MIT

Files extracted from upstream source:

- `stable/linux-dmabuf/README`
- `stable/linux-dmabuf/feedback.rst`
- `stable/linux-dmabuf/linux-dmabuf-v1.xml`
- `stable/tablet/README`
- `stable/tablet/tablet-v2.xml`
- `stable/viewporter/README`
- `stable/viewporter/viewporter.xml`
- `stable/xdg-shell/README`
- `stable/xdg-shell/xdg-shell.xml`
- `staging/color-management/README`
- `staging/color-management/color-management-v1.xml`
- `staging/commit-timing/README`
- `staging/commit-timing/commit-timing-v1.xml`
- `staging/cursor-shape/README`
- `staging/cursor-shape/cursor-shape-v1.xml`
- `staging/fifo/README`
- `staging/fifo/fifo-v1.xml`
- `staging/fractional-scale/README`
- `staging/fractional-scale/fractional-scale-v1.xml`
- `staging/linux-drm-syncobj/README`
- `staging/linux-drm-syncobj/linux-drm-syncobj-v1.xml`
- `staging/pointer-warp/README`
- `staging/pointer-warp/pointer-warp-v1.xml`
- `staging/tearing-control/README`
- `staging/tearing-control/tearing-control-v1.xml`
- `staging/xdg-activation/README`
- `staging/xdg-activation/xdg-activation-v1.xml`
- `staging/xdg-system-bell/README`
- `staging/xdg-system-bell/xdg-system-bell-v1.xml`
- `staging/xdg-toplevel-icon/README`
- `staging/xdg-toplevel-icon/xdg-toplevel-icon-v1.xml`
- `unstable/idle-inhibit/README`
- `unstable/idle-inhibit/idle-inhibit-unstable-v1.xml`
- `unstable/linux-explicit-synchronization/README`
- `unstable/linux-explicit-synchronization/linux-explicit-synchronization-unstable-v1.xml`
- `unstable/pointer-constraints/README`
- `unstable/pointer-constraints/pointer-constraints-unstable-v1.xml`
- `unstable/pointer-gestures/README`
- `unstable/pointer-gestures/pointer-gestures-unstable-v1.xml`
- `unstable/primary-selection/README`
- `unstable/primary-selection/primary-selection-unstable-v1.xml`
- `unstable/relative-pointer/README`
- `unstable/relative-pointer/relative-pointer-unstable-v1.xml`
- `unstable/text-input/README`
- `unstable/text-input/text-input-unstable-v3.xml`
- `unstable/xdg-decoration/README`
- `unstable/xdg-decoration/xdg-decoration-unstable-v1.xml`
- `unstable/xdg-foreign/README`
- `unstable/xdg-foreign/xdg-foreign-unstable-v1.xml`
- `unstable/xdg-foreign/xdg-foreign-unstable-v2.xml`
- `COPYING`

The following files are extracted from thirdparty sources:

- `mesa/wayland-drm.xml`: https://gitlab.freedesktop.org/mesa/mesa/-/blob/31ffcd5c6056fe6c07d7fca86ecef1ba7fc49183/src/egl/wayland/wayland-drm/wayland-drm.xml (byte-identical to the prior pin)


## xatlas

- Upstream: https://github.com/jpcy/xatlas
- Version: git (f700c7790aaa030e794b52ba7791a05c085faf0c, 2022)
- License: MIT

Files extracted from upstream source:

- `source/xatlas/xatlas.{cpp,h}`
- `LICENSE`

Patches:

- `0001-missing-stdlib-include.patch` ([GH-126238](https://github.com/godotengine/godot/pull/126238))


## zlib

- Upstream: https://github.com/madler/zlib
- Version: 1.4 (99623ef7097352da7993ba614161fd6a311e046e, master)
- License: zlib

Files extracted from upstream source:

- All `.c` and `.h` files, except `gz*.c` and `infback.c`
- `LICENSE`

Patches:

- `0001-undef-configure-macros.patch` (EGP: GCC warning set, see the commit)
- `0002-remove-warning-silencers.patch` (EGP: removes the MSVC `#pragma warning(disable: 4127)` in `fill_window()` and tests the 16-bit `int` case with `#if UINT_MAX <= 0xffffU` instead of a constant `sizeof` condition; `gzguts.h` no longer defines `_CRT_SECURE_NO_WARNINGS` or `_CRT_NONSTDC_NO_DEPRECATE`, whose CRT calls are only in the gz*.c files EGP does not vendor, see the commit)

## zstd

- Upstream: https://github.com/meta/zstd
- Version: 1.6.0 header version (9943ea1f2693dc150750b9b90ab728544431091d, dev)
- License: BSD-3-Clause

Files extracted from upstream source:

- `lib/{common/,compress/,decompress/,zstd.h,zstd_errors.h}`
- `LICENSE`

Patches:

- `0001-static-linking-only-guard.patch` (EGP: GCC warning set, see the commit)
- `0002-remove-warning-silencers.patch` (EGP: removes the MSVC `#pragma warning(disable)` lines for 4100, 4127, 4204, 4214 and 4324 in `compiler.h`, `pool.c`, `xxhash.h`, `huf_compress.c` and `zstdmt_compress.c`; the constant `sizeof` conditions they hid are preprocessor tests now (`UINTPTR_MAX`, `SIZE_MAX`, `PTRDIFF_MAX`, and an `EGP_FSE_CONTAINER_BITS` checked against the bit container by a static assert), with the same branches taken, see the commit)

