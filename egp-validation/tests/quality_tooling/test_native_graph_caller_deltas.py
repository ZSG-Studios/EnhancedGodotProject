"""Compare real projection receipts returned by the inert product-plan caller."""

from hashlib import sha256
import json
import unittest

import test_native_graph_projection as projection
from test_native_declaration_binding import HERE, ROOT
from test_native_graph_comparison import capture_lua_bytes
from test_native_wayland_helper import lua_literal


class NativeGraphCallerDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = projection.NativeGraphProjectionTests
        base.setUpClass()
        cls.library = base.library
        cls.order = base.orders["release"]
        modules, separator, rest = base.program.partition("\n")
        setup, plan_boundary, _ = rest.partition("\nlocal plan = ")
        binding, binding_boundary, _ = (HERE / "native_declaration_binding_spec.lua").read_text(
            encoding="utf-8-sig"
        ).partition("\nlocal snapshot = ")
        if not all((separator, plan_boundary, binding_boundary)):
            raise AssertionError("Expected the existing pure composer and caller fixture boundaries")

        setup = projection.replace_once(
            setup, 'join(layout.original, "platform/linuxbsd/wayland/protocol/demo.xml")',
            'join(spec.input_root, "platform/linuxbsd/wayland/protocol", fixture.wayland_xml)',
        )
        setup = projection.replace_once(
            setup, 'is_absolute = function(p) return p:sub(1, 1) == "/" end',
            'is_absolute = function(p) return p:sub(1, 1) == "/" or p:match("^%a:/") ~= nil end',
        )
        binding = projection.replace_once(binding, 'local declaration, callback, writes', """
recipes.icu4c.exports.generated_headers = {{
    input=join(original, "thirdparty/icu4c", fixture.vendor_input),
    output="icudata.gen.h", owner="egp-engine-generated",
}}
local declaration, callback, writes
""".strip())
        binding = projection.replace_once(binding, "            return projection_receipt", """
            projection_receipt = import("native_graph_projection").describe(selected, generated, plan, paths)
            return projection_receipt
""".rstrip())
        cls.modules = modules
        cls.setup = setup + "\n" + binding + """
assert(projected.core_configuration_id == id and projected.core_status == "complete")
assert(#projected.registration.initialize == 3 and projected.comparison.schema == 1)
assert(not projected.comparison.product_enabled and not projected.comparison.link_eligible)
assert(declaration.registration == nil and declaration.comparison == nil)
capture_canonical(projected.comparison.canonical)
"""
        cls.caller = (ROOT / "egp-tools/xmake/native_product_plan.lua").read_text(encoding="utf-8-sig")

    def receipt(self, platform, *, root="/fixture", wayland_xml="demo.xml", vendor_input="icudt_godot.dat"):
        fixture = dict(platform=platform, mode="release", case="complete", order=self.order,
                       wayland_xml=wayland_xml, vendor_input=vendor_input)
        program = (f"local fixture = {lua_literal(fixture)}\nlocal command = {lua_literal(self.caller)}\n"
                   + self.modules + "\n" + self.setup.replace("/fixture", root))
        (canonical,) = capture_lua_bytes(self.library, program)
        return canonical

    def assert_different(self, original, changed):
        self.assertNotEqual(original, changed)
        self.assertNotEqual(sha256(original).digest(), sha256(changed).digest())

    def test_same_count_wayland_xml_edit_changes_caller_receipt(self):
        original = self.receipt("linux")
        changed = self.receipt("linux", wayland_xml="other.xml")
        self.assert_different(original, changed)
        before = json.loads(original)
        self.assertEqual(len(before["platform_generator_inputs"]), 3)
        self.assertEqual(before["platform_generator_inputs"][2],
                         {"role": "original", "relative": "platform/linuxbsd/wayland/protocol/demo.xml"})
        before["platform_generator_inputs"][2]["relative"] = "platform/linuxbsd/wayland/protocol/other.xml"
        self.assertEqual(before, json.loads(changed))

    def test_same_size_vendor_input_edit_changes_caller_receipt(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                original = self.receipt(platform)
                changed = self.receipt(platform, vendor_input="other_godot.dat")
                self.assert_different(original, changed)
                before = json.loads(original)
                edges = before["vendor_groups"]["icu4c"]["exports"]["generated_headers"]
                self.assertEqual(edges, [{
                    "input": {"role": "original", "relative": "thirdparty/icu4c/icudt_godot.dat"},
                    "output": {"role": "generated", "relative": "thirdparty/icu4c/icudata.gen.h"},
                    "owner": "egp-engine-generated",
                }])
                edges[0]["input"]["relative"] = "thirdparty/icu4c/other_godot.dat"
                self.assertEqual(before, json.loads(changed))

    def test_workspace_relocation_preserves_caller_receipt(self):
        for platform, root in (("linux", "/second_workspace"), ("windows", "Q:/second_workspace")):
            with self.subTest(platform=platform):
                original = self.receipt(platform)
                relocated = self.receipt(platform, root=root)
                self.assertEqual(original, relocated)
                self.assertEqual(sha256(original).digest(), sha256(relocated).digest())
                self.assertNotIn(b"/fixture/", original)
                self.assertNotIn(root.encode(), relocated)


if __name__ == "__main__":
    unittest.main()
