"""Exercise the native generator using trusted, virtual module selections."""

from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
from io import StringIO
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

from test_native_profiles import (
    DEBUG_MODULES,
    ENGINE,
    RUNTIME_MODULES,
    TOOL_MODULES,
    registration_order,
    reviewed_service_metadata,
)


PROVIDERS = {
    "basis_universal": ("tinyexr",),
    "ktx": ("basis_universal",),
    "msdfgen": ("freetype",),
    "vorbis": ("ogg",),
    "theora": ("ogg", "vorbis"),
    "fbx": ("gltf",),
    "svg": ("jpg", "webp"),
    "gltf": ("csg", "gridmap"),
    "text_server_adv": ("freetype", "msdfgen", "svg"),
}
HEADER = "modules/modules_enabled.gen.h"
REGISTRATION = "modules/register_module_types.gen.cpp"
VIRTUAL_ROOT = Path("virtual-native-engine")
REAL_IS_FILE = Path.is_file
GRAPHICAL_CASES = (
    ("native_editor", "debug", TOOL_MODULES | DEBUG_MODULES),
    ("native_editor", "release", TOOL_MODULES | DEBUG_MODULES),
    ("native_template_debug", "debug", DEBUG_MODULES),
    ("native_template_release", "release", set()),
)


def selection_for(name, mode, extras):
    names = RUNTIME_MODULES | extras
    modules = registration_order(names, {module: PROVIDERS.get(module, ()) for module in names})
    sources = [
        f"modules/{module}/register_types.cpp" for module in modules
        if module not in {"freetype", "msdfgen"}
    ]
    sources.append("modules/gltf/gltf_document.cpp")
    if name == "native_editor":
        sources.append("modules/objectdb_profiler/editor/snapshot_data.cpp")
    return {
        "enabled": True,
        "product_enabled": False,
        "module_inputs_ready": True,
        "platform": None,
        "service_profile": None,
        "name": name,
        "mode": mode,
        "modules": modules,
        "sources": sorted(sources),
    }


class NativeGenerateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = ENGINE / "xmake/native_generate.py"
        spec = importlib.util.spec_from_file_location("native_generate_subject", script)
        cls.generator = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(script.parent), *sys.path]):
            spec.loader.exec_module(cls.generator)

    def setUp(self):
        self.sources = set()
        self.enterContext(patch.object(Path, "is_file", autospec=True, side_effect=self.is_fixture_file))
        self.select(*GRAPHICAL_CASES[0])

    def is_fixture_file(self, path):
        return path.is_relative_to(VIRTUAL_ROOT) and path.relative_to(VIRTUAL_ROOT).as_posix() in self.sources

    def select(self, name, mode, extras):
        self.selection = selection_for(name, mode, extras)
        self.sources = set(self.selection["sources"])
        for module in self.selection["modules"]:
            self.sources.update({f"modules/{module}/register_types.h", f"modules/{module}/config.py"})

    def test_supported_profiles_echo_exact_compiler_sources(self):
        for name, mode, extras in GRAPHICAL_CASES:
            with self.subTest(profile=name, mode=mode):
                self.select(name, mode, extras)
                original = deepcopy(self.selection)
                result = self.generator.render(VIRTUAL_ROOT, self.selection)
                self.assertEqual(result, self.generator.render(VIRTUAL_ROOT, deepcopy(self.selection)))
                self.assertEqual(self.selection, original)
                for field in ("name", "mode", "platform", "enabled", "product_enabled", "modules", "sources"):
                    self.assertEqual(result[field], original[field], field)
                self.assertEqual(set(result["files"]), {HEADER, REGISTRATION})

    def test_complete_nonreserved_inventory_matches_generator_receipt(self):
        with patch.object(Path, "is_file", REAL_IS_FILE):
            for name, mode, extras in GRAPHICAL_CASES:
                with self.subTest(profile=name, mode=mode):
                    selection = selection_for(name, mode, extras)
                    sources = []
                    for module in selection["modules"]:
                        for path in (ENGINE / "modules" / module).rglob("*.cpp"):
                            relative = path.relative_to(ENGINE)
                            if (not path.is_file() or ".gen." in relative.as_posix()
                                    or {"tests", ".scu"} & set(relative.parts)
                                    or relative.as_posix().startswith("modules/text_server_adv/icu_data/")
                                    or (name != "native_editor" and "editor" in relative.parts)):
                                continue
                            sources.append(relative.as_posix())
                    selection["sources"] = sorted(sources)
                    result = self.generator.render(ENGINE, selection)
                    self.assertEqual(result["sources"], selection["sources"])
                    self.assertEqual(result["modules"], selection["modules"])
                    self.assertIs(result["enabled"], True)
                    self.assertIs(result["product_enabled"], False)
                    self.assertIsNone(result["platform"])

    def test_rejects_unsorted_or_duplicate_compiler_sources(self):
        sources = self.selection["sources"]
        for invalid in (sources[::-1], sorted([*sources, sources[0]])):
            with self.subTest(count=len(invalid)):
                with self.assertRaisesRegex(ValueError, "native sources must be sorted and unique"):
                    self.generator.render(VIRTUAL_ROOT, {**self.selection, "sources": invalid})

    def test_registration_defines_includes_and_lifecycle_order(self):
        for name, mode, extras in GRAPHICAL_CASES:
            with self.subTest(profile=name, mode=mode):
                self.select(name, mode, extras)
                files = self.generator.render(VIRTUAL_ROOT, self.selection)["files"]
                modules = self.selection["modules"]
                defines = re.findall(r"^#define MODULE_([A-Z0-9_]+)_ENABLED$", files[HEADER], re.MULTILINE)
                self.assertEqual(defines, [module.upper() for module in sorted(modules)])
                includes = re.findall(r'^#include "([^"]+)"$', files[REGISTRATION], re.MULTILINE)
                self.assertEqual(includes, [
                    "register_module_types.h", HEADER,
                    *(f"modules/{module}/register_types.h" for module in modules),
                ])
                for action, order in (("initialize", modules), ("uninitialize", modules[::-1])):
                    calls = re.findall(rf"^\s*{action}_([a-z0-9_]+)_module\(p_level\);$",
                                       files[REGISTRATION], re.MULTILINE)
                    self.assertEqual(calls, order)
                self.assertNotIn("mono", "\n".join(files.values()).lower())

    def test_rejects_missing_or_late_dependency(self):
        expected = "registration order or membership"
        self.selection["modules"].remove("gltf")
        with self.assertRaisesRegex(ValueError, expected):
            self.generator.render(VIRTUAL_ROOT, self.selection)

        self.select(*GRAPHICAL_CASES[0])
        self.selection["modules"].remove("gltf")
        self.selection["modules"].append("gltf")
        with self.assertRaisesRegex(ValueError, expected):
            self.generator.render(VIRTUAL_ROOT, self.selection)

    def test_rejects_missing_markers_and_registration_source(self):
        self.sources.remove("modules/gltf/config.py")
        with self.assertRaisesRegex(ValueError, "missing gltf/config.py"):
            self.generator.render(VIRTUAL_ROOT, self.selection)

        self.select(*GRAPHICAL_CASES[0])
        self.selection["sources"].remove("modules/gltf/register_types.cpp")
        with self.assertRaisesRegex(ValueError, "missing registration source for gltf"):
            self.generator.render(VIRTUAL_ROOT, self.selection)

    def test_rejects_template_source_from_editor_profile(self):
        self.select(*GRAPHICAL_CASES[2])
        editor_only = "modules/objectdb_profiler/editor/snapshot_data.cpp"
        self.sources.add(editor_only)
        self.selection["sources"] = sorted([*self.selection["sources"], editor_only])
        with self.assertRaisesRegex(ValueError, "unexpected native module source"):
            self.generator.render(VIRTUAL_ROOT, self.selection)

    def test_dedicated_cannot_use_graphical_generator(self):
        self.selection.update(name="native_dedicated", mode="release", modules=[], sources=[])
        with self.assertRaisesRegex(ValueError, "unsupported native profile or mode"):
            self.generator.render(VIRTUAL_ROOT, self.selection)

    def select_reviewed(self, name, mode, extras, platform):
        _, reserved, camera = reviewed_service_metadata()
        self.select(name, mode, extras | set(reserved))
        sources = [source for source in self.selection["sources"] if not source.startswith("modules/camera/")]
        sources.extend(f"modules/camera/{file}" for file in camera[platform])
        sources.append("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp")
        self.sources.update(sources)
        service = dict.fromkeys(("enabled", "product_enabled", "startup_verified", "full_vendor_closure_known",
                                 "platform_link_closure_verified", "mono", "gde", "engine_tests"), False)
        service.update(name=name, reserved_modules=sorted(reserved), modules=sorted(self.selection["modules"]),
                       camera_sources=camera)
        self.selection.update(enabled=False, platform=platform, service_profile=service, sources=sorted(sources))

    def test_reviewed_candidates_preserve_identity_and_registration(self):
        for (name, mode, extras), count in zip(GRAPHICAL_CASES, (45, 45, 41, 40), strict=True):
            for platform in ("windows", "linux"):
                with self.subTest(profile=name, mode=mode, platform=platform):
                    self.select_reviewed(name, mode, extras, platform)
                    original = deepcopy(self.selection)
                    result = self.generator.render(VIRTUAL_ROOT, self.selection)
                    self.assertEqual(result, self.generator.render(VIRTUAL_ROOT, self.selection))
                    self.assertEqual(self.selection, original)
                    for field in ("name", "mode", "platform", "enabled", "product_enabled", "modules", "sources"):
                        self.assertEqual(result[field], original[field], field)
                    self.assertEqual(len(result["modules"]), count)
                    files = result["files"]
                    modules = original["modules"]
                    defines = re.findall(r"^#define MODULE_([A-Z0-9_]+)_ENABLED$", files[HEADER], re.M)
                    self.assertEqual(defines, [module.upper() for module in sorted(modules)])
                    includes = re.findall(r'^#include "modules/([a-z0-9_]+)/register_types.h"$',
                                          files[REGISTRATION], re.M)
                    self.assertEqual(includes, modules)
                    for action, expected in (("initialize", modules), ("uninitialize", modules[::-1])):
                        calls = re.findall(rf"^\s*{action}_([a-z0-9_]+)_module\(p_level\);$",
                                           files[REGISTRATION], re.M)
                        self.assertEqual(calls, expected)

    def test_reviewed_candidate_requires_explicit_selection(self):
        self.select_reviewed(*GRAPHICAL_CASES[0], "linux")
        del self.selection["service_profile"]
        with self.assertRaisesRegex(ValueError, "expected an enabled base module selection"):
            self.generator.render(VIRTUAL_ROOT, self.selection)
        args = ["native_generate.py", "--source", str(VIRTUAL_ROOT)]
        with patch.object(sys, "argv", args), patch("sys.stderr", new_callable=StringIO) as errors:
            with self.assertRaises(SystemExit) as failure:
                self.generator.main()
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("--selection", errors.getvalue())

    def test_cli_serializes_same_result_in_memory(self):
        expected = self.generator.render(VIRTUAL_ROOT, self.selection)
        selection_path = Path("virtual-selection.json")
        args = ["native_generate.py", "--source", str(VIRTUAL_ROOT), "--selection", str(selection_path)]
        with (patch.object(Path, "read_text", autospec=True, return_value=json.dumps(self.selection)) as read,
              patch.object(sys, "argv", args), redirect_stdout(StringIO()) as output):
            self.generator.main()
        read.assert_called_once_with(selection_path, encoding="utf-8")
        self.assertEqual(json.loads(output.getvalue()), expected)


if __name__ == "__main__":
    unittest.main()
