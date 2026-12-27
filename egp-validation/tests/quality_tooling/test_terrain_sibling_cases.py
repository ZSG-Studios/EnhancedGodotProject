"""Source controls for the three restored terrain sibling trials."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_sibling_cases.h"


class TerrainSiblingCasesTests(unittest.TestCase):
    def check(self, verify, mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_actual_shared_capture_and_independent_generator_controls(self):
        def verify(source):
            launch = body(source, "inline std::optional<SequenceCapture> siblings()")
            require_order(launch, "fixture::cook(fixture::Shape::Ordered)", "config.duration = 10;",
                          "config.max_ticks_per_batch = 1;", "config.workers = 1;",
                          "Phase::Simulate", "Standalone source;",
                          "source.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } })",
                          "!source.advance(10)", "return {};", "return source.capture_sequences();")
            self.assertEqual(re.findall(r"\breturn(?:\{\}|source\.capture_sequences\(\));", launch),
                             ["return{};", "returnsource.capture_sequences();"])
            self.assertEqual(launch.count("return"), 3)
            capture = body(source, "inline std::optional<Independent> capture(")
            require_order(capture, "world.spawn_batch(batch.product().get()->scene)", "world.find(70)",
                          "BehaviorSequence::bind(world, clock, batch.product(), actor, fixture::left, 2)",
                          "!clock.advance(10)", "clock.begin_tick() != 1", "!pool.run(world",
                          "player->tick() != SequenceStatus::Running", "!clock.complete_tick(1)",
                          "scene.capture(clock.completed()) != expected",
                          "BehaviorSequenceState::capture(*player)", "batch.rows()[1].state",
                          "state->tick() != 1 || state->next != second.next || state->open != second.open",
                          "return Independent{ *state, actor };")
            self.assertEqual(capture.count("return"), 5)
            exercise = body(source, "inline bool exercise()")
            require_order(exercise, "CheckpointScene plain(types), bound(types, *binding);",
                          "auto expected = batch->checkpoint();",
                          "expected.generator = terrain::current_identity();",
                          "equal = capture(plain, *batch, batch->checkpoint());",
                          "foreign = capture(bound, *batch, expected); }",
                          "if (!equal || !foreign) { return false; }", "const bool shared = observe(")

        self.check(verify, (
            ("source.capture_sequences()", "std::optional<SequenceCapture>{}"),
            ("!source.advance(10)", "false"),
            ("!pool.run(world", "!pool.run(scene.world()"),
            ("scene.capture(clock.completed()) != expected", "false"),
            ("state->open != second.open", "false"),
            ("expected.generator = terrain::current_identity();", ""),
            ("capture(bound, *batch, expected)", "capture(plain, *batch, expected)"),
            ("capture(plain, *batch, batch->checkpoint())", "capture(bound, *batch, batch->checkpoint())"),
        ))

    def test_matching_first_sibling_and_all_three_trials_are_mandatory(self):
        def verify(source):
            exercise = body(source, "inline bool exercise()")
            require_order(exercise, "batch->checkpoint().generator", "batch->checkpoint().tick != 1",
                          "batch->rows().size() != 2", "rows[0].actor != 20 || rows[0].target != 70",
                          "rows[0].state.next != 1", "rows[1].actor != 70 || rows[1].target",
                          "rows[1].state.next != 2", "const bool shared = observe(types, *batch, nullptr, false);",
                          "const bool independent = observe(types, *batch, &*equal, false);",
                          "const bool mixed = observe(types, *batch, &*foreign, true);")
            self.assertEqual(exercise.count("observe("), 3)
            self.assertEqual(re.findall(r"return[^;]+;", exercise),
                             ["returnfalse;"] * 3 + ["returnshared&&independent&&mixed;"])
            wrapper = body(source, "inline bool run_terrain_sibling_cases()")
            self.assertEqual(wrapper, compact("return egp::native_world_test::terrain_sibling_cases::exercise();"))

        self.check(verify, (
            ("rows[0].target != 70", "false"),
            ("const bool shared = observe(types, *batch, nullptr, false);", "const bool shared = true;"),
            ("observe(types, *batch, &*equal, false)", "observe(types, *batch, nullptr, false)"),
            ("observe(types, *batch, &*foreign, true)", "observe(types, *batch, &*equal, true)"),
            ("observe(types, *batch, &*foreign, true)", "observe(types, *batch, &*foreign, false)"),
            ("return shared && independent && mixed;", "return shared && independent;"),
            ("inline bool exercise() {", "inline bool exercise() { return true;"),
            ("return egp::native_world_test::terrain_sibling_cases::exercise();", "return true;"),
        ))

    def test_real_attach_preserves_clock_and_rejects_partial_publication(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool clean("), compact("""
                return clock.valid() && !clock.paused() && clock.duration() == 10 && clock.begun() == 1 &&
                    clock.scheduled() == 1 && clock.completed() == 1 && clock.remainder() == 0;
            """))
            observe = body(source, "inline bool observe(")
            require_order(observe, "auto rows = batch.rows(); if (replacement) { rows[1].state = replacement->state; }",
                          "std::size_t jobs = 0;",
                          "RestoredRuntime::from_checkpoint(types, batch.checkpoint(), 10, 1, 1,",
                          "Phase::Simulate, 1, [&jobs](const TickInput &) { ++jobs;",
                          "runtime->capture() != batch.checkpoint() || !clean(runtime->clock()) || jobs != 0",
                          "world->find(20)", "world->find(70)", "world->generator()",
                          "world->events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }",
                          "world->epoch() <= replacement->original.epoch || world->alive(replacement->original)",
                          "const auto view = RestoredSequence::attach(*runtime, batch.product(), rows);",
                          "if (jobs != 0 || !clean(runtime->clock())) { return false; }",
                          "if (expect_refusal) { return !view && !runtime->running() && !runtime->world() &&"
                          " !runtime->components() && !runtime->capture(); }",
                          "!view || !runtime->running() || runtime->world() != world || runtime->capture() != batch.checkpoint()",
                          "view->sequence(20)", "view->sequence(70)")
            self.assertEqual(observe.count("RestoredSequence::attach("), 1)
            self.assertNotIn("->advance(", observe)
            self.assertTrue(observe.endswith(compact("""
                return first && second && first->actor == slow && second->actor == fast &&
                    first->status == SequenceStatus::Running && second->status == SequenceStatus::Running &&
                    first->last_tick == 1 && second->last_tick == 1 &&
                    first->trace == Trace{ { 1, SequenceEvent::Entered, "start", 0 } } &&
                    second->trace == Trace{ { 1, SequenceEvent::Entered, "start", 0 }, { 1, SequenceEvent::Entered, "zeta", 1 } };
            """)))
            self.assertEqual(observe.count("return"), 7)

        self.check(verify, (
            ("rows[1].state = replacement->state", "rows[0].state = replacement->state"),
            ("++jobs;", ""),
            ("RestoredSequence::attach(*runtime, batch.product(), rows)", "std::optional<RestoredSequence>{}"),
            ("const auto view = RestoredSequence::attach", "runtime->advance(10); const auto view = RestoredSequence::attach"),
            ("clock.scheduled() == 1", "clock.scheduled() == 2"),
            ("jobs != 0 || !clean(runtime->clock())", "jobs != 0"),
            ("!view && !runtime->running() && !runtime->world() && !runtime->components() && !runtime->capture()",
             "!view && !runtime->running()"),
            ("view->sequence(70)", "view->sequence(20)"),
            ('{ 1, SequenceEvent::Entered, "zeta", 1 }', '{ 1, SequenceEvent::Entered, "start", 1 }'),
        ))


if __name__ == "__main__":
    unittest.main()
