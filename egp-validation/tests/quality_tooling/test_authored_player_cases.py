"""Portable source controls for the authored player launch fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "authored_player_cases.h"


class AuthoredPlayerCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_issue_retains_values_without_editor_or_transfer_dependencies(self):
        def verify(source):
            self.assertEqual(source.count('#include"'), 1)
            self.assertIn('#include"core/egp_world/scene_player_launch.h"', source)
            self.assertNotRegex(source, r"PlayerTravel|PersistentTransfer|AuthoringPublisher|LevelTransition")
            self.assertEqual(body(source, "struct LaunchInputs"), compact("""
                SceneExportEntry entry;
                CookedScene recook;
                SceneRoles expected;
                Key root;
                Key actor;
                Key sibling;
                Key local;
            """))
            issue = body(source, "inline std::optional<LaunchInputs> issue()")
            self.assertNotIn("launch_scene_player(", issue)
            require_order(
                issue,
                """const Pin entry_pin{ Doc{ 101 }, 1 };
                const Pin prefab{ Doc{ 103 }, 1 };
                const Instance host{ 7 };
                const Key root{ host, {}, Object{ 1 } };
                const Key local{ host, {}, Object{ 2 } };
                const Key actor{ host, { Placement{ 10 } }, Object{ 3 } };
                const Key sibling{ host, { Placement{ 20 } }, Object{ 3 } };""",
                """const Target offset{ sibling, Component::transform, Field::local, {} };
                auto draft = Draft::rehydrate(std::move(scene), { { root, 40 }, { local, 90 }, { actor, 70 }, { sibling, 20 } },
                    { { offset, { 0, 0, 5 } } }, 170);
                if (!draft) { return {}; }
                EditorSession editor(std::move(*draft));
                const auto &history = editor.history();""",
                "const auto frame = editor.capture({ { 20, box }, { 40, box }, { 70, box }, { 90, box } });",
                """const CookSelection selection(history, history.revision(), entry_pin, host, root, 40, { { root, 40 }, { actor, 70 } });
                const auto entry = pick_and_export_entry(editor, frame, { { 2, 3, 2 }, { 0, 0, -1 } }, selection);
                const auto recook = cook_entry(history, selection);
                if (!entry || !entry->get() || !recook || !recook->get()) { return {}; }""",
                """const SceneTreeId tree{ "departure" };
                const SceneSequenceId task{ "depart_task" };
                const SceneRoles expected{
                    { { root, "traveller", SceneNodeRole::scene_root, {} },
                      { actor, "traveller_actor", SceneNodeRole::behavior_player, tree } },
                    { { tree, task, {}, {} } },
                    { { task, {}, {} } },
                };
                return LaunchInputs{ *entry, *recook, expected, root, actor, sibling, local };""",
            )

        self.check_mutations(
            verify,
            ('#include "core/egp_world/scene_player_launch.h"',
             '#include "player_travel_cases.h"\n#include "core/egp_world/scene_player_launch.h"'),
            ('#include "core/egp_world/scene_player_launch.h"',
             '#include "core/egp_world/persistent_transfer.h"\n#include "core/egp_world/scene_player_launch.h"'),
            ("SceneExportEntry entry;", "const SceneExportEntry &entry;"),
            ("Key local; };", "Key local; EditorSession *editor; };"),
            ("{ Placement{ 20 } }, Object{ 3 }", "{ Placement{ 10 } }, Object{ 3 }"),
            ("{ { offset, { 0, 0, 5 } } }, 170", "{}, 170"),
            ('const SceneSequenceId task{ "depart_task" };', 'const SceneSequenceId task{ "arrive_task" };'),
            ("const auto recook = cook_entry(history, selection);", "const auto recook = entry->get()->product;"),
            ("return LaunchInputs{ *entry, *recook, expected, root, actor, sibling, local };",
             "Standalone early; launch_scene_player(early, *entry, entry->get()->product, expected, actor, config(1)); "
             "return LaunchInputs{ *entry, *recook, expected, root, actor, sibling, local };"),
        )

    def test_post_teardown_pick_refuses_five_invalid_launches(self):
        def verify(source):
            run = body(source, "inline bool run()")
            self.assertEqual(run.count("launch_scene_player("), 7)
            self.assertNotRegex(run, r"EditorSession|\bHistory\b|encode_authoring|cook_entry\(")
            require_order(
                run,
                """const auto inputs = issue();
                if (!inputs) { return false; }
                const auto &[entry, other, expected, root, actor, sibling, local] = *inputs;
                const auto *data = entry.get();
                if (!data || data->picked != 70) { return false; }""",
                """const auto &rows = data->rows;
                if (rows.size() != 4 || rows[0].id != 20 || rows[1].id != 40 || rows[2].id != 70 || rows[3].id != 90 ||
                    rows[0].label != "Child" || rows[2].label != rows[0].label ||
                    rows[0].key < sibling || sibling < rows[0].key || rows[2].key < actor || actor < rows[2].key ||
                    rows[3].key < local || local < rows[3].key) { return false; }""",
                """const auto &issued = data->product;
                if (!entry.matches(issued, expected) || !other.get() || other.get() == issued.get() ||
                    other.get()->scene != issued.get()->scene || entry.matches(other, expected)) { return false; }""",
                """auto wrong_task = expected;
                wrong_task.trees.front().root_task = SceneSequenceId{ "arrive_task" };
                if (launch_scene_player(serial, entry, issued, wrong_task, actor, config(1)) || !empty(serial) ||
                    launch_scene_player(serial, entry, other, expected, actor, config(1)) || !empty(serial) ||
                    launch_scene_player(serial, entry, issued, expected, sibling, config(1)) || !empty(serial) ||
                    launch_scene_player(serial, entry, issued, expected, local, config(1)) || !empty(serial) ||
                    launch_scene_player(serial, entry, issued, expected, root, config(1)) || !empty(serial)) { return false; }
                const auto first = launch_scene_player(serial, entry, issued, expected, actor, config(1));""",
            )

        self.check_mutations(
            verify,
            ("|| data->picked != 70", ""),
            ("|| rows[2].label != rows[0].label", ""),
            ("|| actor < rows[2].key", ""),
            ("|| local < rows[3].key", ""),
            ("|| other.get() == issued.get()", ""),
            ("|| other.get()->scene != issued.get()->scene", ""),
            ("|| entry.matches(other, expected)", ""),
            ("launch_scene_player(serial, entry, other, expected, actor, config(1)) || !empty(serial) ||", ""),
            ("launch_scene_player(serial, entry, issued, wrong_task, actor, config(1)) || !empty(serial) ||",
             "launch_scene_player(serial, entry, issued, wrong_task, actor, config(1)) ||"),
            ("launch_scene_player(serial, entry, issued, expected, sibling, config(1)) || !empty(serial) ||", ""),
            ("launch_scene_player(serial, entry, issued, expected, local, config(1)) || !empty(serial) ||", ""),
            ("launch_scene_player(serial, entry, issued, expected, root, config(1)) || !empty(serial)", "false"),
        )
    def test_two_sessions_retain_original_issue_after_caller_scope(self):
        def verify(source):
            self.assertEqual(body(source, "inline RuntimeConfig config("), compact("""
                RuntimeConfig result;
                result.workers = workers;
                result.duration = 10;
                result.max_ticks_per_batch = 2;
                return result;
            """))
            require_order(
                body(source, "inline bool run()"),
                """Standalone serial, parallel;
                Handle a{}, b{};
                { const auto inputs = issue();""",
                """const auto first = launch_scene_player(serial, entry, issued, expected, actor, config(1));
                const auto second = launch_scene_player(parallel, entry, issued, expected, actor, config(2));
                if (!first || !second || first->picked != 70 || second->picked != 70 ||
                    first->player.last_tick || second->player.last_tick ||
                    serial.cooked_scene() != issued.get() || parallel.cooked_scene() != issued.get()) { return false; }
                a = first->player.actor;
                b = second->player.actor;
                }
                if (a.epoch == b.epoch || !at(serial, a, b, 0, 0) || !at(parallel, b, a, 0, 0) ||
                    serial.cooked_scene() != parallel.cooked_scene() ||""",
            )

        self.check_mutations(
            verify,
            ("result.workers = workers;", "result.workers = 1;"),
            ("result.max_ticks_per_batch = 2;", "result.max_ticks_per_batch = 1;"),
            ("launch_scene_player(parallel, entry, issued, expected, actor, config(2))",
             "launch_scene_player(parallel, entry, other, expected, actor, config(2))"),
            ("actor, config(2)", "actor, config(1)"),
            ("|| first->player.last_tick", ""),
            ("|| second->player.last_tick", ""),
            ("|| parallel.cooked_scene() != issued.get()", ""),
            ("b = second->player.actor;", "b = first->player.actor;"),
            ("b = second->player.actor; } if", "b = second->player.actor; if"),
            ("a.epoch == b.epoch ||", ""),
            ("|| !at(serial, a, b, 0, 0)", ""),
            ("!at(parallel, b, a, 0, 0) || serial.cooked_scene() != parallel.cooked_scene()", "false"),
        )

    def test_observations_check_clock_actor_epoch_and_foreign_handle(self):
        def verify(source):
            require_order(
                body(source, "inline bool at("),
                """const auto *world = session.world();
                const auto *node = session.role(70);
                const auto player = session.player(70);
                const auto outcome = session.outcome();
                const Key key{ Instance{ 7 }, { Placement{ 10 } }, Object{ 3 } };
                if (!session.running() || !world || !node || !player || !outcome ||
                    node->binding.role != SceneNodeRole::behavior_player || node->binding.identity != "traveller_actor" ||
                    node->binding.key < key || key < node->binding.key ||
                    !node->binding.behavior_tree || node->binding.behavior_tree->value != "departure") { return false; }""",
                """const Snapshot expected{
                    { 20, 40, { 0, 0, 5 } },
                    { 40, 0, { 2, 0, 0 } },
                    { 70, 40, { 0, 3, 0 } },
                    { 90, 0, { -6, 0, 0 } },
                };
                return world->snapshot() == expected && !session.role(20) && !session.role(90) &&
                    world->epoch() == actor.epoch && world->alive(actor) && !world->alive(foreign) &&
                    world->find(70) == actor && world->parent(actor) == world->find(40) &&
                    player->actor == actor && player->last_tick == tick &&
                    !session.player(20) && !session.player(40) && !session.player(90) &&
                    outcome->scheduled == tick && outcome->completed == tick && !outcome->outstanding &&
                    outcome->remainder == remainder && outcome->state_hash == world->state_hash();""",
            )

        self.check_mutations(
            verify,
            ("|| key < node->binding.key", ""),
            ("world->epoch() == actor.epoch &&", ""),
            ("&& !session.role(90)", ""),
            ("&& !world->alive(foreign)", ""),
            ("world->find(70) == actor", "world->find(70).slot == actor.slot"),
            ("&& player->actor == actor", ""),
            ("&& player->last_tick == tick", ""),
            ("!session.player(20) &&", ""),
            ("&& outcome->completed == tick", ""),
            ("&& !outcome->outstanding", ""),
            ("&& outcome->remainder == remainder", ""),
        )

    def test_independent_progress_after_stop_and_wrapper_failure(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool empty("), compact("""
                return !session.running() && !session.world() && !session.cooked_scene() &&
                       !session.outcome() && !session.role(70) && !session.player(70);
            """))
            run = body(source, "inline bool run()")
            self.assertNotIn("returntrue;", run)
            self.assertTrue(run.endswith(compact("""
                !serial.advance(10) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 0, 0) ||
                !parallel.advance(5) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 0, 5) ||
                !parallel.advance(15) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 2, 0)) { return false; }
                serial.stop();
                if (!empty(serial) || !at(parallel, b, a, 2, 0) || !parallel.advance(10) ||
                    !at(parallel, b, a, 3, 0) || !empty(serial)) { return false; }
                parallel.stop();
                return empty(parallel) && empty(serial);
            """)))
            require_order(
                body(source, "inline bool run_authored_player_cases()"),
                "if (!egp::native_world_test::authored_player_cases::run()) {",
                r'std::cerr << "native_world authored player: issued pick or independent session mismatch\n";',
                "return false; } return true;",
            )

        self.check_mutations(
            verify,
            ("|| !at(parallel, b, a, 0, 5)", ""),
            ("!serial.advance(10)", "!serial.advance(20)"),
            ("!parallel.advance(15)", "!parallel.advance(5)"),
            ("|| !at(parallel, b, a, 2, 0))", ")"),
            ("serial.stop();", "parallel.stop();"),
            ("|| !at(parallel, b, a, 3, 0)", ""),
            ("&& !session.cooked_scene()", ""),
            ("&& !session.player(70)", ""),
            ("a = first->player.actor;", "return true; a = first->player.actor;"),
            ("parallel.stop(); return empty(parallel) && empty(serial);", "return empty(serial);"),
            ("if (!egp::native_world_test::authored_player_cases::run())", "if (false)"),
            ("return false; } return true;", "return true; } return true;"),
        )


if __name__ == "__main__":
    unittest.main()
