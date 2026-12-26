"""Execute the authored product-plan composer with isolated Lua providers."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "egp-engine/xmake/native_product_plan.lua"
SPEC = Path(__file__).with_name("native_product_plan_spec.lua")


class NativeProductPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case, platform="linux", **fields):
        fixture = {"plan": PLAN.as_posix(), "case": case, "platform": platform, **fields}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_one_spec_and_disabled_activation(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("describe", platform)

    def test_different_owners_cannot_repeat_a_source(self):
        for case, platform in (("duplicate_unit", "linux"), ("alias", "windows"),
                               ("vendor_collision", "linux"), ("duplicate_object", "linux")):
            with self.subTest(case=case):
                self.exercise(case, platform)

    def test_paired_jpeg_variants_share_a_source(self):
        self.exercise("jpeg_pair")

    def test_profile_and_core_mismatches(self):
        for case in ("platform_mismatch", "vendor_mismatch", "module_order", "unowned_core"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_generated_core_requires_independently_matched_identity(self):
        for platform in ("linux", "windows"):
            for status in ("complete", "partial"):
                with self.subTest(platform=platform, status=status):
                    self.exercise("generated_core", platform, status=status)

    def test_missing_or_wrong_authored_fingerprints(self):
        for case in ("missing_fingerprint", "wrong_fingerprint"):
            for key in ("COPYRIGHT.txt", "LICENSE.txt", "README.md", "inventory.json"):
                with self.subTest(case=case, key=key):
                    self.exercise(case, key=key)
        self.exercise("missing_fingerprint_file")
        self.exercise("missing_fingerprint_table")

    def test_invalid_generation_identity_stops_before_vendor_description(self):
        for invalid in ("missing_expected", "wrong_expected", "missing_generated", "malformed",
                        "incomplete", "failed"):
            with self.subTest(invalid=invalid):
                self.exercise("invalid_generation_identity", invalid=invalid)
        self.exercise("missing_expected_core")

    def test_missing_prerequisites(self):
        for case in ("missing_core", "missing_outputs", "missing_recipe"):
            with self.subTest(case=case):
                self.exercise(case)


if __name__ == "__main__":
    unittest.main()
