"""Source-only controls for the trusted authoring scene-role writer."""

from pathlib import Path
import re
import unittest


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
METADATA = {
    "AuthoringRecord": ("version", "scene", "revision", "high_water", "bindings", "overrides", "retained"),
    "Scene": ("entry", "instance", "definitions", "roles"),
    "SceneRoles": ("nodes", "trees", "sequences"),
    "Key": ("scene", "path", "object"),
    "SceneNodeBinding": ("key", "identity", "role", "behavior_tree"),
    "SceneTree": ("identity", "root_task", "child_ids", "override_names"),
    "SceneSequence": ("identity", "child_ids", "override_names"),
}


def compact(source):
    source = re.sub(
        r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/',
        lambda match: match[0] if match[0].startswith('"') else "",
        source,
    )
    return re.sub(r"\s+", "", source)


class SceneRoleWriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.writer = (WORLD / "authoring_json_writer.cpp").read_text(encoding="utf-8")
        cls.schema = (WORLD / "documents.h").read_text(encoding="utf-8")
        cls.mapper = (WORLD / "authoring_record.h").read_text(encoding="utf-8")

    def block(self, source, declaration):
        bodies = re.findall(rf"(?ms)^{re.escape(declaration)}\s*\{{(.*?)^\}}", source)
        self.assertEqual(len(bodies), 1, declaration)
        return compact(bodies[0])

    def assert_metadata(self, writer):
        for name, fields in METADATA.items():
            qualified = f"egp::documents::{name}"
            actual = self.block(writer, f"struct glz::meta<{qualified}>")
            members = ",".join(f'"{field}",&T::{field}' for field in fields)
            self.assertEqual(actual, f"usingT={qualified};staticconstexprautovalue=glz::object({members});", name)
        for name in ("SceneTreeId", "SceneSequenceId"):
            qualified = f"egp::documents::{name}"
            self.assertEqual(self.block(writer, f"struct glz::meta<{qualified}>"),
                             f"staticconstexprautovalue=&{qualified}::value;", name)

    def assert_omission(self, writer, schema):
        self.assertEqual(self.block(writer, "struct AuthoringJsonOptions : glz::opts"),
                         "boolescape_control_characters=true;")
        self.assertIn("std::optional<SceneRoles>roles{};", self.block(schema, "struct Scene"))
        self.assertIn("std::optional<SceneTreeId>behavior_tree{};", self.block(schema, "struct SceneNodeBinding"))

    def assert_write_path(self, writer, mapper):
        write = self.block(writer, "std::optional<std::string> write_authoring_json(const documents::AuthoringImage &image)")
        self.assertEqual(write, compact("""
            if (!documents::valid_authoring_envelope(image.version, image.scene)) {
                return std::nullopt;
            }
            const auto record = documents::make_authoring_record(image);
            if (!representable(record) || (record.scene.roles && !representable(*record.scene.roles))) {
                return std::nullopt;
            }
            std::string json;
            if (glz::write<AuthoringJsonOptions{}>(record, json)) {
                return std::nullopt;
            }
            return json;
        """))
        make_record = self.block(mapper, "[[nodiscard]] inline AuthoringRecord make_authoring_record(const AuthoringImage &image)")
        self.assertTrue(make_record.startswith("AuthoringRecordrecord{image.version,image.scene,image.revision,"))
        self.assertNotIn("record.scene", make_record, "copy the authored scene without reshaping role rows")

    def assert_role_traversal(self, writer):
        self.assertEqual(self.block(writer, "bool valid_text(const std::string &text)"),
                         "returnglz::validate_utf8(text.data(),text.size());")
        self.assertEqual(self.block(writer, "bool valid_text_list(const std::vector<std::string> &values)"),
                         "for(constauto&value:values){if(!valid_text(value)){returnfalse;}}returntrue;")
        self.assertEqual(self.block(writer, "bool representable(const documents::SceneRoles &roles)"), compact("""
            for (const auto &node : roles.nodes) {
                if (!valid_text(node.identity) || (node.behavior_tree && !valid_text(node.behavior_tree->value))) {
                    return false;
                }
            }
            for (const auto &tree : roles.trees) {
                if (!valid_text(tree.identity.value) || !valid_text(tree.root_task.value) ||
                    !valid_text_list(tree.child_ids) || !valid_text_list(tree.override_names)) {
                    return false;
                }
            }
            for (const auto &sequence : roles.sequences) {
                if (!valid_text(sequence.identity.value) || !valid_text_list(sequence.child_ids) ||
                    !valid_text_list(sequence.override_names)) {
                    return false;
                }
            }
            return true;
        """))

    def reject_mutations(self, check, source, pairs):
        for original, changed in pairs:
            with self.subTest(original=original, changed=changed):
                self.assertEqual(source.count(original), 1, "mutation must alter one intended source location")
                self.assertNotEqual(original, changed)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, changed, 1))

    def test_explicit_metadata_order_and_typed_links(self):
        self.assert_metadata(self.writer)
        self.reject_mutations(self.assert_metadata, self.writer, (
            ('"definitions", &T::definitions,\n\t\t\t"roles", &T::roles', '"roles", &T::roles, "definitions", &T::definitions'),
            ('"trees", &T::trees,\n\t\t\t"sequences", &T::sequences', '"sequences", &T::sequences, "trees", &T::trees'),
            ('"behavior_tree", &T::behavior_tree', '"behavior_tree", &T::identity'),
            ('"root_task", &T::root_task,', ''),
            ("&egp::documents::SceneSequenceId::value", 'glz::object("value", &egp::documents::SceneSequenceId::value)'),
        ))

    def test_omission_intent_preserves_optional_schema_and_default_options(self):
        self.assert_omission(self.writer, self.schema)
        self.reject_mutations(lambda writer: self.assert_omission(writer, self.schema), self.writer, (
            ("bool escape_control_characters = true;",
             "bool escape_control_characters = true; bool skip_null_members = false;"),
        ))
        self.reject_mutations(lambda schema: self.assert_omission(self.writer, schema), self.schema, (
            ("std::optional<SceneRoles> roles{};", "SceneRoles roles{};"),
            ("std::optional<SceneTreeId> behavior_tree{};", "SceneTreeId behavior_tree{};"),
        ))

    def test_envelope_and_role_validation_gate_emission(self):
        self.assert_write_path(self.writer, self.mapper)
        self.reject_mutations(lambda writer: self.assert_write_path(writer, self.mapper), self.writer, (
            ("!documents::valid_authoring_envelope(image.version, image.scene)", "false"),
            ("documents::make_authoring_record(image)", "documents::make_authoring_record({})"),
            (" || (record.scene.roles && !representable(*record.scene.roles))", ""),
            ("glz::write<AuthoringJsonOptions{}>", "glz::write_json"),
        ))
        self.reject_mutations(lambda mapper: self.assert_write_path(self.writer, mapper), self.mapper, (
            ("image.version, image.scene, image.revision,", "image.version, {}, image.revision,"),
        ))

    def test_all_ordered_role_rows_and_string_lists_are_checked(self):
        self.assert_role_traversal(self.writer)
        self.reject_mutations(self.assert_role_traversal, self.writer, (
            ("for (const auto &node : roles.nodes)", "if (const auto &node = roles.nodes.front(); true)"),
            ("(node.behavior_tree && !valid_text(node.behavior_tree->value))", "false"),
            ("!valid_text(node.identity)", "false"),
            ("!valid_text(tree.identity.value)", "false"),
            ("!valid_text(tree.root_task.value)", "false"),
            ("!valid_text_list(tree.child_ids)", "false"),
            ("!valid_text_list(tree.override_names)", "false"),
            ("for (const auto &sequence : roles.sequences)", "if (const auto &sequence = roles.sequences.front(); true)"),
            ("!valid_text(sequence.identity.value)", "false"),
            ("!valid_text_list(sequence.child_ids)", "false"),
            ("!valid_text_list(sequence.override_names)", "false"),
            ("for (const auto &value : values)", "if (const auto &value = values.front(); true)"),
            ("for (const auto &tree : roles.trees)", "if (const auto &tree = roles.trees.front(); true)"),
        ))


if __name__ == "__main__":
    unittest.main()
