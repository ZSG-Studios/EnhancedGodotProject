"""Portable source checks for the opt-in Forward+ probe. No managed or GPU execution."""

import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from test_forward_shadow_phases import compact


VALIDATION = Path(__file__).resolve().parents[2]
CORE = VALIDATION / "vulkan-core"
RENDERING = VALIDATION / "tests/rendering"


def read(path):
    return path.read_text(encoding="utf-8-sig")


class ForwardShadowEntryTests(unittest.TestCase):
    def test_smoke_startup_stays_separate(self):
        config = read(CORE / "project.godot")
        self.assertEqual(re.findall(r"^run/main_scene=(.*)$", config, re.M), ['"res://main.tscn"'])
        self.assertNotIn("[autoload]", config)
        for setting in ('project/assembly_name="VulkanCoreSmoke"', 'renderer/rendering_method="forward_plus"',
                        'rendering_device/driver="vulkan"'):
            self.assertIn(setting, config)
        main = read(CORE / "main.tscn")
        self.assertIn('path="res://VulkanCoreSmoke.cs"', main)
        project = CORE / "VulkanCoreSmoke.csproj"
        self.assertFalse(ET.parse(project).findall(".//Compile[@Include]"))
        smoke = read(CORE / "VulkanCoreSmoke.cs")
        self.assertIn("public override async void _Ready()", smoke)
        manifest = json.loads(read(CORE / "source-manifest.json"))["files"]
        for source in (main, config, read(project), smoke, *manifest):
            self.assertNotRegex(source, r"(?i)forward_?shadow")

    def test_driver_and_geometry_remain_distinct_from_entry(self):
        fixture = read(RENDERING / "forward_shadow.tscn")
        self.assertIn('[node name="ForwardShadow" type="Node3D"]', fixture)
        self.assertNotRegex(fixture, r'(?m)^script\s*=|type="Script"')
        driver = compact(read(RENDERING / "ForwardShadowPhases.cs"))
        for fragment in ('const string FixturePath = "res://forward_shadow.tscn";',
                         'fixture.ResourcePath != FixturePath', '_capturing || !IsInsideTree()',
                         'await observer.CompleteAsync(draw, observation); collector(observation);',
                         'await observer.AbortAsync(draw);'):
            self.assertIn(compact(fragment), driver)

    def test_harness_never_promotes_a_target_match_to_full_evidence(self):
        harness = compact(read(RENDERING / "ForwardShadowHarness.cs"))
        self.assertIn(compact("""
            var missing = MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration |
                MissingEvidence.ReceiverMask | MissingEvidence.ColorEncoding;
            if (MatchedDispatchTarget is null)
                missing |= MissingEvidence.DepthDispatchTarget;
            return missing;
        """), harness)
        self.assertIn(compact("observations.Add(new IncompleteObservation(pair.TakeUnverified(color)));"), harness)
        self.assertIn(compact('observations.Count != 3 || observations[2].Observation.Producer.Phase != "restored"'),
                      harness)
        self.assertNotIn("ForwardShadowSamples", harness)

    def test_probe_scene_links_the_staged_script_and_fixture(self):
        scene = read(RENDERING / "forward_shadow_probe.tscn")
        paths = re.findall(r'^\[ext_resource type="(\w+)" path="([^"]+)" id="([^"]+)"\]$', scene, re.M)
        self.assertEqual(len(paths), 2)
        resources = {identifier: (kind, path) for kind, path, identifier in paths}
        self.assertEqual(re.findall(r'^\[node .*$', scene, re.M), ['[node name="ForwardShadowProbe" type="Node"]'])
        for prop, kind, path in (("script", "Script", "res://shadow/ForwardShadowProbe.cs"),
                                 ("Fixture", "PackedScene", "res://forward_shadow.tscn")):
            ids = re.findall(rf'^{prop} = ExtResource\("([^"]+)"\)$', scene, re.M)
            self.assertEqual(len(ids), 1)
            self.assertEqual(resources.get(ids[0]), (kind, path))

    def check_probe(self, source):
        code = compact(source)
        for fragment in ("partial class ForwardShadowProbe : Node",
                         "[Export] public PackedScene? Fixture { get; set; }",
                         "const int CaptureFailed = 1;", "const int DiagnosticOnly = 2;",
                         "TimeSpan ReadbackDeadline = TimeSpan.FromSeconds(10);"):
            self.assertIn(compact(fragment), code)
        self.assertIn(compact("""
            public override async void _Ready() {
                var tree = GetTree();
                int exitCode;
                try {
                    await ToSignal(tree, SceneTree.SignalName.ProcessFrame);
                    var driver = new ForwardShadowPhases {
                        Fixture = Fixture ?? throw new InvalidOperationException(
        """), code)
        self.assertIn(compact("""
            try {
                AddChild(driver);
                var observations = await ForwardShadowHarness.CaptureAsync(driver, ReadbackDeadline);
                foreach (var result in observations) {
                    var observation = result.Observation;
                    GD.Print($"FORWARD_SHADOW_OBSERVATION phase={observation.Producer.Phase} " +
                        $"frame={observation.ColorFrameIndex} missing={result.Missing}");
                }
            } finally {
                bool insideTree = driver.IsInsideTree();
                driver.QueueFree();
                if (insideTree) await ToSignal(driver, Node.SignalName.TreeExited);
            }
        """), code)
        # No qualified branch exists. Even a completed diagnostic must exit nonzero.
        self.assertTrue(code.endswith(compact("""
                GD.Print("FORWARD_SHADOW_DIAGNOSTIC_COMPLETE acceptance=blocked");
                exitCode = DiagnosticOnly;
            } catch (Exception error) {
                GD.PushError($"FORWARD_SHADOW_DIAGNOSTIC_FAILED {error}");
                exitCode = CaptureFailed;
            }
            tree.Quit(exitCode);
        } }
        """)))
        for token in ("Quit", "CaptureAsync", "QueueFree"):
            self.assertEqual(code.split().count(token), 1, token)
        for token in ("ForwardShadowSamples", "ForceDraw", "Wait", "Result", "GetResult", "return"):
            self.assertNotIn(token, code.split())

    def test_awaited_capture_drain_and_nonaccepting_exit(self):
        self.check_probe(read(RENDERING / "ForwardShadowProbe.cs"))

    def test_reject_lifecycle_and_false_success_mutations(self):
        source = read(RENDERING / "ForwardShadowProbe.cs")
        for old, new in (
            ("AddChild(driver);", ""),
            ("await ForwardShadowHarness", "ForwardShadowHarness"),
            ("finally", "if (true)"),
            ("await ToSignal(driver", "ToSignal(driver"),
            ("missing={result.Missing}", "missing=0"),
            ("acceptance=blocked", "acceptance=qualified"),
            ("DiagnosticOnly = 2", "DiagnosticOnly = 0"),
            ("exitCode = CaptureFailed;", "exitCode = DiagnosticOnly;"),
            ("tree.Quit(exitCode);", "tree.Quit(0);"),
        ):
            with self.subTest(change=old):
                self.assertEqual(source.count(old), 1)
                with self.assertRaises(AssertionError):
                    self.check_probe(source.replace(old, new))


if __name__ == "__main__":
    unittest.main()
