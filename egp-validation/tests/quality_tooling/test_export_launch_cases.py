"""Portable source controls for the retained export launch fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
LAUNCH = NATIVE / "export_launch_cases.h"
ENTRY = NATIVE / "scene_export_entry_cases.h"


class ExportLaunchCasesTests(unittest.TestCase):
    def assert_controls(self, path, check, *mutations):
        source = path.read_text(encoding="utf-8")
        check(compact(source))
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                self.assertEqual(source.count(original), 1)
                changed = compact(source.replace(original, replacement, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_editor_exports_owned_values_from_the_same_draft_revision(self):
        def check(source):
            self.assertEqual(body(source, "struct SavedEdit"), compact("""
                AuthoringImage image;
                std::size_t field_limit = 0;
            """))
            export = body(source, "inline std::optional<SceneExportEntry> export_edit(")
            self.assertTrue(export.startswith(compact("auto editor = fixture::make_editor();")))
            require_order(export,
                          "const auto b = pick_and_export_entry(*editor, frame, ray, current);",
                          "b->get()->draft_revision != frame->draft_revision",
                          """
                          if (saved) {
                              auto image = encode_authoring(editor->history());
                              if (!image || image->revision != b->get()->draft_revision) {
                                  return {};
                              }
                              *saved = { std::move(*image), editor->history().retained_field_limit() };
                          }
                          return *b;
                          """)

        self.assert_controls(ENTRY, check,
                             ("AuthoringImage image;", "const AuthoringImage &image;"),
                             ("auto editor = fixture::make_editor();", "static auto editor = fixture::make_editor();"),
                             ("image->revision != b->get()->draft_revision", "false"),
                             ("return *b;", "return *a;"))

    def test_play_reopens_values_and_rejects_the_distinct_recook(self):
        def check(source):
            self.assertEqual(body(source, "struct Comparison"), compact("""
                SceneExportEntry entry;
                Snapshot initial;
                Handle play_actor;
            """))
            play = body(source, "inline std::optional<Comparison> compare_play()")
            require_order(play, """
                entries::SavedEdit saved;
                const auto entry = entries::export_edit(&saved);
                if (!entry || !entries::rows_match(*entry, "same") || saved.image.version != 2) {
                    return {};
                }
                const auto history = decode_authoring(saved.image, saved.field_limit);
                if (!history || history->current().explicit_value(nested::actor_local) != fixture::pose_b.local) {
                    return {};
                }
            """, """
                const auto &roles = history->current().scene().roles;
                const auto &issued = entry->get()->product;
                const auto other = cook_entry(*history, entries::request(*history));
                if (!roles || !entry->matches(issued, *roles) || !other ||
                        !fixture::matches_product(*other, fixture::pose_b) ||
                        other->get() == issued.get() || entry->matches(*other, *roles)) {
                    return {};
                }
            """, """
                PlaySession play;
                if (!play.start(*history) || play.source_revision() != history->revision()) {
                    return {};
                }
                auto &runtime = play.runtime();
                const auto initial = runtime.snapshot();
            """)
            self.assertTrue(play.endswith(compact("return Comparison{ *entry, initial, actor };")))

        self.assert_controls(LAUNCH, check,
                             ("Snapshot initial;", "const Snapshot &initial;"),
                             ("decode_authoring(saved.image, saved.field_limit)", "decode_authoring(saved.image)"),
                             ("entry->matches(*other, *roles)", "false"),
                             ("play.start(*history)", "play.start(issued)"),
                             ("const auto initial = runtime.snapshot();", "const auto initial = issued.get()->scene;"))

    def test_play_removal_cancel_and_image_round_trip(self):
        def check(source):
            require_order(body(source, "inline std::optional<Comparison> compare_play()"), """
                const auto actor = runtime.find(fixture::actor_id);
                const auto root = runtime.find(fixture::root_id);
                const auto branch = runtime.find(fixture::branch_id);
                if (initial != fixture::expected_rows(fixture::pose_b) || !runtime.alive(actor) ||
                        !runtime.destroy(actor) || runtime.alive(actor) || runtime.snapshot().size() != 2 ||
                        !runtime.alive(root) || !runtime.alive(branch) || !play.cancel(actor.epoch) ||
                        play.active() || runtime.alive(root) || runtime.alive(branch)) {
                    return {};
                }
                const auto after = encode_authoring(*history);
                if (!after || !authoring_image_cases::same_image(saved.image, *after)) {
                    return {};
                }
            """)

        self.assert_controls(LAUNCH, check,
                             ("!runtime.destroy(actor)", "false"),
                             ("|| runtime.alive(actor) ||", "|| false ||"),
                             ("runtime.snapshot().size() != 2", "runtime.snapshot().size() != 3"),
                             ("!runtime.alive(branch) || !play.cancel", "false || !play.cancel"),
                             ("play.cancel(actor.epoch)", "play.cancel(root.epoch + 1)"),
                             ("play.active() || runtime.alive(root) || runtime.alive(branch)", "play.active()"),
                             ("!authoring_image_cases::same_image(saved.image, *after)", "false"))

    def test_standalone_launches_the_original_then_releases_and_stops(self):
        def check(source):
            run = body(source, "inline bool run()")
            self.assertTrue(run.startswith(compact("Standalone fresh; Handle live; {")))
            self.assertEqual(body(run, "Standalone fresh; Handle live;"), compact("""
                const auto comparison = compare_play();
                if (!comparison) {
                    return false;
                }
                const auto &issued = comparison->entry.get()->product;
                if (!fresh.start_cooked(issued, RuntimeConfig{}) || fresh.cooked_scene() != issued.get() ||
                        !editor_cook_cases::at_tick_zero(fresh) || !fresh.world() ||
                        fresh.world()->snapshot() != comparison->initial ||
                        !editor_cook_cases::matches_launch(fresh, fixture::pose_b)) {
                    return false;
                }
                live = fresh.world()->find(fixture::actor_id);
                if (live.epoch == comparison->play_actor.epoch || fresh.world()->alive(comparison->play_actor)) {
                    return false;
                }
            """))
            self.assertTrue(run.endswith(compact("""
                }
                if (!editor_cook_cases::matches_launch(fresh, fixture::pose_b) || !fresh.world()->alive(live)) {
                    return false;
                }
                fresh.stop();
                return !fresh.running() && !fresh.world() && !fresh.outcome() && !fresh.cooked_scene() &&
                        !fresh.role(fixture::actor_id);
            """)))

        self.assert_controls(LAUNCH, check,
                             ("const auto comparison = compare_play();", "static const auto comparison = compare_play();"),
                             ("fresh.start_cooked(issued, RuntimeConfig{})", "fresh.start_cooked(recooked, RuntimeConfig{})"),
                             ("fresh.cooked_scene() != issued.get()", "false"),
                             ("!editor_cook_cases::at_tick_zero(fresh)", "false"),
                             ("fresh.world()->snapshot() != comparison->initial", "false"),
                             ("live.epoch == comparison->play_actor.epoch", "false"),
                             ("fresh.world()->alive(comparison->play_actor)", "false"),
                             ("|| !fresh.world()->alive(live)", ""),
                             ("fresh.stop();", ""),
                             ("&& !fresh.cooked_scene()", ""),
                             ("!fresh.role(fixture::actor_id)", "true"))

    def test_public_suite_propagates_failure(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_export_launch_cases()"), compact(r"""
                if (!egp::native_world_test::export_launch_cases::run()) {
                    std::cerr << "native_world export launch: reopened Play or retained entry mismatch\n";
                    return false;
                }
                return true;
            """))

        self.assert_controls(LAUNCH, check,
                             ("!egp::native_world_test::export_launch_cases::run()", "false"),
                             ('mismatch\\n";\n\t\treturn false;', 'mismatch\\n";\n\t\treturn true;'))


if __name__ == "__main__":
    unittest.main()
