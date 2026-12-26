# Notice

## gde-fastnoise2
This GDExtension module (`gde-fastnoise2`) wraps Auburn/FastNoise2 for Godot 4.8.

## Third-Party Software

### FastNoise2
- **Project**: FastNoise2
- **URL**: https://github.com/Auburn/FastNoise2
- **Commit**: `c35d6041ce7efc05bc84e26d762f6a38d2dcc71e`
- **License**: MIT. [FastNoise2 license](licenses/FastNoise2-LICENSE.txt) preserves the license and copyright text from the pinned checkout.

### FastSIMD
- **Project**: FastSIMD 1.0.0 (EGP pins the source supplied to FastNoise2 via CPM)
- **URL**: https://github.com/Auburn/FastSIMD
- **Commit**: `1059f95cfda54910c252a038eb52466253a740cc`
- **License**: MIT. [FastSIMD license](licenses/FastSIMD-LICENSE.txt) preserves the license and copyright text from the pinned checkout.

## Verification Scope
- **Observed locally**: FastNoise2 headers, CMake build configuration, `DemoNodeTrees.inl`, `FastNoiseBenchmark.cpp`, `gde-fastnoise2` Windows debug build output, and `gde-fastnoise2-test` execution (determinism, encoded node tree deserialization, metadata round-trip serialization, output min/max bounds, and runtime active SIMD feature set).
- **Read from publisher only**: FastNoise2 Node Editor GUI behavior, Web Node Editor (WASM), continuous benchmark throughput numbers in `FastNoise2/README.md`, and upstream notes on MSVC SIMD miscompilation vs. `clang-cl`.
