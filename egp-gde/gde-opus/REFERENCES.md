# References

Per the "research and save working examples first" workflow.

## xiph/opus (official reference implementation and examples)

- Repository: https://github.com/xiph/opus
- Commit vendored: `02ba31e11009478dfde4a0604f2e56a8cefd7548` (2026-12-12), cloned unmodified into `opus/` (license preserved in `opus/COPYING`).
- Files inspected locally before implementation:
  - `opus/doc/trivial_example.c`: canonical create -> CTL -> encode -> decode -> destroy sequence (`opus_encoder_create`, `opus_encoder_ctl(OPUS_SET_BITRATE)`, `opus_decoder_create`, `opus_encode`, `opus_decode`, `opus_encoder_destroy`, `opus_decoder_destroy`).
  - `opus/include/opus.h` and `opus/include/opus_defines.h`: official C API signatures, float encode/decode (`opus_encode_float`, `opus_decode_float`), packet inspection (`opus_decoder_get_nb_samples`, `opus_packet_get_nb_samples`, `opus_packet_get_bandwidth`, `opus_packet_get_nb_channels`, `opus_strerror`), recommended 4000-byte output packet buffer, CTL macros (`OPUS_SET_BITRATE`, `OPUS_GET_BITRATE`, `OPUS_SET_BANDWIDTH`, `OPUS_SET_COMPLEXITY`, `OPUS_SET_VBR`, `OPUS_SET_INBAND_FEC`, `OPUS_SET_PACKET_LOSS_PERC`, `OPUS_SET_SIGNAL`, `OPUS_GET_LAST_PACKET_DURATION`), and PLC/FEC requirements (`data == NULL` for PLC, `decode_fec = 1` for in-band FEC, frame size a multiple of 2.5 ms).
  - `opus/src/opus_demo.c` (lines 1185-1244): official loss concealment and LBRR/FEC sequence using `OPUS_GET_LAST_PACKET_DURATION` with `decode_fec = 1` and `NULL` packet PLC.
  - `opus/CMakeLists.txt`, `opus/cmake/OpusConfig.cmake`, `opus/cmake/OpusFunctions.cmake`: CMake build options, MSVC static runtime (`OPUS_STATIC_RUNTIME`), x64 intrinsics/RTCD detection (`<intrin.h>` `__cpuid`, SSE/SSE2 presumed on x64, no external assembler required on MSVC x64).
- Verified on Windows on December 2, 2026 with `libopus 1.6.1-117-g20d68ddd`. Debug and Release passed the module's mono and stereo round-trip, packet inspection, PLC and FEC tests. Both DLLs loaded in the bundled Godot editor and passed all 17 C# Opus runtime checks in isolation. The [upstream tracker](../../egp-tools/egp-extension-upstream.md) records the evidence and installation status.

## Godot / godot-cpp conventions

- `godot-cpp/test/src/register_types.cpp` and `godot-cpp/test/src/my_test.{h,cpp}`: `GDREGISTER_CLASS`, `ClassDB::bind_static_method`, `BIND_ENUM_CONSTANT`, `VARIANT_ENUM_CAST`.
- `egp-gde/xmake/addons.lua`, `egp-gde/gde-opus/xmake.lua` and `egp-gde/gde-opus/build_profile.json`: GDExtension build integration and trimmed API build profile.
- Godot 4.8 API check (`godot-cpp/gdextension/extension_api-4-8.json`): confirmed `PackedInt16Array` does not exist in Godot 4.8, so `OpusEncoderStream::encode_int16` is omitted while `encode_float` uses `PackedFloat32Array` and `tests/test_opus.cpp` exercises both `opus_encode_float` and `opus_encode` (int16).
