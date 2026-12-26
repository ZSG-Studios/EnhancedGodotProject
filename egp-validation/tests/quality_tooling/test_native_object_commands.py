"""Check the object command validator with authored compile-switch records."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "egp-engine/xmake/native_object_commands.lua"
SPEC = Path(__file__).with_name("native_object_commands_spec.lua")


class NativeObjectCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case, platform):
        fixture = {"helper": HELPER.as_posix(), "case": case, "platform": platform}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_complete_objects_on_both_platforms(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("complete", platform)

    def test_units_match_by_identity_but_targets_follow_plan_order(self):
        for case in ("reordered_units", "reordered_targets"):
            with self.subTest(case=case):
                self.exercise(case, "linux")

    def test_incomplete_or_repeated_membership(self):
        for case in ("partial_plan", "missing_unit", "short_batch", "repeated_unit", "repeated_object"):
            with self.subTest(case=case):
                self.exercise(case, "linux")

    def test_wrong_abi_and_overrides(self):
        for case, platform in (
            ("wrong_plan_abi", "linux"),
            ("wrong_record_abi", "windows"),
            ("wrong_driver", "linux"),
            ("wrong_crt_override", "windows"),
            ("wrong_linux_bits_override", "linux"),
        ):
            with self.subTest(case=case, platform=platform):
                self.exercise(case, platform)

    def test_per_file_flags_stay_with_their_source(self):
        for case, platform in (
            ("mp3_flag_elsewhere", "linux"),
            ("mp3_define_overridden", "linux"),
            ("required_file_option_missing", "linux"),
            ("wrong_shim_isa", "windows"),
        ):
            with self.subTest(case=case, platform=platform):
                self.exercise(case, platform)

    def test_missing_vendor_group_or_target(self):
        for case in ("missing_vendor_group", "missing_vendor_target"):
            with self.subTest(case=case):
                self.exercise(case, "linux")


if __name__ == "__main__":
    unittest.main()
