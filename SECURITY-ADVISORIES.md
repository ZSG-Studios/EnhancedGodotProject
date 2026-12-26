# Security advisories for pinned dependencies

This file records published advisories that match a dependency pinned by EGP 0.1, and what each means for EGP as built. Scanners that match on version alone will report all of them. The review was done by checking which upstream files are vendored and which functions engine code calls, against EGP-Engine commit `e3a76942`. The 0.1 engine commit `641fa344` vendors the same library versions: between the two, the only change under `thirdparty/` is an added AccessKit license file. Nothing was built or run for it, and calls made inside the third-party libraries themselves were not traced.

## Advisories that do not apply to EGP as built

| Component | CVE / advisory | Why EGP is not affected |
| --- | --- | --- |
| zlib 1.3.2 | CVE-2026-85091 (`gz_write` heap overflow) | The `gz*.c` files are not vendored (only `gzguts.h`). `inflateGetDictionary` (no CVE) is present in `inflate.c` but no engine code calls it. |
| libvorbis 1.3.7 | CVE-2026-137078, CVE-2026-137079 (vorbisfile) | `vorbisfile.c` is compiled, but no engine code calls the `ov_*` API; the engine decodes with libvorbis directly. No upstream fix exists. |
| tinyexr 3.2.0 | CVE-2026-110597 (multipart header parser) | The engine's tinyexr module never calls the multipart API. No fixed version of this header exists upstream. |
| libktx 4.4.2 | CVE-2026-138213 (print-info path) | `lib/info.c` is not vendored. |
| libtheora 1.2.0 | CVE-2026-5673 (AVI example parser) | No AVI example file is vendored. |
| glslang 16.1.0 | OSV-2026-203 (HLSL front-end crash) | The HLSL front-end is not vendored. |
| ICU 79.1 | CVE-2026-137326 (x11-compound-text converter clone) | `ucnv_ct.cpp` is compiled, but no engine code calls `ucnv_open`, so an attacker cannot choose that converter. No fixed release exists. Lower confidence: ICU-internal callers were not traced. |
| simdjson (grisu2 only) | CVE-2026-8295, CVE-2026-88358 | Only `to_chars.cpp` is vendored; both CVEs are elsewhere in simdjson. |
| NVAPI header R525 | CVE-2026-47573 | The CVE is in installed NVIDIA drivers, not the header. |
| smaz | upstream issue 17 (decompress out-of-bounds read) | The engine carries `smaz-0002-decompress-input-bounds.patch`, which adds the missing length checks. |

## Known limits in 0.1

These apply to EGP 0.1. The engine keeps the versions that upstream Godot vendors, so they are fixed through the [upstream sync](UPSTREAM-SYNC.md), not by a divergent bump.

| Component | Issue | Exposure in EGP |
| --- | --- | --- |
| zstd 1.5.7 | CVE-2026-124851: crafted compressed data can leak up to 64 KiB of process memory into decompressed output. Fixed in 1.6.0. | The decompressor is compiled and called from engine code. Exploitable only where an attacker supplies compressed data and can read the result back, for example hostile project files or mods. |
| minizip 1.3.2 | No CVE. zlib 1.4 fixes a double free, a NULL dereference and Zip64 out-of-record reads in `zip.c` and `unzip.c`. | Both files are vendored and used for ZIP and PCK handling, which reads files users download. |
| glslang 16.1.0 | CVE-2025-3010: local crash on a crafted shader (low). No upstream fix. | Applies; accepted as low risk. |

Do not open project files, PCK or ZIP archives, or mods from sources you do not trust.

## Addon and managed dependencies

These dated checks include the former Box2D and Box3D addons. They do not establish advisory coverage for the Jolt Physics and JoltLN migration.

The tables above cover libraries vendored in the engine. The addon libraries and the NuGet packages in the editor and addon bundles at the time were checked separately against the [OSV database](https://osv.dev) on 2026-12-09. No advisory matched any of them. The updated source commits of Box2D, Box3D, Opus, Glaze and LimboAI were checked the same way on 2026-12-24, and no advisory matched them.

| Checked by | Dependencies |
| --- | --- |
| NuGet package and version | LiteNetLib 2.1.5, LiteEntitySystem 1.3.0, K4os.Compression.LZ4 1.3.8, Friflo.Json.Fliox 1.0.4, Friflo.Json.Burst 1.0.4, Friflo.Json.Fliox.Annotation 1.0.4, Newtonsoft.Json 13.0.1, NuGet.Frameworks 6.12.1, Microsoft.CodeAnalysis.CSharp 4.11.0, Microsoft.CodeAnalysis.Common 4.11.0, Microsoft.Build.Locator 1.6.10, Microsoft.VisualStudio.SolutionPersistence 1.0.52, JetBrains.Rider.PathLocator 1.0.12, JetBrains.RdFramework 2024.3.0, JetBrains.Lifetimes 2024.3.0, System.Security.Cryptography.Pkcs 9.0.21, System.Runtime.CompilerServices.Unsafe 6.1.0 |
| Pinned source commit | Box2D `1b7aa840`, Box3D `804557eb`, Opus `02ba31e1`, Glaze `ee58258b`, FastNoise2 `c35d6041`, FastSIMD `f7e9ce6f`, LimboAI `fb3ff803`, LiteNetLib `aa6d03e5`, LiteEntitySystem `81d047aa`, Friflo.Engine.ECS `3929d8ea` |

Limits of this check: a lookup by commit finds only advisories that record affected commits, so an advisory published against a release number alone would not match a pinned commit. No source was reviewed for these libraries. The .NET runtime is installed by the user and is outside this file; keep it on the latest 11.0 patch.
