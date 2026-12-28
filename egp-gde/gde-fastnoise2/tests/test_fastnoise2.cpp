#include <FastNoise/FastNoise.h>
#include <FastNoise/Metadata.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#define CHECK(cond, msg)                                                           \
	do {                                                                           \
		if (!(cond)) {                                                             \
			std::fprintf(stderr, "FAIL (%s:%d): %s\n", __FILE__, __LINE__, (msg)); \
			return 1;                                                              \
		}                                                                          \
	} while (0)

int main() {
	// 1. Simplex determinism across two GenUniformGrid2D runs (seed 1337) + output min/max + active SIMD level.
	auto simplex = FastNoise::New<FastNoise::Simplex>();
	CHECK(static_cast<bool>(simplex), "FastNoise::New<FastNoise::Simplex>() returned null");

	const FastSIMD::FeatureSet feature_set = simplex->GetActiveFeatureSet();
	const uint32_t feature_set_u32 = static_cast<uint32_t>(feature_set);
	const char *feature_set_name = FastSIMD::GetFeatureSetString(feature_set);
	std::printf("Active FastSIMD FeatureSet: %s (%u)\n",
			feature_set_name ? feature_set_name : "<null>",
			feature_set_u32);
	CHECK(feature_set_u32 != 0, "GetActiveFeatureSet() returned 0");
	CHECK(feature_set_name != nullptr && feature_set_name[0] != '\0', "GetFeatureSetString() returned empty");

	simplex->SetScale(100.0f);

	constexpr int width = 32;
	constexpr int height = 32;
	constexpr int count = width * height;
	std::vector<float> grid_a(count, 0.0f);
	std::vector<float> grid_b(count, 0.0f);

	const FastNoise::OutputMinMax mm_a = simplex->GenUniformGrid2D(
			grid_a.data(), 0.0f, 0.0f, width, height, 1.0f, 1.0f, 1337);
	const FastNoise::OutputMinMax mm_b = simplex->GenUniformGrid2D(
			grid_b.data(), 0.0f, 0.0f, width, height, 1.0f, 1.0f, 1337);

	CHECK(mm_a.min <= mm_a.max, "Simplex grid min > max");
	CHECK(mm_a.min < mm_a.max, "Simplex grid produced constant output");
	CHECK(mm_a.min == mm_b.min && mm_a.max == mm_b.max, "Simplex OutputMinMax not deterministic");

	for (int i = 0; i < count; ++i) {
		CHECK(std::isfinite(grid_a[i]), "Simplex grid produced non-finite value");
		CHECK(grid_a[i] == grid_b[i], "Simplex GenUniformGrid2D not deterministic across two runs");
		CHECK(grid_a[i] >= mm_a.min && grid_a[i] <= mm_a.max, "Simplex grid value outside reported OutputMinMax");
	}
	std::printf("Simplex 32x32 grid (seed 1337): min=%.6f max=%.6f (deterministic)\n", mm_a.min, mm_a.max);

	// 2. Verify other basic generator types (SuperSimplex, Perlin, Value) + 3D/tileable/positions/single.
	auto super_simplex = FastNoise::New<FastNoise::SuperSimplex>();
	auto perlin = FastNoise::New<FastNoise::Perlin>();
	auto value = FastNoise::New<FastNoise::Value>();
	CHECK(static_cast<bool>(super_simplex) && static_cast<bool>(perlin) && static_cast<bool>(value),
			"Failed to create SuperSimplex/Perlin/Value generators");

	std::vector<float> tile_buf(16 * 16, 0.0f);
	const FastNoise::OutputMinMax tile_mm = perlin->GenTileable2D(tile_buf.data(), 16, 16, 2.0f, 2.0f, 42);
	CHECK(tile_mm.min <= tile_mm.max, "Perlin GenTileable2D min > max");

	std::vector<float> grid_3d(8 * 8 * 8, 0.0f);
	const FastNoise::OutputMinMax mm_3d = value->GenUniformGrid3D(
			grid_3d.data(), 0.0f, 0.0f, 0.0f, 8, 8, 8, 5.0f, 5.0f, 5.0f, 42);
	CHECK(mm_3d.min <= mm_3d.max, "Value GenUniformGrid3D min > max");

	const float xs[4] = { 0.0f, 10.0f, 20.0f, 30.0f };
	const float ys[4] = { 1.0f, 11.0f, 21.0f, 31.0f };
	const float zs[4] = { 2.0f, 12.0f, 22.0f, 32.0f };
	float pos_out[4] = {};
	const FastNoise::OutputMinMax mm_pos2 = super_simplex->GenPositionArray2D(pos_out, 4, xs, ys, 0.0f, 0.0f, 7);
	CHECK(mm_pos2.min <= mm_pos2.max, "SuperSimplex GenPositionArray2D min > max");
	const FastNoise::OutputMinMax mm_pos3 = super_simplex->GenPositionArray3D(pos_out, 4, xs, ys, zs, 0.0f, 0.0f, 0.0f, 7);
	CHECK(mm_pos3.min <= mm_pos3.max, "SuperSimplex GenPositionArray3D min > max");

	CHECK(std::isfinite(simplex->GenSingle2D(1.5f, 2.5f, 1337)), "GenSingle2D not finite");
	CHECK(std::isfinite(simplex->GenSingle3D(1.5f, 2.5f, 3.5f, 1337)), "GenSingle3D not finite");
	CHECK(std::isfinite(simplex->GenSingle4D(1.5f, 2.5f, 3.5f, 4.5f, 1337)), "GenSingle4D not finite");

	// 3. Encoded node tree load from FastNoise2's own DemoNodeTrees.inl ("Mountain Terrain").
	constexpr const char *kDemoMountainTerrain =
			"E@BBZEG@BD8JFgIECArXIzwECiQIw/UoPwkuAAE@BJDQAH@BC@AIEAJBw@ABZEED0KV78YZmZmPwQDmpkZPwsAAIA/HAMAAHBCBA==";
	FastNoise::SmartNode<> mountain = FastNoise::NewFromEncodedNodeTree(kDemoMountainTerrain);
	CHECK(static_cast<bool>(mountain), "NewFromEncodedNodeTree failed on DemoNodeTrees Mountain Terrain");

	std::vector<float> mountain_grid(16 * 16, 0.0f);
	const FastNoise::OutputMinMax mm_mountain = mountain->GenUniformGrid2D(
			mountain_grid.data(), 0.0f, 0.0f, 16, 16, 4.0f, 4.0f, 1337);
	CHECK(mm_mountain.min <= mm_mountain.max, "Encoded Mountain Terrain grid min > max");
	std::printf("Encoded DemoNodeTrees 'Mountain Terrain': min=%.6f max=%.6f\n",
			mm_mountain.min, mm_mountain.max);

	// 4. Serialise a Simplex node via Metadata::SerialiseNodeData and reload via NewFromEncodedNodeTree.
	FastNoise::NodeData node_data(&FastNoise::Metadata::Get<FastNoise::Simplex>());
	const std::string encoded = FastNoise::Metadata::SerialiseNodeData(&node_data);
	CHECK(!encoded.empty(), "Metadata::SerialiseNodeData returned empty string");

	FastNoise::SmartNode<> reloaded = FastNoise::NewFromEncodedNodeTree(encoded.c_str());
	CHECK(static_cast<bool>(reloaded), "NewFromEncodedNodeTree failed on round-trip serialised Simplex");

	std::vector<float> reloaded_grid(count, 0.0f);
	reloaded->GenUniformGrid2D(reloaded_grid.data(), 0.0f, 0.0f, width, height, 1.0f, 1.0f, 1337);
	for (int i = 0; i < count; ++i) {
		CHECK(reloaded_grid[i] == grid_a[i], "Reloaded encoded Simplex output differs from direct Simplex");
	}
	std::printf("Metadata::SerialiseNodeData round-trip ('%s'): exact match\n", encoded.c_str());

	// 5. Invalid encoded node tree returns null safely.
	FastNoise::SmartNode<> invalid = FastNoise::NewFromEncodedNodeTree("!!!invalid!!!");
	CHECK(!static_cast<bool>(invalid), "Invalid encoded string unexpectedly produced a generator");

	std::printf("ALL FASTNOISE2 TESTS PASSED\n");
	return 0;
}
