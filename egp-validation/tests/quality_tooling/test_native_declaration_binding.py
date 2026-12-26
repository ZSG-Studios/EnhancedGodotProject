"""Replay the actual declaration callback and object-input checker in Lua."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_object_flow import MODULES
from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HELPERS = ROOT / "egp-engine/xmake"


class NativeDeclarationBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        setup, marker, _ = flow.partition("\nlocal layout = ")
        if not marker:
            raise AssertionError("Object flow fixture no longer exposes its setup before the layout")
        modules = {
            name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig")
            for name in (*MODULES, "native_object_inputs")
        }
        command = (ROOT / "egp-tools/xmake/native_product_plan.lua").read_text(encoding="utf-8-sig")
        spec = (HERE / "native_declaration_binding_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = f"local modules = {lua_literal(modules)}\nlocal command = {lua_literal(command)}\n{setup}\n{spec}"

    def exercise(self, case):
        for platform in ("linux", "windows"):
            for mode in ("debug", "release"):
                with self.subTest(platform=platform, mode=mode, case=case):
                    fixture = lua_literal({"platform": platform, "mode": mode, "case": case})
                    run_lua51(self.library, f"local fixture = {fixture}\n{self.program}")

    def test_complete_declarations_match_but_cannot_activate_objects(self):
        self.exercise("complete")

    def test_partial_declarations_remain_incomplete_and_cannot_activate_objects(self):
        self.exercise("partial")


if __name__ == "__main__":
    unittest.main()
