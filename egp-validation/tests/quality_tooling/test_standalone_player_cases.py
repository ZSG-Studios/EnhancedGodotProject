"""Source controls for the real Standalone player integration fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
START = FIXTURES / "standalone_player_cases.h"
COOK = FIXTURES / "behavior_player_cases.h"
FAILURES = FIXTURES / "standalone_player_failure_cases.h"


class StandalonePlayerCasesTests(unittest.TestCase):
    def assert_controls(self, path, check, *mutations):
        source = path.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_fixture_cooks_two_distinct_actors_from_one_definition(self):
        def check(source):
            require_order(source, "const Key left{instance, {Placement{10}}, object};",
                          "const Key right{instance, {Placement{20}}, object};")
            cook = body(source, "inline std::optional<CookedScene> cook(")
            require_order(cook, """
                const SceneTreeId tree{"shared"};
                const SceneSequenceId task{"start"};
                SceneRoles roles{
                    {
                        {right, "second", SceneNodeRole::behavior_player, tree},
                        {root, "scene", SceneNodeRole::scene_root, {}},
                        {left, "first", SceneNodeRole::behavior_player, tree},
                    },
                    {{tree, task, {}, {}}},
                    {{task, {}, {}}},
                };
            """, """
                {Placement{10}, prefab, object, Cell{1}},
                {Placement{20}, prefab, object, Cell{1}},
            """, "const std::map<Key, StableId> bindings{{root, 40}, {left, 70}, {right, 20}};",
                "return cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40, bindings));")

        self.assert_controls(COOK, check, ("{ right, \"second\", SceneNodeRole::behavior_player, tree }",
                                          "{ left, \"second\", SceneNodeRole::behavior_player, tree }"),
                             ("{ Placement{ 20 }, prefab, object, Cell{ 1 } }", "{ Placement{ 20 }, entry, object, Cell{ 1 } }"),
                             ("{ right, 20 }", "{ right, 70 }"))

    def test_real_start_owns_product_and_checks_both_workers_and_ticks(self):
        def check(source):
            require_order(body(source, "inline RuntimeConfig settings("), """
                config.workers = workers; config.duration = 10; config.max_ticks_per_batch = 2;
            """)
            self.assertEqual(body(source, "inline bool clock_matches("), compact("""
                const auto result = session.outcome();
                return result && result->scheduled == completed + debt && result->completed == completed &&
                    result->outstanding == debt && result->remainder == remainder;
            """))
            self.assertEqual(body(source, "inline bool bound("), compact("""
                const auto player = session.player(id);
                return player && player->actor == actor && player->last_tick == tick && session.role(id) &&
                    session.world() && session.world()->alive(actor) && session.world()->find(id) == actor;
            """))
            require_order(body(source, "inline bool trace("), """
                Standalone live;
                {
                    const auto product = behavior_player_cases::cook(false);
                    auto config = settings(workers);
            """, """
                    if (!product || !live.start_cooked_with_players(*product, std::move(config)) ||
                        live.cooked_scene() != product->get()) { return false; }
                }
                if (!live.world() || !live.cooked_scene() || !live.role(40) || live.player(40) || live.player(71)) {
                    return false;
                }
                const auto first = live.world()->find(20);
                const auto second = live.world()->find(70);
                const auto both = [&](Count tick, Count debt, Count remainder) {
                    return clock_matches(live, tick, debt, remainder) && bound(live, 20, first, tick) &&
                        bound(live, 70, second, tick) && live.world()->size() == 3 + tick;
                };
                if (first == second || !both(0, 0, 0) || !live.advance(5) || !both(0, 0, 5) ||
                    !live.advance(30) || !both(2, 1, 5) || !live.advance(0) || !both(3, 0, 5)) { return false; }
            """)
            self.assert_combined_wrapper(source)

        self.assert_controls(START, check, ("config.workers = workers;", "config.workers = 1;"),
                             ("!live.start_cooked_with_players(*product", "!live.start_cooked(*product"),
                             ("live.cooked_scene() != product->get()", "false"),
                             ("\n\t}\n\tif (!live.world()", "\n\tif (!live.world()"),
                             ("player->last_tick == tick", "true"),
                             ("bound(live, 70, second, tick)", "bound(live, 20, first, tick)"),
                             ("!both(0, 0, 0)", "false"), ("!live.advance(30)", "false"),
                             ("!both(2, 1, 5)", "!both(3, 0, 5)"),
                             ("!live.advance(0) || !both(3, 0, 5)", "false"),
                             ("cases::trace(2, parallel)", "cases::trace(1, parallel)"),
                             ("serial == parallel", "true"))

    def assert_combined_wrapper(self, source):
        include = '#include"standalone_player_failure_cases.h"'
        self.assertEqual(source.count(include), 1)
        require_order(source, 'inline bool run_standalone_player_failure_cases();',
                      '#include "standalone_player_failure_cases.h"', 'inline bool run_standalone_player_cases()')
        self.assertEqual(body(source, "inline bool run_standalone_player_cases()"), compact("""
            namespace cases = egp::native_world_test::standalone_player_cases;
            egp::Snapshot serial, parallel;
            const bool one = cases::trace(1, serial);
            const bool two = cases::trace(2, parallel);
            const bool modes = cases::startup_modes();
            const bool failures = ::run_standalone_player_failure_cases();
            return one && two && modes && failures && serial == parallel;
        """))

    def test_combined_wrapper_requires_independent_worker_and_failure_results(self):
        self.assert_controls(
            START, self.assert_combined_wrapper,
            ('#include "standalone_player_failure_cases.h"', ""),
            ("const bool one = cases::trace(1, serial);", "const bool one = true;"),
            ("const bool failures = ::run_standalone_player_failure_cases();", "const bool failures = true;"),
            ("return one && two && modes && failures && serial == parallel;",
             "return one && two && modes && serial == parallel;"),
            ("return one && two && modes && failures && serial == parallel;", "return failures;"),
            ("const bool failures = ::run_standalone_player_failure_cases();",
             "if (!one || !two || !modes) return false; const bool failures = ::run_standalone_player_failure_cases();"),
        )

    def test_nested_failures_and_direct_player_wrapper_keep_separate_cases(self):
        def check_failures(source):
            self.assertEqual(body(source, "inline bool run_standalone_player_failure_cases()"), compact("""
                namespace cases = egp::native_world_test::standalone_player_failure_cases;
                const bool partial = cases::unsupported_second_player();
                const bool graph = cases::graph_failure_after_tick();
                return partial && graph;
            """))
            require_order(body(source, "inline bool unsupported_second_player()"),
                          "!BehaviorPlayer::bind(world, clock, *product, world.find(20), first)",
                          "BehaviorPlayer::bind(world, clock, *product, world.find(70), second)",
                          "return !session.start_cooked_with_players(*product, support::settings(1))",
                          "!session.advance(10) && support::closed(session);")
            require_order(body(source, "inline bool graph_failure_after_tick()"),
                          "if (!session.advance(10) || !support::clock_matches(session, 1, 0, 0)",
                          "!support::bound(session, 20, first, 1) || !support::bound(session, 70, second, 1)",
                          "return !session.advance(10) && support::closed(session)")

        self.assert_controls(FAILURES, check_failures,
                             ("return partial && graph;", "return partial;"),
                             ("return partial && graph;", "return graph;"))

        def check_direct(source):
            self.assertEqual(body(source, "inline bool run_behavior_player_cases()"), compact("""
                const bool actors = egp::native_world_test::behavior_player_cases::independent_empty_sequences();
                const bool recovery = ::run_behavior_recovery_cases();
                return actors && recovery;
            """))

        self.assert_controls(COOK, check_direct,
                             ("return actors && recovery;", "return actors;"),
                             ("::run_behavior_recovery_cases();", "::run_standalone_player_failure_cases();"))


    def test_retirement_and_slot_reuse_preserve_survivor(self):
        def check(source):
            require_order(body(source, "inline bool trace("), """
                { {Phase::Simulate, 1, [](const Snapshot &rows) {
                    if (rows.size() == 6) {
                        return Commands{Destroy{20}, Spawn{{{71, 40, {0, 1, 0}}}}};
                    }
                    return Commands{};
                }}, {}, {}, {} },
                { {Phase::Simulate, 2, [](const Snapshot &rows) {
                    return Commands{Spawn{{{100 + rows.size(), 40, {}}}}};
                }}, {}, {}, {} },
            """, """
                if (!live.advance(5) || !clock_matches(live, 4, 0, 0) || !bound(live, 70, second, 4)) {
                    return false;
                }
                const auto replacement = live.world()->find(71);
                const auto retired = [&] {
                    return live.world() && live.world()->alive(replacement) && !live.world()->alive(first) &&
                        !live.player(20) && !live.role(20) && !live.player(71) && !live.role(71);
                };
                if (replacement.epoch != first.epoch || replacement.slot != first.slot || replacement.generation == first.generation ||
                    !retired() || !live.advance(10) || !clock_matches(live, 5, 0, 0) ||
                    !bound(live, 70, second, 5) || !retired() || live.world()->size() != 8) { return false; }
                final_rows = live.world()->snapshot();
                live.stop();
                return closed(live) && !live.advance(10) && closed(live);
            """)

        self.assert_controls(START, check, ("Destroy{ 20 }", "Destroy{ 70 }"),
                             ("100 + rows.size()", "100"),
                             ("!live.world()->alive(first)", "true"),
                             ("!live.player(20) && !live.role(20)", "true"),
                             ("!live.player(71) && !live.role(71)", "true"),
                             ("replacement.slot != first.slot", "false"),
                             ("replacement.generation == first.generation", "false"),
                             ("!bound(live, 70, second, 5)", "false"),
                             ("final_rows = live.world()->snapshot();", ""),
                             ("return closed(live) && !live.advance(10) && closed(live);", "return closed(live);"))

    def test_closed_views_decorative_start_and_terminal_failure(self):
        def check(source):
            self.assertEqual(body(source, "inline bool closed("), compact("""
                return !session.running() && !session.world() && !session.outcome() && !session.cooked_scene() &&
                    !session.role(20) && !session.role(70) && !session.player(20) && !session.player(70) && !session.player(71);
            """))
            require_order(body(source, "inline bool startup_modes()"), """
                const auto unsupported = behavior_player_cases::cook(true);
                Standalone metadata;
                Standalone required;
                if (!unsupported || !metadata.start_cooked(*unsupported, settings(1)) ||
                    !metadata.advance(10) || !clock_matches(metadata, 1, 0, 0) ||
                    !metadata.role(20) || !metadata.role(70) || metadata.player(20) || metadata.player(70) ||
                    required.start_cooked_with_players(*unsupported, settings(1)) || !closed(required) || required.advance(10)) {
                    return false;
                }
                metadata.stop();
                const auto supported = behavior_player_cases::cook(false);
                Standalone decorative;
                if (!closed(metadata) || !supported || !decorative.start_cooked(*supported, settings(1)) ||
                    !decorative.role(20) || !decorative.role(70) || decorative.player(20) || decorative.player(70) ||
                    !decorative.advance(10) || decorative.player(20) || decorative.player(70)) { return false; }
                decorative.stop();
            """, "Commands{Destroy{999}}", """
                return closed(decorative) && failed.start_cooked_with_players(*supported, std::move(config)) &&
                    failed.player(20) && failed.player(70) && !failed.advance(10) && closed(failed) && !failed.advance(0);
            """)

        self.assert_controls(START, check, ("!session.player(20) && !session.player(70)", "true"),
                             ("metadata.start_cooked(*unsupported", "metadata.start_cooked_with_players(*unsupported"),
                             ("required.start_cooked_with_players(*unsupported, settings(1))", "false"),
                             ("decorative.stop();", ""),
                             ("!failed.advance(10) && closed(failed) && !failed.advance(0)", "true"))


if __name__ == "__main__":
    unittest.main()
