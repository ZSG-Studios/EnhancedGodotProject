"""Portable source controls for the typed Signal Recovery scene fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/signal_scene_fixture.h"


class SignalSceneFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                anchor = compact(original)
                self.assertEqual(self.source.count(anchor), 1)
                with self.assertRaises(AssertionError):
                    verify(self.source.replace(anchor, compact(replacement), 1))

    def test_six_ordered_scene_positions_have_an_independent_snapshot(self):
        def verify(source):
            require_order(body(source, "inline std::unique_ptr<History> make_history()"), """
                Scene scene{ entry, instance, {
                    { entry, {
                        { Object{ 1 }, {}, { 0, 0, 0 }, "SignalRecovery" },
                        { Object{ 2 }, {}, { 0, 0, 22 }, "Rover" },
                        { Object{ 3 }, Object{ 1 }, { 0, 0, 22 }, "Landing Pad" },
                        { Object{ 4 }, Object{ 1 }, { -16, 0, 10 }, "West Array" },
                        { Object{ 5 }, Object{ 1 }, { 16, 0, -5 }, "Survey Lab" },
                        { Object{ 6 }, Object{ 1 }, { -12, 0, -22 }, "North Mast" },
                    }, {} },
                }, SceneRoles{ { { root_key, "SignalRecovery", SceneNodeRole::scene_root, {} } }, {}, {} } };
                """,
                "auto draft = Draft::rehydrate(std::move(scene), "
                "{ { root_key, root_id }, { rover_key, rover_id }, { pad_key, pad_id }, "
                "{ relay_keys[0], relay_ids[0] }, { relay_keys[1], relay_ids[1] }, { relay_keys[2], relay_ids[2] } }, {}, 105);",
                "if (!draft) { return {}; } return std::make_unique<History>(std::move(*draft));")
            self.assertEqual(body(source, "inline Snapshot expected_rows()"), compact("""
                return {
                    { 100, 0, { 0, 0, 0 } },
                    { 101, 0, { 0, 0, 22 } },
                    { 102, 100, { 0, 0, 22 } },
                    { 103, 100, { -16, 0, 10 } },
                    { 104, 100, { 16, 0, -5 } },
                    { 105, 100, { -12, 0, -22 } },
                };
            """))
            require_order(source,
                          "StableId root_id = 100, rover_id = 101, pad_id = 102;",
                          "std::array<StableId, 3> relay_ids{ 103, 104, 105 };",
                          "StableId diagnostic_id = relay_ids[1];")

        self.check_mutations(
            verify,
            ('{ Object{ 6 }, Object{ 1 }, { -12, 0, -22 }, "North Mast" },', ""),
            ('{ Object{ 2 }, {}, { 0, 0, 22 }, "Rover" }',
             '{ Object{ 2 }, Object{ 1 }, { 0, 0, 22 }, "Rover" }'),
            ("{ 103, 100, { -16, 0, 10 } }, { 104, 100, { 16, 0, -5 } },",
             "{ 104, 100, { 16, 0, -5 } }, { 103, 100, { -16, 0, 10 } },"),
            ("{ 105, 100, { -12, 0, -22 } },", ""),
            ("{ relay_keys[1], relay_ids[1] }", "{ relay_keys[1], relay_ids[2] }"),
            ("StableId diagnostic_id = relay_ids[1];", "StableId diagnostic_id = relay_ids[0];"),
        )

    def test_role_and_stable_hierarchy_are_observed_on_both_histories(self):
        def verify(source):
            require_order(body(source, "inline bool matches("),
                          "const auto rows = expected_rows();",
                          "draft.activation_snapshot() != rows",
                          "scene.definitions.size() != 1 || !scene.roles || scene.roles->nodes.size() != 1 || "
                          "!scene.roles->trees.empty() || !scene.roles->sequences.empty()) { return false; }",
                          'if (role.role != SceneNodeRole::scene_root || role.identity != "SignalRecovery" || role.behavior_tree || '
                          "role.key.scene != instance || !role.key.path.empty() || role.key.object != Object{ 1 } || "
                          "definition.pin.doc != entry.doc || definition.pin.revision != entry.revision || "
                          "!definition.placements.empty() || definition.nodes.size() != rows.size()) { return false; }",
                          'labels{ "SignalRecovery", "Rover", "Landing Pad", "West Array", "Survey Lab", "North Mast" };',
                          "for (std::size_t i = 0; i < rows.size(); ++i)",
                          "const auto &node = definition.nodes[i]; const auto &row = rows[i];",
                          "const auto member = draft.member(row.id);",
                          "const auto parent = row.parent ? std::optional{ Object{ 1 } } : std::nullopt;",
                          "node.id != key.object || node.label != labels[i] || node.parent != parent || node.local != row.local || "
                          "draft.id(key) != row.id || !member || member->owner != instance || member->cell != cell || "
                          "member->placed_root != (row.parent ? row.parent : row.id) || "
                          "member->order != (row.parent ? i - 2 : i)) { return false; }")

        self.check_mutations(
            verify,
            (" || draft.activation_snapshot() != rows", ""),
            ("scene.roles->nodes.size() != 1", "scene.roles->nodes.empty()"),
            ("role.role != SceneNodeRole::scene_root", "false"),
            (" || node.parent != parent", ""),
            (" || member->placed_root != (row.parent ? row.parent : row.id)", ""),
            (" || member->order != (row.parent ? i - 2 : i)", ""),
        )

    def test_round_trip_releases_source_and_checks_both_binding_tables(self):
        def verify(source):
            self.assertEqual(body(source, "inline std::unique_ptr<History> reopen()"), compact("""
                auto original = make_history();
                if (!original || !matches(*original)) { return {}; }
                const auto image = encode_authoring(*original);
                original.reset();
                if (!image || !exact_bindings(*image)) { return {}; }
                auto restored = decode_authoring(*image);
                if (!restored || !matches(*restored)) { return {}; }
                const auto roundtrip = encode_authoring(*restored);
                if (!roundtrip || !exact_bindings(*roundtrip)) { return {}; }
                return restored;
            """))
            require_order(body(source, "inline bool exact_bindings("),
                          "image.version != 2 || image.revision != 1 || image.high_water != 105 || image.bindings.size() != 6 || "
                          "!image.overrides.empty() || !image.retained.empty()) { return false; }",
                          "const auto &binding = image.bindings[i];",
                          "binding.key.scene != instance || !binding.key.path.empty() || "
                          "binding.key.object != Object{ i + 1 } || binding.id != 100 + i) { return false; }")

        self.check_mutations(
            verify,
            ("original.reset();", ""),
            ("original.reset(); if (!image || !exact_bindings(*image)) { return {}; } "
             "auto restored = decode_authoring(*image);",
             "if (!image || !exact_bindings(*image)) { return {}; } "
             "auto restored = decode_authoring(*image); original.reset();"),
            ("auto restored = decode_authoring(*image);", "auto restored = make_history();"),
            (" || !matches(*restored)", ""),
            ("const auto roundtrip = encode_authoring(*restored);", "const auto roundtrip = image;"),
            (" || !exact_bindings(*roundtrip)", ""),
            ("image.bindings.size() != 6", "image.bindings.empty()"),
            ("const auto &binding = image.bindings[i];", "const auto &binding = image.bindings[0];"),
        )
