"""Portable tests for the inactive native module registration description."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_generate import PROVIDERS
from test_native_profiles import DEBUG_MODULES, RUNTIME_MODULES, TOOL_MODULES, registration_order
from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
HELPERS = HERE.parents[2] / "egp-engine/xmake"
RESERVED = {"camera", "mbedtls", "openxr", "tilemap", "zip"}


class NativeRegistrationPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        cls.program = "\n".join(
            path.read_text(encoding="utf-8-sig")
            for path in (
                HELPERS / "native_service_profiles.lua",
                HELPERS / "native_registration_plan.lua",
                HERE / "native_registration_plan_spec.lua",
            )
        )
        cls.orders = {}
        for name, extra in (
            ("native_editor", TOOL_MODULES | DEBUG_MODULES),
            ("native_template_debug", DEBUG_MODULES),
            ("native_template_release", set()),
        ):
            names = RUNTIME_MODULES | RESERVED | extra
            cls.orders[name] = registration_order(names, {module: PROVIDERS.get(module, ()) for module in names})

    def exercise(self, case, name="native_template_release", mode="release", platform="linux"):
        fixture = {"case": case, "name": name, "mode": mode, "platform": platform, "order": self.orders[name]}
        run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_initialization_and_reverse_shutdown(self):
        for platform in ("linux", "windows"):
            for name, mode in (
                ("native_editor", "debug"), ("native_editor", "release"),
                ("native_template_debug", "debug"), ("native_template_release", "release"),
            ):
                with self.subTest(platform=platform, name=name, mode=mode):
                    self.exercise("complete", name, mode, platform)

    def test_missing_or_late_provider(self):
        for case in ("missing_provider", "late_provider"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_profile_exclusions(self):
        for case in ("dedicated", "editor_module", "debug_module"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_plan_mismatch_has_no_schedule(self):
        for case in ("core_identity", "core_order", "service_membership", "active_selection"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_arrays_are_independent(self):
        self.exercise("independent", "native_editor")


if __name__ == "__main__":
    unittest.main()
