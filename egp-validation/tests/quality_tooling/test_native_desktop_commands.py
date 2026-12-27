"""Check the selected desktop compiler argument contract using inert Lua doubles."""

import ctypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ENGINE_BUILD = ROOT / "egp-engine/xmake"
CHECKER = ENGINE_BUILD / "command_check.lua"
PROVIDERS = ENGINE_BUILD / "main_providers.lua"
SPEC = HERE / "native_desktop_command_spec.lua"


class NativeDesktopCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

        manifest = PROVIDERS.read_text(encoding="utf-8-sig")
        files = re.findall(r'"(core/egp_world/[a-z0-9_/]+\.cpp)"', manifest)
        if len(files) != 31 or len(set(files)) != 31:
            raise AssertionError("Expected 31 distinct selected desktop provider files")
        if files[2:5] != [
            "core/egp_world/bridge/provider/editor_mixed.cpp",
            "core/egp_world/bridge/provider/editor_document_host.cpp",
            "core/egp_world/change_set.cpp",
        ]:
            raise AssertionError("Expected editor_document_host.cpp after editor_mixed.cpp")
        cls.program = (
            f"local provider_files = {lua_literal(files)}\n"
            + CHECKER.read_text(encoding="utf-8-sig")
            + "\n"
            + SPEC.read_text(encoding="utf-8-sig")
        )

    def check_commands(self, cases):
        program = f"local command_cases = {lua_literal(cases)}\n{self.program}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                cwd=ROOT, capture_output=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_editor_and_template_command_profiles(self):
        self.check_commands("profiles")

    def test_selected_desktop_command_boundaries(self):
        self.check_commands("boundaries")


if __name__ == "__main__":
    unittest.main()
