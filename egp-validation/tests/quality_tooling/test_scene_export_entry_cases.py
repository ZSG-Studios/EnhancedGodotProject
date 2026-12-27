"""Portable source controls for the eighth Editor Input export fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED, body


def compact(source):
    # Whitespace inside C++ literals is part of the label oracle.
    tokens = QUOTED + r"|//[^\n]*|/\*[\s\S]*?\*/|\s+"
    return re.sub(tokens, lambda token: token[0] if token[0][0] in ('"', "'") else "", source)


def require_order(source, *fragments):
    cursor = 0
    for fragment in fragments:
        expected = compact(fragment)
        position = source.find(expected, cursor)
        if position < 0:
            raise AssertionError(f"missing or out of order: {fragment}")
        cursor = position + len(expected)


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "scene_export_entry_cases.h"


class SceneExportEntryCaseTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_a_and_b_use_distinct_issued_products_after_real_edit(self):
        def verify(source):
            self.assertEqual(body(source, "struct SavedEdit"), compact("""
                AuthoringImage image;
                std::size_t field_limit = 0;
            """))
            require_order(
                body(source, "inline std::optional<SceneExportEntry> export_edit(SavedEdit *saved = nullptr)"),
                """const auto before = request(editor->history());
                const auto a = pick_and_export_entry(*editor, first, fixture::actor_ray(fixture::pose_a), before);
                const auto actor = fixture::selected_actor(*editor, fixture::pose_a);
                if (!a || !rows_match(*a, "same") || !fixture::matches_product(a->get()->product, fixture::pose_a) ||
                    !actor || !editor->set_local(actor->token, fixture::pose_b.local)) { return {}; }""",
                """const auto frame = fixture::capture_actor(*editor, fixture::pose_b);
                const auto current = request(editor->history());
                const auto ray = fixture::actor_ray(fixture::pose_b);
                if (!frame || frame->bounds.revision != first->bounds.revision + 1 ||
                    pick_and_export_entry(*editor, first, fixture::actor_ray(fixture::pose_a), current) ||
                    pick_and_export_entry(*editor, frame, ray, before) ||
                    pick_and_export_entry(*editor, frame, { { 2, 0, 2 }, { 0, 0, -1 } }, current)) { return {}; }""",
                """const auto root = editor->selection();
                if (!root || root->root.row.id != 71) { return {}; }
                const auto b = pick_and_export_entry(*editor, frame, ray, current);
                const auto roles = nested::authored_roles();
                if (!b || !rows_match(*b, "same") || !fixture::selected_actor(*editor, fixture::pose_b) ||
                    b->get()->history_revision != frame->bounds.revision ||
                    b->get()->draft_revision != frame->draft_revision ||
                    !fixture::matches_product(b->get()->product, fixture::pose_b) ||
                    !a->matches(a->get()->product, roles) || b->matches(a->get()->product, roles) ||
                    a->matches(b->get()->product, roles) || !check_variants(editor->history(), *b)) { return {}; }""",
                """if (saved) {
                    auto image = encode_authoring(editor->history());
                    if (!image || image->revision != b->get()->draft_revision) { return {}; }
                    *saved = { std::move(*image), editor->history().retained_field_limit() };
                }""",
                "return *b;",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("editor->set_local(actor->token, fixture::pose_b.local)", "editor->set_local(actor->token, fixture::pose_a.local)"),
            ("|| pick_and_export_entry(*editor, first, fixture::actor_ray(fixture::pose_a), current)", ""),
            ("|| pick_and_export_entry(*editor, frame, ray, before)", ""),
            ("|| pick_and_export_entry(*editor, frame, { { 2, 0, 2 }, { 0, 0, -1 } }, current)", ""),
            ("root->root.row.id != 71", "root->root.row.id != 19"),
            ("const auto b = pick_and_export_entry(*editor, frame, ray, current);", "const auto b = a;"),
            ("|| b->get()->history_revision != frame->bounds.revision", ""),
            ("|| b->get()->draft_revision != frame->draft_revision", ""),
            ("b->get()->product, fixture::pose_b", "b->get()->product, fixture::pose_a"),
            ("|| b->matches(a->get()->product, roles)", ""),
            ("|| a->matches(b->get()->product, roles)", ""),
            ("!check_variants(editor->history(), *b)", "false"),
            ("return *b;", "return *a;"),
            ("AuthoringImage image;", "const AuthoringImage &image;"),
            ("SavedEdit *saved = nullptr", "SavedEdit *saved"),
            ("if (saved) {", "if (true) {"),
            ("auto image = encode_authoring(editor->history());", "auto image = std::optional<AuthoringImage>{};"),
            ("|| image->revision != b->get()->draft_revision", ""),
            ("image->revision != b->get()->draft_revision", "image->revision != a->get()->draft_revision"),
            ("*saved = { std::move(*image), editor->history().retained_field_limit() };", ""),
            ("std::move(*image), editor->history().retained_field_limit()", "std::move(*image), 0"),
        )

    def test_equal_recook_and_changed_task_order_are_independent_refusals(self):
        def verify(source):
            require_order(
                body(source, "inline bool check_variants("),
                """auto image = encode_authoring(history);
                if (!image || !image->scene.roles || !entry.get()) { return false; }
                const auto reopened = decode_authoring(*image, history.retained_field_limit());
                if (!reopened) { return false; }""",
                """const auto recooked = cook_entry(*reopened, request(*reopened));
                const auto &issued = entry.get()->product;
                const auto &roles = *image->scene.roles;
                if (!recooked || !fixture::matches_product(*recooked, fixture::pose_b) ||
                    recooked->get() == issued.get() || !entry.matches(issued, roles) ||
                    entry.matches(*recooked, roles)) { return false; }""",
                """for (std::size_t i = 0; i < recooked->get()->nodes.size(); ++i) {
                    const auto &left = issued.get()->nodes[i].member;
                    const auto &right = recooked->get()->nodes[i].member;
                    if (left.owner != right.owner || left.placed_root != right.placed_root ||
                        left.cell != right.cell || left.order != right.order) { return false; }
                }""",
                """auto reordered = roles;
                if (reordered.trees.size() != 1 || reordered.trees[0].child_ids.size() != 2) { return false; }
                std::swap(reordered.trees[0].child_ids[0], reordered.trees[0].child_ids[1]);
                if (entry.matches(issued, reordered)) { return false; }""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("cook_entry(*reopened, request(*reopened))", "cook_entry(history, request(history))"),
            ("|| !fixture::matches_product(*recooked, fixture::pose_b)", ""),
            ("|| recooked->get() == issued.get()", ""),
            ("|| !entry.matches(issued, roles)", ""),
            ("|| entry.matches(*recooked, roles)", ""),
            ("|| left.order != right.order", ""),
            ("std::swap(reordered.trees[0].child_ids[0], reordered.trees[0].child_ids[1]);", ""),
            ("entry.matches(issued, reordered)", "entry.matches(*recooked, reordered)"),
        )

    def test_label_only_exports_keep_duplicate_and_genuine_empty_unassigned_rows(self):
        def verify(source):
            require_order(
                body(source, "inline bool rows_match("),
                "if (!data || data->picked != 19 || data->rows.size() != 3) { return false; }",
                """return actual.id == id && authoring_image_cases::same_ordered_key(actual.key, key) &&
                          actual.pin.doc == pin.doc && actual.pin.revision == pin.revision && actual.label == label;""",
                """return row(data->rows[0], 19, nested::actor, nested::leaf, "same") &&
                          row(data->rows[1], 71, nested::root, nested::entry, "same") &&
                          row(data->rows[2], 83, nested::unassigned, nested::branch, branch_label);""",
            )
            require_order(
                body(source, "inline bool check_variants("),
                """const auto export_label = [&](AuthoringImage variant, const char *label) -> std::optional<SceneExportEntry> {
                    for (auto &definition : variant.scene.definitions) {
                        if (definition.pin.doc == nested::branch.doc && definition.pin.revision == nested::branch.revision &&
                            definition.nodes.size() == 1 && definition.nodes[0].id == nested::object) {
                            definition.nodes[0].label = label;
                        }
                    }
                    const auto renamed = decode_authoring(variant, history.retained_field_limit());
                    if (!renamed) { return {}; }
                    EditorSession other(renamed->current());
                    const auto frame = fixture::capture_actor(other, fixture::pose_b);
                    if (!frame) { return {}; }
                    return pick_and_export_entry(other, frame, fixture::actor_ray(fixture::pose_b), request(other.history()));
                };""",
                """const auto changed = export_label(*image, " branch only ");
                const auto empty = export_label(*image, "");
                return changed && rows_match(*changed, " branch only ") && !rows_match(*changed, "same") &&
                       rows_match(entry, "same") && !rows_match(entry, " branch only ") &&
                       fixture::matches_product(changed->get()->product, fixture::pose_b) &&
                       changed->matches(changed->get()->product, roles) &&
                       empty && rows_match(*empty, "") && !rows_match(*empty, "same") && !rows_match(entry, "") &&
                       fixture::matches_product(empty->get()->product, fixture::pose_b) &&
                       empty->matches(empty->get()->product, roles);""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("data->rows.size() != 3", "data->rows.size() < 2"),
            ("&& authoring_image_cases::same_ordered_key(actual.key, key)", ""),
            ("&& actual.pin.revision == pin.revision", ""),
            ("&& actual.label == label", ""),
            ('row(data->rows[1], 71, nested::root, nested::entry, "same")',
             'row(data->rows[1], 71, nested::root, nested::entry, "root")'),
            ("&& row(data->rows[2], 83, nested::unassigned, nested::branch, branch_label)", ""),
            ("AuthoringImage variant, const char *label", "AuthoringImage &variant, const char *label"),
            ("definition.nodes[0].label = label;", "definition.nodes[0].label = label[0] ? label : \"same\";"),
            ("decode_authoring(variant, history.retained_field_limit())", "decode_authoring(*image, history.retained_field_limit())"),
            ('export_label(*image, " branch only ")', 'export_label(*image, "branch only")'),
            ('export_label(*image, "")', 'export_label(*image, " ")'),
            ('&& !rows_match(entry, " branch only ")', ""),
            ('&& !rows_match(*empty, "same")', ""),
            ('&& !rows_match(entry, "")', ""),
            ("&& changed->matches(changed->get()->product, roles)", ""),
            ("&& empty->matches(empty->get()->product, roles)", ""),
        )

    def test_retained_entry_and_mandatory_driver_propagate_failure(self):
        def verify_fixture(source):
            self.assertEqual(body(source, "inline bool run()"), compact("""
                const auto retained = export_edit();
                if (!retained || !rows_match(*retained, "same")) { return false; }
                const auto copy = retained->get()->product;
                return fixture::matches_product(copy, fixture::pose_b) && retained->matches(copy, nested::authored_roles());
            """))
            require_order(
                body(source, "inline bool run_scene_export_entry_cases()"),
                'if (!egp::native_world_test::scene_export_entry_cases::run()) {',
                r'std::cerr << "native_world export entry: selected product or authored row mismatch\n";',
                "return false; } return true;",
            )

        self.check_mutations(
            FIXTURE, verify_fixture,
            ('|| !rows_match(*retained, "same")', ""),
            ("const auto copy = retained->get()->product;", "const auto copy = CookedScene{};"),
            ("&& retained->matches(copy, nested::authored_roles())", ""),
            ("if (!egp::native_world_test::scene_export_entry_cases::run())", "if (false)"),
            ("return false; } return true;", "return true; } return true;"),
        )

        predecessor = 'const bool editor_cook_passed = run_suite("editor_cook", run_editor_cook_group);'
        export_call = 'const bool export_entry_passed = run_suite("export_entry", ::run_scene_export_entry_cases);'

        def verify_driver(source):
            self.assertIn(compact('#include "scene_export_entry_cases.h"'), source)
            main = body(source, "int main()")
            call = compact(export_call)
            self.assertEqual(main.count(call), 1)
            before, after = main.split(call)
            self.assertEqual(before.count("run_suite("), 7)
            self.assertTrue(before.endswith(compact(predecessor)))
            required_results = compact("""return editor_session_passed && manipulation_passed &&
                viewport_controller_passed && frame_delivery_passed && multi_edit_passed &&
                scene_role_play_passed && editor_cook_passed && export_entry_passed""")
            self.assertRegex(after, re.escape(required_results) + r"(?:&&\w+)*\?EXIT_SUCCESS:EXIT_FAILURE;$")

        self.check_mutations(
            NATIVE / "editor_input.cpp", verify_driver,
            ('#include "scene_export_entry_cases.h"', ""),
            ('run_suite("export_entry", ::run_scene_export_entry_cases)',
             'run_suite("export_entry", ::run_editor_cook_cases)'),
            ('= run_suite("export_entry", ::run_scene_export_entry_cases)',
             '= editor_cook_passed && run_suite("export_entry", ::run_scene_export_entry_cases)'),
            ("&& export_entry_passed", ""),
            ("&& export_entry_passed", "|| export_entry_passed"),
            (export_call, 'run_suite("extra", ::run_editor_cook_cases); ' + export_call),
            (predecessor, predecessor.replace("run_editor_cook_group", "::run_editor_cook_cases")),
            (predecessor + export_call, export_call + predecessor),
        )


if __name__ == "__main__":
    unittest.main()
