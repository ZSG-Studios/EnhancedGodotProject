"""Source checks for typed membership and atomic deletion fixture coverage."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order
from test_native_record_driver import tokens
from test_native_record_graph import lua_code


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "egp-validation/tests/native_world"
MEMBERSHIP = FIXTURES / "scene_role_membership_cases.h"
DELETION = FIXTURES / "scene_role_deletion_cases.h"
GRAPH = ROOT / "egp-tools/xmake/native_world_scene_roles.lua"


class SceneRoleMembershipCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MEMBERSHIP.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations, source=None):
        if source is None:
            source = self.source
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_spaced_identity_is_not_normalized(self):
        def check(source):
            actual = tokens(source)
            self.assertEqual(actual.count('" right "'), 4)
            self.assertNotIn('"right"', actual)

        check(self.source)
        with self.assertRaises(AssertionError):
            check(self.source.replace('draft.id(nodes[0].key) == 83 && nodes[0].identity == " right "',
                                      'draft.id(nodes[0].key) == 83 && nodes[0].identity == "right"', 1))

    def test_authored_repeated_placements_and_exact_membership(self):
        def check(source):
            require_order(source, """
                const Key root{instance, {}, object};
                inline const Key left{instance, {Placement{3}}, object};
                inline const Key right{instance, {Placement{9}}, object};
            """)
            self.assertEqual(body(source, "inline Scene authored()"), compact("""
                return {entry, instance, {
                    {entry, {{object, {}, {2, 0, 0}, "same"}}, {
                        {Placement{9}, prefab, object, Cell{2}},
                        {Placement{3}, prefab, object, Cell{3}},
                    }},
                    {prefab, {{object, {}, {0, 3, 0}, "same"}}, {}},
                }, SceneRoles{
                    {
                        {right, " right ", SceneNodeRole::behavior_player, SceneTreeId{"tree"}},
                        {root, "origin", SceneNodeRole::scene_root, {}},
                        {left, "left", SceneNodeRole::behavior_player, SceneTreeId{"tree"}},
                    },
                    {{SceneTreeId{"tree"}, SceneSequenceId{"start"}, {"leaf"}, {"z", "a"}}},
                    {
                        {SceneSequenceId{"leaf"}, {}, {}},
                        {SceneSequenceId{"start"}, {"leaf"}, {}},
                    },
                }};
            """))
            require_order(body(source, "inline bool exact("), """
                const Snapshot expected{ {19, 71, {0, 3, 0}}, {71, 0, {2, 0, 0}}, {83, 71, {0, 3, 0}} };
                return draft.activation_snapshot() == expected && draft.high_water() == 100 &&
                    draft.id(right) == 83 && draft.id(root) == 71 && draft.id(left) == 19 &&
                    a && b && a->placed_root == 71 && b->placed_root == 71 && a->order == 1 && b->order == 0 &&
                    draft.id(nodes[0].key) == 83 && nodes[0].identity == " right " &&
                    draft.id(nodes[1].key) == 71 && nodes[1].identity == "origin" &&
                    draft.id(nodes[2].key) == 19 && nodes[2].identity == "left" &&
                    nodes[0].role == SceneNodeRole::behavior_player && nodes[2].role == nodes[0].role &&
                    nodes[1].role == SceneNodeRole::scene_root && !nodes[1].behavior_tree &&
                    nodes[0].behavior_tree == tree.identity && nodes[2].behavior_tree == tree.identity &&
                    tree.identity.value == "tree" && tree.root_task.value == "start" &&
                    tree.child_ids == std::vector<std::string>{"leaf"} && tree.override_names == std::vector<std::string>{"z", "a"} &&
                    tasks[0].identity.value == "leaf" && tasks[0].child_ids.empty() &&
                    tasks[1].identity == tree.root_task && tasks[1].child_ids == tree.child_ids;
            """)

        self.assert_controls(check, ("{ Placement{ 3 }, prefab, object, Cell{ 3 } }", "{ Placement{ 9 }, prefab, object, Cell{ 3 } }"),
                             ("a->order == 1 && b->order == 0", "true"),
                             ("draft.id(right) == 83", "true"),
                             ("draft.id(nodes[0].key) == 83", "true"),
                             ("nodes[2].behavior_tree == tree.identity", "true"),
                             ('tree.override_names == std::vector<std::string>{ "z", "a" }',
                              'tree.override_names == std::vector<std::string>{ "a", "z" }'))

    def test_key_replacement_and_cross_root_retarget_are_independent(self):
        def check(source):
            require_order(body(source, "inline bool replacement_key("), """
                const Key replacement{instance, {Placement{8}}, object};
                auto scene = authored();
                scene.definitions[0].placements[0].id = Placement{8};
                const std::map<Key, StableId> ids{ {root, 71}, {left, 19}, {replacement, 83} };
                if (Draft::rehydrate(scene, ids, {}, 100)) return false;
                scene.roles->nodes[0].key = replacement;
                const auto corrected = Draft::rehydrate(scene, ids, {}, 100);
                return corrected && !corrected->id(right) && corrected->id(replacement) == 83 &&
                    corrected->id(left) == 19 && corrected->activation_snapshot() == original.activation_snapshot() &&
                    corrected->scene().roles && corrected->scene().roles->nodes.size() == 3 &&
                    corrected->scene().roles->nodes[0].identity == " right " &&
                    corrected->id(corrected->scene().roles->nodes[0].key) == 83;
            """)
            self.assertEqual(body(source, "inline bool retarget_player()"), compact("""
                auto scene = authored();
                const Object other{8};
                scene.definitions[0].nodes.push_back({other, {}, {}, "same"});
                scene.definitions[0].placements.push_back({Placement{5}, prefab, other, Cell{4}});
                const Key outside{instance, {Placement{5}}, object};
                const Key other_root{instance, {}, other};
                const Draft valid(scene);
                const auto id = valid.id(outside);
                const auto member = id ? valid.member(*id) : std::nullopt;
                if (!member || valid.id(other_root) != member->placed_root || valid.id(root) == member->placed_root) {
                    return false;
                }
                scene.roles->nodes[0].key = outside;
                return !Draft(std::move(scene)).save();
            """))
            require_order(body(source, "inline bool run()"), """
                if (!draft || !exact(*draft) || !replacement_key(*draft) || !retarget_player() ||
                    !draft->rename(prefab, object, "renamed") || !exact(*draft)) { return false; }
            """, 'if (draft->rename(prefab, object, "stale") || draft->revision() != revision ||',
                "const auto saved = draft->save();", "if (!saved || !exact(Draft(*saved))) { return false; }")

        self.assert_controls(check, ("!replacement_key(*draft)", "false"),
                             ("!retarget_player()", "false"),
                             ("!corrected->id(right)", "true"),
                             ("corrected->activation_snapshot() == original.activation_snapshot()", "true"),
                             ("scene.roles->nodes[0].key = replacement;", ""),
                             ("valid.id(other_root) != member->placed_root", "false"),
                             ("scene.roles->nodes[0].key = outside;", 'scene.roles->nodes[0].identity = "outside";'),
                             ("return !Draft(std::move(scene)).save();", "return true;"))

    def test_invalid_roles_reject_without_changing_live_world(self):
        def check(source):
            run = body(source, "inline bool run()")
            require_order(run, """
                World world;
                if (!draft->publish(world)) return false;
                const auto before = world.snapshot();
                const auto events = world.events();
                const auto epoch = world.epoch();
                const auto handle = world.find(19);
            """)
            require_order(body(run, "const auto refused ="), """
                auto spatial = scene;
                spatial.roles.reset();
                const Draft invalid(scene, 10);
                if (!Draft::rehydrate(std::move(spatial), ids, {}, 100) || Draft::rehydrate(std::move(scene), ids, {}, 100) ||
                    invalid.save() || invalid.activation_snapshot() || invalid.id(root) || invalid.member(10) ||
                    invalid.publish(world) || world.epoch() != epoch || world.find(19) != handle ||
                    world.snapshot() != before || world.events() != events) {
            """, "return false;", "return true;")
            self.assertEqual(body(run, "const auto reject ="), compact("""
                auto copy = source;
                change(*copy.roles);
                return refused(reason, std::move(copy));
            """))
            labels = re.findall(r'reject\("([^"]+)"', run)
            self.assertEqual(len(labels), 28)
            self.assertEqual(len(set(labels)), len(labels))
            require_order(run, 'reject("duplicate identity", [](auto &r) { r.nodes[0].identity = "left"; })',
                          'reject("dangling player", [](auto &r) { r.nodes[0].behavior_tree = SceneTreeId{"absent"}; })',
                          'reject("sequence as tree", [](auto &r) { r.nodes[0].behavior_tree = SceneTreeId{"leaf"}; })',
                          'reject("tree as task", [](auto &r) { r.trees[0].root_task.value = "tree"; })',
                          'reject("unreachable task", [](auto &r) { r.sequences.push_back({{"unused"}, {}, {}}); })',
                          'reject("task cycle", [](auto &r) { r.sequences[0].child_ids = {"start"}; })',
                          'reject("cross-kind identity", [](auto &r) { r.nodes[0].identity = "leaf"; });')

        self.assert_controls(check, ("spatial.roles.reset();", ""),
                             ("invalid.publish(world)", "false"),
                             ("world.epoch() != epoch", "false"),
                             ("world.find(19) != handle", "false"),
                             ("world.snapshot() != before", "false"),
                             ("world.events() != events", "false"),
                             ("change(*copy.roles);", ""),
                             ('reject("sequence as tree", [](auto &r) { r.nodes[0].behavior_tree = SceneTreeId{ "leaf" }; })', "true"),
                             ('r.sequences[0].child_ids = { "start" };', 'r.sequences[1].child_ids = { "start" };'))

    def test_split_header_and_membership_only_graph_edges(self):
        def membership_edges(source):
            self.assertEqual(re.findall(r'#include"([^"]+)"', source), ["core/egp_world/documents.h"])
            self.assertNotIn("run_scene_role_deletion_cases", source)

        def deletion_edges(source):
            self.assertCountEqual(re.findall(r'#include"([^"]+)"', source),
                                  [MEMBERSHIP.name, "core/egp_world/scene_operations.h"])
            self.assertNotIn("run_scene_role_membership_cases", source)

        def graph_edges(source):
            self.assertIn('path.join(fixtures,"scene_role_membership_cases.h")', source)
            self.assertNotRegex(source, r'scene_operations|document_history|scene_role_deletion_cases')

        self.assert_controls(membership_edges,
                             ('#include "core/egp_world/documents.h"',
                              '#include "core/egp_world/documents.h"\n#include "core/egp_world/scene_operations.h"'))
        self.assert_controls(deletion_edges,
                             (f'#include "{MEMBERSHIP.name}"', ""),
                             ('#include "core/egp_world/scene_operations.h"', ""),
                             source=DELETION.read_text(encoding="utf-8"))
        anchor = 'path.join(fixtures, "scene_role_membership_cases.h")'
        self.assert_controls(graph_edges, (anchor, 'path.join(fixtures, "scene_role_cases.h")'),
                             (anchor, anchor + ', path.join(world, "scene_operations.cpp")'),
                             (anchor, anchor + ', path.join(world, "document_history.h")'),
                             (anchor, anchor + ', path.join(fixtures, "scene_role_deletion_cases.h")'),
                             source=lua_code(GRAPH.read_text(encoding="utf-8-sig")))

    def test_atomic_deletion_refusal_and_committed_control(self):
        def check(source):
            require_order(body(source, "inline bool run_scene_role_deletion_cases()"), """
                using namespace egp::native_world_test::scene_role_membership_cases;
                const std::map<Key, StableId> ids{{root, 71}, {left, 19}, {right, 83}};
                auto scene = authored();
                auto bound = Draft::rehydrate(scene, ids, {}, 100);
                if (!bound || !exact(*bound)) return false;
                History history(std::move(*bound));
                const Draft *cursor = &history.current();
                if (stage_scene(history, 1, 83, DeleteSubtree{}) || history.revision() != 1 ||
                    history.undo_count() || history.redo_count() || &history.current() != cursor ||
                    history.current().revision() != 1 || !exact(history.current())) { return false; }
                scene.roles->nodes.erase(scene.roles->nodes.begin());
                auto unbound = Draft::rehydrate(std::move(scene), ids, {}, 100);
                if (!unbound) return false;
                History control(std::move(*unbound));
                const auto deletion = stage_scene(control, 1, 83, DeleteSubtree{});
                const Snapshot survivors{{19, 71, {0, 3, 0}}, {71, 0, {2, 0, 0}}};
                return deletion && deletion->records == survivors && control.commit_scene(1, *deletion) &&
                    control.revision() == 2 && control.undo_count() == 1 && !control.current().id(right) &&
                    control.current().id(left) == 19 && control.current().high_water() == 100 &&
                    control.current().activation_snapshot() == survivors;
            """)

        self.assert_controls(check, ("stage_scene(history, 1, 83, DeleteSubtree{})", "false"),
                             ("history.revision() != 1", "false"),
                             ("history.undo_count()", "false"),
                             ("history.redo_count()", "false"),
                             ("&history.current() != cursor", "false"),
                             ("history.current().revision() != 1", "false"),
                             ("!exact(history.current())", "false"),
                             ("scene.roles->nodes.erase(scene.roles->nodes.begin());", "scene.roles.reset();"),
                             ("scene.roles->nodes.erase(scene.roles->nodes.begin());",
                              "scene.roles->nodes.pop_back();"),
                             ("{ 19, 71, { 0, 3, 0 } }", "{ 83, 71, { 0, 3, 0 } }"),
                             ("deletion->records == survivors", "true"),
                             ("control.commit_scene(1, *deletion)", "true"),
                             ("control.revision() == 2", "true"),
                             ("control.undo_count() == 1", "true"),
                             ("control.current().id(left) == 19", "true"),
                             ("!control.current().id(right)", "true"),
                             ("control.current().activation_snapshot() == survivors", "true"),
                             source=DELETION.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
