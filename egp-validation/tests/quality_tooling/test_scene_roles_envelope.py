"""Source checks for the trusted, typed SceneRoles schema and envelope."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class SceneRolesEnvelopeTests(unittest.TestCase):
    def assert_controls(self, name, check, *mutations):
        source = (WORLD / name).read_text(encoding="utf-8")
        check(compact(source))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_roles_have_owned_ordered_values(self):
        def check(source):
            require_order(source, "namespace egp::documents {",
                          "enum class SceneNodeRole : std::uint32_t { unknown = 0, scene_root = 1, behavior_player = 2 };")
            for kind in ("SceneTreeId", "SceneSequenceId"):
                self.assertEqual(body(source, f"struct {kind}"), compact(f"""
                    std::string value;
                    bool operator==(const {kind} &other) const {{ return value == other.value; }}
                """))
            aggregates = {
                "SceneNodeBinding": """
                    Key key{};
                    std::string identity;
                    SceneNodeRole role = SceneNodeRole::unknown;
                    std::optional<SceneTreeId> behavior_tree{};
                """,
                "SceneTree": """
                    SceneTreeId identity;
                    SceneSequenceId root_task;
                    std::vector<std::string> child_ids;
                    std::vector<std::string> override_names;
                """,
                "SceneSequence": """
                    SceneSequenceId identity;
                    std::vector<std::string> child_ids;
                    std::vector<std::string> override_names;
                """,
                "SceneRoles": """
                    std::vector<SceneNodeBinding> nodes;
                    std::vector<SceneTree> trees;
                    std::vector<SceneSequence> sequences;
                """,
                "Scene": """
                    Pin entry;
                    Instance instance;
                    std::vector<Definition> definitions;
                    std::optional<SceneRoles> roles{};
                """,
            }
            for name, expected in aggregates.items():
                start = source.find(f"struct{name}{{")
                self.assertGreaterEqual(start, 0, name)
                self.assertEqual(body(source[start:], f"struct {name}"), compact(expected), name)

        self.assert_controls("documents.h", check,
                             ("behavior_player = 2", "behavior_player = 3"),
                             ("struct SceneTreeId {\n\tstd::string value;", "struct SceneTreeId {\n\tstd::string_view value;"),
                             ("const SceneSequenceId &other) const { return value == other.value;",
                              "const SceneSequenceId &other) const { return this == &other;"),
                             ("struct SceneNodeBinding {\n\tKey key{};", "struct SceneNodeBinding {\n\tObject key{};"),
                             ("std::optional<SceneTreeId> behavior_tree{};", "std::optional<SceneSequenceId> behavior_tree{};"),
                             ("SceneSequenceId root_task;", "SceneTreeId root_task;"),
                             ("std::vector<SceneTree> trees;", "std::set<SceneTree> trees;"),
                             ("std::optional<SceneRoles> roles{};", "std::optional<SceneRoles> roles{SceneRoles{}};"))

    def test_version_pairing_is_exact_and_checks_node_membership(self):
        def check(source):
            self.assertEqual(body(source, "inline bool valid_authoring_envelope(std::uint32_t version, const Scene &scene)"),
                             compact("return scene.roles ? version == 2 && !scene.roles->nodes.empty() : version == 1;"))

        self.assert_controls("authoring_image.h", check,
                             (": version == 1;", ": version == 1 || version == 2;"),
                             ("version == 2 &&", "(version == 1 || version == 2) &&"),
                             ("version == 2 &&", "version >= 2 &&"),
                             (": version == 1;", ": version != 2;"),
                             ("!scene.roles->nodes.empty()", "true"),
                             ("!scene.roles->nodes.empty()", "!scene.roles->trees.empty()"),
                             ("!scene.roles->nodes.empty()", "!scene.roles->nodes.empty() && !scene.roles->sequences.empty()"))

    def test_image_projection_and_reconstruction_preserve_roles(self):
        def check(source):
            require_order(body(source, "struct AuthoringImage"),
                          "std::uint32_t version = 1;", "Scene scene{};")
            project = body(source, "AuthoringImage::project(const Checkpoint &saved)")
            self.assertTrue(project.startswith(compact("""
                AuthoringImage image;
                image.version = saved.scene.roles ? 2u : 1u;
                if (!valid_authoring_envelope(image.version, saved.scene)) { return std::nullopt; }
                image.scene = saved.scene;
                image.revision = saved.revision;
                image.high_water = saved.high_water;
            """)))
            self.assertEqual(project.count("image.scene"), 1)
            reconstruct = body(source, "AuthoringImage::reconstruct(std::size_t field_budget) const")
            self.assertTrue(reconstruct.startswith(compact("""
                if (!valid_authoring_envelope(version, scene) || !revision) { return {}; }
                Checkpoint saved(scene);
                saved.revision = revision;
                saved.high_water = high_water;
            """)))
            self.assertNotIn("saved.scene", reconstruct)
            require_order(body(source, "inline std::optional<AuthoringImage> encode_authoring("),
                          "const auto saved = source.save_authoring();", "return AuthoringImage::project(*saved);")
            self.assertEqual(body(source, "inline std::unique_ptr<History> decode_authoring("), compact("""
                const auto saved = image.reconstruct(field_budget);
                return saved ? History::reopen_authoring(*saved, field_budget) : nullptr;
            """))

        self.assert_controls("authoring_image.h", check,
                             ("saved.scene.roles ? 2u : 1u", "1u"),
                             ("!valid_authoring_envelope(image.version, saved.scene)", "false"),
                             ("image.scene = saved.scene;", "image.scene = Scene{saved.scene.entry, saved.scene.instance, saved.scene.definitions};"),
                             ("image.scene = saved.scene;", "image.scene = saved.scene; image.scene.roles.reset();"),
                             ("!valid_authoring_envelope(version, scene) || !revision", "!revision"),
                             ("Checkpoint saved(scene);", "Checkpoint saved(Scene{});"),
                             ("Checkpoint saved(scene);", "Checkpoint saved(scene); saved.scene.roles.reset();"),
                             ("History::reopen_authoring(*saved, field_budget)", "std::make_unique<History>()"))

    def test_record_preserves_value_and_rejects_mismatch_before_conversion(self):
        def check(source):
            record = body(source, "struct AuthoringRecord")
            require_order(record, "std::uint32_t version;", "Scene scene;")
            forward = body(source, "inline AuthoringRecord make_authoring_record(")
            self.assertTrue(forward.startswith(compact("""
                AuthoringRecord record{ image.version, image.scene, image.revision, image.high_water,
                    image.bindings, image.overrides, {} };
            """)))
            self.assertNotIn("record.scene", forward)
            self.assertNotIn("record.version", forward)
            self.assertNotIn("valid_authoring_envelope(", forward)
            self.assertTrue(forward.endswith("returnrecord;"))
            reverse = body(source, "inline std::optional<AuthoringImage> make_authoring_image(")
            self.assertTrue(reverse.startswith(compact("""
                if (!valid_authoring_envelope(record.version, record.scene)) { return std::nullopt; }
                for (const auto &group : record.retained) {
            """)))
            require_order(reverse, """
                AuthoringImage image;
                image.version = record.version;
                image.scene = record.scene;
                image.revision = record.revision;
                image.high_water = record.high_water;
            """, "return image;")
            self.assertEqual(reverse.count("image.scene"), 1)
            self.assertEqual(reverse.count("image.version"), 1)

        self.assert_controls("authoring_record.h", check,
                             ("Scene scene;", "const Scene &scene;"),
                             ("image.version, image.scene,", "1u, image.scene,"),
                             ("image.version, image.scene,", "image.version, Scene{},"),
                             ("return record;", "record.scene.roles.reset(); return record;"),
                             ("!valid_authoring_envelope(record.version, record.scene)", "false"),
                             ("image.version = record.version;", "image.version = record.scene.roles ? 2u : 1u;"),
                             ("image.scene = record.scene;", "image.scene = Scene{};"),
                             ("return image;", "image.scene.roles.reset(); return image;"))


if __name__ == "__main__":
    unittest.main()
