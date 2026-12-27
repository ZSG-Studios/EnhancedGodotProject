"""Source checks for the live editor data consumer's A, B and undo observations."""

import json
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED, body, require_order


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "egp-validation/tests/native_world"
CASE = FIXTURES / "editor_data_consumer_cases.h"
ADAPTER = ROOT / "egp-engine/core/egp_world/editor_data_consumer.h"
RAW = r'R"\((.*?)\)"'


def tokens(source):
    # Preserve raw JSON payloads as ordinary quoted tokens for the brace walker.
    def normalize(match):
        if match[0].isspace() or match[0].startswith(("//", "/*")):
            return ""
        return json.dumps(match[1]) if match[1] is not None else match[0]

    lexemes = rf"{RAW}|{QUOTED}|//[^\n]*|/\*[\s\S]*?\*/|\s+"
    return re.sub(lexemes, normalize, source, flags=re.S)


class EditorDataCurrentCasesTests(unittest.TestCase):
    def setUp(self):
        self.source = tokens(CASE.read_text(encoding="utf-8"))
        self.exercise = body(self.source, "inline bool exercise(")

    def rejects(self, source, verify, changes):
        verify(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                original = tokens(before)
                replacement = tokens(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def check_section(self, start, stop, expected, changes):
        source = self.exercise
        if start:
            marker = tokens(start)
            self.assertEqual(source.count(marker), 1)
            source = marker + source.split(marker, 1)[1]
        if stop:
            marker = tokens(stop)
            self.assertEqual(source.count(marker), 1)
            source = source.split(marker, 1)[0]
        wanted = tokens(expected)
        self.rejects(source, lambda changed: self.assertEqual(changed, wanted), changes)

    def test_live_adapter_rechecks_owner_and_encodes_the_current_history(self):
        self.assertIn('#include"core/egp_world/editor_data_consumer.h"', self.source)
        self.assertIn('#include"editor_cook_fixture.h"', self.source)
        source = tokens(ADAPTER.read_text(encoding="utf-8"))
        self.assertIn(tokens("""
            [[nodiscard]] inline std::optional<std::string> serialize_current(
                const EditorDataOwner &owner, const documents::EditorSession &editor)
        """), source)
        expected = tokens("""
            if (owner.observe().status != EditorDataStatus::Ready) { return std::nullopt; }
            const auto image = documents::encode_authoring(editor.history());
            return image ? write_authoring_json(*image) : std::nullopt;
        """)
        self.rejects(body(source, "serialize_current("), lambda changed: self.assertEqual(changed, expected), (
            ("owner.observe().status != EditorDataStatus::Ready", "false"),
            ("documents::encode_authoring(editor.history())", "saved_image"),
            ("write_authoring_json(*image)", "std::string(owner.observe().bytes)"),
        ))
        setup = tokens((FIXTURES / "editor_cook_fixture.h").read_text(encoding="utf-8"))
        require_order(setup, "actor_id = 19, root_id = 71, branch_id = 83",
                      "pose_a{{0,6,0},{2,9,0}}", "pose_b{{0,9,0},{2,12,0}}")
        require_order(body(setup, "make_editor()"),
                      "auto seed = nested::author();",
                      "seed->overrides.push_back({nested::actor_local, pose_a.local});",
                      "const auto reopened = decode_authoring(*seed);",
                      "return std::make_unique<EditorSession>(reopened->current());")

    def test_cold_and_acquired_refuse_before_publish_and_ready_probe_is_stable(self):
        self.check_section(None, "const auto &history = editor->history();", """
            auto editor = fixture::make_editor();
            if (!editor) { return false; }
            data::EditorDataOwner owner;
            const auto hidden = [&](std::uint32_t acquired, std::uint32_t released) {
                const auto probe = owner.observe();
                return probe.status == data::EditorDataStatus::Refused && probe.size == 0 &&
                    probe.acquisitions == acquired && probe.releases == released &&
                    !data::serialize_current(owner, *editor);
            };
            if (!hidden(0, 0) || owner.start() != data::EditorDataStatus::Acquired || !hidden(1, 0) ||
                    owner.finish(data::EditorDataDecision::Publish) != data::EditorDataStatus::Ready) {
                return false;
            }
            const auto original = owner.observe();
            const auto unchanged = [&] {
                const auto probe = owner.observe();
                return probe.status == data::EditorDataStatus::Ready && probe.acquisitions == 1 && probe.releases == 0 &&
                    probe.size == original.size &&
                    std::string_view(probe.bytes, probe.size) == std::string_view(original.bytes, original.size);
            };
            if (original.status != data::EditorDataStatus::Ready || original.acquisitions != 1 ||
                    original.releases != 0 || original.size != 432) { return false; }
        """, (
            ("fixture::make_editor()", "nullptr"),
            ("!hidden(0, 0) ||", ""),
            ("!hidden(1, 0) ||", ""),
            ("owner.start() != data::EditorDataStatus::Acquired ||", ""),
            ("owner.finish(data::EditorDataDecision::Publish) != data::EditorDataStatus::Ready", "false"),
            ("&& !data::serialize_current(owner, *editor)", ""),
            ("probe.acquisitions == acquired && probe.releases == released", "true"),
            ("const auto probe = owner.observe(); return probe.status == data::EditorDataStatus::Ready",
             "const auto probe = original; return probe.status == data::EditorDataStatus::Ready"),
            ("std::string_view(probe.bytes, probe.size) == std::string_view(original.bytes, original.size)", "true"),
        ))

    def test_a_is_independently_encoded_and_checked_before_selection(self):
        self.check_section("const auto &history = editor->history();", "auto expected_b = *a;", """
            const auto &history = editor->history();
            const auto a = documents::encode_authoring(history);
            if (!a || history.revision() != 1 || a->version != 2 || a->revision != 1 || a->high_water != 100 ||
                    history.current().id(nested::root) != fixture::root_id ||
                    history.current().id(nested::unassigned) != fixture::branch_id ||
                    history.current().id(nested::actor) != fixture::actor_id ||
                    history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_a) ||
                    !a->scene.roles || !images::same_roles(*a->scene.roles, nested::authored_roles()) ||
                    a->overrides.size() != 1 || !images::same_ordered_key(a->overrides.front().target, nested::actor_local) ||
                    a->overrides.front().value != fixture::pose_a.local) { return false; }
            const auto text_a = data::serialize_current(owner, *editor);
            if (!text_a || text_a != data::write_authoring_json(*a) || text_a->size() <= sizeof(original.bytes) ||
                    !text_a->starts_with(R"({"version":2,)") || !text_a->contains(R"("child_ids":["right","left"])") ||
                    !text_a->contains(R"("overrides":[{"target":{"key":{"scene":9,"path":[9,3],"object":7},"component":1,"field":1},"value":{"x":0,"y":6,"z":0}}])") ||
                    !unchanged() || !editor->select(history.revision(), fixture::actor_id)) { return false; }
        """, (
            ("|| a->high_water != 100", ""),
            ("history.current().id(nested::unassigned) != fixture::branch_id ||", ""),
            ("!images::same_roles(*a->scene.roles, nested::authored_roles())", "false"),
            ("text_a != data::write_authoring_json(*a) ||", ""),
            ("text_a->size() <= sizeof(original.bytes) ||", ""),
            ('R"("child_ids":["right","left"])"', 'R"("child_ids":["left","right"])"'),
            ('R"("child_ids":["right","left"])"', 'R"("child_ids": ["right","left"])"'),
            ("editor->select(history.revision(), fixture::actor_id)", "editor->select(history.revision(), fixture::root_id)"),
        ))

    def test_b_oracle_precedes_real_edit_and_cannot_supply_the_observed_result(self):
        self.check_section("auto expected_b = *a;", "const auto restored = documents::encode_authoring(history);", """
            auto expected_b = *a;
            expected_b.revision = 2;
            expected_b.overrides.front().value = fixture::pose_b.local;
            expected = data::write_authoring_json(expected_b);
            const auto selected = fixture::selected_actor(*editor, fixture::pose_a);
            if (!expected || !selected || !editor->set_local(selected->token, fixture::pose_b.local) ||
                    history.revision() != 2 || history.undo_count() != 1 || history.redo_count() != 0 ||
                    history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_b)) { return false; }
            const auto b = documents::encode_authoring(history);
            retained = data::serialize_current(owner, *editor);
            if (!b || !images::same_image(*b, expected_b) || !retained || retained != expected || retained == text_a ||
                    retained->size() <= sizeof(original.bytes) || !retained->starts_with(R"({"version":2,)") ||
                    !retained->contains(R"("child_ids":["right","left"])") ||
                    !retained->contains(R"("overrides":[{"target":{"key":{"scene":9,"path":[9,3],"object":7},"component":1,"field":1},"value":{"x":0,"y":9,"z":0}}])") ||
                    !unchanged() || !editor->undo(2)) { return false; }
        """, (
            ("auto expected_b = *a;", "auto &expected_b = *a;"),
            ("expected_b.revision = 2;", ""),
            ("expected_b.overrides.front().value = fixture::pose_b.local;", ""),
            ("expected = data::write_authoring_json(expected_b);", "expected = data::serialize_current(owner, *editor);"),
            ("!editor->set_local(selected->token, fixture::pose_b.local)", "false"),
            ("selected->token, fixture::pose_b.local", "selected->token, fixture::pose_a.local"),
            ("retained = data::serialize_current(owner, *editor);", "retained = expected;"),
            ("!images::same_image(*b, expected_b) ||", ""),
            ("retained == text_a ||", ""),
            ("!editor->undo(2)", "false"),
            ("!unchanged() || !editor->undo(2)", "!editor->undo(2) || !unchanged()"),
        ))

    def test_undo_reserializes_a_and_the_owned_b_survives_both_owners(self):
        self.check_section("const auto restored = documents::encode_authoring(history);", None, """
            const auto restored = documents::encode_authoring(history);
            const auto again = data::serialize_current(owner, *editor);
            if (history.revision() != 3 || history.undo_count() != 0 || history.redo_count() != 1 ||
                    history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_a) ||
                    !restored || !images::same_image(*restored, *a) || again != text_a || again == retained || !unchanged()) {
                return false;
            }
            owner.stop();
            return hidden(1, 1) && retained == expected;
        """, (
            ("const auto again = data::serialize_current(owner, *editor);", "const auto again = text_a;"),
            ("history.revision() != 3", "history.revision() != 2"),
            ("history.redo_count() != 1 ||", ""),
            ("!images::same_image(*restored, *a) ||", ""),
            ("|| again == retained", ""),
            ("|| !unchanged()", ""),
            ("owner.stop();", ""),
            ("hidden(1, 1) &&", ""),
            ("owner.stop();", "return true; owner.stop();"),
        ))
        wrapper = body(self.source, "inline bool run_editor_data_consumer_cases()")
        expected = tokens("""
            std::optional<std::string> retained, expected;
            return egp::native_world_test::editor_data_consumer_cases::exercise(retained, expected) &&
                retained && retained == expected;
        """)
        self.rejects(wrapper, lambda changed: self.assertEqual(changed, expected), (
            ("&& retained && retained == expected", ""),
            ("retained == expected", "retained == retained"),
            ("return egp::native_world_test::editor_data_consumer_cases::exercise", "return true || egp::native_world_test::editor_data_consumer_cases::exercise"),
        ))


if __name__ == "__main__":
    unittest.main()
