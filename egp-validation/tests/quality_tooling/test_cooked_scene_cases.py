"""Portable mutation controls for the trusted native cooked scene fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, require_order, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cooked_scene_cases.h"
COOK = "inline std::optional<CookedScene> cook_from_reopened()"


class CookedSceneCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *changes):
        source = FIXTURE.read_text(encoding="utf-8")
        check(compact(source))
        for old, new in changes:
            with self.subTest(old=old, new=new):
                self.assertEqual(source.count(old), 1)
                changed = compact(source.replace(old, new, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_nested_typed_roles_use_independent_assignments(self):
        def check(source):
            require_order(source, "inline constexpr Object object{ 7 };", """
                inline const Key root{ instance, {}, object };
                inline const Key unassigned{ instance, { Placement{ 9 } }, object };
                inline const Key actor{ instance, { Placement{ 9 }, Placement{ 3 } }, object };
            """)
            require_order(body(source, "inline SceneRoles authored_roles()"), """
                { actor, " nested actor ", SceneNodeRole::behavior_player, SceneTreeId{ "behavior" } },
                { root, "entry root", SceneNodeRole::scene_root, {} },
            """, """
                { SceneTreeId{ "behavior" }, SceneSequenceId{ "start" }, { "right", "left" }, { "priority", "note" } }
            """, """
                { SceneSequenceId{ "shared" }, {}, { "channel" } },
                { SceneSequenceId{ "left" }, { "shared" }, {} },
                { SceneSequenceId{ "start" }, {}, {} },
                { SceneSequenceId{ "right" }, { "shared" }, {} },
            """)
            require_order(body(source, "inline std::optional<AuthoringImage> author()"),
                          "Placement{ 9 }, branch, object, Cell{ 2 }",
                          "Placement{ 3 }, leaf, object, Cell{ 3 }",
                          "}, authored_roles() };",
                          "Draft::rehydrate(std::move(scene), { { root, 71 }, { unassigned, 83 }, { actor, 19 } }, {}, 100)",
                          "const History source(std::move(*draft)); return encode_authoring(source);")
            require_order(body(source, COOK), """
                const auto document = author();
                if (!document || document->version != 2 || !document->scene.roles) { return std::nullopt; }
                const auto loaded = decode_authoring(*document);
                const auto foreign = decode_authoring(*document);
                if (!loaded || !foreign || loaded->revision() != foreign->revision()) { return std::nullopt; }
            """, """
                const std::map<Key, StableId> assigned{ { root, 71 }, { actor, 19 } };
                const auto revision = loaded->revision();
                const CookSelection selected(*loaded, revision, entry, instance, root, 71, assigned);
                const auto product = cook_entry(*loaded, selected);
                if (!product) { return std::nullopt; }
            """)

        self.assert_mutations(
            check,
            ("Placement{ 9 }, Placement{ 3 }", "Placement{ 9 }"),
            ("SceneNodeRole::behavior_player", "SceneNodeRole::scene_root"),
            ('SceneNodeRole::behavior_player, SceneTreeId{ "behavior" }', 'SceneNodeRole::behavior_player, {}'),
            ('SceneSequenceId{ "right" }, { "shared" }', 'SceneSequenceId{ "right" }, {}'),
            ("document->version != 2", "document->version != 1"),
            ("assigned{ { root, 71 }, { actor, 19 } };", "assigned = derive_assignments(*loaded);"),
        )

    def test_full_key_mismatches_and_foreign_owner_refuse_independently(self):
        selections = (
            ("wrong_key", "*loaded, revision, entry, instance, root, 71, { { root, 71 }, { unassigned, 19 } }"),
            ("wrong_id", "*loaded, revision, entry, instance, root, 71, { { root, 71 }, { actor, 83 } }"),
            ("wrong_root", "*loaded, revision, entry, instance, unassigned, 71, assigned"),
            ("wrong_pin", "*loaded, revision, { entry.doc, entry.revision + 1 }, instance, root, 71, assigned"),
            ("wrong_instance", "*loaded, revision, entry, Instance{ 10 }, root, 71, assigned"),
            ("wrong_revision", "*loaded, revision + 1, entry, instance, root, 71, assigned"),
        )

        def check(source):
            run = body(source, COOK)
            require_order(run, "const auto loaded = decode_authoring(*document);",
                          "const auto foreign = decode_authoring(*document);", """
                const auto refused_without_edit = [&](const History &history, const CookSelection &selection) {
                    const auto before = encode_authoring(history);
                    const auto snapshot = history.current().activation_snapshot();
                    const auto cursor = &history.current();
                    const auto version = history.revision();
                    const auto undo = history.undo_count();
                    const auto redo = history.redo_count();
                    if (!before || !snapshot || cook_entry(history, selection)) { return false; }
                    const auto after = encode_authoring(history);
                    return after && images::same_image(*before, *after) && &history.current() == cursor &&
                        history.current().activation_snapshot() == snapshot && history.revision() == version &&
                        history.undo_count() == undo && history.redo_count() == redo;
                };
            """, *(f"const CookSelection {name}({args});" for name, args in selections), """
                if (!refused_without_edit(*foreign, selected) || !refused_without_edit(*loaded, wrong_key) ||
                    !refused_without_edit(*loaded, wrong_id) || !refused_without_edit(*loaded, wrong_root) ||
                    !refused_without_edit(*loaded, wrong_pin) || !refused_without_edit(*loaded, wrong_instance) ||
                    !refused_without_edit(*loaded, wrong_revision)) { return std::nullopt; }
            """)

        self.assert_mutations(
            check,
            *((f"{name}({args})", f"{name}(*loaded, revision, entry, instance, root, 71, assigned)")
              for name, args in selections),
            ("const auto foreign = decode_authoring(*document);", "const auto &foreign = loaded;"),
            ("!refused_without_edit(*foreign, selected) ||", ""),
            ("!refused_without_edit(*loaded, wrong_key) ||", ""),
            ("cook_entry(history, selection)", "false"),
            ("&history.current() == cursor &&", ""),
            ("history.undo_count() == undo && history.redo_count() == redo", "history.undo_count() == undo"),
        )

    def test_revision_refusals_and_fresh_cook_across_undo_redo(self):
        def check(source):
            require_order(body(source, COOK), """
                const Vec3 changed_local{ 0, 8, 0 };
                if (!loaded->commit(revision, { Property{ actor_local, std::nullopt, changed_local } }) ||
                    loaded->current().explicit_value(actor_local) != changed_local ||
                    !refused_without_edit(*loaded, wrong_revision)) { return std::nullopt; }
                const auto edited = encode_authoring(*loaded);
                const auto edited_revision = loaded->revision();
                const CookSelection before_undo(*loaded, edited_revision, entry, instance, root, 71, assigned);
                const auto edited_product = cook_entry(*loaded, before_undo);
                if (!edited || !edited_product || !edited_product->get() || !loaded->undo(edited_revision)) {
                    return std::nullopt;
                }
                const auto restored = encode_authoring(*loaded);
                const CookSelection refreshed(*loaded, loaded->revision(), entry, instance, root, 71, assigned);
                if (!restored || !images::same_image(*document, *restored) || !refused_without_edit(*loaded, selected) ||
                    !cook_entry(*loaded, refreshed)) { return std::nullopt; }
                if (!loaded->redo(loaded->revision()) || loaded->current().explicit_value(actor_local) != changed_local) {
                    return std::nullopt;
                }
                const auto redone = encode_authoring(*loaded);
                if (!redone || !images::same_image(*edited, *redone) || loaded->revision() <= edited_revision ||
                    !refused_without_edit(*loaded, before_undo) || !refused_without_edit(*loaded, refreshed)) {
                    return std::nullopt;
                }
                const CookSelection after_redo(*loaded, loaded->revision(), entry, instance, root, 71, assigned);
                const auto recooked = cook_entry(*loaded, after_redo);
                if (!recooked || !recooked->get() || recooked->get()->scene != edited_product->get()->scene ||
                    recooked->get()->scene.empty() || recooked->get()->scene.front() != Record{ 19, 83, changed_local }) {
                    return std::nullopt;
                }
                return product;
            """)

        self.assert_mutations(
            check,
            ("loaded->current().explicit_value(actor_local) != changed_local ||\n\t\t\t"
             "!refused_without_edit(*loaded, wrong_revision)",
             "loaded->current().explicit_value(actor_local) != changed_local"),
            ("!loaded->undo(edited_revision)", "false"),
            ("!images::same_image(*document, *restored) ||", ""),
            ("!refused_without_edit(*loaded, selected) ||", ""),
            ("!cook_entry(*loaded, refreshed)", "false"),
            ("!loaded->redo(loaded->revision()) ||", ""),
            ("cook_entry(*loaded, before_undo)", "product"),
            ("!images::same_image(*edited, *redone) ||", ""),
            ("loaded->revision() <= edited_revision ||", ""),
            ("!refused_without_edit(*loaded, before_undo) ||", ""),
            ("|| !refused_without_edit(*loaded, refreshed)", ""),
            ("after_redo(*loaded, loaded->revision(),", "after_redo(*loaded, edited_revision,"),
            ("cook_entry(*loaded, after_redo)", "cook_entry(*loaded, refreshed)"),
            ("!recooked || !recooked->get() ||", ""),
            ("recooked->get()->scene != edited_product->get()->scene ||", ""),
            ("{ 19, 83, changed_local }", "{ 19, 83, original_local }"),
            ("return product;", "return cook_entry(*loaded, refreshed);"),
        )

    def test_owned_product_outlives_callers_and_retains_unassigned_row(self):
        def check(source):
            require_order(source, "inline std::optional<CookedScene> cook_from_reopened()")
            require_order(body(source, "inline bool run()"),
                          "const auto product = cook_from_reopened();",
                          "const auto *data = product->get();", """
                const Snapshot expected{ { 19, 83, original_local }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
                if (!data || data->entry.doc != entry.doc || data->entry.revision != entry.revision ||
                    data->instance != instance || data->root != 71 || data->scene != expected || data->nodes.size() != 2) {
            """, """
                const auto &placed = data->nodes[0];
                const auto &origin = data->nodes[1];
                const SceneRoles roles{ { placed.binding, origin.binding }, data->trees, data->sequences };
                const auto member_matches = [](const Member &member) {
                    return member.owner == instance && member.placed_root == 71 && member.cell == Cell{ 1 } && member.order == 0;
                };
                return placed.id == 19 && origin.id == 71 && member_matches(placed.member) &&
                    member_matches(origin.member) && images::same_roles(roles, authored_roles());
            """)
            self.assertEqual(compact("return egp::native_world_test::cooked_scene_cases::run();"),
                             body(source, "inline bool run_cooked_scene_cases()"))

        self.assert_mutations(
            check,
            ("std::optional<CookedScene> cook_from_reopened()", "const CookedScene *cook_from_reopened()"),
            ("const auto product = cook_from_reopened();", "const auto product = cook_entry(*loaded, selected);"),
            ("{ 19, 83, original_local }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } }",
             "{ 19, 83, original_local }, { 71, 0, { 2, 0, 0 } }"),
            ("{ 19, 83, original_local }", "{ 19, 71, original_local }"),
            ("data->scene != expected ||", ""),
            ("data->nodes.size() != 2", "data->nodes.size() != 3"),
            ("{ placed.binding, origin.binding }", "{ origin.binding, placed.binding }"),
            ("member.owner == instance &&", ""),
            ("images::same_roles(roles, authored_roles())", "true"),
            ("return egp::native_world_test::cooked_scene_cases::run();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
