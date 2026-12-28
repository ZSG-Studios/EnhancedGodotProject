"""Prebuilt import integrity tests; no native, .NET or editor execution."""
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bindings
import bindings_prebuilt as prebuilt
import bindings_projection as projection
import test_bindings_projection as fixtures


class PrebuiltTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ProjectionTests("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.root, self.prefix = self.fixture.root, self.fixture.prefix
        self.editor = self.root / "editor/godot"
        self.editor.parent.mkdir()
        self.editor.write_bytes(b"qualified-editor")
        self.api = self.root / "core-api.json"
        self.core = {"header": {"version_major": 4, "version_minor": 9}, "classes": []}
        self.api.write_text(json.dumps(self.core))
        self.api_receipt = self.root / "api-receipt.json"
        self.api_receipt.write_text(json.dumps({"exit": 0, "editor_sha256": projection.digest(self.editor), "api_sha256": projection.digest(self.api)}))
        runtime = []
        for name in ("GodotPlugins.dll", "GodotPlugins.runtimeconfig.json", "GodotSharp.dll", "GodotSharpEditor.dll"):
            p = self.editor.parent / "GodotSharp/Api/Debug" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"qualified-" + name.encode())
            runtime.append(self.row(p))
        self.generator = self.root / "csgen/gde-csgen.dll"
        self.generator.parent.mkdir()
        for name in ("gde-csgen.dll", "gde-csgen", "gde-csgen.pdb"):
            (self.generator.parent / name).write_bytes(b"qualified-" + name.encode())
        self.generator.with_suffix(".deps.json").write_text(json.dumps({"targets": {"net11": {"gde-csgen/1": {"runtime": {"gde-csgen.dll": {}}}}}}))
        self.generator.with_suffix(".runtimeconfig.json").write_text(json.dumps({"runtimeOptions": {"tfm": "net11.0", "rollForward": "LatestPatch", "framework": {"name": "Microsoft.NETCore.App", "version": "11.0.1"}}}))
        self.document = {"schema": "egp-bindings-prebuilt-inputs-1", "mode": "release", "platform": "linux", "arch": "x86_64", "precision": "single",
                         "prefix": str(self.prefix), "editor": self.row(self.editor), "editor_runtime": runtime,
                         "core_api": self.row(self.api), "editor_api_receipt": self.row(self.api_receipt),
                         "csgen": {"entry": str(self.generator), "files": [self.row(p) for p in self.generator.parent.iterdir()]},
                         "native_receipts": [self.row(self.fixture.receipt)]}
        self.manifest = self.root / "prebuilt.json"
        self.seal()

    def row(self, path):
        return {"path": str(path), "sha256": projection.digest(path)}

    def seal(self):
        self.manifest.write_text(json.dumps(self.document))
        self.sha = projection.digest(self.manifest)

    def validate(self, **kwargs):
        return prebuilt.validate(self.manifest, self.sha, mode=kwargs.get("mode", "release"), platform="linux",
                                 arch=kwargs.get("arch", "x86_64"), precision="single", prefix=self.prefix,
                                 editor=kwargs.get("editor"), api=kwargs.get("api"))

    def test_valid_manifest_and_alias(self):
        result = self.validate(arch="x64")
        self.assertEqual(result["generator"], str(self.generator))
        self.assertEqual(result["manifest"]["sha256"], self.sha)

    def test_pinned_manifest_changed(self):
        self.manifest.write_text(self.manifest.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.validate()

    def test_wrong_schema_or_extra_field(self):
        self.document["not-typed"] = True
        self.seal()
        with self.assertRaisesRegex(ValueError, "typed"):
            self.validate()

    def test_configured_mode_mismatch(self):
        with self.assertRaisesRegex(ValueError, "mode conflicts"):
            self.validate(mode="debug")

    def test_explicit_editor_mismatch(self):
        other = self.root / "other-editor"
        other.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "editor conflicts"):
            self.validate(editor=other)

    def test_explicit_api_mismatch(self):
        other = self.root / "other-api"
        other.write_bytes(self.api.read_bytes())
        with self.assertRaisesRegex(ValueError, "API conflicts"):
            self.validate(api=other)

    def test_stale_api_or_editor_pair(self):
        self.api_receipt.write_text(json.dumps({"exit": 0, "editor_sha256": "0" * 64, "api_sha256": projection.digest(self.api)}))
        self.document["editor_api_receipt"] = self.row(self.api_receipt)
        self.seal()
        with self.assertRaisesRegex(ValueError, "does not bind"):
            self.validate()

    def test_core_api_cannot_be_full_extension_dump(self):
        self.core["classes"] = [{"name": "GlazeJSON", "api_type": "extension"}]
        self.api.write_text(json.dumps(self.core))
        self.document["core_api"] = self.row(self.api)
        self.seal()
        with self.assertRaisesRegex(ValueError, "engine-only"):
            self.validate()

    def test_editor_runtime_missing(self):
        self.document["editor_runtime"].pop()
        self.seal()
        with self.assertRaisesRegex(ValueError, "runtime files"):
            self.validate()

    def test_csgen_changed_bytes(self):
        self.generator.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.validate()

    def test_csgen_missing_apphost(self):
        self.document["csgen"]["files"] = [row for row in self.document["csgen"]["files"] if Path(row["path"]).name != "gde-csgen"]
        self.seal()
        with self.assertRaisesRegex(ValueError, "Incomplete csgen"):
            self.validate()

    def test_csgen_declared_dependency_missing(self):
        deps = self.generator.with_suffix(".deps.json")
        deps.write_text(json.dumps({"targets": {"net11": {"tool": {"runtime": {"absent.dll": {}}}}}}))
        self.document["csgen"]["files"] = [self.row(Path(row["path"])) for row in self.document["csgen"]["files"]]
        self.seal()
        with self.assertRaisesRegex(ValueError, "Missing declared"):
            self.validate()

    def test_csgen_rejects_old_or_future_runtime_major(self):
        for version in ("10.0.0", "12.0.0", "1.0.0", "", "11.invalid", "11.0.1-preview.1", "11.0.0", "11.0.2", "11.1.0"):
            with self.subTest(version=version):
                runtime = self.generator.with_suffix(".runtimeconfig.json")
                runtime.write_text(json.dumps({"runtimeOptions": {"framework": {"name": "Microsoft.NETCore.App", "version": version}}}))
                self.document["csgen"]["files"] = [self.row(Path(row["path"])) for row in self.document["csgen"]["files"]]
                self.seal()
                with self.assertRaisesRegex(ValueError, ".NET11"):
                    self.validate()

    def test_csgen_rejects_major_runtime_roll_forward(self):
        for policy in ("Major", "LatestMajor", "major", "latestmajor", "Minor", "LatestMinor", "Disable", None):
            with self.subTest(policy=policy):
                runtime = self.generator.with_suffix(".runtimeconfig.json")
                runtime.write_text(json.dumps({"runtimeOptions": {"tfm": "net11.0", "rollForward": policy, "framework": {"name": "Microsoft.NETCore.App", "version": "11.0.1"}}}))
                self.document["csgen"]["files"] = [self.row(Path(row["path"])) for row in self.document["csgen"]["files"]]
                self.seal()
                with self.assertRaisesRegex(ValueError, "LatestPatch"):
                    self.validate()

    def test_csgen_rejects_wrong_runtime_tfm(self):
        runtime = self.generator.with_suffix(".runtimeconfig.json")
        runtime.write_text(json.dumps({"runtimeOptions": {"tfm": "net10.0", "rollForward": "LatestPatch", "framework": {"name": "Microsoft.NETCore.App", "version": "11.0.1"}}}))
        self.document["csgen"]["files"] = [self.row(Path(row["path"])) for row in self.document["csgen"]["files"]]
        self.seal()
        with self.assertRaisesRegex(ValueError, "net11.0"):
            self.validate()

    def test_native_receipt_inventory_mismatch(self):
        self.document["native_receipts"] *= 2
        self.seal()
        with self.assertRaisesRegex(ValueError, "inventory differs"):
            self.validate()

    def test_native_library_stale(self):
        self.fixture.libraries["release"].write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "not bound"):
            self.validate()

    def test_windows_csgen_apphost_and_native_selection(self):
        self.fixture.platform = "windows"
        self.fixture.write_fixture()
        apphost = self.generator.parent / "gde-csgen.exe"
        apphost.write_bytes(b"qualified-Windows-apphost")
        self.document["platform"] = "windows"
        self.document["csgen"]["files"] = [self.row(p) for p in self.generator.parent.iterdir() if p.name != "gde-csgen"]
        self.document["native_receipts"] = [self.row(self.fixture.receipt)]
        self.seal()
        result = prebuilt.validate(self.manifest, self.sha, mode="release", platform="windows", arch="x64", precision="single", prefix=self.prefix)
        self.assertEqual(result["platform"], "windows")

    def test_prefix_mismatch(self):
        self.document["prefix"] = str(self.root)
        self.seal()
        with self.assertRaisesRegex(ValueError, "prefix conflicts"):
            self.validate()

    def singleton_fixture(self):
        expected = {"classes": [{"name": "Engine", "api_type": "core"}],
                    "singletons": [{"name": "Engine", "type": "Engine"}]}
        actual = json.loads(json.dumps(expected))
        actual["classes"].append({"name": "LimboUtility", "api_type": "extension"})
        actual["singletons"].append({"name": "LimboUtility", "type": "LimboUtility"})
        return expected, actual

    def test_extension_owned_singleton_filtered_without_mutating_full_api(self):
        expected, actual = self.singleton_fixture()
        original = json.loads(json.dumps(actual))
        self.assertEqual(prebuilt.engine_only_api(actual, expected), expected)
        self.assertEqual(actual, original)  # Full API remains the csgen input.

    def test_core_singleton_changed_to_extension_type_rejects(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"][0]["type"] = "LimboUtility"
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_extra_core_singleton_rejects(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"].append({"name": "ExtraCore", "type": "Engine"})
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_missing_core_singleton_rejects(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"].pop(0)
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_unproven_singleton_type_rejects(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"][-1]["type"] = "UnknownExtensionLikeName"
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_extension_type_cannot_shadow_core_type(self):
        expected, actual = self.singleton_fixture()
        actual["classes"].append({"name": "Engine", "api_type": "extension"})
        actual["singletons"].append({"name": "ShadowEngine", "type": "Engine"})
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_duplicate_extension_singletons_reject(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"].append(dict(actual["singletons"][-1]))
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_unexpected_singleton_metadata_rejects(self):
        expected, actual = self.singleton_fixture()
        actual["singletons"][-1]["unexpected"] = True
        self.assertNotEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_extension_only_singleton_section_absent_in_core(self):
        expected = {"classes": []}
        actual = {"classes": [{"name": "LimboUtility", "api_type": "extension"}],
                  "singletons": [{"name": "LimboUtility", "type": "LimboUtility"}]}
        self.assertEqual(prebuilt.engine_only_api(actual, expected), expected)

    def test_prebuilt_cannot_write_generated_bindings_into_input_prefix(self):
        output = self.prefix / "GdeGenerated.cs"
        argv = ["bindings.py", "--root", str(self.root), "--editor", str(self.editor), "--prefix", str(self.prefix),
                "--output", str(output), "--generator", str(self.generator), "--mode", "release", "--platform", "linux", "--arch", "x86_64", "--precision", "single",
                "--prebuilt-inputs", str(self.manifest), "--prebuilt-sha256", self.sha]
        with patch.object(sys, "argv", argv), patch.object(bindings.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "read-only"):
                bindings.main()
            run.assert_not_called()

    def test_fresh_collected_core_api_mismatch_stops_generator(self):
        output = self.root / ".egp-data/generated/GdeGenerated.cs"
        argv = ["bindings.py", "--root", str(self.root), "--editor", str(self.editor), "--prefix", str(self.prefix),
                "--output", str(output), "--generator", str(self.generator), "--mode", "release", "--platform", "linux", "--arch", "x86_64", "--precision", "single",
                "--prebuilt-inputs", str(self.manifest), "--prebuilt-sha256", self.sha]
        def simulate(command, cwd, env, stdout, stderr):
            full = dict(self.core)
            full["classes"] = [{"name": "ChangedEngineClass", "api_type": "core"}, {"name": "GlazeJSON", "api_type": "extension"}]
            (Path(cwd) / "extension_api.json").write_text(json.dumps(full))
            return types.SimpleNamespace(returncode=0)
        with patch.object(bindings.subprocess, "run", side_effect=simulate) as run, patch.object(sys, "argv", argv):
            with self.assertRaisesRegex(RuntimeError, "Collected core API differs"):
                bindings.main()
            self.assertEqual(run.call_count, 1)
        self.assertFalse(output.exists())

    def test_readonly_prefix_same_implementation_and_separate_output(self):
        before = {}
        for path in self.prefix.rglob("*"):
            if path.is_file():
                path.chmod(0o444)
                before[str(path)] = (path.read_bytes(), path.stat().st_mode)
        output = self.root / ".egp-data/generated/GdeGenerated.cs"
        argv = ["bindings.py", "--root", str(self.root), "--editor", str(self.editor), "--prefix", str(self.prefix),
                "--output", str(output), "--generator", str(self.generator), "--mode", "release", "--platform", "linux", "--arch", "x86_64", "--precision", "single",
                "--prebuilt-inputs", str(self.manifest), "--prebuilt-sha256", self.sha]
        def simulate(command, cwd, env, stdout, stderr):
            if command[0] == str(self.editor):
                full = dict(self.core)
                full["classes"] = [{"name": "GlazeJSON", "api_type": "extension"},
                                   {"name": "LimboUtility", "api_type": "extension"}]
                full["singletons"] = [{"name": "LimboUtility", "type": "LimboUtility"}]
                (Path(cwd) / "extension_api.json").write_text(json.dumps(full))
            else:
                full = json.loads(Path(command[-2]).read_text())
                self.assertEqual(full["singletons"], [{"name": "LimboUtility", "type": "LimboUtility"}])
                self.assertEqual(len(full["classes"]), 2)
                Path(command[-1]).write_text("generated")
            return types.SimpleNamespace(returncode=0)
        with patch.object(bindings.subprocess, "run", side_effect=simulate) as run, patch.object(sys, "argv", argv):
            bindings.main()
            self.assertEqual(run.call_count, 2)
        self.assertEqual(output.read_text(), "generated")
        self.assertEqual(before, {str(path): (path.read_bytes(), path.stat().st_mode) for path in self.prefix.rglob("*") if path.is_file()})


if __name__ == "__main__":
    unittest.main()
