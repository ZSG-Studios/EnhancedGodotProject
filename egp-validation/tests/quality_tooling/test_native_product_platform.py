"""Portable execution of the native desktop platform adapter's data contract."""

import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
SPEC = Path(__file__).with_name("native_product_platform_spec.lua")


class NativeProductPlatformTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case):
        fixture = {
            "root": ROOT.as_posix(),
            "case": case,
            "profiles": json.loads((ROOT / "egp-engine/xmake/target_profiles.json").read_text(encoding="utf-8")),
            "protocols": json.loads(
                (ROOT / "egp-tools/xmake/platforms/wayland-protocols.json").read_text(encoding="utf-8")
            ),
        }
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_linux_profiles_and_display_backends(self):
        self.exercise("linux")

    def test_windows_entry_shim_resources_and_modes(self):
        self.exercise("windows")

    def test_composition_preserves_platform_source_options(self):
        self.exercise("compose")

    def test_rejected_platform_mode_and_feature_options(self):
        self.exercise("rejections")


if __name__ == "__main__":
    unittest.main()
