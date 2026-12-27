"""Source controls for explicit terrain identity at restored runtime handoff."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_restored_cases.h"


class TerrainRestoredCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, signature, verify, *changes):
        original = body(self.source, signature)
        verify(original)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(original.count(needle), 1)
                mutant = original.replace(needle, compact(after), 1)
                self.assertNotEqual(mutant, original)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_opposite_binding_refuses_then_same_clock_and_image_retry(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
                const TagPolicy policy{ { marked }, 2 };
                auto clock = FixedStep::from_completed(10, 1, 7);
                if (!selected || !clock) { return false; }
                if (paused) {
                    if (!clock->advance(23)) { return false; }
                    clock->pause();
                }
                const auto *original = clock.get();
                const auto initial = [&](const FixedStep &value) {
                    return &value == original && at(value, 7, paused ? 2 : 0, paused ? 3 : 0, paused);
                };
                const auto attempt = [&](bool checked, Probe &probe) {
                    auto systems = probe.jobs(image.saved.records);
                    return checked ? RestoredRuntime::create_bound(types, *selected, image.saved, clock, workers,
                                               std::move(systems), policy) :
                                     RestoredRuntime::create(types, image.saved, clock, workers, std::move(systems), policy);
                };
                Probe rejected, accepted;
                if (!initial(*clock) || attempt(!bound, rejected) || !clock || !initial(*clock) || !rejected.discarded()) {
                    return false;
                }
                auto runtime = attempt(bound, accepted);
                if (!runtime || clock || !runtime->running() || !initial(runtime->clock()) || !runtime->world() ||
                        !runtime->components() || !runtime->tags() || runtime->capture() != image.saved ||
                        !accepted.calls.empty() || accepted.retained.expired()) { return false; }
                const auto &world = *runtime->world();
                const auto child = world.find(20);
                if (world.epoch() <= image.original.epoch || world.epoch() <= other.epoch || !world.alive(child) ||
                        world.alive(image.original) || world.alive(other) || world.parent(child) != world.find(10) ||
                        world.world_position(child) != Vec3{ 2, 3, 0 } || world.generator() != image.saved.generator ||
                        world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||
                        runtime->components()->activation(child, payload.id) != ComponentSwitch{ false } ||
                        !runtime->tags()->contains(child, marked) || runtime->tags()->contains(image.original, marked)) {
                    return false;
                }
                auto expected = image.saved;
                const auto committed = [&](Count tick, Count debt, Count fraction, const std::vector<Count> &calls) {
                    expected.tick = tick;
                    return runtime->running() && &runtime->clock() == original && at(runtime->clock(), tick, debt, fraction, false) &&
                            accepted.calls == calls && rejected.discarded() && runtime->capture() == expected &&
                            runtime->world()->find(20) == child;
                };
                if (paused) {
                    if (!runtime->advance(100) || !initial(runtime->clock()) || !accepted.calls.empty() ||
                            runtime->capture() != image.saved) { return false; }
                    runtime->resume();
                    if (!runtime->advance(0) || !committed(8, 1, 3, { 8 }) ||
                            !runtime->advance(0) || !committed(9, 0, 3, { 8, 9 }) ||
                            !runtime->advance(6) || !committed(9, 0, 9, { 8, 9 }) ||
                            !runtime->advance(1) || !committed(10, 0, 0, { 8, 9, 10 })) { return false; }
                } else if (!runtime->advance(10) || !committed(8, 0, 0, { 8 })) { return false; }
                runtime.reset();
                return accepted.retained.expired() && rejected.discarded();
            """))

        self.check_mutations(
            "inline bool retry(", verify,
            ("return &value == original && at(value, 7, paused ? 2 : 0, paused ? 3 : 0, paused);",
             "return at(value, 7, 0, 0, false);"),
            ("attempt(!bound, rejected)", "attempt(bound, rejected)"),
            ("|| !clock || !initial(*clock) || !rejected.discarded()", "|| !rejected.discarded()"),
            ("auto runtime = attempt(bound, accepted);",
             "clock = FixedStep::from_completed(10, 1, 7); auto runtime = attempt(bound, accepted);"),
            ("auto runtime = attempt(bound, accepted);", "return true; auto runtime = attempt(bound, accepted);"),
            ("!runtime || clock ||", "!runtime ||"),
            ("world.epoch() <= image.original.epoch || world.epoch() <= other.epoch", "world.epoch() == image.original.epoch"),
            ("|| world.generator() != image.saved.generator", ""),
            ("runtime->capture() == expected", "runtime->capture()->tick == expected.tick"),
            ("!committed(9, 0, 9, { 8, 9 })", "!committed(9, 0, 3, { 8, 9 })"),
            ("runtime->resume();", ""),
            ("runtime.reset(); return accepted.retained.expired() && rejected.discarded();", "return true;"),
        )

    def test_probes_measure_live_callback_inputs_and_release_rejected_work(self):
        self.assertEqual(body(self.source, "inline bool at("), compact("""
            return clock.valid() && clock.duration() == 10 && clock.begun() == tick && clock.completed() == tick &&
                   clock.scheduled() == tick + debt && clock.outstanding() == debt &&
                   clock.remainder() == fraction && clock.paused() == paused;
        """))

        def jobs(source):
            self.assertEqual(source, compact("""
                auto expected = std::make_shared<const Snapshot>(rows);
                retained = expected;
                return { { Phase::Simulate, 1, [this, expected](const TickInput &input) {
                    calls.push_back(input.delta == 10 && input.snapshot == *expected ? input.tick : 0);
                    return Commands{};
                }, {}, {}, {} } };
            """))

        self.assertEqual(body(self.source, "bool discarded() const"), compact("return calls.empty() && retained.expired();"))
        self.check_mutations(
            "std::vector<TickSystem> jobs(", jobs,
            ("retained = expected;", ""),
            ("input.delta == 10 && input.snapshot == *expected ? input.tick : 0", "input.tick"),
        )

    def test_branch_wrong_value_and_late_failure_remain_distinct(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
                const TagPolicy policy{ { marked }, 2 };
                auto clock = FixedStep::from_completed(10, 1, 7);
                Probe plain, changed, invalid;
                if (!selected || !clock || !saved.generator) { return false; }
                const auto branch = RestoredRuntime::from_checkpoint(types, saved, 10, 1, workers, plain.jobs(saved.records), policy);
                if (branch || !plain.discarded()) { return false; }
                const auto *original = clock.get();
                auto wrong = saved;
                ++wrong.generator->algorithm_revision;
                const auto mismatch = RestoredRuntime::create_bound(types, *selected, wrong, clock, workers,
                                                                     changed.jobs(saved.records), policy);
                if (mismatch || clock.get() != original || !at(*clock, 7, 0, 0, false) || !changed.discarded()) { return false; }
                auto duplicate = invalid.jobs(saved.records);
                duplicate.push_back(duplicate.front());
                const auto bad_graph = RestoredRuntime::create_bound(types, *selected, saved, clock, workers,
                                                                      std::move(duplicate), policy);
                return !bad_graph && clock.get() == original && at(*clock, 7, 0, 0, false) && invalid.discarded();
            """))

        self.check_mutations(
            "inline bool refusals(", verify,
            ("if (branch || !plain.discarded()) { return false; }", ""),
            ("++wrong.generator->algorithm_revision;", "wrong.generator.reset();"),
            ("*selected, wrong, clock", "*selected, saved, clock"),
            ("|| !changed.discarded()", ""),
            ("duplicate.push_back(duplicate.front());", ""),
            ("&& invalid.discarded();", ";"),
        )

    def test_equivalent_images_and_every_scenario_required_at_both_worker_counts(self):
        def exercise(source):
            self.assertEqual(source, compact("""
                TypeRegistry types;
                if (types.register_type(payload) != RegistrationResult::Added || !types.freeze()) { return false; }
                Image plain, bound;
                {
                    const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
                    if (!binding) { return false; }
                    CheckpointScene ordinary(types), selected(types, *binding);
                    if (!capture(ordinary, plain) || !capture(selected, bound)) { return false; }
                }
                WorldCheckpoint expected{ 7, { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } },
                    { { payload, { { 20, StableId{ 77 }, ComponentSwitch{ false } } } } },
                    { 90 }, TagSnapshot{ { marked, { 20 } } } };
                if (plain.saved != expected) { return false; }
                expected.generator = terrain::current_identity();
                if (bound.saved != expected) { return false; }
                const bool ordinary = retry(types, plain, bound.original, false, false, workers);
                const bool selected = retry(types, bound, plain.original, true, false, workers);
                const bool ordinary_paused = retry(types, plain, bound.original, false, true, workers);
                const bool selected_paused = retry(types, bound, plain.original, true, true, workers);
                const bool refused = refusals(types, bound.saved, workers);
                return ordinary && selected && ordinary_paused && selected_paused && refused;
            """))

        def capture(source):
            self.assertEqual(source, compact("""
                auto &world = scene.world();
                const auto root = world.create(10, { 2, 0, 0 });
                out.original = world.create(20, { 0, 3, 0 }, root);
                if (!world.alive(root) || !world.alive(out.original) || !world.destroy(world.create(90)) ||
                        !scene.components().insert(out.original, payload.id, StableId{ 77 }, ComponentSwitch{ false }) ||
                        !scene.configure_tags({ marked }, 2) || !scene.tags()->add(out.original, marked)) { return false; }
                const auto image = scene.capture(7);
                if (!image) { return false; }
                out.saved = *image;
                return true;
            """))

        def wrapper(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::terrain_restored_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            "inline bool exercise(", exercise,
            ("CheckpointScene ordinary(types), selected(types, *binding);",
             "CheckpointScene ordinary(types), selected(types);"),
            ("expected.generator = terrain::current_identity();", ""),
            ("retry(types, plain, bound.original, false, true, workers)",
             "retry(types, plain, bound.original, false, false, workers)"),
            ("const bool refused = refusals(types, bound.saved, workers);", "const bool refused = true;"),
            ("&& selected_paused && refused", "&& selected_paused"),
        )
        self.check_mutations(
            "inline bool capture(", capture,
            ("const auto image = scene.capture(7);", "return true; const auto image = scene.capture(7);"),
            ("|| !world.destroy(world.create(90))", ""),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
        )
        self.check_mutations(
            "inline bool run_terrain_restored_cases()", wrapper,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("cases::exercise(2)", "serial && cases::exercise(2)"),
            ("serial && parallel", "serial || parallel"),
        )


if __name__ == "__main__":
    unittest.main()
