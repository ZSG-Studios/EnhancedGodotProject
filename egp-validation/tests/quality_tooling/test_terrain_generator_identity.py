"""Source controls for the private, vendor-independent terrain identity."""

import ast
from pathlib import Path
import struct
import unittest

from test_forward_shadow_writes import body, compact


ROOT = Path(__file__).resolve().parents[3]
IDENTITY = ROOT / "egp-engine/core/egp_world/terrain_identity.h"
PRODUCER = ROOT / "egp-tools/xmake/dependencies/recipes/optional.py"
FASTNOISE2 = "c35d6041ce7efc05bc84e26d762f6a38d2dcc71e"
FASTSIMD = "1059f95cfda54910c252a038eb52466253a740cc"


def binary32(value):
    bits = int.from_bytes(struct.pack(">f", value), "big")
    return f"0x{bits:08x}u"


class TerrainGeneratorIdentityTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(IDENTITY.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_owned_types_compare_every_field_exactly(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("""
                #pragma once
                #include <array>
                #include <cstdint>
                namespace egp::terrain {
            """)))
            self.assertEqual(source.count("#include"), 2)
            self.assertEqual(body(source, "struct GeneratorIdentity"), compact("""
                enum class Backend : std::uint8_t { Unknown, FastNoise2, FastNoiseLite };
                enum class Algorithm : std::uint8_t { Unknown, Simplex2D };
                enum class MathPolicy : std::uint8_t { Unknown, RelaxedSIMD };
                enum class Precision : std::uint8_t { Unknown, Binary32 };
                enum class Layout : std::uint8_t { Unknown, XFastestXZ };
                using Revision = std::array<char, 41>;

                std::uint32_t schema_version{};
                std::uint32_t algorithm_revision{};
                Backend backend{};
                Algorithm algorithm{};
                std::array<std::uint16_t, 3> backend_version{};
                Revision fastnoise2_revision{};
                Revision fastsimd_revision{};
                MathPolicy math_policy{};
                Precision precision{};
                std::int32_t seed{};
                std::int32_t seed_offset{};
                std::uint32_t scale_bits{};
                std::uint32_t output_min_bits{};
                std::uint32_t output_span_bits{};
                std::uint32_t step_x_bits{};
                std::uint32_t step_z_bits{};
                Layout layout{};
                std::uint32_t width{};
                std::uint32_t height{};
                std::uint32_t row_stride{};
                std::uint32_t tile_stride_x{};

                constexpr bool operator==(const GeneratorIdentity &) const = default;
            """))
            self.assertIn(compact("static_assert(GeneratorIdentity{} != current_identity());"), source)

        self.check(verify,
                   ("#include <cstdint>", "#include <cstdint>\n#include <FastNoise/FastNoise.h>"),
                   ("Unknown, FastNoise2, FastNoiseLite", "FastNoise2, Unknown, FastNoiseLite"),
                   ("std::array<char, 41>", "std::array<char, 40>"),
                   ("Revision fastsimd_revision{};", "const char *fastsimd_revision{};"),
                   ("std::int32_t seed_offset{};", ""),
                   ("std::int32_t seed{};", "std::uint32_t seed{};"),
                   ("std::uint32_t scale_bits{};", "float scale_bits{};"),
                   ("constexpr bool operator==(const GeneratorIdentity &) const = default;",
                    "constexpr bool operator==(const GeneratorIdentity &other) const { "
                    "return seed + seed_offset == other.seed + other.seed_offset; }"),
                   ("static_assert(GeneratorIdentity{} != current_identity());", ""))

    def test_factory_has_one_exact_supported_recipe(self):
        def verify(source):
            self.assertEqual(source.count("constexprGeneratorIdentitycurrent_identity("), 1)
            self.assertEqual(body(source, "constexpr GeneratorIdentity current_identity()"), compact(f"""
                using Id = GeneratorIdentity;
                return {{
                    .schema_version = 1,
                    .algorithm_revision = 1,
                    .backend = Id::Backend::FastNoise2,
                    .algorithm = Id::Algorithm::Simplex2D,
                    .backend_version = {{ 1, 1, 1 }},
                    .fastnoise2_revision = std::to_array("{FASTNOISE2}"),
                    .fastsimd_revision = std::to_array("{FASTSIMD}"),
                    .math_policy = Id::MathPolicy::RelaxedSIMD,
                    .precision = Id::Precision::Binary32,
                    .seed = 1337,
                    .seed_offset = 0,
                    .scale_bits = {binary32(100)},
                    .output_min_bits = {binary32(-1)},
                    .output_span_bits = {binary32(2)},
                    .step_x_bits = {binary32(1)},
                    .step_z_bits = {binary32(1)},
                    .layout = Id::Layout::XFastestXZ,
                    .width = 32,
                    .height = 32,
                    .row_stride = 32,
                    .tile_stride_x = 31,
                }};
            """))

        self.check(verify,
                   (".schema_version = 1", ".schema_version = 2"),
                   (".algorithm_revision = 1", ".algorithm_revision = 2"),
                   ("Id::Backend::FastNoise2", "Id::Backend::FastNoiseLite"),
                   ("Id::Algorithm::Simplex2D", "Id::Algorithm::Unknown"),
                   (".backend_version = { 1, 1, 1 }", ".backend_version = { 1, 1, 0 }"),
                   (FASTNOISE2, "0" + FASTNOISE2[1:]),
                   (FASTSIMD, "f7e9ce6fca475731c0a3c115ec29dcfd36886b2a"),
                   ("Id::MathPolicy::RelaxedSIMD", "Id::MathPolicy::Unknown"),
                   ("Id::Precision::Binary32", "Id::Precision::Unknown"),
                   (".seed = 1337", ".seed = 1338"),
                   (".seed_offset = 0", ".seed_offset = 1"),
                   (".seed = 1337, .seed_offset = 0", ".seed = 1336, .seed_offset = 1"),
                   (".scale_bits = 0x42c80000u", f".scale_bits = {binary32(50)}"),
                   (".output_min_bits = 0xbf800000u", f".output_min_bits = {binary32(0)}"),
                   (".output_span_bits = 0x40000000u", f".output_span_bits = {binary32(1)}"),
                   (".step_x_bits = 0x3f800000u", f".step_x_bits = {binary32(2)}"),
                   (".step_z_bits = 0x3f800000u", f".step_z_bits = {binary32(2)}"),
                   ("Id::Layout::XFastestXZ", "Id::Layout::Unknown"),
                   (".width = 32", ".width = 31"),
                   (".height = 32", ".height = 31"),
                   (".row_stride = 32", ".row_stride = 31"),
                   (".tile_stride_x = 31", ".tile_stride_x = 32"))

    def test_recipe_declarations_match_the_pinned_build_inputs(self):
        # Read literal configuration without importing or running the dependency recipe.
        module = ast.parse(PRODUCER.read_text(encoding="utf-8"))
        recipe = next(node for node in module.body
                      if isinstance(node, ast.FunctionDef) and node.name == "recipes")
        self.assertEqual(len(recipe.body), 1)
        self.assertIsInstance(recipe.body[0], ast.Return)
        producer = ast.literal_eval(recipe.body[0].value)["fastnoise2"]
        self.assertEqual(producer["source"], "egp-gde/gde-fastnoise2/FastNoise2")
        self.assertIn('FASTNOISE2_VERSION="1.1.1"', producer["consumer_defines"])
        self.assertIn("FASTSIMD_IS_RELAXED=1", producer["consumer_defines"])
        self.assertEqual([(entry["name"], entry["revision"], entry["cmake_option"])
                          for entry in producer["requires"]],
                         [("FastSIMD", FASTSIMD, "CPM_FastSIMD_SOURCE")])


if __name__ == "__main__":
    unittest.main()
