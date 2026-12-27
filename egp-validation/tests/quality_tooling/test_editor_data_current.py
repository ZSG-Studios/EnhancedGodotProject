"""Source controls for serializing the live editor's current authoring state."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"


class EditorDataCurrentTests(unittest.TestCase):
    @staticmethod
    def read(name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_consumer_probes_each_call_and_only_ready_reaches_encoding(self):
        def verify(source):
            self.assertEqual(source, compact("""
                #pragma once
                #include "authoring_image.h"
                #include "authoring_json_writer.h"
                #include "editor_data_owner.h"
                #include "editor_session.h"
                #include <optional>
                #include <string>
                namespace egp::data {
                    [[nodiscard]] inline std::optional<std::string> serialize_current(
                            const EditorDataOwner &owner, const documents::EditorSession &editor) {
                        if (owner.observe().status != EditorDataStatus::Ready) { return std::nullopt; }
                        const auto image = documents::encode_authoring(editor.history());
                        return image ? write_authoring_json(*image) : std::nullopt;
                    }
                }
            """))

        self.check_mutations(
            self.read("editor_data_consumer.h"), verify,
            ("if (owner.observe().status != EditorDataStatus::Ready) { return std::nullopt; }", ""),
            ("owner.observe().status != EditorDataStatus::Ready", "owner.observe().status == EditorDataStatus::Refused"),
            ("owner.observe().status != EditorDataStatus::Ready", "owner.observe().status == EditorDataStatus::Acquired"),
            ("owner.observe().status != EditorDataStatus::Ready", "owner.observe().status == EditorDataStatus::Failed"),
            ("if (owner.observe().status", "static const auto status = owner.observe().status; if (status"),
            ("const auto image = documents::encode_authoring(editor.history());",
             "static const auto image = documents::encode_authoring(editor.history());"),
            ("if (owner.observe().status != EditorDataStatus::Ready) { return std::nullopt; } "
             "const auto image = documents::encode_authoring(editor.history());",
             "const auto image = documents::encode_authoring(editor.history()); "
             "if (owner.observe().status != EditorDataStatus::Ready) { return std::nullopt; }"),
            ("if (owner.observe().status", "static const auto *retained = &editor; if (owner.observe().status"),
            ("documents::encode_authoring(editor.history())", "documents::encode_authoring(startup.history())"),
            ("return image ? write_authoring_json(*image) : std::nullopt;",
             "return std::string(owner.observe().bytes);"),
            ("return image ? write_authoring_json(*image) : std::nullopt;",
             "return image ? write_authoring_json(*image) : std::optional<std::string>{std::string{}};"),
            ("return image ? write_authoring_json(*image) : std::nullopt;",
             "return image ? write_authoring_json(*image).value_or(std::string{}) : std::nullopt;"),
            ("std::optional<std::string> serialize_current", "std::optional<std::string_view> serialize_current"),
        )

    def test_owner_probe_only_reports_ready_when_currently_published(self):
        def verify_observation(source):
            require_order(
                source,
                "EditorDataObservation result;",
                "if (phase == EditorDataStatus::Ready) { const auto &text = *impl->document;",
                "std::memcpy(result.bytes, text.data(), text.size()); result.status = phase; }",
                "return result;",
            )

        def verify_default(source):
            require_order(source, "EditorDataStatus status = EditorDataStatus::Refused;")

        owner = self.read("editor_data_owner.cpp")
        require_order(
            body(owner, "EditorDataStatus EditorDataOwner::finish("),
            "if (phase != EditorDataStatus::Acquired) { return EditorDataStatus::Refused; }",
            "if (decision != EditorDataDecision::Publish) { stop(); return EditorDataStatus::Failed; }",
            "phase = EditorDataStatus::Ready;",
        )
        require_order(body(owner, "void EditorDataOwner::stop()"), "phase = EditorDataStatus::Refused;", "delete impl;")
        self.check_mutations(
            body(owner, "EditorDataObservation EditorDataOwner::observe()"), verify_observation,
            ("phase == EditorDataStatus::Ready", "phase == EditorDataStatus::Acquired"),
            ("result.status = phase;", ""),
        )
        self.check_mutations(
            body(self.read("editor_data_owner.h"), "struct EditorDataObservation"), verify_default,
            ("EditorDataStatus status = EditorDataStatus::Refused;", "EditorDataStatus status = EditorDataStatus::Ready;"),
        )

    def test_encoder_projects_the_session_history_and_writer_returns_owned_bytes(self):
        self.assertEqual(
            body(self.read("editor_session.h"), "const History &history() const"), compact("return author;")
        )
        self.assertEqual(
            body(self.read("authoring_image.h"), "inline std::optional<AuthoringImage> encode_authoring("),
            compact("""
                const auto saved = source.save_authoring();
                if (!saved) { return {}; }
                return AuthoringImage::project(*saved);
            """),
        )

        def verify_writer(source):
            self.assertEqual(source, compact("""
                if (!documents::valid_authoring_envelope(image.version, image.scene)) { return std::nullopt; }
                const auto record = documents::make_authoring_record(image);
                if (!representable(record) || (record.scene.roles && !representable(*record.scene.roles))) {
                    return std::nullopt;
                }
                std::string json;
                if (glz::write<AuthoringJsonOptions{}>(record, json)) { return std::nullopt; }
                return json;
            """))

        self.check_mutations(
            body(self.read("authoring_json_writer.cpp"), "std::optional<std::string> write_authoring_json("),
            verify_writer,
            ("std::string json;", "static std::string json;"),
            ("if (glz::write<AuthoringJsonOptions{}>(record, json)) { return std::nullopt; }",
             "glz::write<AuthoringJsonOptions{}>(record, json);"),
        )


if __name__ == "__main__":
    unittest.main()
