"""Portable declaration-to-command model. No xmake, compiler or child process."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).parent
HELPERS = Path(__file__).resolve().parents[3] / "egp-engine/xmake"
MODULES = (
    "graph", "paths", "warnings", "native_profiles", "native_product_sources",
    "native_product_platform", "native_product_vendors", "native_product_plan",
    "native_product_compile", "native_vendor_apply", "native_object_plan", "native_object_commands",
)


class NativeObjectFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        # Only authored test and module text enters Lua. All project data is synthetic.
        modules = {name: (HELPERS / (name + ".lua")).read_text(encoding="utf-8-sig") for name in MODULES}
        cls.program = "local modules = " + lua_literal(modules) + "\n" + (
            HERE / "native_object_flow_spec.lua"
        ).read_text(encoding="utf-8-sig")

    def cases(self, *cases):
        for platform in ("linux", "windows"):
            for mode in ("debug", "release"):
                for case in cases:
                    with self.subTest(platform=platform, mode=mode, case=case):
                        fixture = dict(platform=platform, mode=mode, case=case)
                        run_lua51(self.library, "local fixture = " + lua_literal(fixture) + "\n" + self.program)

    def test_callbacks_preserve_order_and_file_settings(self):
        self.cases("complete")

    def test_incomplete_presence_stops_before_callbacks(self):
        self.cases("partial", "missing_vendor", "missing_unit")

    def test_conflicts_cannot_record_success(self):
        self.cases("abi", "vendor_order", "lost_define", "shared_output")


if __name__ == "__main__":
    unittest.main()
