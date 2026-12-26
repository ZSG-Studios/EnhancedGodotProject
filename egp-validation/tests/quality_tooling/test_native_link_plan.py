"""Exercise the pure link inventory using recorded compiler observations."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
HELPERS = HERE.parents[2] / "egp-engine/xmake"
SPEC = HERE / "native_link_plan_spec.lua"
OBJECT_SPEC = HERE / "native_object_commands_spec.lua"


class NativeLinkPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)

    def exercise(self, case, platform="linux"):
        setup, marker, _ = OBJECT_SPEC.read_text(encoding="utf-8").partition("local function remove_flag")
        self.assertTrue(marker, "Object command fixture no longer exposes its setup")
        fixture = {"case": case, "platform": platform, "helpers": HELPERS.as_posix(),
                   "helper": (HELPERS / "native_object_commands.lua").as_posix()}
        program = f"local fixture = {lua_literal(fixture)}\n{setup}\n{SPEC.read_text(encoding='utf-8')}"
        run_lua51(self.library, program)

    def test_complete_inventory_on_both_platforms(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("complete", platform)

    def test_exact_target_and_profile_identity(self):
        for case in ("mixed_profile", "mixed_record", "target_order", "missing_target", "unknown_platform"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_missing_or_duplicate_object_inputs(self):
        for case in ("missing_unit", "duplicate_output", "reordered_objects", "missing_observation"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_library_order_and_ownership_are_checked_separately(self):
        for case in ("reordered_libraries", "duplicate_library", "missing_system_library"):
            with self.subTest(case=case):
                self.exercise(case, "windows")

    def test_active_product_is_rejected(self):
        self.exercise("activation")


if __name__ == "__main__":
    unittest.main()
