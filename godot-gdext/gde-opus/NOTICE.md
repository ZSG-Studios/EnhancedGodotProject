# Third-party notices

## Opus (libopus)

- Upstream: https://github.com/xiph/opus
- Commit: `20d68ddd27e124a046f77b27c9cc7b97e9605044` (2026-11-30, "Switch to CELT right away when redundancy cannot fit")
- License: BSD-3-Clause (see [COPYING](COPYING) for the full license text and contributor copyright list)
- Patent licensing details are in [COPYING](COPYING) and [the upstream IPR notice](LICENSE_PLEASE_READ.txt):
  - Xiph.Org Foundation: https://datatracker.ietf.org/ipr/1524/
  - Microsoft Corporation: https://datatracker.ietf.org/ipr/1914/
  - Skype Limited: https://datatracker.ietf.org/ipr/1602/
  - Broadcom Corporation: https://datatracker.ietf.org/ipr/1526/
- Local modifications: none. Fetched at the pinned upstream commit into `opus/` and built statically via CMake (`OPUS_DRED=OFF`, `OPUS_OSCE=OFF`, `OPUS_DEEP_PLC=OFF`, `OPUS_ENABLE_FLOAT_API=ON`, `OPUS_STATIC_RUNTIME=ON` on MSVC).
