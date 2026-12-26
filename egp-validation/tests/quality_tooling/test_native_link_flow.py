"""Exercise the declaration-to-link inventory chain with recorded Lua inputs."""

import ctypes
import os
import unittest

from test_native_object_flow import HELPERS, HERE, MODULES
from test_native_wayland_helper import lua_literal, run_lua51


class NativeLinkFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        modules = {
            name: (HELPERS / (name + ".lua")).read_text(encoding="utf-8-sig")
            for name in (*MODULES, "native_link_plan")
        }
        object_flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        provider_slot = "includedirs={}, links={}, sources=absolute(desktop)"
        if object_flow.count(provider_slot) != 1:
            raise AssertionError("Expected one desktop input provider slot in the object flow fixture")
        object_flow = object_flow.replace(
            provider_slot,
            "includedirs={}, links=fixture.system_links, sources=absolute(desktop)",
            1,
        )
        link_flow = (HERE / "native_link_flow_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = f"local modules = {lua_literal(modules)}\n{object_flow}\n{link_flow}"

    def exercise(self, failure=None):
        platform_libraries = {
            "linux": ["pthread", "dl", "rt", "m"],
            "windows": ["kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"],
        }
        for platform, libraries in platform_libraries.items():
            for mode in ("debug", "release"):
                with self.subTest(platform=platform, mode=mode):
                    fixture = dict(platform=platform, mode=mode, case="complete", system_links=libraries)
                    if failure:
                        fixture["link_failure"] = failure
                    run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_composed_inventory_counts_and_order(self):
        self.exercise()

    def test_compiler_conflict_prevents_link_description(self):
        self.exercise("compiler")

    def test_stale_equal_count_observation_prevents_link_description(self):
        self.exercise("observation")


if __name__ == "__main__":
    unittest.main()
