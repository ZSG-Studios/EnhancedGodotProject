"""Exercise the native mirror inventory's pure projection of declared records."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "egp-engine/xmake/native_mirror_inventory.lua"
SPEC = Path(__file__).with_name("native_mirror_inventory_spec.lua")


class NativeMirrorInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case):
        fixture = {"helper": HELPER.as_posix(), "case": case}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_sources_vendors_and_generated_roles(self):
        self.exercise("complete")

    def test_incomplete_inventories_retain_distinct_origins_and_flags(self):
        for case in ("missing_nested", "stale_engine", "missing_compression"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_manifest_claims_must_match_profile_count_and_order(self):
        for case in ("wrong_profile", "short_manifest", "reordered_manifest"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_repeated_or_conflicting_generated_claims(self):
        for case in ("repeated_generated", "authored_overlap", "unplanned_staged"):
            with self.subTest(case=case):
                self.exercise(case)


if __name__ == "__main__":
    unittest.main()
