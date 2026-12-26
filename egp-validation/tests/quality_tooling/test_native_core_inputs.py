"""Offline checks for the opt-in native core input planner."""

import ast
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_native_generate import GRAPHICAL_CASES, selection_for
from test_native_profiles import ENGINE, ROOT, reviewed_service_metadata


INVENTORY = ROOT / "egp-tools/xmake/dependencies/inventory.json"
OUTPUT = ROOT / ".egp-data" / "native-core-test-output"
COMMIT = {"git_hash": "a" * 40, "git_timestamp": 1234567890}
CORE_OUTPUTS = {
    "core/version_generated.gen.h",
    "core/version_hash.gen.cpp",
    "core/version_commit.gen.h",
    "core/extension/gdextension_interface.gen.h",
    "core/input/default_controller_mappings.gen.cpp",
    "platform/register_platform_apis.gen.cpp",
    "scene/theme/default_font.gen.h",
    "thirdparty/icu4c/icudata.gen.h",
}


def platform_selection(name, mode, extras, platform):
    _, reserved, camera = reviewed_service_metadata()
    selection = selection_for(name, mode, extras | set(reserved))
    sources = [path for path in selection["sources"] if not path.startswith("modules/camera/")]
    sources.extend(f"modules/camera/{file}" for file in camera[platform])
    sources.append("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp")
    services = dict.fromkeys(("enabled", "product_enabled", "startup_verified", "full_vendor_closure_known",
                              "platform_link_closure_verified", "mono", "gde", "engine_tests"), False)
    tools = name == "native_editor"
    services.update(name=name, modules=sorted(selection["modules"]), reserved_modules=sorted(reserved),
                    camera_sources=camera, tools=tools, debug_features=name != "native_template_release",
                    mode=None if tools else mode)
    selection.update(enabled=False, platform=platform, service_profile=services, sources=sorted(sources))
    return selection


class NativeCoreInputsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.enterContext(patch.dict(sys.modules))
        self.planner = importlib.import_module("native_core_inputs")
        self.generator = importlib.import_module("generate")

    def plan(self, selection, commit=COMMIT):
        return self.planner.plan(ENGINE, OUTPUT, selection, commit, INVENTORY)

    def test_native_version_uses_source_metadata_and_legacy_keeps_comparison_suffix(self):
        selection = platform_selection(*GRAPHICAL_CASES[0], "linux")
        authored = self.generator.load(ENGINE / "version.py")
        expected = {key: getattr(authored, key) for key in
                    ("short_name", "name", "major", "minor", "patch", "status", "module_config", "website")}
        expected.update(build="custom_build", docs_branch=authored.docs)
        comparison = ast.parse((ENGINE / "xmake/generate.py").read_text(encoding="utf-8"))
        legacy_suffixes = [
            ast.literal_eval(node.args[0]) for node in ast.walk(comparison)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "support.get_version_info"
        ]
        self.assertEqual(legacy_suffixes, [".mono"])

        with (patch.dict(sys.modules, {"version": authored}),
              patch.dict(os.environ, {"BUILD_NAME": "fixture-build", "GODOT_VERSION_STATUS": "fixture-status"})):
            jobs, _, receipt = self.plan(selection)
            legacy = self.generator.support.get_version_info(legacy_suffixes[0], silent=True)
        by_name = {job["name"]: job for job in jobs}
        self.assertEqual(receipt["version"], expected)
        self.assertEqual(by_name["version"]["values"], [expected])
        self.assertEqual(legacy["module_config"], authored.module_config + ".mono")
        self.assertEqual(legacy["build"], "fixture-build")
        self.assertEqual(legacy["status"], "fixture-status")
        self.assertEqual(receipt["commit"], COMMIT)
        for name in ("version_hash", "version_commit"):
            self.assertEqual(by_name[name]["values"], [COMMIT])

    def test_plans_supported_modes_and_declared_output_sets(self):
        for name, mode, extras in GRAPHICAL_CASES:
            for platform in ("windows", "linux"):
                with self.subTest(profile=name, mode=mode, platform=platform):
                    selection = platform_selection(name, mode, extras, platform)
                    jobs, opts, receipt = self.plan(selection)
                    tools = name == "native_editor"
                    outputs = [Path(output).relative_to(OUTPUT).as_posix()
                               for job in jobs for output in job["outputs"]]
                    self.assertEqual(len(outputs), len(set(outputs)))
                    self.assertEqual(outputs, receipt["outputs"])
                    self.assertEqual(receipt["generated_sources"], [p for p in outputs if p.endswith(".cpp")])
                    self.assertLessEqual(CORE_OUTPUTS, set(outputs))
                    self.assertEqual((len(jobs), len(outputs), len(receipt["generated_sources"])),
                                     (148, 152, 8) if tools else (124, 124, 3))
                    self.assertEqual((receipt["name"], receipt["mode"], receipt["platform"]), (name, mode, platform))
                    self.assertEqual([opts[key] for key in ("target_profile", "native_mode", "native_platform")],
                                     [name, mode, platform])
                    self.assertEqual(receipt["modules"], selection["modules"])
                    self.assertIs(receipt["product_enabled"], False)
                    self.assertEqual(any(p.startswith("editor/") for p in outputs), tools)
                    self.assertEqual(any(p.startswith("modules/betsy/") for p in outputs), tools)
                    self.assertEqual(any(p.startswith("modules/lightmapper_rd/") for p in outputs), tools)
                    self.assertFalse(any("mono" in p for p in outputs))
                    self.assertNotIn("modules/register_module_types.gen.cpp", outputs)
                    self.assertEqual(receipt["input_sha256"], opts["native_input_sha256"])
                    self.assertEqual(receipt["input_sha256"][INVENTORY.name], sha256(INVENTORY.read_bytes()).hexdigest())

    def test_requires_platform_selection_and_valid_identity(self):
        selection = platform_selection(*GRAPHICAL_CASES[3], "linux")
        with self.assertRaisesRegex(ValueError, "native platform selection required"):
            self.plan({**selection, "service_profile": None})
        with self.assertRaisesRegex(ValueError, "unsupported native profile or mode"):
            self.plan({**selection, "mode": "debug"})
        with self.assertRaisesRegex(ValueError, "unsupported native profile or mode"):
            self.plan({**selection, "name": "native_dedicated",
                       "service_profile": {**selection["service_profile"], "name": "native_dedicated"}})
        for invalid in ({}, {**COMMIT, "git_hash": "bad"}, {**COMMIT, "git_timestamp": True},
                        {**COMMIT, "git_timestamp": -1}):
            with self.subTest(commit=invalid):
                with self.assertRaisesRegex(ValueError, "expected engine commit and Unix timestamp"):
                    self.plan(selection, invalid)

    def test_rejects_incomplete_metadata_instead_of_running_generation(self):
        selection = platform_selection(*GRAPHICAL_CASES[2], "windows")
        metadata = {**selection["service_profile"], "debug_features": False}
        with self.assertRaisesRegex(ValueError, "service feature mismatch"):
            self.plan({**selection, "service_profile": metadata})
        metadata = {**selection["service_profile"], "mode": "release"}
        with self.assertRaisesRegex(ValueError, "service mode mismatch"):
            self.plan({**selection, "service_profile": metadata})
        authored = self.generator.load(ENGINE / "version.py")
        version = SimpleNamespace(**{**vars(authored), "module_config": ".mono"})
        with patch.object(self.generator, "load", return_value=version):
            with self.assertRaisesRegex(ValueError, "expected the unbranded source version"):
                self.plan(selection)

        original = Path.is_file
        missing = ENGINE / "core/core_builders.py"
        with patch.object(Path, "is_file", lambda path: path != missing and original(path)):
            with self.assertRaisesRegex(ValueError, "missing version input"):
                self.plan(selection)

    def test_editor_metadata_reads_literals_without_executing_config(self):
        config = Path("fixture_config.py")
        authored = '''raise RuntimeError("config was executed")
def get_doc_path():
    return "doc_classes"
def get_doc_classes():
    return ["Fixture"]
'''
        with patch.object(Path, "read_text", return_value=authored):
            self.assertEqual(self.planner._editor_metadata(config),
                             {"get_doc_path": "doc_classes", "get_doc_classes": ["Fixture"]})
        with patch.object(Path, "read_text", return_value="def get_doc_path():\n    return make_path()\n"):
            with self.assertRaises(ValueError):
                self.planner._editor_metadata(config)

    def version_generation_fixture(self):
        scratch = self.enterContext(TemporaryDirectory(prefix="native-core-test-", dir=OUTPUT.parent))
        output = Path(scratch) / "profile"
        selection = platform_selection(*GRAPHICAL_CASES[0], "linux")
        jobs, opts, receipt = self.planner.plan(ENGINE, output, selection, COMMIT, INVENTORY)
        shader = next(job["name"] for job in jobs if job["name"].startswith("shader_"))
        selected = {"version", "version_hash", "version_commit", "gdextension_interface_dump",
                    "documentation", "editor_translations", shader}
        jobs = [job for job in jobs if job["name"] in selected]
        outputs = [Path(file).relative_to(output).as_posix() for job in jobs for file in job["outputs"]]
        receipt = {**receipt, "outputs": outputs, "generated_sources": [p for p in outputs if p.endswith(".cpp")]}
        return output, selection, jobs, opts, receipt

    def test_generate_version_bytes_and_deferred_output_receipt(self):
        output, selection, jobs, opts, planned = self.version_generation_fixture()
        with patch.object(self.planner, "plan", return_value=(jobs, opts, planned.copy())):
            result = self.planner.generate(ENGINE, output, selection, COMMIT, INVENTORY)
        self.assertEqual(json.loads((output / "core-generation.json").read_text(encoding="utf-8")), result)
        self.assertIs(result["product_enabled"], False)
        self.assertEqual(result["generation_status"], "partial")
        self.assertEqual(result["outputs"], planned["outputs"])
        self.assertEqual(result["generated_sources"], planned["generated_sources"])
        emitted = ("core/version_generated.gen.h", "core/version_hash.gen.cpp", "core/version_commit.gen.h")
        self.assertEqual(result["produced_outputs"], list(emitted))
        self.assertEqual(result["missing_outputs"], [p for p in planned["outputs"] if p not in emitted])
        self.assertTrue(all(not (output / path).exists() for path in result["missing_outputs"]))

        shader = next(job["name"] for job in jobs if job["name"].startswith("shader_"))
        self.assertEqual(result["deferred_jobs"], {
            shader: "requires engine-relative shader execution",
            "gdextension_interface_dump": "requires Zstandard provider",
            "documentation": "requires Zstandard provider",
            "editor_translations": "requires Zstandard provider",
        })
        self.assertEqual(result["output_sha256"], {p: sha256((output / p).read_bytes()).hexdigest() for p in emitted})
        version, revision, commit = [(output / p).read_text(encoding="utf-8") for p in emitted]
        self.assertIn(f'#define GODOT_VERSION_MODULE_CONFIG "{planned["version"]["module_config"]}"', version)
        self.assertIn(f'#define GODOT_VERSION_MINOR {planned["version"]["minor"]}', version)
        self.assertNotIn(".mono", version)
        self.assertIn(f'GODOT_VERSION_HASH = "{COMMIT["git_hash"]}";', revision)
        self.assertIn(f'GODOT_VERSION_TIMESTAMP = {COMMIT["git_timestamp"]};', revision)
        self.assertIn(f'GODOT_VERSION_DISPLAY = GODOT_VERSION_NAME " {COMMIT["git_hash"][:9]}";', revision)
        self.assertIn(f'#define GODOT_VERSION_COMMIT "{COMMIT["git_hash"][:9]}"', commit)

    def test_missing_required_output_records_failure_without_claiming_production(self):
        output, selection, jobs, opts, planned = self.version_generation_fixture()
        helper = self.generator.load(ENGINE / "core/core_builders.py")

        def no_version_hash(target, source, env):
            return None

        with (patch.object(self.planner, "plan", return_value=(jobs, opts, planned.copy())),
              patch.object(helper, "version_hash_builder", no_version_hash),
              patch.object(self.generator, "load", return_value=helper)):
            with self.assertRaisesRegex(RuntimeError, "native generation failed: version_hash"):
                self.planner.generate(ENGINE, output, selection, COMMIT, INVENTORY)
        record = json.loads((output / "core-generation.json").read_text(encoding="utf-8"))
        self.assertEqual(record["generation_status"], "failed")
        self.assertEqual(record["failed_job"], "version_hash")
        self.assertEqual(record["produced_outputs"], ["core/version_generated.gen.h"])
        self.assertEqual(record["missing_outputs"], planned["outputs"][1:])
        self.assertEqual(set(record["output_sha256"]), {"core/version_generated.gen.h"})
        self.assertFalse((output / "core/version_hash.gen.cpp").exists())


if __name__ == "__main__":
    unittest.main()
