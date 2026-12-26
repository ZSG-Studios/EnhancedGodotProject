"""Source-level omission controls for the trusted typed SceneRoles Play fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "scene_role_play_cases.h"
RUN = "inline bool run()"


class SceneRolePlayCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        check(compact(source))
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                changed = compact(source.replace(original, replacement, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_deep_v2_reopen_and_exact_saved_state(self):
        def check(source):
            require_order(body(source, "inline std::optional<AuthoringImage> capture()"), """
                const auto record = records::author();
                if (!record) { return {}; }
                const auto source = records::reopen(*record);
                if (!source || !records::membership(source->current())) { return {}; }
                return encode_authoring(*source);
            """)
            require_order(body(source, RUN), """
                const auto saved = capture();
                if (!saved || saved->version != 2 || !records::roles_match(saved->scene, {})) {
                    return false;
                }
                const auto expected = *saved;
                auto author = decode_authoring(*saved);
            """, """
                if (!author || !author->commit(1, { branch }) || !author->undo(2)) {
                    return false;
                }
                const auto unchanged = [&] {
                    const auto current = encode_authoring(*author);
                    return author->revision() == 3 && author->undo_count() == 0 && author->redo_count() == 1 &&
                        records::membership(author->current()) && records::roles_match(author->current().scene(), {}) &&
                        current && images::same_image(*current, expected) && images::same_image(*saved, expected);
                };
            """)

        self.assert_mutations(
            check,
            ("records::reopen(*record)", "records::reopen(*records::author())"),
            ("return encode_authoring(*source);", "return make_authoring_image(*record);"),
            ("saved->version != 2", "saved->version != 1"),
            ("auto author = decode_authoring(*saved);", "auto author = records::reopen(*records::author());"),
            ("const auto expected = *saved;", "const auto &expected = *saved;"),
            ("!author->undo(2)", "false"),
            ("author->redo_count() == 1", "true"),
            ("records::membership(author->current()) &&", ""),
            ("images::same_image(*current, expected) &&", ""),
            ("images::same_image(*saved, expected);", "true;"),
        )

    def test_unresolved_draft_refuses_activation_and_play(self):
        def check(source):
            require_order(body(source, "inline bool rejects_conflict(PlaySession &play, AuthoringImage image)"),
                          "Object{ 999 }", """
                const Vec3 value{ 8, 9, 10 };
                image.overrides.push_back({ missing, value });
                const auto author = decode_authoring(image);
                if (!author) { return false; }
                const auto &draft = author->current();
                if (draft.conflicts().size() != 1 || draft.conflicts().front().reason != ConflictReason::MissingObject ||
                    !images::same_ordered_key(draft.conflicts().front().target, missing) ||
                    draft.explicit_value(missing) != value || draft.activation_snapshot() ||
                    play.start(*author) || !empty_session(play)) {
                    return false;
                }
                const auto after = encode_authoring(*author);
                return author->revision() == 1 && !author->undo_count() && !author->redo_count() &&
                    after && images::same_image(*after, image);
            """)
            self.assertEqual(body(source, "inline bool empty_session(const PlaySession &play)"), compact("""
                return !play.active() && !play.source_revision() && !play.runtime().epoch() &&
                    play.runtime().snapshot().empty() && play.runtime().find(19) == Handle{} &&
                    play.runtime().find(71) == Handle{};
            """))
            require_order(body(source, RUN), """
                if (!unchanged() || !author->current().spawn(reference) || !empty_session(play) ||
                    !rejects_conflict(play, *saved) || !play.start(*author) || !published()) {
                    return false;
                }
            """)

        self.assert_mutations(
            check,
            ("image.overrides.push_back({ missing, value });", ""),
            ("draft.conflicts().size() != 1 ||", ""),
            ("!images::same_ordered_key(draft.conflicts().front().target, missing) ||", ""),
            ("draft.explicit_value(missing) != value ||", ""),
            ("draft.activation_snapshot() ||", ""),
            ("play.start(*author) || !empty_session(play)", "false || !empty_session(play)"),
            ("!play.source_revision() &&", ""),
            ("!play.runtime().epoch() &&", ""),
            ("play.runtime().snapshot().empty() &&", ""),
            ("after && images::same_image(*after, image)", "after"),
            ("!rejects_conflict(play, *saved) ||", ""),
        )

    def test_play_keeps_stable_rows_and_rejects_foreign_handles(self):
        def check(source):
            require_order(body(source, RUN), """
                World reference;
                const Snapshot rows{ { 19, 71, records::edited }, { 71, 0, { 2, 0, 0 } } };
                PlaySession play;
                auto &runtime = play.runtime();
                const auto published = [&] {
                    return play.active() && play.source_revision() == 3 && runtime.epoch() != reference.epoch() &&
                        runtime.snapshot() == rows && runtime.alive(runtime.find(19)) && runtime.alive(runtime.find(71)) &&
                        !runtime.alive(reference.find(19)) && !reference.alive(runtime.find(71)) &&
                        reference.snapshot() == rows && unchanged();
                };
            """)

        self.assert_mutations(
            check,
            ("{ 19, 71, records::edited }", "{ 19, 0, records::edited }"),
            ("{ 71, 0, { 2, 0, 0 } }", "{ 70, 0, { 2, 0, 0 } }"),
            ("runtime.epoch() != reference.epoch()", "true"),
            ("runtime.alive(runtime.find(19)) &&", ""),
            ("runtime.alive(runtime.find(71)) &&", ""),
            ("!runtime.alive(reference.find(19)) &&", ""),
            ("!reference.alive(runtime.find(71)) &&", ""),
        )

    def test_simulation_diverges_before_cancel_without_an_authoring_edit(self):
        def check(source):
            require_order(body(source, RUN), """
                const auto epoch = runtime.epoch();
                const auto actor = runtime.find(19);
                const auto root = runtime.find(71);
                const Snapshot detached{ { 19, 0, { 2, 4, 0 } } };
                if (!runtime.reparent(actor, {}, Preserve::World) || !runtime.destroy(root) ||
                    runtime.snapshot() != detached || reference.snapshot() != rows || !unchanged() ||
                    !play.cancel(epoch) || !empty_session(play) || runtime.alive(actor) || !unchanged()) {
                    return false;
                }
            """)

        self.assert_mutations(
            check,
            ("!runtime.reparent(actor, {}, Preserve::World) ||", ""),
            ("!runtime.destroy(root) ||", ""),
            ("{ 19, 0, { 2, 4, 0 } }", "{ 19, 0, { 0, 4, 0 } }"),
            ("runtime.snapshot() != detached ||", ""),
            ("reference.snapshot() != rows ||", ""),
            ("!unchanged() ||\n\t\t\t!play.cancel(epoch)", "!play.cancel(epoch)"),
            ("!play.cancel(epoch) ||", ""),
            ("runtime.alive(actor) || !unchanged()", "runtime.alive(actor)"),
        )

    def test_restart_publishes_fresh_epoch_then_cancels_cleanly(self):
        def check(source):
            require_order(body(source, RUN), """
                if (!play.start(*author) || runtime.epoch() == epoch || runtime.alive(actor) || runtime.alive(root) ||
                    play.cancel(epoch) || runtime.destroy(actor) || !published()) {
                    return false;
                }
                const auto second = runtime.find(19);
                return play.cancel(runtime.epoch()) && empty_session(play) && !runtime.alive(second) &&
                    reference.snapshot() == rows && unchanged();
            """)

        self.assert_mutations(
            check,
            ("if (!play.start(*author) ||", "if ("),
            ("runtime.epoch() == epoch ||", ""),
            ("runtime.alive(root) ||", ""),
            ("play.cancel(epoch) || runtime.destroy(actor)", "runtime.destroy(actor)"),
            ("runtime.destroy(actor) || !published()", "!published()"),
            ("runtime.destroy(actor) || !published()", "runtime.destroy(actor)"),
            ("play.cancel(runtime.epoch()) &&", ""),
            ("!runtime.alive(second) &&", ""),
        )

    def test_exported_fixture_propagates_failure(self):
        def check(source):
            wrapper = body(source, "inline bool run_scene_role_play_cases()")
            require_order(wrapper, "if (!egp::native_world_test::scene_role_play_cases::run()) {",
                          "return false; }", "return true;")

        self.assert_mutations(
            check,
            ("if (!egp::native_world_test::scene_role_play_cases::run()) {", "if (false) {"),
            (' mismatch\\n";\n\t\treturn false;', ' mismatch\\n";\n\t\treturn true;'),
        )


if __name__ == "__main__":
    unittest.main()
