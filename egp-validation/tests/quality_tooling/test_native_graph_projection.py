"""Verify the pure graph projection of a matched template declaration."""

import ctypes
import os
import re
import unittest

from test_native_generate import PROVIDERS
from test_native_object_flow import HELPERS, HERE, MODULES
from test_native_profiles import DEBUG_MODULES, RUNTIME_MODULES, registration_order
from test_native_wayland_helper import lua_literal, run_lua51


TEMPLATE_VENDORS = """
astcenc basis-universal bcdec brotli clipper2 embree-sse2 etcpak freetype fsr2 glslang graphite
harfbuzz icu4c jpeg-12 jpeg-8 jpeg-common jolt-physics libktx libogg libpng libtheora libvorbis
libwebp manifold mbedtls mbedtls-platform meshoptimizer minizip misc msdfgen openxr pcre2 psa-crypto
qoa re-spirv recast rvo2-2d rvo2-3d sdl spirv-reflect thorvg tinyexr ufbx vhacd volk vulkan-allocator
zlib zstd
""".split()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise AssertionError(f"Expected one fixture boundary for {old!r}")
    return text.replace(old, new, 1)


class NativeGraphProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        provider = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not provider:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(provider)
        extra = ("native_graph_projection", "native_graph_comparison",
                 "native_registration_plan", "native_service_profiles")
        modules = {name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig") for name in (*MODULES, *extra)}
        flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        setup, marker, _ = flow.partition("\nlocal verified = ")
        if not marker:
            raise AssertionError("Expected the matched-plan boundary before object verification")
        setup = replace_once(setup, "local selection =",
                             'service = import("native_service_profiles").profiles()[name]\nlocal selection =')
        setup = replace_once(setup, 'modules={"bcdec", "jpg", "mp3"}', "modules=table.copy(fixture.order)")
        setup = replace_once(setup, "modules=selection.modules,", "modules=table.copy(selection.modules),")
        setup = replace_once(setup, "files={file}, includedirs={}", "files={file}, includedirs={}, exports={}")
        setup, count = re.subn(r"local names = \{[^{}]+\}(?=\nlocal recipes)", "local names = " + lua_literal(TEMPLATE_VENDORS), setup)
        if count != 1:
            raise AssertionError("Expected one synthetic recipe-name inventory")
        spec = (HERE / "native_graph_projection_spec.lua").read_text(encoding="utf-8-sig")
        before_plan, marker, checks = spec.partition("\n-- Projection checks\n")

        if not marker:
            raise AssertionError("Expected the projection-check boundary")
        setup = replace_once(setup, "local plan = ", before_plan + "\nlocal plan = ")
        setup = replace_once(setup, '#plan.missing_generated == (case=="partial" and 1 or 0)',
                             '#plan.missing_generated == (case=="partial" and 2 or 0)')
        cls.program = f"local modules = {lua_literal(modules)}\n{setup}\n{checks}"
        reserved = {"camera", "mbedtls", "openxr", "tilemap", "zip"}
        cls.orders = {}
        for mode, extras in (("debug", DEBUG_MODULES), ("release", set())):
            names = RUNTIME_MODULES | reserved | extras
            cls.orders[mode] = registration_order(names, {module: PROVIDERS.get(module, ()) for module in names})

    def exercise(self, case, *controls):
        for platform in ("linux", "windows"):
            for mode in ("debug", "release"):
                for control in controls:
                    with self.subTest(platform=platform, mode=mode, case=case, control=control):
                        fixture = dict(platform=platform, mode=mode, order=self.orders[mode], case=case, control=control)
                        run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_complete_and_partial_use_the_same_live_declarations(self):
        for case in ("complete", "partial"):
            self.exercise(case, "complete")

    def test_refuses_mismatched_or_missing_prerequisites(self):
        self.exercise("complete", "unmatched", "selection", "core_id", "core_status",
                      "registration_order", "original", "source", "generated", "missing_root")


if __name__ == "__main__":
    unittest.main()
