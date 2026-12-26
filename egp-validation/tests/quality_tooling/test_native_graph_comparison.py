"""Check canonical graph declarations with the inactive product-command fixture."""

import ctypes
from hashlib import sha256
import json
import os
import unittest

from test_native_declaration_binding import HELPERS, HERE, MODULES, ROOT
from test_native_generate import PROVIDERS
from test_native_profiles import RUNTIME_MODULES, registration_order
from test_native_wayland_helper import lua_literal, run_lua51


def capture_lua_bytes(library, program):
    """Expose one fixture callback while using the shared Lua state runner."""
    captured = []
    state_pointer = ctypes.c_void_p
    callback_type = ctypes.CFUNCTYPE(ctypes.c_int, state_pointer)
    read = ctypes.CFUNCTYPE(state_pointer, state_pointer, ctypes.c_int, ctypes.POINTER(ctypes.c_size_t))(
        ("lua_tolstring", library)
    )
    push = library.lua_pushcclosure
    push.argtypes, push.restype = [state_pointer, callback_type, ctypes.c_int], None
    set_field = library.lua_setfield
    set_field.argtypes, set_field.restype = [state_pointer, ctypes.c_int, ctypes.c_char_p], None

    @callback_type
    def capture(state):
        size = ctypes.c_size_t()
        pointer = read(state, 1, ctypes.byref(size))
        if pointer:
            captured.append(ctypes.string_at(pointer, size.value))
        return 0

    class FixtureLibrary:
        def __getattr__(self, name):
            return getattr(library, name)

    def open_libraries(state):
        library.luaL_openlibs.argtypes, library.luaL_openlibs.restype = [state_pointer], None
        library.luaL_openlibs(state)
        push(state, capture, 0)
        set_field(state, -10002, b"capture_canonical")  # Lua 5.1 globals pseudo-index

    fixture_library = FixtureLibrary()
    fixture_library.luaL_openlibs = open_libraries
    run_lua51(fixture_library, program)
    return captured


class NativeGraphComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        provider = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not provider:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(provider)
        names = (*MODULES, "native_graph_comparison", "native_registration_plan", "native_service_profiles")
        modules = {name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig") for name in names}
        flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        setup, marker, _ = flow.partition("\nlocal layout = ")
        binding = (HERE / "native_declaration_binding_spec.lua").read_text(encoding="utf-8-sig")
        binding, binding_marker, _ = binding.partition("\nlocal snapshot = ")
        if not marker or not binding_marker:
            raise AssertionError("Expected existing product command and declaration setup boundaries")
        recipe = "recipes[key] = {name=key, files={file}, includedirs={}"
        if setup.count(recipe) != 1:
            raise AssertionError("Expected one synthetic vendor recipe constructor")
        setup = setup.replace(recipe, recipe + ", exports={}", 1)
        vendor_hook = "cache.vendor = {validate = function() return recipes end}"
        if setup.count(vendor_hook) != 1:
            raise AssertionError("Expected one inert vendor provider hook")
        generator_recipe = """
if fixture.control == "vendor_input" or fixture.control == "generator_alias" then
    local icu_source = join(mirror, "thirdparty/icu4c/icu_fixture.cpp")
    present[icu_source] = true
    table.insert(service.required_vendor_groups, "icu4c")
    recipes.icu4c = {name="icu4c", files={icu_source}, includedirs={}, defines={},
        exports={generated_headers={{input="/fixture/egp-engine/thirdparty/icu4c/icudt_godot.dat",
            output="icudata.gen.h", owner="egp-engine-generated"}}}}
end
"""
        setup = setup.replace(vendor_hook, generator_recipe + vendor_hook, 1)
        command = (ROOT / "egp-tools/xmake/native_product_plan.lua").read_text(encoding="utf-8-sig")
        spec = (HERE / "native_graph_comparison_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = f"local modules = {lua_literal(modules)}\nlocal command = {lua_literal(command)}\n{setup}\n{binding}\n{spec}"
        names = RUNTIME_MODULES | {"camera", "mbedtls", "openxr", "tilemap", "zip"}
        cls.order = registration_order(names, {module: PROVIDERS.get(module, ()) for module in names})

    def exercise(self, platform, control):
        fixture = {"platform": platform, "mode": "release", "case": "complete", "control": control, "order": self.order}
        source = f"local fixture = {lua_literal(fixture)}\n{self.program}"
        return capture_lua_bytes(self.library, source)

    def test_relocation_and_reversed_map_order(self):
        for platform in ("windows", "linux"):
            with self.subTest(platform=platform):
                first, relocated, reversed_map = self.exercise(platform, "relocation")
                self.assertEqual(first, relocated)
                self.assertEqual(first, reversed_map)
                self.assertEqual(len({sha256(item).digest() for item in (first, relocated, reversed_map)}), 1)
                payload = json.loads(first)
                self.assertEqual(payload["schema"], 1)
                self.assertEqual(payload["units"][0]["options"]["cxflags"],
                                 ["-DFIXTURE=é", "-UFIXTURE", "-DFIXTURE=é"])
                self.assertEqual(payload["vendor_groups"]["bcdec"]["headers"],
                                 [{"role": "original", "relative": "vendor/bcdec.h"}])
                self.assertEqual(payload["vendor_groups"]["bcdec"]["exports"]["defines"], ["FIXTURE_HEADER"])
                self.assertNotIn("egp-native-vendor-bcdec", payload["targets"])
                if platform == "windows":
                    self.assertEqual(payload["link"]["msvc_link_flags"][1],
                                     {"option": "/PDB:", "path": {"role": "bin", "relative": "godot.pdb"}})
                else:
                    self.assertIn({"role": "generated", "relative": "platform/linuxbsd/wayland/protocol/demo.gen.c"},
                                  [unit["source"] for unit in payload["units"]])

    def test_equal_count_order_changes_canonical_output(self):
        for platform in ("windows", "linux"):
            for control in ("source_order", "flag_order", "registration_order"):
                with self.subTest(platform=platform, control=control):
                    first, changed = self.exercise(platform, control)
                    self.assertNotEqual(first, changed)
                    self.assertNotEqual(sha256(first).digest(), sha256(changed).digest())

    def test_same_count_wayland_input_changes_alter_receipt(self):
        paths = (
            ("workspace", "egp-tools/xmake/platforms/wayland.py"),
            ("workspace", "egp-tools/xmake/platforms/wayland-protocols.json"),
            ("original", "platform/linuxbsd/wayland/protocol/demo.xml"),
        )
        for index, control in enumerate(("wayland_script", "wayland_manifest", "wayland_xml")):
            with self.subTest(control=control):
                first, changed = self.exercise("linux", control)
                self.assertNotEqual(first, changed)
                self.assertNotEqual(sha256(first).digest(), sha256(changed).digest())
                before, after = json.loads(first), json.loads(changed)
                inputs = before["platform_generator_inputs"]
                self.assertEqual(inputs, [{"role": role, "relative": rel} for role, rel in paths])
                role, relative = paths[index]
                parent, basename = relative.rsplit("/", 1)
                inputs[index] = {"role": role, "relative": f"{parent}/alternate-{basename}"}
                self.assertEqual(before, after)

    def test_same_output_vendor_header_input_change_alters_receipt(self):
        for platform in ("windows", "linux"):
            with self.subTest(platform=platform):
                first, changed = self.exercise(platform, "vendor_input")
                self.assertNotEqual(first, changed)
                self.assertNotEqual(sha256(first).digest(), sha256(changed).digest())
                before, after = json.loads(first), json.loads(changed)
                edges = before["vendor_groups"]["icu4c"]["exports"]["generated_headers"]
                self.assertEqual(edges, [{
                    "input": {"role": "original", "relative": "thirdparty/icu4c/icudt_godot.dat"},
                    "output": {"role": "generated", "relative": "thirdparty/icu4c/icudata.gen.h"},
                    "owner": "egp-engine-generated",
                }])
                edges[0]["input"]["relative"] = "thirdparty/icu4c/alternate.dat"
                self.assertEqual(before, after)

    def test_generator_input_aliases_and_relocation_preserve_receipt(self):
        for platform in ("windows", "linux"):
            with self.subTest(platform=platform):
                first, alias, relocated = self.exercise(platform, "generator_alias")
                self.assertEqual(first, alias)
                self.assertEqual(first, relocated)
                self.assertEqual(len({sha256(item).digest() for item in (first, alias, relocated)}), 1)

    def test_rejects_invalid_declarations(self):
        for platform in ("windows", "linux"):
            for control in ("external", "active", "unmatched", "arch", "registration_identity",
                            "active_registration", "relative_root", "relative_source", "traversal",
                            "absolute_prerequisite", "unit_identity", "duplicate_vendor",
                            "header_only_target", "missing_vendor"):
                with self.subTest(platform=platform, control=control):
                    self.assertEqual(self.exercise(platform, control), [])
        self.assertEqual(self.exercise("windows", "pdb_external"), [])
        self.assertEqual(self.exercise("linux", "pdb_on_linux"), [])


if __name__ == "__main__":
    unittest.main()
