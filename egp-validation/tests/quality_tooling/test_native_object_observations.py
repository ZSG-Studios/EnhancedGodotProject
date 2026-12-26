"""Join trusted synthetic compile observations through the inactive object and link APIs."""

import ctypes
import os
import unittest

from test_native_object_flow import HELPERS, HERE, MODULES
from test_native_wayland_helper import lua_literal, run_lua51


class NativeObjectObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        names = (*MODULES, "native_object_observations", "native_link_plan")
        modules = {name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig") for name in names}
        flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        setup, marker, _ = flow.partition("\nlocal expected\n")
        if not marker:
            raise AssertionError("Expected the original object-flow check boundary")
        substitutions = (
            ('includedirs={}, links={}, sources=absolute(desktop)',
             'includedirs={}, links=fixture.system_links, sources=absolute(desktop)'),
            ('modules={"bcdec", "jpg", "mp3"}', 'modules={"bcdec", "etcpak", "jpg", "mp3"}'),
            ('graph.native_firstparty =', 'local etcpak = "modules/etcpak/register_types.cpp"\n'
             'table.insert(first, etcpak)\ngraph.native_firstparty ='),
            ('local recipes = {}', 'table.insert(names, 4, "etcpak")\nlocal recipes = {}'),
            ('recipes.bcdec = ', 'recipes.etcpak.exports = {defines={}}\nrecipes.bcdec = '),
            ('local layout = ', 'selection.etcpak_export_templates = true\nlocal layout = '),
        )
        for old, new in substitutions:
            if setup.count(old) != 1:
                raise AssertionError(f"Expected one object-flow hook for {old!r}")
            setup = setup.replace(old, new, 1)
        spec = (HERE / "native_object_observations_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = f"local modules = {lua_literal(modules)}\n{setup}\n{spec}"

    def exercise(self, *controls, platforms=("linux", "windows")):
        libraries = {
            "linux": ["pthread", "dl", "rt", "m"],
            "windows": ["kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"],
        }
        for platform in platforms:
            for mode in ("debug", "release"):
                for control in controls:
                    with self.subTest(platform=platform, mode=mode, control=control):
                        fixture = dict(platform=platform, mode=mode, case="complete",
                                       system_links=libraries[platform], control=control)
                        run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_shuffled_observations_preserve_ordered_batches(self):
        self.exercise("complete")

    def test_rejects_unmatched_or_repeated_observations(self):
        self.exercise("owner", "family", "kind", "id", "duplicate", "missing", "surplus",
                      "duplicate_object", "wrong_object", "missing_flags")

    def test_windows_requires_empty_resource_flags(self):
        self.exercise("nonempty_rc", platforms=("windows",))

    def test_requires_explicit_assembly_metadata(self):
        self.exercise("assembly", "case_sensitive", platforms=("linux",))

    def test_independent_link_observation_retains_recipe_order(self):
        self.exercise("link_order")


if __name__ == "__main__":
    unittest.main()
