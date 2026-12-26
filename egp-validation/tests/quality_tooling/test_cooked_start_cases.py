"""Portable source checks for the cooked Standalone consumer fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/cooked_start_cases.h"


class CookedStartCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations):
        original = compact(self.source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                changed = compact(self.source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_start_selection_and_live_roles_have_exact_ids_and_links(self):
        def check(source):
            require_order(source, "inline constexpr StableId root_id = 71;",
                          "inline constexpr StableId actor_id = 19;")
            require_order(body(source, "inline std::optional<documents::CookedScene> cook_v2_fixture()"),
                          "const auto record = roles::author();",
                          "if (!record || record->version != 2) { return {}; }",
                          "const auto history = roles::reopen(*record);",
                          "!roles::membership(history->current())", "!roles::roles_match(history->current().scene(), {})",
                          """
                          const documents::CookSelection selection(*history, history->revision(), roles::entry,
                              roles::instance, roles::game, root_id, {{roles::player, actor_id}, {roles::game, root_id}});
                          return documents::cook_entry(*history, selection);
                          """)
            require_order(body(source, "inline std::optional<LiveMembers> initial_members("),
                          "outcome->state_hash != world->state_hash()",
                          "world->snapshot() != expected || !world->alive(root) || !world->alive(actor) ||",
                          "world->parent(actor) != root || world->world_position(actor) != Vec3{2, 4, 0}")
            require_order(body(source, "inline bool roles_visible("), """
                const auto *entry = session.cooked_scene();
                const auto *root = session.role(root_id);
                const auto *actor = session.role(actor_id);
                if (!entry || !root || !actor || session.role(unrelated_id) ||
                    entry->entry.doc != roles::entry.doc || entry->entry.revision != roles::entry.revision ||
                    entry->instance != roles::instance || entry->root != root_id || entry->nodes.size() != 2 ||
                    entry->nodes[0].id != actor_id || entry->nodes[1].id != root_id ||
                    entry->trees.size() != 1 || entry->sequences.size() != 1) { return false; }
            """, """
                return root->id == root_id && root->binding.identity == "scene_17" &&
                    roles::images::same_ordered_key(root->binding.key, roles::game) &&
                    root->binding.role == documents::SceneNodeRole::scene_root && !root->binding.behavior_tree &&
                    actor->id == actor_id && actor->binding.identity == "actor_53" &&
                    roles::images::same_ordered_key(actor->binding.key, roles::player) &&
                    actor->binding.role == documents::SceneNodeRole::behavior_player &&
                    actor->binding.behavior_tree == tree.identity && tree.identity.value == "behavior_28" &&
                    tree.root_task == sequence.identity && sequence.identity.value == "task_89" &&
                    entry->scene == expected;
            """)

        self.assert_controls(check, ("record->version != 2", "false"),
                             ("{ roles::player, actor_id }", "{ roles::player, root_id }"),
                             ("outcome->state_hash != world->state_hash()", "false"),
                             ("world->parent(actor) != root", "false"),
                             ("session.role(unrelated_id)", "false"),
                             ("actor->binding.behavior_tree == tree.identity", "true"),
                             ("tree.root_task == sequence.identity", "true"),
                             ("entry->scene == expected", "true"))

    def test_moved_source_refusal_owned_sessions_and_duplicate_start(self):
        def check(source):
            self.assertEqual(body(source, "inline bool distinct_sessions("), compact("""
                const World *a = first.world();
                const World *b = second.world();
                return a && b && a->epoch() != b->epoch() &&
                    !a->alive(second_members.root) && !a->alive(second_members.actor) &&
                    !b->alive(first_members.root) && !b->alive(first_members.actor);
            """))
            require_order(body(source, "inline bool check_independent_sessions()"), """
                Standalone serial;
                Standalone parallel;
                {
                    auto cooked = cook_v2_fixture();
                    if (!cooked || !cooked->get() || !closed(serial) || !closed(parallel)) { return false; }
                    const auto destination = std::move(*cooked);
                    Standalone refused;
                    if (!cooked || cooked->get() || !destination.get() || !closed(refused) ||
                        refused.start_cooked(*cooked, config_for(1)) || !closed(refused) || refused.advance(10)) {
                        return false;
                    }
                    if (!serial.start_cooked(destination, config_for(1)) ||
                        !parallel.start_cooked(destination, config_for(2))) { return false; }
                    const auto before = initial_members(serial);
                    if (!before || serial.start_cooked(destination, config_for(2))) { return false; }
                    const auto after = initial_members(serial);
                    if (!after || after->root != before->root || after->actor != before->actor) { return false; }
                }
                const auto first = initial_members(serial);
                const auto second = initial_members(parallel);
                if (!first || !second || !roles_visible(serial) || !roles_visible(parallel) ||
                    !distinct_sessions(serial, *first, parallel, *second) ||
                    !serial.advance(35) || !parallel.advance(35)) { return false; }
            """, "a->state_hash != b->state_hash || !roles_visible(serial) || !roles_visible(parallel)",
                """
                serial.stop();
                return closed(serial) && !serial.advance(0) && roles_visible(parallel) &&
                    parallel.world() && parallel.world()->find(actor_id) == second->actor;
                """)

        self.assert_controls(check, ("std::move(*cooked)", "*cooked"),
                             ("!cooked || cooked->get() || !destination.get()", "!destination.get()"),
                             ("refused.start_cooked(*cooked, config_for(1))", "false"),
                             ("!parallel.start_cooked(destination, config_for(2))", "false"),
                             ("|| serial.start_cooked(destination, config_for(2))", ""),
                             ("after->actor != before->actor", "false"),
                             ("\n\t}\n\tconst auto first = initial_members(serial);",
                              "\n\tconst auto first = initial_members(serial);\n\t}"),
                             ("!a->alive(second_members.actor)", "true"),
                             ("a->state_hash != b->state_hash", "false"),
                             ("serial.stop();", ""))

    def test_live_actor_removal_preserves_other_role_and_launch_data(self):
        def check(source):
            self.assertEqual(body(source, "inline bool check_destroyed_role()"), compact("""
                Standalone session;
                {
                    const auto cooked = cook_v2_fixture();
                    auto config = config_for(1);
                    config.systems = {
                        {{Phase::Prepare, 1, [](const Snapshot &) { return Commands{Destroy{actor_id}}; }}, {}, {}, {}},
                    };
                    if (!cooked || !session.start_cooked(*cooked, std::move(config))) { return false; }
                }
                const auto members = initial_members(session);
                if (!members || !roles_visible(session) || !session.advance(10)) { return false; }
                const auto *world = session.world();
                const auto outcome = session.outcome();
                const auto *root = session.role(root_id);
                const auto *launch = session.cooked_scene();
                const Snapshot live_expected{{root_id, 0, {2, 0, 0}}};
                const Snapshot launch_expected{{actor_id, root_id, roles::edited}, {root_id, 0, {2, 0, 0}}};
                if (!session.running() || !world || !outcome || outcome->scheduled != 1 || outcome->completed != 1 ||
                    outcome->outstanding != 0 || outcome->remainder != 0 || world->snapshot() != live_expected ||
                    world->find(actor_id) != Handle{} || world->alive(members->actor) || session.role(actor_id) ||
                    world->find(root_id) != members->root || !root || root->id != root_id ||
                    root->binding.identity != "scene_17" || root->binding.role != documents::SceneNodeRole::scene_root ||
                    !launch || launch->root != root_id || launch->scene != launch_expected ||
                    launch->nodes.size() != 2 || launch->nodes[0].id != actor_id ||
                    launch->nodes[0].binding.identity != "actor_53" || launch->nodes[1].id != root_id) { return false; }
                session.stop();
                return closed(session);
            """))

        self.assert_controls(check, ("Destroy{ actor_id }", "Destroy{ unrelated_id }"),
                             ("!members || !roles_visible(session) || !session.advance(10)", "!members"),
                             ("outcome->completed != 1", "false"),
                             ("world->alive(members->actor) || session.role(actor_id)", "false"),
                             ("world->find(root_id) != members->root", "false"),
                             ("launch->scene != launch_expected", "false"),
                             ("launch->nodes[0].binding.identity != \"actor_53\"", "false"))

    def test_refusal_terminal_cleanup_and_runner_propagation(self):
        def check(source):
            self.assertEqual(body(source, "inline bool closed("), compact("""
                return !session.running() && !session.world() && !session.outcome() &&
                    !session.cooked_scene() && !session.role(root_id) && !session.role(actor_id);
            """))
            require_order(body(source, "inline RuntimeConfig prefilled_config()"),
                          "config.scene = {{unrelated_id, 0, {}}};", "return config;")
            require_order(body(source, "inline RuntimeConfig late_failure_config()"), "config.duration = 0;", "return config;")
            require_order(body(source, "inline RuntimeConfig terminal_config()"), "Commands{Destroy{unrelated_id}}")
            require_order(body(source, "inline bool check_failure_visibility()"), """
                Standalone terminal;
                {
                    const auto cooked = cook_v2_fixture();
                    if (!cooked) { return false; }
                    Standalone mixed;
                    Standalone late;
                    if (mixed.start_cooked(*cooked, prefilled_config()) || !closed(mixed) || mixed.advance(10) ||
                        late.start_cooked(*cooked, late_failure_config()) || !closed(late) || late.advance(10) ||
                        !terminal.start_cooked(*cooked, terminal_config())) { return false; }
                }
                return initial_members(terminal).has_value() && roles_visible(terminal) &&
                    !terminal.advance(10) && closed(terminal) && !terminal.advance(0);
            """)
            runner = body(source, "inline bool run_cooked_start_cases()")
            for case in ("check_independent_sessions", "check_destroyed_role", "check_failure_visibility"):
                self.assertIn(f"if(!{case}()){{", runner)
            self.assertEqual(runner.count("returnfalse;"), 3)
            self.assertTrue(runner.endswith("returntrue;"))

        self.assert_controls(check, ("!session.cooked_scene() && !session.role(root_id) && !session.role(actor_id)", "true"),
                             ("config.duration = 0;", "config.duration = 10;"),
                             ("mixed.start_cooked(*cooked, prefilled_config())", "false"),
                             ("late.start_cooked(*cooked, late_failure_config())", "false"),
                             ("!terminal.advance(10) && closed(terminal) && !terminal.advance(0)", "true"),
                             ("if (!check_destroyed_role())", "if (false)"),
                             ("if (!check_failure_visibility())", "if (false)"))


if __name__ == "__main__":
    unittest.main()
