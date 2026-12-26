"""Source controls for the value-owned scene role history fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/scene_role_history_cases.h"


class SceneRoleHistoryCasesTests(unittest.TestCase):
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

    def test_current_state_checks_full_typed_values_and_revisions(self):
        def check(source):
            self.assertEqual(body(source, "inline bool matches("), compact("""
                if (expected.overrides.size() != 1) { return false; }
                const auto image = encode_authoring(history);
                const auto &draft = history.current();
                const Vec3 local = expected.overrides.front().value;
                const Snapshot rows{{19, 71, local}, {71, 0, {2, 0, 0}}};
                return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
                    history.retained_field_limit() == allowance && draft.revision() == expected.revision &&
                    draft.id(records::player) == 19 && draft.id(records::game) == 71 && draft.high_water() == 100 &&
                    draft.explicit_value(records::local) == local && draft.activation_snapshot() == rows &&
                    records::roles_match(draft.scene(), names) && image && image->version == 2 &&
                    records::roles_match(image->scene, names) && images::same_image(*image, expected);
            """))
            require_order(body(source, "inline bool run_scene_role_history_cases()"),
                          "if (!egp::native_world_test::scene_role_history_cases::run()) {",
                          "return false; } return true;")

        self.assert_controls(check, ("history.redo_count() == redo", "true"),
                             ("history.retained_field_limit() == allowance", "true"),
                             ("draft.revision() == expected.revision", "true"),
                             ("draft.id(records::player) == 19", "true"),
                             ("draft.activation_snapshot() == rows", "true"),
                             ("records::roles_match(draft.scene(), names)", "true"),
                             ("images::same_image(*image, expected)", "true"),
                             ("if (!egp::native_world_test::scene_role_history_cases::run())", "if (false)"))

    def test_role_metadata_keeps_existing_opaque_field_threshold(self):
        def check(source):
            require_order(body(source, "inline bool run()"), """
                const auto record = records::author();
                auto base = record ? make_authoring_image(*record) : std::nullopt;
                if (!base || base->version != 2 || !records::roles_match(base->scene, {}) ||
                    base->overrides.size() != 1 || base->overrides.front().value != records::edited ||
                    !base->retained.empty() || !decode_authoring(*base, 0)) { return false; }
                const std::vector<std::string> names{"priority", "note"};
                base->scene.roles->trees.front().override_names = names;
                base->retained.push_back({19, 1, true, budget::left_optional});
                auto plain = *base;
                plain.version = 1;
                plain.scene.roles.reset();
                const auto limit = budget::minimum_budget(plain);
                if (!limit || !*limit || decode_authoring(*base, *limit - 1)) { return false; }
                auto history = decode_authoring(*base, *limit);
                if (!history || !matches(*history, *base, names, *limit, 1, 0, 0)) { return false; }
            """)

        self.assert_controls(check, ("!decode_authoring(*base, 0)", "false"),
                             ("base->retained.push_back({ 19, 1, true, budget::left_optional });", ""),
                             ("plain.scene.roles.reset();", ""),
                             ("budget::minimum_budget(plain)", "budget::minimum_budget(*base)"),
                             ("decode_authoring(*base, *limit - 1)", "false"),
                             ("auto history = decode_authoring(*base, *limit);", "auto history = decode_authoring(*base, *limit + 1);"))

    def test_rejected_edits_preserve_redo_and_the_actual_replay(self):
        def check(source):
            require_order(body(source, "inline bool run()"), """
                const Vec3 edited{1, 5, 0};
                const Vec3 divergent{-2, 6, 1};
                const Property change{records::local, records::edited, edited};
                const Property branch{records::local, records::edited, divergent};
                auto first = *base;
                ++first.revision;
                first.overrides.front().value = edited;
                auto other = first;
                other.overrides.front().value = divergent;
                if (!original || !history->commit(1, {change}) || !matches(*history, first, names, *limit, 2, 1, 0)) {
                    return false;
                }
                const auto retained = encode_authoring(*history);
                if (!retained || !history->undo(2) || !matches(*history, *base, names, *limit, 3, 0, 1)) { return false; }
                if (history->commit(2, {branch}) || !matches(*history, *base, names, *limit, 3, 0, 1) ||
                    history->commit(3, {change, branch}) || !matches(*history, *base, names, *limit, 3, 0, 1) ||
                    !history->redo(3) || !matches(*history, first, names, *limit, 4, 1, 0) ||
                    !history->undo(4) || !matches(*history, *base, names, *limit, 5, 0, 1)) { return false; }
            """)

        self.assert_controls(check, ("history->commit(2, { branch })", "false"),
                             ("history->commit(3, { change, branch })", "history->commit(3, { branch })"),
                             ("history->commit(3, { change, branch }) || !matches(*history, *base, names, *limit, 3, 0, 1)",
                              "history->commit(3, { change, branch })"),
                             ("!history->redo(3)", "false"),
                             ("!history->undo(4)", "false"),
                             ("other.overrides.front().value = divergent;", "other.overrides.front().value = edited;"))

    def test_divergent_value_snapshots_outlive_destroyed_history(self):
        def check(source):
            run = body(source, "inline bool run()")
            require_order(run, "const auto original = encode_authoring(*history);",
                          "const auto retained = encode_authoring(*history);", """
                if (!history->commit(5, {branch}) || !matches(*history, other, names, *limit, 6, 1, 0) ||
                    history->redo(6) || !matches(*history, other, names, *limit, 6, 1, 0) ||
                    history->commit(6, {change}) || !matches(*history, other, names, *limit, 6, 1, 0)) { return false; }
            """)
            self.assertTrue(run.endswith(compact("""
                const auto branched = encode_authoring(*history);
                history.reset();
                const auto reopened = decode_authoring(*retained, *limit);
                return branched && images::same_image(*original, *base) && images::same_image(*retained, first) &&
                    images::same_image(*branched, other) && !images::same_image(*retained, *branched) &&
                    records::roles_match(original->scene, names) && records::roles_match(retained->scene, names) &&
                    records::roles_match(branched->scene, names) && reopened && matches(*reopened, first, names, *limit, 1, 0, 0);
            """)))

        self.assert_controls(check, ("const auto original = encode_authoring(*history);", "const auto original = base;"),
                             ("history->redo(6)", "false"), ("history->commit(6, { change })", "false"),
                             ("history.reset();", ""),
                             ("decode_authoring(*retained, *limit)", "decode_authoring(*branched, *limit)"),
                             ("images::same_image(*retained, first)", "true"),
                             ("images::same_image(*branched, other)", "true"),
                             ("!images::same_image(*retained, *branched)", "true"),
                             ("matches(*reopened, first, names, *limit, 1, 0, 0)", "true"))


if __name__ == "__main__":
    unittest.main()
