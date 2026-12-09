# Security advisories for pinned dependencies

This file records published advisories that match a dependency pinned by EGP 0.1, and what each means for EGP as built. Scanners that match on version alone will report all of them. The review was done by checking which upstream files are vendored and which functions engine code calls, against EGP-Engine commit `e3a76942`. Nothing was built or run for it, and calls made inside the third-party libraries themselves were not traced.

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
