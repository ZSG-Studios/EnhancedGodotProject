"""Source controls for generator identity across ordinary World checkpoints."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
SCENE_CAPTURE = "CheckpointScene::capture(std::uint64_t completed_tick) const"
RUNTIME_CAPTURE = "capture_runtime_checkpoint(const WorldRuntime &runtime)"
RESTORE = "CheckpointScene::restore(const WorldCheckpoint &saved, std::uint64_t expected_tick)"


class TerrainCheckpointOwnerTests(unittest.TestCase):
    def check_source(self, filename, verify, *mutations):
        source = (WORLD / filename).read_text(encoding="utf-8")
        verify(compact(source))
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, replacement, 1)
                self.assertNotEqual(compact(source), compact(changed))
                with self.assertRaises(AssertionError):
                    verify(compact(changed))

    def test_optional_generator_follows_tags_and_participates_in_equality(self):
        def verify(source):
            self.assertEqual(body(source, "struct WorldCheckpoint"), compact("""
                std::uint64_t tick = 0;
                Snapshot records;
                ComponentSnapshot components;
                std::vector<StableId> retired_ids{};
                std::optional<TagSnapshot> tags{};
                std::optional<terrain::GeneratorIdentity> generator{};
                bool operator==(const WorldCheckpoint &) const = default;
            """))

        self.check_source(
            "checkpoint.h", verify,
            ("generator{};", "generator{terrain::current_identity()};"),
            ("std::optional<terrain::GeneratorIdentity> generator{};", ""),
            ("std::optional<TagSnapshot> tags{};",
             "std::optional<terrain::GeneratorIdentity> generator{}; "
             "std::optional<TagSnapshot> tags{};"),
            ("bool operator==(const WorldCheckpoint &) const = default;",
             "bool operator==(const WorldCheckpoint &other) const { return tick == other.tick; }"),
        )

    def test_both_capture_results_copy_the_live_world(self):
        def verify(source):
            scene = body(source, SCENE_CAPTURE)
            runtime = body(source, RUNTIME_CAPTURE)
            require_order(scene, "WorldCheckpoint result{",
                          "result.generator = active->world.generator();", "return result;")
            require_order(runtime, "const World *world = runtime.world();",
                          "WorldCheckpoint result{", "result.generator = world->generator();",
                          "return result;")
            for capture in (scene, runtime):
                self.assertEqual(capture.count("result.generator"), 1)
                self.assertEqual(capture.count("returnresult;"), 1)
                self.assertNotIn("current_identity(", capture)

        self.check_source(
            "checkpoint.cpp", verify,
            ("result.generator = active->world.generator();", ""),
            ("result.generator = world->generator();", ""),
            ("result.generator = world->generator();",
             "result.generator = terrain::current_identity();"),
            ("const World *world = runtime.world();", "const World *world = other.world();"),
            ("result.generator = active->world.generator();",
             "return result; result.generator = active->world.generator();"),
        )

    def test_restore_checks_receiver_before_allocating_and_recreates_its_binding(self):
        def verify(source):
            restore = body(source, RESTORE)
            expected_prefix = compact("""
                const auto &expected = active->world.generator();
                if (saved.tick != expected_tick || !registry.frozen() || saved.generator != expected ||
                        saved.tags.has_value() != static_cast<bool>(active->tags) || !valid_values(saved.components)) {
                    return false;
                }
                std::unique_ptr<State> replacement;
                if (expected) {
                    const auto binding = terrain::GeneratorBinding::make(*expected);
                    if (!binding) {
                        return false;
                    }
                    replacement = std::make_unique<State>(registry, *binding, generation_limit);
                } else {
                    replacement = std::make_unique<State>(registry, generation_limit);
                }
            """)
            self.assertTrue(restore.startswith(expected_prefix), "receiver guard or State construction changed")
            self.assertEqual(restore.count("std::make_unique<State>"), 2)
            self.assertEqual(restore.count("saved.generator"), 1)
            self.assertNotIn("current_identity(", restore)
            require_order(source,
                          "CheckpointScene::CheckpointScene(TypeRegistry &types, terrain::GeneratorBinding binding, "
                          "std::uint32_t limit)",
                          "active(std::make_unique<State>(types, binding, limit))")

        self.check_source(
            "checkpoint.cpp", verify,
            ("const auto &expected = active->world.generator();", "const auto &expected = saved.generator;"),
            ("saved.generator != expected", "saved.generator && saved.generator != expected"),
            ("saved.generator != expected", "saved.generator == expected"),
            ("const auto &expected = active->world.generator();",
             "auto premature = std::make_unique<State>(registry, generation_limit); "
             "const auto &expected = active->world.generator();"),
            ("terrain::GeneratorBinding::make(*expected)", "terrain::GeneratorBinding::make(*saved.generator)"),
            ("if (!binding) {\n\t\t\treturn false;\n\t\t}", "if (!binding) { return true; }"),
            ("registry, *binding, generation_limit", "registry, generation_limit"),
            ("active(std::make_unique<State>(types, binding, limit))", "active(std::make_unique<State>(types, limit))"),
        )

    def test_restore_publishes_only_after_rows_components_tags_and_tick(self):
        def verify(source):
            restore = body(source, RESTORE)
            staging = compact("""
                if (!replacement->world.restore_rows(saved.records, saved.retired_ids) ||
                        !replacement->components.restore(saved.components)) {
                    return false;
                }
                if (active->tags) {
                    replacement->tags = active->tags->stage(replacement->world, saved.tags);
                    if (!replacement->tags) {
                        return false;
                    }
                }
                replacement->tick = saved.tick;
                active->tags.reset();
                active.swap(replacement);
                return true;
            """)
            self.assertTrue(restore.endswith(staging), "staging must finish before publishing")
            self.assertEqual(restore.count("active."), 1)
            self.assertEqual(restore.count("active->"), 5)
            self.assertNotIn("active=", restore)

        self.check_source(
            "checkpoint.cpp", verify,
            ("replacement->world.restore_rows", "active->world.restore_rows"),
            ("replacement->components.restore", "active->components.restore"),
            ("replacement->tick = saved.tick;", "active->tick = saved.tick;"),
            ("active.swap(replacement);", ""),
            ("active.swap(replacement);", "active.swap(replacement); active.swap(replacement);"),
            ("if (!replacement->world.restore_rows", "active.swap(replacement); if (!replacement->world.restore_rows"),
        )

    def test_scene_state_forwards_the_binding_to_the_world(self):
        def verify(source):
            state = body(source, "struct State")
            require_order(state,
                          "State(TypeRegistry &types, terrain::GeneratorBinding binding, std::uint32_t limit) :",
                          "world(binding, limit), components(world, types) {}")

        self.check_source(
            "checkpoint.h", verify,
            ("world(binding, limit), components(world, types)", "world(limit), components(world, types)"),
        )


if __name__ == "__main__":
    unittest.main()
