"""Source checks for the synchronous, World-scoped terrain regeneration bridge."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
BRIDGE = "terrain_regeneration.h"
SIGNATURE = (
    "[[nodiscard]] inline std::optional<Grid> regenerate("
    "const World &active, const TerrainService &owner, const GridRequest &request)"
)
REQUEST = """
    std::uint64_t epoch{};
    GeneratorIdentity expected{};
    Tile tile{};
"""
CHECKED_SAMPLE = """
    const auto &bound = active.generator();
    if (!request.epoch || active.epoch() != request.epoch || !bound ||
            *bound != request.expected || *bound != current_identity() ||
            (request.tile != Tile::Left && request.tile != Tile::Right)) {
        return std::nullopt;
    }
    return owner.sample(request.tile);
"""


class TerrainRegenerationTests(unittest.TestCase):
    def check(self, filename, verify, mutations=()):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1, original)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def verify_bridge(self, source):
        scoped = body(source, "namespace egp::terrain")
        self.assertEqual(body(scoped, "struct GridRequest"), compact(REQUEST))
        self.assertEqual(body(scoped, SIGNATURE), compact(CHECKED_SAMPLE))
        self.assertEqual(source.count("regenerate("), 1)
        self.assertEqual(source.count("owner.sample("), 1)
        self.assertNotIn("sample_tile(", source)
        self.assertNotIn("dependent_initializer(", source)

    def test_request_owns_values_and_borrows_only_const_inputs(self):
        self.check(BRIDGE, self.verify_bridge, (
            ("const World &active", "World &active"),
            ("const TerrainService &owner", "TerrainService &owner"),
            ("const GridRequest &request", "GridRequest request"),
            ("GeneratorIdentity expected{};", "const GeneratorIdentity &expected;"),
        ))

    def test_only_matching_live_supported_requests_reach_checked_sampling(self):
        dispatch = "return owner.sample(request.tile);"
        self.check(BRIDGE, self.verify_bridge, (
            ("const auto &bound = active.generator();",
             "const auto &bound = active.generator(); owner.sample(request.tile);"),
            ("!request.epoch || ", ""),
            ("active.epoch() != request.epoch || ", ""),
            ("active.epoch() != request.epoch", "active.epoch() == request.epoch"),
            ("!bound || ", ""),
            ("*bound != request.expected", "bound->seed != request.expected.seed"),
            ("*bound != current_identity()", "bound->seed != current_identity().seed"),
            ("*bound != current_identity() || ", ""),
            ("request.tile != Tile::Left && request.tile != Tile::Right",
             "request.tile != Tile::Left || request.tile != Tile::Right"),
            (" || (request.tile != Tile::Left && request.tile != Tile::Right)", ""),
            ("return std::nullopt;", dispatch),
            ("const auto &bound = active.generator();",
             "return Grid{}; const auto &bound = active.generator();"),
            (dispatch, "return Grid{};"),
            (dispatch, "return sample_tile(generator, request.tile);"),
        ))

    def test_complete_identity_comparison_includes_both_dependency_revisions(self):
        def verify(source):
            identity = body(source, "struct GeneratorIdentity")
            for field in ("fastnoise2_revision", "fastsimd_revision"):
                self.assertIn(compact(f"Revision {field}{{}};"), identity)
            self.assertIn(compact(
                "constexpr bool operator==(const GeneratorIdentity &) const = default;"
            ), identity)

        equality = "constexpr bool operator==(const GeneratorIdentity &) const = default;"
        self.check("terrain_identity.h", verify, (
            (equality, "constexpr bool operator==(const GeneratorIdentity &peer) const { return seed == peer.seed; }"),
            ("Revision fastnoise2_revision{};", ""),
            ("Revision fastsimd_revision{};", ""),
        ))

    def test_plain_world_starts_without_a_recipe(self):
        def verify_world(source):
            world = body(source, "class World")
            self.assertIn(compact("std::optional<terrain::GeneratorIdentity> generator_identity{};"), world)
            self.assertEqual(body(world, "&generator() const noexcept"), "returngenerator_identity;")

        def verify_constructor(source):
            self.assertEqual(body(source, "World::World(std::uint32_t limit)"), "")

        self.check("world.h", verify_world, (
            ("generator_identity{};", "generator_identity{terrain::current_identity()};"),
            ("return generator_identity;", "return terrain::current_identity();"),
        ))
        self.check("world.cpp", verify_constructor, (
            ("generation_limit(limit) {}", "generation_limit(limit) { generator_identity = terrain::current_identity(); }"),
        ))


if __name__ == "__main__":
    unittest.main()
