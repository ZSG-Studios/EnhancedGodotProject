"""Exercise object-input consistency in an isolated local Lua state."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
HELPERS = ROOT / "egp-engine/xmake"
SPEC = Path(__file__).with_name("native_object_inputs_spec.lua")


class NativeObjectInputsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case):
        fixture = {"helpers": HELPERS.as_posix(), "case": case}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_consistency_report_cannot_register_objects(self):
        for case in ("complete", "complete_provider_closure"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_partial_inventory_is_inconsistent(self):
        self.exercise("partial")

    def test_mismatched_inputs_are_inconsistent(self):
        for case in ("configuration", "foreign_plan", "vendor_order", "compile_settings"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_equal_counts_do_not_prove_identity(self):
        for case in ("source_order", "wrong_digest_keys", "wrong_mirror_paths", "counts_only"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_unexpected_profile_is_inconsistent_even_when_names_agree(self):
        self.exercise("unexpected_profile")


if __name__ == "__main__":
    unittest.main()
