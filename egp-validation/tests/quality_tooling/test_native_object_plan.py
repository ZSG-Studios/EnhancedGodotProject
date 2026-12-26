"""Exercise native object registration with inert recording targets."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
HELPERS = ROOT / "egp-engine/xmake"
SUITE = Path(__file__).parent
COMPILE_SPEC = SUITE / "native_product_compile_spec.lua"
SPEC = SUITE / "native_object_plan_spec.lua"


class NativeObjectPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case, platform="linux"):
        setup, marker, _ = COMPILE_SPEC.read_text(encoding="utf-8").partition("local bad = fixture.bad")
        self.assertTrue(marker, "Shared compile fixture no longer exposes its setup")
        fixture = {"helpers": HELPERS.as_posix(), "case": case, "platform": platform,
                   "profile": "editor", "mode": "release"}
        program = f"local fixture = {lua_literal(fixture)}\n{setup}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_complete_plan_configures_separate_objects_in_order(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("complete", platform)

    def test_late_vendor_failure_calls_no_registrars(self):
        self.exercise("missing_last")

    def test_duplicate_source_paths_call_no_registrars(self):
        self.exercise("duplicate_vendor")
        self.exercise("duplicate_engine")

    def test_unsupported_callback_target_is_untouched(self):
        for case in ("wrong_kind", "wrong_name"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_partial_generation_calls_no_registrars(self):
        self.exercise("partial")


if __name__ == "__main__":
    unittest.main()
