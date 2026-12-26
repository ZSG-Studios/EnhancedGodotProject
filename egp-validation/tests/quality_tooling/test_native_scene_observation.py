"""Trusted source and synthetic observation checks for native scene export."""

from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
CONTINUITY = ROOT / "egp-validation/tests/continuity"
BASELINE = "83e2c76c19d00b7154dda4cd055423f051367cf4"
FIXTURE = "egp-validation/addon-scene-export-check"
BLOBS = {
    "main.tscn": "670d8c515048cb8c95933b35776c53e95aad39b5",
    "project.godot": "5103cd27ff085896145ac0a2d1e9fc8082ab224f",
    "export_presets.cfg": "0828678c701cf9ddabd99f83987a853e9fb73224",
    "run.py": "1141d56be64d2f99492e03d8cda5a146454ae5ab",
}


def git(*args):
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args],
        capture_output=True, check=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    ).stdout.decode("utf-8")


def baseline_file(name):
    return git("cat-file", "blob", f"{BASELINE}:{FIXTURE}/{name}")


class NativeSceneSourceTests(unittest.TestCase):
    def test_committed_fixture_blob_ids_match_the_specification(self):
        spec = git("cat-file", "blob", "HEAD:egp-validation/tests/continuity/native-scene-export.md")
        self.assertIn("r0-successor.export-native-scene", spec)
        for name, oid in BLOBS.items():
            with self.subTest(name=name):
                self.assertEqual(git("rev-parse", f"{BASELINE}:{FIXTURE}/{name}").strip(), oid)
                self.assertIn(oid, spec)

    def test_scene_pins_exact_hierarchy_and_embedded_empty_sequence(self):
        self.assertEqual(baseline_file("main.tscn").splitlines(), [
            '[gd_scene format=3]',
            '',
            '[sub_resource type="BTSequence" id="seq"]',
            '',
            '[sub_resource type="BehaviorTree" id="tree"]',
            'root_task = SubResource("seq")',
            '',
            '[node name="Game" type="Node"]',
            '',
            '[node name="Player" type="BTPlayer" parent="."]',
            'behavior_tree = SubResource("tree")',
        ])
        project = baseline_file("project.godot").splitlines()
        self.assertIn('config/name="AddonSceneExportCheck"', project)
        self.assertIn('run/main_scene="res://main.tscn"', project)

    def test_original_target_and_harness_anchors_are_source_only(self):
        presets = baseline_file("export_presets.cfg").splitlines()
        self.assertEqual([line for line in presets if line.startswith("platform=")],
                         ['platform="Linux"', 'platform="Windows Desktop"'])
        self.assertEqual(presets.count('binary_format/architecture="x86_64"'), 2)
        harness = baseline_file("run.py")
        self.assertIn('for mode in ("debug", "release")', harness)
        self.assertIn('(project / "main.tscn").read_bytes() != (HERE / "main.tscn").read_bytes()', harness)
        self.assertIn('[executable, "--headless", "--quit-after", "120"]', harness)


@unittest.skipUnless((CONTINUITY / "native_scene_observation.py").is_file(),
                     "G3 native scene comparison has not landed")
class NativeSceneComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, "path", [str(CONTINUITY), *sys.path]):
            import native_scene_observation as adapter
        cls.adapter = adapter

    def setUp(self):
        a = self.adapter
        self.game = a.NodeObservation("Game", "Game", a.NodeRole.SCENE_ROOT)
        self.player = a.NodeObservation(
            "Player", "Player", a.NodeRole.BEHAVIOR_PLAYER, "Game", "tree",
        )
        self.tree = a.ResourceObservation("tree", a.ResourceRole.BEHAVIOR_TREE, "seq")
        self.sequence = a.ResourceObservation("seq", a.ResourceRole.SEQUENCE)
        self.scene = a.SceneObservation((self.game, self.player), (self.tree, self.sequence))

    def assert_comparison(self, scene, *issues, **kwargs):
        result = self.adapter.compare_scene(scene, **kwargs)
        self.assertEqual(result.runtime_status, "runtime-pending")
        self.assertEqual(result.matches, not issues)
        self.assertCountEqual([(issue.code, issue.identity) for issue in result.issues], issues)
        self.assertEqual(result, self.adapter.compare_scene(scene, **kwargs))

    def test_nominal_scene_matches_with_runtime_still_pending(self):
        self.assert_comparison(self.scene)

    def test_missing_player_is_reported(self):
        self.assert_comparison(
            replace(self.scene, nodes=(self.game,)), ("missing-node", "Player"),
        )

    def test_player_parent_must_resolve_to_game(self):
        for parent in (None, "Player", "other"):
            with self.subTest(parent=parent):
                self.assert_comparison(
                    replace(self.scene, nodes=(self.game, replace(self.player, parent_id=parent))),
                    ("wrong-parent", "Player"),
                )

    def test_duplicate_identities_cannot_supply_required_records(self):
        self.assert_comparison(
            replace(self.scene, nodes=(*self.scene.nodes, self.player)),
            ("duplicate-identity", "Player"), ("missing-node", "Player"),
        )
        self.assert_comparison(
            replace(self.scene, resources=(*self.scene.resources, replace(self.tree, identity="Player"))),
            ("duplicate-identity", "Player"), ("missing-node", "Player"),
        )

    def test_player_behavior_tree_link_must_resolve_to_expected_tree(self):
        for target in (None, "seq", "different-tree"):
            with self.subTest(target=target):
                self.assert_comparison(
                    replace(self.scene, nodes=(self.game, replace(self.player, behavior_tree_id=target))),
                    ("wrong-behavior-link", "Player"),
                )
        self.assert_comparison(
            replace(self.scene, resources=(self.sequence,)),
            ("wrong-behavior-link", "Player"), ("missing-resource", "tree"),
        )

    def test_tree_root_task_must_resolve_to_expected_sequence(self):
        self.assert_comparison(
            replace(self.scene, resources=(replace(self.tree, root_task_id="tree"), self.sequence)),
            ("wrong-root-task-link", "tree"),
        )
        self.assert_comparison(
            replace(self.scene, resources=(self.tree,)),
            ("wrong-root-task-link", "tree"), ("missing-resource", "seq"),
        )

    def test_sequence_role_and_empty_authored_content_are_required(self):
        self.assert_comparison(
            replace(self.scene, resources=(
                self.tree, replace(self.sequence, role=self.adapter.ResourceRole.BEHAVIOR_TREE),
            )),
            ("wrong-resource-role", "seq"),
        )
        for fields in ({"child_ids": ("extra-task",)}, {"override_names": ("speed",)},
                       {"root_task_id": "tree"}):
            with self.subTest(fields=fields):
                self.assert_comparison(
                    replace(self.scene, resources=(self.tree, replace(self.sequence, **fields))),
                    ("nonempty-sequence", "seq"),
                )

    def test_extra_authored_child_is_reported(self):
        extra = replace(self.player, identity="Other", name="Other")
        self.assert_comparison(
            replace(self.scene, nodes=(*self.scene.nodes, extra)), ("extra-node", "Other"),
        )

    def test_tree_rejects_extra_authored_task_child(self):
        # The baseline tree declares only its root_task edge. A second edge
        # to the same valid sequence is still an extra authored child.
        tree = replace(self.tree, child_ids=("seq",))
        result = self.adapter.compare_scene(replace(self.scene, resources=(tree, self.sequence)))
        self.assertEqual(result.runtime_status, "runtime-pending")
        self.assertFalse(result.matches, "Tree accepted an extra authored task child")

    def test_extra_unlinked_task_is_reported_separately(self):
        extra = replace(self.sequence, identity="other-seq")
        self.assert_comparison(
            replace(self.scene, resources=(*self.scene.resources, extra)),
            ("extra-resource", "other-seq"),
        )

    def test_root_task_cannot_use_a_different_resolved_sequence(self):
        extra = replace(self.sequence, identity="other-seq")
        other_root = replace(self.tree, root_task_id=extra.identity)
        self.assert_comparison(
            replace(self.scene, resources=(other_root, self.sequence, extra)),
            ("wrong-root-task-link", "tree"), ("extra-resource", "other-seq"),
        )

    def test_unspecified_tree_override_metadata_preserves_current_match(self):
        # The empty-override requirement applies to the sequence record.
        tree = replace(self.tree, override_names=("fixture-note",))
        self.assert_comparison(replace(self.scene, resources=(tree, self.sequence)))

    def test_pinned_native_mapping_changes_ids_and_links_together(self):
        ids = self.adapter.SceneIdentities("g-native", "p-native", "tree-native", "seq-native")
        mapped = self.adapter.SceneObservation(
            (replace(self.game, identity=ids.game),
             replace(self.player, identity=ids.player, parent_id=ids.game, behavior_tree_id=ids.tree)),
            (replace(self.tree, identity=ids.tree, root_task_id=ids.sequence),
             replace(self.sequence, identity=ids.sequence)),
        )
        self.assert_comparison(mapped, identities=ids)


if __name__ == "__main__":
    unittest.main()
