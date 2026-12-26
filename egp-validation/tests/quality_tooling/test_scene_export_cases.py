"""Source-only controls for the paired Record scene export fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/scene_export_cases.h"


class SceneExportFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations):
        check(compact(self.source))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                changed = compact(self.source.replace(before, after, 1))
                self.assertNotEqual(changed, compact(self.source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_encode_reopen_and_same_observation_contract(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_scene_export_cases()"),
                             compact("return egp::native_world_test::scene_export_cases::run();"))
            self.assertEqual(body(source, "inline std::optional<Result> capture("), compact("""
                auto image = encode_authoring(history);
                auto activation = history.current().activation_snapshot();
                auto observed = scene_roles::observe(history.current(), roles, expected);
                if (!image || !activation || !observed) { return {}; }
                auto text = data::write_authoring_json(*image);
                if (!text || text->empty()) { return {}; }
                return Result{std::move(*image), std::move(*text), std::move(*activation), std::move(*observed)};
            """))
            self.assertEqual(body(source, "inline std::optional<Result> reopen("), compact("""
                const auto image = make_authoring_image(record);
                if (!image) { return {}; }
                const auto history = decode_authoring(*image);
                if (!history || history->undo_count() || history->redo_count()) { return {}; }
                return capture(*history, roles);
            """))
            self.assertEqual(body(source, "inline bool agrees("), compact("""
                return images::same_image(editor.image, candidate.image) && editor.text == candidate.text &&
                    editor.activation == candidate.activation && fixture::matches(candidate.roles, expected.identities, {});
            """))
            require_order(body(source, "inline bool run()"), """
                const auto editor = author();
                if (!check(editor.has_value(), "author the pinned Player override")) { return false; }
                const auto record = make_authoring_record(editor->image);
                const auto clean = [&] {
                    const auto loaded = reopen(record, fixture::default_roles());
                    return loaded && agrees(*editor, *loaded);
                };
                if (!check(clean(), "match independent typed reopen")) { return false; }
            """, "auto changed = record;", 'check(clean(), "repeat the original comparison after all mutations");')

        self.assert_controls(check,
                             ("auto image = encode_authoring(history);", "auto image = AuthoringImage{};"),
                             ("!text || text->empty()", "!text"),
                             ("observe(history.current(), roles, expected)", "observe(history.current(), fixture::default_roles(), expected)"),
                             ("history->undo_count() || history->redo_count()", "false"),
                             ("images::same_image(editor.image, candidate.image)", "true"),
                             ("editor.text == candidate.text", "true"),
                             ("editor.activation == candidate.activation", "true"),
                             ("fixture::matches(candidate.roles,", "fixture::matches(editor.roles,"),
                             ("agrees(*editor, *loaded)", "agrees(*editor, *editor)"),
                             ('check(clean(), "repeat the original comparison after all mutations")', "true"))

    def test_authored_identity_and_transform_are_pinned(self):
        def check(source):
            require_order(source,
                          "static_assert(Component::transform == Component{ 1 } && Field::local == Field{ 1 });",
                          "inline const Target player_local{ fixture::player_key, Component::transform, Field::local, std::nullopt };",
                          "inline constexpr Vec3 edited{ 0, 4, 0 };",
                          "inline const scene_roles::Expected expected{ { Doc{ 31 }, 4 }, Instance{ 9 }, Object{ 40 }, Object{ 7 } };")
            require_order(body(source, "inline std::optional<Result> author()"), """
                auto draft = fixture::make_draft();
                if (!draft) { return {}; }
                History history(std::move(*draft));
                if (!history.commit(history.revision(), { Property{player_local, std::nullopt, edited} })) { return {}; }
                auto result = capture(history, fixture::default_roles());
                const Snapshot pinned{ {19, 71, edited}, {71, 0, {2, 0, 0}} };
                if (!result || result->activation != pinned || !fixture::matches(result->roles, expected.identities, {}) ||
                    history.current().id(fixture::game_key) != 71 || history.current().id(player_local.key) != 19) { return {}; }
                const auto &image = result->image;
                if (image.high_water != 100 || image.bindings.size() != 2 || image.overrides.size() != 1 ||
                    !images::same_ordered_key(image.overrides.front().target, player_local) ||
                    image.overrides.front().value != edited || image.scene.definitions.size() != 1) { return {}; }
                const auto &nodes = image.scene.definitions.front().nodes;
                if (nodes.size() != 2 || nodes.front().id != fixture::player || nodes.front().local != Vec3{0, 3, 0}) { return {}; }
                return result;
            """)

        self.assert_controls(check, ("Field::local, std::nullopt", "Field::local, Element{ 1 }"),
                             ("Object{ 40 }, Object{ 7 }", "Object{ 7 }, Object{ 40 }"),
                             ("Vec3 edited{ 0, 4, 0 }", "Vec3 edited{ 0, 3, 0 }"),
                             ("result->activation != pinned", "false"),
                             ("!fixture::matches(result->roles, expected.identities, {})", "false"),
                             ("id(player_local.key) != 19", "false"),
                             ("image.high_water != 100", "false"),
                             ("nodes.front().local != Vec3{ 0, 3, 0 }", "false"))

    def test_remapped_ids_and_folded_override_discriminate(self):
        def check(source):
            require_order(body(source, "inline bool run()"), """
                auto changed = record;
                for (auto &binding : changed.bindings) { binding.id = binding.id == 71 ? 37 : 83; }
                const auto remapped = reopen(changed, fixture::default_roles());
                const Snapshot other_ids{ {37, 0, {2, 0, 0}}, {83, 37, edited} };
                if (!check(remapped && remapped->activation == other_ids &&
                        fixture::matches(remapped->roles, expected.identities, {}) && !agrees(*editor, *remapped),
                        "identical roles cannot hide remapped entity IDs")) { return false; }
                changed = record;
                changed.scene.definitions.front().nodes.front().local = edited;
                changed.overrides.clear();
                const auto folded = reopen(changed, fixture::default_roles());
                if (!check(folded && folded->activation == editor->activation &&
                        fixture::matches(folded->roles, expected.identities, {}) && folded->image.overrides.empty() &&
                        !images::same_image(editor->image, folded->image) && !agrees(*editor, *folded),
                        "equal transforms cannot replace an explicit override with an inherited value")) { return false; }
            """)

        self.assert_controls(check, ("binding.id == 71 ? 37 : 83", "binding.id"),
                             ("{ 83, 37, edited }", "{ 83, 71, edited }"),
                             ("remapped->activation == other_ids", "true"),
                             ("!agrees(*editor, *remapped)", "true"),
                             ("changed.overrides.clear();", ""),
                             ("folded->activation == editor->activation", "true"),
                             ("!images::same_image(editor->image, folded->image)", "true"),
                             ("!agrees(*editor, *folded)", "true"))

    def test_unsupported_component_must_preserve_conflict_and_block_activation(self):
        def check(source):
            require_order(body(source, "inline bool run()"), """
                changed = record;
                changed.overrides.front().target.component = Component{99};
                const auto unsupported = make_authoring_image(changed);
                if (!unsupported) { return check(false, "preserve the unsupported component in the typed image"); }
                const auto conflicted = decode_authoring(*unsupported);
                if (!check(conflicted && conflicted->current().conflicts().size() == 1 &&
                        conflicted->current().conflicts().front().reason == ConflictReason::UnsupportedField &&
                        images::same_ordered_key(conflicted->current().conflicts().front().target, changed.overrides.front().target) &&
                        !conflicted->current().activation_snapshot() && !capture(*conflicted, fixture::default_roles()),
                        "an editable component conflict must block activation")) { return false; }
            """)

        self.assert_controls(check, ("Component{ 99 }", "Component::transform"),
                             ("conflicts().size() == 1", "true"),
                             ("ConflictReason::UnsupportedField", "ConflictReason{}"),
                             ("conflicts().front().target, changed.overrides.front().target",
                              "conflicts().front().target, conflicted->current().conflicts().front().target"),
                             ("!conflicted->current().activation_snapshot()", "true"),
                             ("!capture(*conflicted, fixture::default_roles())", "true"))

    def test_role_injection_changes_only_independent_role_observation(self):
        def check(source):
            run = body(source, "inline bool run()")
            self.assertTrue(run.endswith(compact("""
                auto roles = fixture::default_roles();
                roles.trees.front().override_names.push_back("tree_note");
                const auto extra = reopen(record, roles);
                return check(extra && images::same_image(editor->image, extra->image) && editor->text == extra->text &&
                    editor->activation == extra->activation && fixture::matches(extra->roles, expected.identities, {"tree_note"}) &&
                    !agrees(*editor, *extra), "unchanged document cannot hide an added tree override") &&
                    check(clean(), "repeat the original comparison after all mutations");
            """)))

        self.assert_controls(check, ('override_names.push_back("tree_note");', 'override_names.clear();'),
                             ("reopen(record, roles)", "reopen(record, fixture::default_roles())"),
                             ("images::same_image(editor->image, extra->image)", "true"),
                             ("editor->text == extra->text", "true"),
                             ("editor->activation == extra->activation", "true"),
                             ("fixture::matches(extra->roles, expected.identities, { \"tree_note\" })", "true"),
                             ("!agrees(*editor, *extra)", "true"))


if __name__ == "__main__":
    unittest.main()
