# EGP FBX to glTF converter

`egp-fbx2gltf` is a standalone C++20 Windows x64 CLI for converting FBX files and batches. It uses the integration checkout’s ufbx and meshoptimizer sources, plus hash-pinned JSON writers.

## Build with xmake

The production target is Windows x64 only. Use the pinned workspace xmake in an x64 Visual Studio Developer PowerShell with the Windows SDK and Python. No dependency is downloaded by this graph. Populate the read-only archive cache with the exact six filenames and SHA256 values in [dependencies.json](dependencies.json), for example once on a host with network access: `python -B egp-tools/fbx2gltf/build.py fetch --workspace <root> --cache <cache>` downloads each missing archive from its pinned URL and keeps it only if its SHA256 equals the pin (the only networked command); only RapidJSON/yyjson are needed for the default converter. The other four archives are needed only for the explicit writer benchmark.

```powershell
$root = (Get-Location).Path
$data = Join-Path $root '.egp-data'
$env:XMAKE_CONFIGDIR = Join-Path $data 'cache/xmake/fbx-config'
$env:XMAKE_GLOBALDIR = Join-Path $data 'cache/xmake/fbx-global'
xmake f -P egp-tools/fbx2gltf -p windows -a x64 -m release --egp_generated_root="$data"
xmake build -P egp-tools/fbx2gltf -j2 egp-fbx2gltf
xmake build -P egp-tools/fbx2gltf -j2 egp-fbx2gltf-install
```

A dependency row in `dependencies.json` may list `patches`: files under `patches/<id>/`, each with its SHA256, in file-name order. After extraction they are applied with `git apply`; a patch that does not apply, leaves a named file unchanged, differs from its pinned SHA256, or a `.patch` in the folder that is not listed fails the preparation. A patched source is cached under its own key and its receipt records the patches. Warnings in a vendor dependency are fixed this way, never hidden; simdutf compiles at `/W4 /WX`.

The default archive input cache is `<data>/cache/fbx2gltf`. `--egp_fbx_dependency_cache=<absolute-cache>` selects an existing read-only archive cache; extraction/receipts still live beneath the selected generated root. Use `--egp_engine_source=<matching-engine-source>` for a separately qualified source tree. `--egp_fbx_install_prefix=<prefix>` must stay inside the selected `.egp-data`. All native objects, libraries, executables, extraction caches and receipts live beneath that root. Standalone config/global directories must be selected there before xmake loads the project; root integration owns its corresponding configuration.

The build output is `<data>/build/xmake/windows/x64/release/fbx2gltf/bin/egp-fbx2gltf.exe`. The explicit install target copies the converter plus all four original component licenses to `fbx2gltf/install/bin` and `fbx2gltf/install/share/egp-fbx2gltf`. Debug uses MDd CRT; Release uses MD, matching the prior CMake defaults. First-party and vendor native sources compile directly through xmake; no first-party CMake wrapper runs. Optional vendor source/feature settings and pins are declared in the spec. Linux/default unsupported builds fail before dependency preparation or source compilation.

Windows x64 Release xmake builds of the converter and writer benchmark have passed compile/link, license installation, incremental no-op, and dependency-failure/recovery checks. The superseded CMake builder has been retired. The [xmake graph](xmake.lua) uses the exact pins, source lists, options, and license mappings in [dependencies.json](dependencies.json). Debug, other platforms, conversion/runtime fidelity, and SDK/base readiness remain separate acceptance gates. No converter C++ or vendor source/pin was changed by the build migration.

## Convert

```powershell
$convert = '.egp-data/build/xmake/windows/x64/release/fbx2gltf/bin/egp-fbx2gltf.exe'
& $convert 'source/character.fbx' --out '.egp-data/tests/character-export' --format both
& $convert 'source/models' --recursive --out '.egp-data/tests/model-export' --jobs 8 `
    --texture-root 'source/shared-textures' --report '.egp-data/tests/models-report.json'
& $convert 'source/character.fbx' --out '.egp-data/tests/character-meshopt' --compression meshopt
```

The default is GLB with embedded images and geometry buffers readable by EGP. A glTF export includes its binary buffers and textures next to the JSON. Keep that directory together when moving the asset. Each asset has its own directory within the output root. Batch conversions keep the source’s relative directory layout. Use a new destination for a rerun. The meshopt mode requires a decoder for `EXT_meshopt_compression`.

Texture references are resolved from embedded data, FBX-relative locations, `.fbm` directories, and additional roots supplied by `--texture-root`. Missing referenced images are errors unless `--allow-missing-textures` is set. Ambiguous references are reported. Use `--strict` to fail on reported fidelity loss. The report records status and timings per file, batch wall time, peak working set, and output geometry and texture sizes. Exit codes are 0 for success, 1 for one or more failed conversions, and 2 for invocation or report errors.

## Source-app baking

The converter exports core glTF scenes, skinning, morph targets, animation clips, punctual lights, cameras, and mapped materials. Appearance also depends on the importing application's glTF extension support.

For a procedural or unsupported layered material, bake the needed color, metallic, roughness, emissive, and tangent-space normal maps in the authoring application. Assign those images to a single UV-mapped PBR material, then re-export the FBX with the image files or embedded media. For constraints and IK, enable animation baking on FBX export so the evaluated transform tracks reach the converter. For dual-quaternion skinning or a point cache, author a linear-skin equivalent or bake a fixed-topology deformation into morph targets and weight animation. For topology-changing caches, export individual static frames when frame-by-frame geometry is required. Warnings name the affected asset features.

## Verify and benchmark

Run [the integration verifier](tests/verify.mjs) with Node.js. Provide the matching EGP console editor to test imports, the Khronos glTF Validator package to check conformance, and the meshoptimizer JavaScript module for independent decompression. The authored ASCII fixture covers external and embedded textures. The optional Blender-generated fixture covers a binary FBX with skinning, animation, and morph targets.

Use [the New Sponza regression verifier](tests/verify-sponza.mjs) with a fresh export of Intel’s `NewSponza_Main_Yup_003.fbx` and Intel’s bundled `NewSponza_Main_glTF_003.gltf`. It checks the production scene’s texture links, stone inputs, normal-map strength, decal opacity, filtering, and topology. The [Intel sample library](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) supplies both files.

Use [the benchmark corpus generator](tests/make-benchmark-corpus.mjs) to generate a large static mesh, a many-instance scene, and a mixed folder. Run the converter with `--writer rapidjson` and `--writer yyjson` on the same inputs, with a new destination and report for each run. Measure several Release runs in alternating order. yyjson is the default based on the Windows corpus. RapidJSON is available for repeat comparisons.

Build `xmake build -P egp-tools/fbx2gltf -j2 egp-fbx-writer-baselines` explicitly, or configure `--egp_fbx_writer_baselines=y` to include it in the standalone default build. This produces `egp-fbx-writer-baselines.exe` alongside the converter and requires the pinned cgltf/fastgltf/simdjson/simdutf archives. Pass a compatible glTF using core scene data, punctual lights, or texture transforms to time in-memory JSON serialization with cgltf and fastgltf. Those timings measure serialization alone. The native converter's report also measures filesystem throughput, mesh optimization, and texture work.
