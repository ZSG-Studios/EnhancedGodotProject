"""Source controls for the bound terrain runtime checkpoint fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_runtime_cases.h"
WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class TerrainRuntimeCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact(FIXTURE.read_text(encoding="utf-8"))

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

    def test_bound_start_uses_checked_token_and_scope_ends_before_live_capture(self):
        def launch(source):
            self.assertEqual(source, compact("""
                const auto binding = terrain::GeneratorBinding::make(identity);
                return binding && runtime.start_bound(std::move(config), *binding);
            """))

        def setup(source):
            require_order(
                source,
                "RuntimeConfig config; config.workers = workers; config.duration = 10; config.types = { marker };",
                "if (!empty) { config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };",
                "config.components = { { 10, marker.id, StableId{ 77 }, ComponentSwitch{ false } } }; }",
                "config.systems = { { { Phase::Simulate, 1, [](const Snapshot &rows) {",
                "if (rows.empty()) { return Commands{ Spawn{ { { 10, 0, { 2, 0, 0 } } } } }; }",
                "return Commands{ Destroy{ 20 } };",
                "return config;",
            )

        self.check_mutations(
            body(self.fixture, "inline bool launch("), launch,
            ("GeneratorBinding::make(identity)", "GeneratorBinding::make(terrain::current_identity())"),
            ("binding && runtime.start_bound(std::move(config), *binding)", "runtime.start(std::move(config))"),
        )
        self.check_mutations(
            body(self.fixture, "inline RuntimeConfig setup("), setup,
            ("config.workers = workers;", "config.workers = 1;"),
            ("return Commands{ Destroy{ 20 } };", "return Commands{};"),
        )
        runtime = compact((WORLD / "world_runtime.cpp").read_text(encoding="utf-8"))
        self.assertEqual(body(runtime, "bool WorldRuntime::start(RuntimeConfig config)"), compact("""
            return start_impl({ std::move(config), std::nullopt });
        """))
        self.assertEqual(body(runtime, "bool WorldRuntime::start_bound("), compact("""
            return start_impl({ std::move(config), std::move(binding) });
        """))

        def startup(source):
            self.assertEqual(source, compact("""
                if (services.state() != Lifecycle::State::Ready) { return false; }
                pending.emplace(std::move(startup));
                const bool started = services.start();
                pending.reset();
                return started;
            """))

        self.check_mutations(
            body(runtime, "bool WorldRuntime::start_impl("), startup,
            ("pending.reset();", ""),
            ("pending.reset(); return started;", "return started; pending.reset();"),
            ("const bool started = services.start();", "const bool started = true;"),
        )
        checkpoint = compact((WORLD / "checkpoint.cpp").read_text(encoding="utf-8"))
        require_order(
            body(checkpoint, "capture_runtime_checkpoint(const WorldRuntime &runtime)"),
            "const FixedStep *clock = runtime.clock();",
            "const World *world = runtime.world();",
            "WorldCheckpoint result{ clock->completed(), world->snapshot(), {}, world->retired_ids() };",
            "result.generator = world->generator();",
            "return result;",
        )

    def test_bound_and_plain_runs_capture_real_world_and_stop_twice(self):
        def verify(source):
            self.assertEqual(source, compact("""
                WorldRuntime runtime;
                if (!closed(runtime)) { return {}; }
                if (bound) {
                    auto wrong = terrain::current_identity();
                    wrong.backend = terrain::GeneratorIdentity::Backend::FastNoiseLite;
                    if (launch(runtime, setup(workers, empty), wrong) || !closed(runtime)) { return {}; }
                    wrong = terrain::current_identity();
                    --wrong.seed;
                    ++wrong.seed_offset;
                    if (launch(runtime, setup(workers, empty), wrong) || !closed(runtime) ||
                            !launch(runtime, setup(workers, empty), terrain::current_identity())) { return {}; }
                } else if (!runtime.start(setup(workers, empty))) { return {}; }

                WorldCheckpoint initial;
                if (bound) { initial.generator = terrain::current_identity(); }
                if (!empty) {
                    initial.records = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
                    initial.components = { { marker, { { 10, StableId{ 77 }, ComponentSwitch{ false } } } } };
                }
                const auto first = capture_runtime_checkpoint(runtime);
                if (!runtime.world() || !runtime.world()->epoch() || runtime.world()->generator() != initial.generator ||
                        first != initial) { return {}; }
                const auto epoch = runtime.world()->epoch();
                const bool restarted = bound ? runtime.start(setup(workers, empty)) :
                        launch(runtime, setup(workers, empty), terrain::current_identity());
                if (restarted || !runtime.world() || runtime.world()->epoch() != epoch ||
                        capture_runtime_checkpoint(runtime) != initial || !runtime.advance(10)) { return {}; }

                auto expected = initial;
                expected.tick = 1;
                expected.records = { { 10, 0, { 2, 0, 0 } } };
                if (!empty) { expected.retired_ids = { 20 }; }
                auto last = capture_runtime_checkpoint(runtime);
                if (!runtime.world() || runtime.world()->epoch() != epoch || runtime.world()->generator() != expected.generator ||
                        !runtime.clock() || runtime.clock()->completed() != 1 || last != expected) { return {}; }
                runtime.stop();
                runtime.stop();
                if (!closed(runtime) || runtime.advance(10) || first != initial || last != expected) { return {}; }
                return last;
            """))

        self.check_mutations(
            body(self.fixture, "inline std::optional<WorldCheckpoint> run("), verify,
            ("WorldRuntime runtime;", "return WorldCheckpoint{}; WorldRuntime runtime;"),
            ("wrong.backend = terrain::GeneratorIdentity::Backend::FastNoiseLite;", ""),
            ("if (launch(runtime, setup(workers, empty), wrong) || !closed(runtime)) { return {}; }", ""),
            ("launch(runtime, setup(workers, empty), wrong) || !closed(runtime) || !launch", "!launch"),
            ("++wrong.seed_offset;", ""),
            ("} else if (!runtime.start(setup(workers, empty))) { return {}; }", "}"),
            ("const auto first = capture_runtime_checkpoint(runtime);", "const auto first = initial;"),
            ("|| capture_runtime_checkpoint(runtime) != initial", ""),
            ("|| !runtime.advance(10)", ""),
            ("auto last = capture_runtime_checkpoint(runtime);", "auto last = expected;"),
            ("expected.retired_ids = { 20 };", ""),
            ("runtime.stop(); runtime.stop();", "runtime.stop();"),
            ("|| runtime.advance(10) || first != initial || last != expected", "|| runtime.advance(10)"),
        )

    def test_rejected_bindings_and_failed_startups_have_distinct_outcomes(self):
        self.assertEqual(body(self.fixture, "inline bool closed("), compact("""
            return !runtime.running() && !runtime.world() && !runtime.registry() && !runtime.components() &&
                    !runtime.tag_state() && !runtime.clock() && !capture_runtime_checkpoint(runtime);
        """))

        def verify(source):
            self.assertEqual(source, compact("""
                auto config = setup(workers, false);
                if (late) { config.components.front().owner = 99; }
                else { config.scene.back().parent = 99; }
                WorldRuntime runtime;
                if (launch(runtime, std::move(config), terrain::current_identity()) || !closed(runtime) ||
                        runtime.start(setup(workers, false))) { return false; }
                runtime.stop();
                return closed(runtime);
            """))

        self.check_mutations(
            body(self.fixture, "inline bool failed_start("), verify,
            ("config.components.front().owner = 99;", "config.scene.back().parent = 99;"),
            ("else { config.scene.back().parent = 99; }", ""),
            ("launch(runtime, std::move(config), terrain::current_identity())", "false"),
            ("|| !closed(runtime)", ""),
            ("|| runtime.start(setup(workers, false))", ""),
            ("runtime.stop(); return closed(runtime);", "return true;"),
        )

    def test_all_four_scenarios_and_both_worker_counts_are_mandatory(self):
        def exercise(source):
            self.assertEqual(source, compact("""
                const bool populated = compare(workers, false);
                const bool empty = compare(workers, true);
                const bool spawn = failed_start(workers, false);
                const bool component = failed_start(workers, true);
                return populated && empty && spawn && component;
            """))

        def compare(source):
            self.assertEqual(source, compact("""
                const auto bound = run(workers, empty, true);
                const auto plain = run(workers, empty, false);
                if (!bound || !plain || bound->generator != terrain::current_identity() || plain->generator || bound == plain) {
                    return false;
                }
                auto rows_only = *bound;
                rows_only.generator.reset();
                return rows_only == *plain;
            """))

        def wrapper(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::terrain_runtime_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            body(self.fixture, "inline bool exercise("), exercise,
            ("const bool populated = compare(workers, false);", "return true; const bool populated = compare(workers, false);"),
            ("failed_start(workers, false)", "failed_start(workers, true)"),
            ("&& spawn && component", "&& spawn"),
        )
        self.check_mutations(
            body(self.fixture, "inline bool compare("), compare,
            ("run(workers, empty, false)", "run(workers, empty, true)"),
            ("|| bound == plain", ""),
            ("rows_only.generator.reset();", ""),
        )
        self.check_mutations(
            body(self.fixture, "inline bool run_terrain_runtime_cases()"), wrapper,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("cases::exercise(2)", "serial && cases::exercise(2)"),
            ("serial && parallel", "serial || parallel"),
        )


if __name__ == "__main__":
    unittest.main()
