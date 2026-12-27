"""Portable source controls for the private terrain lifecycle owner."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


OWNER = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/terrain_service.h"


class TerrainServiceTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(OWNER.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_nonmoving_owner_registers_one_unique_node_and_resets_it(self):
        def verify(source):
            require_order(source, '#include "lifecycle.h"', '#include "terrain_sampler.h"',
                          "namespace egp::terrain { class TerrainService final {", """
                Generator generator;
                const Lifecycle *graph = nullptr;
                bool attempted = false;
                public:
                TerrainService() = default;
                TerrainService(const TerrainService &) = delete;
                TerrainService &operator=(const TerrainService &) = delete;
                TerrainService(TerrainService &&) = delete;
                TerrainService &operator=(TerrainService &&) = delete;
            """)
            self.assertEqual(source.count("make_generator("), 1)
            self.assertEqual(body(source, "Lifecycle::Service registration()"), compact("""
                return { "egp_terrain", {}, [this]() {
                    if (!graph || graph->state() != Lifecycle::State::Starting || generator) {
                        return false;
                    }
                    auto node = make_generator();
                    if (!node || !node.unique()) {
                        return false;
                    }
                    generator = std::move(node);
                    return true;
                }, [this]() noexcept {
                    graph = nullptr;
                    generator.reset();
                } };
            """))

        self.check(verify,
                   ("TerrainService(const TerrainService &) = delete;", ""),
                   ("operator=(const TerrainService &) = delete", "operator=(const TerrainService &) = default"),
                   ("TerrainService(TerrainService &&) = delete", "TerrainService(TerrainService &&) = default"),
                   ("operator=(TerrainService &&) = delete", "operator=(TerrainService &&) = default"),
                   ('"egp_terrain", {},', '"other_terrain", {},'),
                   ("!graph || graph->state() != Lifecycle::State::Starting || generator", "generator"),
                   ("|| generator) {", ") {"),
                   ("auto node = make_generator();", "auto node = make_generator(); (void)make_generator();"),
                   ("if (!node || !node.unique())", "if (!node)"),
                   ("generator = std::move(node);", "generator = node;"),
                   ("graph = nullptr; generator.reset();", "generator.reset();"),
                   ("generator.reset();", ""))

    def test_dependent_initializer_is_scoped_to_the_bound_startup(self):
        def verify(source):
            self.assertEqual(body(source, """
                std::function<bool()> dependent_initializer(
                    std::function<bool(const Generator &)> initialize) const
            """), compact("""
                if (!initialize) {
                    return {};
                }
                return [this, initialize = std::move(initialize)]() {
                    return graph && graph->state() == Lifecycle::State::Starting &&
                            generator && initialize(generator);
                };
            """))
            self.assertNotIn(compact("return generator;"), source)
            self.assertNotIn(compact("return &generator;"), source)

        self.check(verify,
                   ("std::function<bool(const Generator &)> initialize", "std::function<bool(Generator &)> initialize"),
                   ("if (!initialize) { return {}; }", ""),
                   ("[this, initialize = std::move(initialize)]", "[this, &initialize]"),
                   ("graph && graph->state() == Lifecycle::State::Starting &&", ""),
                   ("graph->state() == Lifecycle::State::Starting", "graph->state() == Lifecycle::State::Running"),
                   ("generator && initialize(generator)", "initialize(generator)"),
                   ("initialize(generator);", "initialize(make_generator());"),
                   ("std::optional<Grid> sample(Tile tile) const {", """
                       const Generator &handle() const { return generator; }
                       std::optional<Grid> sample(Tile tile) const {
                   """))

    def test_start_binds_the_actual_graph_and_clears_on_failure(self):
        def verify(source):
            self.assertEqual(body(source, "bool start(Lifecycle &lifecycle)"), compact("""
                if (attempted || lifecycle.state() != Lifecycle::State::Ready) {
                    return false;
                }
                attempted = true;
                graph = &lifecycle;
                if (!lifecycle.start()) {
                    graph = nullptr;
                    return false;
                }
                if (!generator) {
                    graph = nullptr;
                    lifecycle.stop();
                    return false;
                }
                return true;
            """))

        self.check(verify,
                   ("attempted || lifecycle.state() != Lifecycle::State::Ready", "attempted"),
                   ("attempted || lifecycle.state() != Lifecycle::State::Ready",
                    "lifecycle.state() != Lifecycle::State::Ready"),
                   ("attempted = true;", ""),
                   ("graph = &lifecycle;", "graph = &other;"),
                   ("if (!lifecycle.start())", "if (!other.start())"),
                   ("if (!lifecycle.start()) { graph = nullptr; return false; }",
                    "if (!lifecycle.start()) { return false; }"),
                   ("if (!generator) { graph = nullptr; lifecycle.stop(); return false; }",
                    "if (!generator) { lifecycle.stop(); return false; }"),
                   ("lifecycle.stop();", ""),
                   ("graph = &lifecycle; if (!lifecycle.start()) { graph = nullptr; return false; }",
                    "if (!lifecycle.start()) { return false; } graph = &lifecycle;"))

    def test_ordinary_sample_requires_running_and_uses_the_existing_node(self):
        def verify(source):
            self.assertEqual(body(source, "std::optional<Grid> sample(Tile tile) const"), compact("""
                if (!graph || graph->state() != Lifecycle::State::Running) {
                    return std::nullopt;
                }
                return sample_tile(generator, tile);
            """))

        self.check(verify,
                   ("!graph || graph->state() != Lifecycle::State::Running", "!graph"),
                   ("!graph || graph->state() != Lifecycle::State::Running",
                    "graph->state() != Lifecycle::State::Running"),
                   ("graph->state() != Lifecycle::State::Running", "graph->state() != Lifecycle::State::Starting"),
                   ("return sample_tile(generator, tile);", "return sample_tile(make_generator(), tile);"),
                   ("return sample_tile(generator, tile);", "return sample_tile(generator, Tile::Left);"))


if __name__ == "__main__":
    unittest.main()
