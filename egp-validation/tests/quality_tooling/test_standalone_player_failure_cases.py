"""Source mutation controls for the native Standalone player failure fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "standalone_player_failure_cases.h"
SUPPORT = NATIVE / "standalone_player_cases.h"


class StandalonePlayerFailureCasesTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(path=path.name, old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_valid_first_player_precedes_independently_unsupported_second(self):
        def check(source):
            require_order(body(source, "inline bool unsupported_second_player()"),
                          'const SceneTreeId ready{ "ready" }, composite{ "composite" };',
                          'const SceneSequenceId leaf{ "leaf" }, branch{ "branch" };', """
                SceneRoles roles{
                    {
                        { second, "second", SceneNodeRole::behavior_player, composite },
                        { root, "root", SceneNodeRole::scene_root, {} },
                        { first, "first", SceneNodeRole::behavior_player, ready },
                    },
                    { { ready, leaf, {}, {} }, { composite, branch, {}, {} } },
                    { { leaf, {}, {} }, { branch, { leaf.value }, {} } },
                };
            """, """
                const std::map<Key, StableId> ids{ { root, 40 }, { first, 20 }, { second, 70 } };
                auto draft = Draft::rehydrate(std::move(scene), ids, {}, 70);
                if (!draft) { return false; }
                const History history(std::move(*draft));
                const auto product = cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40, ids));
                if (!product || !product->get()) { return false; }
                {
                    World world;
                    FixedStep clock(10, 2);
                    if (!world.spawn_batch(product->get()->scene) ||
                        !BehaviorPlayer::bind(world, clock, *product, world.find(20), first) ||
                        BehaviorPlayer::bind(world, clock, *product, world.find(70), second)) {
                        return false;
                    }
                }
                Standalone session;
                return !session.start_cooked_with_players(*product, support::settings(1)) &&
                    support::closed(session) && !session.role(40) && !session.advance(10) && support::closed(session);
            """)

        self.assert_mutations(
            CASES, check,
            ('{ second, "second", SceneNodeRole::behavior_player, composite }',
             '{ second, "second", SceneNodeRole::behavior_player, ready }'),
            ("{ branch, { leaf.value }, {} }", "{ branch, {}, {} }"),
            ("{ first, 20 }, { second, 70 }", "{ first, 70 }, { second, 20 }"),
            ("!world.spawn_batch(product->get()->scene) ||", ""),
            ("!BehaviorPlayer::bind(world, clock, *product, world.find(20), first) ||", ""),
            ("BehaviorPlayer::bind(world, clock, *product, world.find(70), second))", "false)"),
            ("!session.start_cooked_with_players(*product, support::settings(1))",
             "!session.start_cooked(*product, support::settings(1))"),
            ("return !session.start_cooked_with_players", "return session.start_cooked_with_players"),
            ("support::closed(session) && !session.role(40) && !session.advance(10)",
             "!session.role(40) && !session.advance(10)"),
            ("!session.advance(10) && support::closed(session);", "!session.advance(10);"),
        )

    def test_first_tick_commits_and_duplicate_spawn_refuses_with_automatic_release(self):
        def check(source):
            require_order(body(source, "inline bool graph_failure_after_tick()"), """
                const auto product = behavior_player_cases::cook(false);
                auto config = support::settings(1);
                config.systems = {
                    { { Phase::Simulate, 1, [](const Snapshot &) {
                        return Commands{ Spawn{ { { 71, 40, {} } } } };
                    } }, {}, {}, {} },
                };
                Standalone session;
                if (!product || !session.start_cooked_with_players(*product, std::move(config)) ||
                    !session.world() || session.world()->alive(session.world()->find(71))) {
                    return false;
                }
                const auto first = session.world()->find(20);
                const auto second = session.world()->find(70);
                if (!session.advance(10) || !support::clock_matches(session, 1, 0, 0) ||
                    !support::bound(session, 20, first, 1) || !support::bound(session, 70, second, 1) ||
                    !session.world()->alive(session.world()->find(71))) {
                    return false;
                }
                return !session.advance(10) && support::closed(session) && !session.role(40) &&
                    !session.advance(0) && support::closed(session);
            """)

        self.assert_mutations(
            CASES, check,
            ("behavior_player_cases::cook(false)", "behavior_player_cases::cook(true)"),
            ("[](const Snapshot &) { return Commands{ Spawn{ { { 71, 40, {} } } } }; }",
             "[](const Snapshot &rows) { if (rows.size() == 7) { return Commands{}; } "
             "return Commands{ Spawn{ { { 71, 40, {} } } } }; }"),
            ("session.world()->alive(session.world()->find(71))) { return false; } const auto first",
             "false) { return false; } const auto first"),
            ("!support::clock_matches(session, 1, 0, 0) ||", ""),
            ("!support::bound(session, 20, first, 1) ||", ""),
            ("!support::bound(session, 70, second, 1) ||", ""),
            ("!session.world()->alive(session.world()->find(71)))", "false)"),
            ("return !session.advance(10) && support::closed(session)", "return session.advance(10) && support::closed(session)"),
            ("return !session.advance(10) && support::closed(session)",
             "const bool failed = !session.advance(10); session.stop(); return failed && support::closed(session)"),
            ("!session.advance(0) && support::closed(session)", "support::closed(session)"),
            ("!session.advance(0) && support::closed(session)", "!session.advance(0)"),
        )

    def test_support_observes_all_public_release_state_and_exact_first_tick(self):
        def check(source):
            self.assertEqual(body(source, "inline bool closed("), compact("""
                return !session.running() && !session.world() && !session.outcome() && !session.cooked_scene() &&
                    !session.role(20) && !session.role(70) && !session.player(20) && !session.player(70) && !session.player(71);
            """))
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

        self.assert_mutations(
            SUPPORT, check,
            ("!session.running() &&", ""),
            ("!session.world() &&", ""),
            ("!session.outcome() &&", ""),
            ("!session.cooked_scene() &&", ""),
            ("!session.role(20) &&", ""),
            ("!session.role(70) &&", ""),
            ("!session.player(20) &&", ""),
            ("!session.player(70) &&", ""),
            ("&& !session.player(71)", ""),
            ("result->completed == completed &&", ""),
            ("player->actor == actor &&", ""),
            ("player->last_tick == tick &&", ""),
        )

    def test_wrapper_runs_both_failure_paths_before_returning_combined_result(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_standalone_player_failure_cases()"), compact("""
                namespace cases = egp::native_world_test::standalone_player_failure_cases;
                const bool partial = cases::unsupported_second_player();
                const bool graph = cases::graph_failure_after_tick();
                return partial && graph;
            """))

        self.assert_mutations(
            CASES, check,
            ("const bool partial = cases::unsupported_second_player();", "const bool partial = true;"),
            ("const bool graph = cases::graph_failure_after_tick();", "const bool graph = partial && cases::graph_failure_after_tick();"),
            ("return partial && graph;", "return partial || graph;"),
            ("return partial && graph;", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
