"""Source controls for the trusted role-aware migration fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = Path(__file__).resolve().parents[1] / "native_world/scene_role_migration_cases.h"


def check_fixture(text):
    source = compact(text)
    run = body(source, "inline bool run()")
    require_order(
        run,
        """
        const auto schemas = document_migration_cases::translation_schemas();
        const AuthoredField extension{ document_migration_cases::extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } };
        const AuthoredFields source{ records::player, Component::transform, 1,
            { { Field::local, true, Vec3{ 0, 500, 0 } }, extension } };
        const Vec3 migrated{ 0, 5, 0 };
        const Vec3 pending{ 1, 6, 0 };
        const auto result = apply_document_migration(*history, 1, 19, source, schemas);
        const auto before = encode_authoring(*history);
        if (result.status != DocumentMigrationStatus::Applied || result.failure || !before || before->version != 2 ||
                !records::roles_match(before->scene, {}) || before->retained.size() != 1 ||
                before->retained.front().owner != 19 || before->retained.front().version != 2 ||
                before->retained.front().optional != std::vector<AuthoredField>{ extension } ||
                history->current().explicit_value(records::local) != migrated) {
            return false;
        }
        """,
        """
        World world;
        if (!history->current().publish(world)) {
            return false;
        }
        const auto epoch = world.epoch();
        const auto player = world.find(19);
        const auto game = world.find(71);
        const auto events = world.events();
        const Snapshot rows{ { 19, 71, migrated }, { 71, 0, { 2, 0, 0 } } };
        const auto untouched = [&] {
            return world.epoch() == epoch && world.find(19) == player && world.find(71) == game &&
                    world.alive(player) && world.alive(game) && world.parent(player) == game &&
                    world.snapshot() == rows && world.events() == events;
        };
        """,
        """
        const Property edit{ records::local, migrated, pending };
        const documents::Reparent detach{ records::entry, records::player.object, records::game.object,
            std::nullopt, Preserve::Local };
        const std::vector<Operation> batch{ edit, detach };
        if (!untouched() || !history->commit(2, { edit })) {
            return false;
        }
        const auto redo = encode_authoring(*history);
        if (!redo || history->current().explicit_value(records::local) != pending || !history->undo(3)) {
            return false;
        }
        """,
        """
        const auto unchanged = [&] {
            const auto image = encode_authoring(*history);
            return history->revision() == 4 && history->undo_count() == 1 && history->redo_count() == 1 &&
                    image && images::same_image(*image, *before) && records::roles_match(history->current().scene(), {}) &&
                    history->current().activation_snapshot() == rows && untouched();
        };
        """,
        """
        auto plain = *before;
        plain.version = 1;
        plain.scene.roles.reset();
        auto control = decode_authoring(plain);
        const Snapshot detached{ { 19, 0, pending }, { 71, 0, { 2, 0, 0 } } };
        if (!control || !control->commit(control->revision(), batch) ||
                control->current().activation_snapshot() != detached || !unchanged() ||
                history->commit(4, batch) || !unchanged()) {
            return false;
        }
        """,
        """
        auto mixed = encode_authoring(*control);
        if (!mixed || mixed->version != 1 || mixed->scene.roles || !decode_authoring(*mixed) ||
                mixed->retained.size() != 1 || mixed->retained.front().owner != 19 ||
                mixed->retained.front().version != 2 || mixed->retained.front().optional != before->retained.front().optional) {
            return false;
        }
        mixed->version = before->version;
        mixed->scene.roles = before->scene.roles;
        if (!valid_authoring_envelope(mixed->version, mixed->scene) || decode_authoring(*mixed) || !unchanged()) {
            return false;
        }
        """,
        """
        const Draft invalid(mixed->scene);
        if (invalid.activation_snapshot() || invalid.publish(world) || !unchanged() || !history->redo(4)) {
            return false;
        }
        const auto replayed = encode_authoring(*history);
        return replayed && images::same_image(*replayed, *redo) && history->revision() == 5 &&
                history->undo_count() == 2 && !history->redo_count() && untouched();
        """,
    )
    wrapper = body(source, "inline bool run_scene_role_migration_cases()")
    require_order(
        wrapper,
        'if (!egp::native_world_test::scene_role_migration_cases::run()) {',
        "return false; } return true;",
    )


class SceneRoleMigrationCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = HEADER.read_text(encoding="utf-8")

    def assert_mutations_rejected(self, cases):
        for original, replacement in cases:
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(self.source.count(original), 1, "mutation anchor must be unique")
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check_fixture(self.source.replace(original, replacement, 1))

    def test_actual_fixture_checks_migration_and_rejection(self):
        check_fixture(self.source)

    def test_transform_prefix_and_same_batch_counterpart_are_required(self):
        self.assert_mutations_rejected((
            ("Vec3{ 0, 500, 0 }", "Vec3{ 0, 5, 0 }"),
            ("before->retained.front().optional != std::vector<AuthoredField>{ extension }", "false"),
            ("const Property edit{ records::local, migrated, pending };",
             "const Property edit{ records::local, pending, migrated };"),
            ("std::nullopt, Preserve::Local", "records::game.object, Preserve::Local"),
            ("batch{ edit, detach }", "batch{ detach, edit }"),
            ("!history->commit(2, { edit })", "!history->commit(2, batch)"),
            ("plain.scene.roles.reset();", "// plain.scene.roles.reset();"),
            ("!control->commit(control->revision(), batch)", "!control->commit(control->revision(), { edit })"),
            ("control->current().activation_snapshot() != detached", "false"),
            ("history->commit(4, batch) || !unchanged()", "false || !unchanged()"),
            ("history->commit(4, batch) || !unchanged()", "!history->commit(4, batch) || !unchanged()"),
            ("history->commit(4, batch) || !unchanged()", "history->commit(4, batch)"),
        ))

    def test_history_redo_and_published_world_must_survive(self):
        self.assert_mutations_rejected((
            ("images::same_image(*image, *before)", "true"),
            ("history->redo_count() == 1", "true"),
            ("history->current().activation_snapshot() == rows", "true"),
            ("world.epoch() == epoch", "true"),
            ("world.find(19) == player", "true"),
            ("world.parent(player) == game", "true"),
            ("world.snapshot() == rows", "true"),
            ("world.events() == events", "true"),
            ("|| !unchanged() || !history->redo(4)", "|| !history->redo(4)"),
            ("images::same_image(*replayed, *redo)", "images::same_image(*replayed, *before)"),
            ("!history->redo_count() && untouched()", "!history->redo_count()"),
        ))

    def test_role_invalid_reopen_and_publication_are_independent(self):
        self.assert_mutations_rejected((
            ("!decode_authoring(*mixed) ||", "false ||"),
            ("mixed->retained.front().optional != before->retained.front().optional", "false"),
            ("mixed->scene.roles = before->scene.roles;", "mixed->scene.roles.reset();"),
            ("!valid_authoring_envelope(mixed->version, mixed->scene)", "false"),
            ("|| decode_authoring(*mixed) ||", "|| false ||"),
            ("invalid.activation_snapshot() || invalid.publish(world)", "invalid.activation_snapshot()"),
            ("invalid.activation_snapshot() || invalid.publish(world)", "invalid.publish(world)"),
            ("return false;\n\t}\n\treturn true;", "return true;\n\t}\n\treturn true;"),
        ))


if __name__ == "__main__":
    unittest.main()

