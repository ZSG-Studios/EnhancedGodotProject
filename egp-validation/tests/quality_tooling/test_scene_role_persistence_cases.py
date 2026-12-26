"""Source and mutation controls for the typed SceneRoles persistence fixtures."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
RECORD = "scene_role_record_cases.h"
VERSIONS = "scene_role_versions_cases.h"


class SceneRolePersistenceCasesTests(unittest.TestCase):
    def assert_controls(self, name, check, *mutations):
        source = (FIXTURES / name).read_text(encoding="utf-8")
        check(compact(source))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_reopen_uses_only_the_owned_record(self):
        def check(source):
            require_order(body(source, "inline std::optional<AuthoringRecord> author()"),
                          "SceneRoles{", "Draft::rehydrate(std::move(scene), { {player, 19}, {game, 71} }, {}, 100);",
                          "History history(std::move(*draft));", "const auto image = encode_authoring(history);",
                          "auto record = make_authoring_record(*image);",
                          "const auto projected = make_authoring_image(record);",
                          "!images::same_image(*image, *projected)", "return record;")
            self.assertEqual(body(source, "inline std::unique_ptr<History> reopen"), compact("""
                const auto image = make_authoring_image(record);
                return image ? decode_authoring(*image) : nullptr;
            """))
            self.assertIn(compact("inline std::unique_ptr<History> reopen(const AuthoringRecord &record)"), source)
            require_order(body(source, "inline bool run()"), """
                const auto saved = author();
                if (!saved || saved->version != 2 || !roles_match(saved->scene, {})) { return false; }
                const auto loaded = reopen(*saved);
                if (!loaded || loaded->undo_count() || loaded->redo_count() || !membership(loaded->current()) ||
                    !roles_match(loaded->current().scene(), {})) { return false; }
                const auto original = make_authoring_image(*saved);
                const auto again = encode_authoring(*loaded);
                if (!original || !again || !images::same_image(*original, *again) ||
                    !roles_match(original->scene, {}) || !roles_match(again->scene, {})) { return false; }
            """)

        self.assert_controls(RECORD, check,
                             ("reopen(const AuthoringRecord &record)", "reopen(const AuthoringRecord &record, const SceneRoles &roles)"),
                             ("return image ? decode_authoring(*image) : nullptr;", "return fixture_history();"),
                             ("const auto loaded = reopen(*saved);", "const auto loaded = author();"),
                             ("const auto again = encode_authoring(*loaded);", "const auto again = original;"),
                             ("!roles_match(loaded->current().scene(), {})) {", "false) {"),
                             ("!original || !again || !images::same_image(*original, *again)", "!original || !again"))

    def test_role_only_edit_and_link_identity(self):
        def check(source):
            require_order(body(source, "inline bool roles_match("),
                          "images::same_ordered_key(actor.key, player) && actor.identity == \"actor_53\"",
                          "actor.behavior_tree == tree.identity",
                          "images::same_ordered_key(root.key, game) && root.identity == \"scene_17\"",
                          "!root.behavior_tree", "tree.identity.value == \"behavior_28\" && tree.root_task == sequence.identity",
                          "tree.override_names == overrides", 'sequence.identity.value == "task_89"')
            run = body(source, "inline bool run()")
            require_order(run, """
                auto role_edit = *again;
                const std::vector<std::string> names{"priority", "note"};
                role_edit.scene.roles->trees.front().override_names = names;
                if (images::same_image(*again, role_edit) || !images::same_image(*original, *again)) {
                    return false;
                }
                const auto modified = reopen(make_authoring_record(role_edit));
                if (!modified || !membership(modified->current()) || !roles_match(modified->current().scene(), names)) {
                    return false;
                }
                const auto projected = encode_authoring(*modified);
                if (!projected || !images::same_image(role_edit, *projected) || images::same_image(*again, *projected) ||
                    !roles_match(projected->scene, names) || !roles_match(saved->scene, {}) ||
                    !roles_match(loaded->current().scene(), {}) || !membership(loaded->current()) ||
                    modified->current().activation_snapshot() != loaded->current().activation_snapshot()) {
                    return false;
                }
                auto changed = *saved;
            """)

            require_order(run, """
                changed.scene.roles->nodes.front().behavior_tree = SceneTreeId{"task_89"};
                if (reopen(changed)) { return false; }
                changed = *saved;
                changed.scene.roles->trees.front().root_task = SceneSequenceId{"behavior_28"};
                if (reopen(changed)) { return false; }
            """)

        self.assert_controls(RECORD, check,
                             ('actor.identity == "actor_53"', "true"),
                             ("actor.behavior_tree == tree.identity", "true"),
                             ("tree.root_task == sequence.identity", "true"),
                             ("role_edit.scene.roles->trees.front().override_names = names;", ""),
                             ("images::same_image(*again, role_edit)", "false"),
                             ("!images::same_image(role_edit, *projected)", "false"),
                             ("images::same_image(*again, *projected)", "false"),
                             ("modified->current().activation_snapshot() != loaded->current().activation_snapshot()", "false"),
                             ("const auto modified = reopen(make_authoring_record(role_edit));", "const auto modified = reopen(*saved);"),
                             ("!membership(modified->current())", "false"),
                             ("!roles_match(projected->scene, names)", "false"),
                             ('root_task = SceneSequenceId{ "behavior_28" };', 'root_task = SceneSequenceId{ "task_89" };'))

    def test_versions_exercise_reopen_and_both_refusal_boundaries(self):
        def check(source):
            require_order(body(source, "inline bool reopens_and_projects("),
                          "const auto record = make_authoring_record(input);",
                          "const auto reversed = make_authoring_image(record);",
                          "record.version != version || record.scene.roles.has_value() != has_roles || !reversed || !images::same_image(input, *reversed)",
                          "const auto reopened = decode_authoring(*reversed);",
                          "!records::membership(reopened->current())",
                          "const auto projected = encode_authoring(*reopened);",
                          "!projected || projected->version != version || !images::same_image(input, *projected)",
                          "return projected_record.version == version && projected_record.scene.roles.has_value() == has_roles;")
            require_order(body(source, "inline bool refuses_at_both_boundaries("), """
                const auto record = make_authoring_record(candidate);
                if (record.version == candidate.version && images::same_scene(record.scene, candidate.scene) &&
                    !make_authoring_image(record) && !decode_authoring(candidate)) { return true; }
            """, "return false;")
            self.assertEqual(body(source, "inline bool run_scene_role_versions_cases()"),
                             compact("return egp::native_world_test::scene_role_versions_cases::run();"))

        self.assert_controls(VERSIONS, check,
                             ("!images::same_image(input, *reversed)", "false"),
                             ("!images::same_image(input, *projected)", "false"),
                             ("images::same_scene(record.scene, candidate.scene)", "true"),
                             ("!make_authoring_image(record) && !decode_authoring(candidate)", "!make_authoring_image(record)"),
                             ("!make_authoring_image(record) && !decode_authoring(candidate)", "!decode_authoring(candidate)"))

    def test_exact_version_and_role_presence_matrix(self):
        def refusal(description):
            return f'if (!refuses_at_both_boundaries(wrong, "{description}")) {{ return false; }}'

        def check(source):
            run = body(source, "inline bool run()")
            require_order(run, "const auto authored = records::author();",
                          "const auto populated = authored ? make_authoring_image(*authored) : std::nullopt;",
                          'if (!populated || !records::roles_match(populated->scene, {}) || !reopens_and_projects(*populated, 2, true)) {',
                          "auto plain = *populated; plain.version = 1; plain.scene.roles.reset();",
                          "if (!reopens_and_projects(plain, 1, false)) {",
                          "auto wrong = *populated; wrong.version = 1;",
                          refusal("v1 must refuse populated roles"),
                          "wrong = plain; wrong.scene.roles.emplace();",
                          refusal("v1 must refuse an engaged empty role section"),
                          "wrong = plain; wrong.version = 2;",
                          refusal("v2 must refuse absent roles"),
                          "wrong.scene.roles.emplace();",
                          refusal("v2 must refuse an empty role section"),
                          "wrong = *populated; wrong.scene.roles->nodes.clear();",
                          refusal("v2 resources without node membership must refuse"),
                          """
                          constexpr std::array<std::uint32_t, 3> unknown_versions{0, 3, std::numeric_limits<std::uint32_t>::max()};
                          for (const auto version : unknown_versions) {
                              wrong = plain; wrong.version = version;
                          """, refusal("unknown version without roles must refuse"),
                          "wrong.scene.roles.emplace();", refusal("unknown version with empty roles must refuse"),
                          "wrong = *populated; wrong.version = version;",
                          refusal("unknown version with populated roles must refuse"), "} return true;")

        self.assert_controls(VERSIONS, check,
                             ("reopens_and_projects(*populated, 2, true)", "reopens_and_projects(*populated, 1, true)"),
                             ("plain.scene.roles.reset();", ""),
                             ("reopens_and_projects(plain, 1, false)", "true"),
                             ("wrong.scene.roles->nodes.clear();", "wrong.scene.roles.reset();"),
                             ("wrong.version = 2;", "wrong.version = 1;"),
                             ("unknown_versions{ 0, 3,", "unknown_versions{ 1, 3,"),
                             *((f'!refuses_at_both_boundaries(wrong, "{label}")', "false") for label in (
                                 "v1 must refuse populated roles", "v1 must refuse an engaged empty role section",
                                 "v2 must refuse absent roles", "v2 must refuse an empty role section",
                                 "v2 resources without node membership must refuse",
                                 "unknown version without roles must refuse", "unknown version with empty roles must refuse",
                                 "unknown version with populated roles must refuse")))


if __name__ == "__main__":
    unittest.main()
