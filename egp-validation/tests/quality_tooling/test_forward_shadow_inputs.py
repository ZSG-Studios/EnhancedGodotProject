"""Check the isolated shadow input declaration against authored files without staging."""

from hashlib import sha256
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[3]
CORE = "egp-validation/vulkan-core"
RENDERING = "egp-validation/tests/rendering"
PROJECT = "VulkanCoreSmoke.csproj"
ENTRY = "shadow/forward_shadow_probe.tscn"
FIXTURE = "forward_shadow.tscn"
SCRIPTS = [f"shadow/ForwardShadow{name}.cs" for name in ("Probe", "Phases", "Depth", "Pair", "Harness")]
INPUTS = {
    PROJECT: f"{CORE}/{PROJECT}",
    "project.godot": f"{CORE}/project.godot",
    **{path: f"{RENDERING}/{Path(path).name}" for path in [ENTRY, FIXTURE, *SCRIPTS]},
}


def read(relative):
    return (ROOT / relative).read_text(encoding="utf-8-sig")


class ForwardShadowInputsTests(unittest.TestCase):
    def setUp(self):
        self.descriptor = json.loads(read(f"{RENDERING}/forward_shadow_inputs.json"))
        self.files = {stage: read(source) for stage, source in INPUTS.items()}

    def check_base(self):
        project = ET.fromstring(self.files[PROJECT])
        self.assertEqual(project.get("Sdk"), "Godot.NET.Sdk/4.9.0-dev")
        self.assertEqual(project.findtext(".//TargetFramework"), "net11.0")
        self.assertEqual(project.findtext(".//EnableDynamicLoading"), "true")
        self.assertEqual(project.findtext(".//RuntimeFrameworkVersion"), "11.0.1")
        self.assertEqual(project.findtext(".//RollForward"), "LatestPatch")
        self.assertEqual(project.findtext(".//AssemblyName", Path(PROJECT).stem), "VulkanCoreSmoke")
        for tag in ("Compile", "EnableDefaultCompileItems", "ProjectReference", "PackageReference", "Reference"):
            self.assertEqual(project.findall(f".//{tag}"), [], tag)
        config = self.files["project.godot"]
        self.assertNotIn("[autoload]", config)
        for section, key, value in (
            ("application", "run/main_scene", "res://main.tscn"),
            ("dotnet", "project/assembly_name", "VulkanCoreSmoke"),
            ("rendering", "renderer/rendering_method", "forward_plus"),
            ("rendering", "rendering_device/driver", "vulkan"),
        ):
            block = config.split(f"[{section}]")[-1].split("[")[0]
            self.assertEqual(re.findall(rf"^{re.escape(key)}=(.*)$", block, re.M), [f'"{value}"'])
        self.assertIn('path="res://VulkanCoreSmoke.cs"', read(f"{CORE}/main.tscn"))

    def check_resources(self):
        scene = self.files[ENTRY]
        declarations = re.findall(r'^\[ext_resource type="(\w+)" path="res://([^"]+)" id="([^"]+)"\]$', scene, re.M)
        self.assertEqual(len(declarations), 2)
        routes = {key: (kind, path) for kind, path, key in declarations}
        for prop, kind, path in (("script", "Script", SCRIPTS[0]), ("Fixture", "PackedScene", FIXTURE)):
            ids = re.findall(rf'^{prop} = ExtResource\("([^"]+)"\)$', scene, re.M)
            self.assertEqual(len(ids), 1)
            self.assertEqual(routes.get(ids[0]), (kind, path))
        self.assertNotRegex(self.files[FIXTURE], r"(?m)^\[ext_resource|^script\s*=")
        self.assertIn('FixturePath = "res://forward_shadow.tscn"', self.files["shadow/ForwardShadowPhases.cs"])
        for path in SCRIPTS:
            self.assertRegex(self.files[path], rf"\bclass {Path(path).stem}\b")
            self.assertNotIn("ForwardShadowSamples", self.files[path])
        self.assertIn("await ForwardShadowHarness.CaptureAsync(", self.files[SCRIPTS[0]])

    def check_identity(self, item, raw):
        # Hash exact bytes before any text decoding or newline conversion.
        self.assertEqual(item["sha256"], sha256(raw).hexdigest(), item["source"])
        self.assertFalse(b"\r" in raw, f"Expected LF source: {item['source']}")

    def test_reject_crlf_only_changes(self):
        self.check_descriptor(self.descriptor)
        for item in self.descriptor["inputs"]:
            with self.subTest(source=item["source"]):
                raw = (ROOT / INPUTS[item["stagePath"]]).read_bytes()
                self.assertIn(b"\n", raw)
                changed = raw.replace(b"\n", b"\r\n", 1)
                with self.assertRaisesRegex(AssertionError, item["sha256"]):
                    self.check_identity(item, changed)
                # Even a descriptor refreshed from a CRLF checkout must fail.
                with self.assertRaisesRegex(AssertionError, "Expected LF source"):
                    self.check_identity(dict(item, sha256=sha256(changed).hexdigest()), changed)

    def check_descriptor(self, data):
        self.assertEqual(data["schemaVersion"], 1)
        self.assertEqual(data["kind"], "forward-shadow-managed-source-cohort")
        roles = {PROJECT: "sdk-project-base", "project.godot": "project-settings-base",
                 FIXTURE: "fixture-scene", ENTRY: "diagnostic-entry-scene"}
        self.assertCountEqual((item["stagePath"] for item in data["inputs"]), INPUTS.keys())
        for item in data["inputs"]:
            path = item["stagePath"]
            self.assertEqual(item["source"], INPUTS[path])
            self.assertEqual(item["role"], roles.get(path, "managed-source"))
            self.check_identity(item, (ROOT / INPUTS[path]).read_bytes())

        project = ET.fromstring(self.files[PROJECT])
        managed = data["managed"]
        self.assertIs(managed["enableDefaultCompileItems"], False)
        self.assertEqual(managed, {
            "stageProject": PROJECT, "sdk": project.get("Sdk"),
            "targetFramework": project.findtext(".//TargetFramework"),
            "runtimeFrameworkVersion": project.findtext(".//RuntimeFrameworkVersion"),
            "rollForward": project.findtext(".//RollForward"),
            "assemblyName": project.findtext(".//AssemblyName", Path(PROJECT).stem),
            "enableDefaultCompileItems": False, "compile": SCRIPTS,
        })
        self.assertEqual(data["sceneSelection"], {
            "stageSettings": "project.godot", "setting": "application/run/main_scene",
            "stageValue": f"res://{ENTRY}", "authoredBaseValue": "res://main.tscn",
        })
        self.assertEqual(data["resourceRoutes"], {
            "entryScene": f"res://{ENTRY}", "entryScript": f"res://{SCRIPTS[0]}", "fixture": f"res://{FIXTURE}",
        })
        self.assertEqual(data["diagnostic"], {
            "cohortStatus": "source-only", "acceptance": "blocked",
            "completionMarker": "FORWARD_SHADOW_DIAGNOSTIC_COMPLETE acceptance=blocked",
            "completionExitCode": 2, "failureMarker": "FORWARD_SHADOW_DIAGNOSTIC_FAILED", "failureExitCode": 1,
            "missingEvidence": ["DepthWriteGeneration", "FinalColorWriteGeneration", "ReceiverMask", "ColorEncoding"],
        })

    def test_minimal_diagnostic_cohort(self):
        self.check_base()
        self.check_resources()
        self.check_descriptor(self.descriptor)
        probe = self.files[SCRIPTS[0]]
        for prefix, constant in (("completion", "DiagnosticOnly"), ("failure", "CaptureFailed")):
            diagnostic = self.descriptor["diagnostic"]
            self.assertIn(diagnostic[prefix + "Marker"], probe)
            self.assertIn(f'const int {constant} = {diagnostic[prefix + "ExitCode"]};', probe)

    def test_reject_wrong_cohort_and_acceptance(self):
        data = self.descriptor
        self.check_descriptor(data)
        managed = data["managed"]
        inputs = data["inputs"]
        host = next(item for item in inputs if item["stagePath"] == SCRIPTS[0])
        for label, change in (
            ("missing host", {"inputs": [item for item in inputs if item != host]}),
            ("duplicate source", {"inputs": [*inputs, host]}),
            ("aliased host", {"inputs": [dict(item, source=INPUTS[SCRIPTS[1]]) if item == host else item
                                         for item in inputs]}),
            ("duplicate compile", {"managed": dict(managed, compile=[*SCRIPTS, SCRIPTS[0]])}),
            ("implicit glob", {"managed": dict(managed, enableDefaultCompileItems=True)}),
            ("old smoke", {"managed": dict(managed, compile=[*SCRIPTS, "VulkanCoreSmoke.cs"])}),
            ("old startup", {"sceneSelection": dict(data["sceneSelection"], stageValue="res://main.tscn")}),
            ("wrong SDK", {"managed": dict(managed, sdk="Microsoft.NET.Sdk")}),
            ("wrong assembly", {"managed": dict(managed, assemblyName="ForwardShadowProbe")}),
            ("fixture route", {"resourceRoutes": dict(data["resourceRoutes"], fixture=f"res://{ENTRY}")}),
            ("false pass", {"diagnostic": dict(data["diagnostic"], completionExitCode=0)}),
            ("lost gaps", {"diagnostic": dict(data["diagnostic"], missingEvidence=[])}),
        ):
            with self.subTest(label=label), self.assertRaises(AssertionError):
                self.check_descriptor(data | change)

    def test_reject_changed_authored_default(self):
        self.check_base()
        self.files["project.godot"] = self.files["project.godot"].replace("res://main.tscn", f"res://{ENTRY}")
        with self.assertRaises(AssertionError):
            self.check_base()

    def test_reject_misbound_fixture(self):
        self.check_resources()
        self.files[ENTRY] = self.files[ENTRY].replace(f"res://{FIXTURE}", "res://main.tscn")
        with self.assertRaises(AssertionError):
            self.check_resources()


if __name__ == "__main__":
    unittest.main()
