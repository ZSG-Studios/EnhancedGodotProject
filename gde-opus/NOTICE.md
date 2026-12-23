# Third-party notices

## Opus (libopus)

- Upstream: https://github.com/xiph/opus
- Commit: `02ba31e11009478dfde4a0604f2e56a8cefd7548` (2026-12-12, "celt: add VERY_SMALL off the dependency chain in accumulating de-emphasis")
- License: BSD-3-Clause. [COPYING](licenses/opus-COPYING.txt) preserves the full license and copyright text from the pinned checkout.
- Patent licenses (royalty-free, listed in `opus/COPYING`):
  - Xiph.Org Foundation: https://datatracker.ietf.org/ipr/1524/
  - Microsoft Corporation: https://datatracker.ietf.org/ipr/1914/
  - Broadcom Corporation: https://datatracker.ietf.org/ipr/1526/
- [LICENSE_PLEASE_READ.txt](licenses/opus-LICENSE_PLEASE_READ.txt) preserves the upstream contributor terms and the additional Skype Limited IETF disclosure.
- Local modifications: none. Vendored unmodified in `opus/` and built statically via CMake (`OPUS_DRED=OFF`, `OPUS_OSCE=OFF`, `OPUS_DEEP_PLC=OFF`, `OPUS_ENABLE_FLOAT_API=ON`, `OPUS_STATIC_RUNTIME=ON` on MSVC).
