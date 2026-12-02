# Third-party notices

## Opus (libopus)

- Upstream: https://github.com/xiph/opus
- Commit: `ba1d664ca860a1154afa31081cd2a3f72fc8f2b1` (2026-11-27, "Disable projection round-trip test when fuzzing")
- License: BSD-3-Clause (see [COPYING](COPYING) for the full license text and contributor copyright list)
- Patent licenses (royalty-free, listed in [COPYING](COPYING)):
  - Xiph.Org Foundation: https://datatracker.ietf.org/ipr/1524/
  - Microsoft Corporation: https://datatracker.ietf.org/ipr/1914/
  - Broadcom Corporation: https://datatracker.ietf.org/ipr/1526/
- Local modifications: none. Fetched at the pinned upstream commit into `opus/` and built statically via CMake (`OPUS_DRED=OFF`, `OPUS_OSCE=OFF`, `OPUS_DEEP_PLC=OFF`, `OPUS_ENABLE_FLOAT_API=ON`, `OPUS_STATIC_RUNTIME=ON` on MSVC).
