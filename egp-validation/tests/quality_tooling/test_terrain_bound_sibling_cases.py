"""Source controls for checked receiver sibling attachment."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_bound_sibling_cases.h"


class TerrainBoundSiblingCasesTests(unittest.TestCase):
    def check(self, verify, edits):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in edits:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_independent_donor_pairs_and_required_control_trials(self):
        def verify(source):
            capture = body(source, "inline std::optional<Pair> capture(")
            require_order(capture,
                          "world.spawn_batch(product.get()->scene)", "world.create(200)",
                          "!world.alive(temporary) || !world.destroy(temporary)",
                          "const auto slow = world.find(20);", "const auto fast = world.find(70);",
                          "BehaviorSequence::bind(world, clock, product, slow, fixture::right, 1, fast)",
                          "BehaviorSequence::bind(world, clock, product, fast, fixture::left, 2)",
                          "!clock.advance(10) || clock.begin_tick() != 1", "!pool.run(world,",
                          "first->tick() != SequenceStatus::Running || second->tick() != SequenceStatus::Running",
                          "!clock.complete_tick(1)",
                          "const auto a = BehaviorSequenceState::capture(*first);",
                          "const auto b = BehaviorSequenceState::capture(*second);",
                          "scene.capture(clock.completed())",
                          "image->records != product.get()->scene",
                          "image->retired_ids != std::vector<StableId>{ 200 }",
                          "a->next != 1 || a->open != std::vector<std::size_t>{ 0 }",
                          "b->next != 2 || b->open != std::vector<std::size_t>{ 0, 1 }",
                          "return Pair{ *image, slow, fast, *a, *b };")
            self.assertEqual(capture.count("return"), 6)
            exercise = body(source, "inline bool exercise()")
            require_order(exercise, "terrain::GeneratorBinding::make(terrain::current_identity())",
                          "if (!types.freeze() || !product || !product->get() || !binding) { return false; }",
                          "{ CheckpointScene a(types), b(types, *binding); plain = capture(a, *product);"
                          " bound = capture(b, *product); }",
                          "if (!plain || !bound || plain->checkpoint.generator) { return false; }",
                          "auto expected = plain->checkpoint;", "expected.generator = terrain::current_identity();",
                          "if (bound->checkpoint != expected) { return false; }",
                          "const bool control = attach(types, *product, *plain, *bound, Trial::Plain);",
                          "const bool matched = attach(types, *product, *plain, *bound, Trial::Bound);",
                          "const bool rejected = attach(types, *product, *plain, *bound, Trial::Mixed);",
                          "return control && matched && rejected;")
            self.assertEqual(re.findall(r"return[^;]+;", exercise),
                             ["returnfalse;"] * 3 + ["returncontrol&&matched&&rejected;"])
            self.assertEqual(body(source, "inline bool run_terrain_bound_sibling_cases()"),
                             compact("return egp::native_world_test::terrain_bound_sibling_cases::exercise();"))

        self.check(verify, (
            ("second->tick() != SequenceStatus::Running", "false"),
            ("BehaviorSequenceState::capture(*second)", "BehaviorSequenceState::capture(*first)"),
            ("bound = capture(b, *product)", "bound = capture(a, *product)"),
            ("expected.generator = terrain::current_identity();", ""),
            ("if (bound->checkpoint != expected) { return false; }", "if (bound->checkpoint != expected) { return true; }"),
            ("attach(types, *product, *plain, *bound, Trial::Plain)", "true"),
            ("attach(types, *product, *plain, *bound, Trial::Bound)", "true"),
            ("attach(types, *product, *plain, *bound, Trial::Mixed)", "true"),
            ("return control && matched && rejected;", "return matched && rejected;"),
            ("return egp::native_world_test::terrain_bound_sibling_cases::exercise();", "return true;"),
        ))

    def test_checked_receiver_uses_matching_first_and_only_replaces_second(self):
        def verify(source):
            attach = body(source, "inline bool attach(")
            require_order(attach,
                          "const auto &source = trial == Trial::Plain ? plain : bound;",
                          "const auto &image = source.checkpoint;",
                          "const auto destination = terrain::GeneratorBinding::make(terrain::current_identity());",
                          "auto clock = FixedStep::from_completed(10, 2, image.tick);",
                          "if (!destination || !clock || !clean(*clock, 1)) { return false; }",
                          "const auto *original = clock.get();", "std::size_t jobs = 0;",
                          "[&jobs](const TickInput &) { ++jobs;",
                          "auto runtime = trial == Trial::Plain"
                          " ? RestoredRuntime::create(types, image, clock, 1, std::move(systems))"
                          " : RestoredRuntime::create_bound(types, *destination, image, clock, 1, std::move(systems));",
                          "if (!runtime || clock || &runtime->clock() != original || !clean(runtime->clock(), 1) || jobs ||"
                          " !runtime->world() || !runtime->components() || runtime->capture() != image) { return false; }",
                          "if (world.generator() != image.generator ||"
                          " world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||"
                          " !world.alive(slow) || !world.alive(fast) || world.epoch() <= plain.fast.epoch ||"
                          " world.epoch() <= bound.fast.epoch || world.alive(plain.slow) || world.alive(plain.fast) ||"
                          " world.alive(bound.slow) || world.alive(bound.fast)) { return false; }",
                          "const auto &second = trial == Trial::Mixed ? plain.second : source.second;",
                          "const auto view = RestoredSequence::attach(*runtime, product,"
                          " { { 20, fixture::right, source.first, 70 }, { 70, fixture::left, second } });")
            self.assertEqual(attach.count("RestoredSequence::attach("), 1)
            self.assertEqual(attach.count("return"), 8)

        self.check(verify, (
            ("trial == Trial::Plain ? plain : bound", "trial == Trial::Mixed ? plain : bound"),
            ("!destination || !clock || !clean(*clock, 1)) { return false;", "!destination || !clock || !clean(*clock, 1)) { return true;"),
            ("RestoredRuntime::create_bound(types, *destination, image, clock, 1, std::move(systems))",
             "RestoredRuntime::create(types, image, clock, 1, std::move(systems))"),
            ("!runtime->components() || runtime->capture() != image) { return false;",
             "!runtime->components() || runtime->capture() != image) { return trial == Trial::Mixed;"),
            ("world.generator() != image.generator", "false"),
            ("world.alive(bound.fast)) { return false; }", "world.alive(bound.fast)) { return true; }"),
            ("++jobs;", ""),
            ("trial == Trial::Mixed ? plain.second : source.second", "source.second"),
            ("{ 20, fixture::right, source.first, 70 }", "{ 20, fixture::right, plain.first, 70 }"),
            ("const auto view = RestoredSequence::attach", "if (trial == Trial::Mixed) { return true; } const auto view = RestoredSequence::attach"),
        ))

    def test_matched_paths_advance_and_mismatch_leaves_no_partial_runtime(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool clean("), compact("""
                return clock.valid() && !clock.paused() && clock.duration() == 10 && !clock.remainder() &&
                    clock.scheduled() == tick && clock.begun() == tick && clock.completed() == tick;
            """))
            observed = body(source, "inline bool observed(")
            self.assertEqual(observed, compact("""
                const auto a = view.sequence(20);
                const auto b = view.sequence(70);
                return a && b && a->actor == slow && b->actor == fast && a->last_tick == tick && b->last_tick == tick &&
                    a->status == SequenceStatus::Running && b->status == SequenceStatus::Running &&
                    a->trace == live::Trace(live::slow.begin(), live::slow.begin() + (tick == 1 ? 1 : 2)) &&
                    b->trace == live::Trace(live::fast.begin(), live::fast.begin() + (tick == 1 ? 2 : 6));
            """))
            attach = body(source, "inline bool attach(")
            after_attach = attach.split(compact("{ 70, fixture::left, second } });"), 1)
            self.assertEqual(len(after_attach), 2)
            self.assertEqual(after_attach[1], compact("""
                if (jobs || &runtime->clock() != original || !clean(runtime->clock(), 1)) { return false; }
                if (trial == Trial::Mixed) {
                    return !view && !runtime->running() && !runtime->world() && !runtime->components() &&
                        !runtime->tags() && !runtime->capture() && !runtime->advance(10) && !jobs &&
                        clean(runtime->clock(), 1);
                }
                if (!view || !observed(*view, slow, fast, 1) || runtime->capture() != image || !runtime->advance(10)) {
                    return false;
                }
                auto expected = image;
                expected.tick = 2;
                return jobs == 1 && clean(runtime->clock(), 2) && observed(*view, slow, fast, 2) &&
                    runtime->capture() == expected;
            """))

        self.check(verify, (
            ("clock.scheduled() == tick", "clock.scheduled() >= tick"),
            ("jobs || &runtime->clock() != original", "&runtime->clock() != original"),
            ("&& !runtime->tags()", ""),
            ("&& !runtime->capture() && !runtime->advance(10)", "&& !runtime->advance(10)"),
            ("&& !runtime->advance(10) && !jobs", "&& !runtime->advance(10)"),
            ("!observed(*view, slow, fast, 1)", "false"),
            ("observed(*view, slow, fast, 2)", "true"),
            ("jobs == 1 && clean(runtime->clock(), 2)", "jobs <= 1 && clean(runtime->clock(), 2)"),
            ("expected.tick = 2;", "expected.tick = 1;"),
            ("(tick == 1 ? 2 : 6)", "(tick == 1 ? 2 : 2)"),
        ))


if __name__ == "__main__":
    unittest.main()
