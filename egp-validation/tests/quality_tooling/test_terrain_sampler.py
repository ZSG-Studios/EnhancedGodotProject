"""Source controls for the inline terrain tile sampler."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


HEADER = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/terrain_sampler.h"
SAMPLE = "inline std::optional<Grid> sample_tile(const Generator &generator, Tile tile)"


class TerrainSamplerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(HEADER.read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_factory_returns_only_unique_configured_simplex(self):
        def verify(source):
            self.assertIn(compact("#include <FastNoise/FastNoise.h>"), source)
            self.assertIn(compact("using Generator = FastNoise::SmartNode<const FastNoise::Simplex>;"), source)
            self.assertEqual(source.count(compact("using Generator =")), 1)
            self.assertEqual(body(source, "inline Generator make_generator()"), compact("""
                auto node = FastNoise::New<FastNoise::Simplex>();
                if (!node || !node.unique()) { return {}; }
                node->SetScale(100.0f);
                return node;
            """))

        self.check_mutations(
            self.source, verify,
            ("using Generator = FastNoise::SmartNode<const FastNoise::Simplex>;",
             "using Generator = FastNoise::SmartNode<FastNoise::Simplex>;"),
            ("using Generator = FastNoise::SmartNode<const FastNoise::Simplex>;",
             "using Generator = const FastNoise::SmartNode<FastNoise::Simplex>;"),
            ("using Generator = FastNoise::SmartNode<const FastNoise::Simplex>;",
             "using Generator = FastNoise::SmartNode<const FastNoise::Generator>;"),
            ("inline Generator make_generator()", "inline FastNoise::SmartNode<FastNoise::Simplex> make_generator()"),
            ("return node;", "return {};"),
            ("FastNoise::New<FastNoise::Simplex>()", "FastNoise::New<FastNoise::Perlin>()"),
            ("!node || !node.unique()", "!node"),
            ("!node || !node.unique()", "!node.unique()"),
            ("node->SetScale(100.0f);", ""),
            ("node->SetScale(100.0f);", "node->SetScale(10.0f);"),
            ("node->SetScale(100.0f);", "node->SetScale(100.0f); node->SetOffset(1.0f);"),
        )

    def test_invalid_input_refuses_before_dispatch_and_tiles_have_fixed_origins(self):
        self.assertIn(compact("enum class Tile { Left, Right };"), self.source)

        def verify(source):
            dispatch, delimiter, _ = source.partition(compact("const auto finite_sample ="))
            self.assertTrue(delimiter)
            self.assertEqual(dispatch, compact("""
                if (!generator || (tile != Tile::Left && tile != Tile::Right)) { return std::nullopt; }

                constexpr int side = 32;
                Grid grid{};
                grid.origin_x = tile == Tile::Left ? 0 : side - 1;
                grid.heights.fill(std::bit_cast<float>(std::uint32_t{ 0x7fc00000u }));
                const auto range = generator->GenUniformGrid2D(grid.heights.data(),
                        static_cast<float>(grid.origin_x), 0.0f, side, side, 1.0f, 1.0f, 1337);
            """))
            self.assertEqual(source.count("GenUniformGrid2D("), 1)

        self.check_mutations(
            self.source, lambda source: verify(body(source, SAMPLE)),
            ("sample_tile(const Generator &generator, Tile tile)", "sample_tile(Generator &generator, Tile tile)"),
            ("sample_tile(const Generator &generator, Tile tile)", "sample_tile(Generator generator, Tile tile)"),
            ("sample_tile(const Generator &generator, Tile tile)", "sample_tile_missing(const Generator &generator, Tile tile)"),
            ("const auto range = generator->GenUniformGrid2D", "const auto range = other->GenUniformGrid2D"),
            ("generator->GenUniformGrid2D", "generator->UnrelatedGrid"),
            ("!generator || ", ""),
            (" || (tile != Tile::Left && tile != Tile::Right)", ""),
            ("tile != Tile::Left && tile != Tile::Right", "tile != Tile::Left || tile != Tile::Right"),
            ("tile == Tile::Left ? 0 : side - 1", "tile == Tile::Left ? side - 1 : 0"),
            ("? 0 : side - 1", "? 0 : side"),
            ("static_cast<float>(grid.origin_x), 0.0f", "0.0f, static_cast<float>(grid.origin_x)"),
            ("side, side, 1.0f, 1.0f, 1337", "side, side - 1, 1.0f, 1.0f, 1337"),
            ("side, side, 1.0f, 1.0f, 1337", "side, side, 2.0f, 1.0f, 1337"),
            ("side, side, 1.0f, 1.0f, 1337", "side, side, 1.0f, 2.0f, 1337"),
            ("side, side, 1.0f, 1.0f, 1337", "side, side, 1.0f, 1.0f, 1338"),
            ("grid.heights.fill(std::bit_cast<float>(std::uint32_t{ 0x7fc00000u }));", ""),
            ("0x7fc00000u", "0x00000000u"),
        )

    def test_output_is_owned_and_only_complete_matching_finite_ranges_publish(self):
        def verify(source):
            self.assertEqual(body(source, "struct Grid"), compact("""
                int origin_x;
                std::array<float, 32 * 32> heights;
                float minimum, maximum;
            """))
            _, delimiter, validation = body(source, SAMPLE).partition(compact("const auto finite_sample ="))
            self.assertTrue(delimiter)
            self.assertEqual(validation, compact("""
                [](float value) {
                    return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
                };
                if (!finite_sample(range.min) || !finite_sample(range.max) || !(range.min < range.max)) {
                    return std::nullopt;
                }
                grid.minimum = grid.maximum = grid.heights.front();
                for (float height : grid.heights) {
                    if (!finite_sample(height)) { return std::nullopt; }
                    if (height < grid.minimum) { grid.minimum = height; }
                    if (height > grid.maximum) { grid.maximum = height; }
                }
                if (grid.minimum != range.min || grid.maximum != range.max) { return std::nullopt; }
                return grid;
            """))

        self.check_mutations(
            self.source, verify,
            ("std::array<float, 32 * 32> heights;", "std::span<float> heights;"),
            ("!= 0x7f800000u", "== 0x7f800000u"),
            ("!finite_sample(range.min) ||", ""),
            ("|| !finite_sample(range.max)", ""),
            ("!(range.min < range.max)", "range.min > range.max"),
            ("grid.minimum = grid.maximum = grid.heights.front();", "grid.minimum = range.min; grid.maximum = range.max;"),
            ("for (float height : grid.heights)", "for (float height : std::span(grid.heights).first(31 * 32))"),
            ("if (!finite_sample(height)) { return std::nullopt; }", ""),
            ("grid.minimum = height;", ""),
            ("grid.maximum = height;", ""),
            ("grid.minimum != range.min || grid.maximum != range.max", "grid.minimum != range.min"),
            ("grid.minimum != range.min || grid.maximum != range.max", "grid.maximum != range.max"),
            ("|| grid.maximum != range.max) { return std::nullopt; }", "|| grid.maximum != range.max) { return grid; }"),
        )


if __name__ == "__main__":
    unittest.main()
