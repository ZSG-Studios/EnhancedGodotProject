"""Check the complete generated module declarations and dispatch bodies in memory."""

import importlib
import sys
import unittest
from unittest.mock import patch

from test_native_core_inputs import platform_selection
from test_native_generate import GRAPHICAL_CASES, HEADER, REGISTRATION
from test_native_profiles import ENGINE


def statements(text):
    # These generated files use only standalone banner lines and IWYU comments.
    # Keep directives, braces and every executable statement in their original scope.
    result = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("// IWYU pragma: "):
            continue
        if line.startswith("/*") and line.endswith("*/") and "*/" not in line[:-2]:
            continue
        result.append(line)
    return result


class NativeRegistrationSourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.dict(sys.modules))
        self.generator = importlib.import_module("native_generate")

    def assert_dispatch(self, files, modules):
        self.assertEqual(set(files), {HEADER, REGISTRATION})
        self.assertEqual(statements(files[HEADER]), [
            "#pragma once",
            *(f"#define MODULE_{name.upper()}_ENABLED" for name in sorted(modules)),
        ])
        self.assertEqual(statements(files[REGISTRATION]), [
            '#include "register_module_types.h"',
            '#include "modules/modules_enabled.gen.h"',
            *(f'#include "modules/{name}/register_types.h"' for name in modules),
            "void initialize_modules(ModuleInitializationLevel p_level) {",
            *(f"initialize_{name}_module(p_level);" for name in modules),
            "}",
            "void uninitialize_modules(ModuleInitializationLevel p_level) {",
            *(f"uninitialize_{name}_module(p_level);" for name in reversed(modules)),
            "}",
        ])

    def test_reviewed_registration_bodies(self):
        # Use the independent dependency-order model and real authored file markers.
        for name, mode, extras in GRAPHICAL_CASES:
            for platform in ("linux", "windows"):
                with self.subTest(profile=name, mode=mode, platform=platform):
                    selection = platform_selection(name, mode, extras, platform)
                    expected = tuple(selection["modules"])
                    result = self.generator.render(ENGINE, selection)
                    self.assertIs(result["enabled"], False)
                    self.assertIs(result["product_enabled"], False)
                    self.assert_dispatch(result["files"], expected)

    def test_preserved_call_lists_do_not_prove_dispatch(self):
        selection = platform_selection("native_template_release", "release", set(), "linux")
        expected = tuple(selection["modules"])
        files = self.generator.render(ENGINE, selection)["files"]
        self.assert_dispatch(files, expected)
        # Each alteration preserves the lists of matching defines, includes and calls.
        for path, original, changed in (
            (HEADER, "#define MODULE_ZIP_ENABLED", "#define MODULE_ZIP_ENABLED\n#undef MODULE_ZIP_ENABLED"),
            (REGISTRATION, "void initialize_modules(", "void unused_modules("),
            (REGISTRATION, "void uninitialize_modules(", "void unused_cleanup("),
            (REGISTRATION, "initialize_zip_module(p_level);",
             "#if 0\n\tinitialize_zip_module(p_level);\n#endif"),
            (REGISTRATION, "uninitialize_zip_module(p_level);",
             "return;\n\tuninitialize_zip_module(p_level);"),
        ):
            with self.subTest(change=changed):
                self.assertIn(original, files[path])
                altered = files[path].replace(original, changed, 1)
                with self.assertRaises(AssertionError):
                    self.assert_dispatch({**files, path: altered}, expected)


if __name__ == "__main__":
    unittest.main()
