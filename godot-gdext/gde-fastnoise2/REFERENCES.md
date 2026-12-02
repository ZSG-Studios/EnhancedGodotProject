# References

## Upstream Library: Auburn/FastNoise2
- **URL**: https://github.com/Auburn/FastNoise2
- **Vendored Commit**: `c35d6041ce7efc05bc84e26d762f6a38d2dcc71e` (2026-11-05, `Include stdbool.h in the C API header (#211)`)
- **Local Copy**: `godot-gdext\gde-fastnoise2\FastNoise2` (license preserved in `FastNoise2/LICENSE`)
- **Transitive Dependency**: Auburn/FastSIMD (fetched by FastNoise2's `src/CMakeLists.txt` via CPM at commit `f7e9ce6fca475731c0a3c115ec29dcfd36886b2a`)

### Files Inspected Locally
- `FastNoise2/include/FastNoise/FastNoise.h`: `FastNoise::New<T>()`, `FastNoise::NewFromEncodedNodeTree()`
- `FastNoise2/include/FastNoise/Generators/Generator.h`: `OutputMinMax`, `GetActiveFeatureSet()`, `GenUniformGrid2D`, `GenUniformGrid3D`, `GenTileable2D`, `GenPositionArray2D`, `GenPositionArray3D`, `GenSingle2D/3D/4D`
- `FastNoise2/include/FastNoise/Generators/BasicGenerators.h`: `ScalableGenerator::SetScale()` (`mFrequency = 1.0f / scale`), `Seeded::SetSeedOffset()`
- `FastNoise2/include/FastNoise/Generators/Simplex.h`, `Perlin.h`, `Value.h`: concrete coherent noise types (`Simplex`, `SuperSimplex` [OpenSimplex2S], `Perlin`, `Value`)
- `FastNoise2/include/FastNoise/Metadata.h`: `Metadata::Get<T>()`, `NodeData`, `Metadata::SerialiseNodeData()`
- `FastNoise2/tools/NodeEditor/util/DemoNodeTrees.inl`: official encoded node tree strings (`Mountain Terrain`, `Cellular Caves`) used as test reference
- `FastNoise2/tests/FastNoiseBenchmark.cpp`: official usage of `FastSIMD::GetFeatureSetString()` and `NewFromEncodedNodeTree()`
- `FastNoise2/README.md`: compiler note recommending `clang-cl` on Windows because MSVC miscompiles FastNoise2 SIMD kernels, and mapping of `SuperSimplex (OpenSimplex2S)`

## Godot GDExtension References (Local Workspace)
- `godot-gdext\cmake\gde.cmake`
- `godot-gdext\gde-box3d\CMakeLists.txt`, `build_profile.json`, `src/register_types.{h,cpp}`
- `godot-cpp\test\src\register_types.cpp`
- `godot-cpp\build_profile.py`
