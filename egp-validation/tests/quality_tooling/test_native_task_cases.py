"""Portable contracts for the manually dispatched native behavior-player fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/behavior_player_cases.h"


def guard(condition, message):
    return f'if (!check({condition}, "{message}")) {{ return false; }}'


class NativeTaskCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.scenario = body(cls.fixture, "bool independent_empty_sequences()")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for original, replacement in mutations:
            original, replacement = compact(original), compact(replacement)
            with self.subTest(replacement=replacement):
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_distinct_actors_and_valid_unsupported_graph(self):
        def verify(scenario):
            require_order(
                scenario,
                "auto product = cook(false);",
                guard("product && product->get() && world.spawn_batch(product->get()->scene)",
                      "cook and activate the two placements"),
                "const auto a = world.find(70); const auto b = world.find(20);",
                "const auto unsupported = cook(true);",
                guard(
                    "unsupported && unsupported->get() && unsupported->get()->scene == world.snapshot() && "
                    "!BehaviorPlayer::bind(world, clock, *unsupported, a, left) && "
                    "!BehaviorPlayer::bind(world, clock, *product, a, right) && "
                    "!BehaviorPlayer::bind(world, clock, *product, world.find(40), root)",
                    "refuse a valid nonempty graph, a sibling key and the scene root",
                ),
                "auto first = BehaviorPlayer::bind(world, clock, *product, a, left); "
                "auto second = BehaviorPlayer::bind(world, clock, *product, b, right); product.reset();",
                "first && second && a != b && first->actor() == a && second->actor() == b && "
                'first->node().id == 70 && first->node().binding.identity == "first" && '
                'second->node().id == 20 && second->node().binding.identity == "second"',
            )

        require_order(
            body(self.fixture, "std::optional<CookedScene> cook(bool nonempty)"),
            'if (nonempty) { roles.sequences.front().child_ids.push_back("leaf"); '
            'roles.sequences.push_back({ SceneSequenceId{ "leaf" }, {}, {} }); }',
            "const std::map<Key, StableId> bindings{ { root, 40 }, { left, 70 }, { right, 20 } };",
            "return cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40, bindings));",
        )
        self.reject_edits(
            self.scenario, verify,
            ("const auto unsupported = cook(true);", "const auto unsupported = cook(false);"),
            ("unsupported->get()->scene == world.snapshot() &&", ""),
            ("!BehaviorPlayer::bind(world, clock, *unsupported, a, left) &&", ""),
            ("!BehaviorPlayer::bind(world, clock, *product, a, right) &&", ""),
            ("!BehaviorPlayer::bind(world, clock, *product, world.find(40), root)", "true"),
            ("*product, b, right", "*product, a, left"),
            ("product.reset();", ""),
        )

    def test_subtick_unopened_duplicate_and_completed_ticks_refuse(self):
        def verify(scenario):
            require_order(
                scenario, "FixedStep clock(10, 2);",
                guard(
                    "clock.advance(9) && clock.remainder() == 9 && !clock.scheduled() && !clock.begin_tick() && "
                    "first->tick() == Tick::Rejected && second->tick() == Tick::Rejected && "
                    "!first->last_tick() && !second->last_tick() && clock.advance(1) && clock.scheduled() == 1 && "
                    "first->tick() == Tick::Rejected && !first->last_tick()",
                    "neither fractional time nor a scheduled but unopened tick executes a task",
                ),
                guard(
                    "clock.begin_tick() == 1 && first->tick() == Tick::Succeeded && first->last_tick() == 1 && "
                    "!second->last_tick() && first->tick() == Tick::Rejected && first->last_tick() == 1 && "
                    "second->tick() == Tick::Succeeded && second->last_tick() == 1 && second->tick() == Tick::Rejected && "
                    "clock.complete_tick(1) && first->tick() == Tick::Rejected && second->tick() == Tick::Rejected",
                    "each actor consumes the first open tick exactly once",
                ),
                guard(
                    "clock.advance(20) && clock.scheduled() == 3 && clock.begin_tick() == 2 && "
                    "second->tick() == Tick::Succeeded && second->last_tick() == 2 && first->last_tick() == 1 && "
                    "first->tick() == Tick::Succeeded && first->last_tick() == 2 && clock.complete_tick(2)",
                    "the second actor can advance without changing the first",
                ),
            )

        self.reject_edits(
            self.scenario, verify,
            ("!clock.scheduled() && !clock.begin_tick() &&", ""),
            ("clock.scheduled() == 1 && first->tick() == Tick::Rejected", "clock.scheduled() == 1"),
            ("!second->last_tick() && first->tick() == Tick::Rejected", "first->tick() == Tick::Rejected"),
            ("second->last_tick() == 1 && second->tick() == Tick::Rejected", "second->last_tick() == 1"),
            ("clock.complete_tick(1) && first->tick() == Tick::Rejected && second->tick() == Tick::Rejected",
             "clock.complete_tick(1)"),
            ("second->last_tick() == 2 && first->last_tick() == 1", "second->last_tick() == 2"),
        )

    def test_retirement_rejects_recycled_generation_and_fresh_epoch(self):
        def verify(scenario):
            require_order(
                scenario,
                "clock.begin_tick() == 3 && scheduler.run(world,",
                "return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };",
                "const auto replacement = world.find(71);",
                guard(
                    "world.alive(replacement) && replacement.slot == a.slot && replacement.epoch == a.epoch && "
                    "replacement.generation != a.generation && !world.alive(a) && first->retired() && "
                    "first->tick() == Tick::Retired && first->last_tick() == 2 && !second->retired() && "
                    "world.find(20) == b && second->tick() == Tick::Succeeded && second->last_tick() == 3 && "
                    "clock.complete_tick(3) && !clock.outstanding()",
                    "slot reuse cannot revive the old actor or stop the survivor",
                ),
                "const auto rows = world.snapshot();",
            )
            self.assertTrue(scenario.endswith(compact("""
                return check(clock.advance(10) && clock.begin_tick() == 4 && world.restore(rows) &&
                    world.epoch() != b.epoch && world.alive(world.find(20)) && !world.alive(b) &&
                    second->retired() && second->tick() == Tick::Retired && second->last_tick() == 3 &&
                    first->tick() == Tick::Retired && first->last_tick() == 2 && clock.complete_tick(4),
                    "restoring identical rows cannot rebind a player from the old epoch");
            """)))

        self.reject_edits(
            self.scenario, verify,
            ("Destroy{ 70 }", "Destroy{ 20 }"),
            ("replacement.slot == a.slot &&", ""),
            ("replacement.generation != a.generation &&", ""),
            ("world.find(20) == b && second->tick() == Tick::Succeeded &&", ""),
            ("world.epoch() != b.epoch &&", ""),
            ("second->retired() && second->tick() == Tick::Retired &&", ""),
            ("first->last_tick() == 2 && clock.complete_tick(4)", "clock.complete_tick(4)"),
        )

    def test_fixture_cannot_return_success_before_retirement(self):
        def verify(scenario):
            self.assertEqual(scenario.count("return"), 11)
            self.assertEqual(scenario.count(compact("return false;")), 8)
            self.assertIn(compact("return ok;"), scenario)
            self.assertIn(compact("return check(clock.advance(10) && clock.begin_tick() == 4"), scenario)

        self.reject_edits(
            self.scenario, verify,
            ("const auto rows = world.snapshot();", "return true; const auto rows = world.snapshot();"),
            ("} auto first = BehaviorPlayer::bind", "} return true; auto first = BehaviorPlayer::bind"),
            ('"each actor consumes the first open tick exactly once")) { return false; }',
             '"each actor consumes the first open tick exactly once")) { return true; }'),
        )

    def test_owner_requires_duplicate_and_missed_tick_cases_independently(self):
        duplicate_case = (
            "egp::native_world_test::behavior_player_cases::independent_empty_sequences()"
        )
        component = f"const bool actors = {duplicate_case};"
        recovery = "const bool recovery = ::run_behavior_recovery_cases();"
        combined = "return actors && recovery;"
        include = '#include "behavior_recovery_cases.h"'

        def verify(source):
            self.assertEqual(source.count(compact(include)), 1)
            require_order(
                source, "inline bool run_behavior_recovery_cases();", include,
                "inline bool run_behavior_player_cases()",
            )
            self.assertEqual(body(source, "inline bool run_behavior_player_cases()"),
                             compact(component + recovery + combined))

        self.reject_edits(
            self.fixture, verify,
            (include, ""),
            (recovery, ""),
            (recovery, f"const bool recovery = {duplicate_case};"),
            (recovery, "const bool recovery = actors && ::run_behavior_recovery_cases();"),
            (component + recovery, recovery + component),
            (combined, "return actors;"),
            (combined, "return recovery;"),
            (combined, "return actors || recovery;"),
            (combined, "return true;"),
        )
