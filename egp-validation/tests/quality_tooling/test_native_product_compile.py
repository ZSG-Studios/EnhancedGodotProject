"""Run the native first-party compile adapter against inert Lua targets."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
SPEC = Path(__file__).with_name("native_product_compile_spec.lua")


class NativeProductCompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, platform="linux", profile="template", mode="debug", **fields):
        fixture = {"platform": platform, "profile": profile, "mode": mode,
                   "helpers": (ROOT / "egp-engine/xmake").as_posix(), **fields}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8-sig')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run([self.lua, "-"], input=program, text=True, encoding="utf-8",
                                    capture_output=True, cwd=ROOT, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_windows_and_linux_profiles_route_each_mirror_unit_once(self):
        for platform in ("windows", "linux"):
            for profile in ("editor", "template"):
                for mode in ("debug", "release"):
                    with self.subTest(platform=platform, profile=profile, mode=mode):
                        self.exercise(platform, profile, mode)

    def test_independent_eligibility_and_disabled_plan_required(self):
        for bad in ("compile_eligible", "mirror_verified", "generated_verified", "platform_verified",
                    "vendor_exports_verified", "plan_reference", "id", "partial", "eligible_false", "activated"):
            with self.subTest(bad=bad):
                self.exercise(bad=bad)

    def test_mismatched_or_previously_used_target_stays_unmodified(self):
        for bad in ("target_kind", "mode", "used_target", "vendor_mismatch", "platform_activation", "defines"):
            with self.subTest(bad=bad):
                self.exercise(bad=bad)

    def test_invalid_platform_flags_and_missing_or_repeated_sources(self):
        for platform, bad in (("linux", "runtime"), ("windows", "runtime"), ("windows", "shim_isa"),
                              ("linux", "generated"), ("linux", "unit"), ("linux", "duplicate"),
                              ("windows", "duplicate"), ("linux", "vendor")):
            with self.subTest(platform=platform, bad=bad):
                self.exercise(platform, bad=bad)


if __name__ == "__main__":
    unittest.main()
