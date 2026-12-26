"""Check that declared graph roots are matched at directory boundaries."""

import unittest

import test_native_graph_comparison as comparison
from test_native_wayland_helper import lua_literal, run_lua51


PREFIX_CONTROLS = """
local function reject(candidate)
    local ok, reason = pcall(describe, candidate, registration, roots)
    assert(not ok and tostring(reason):find("Declared path lies outside its graph roots", 1, true),
        tostring(reason))
end

local sibling_source = copy(plan)
local unit = sibling_source.platform_plan.units[1]
assert(unit.generated == false)
unit.file = roots.mirror .. "-sibling/" .. unit.relative
reject(sibling_source)

if windows then
    -- This path is inside the mirror but outside the specifically required bin root.
    local sibling_pdb = copy(plan)
    local flags = sibling_pdb.platform_plan.link.msvc_link_flags
    assert(flags[2]:sub(1, 5):upper() == "/PDB:")
    flags[2] = "/PDB:" .. roots.bin .. "-sibling/godot.pdb"
    reject(sibling_pdb)
end
"""


class NativeGraphComparisonPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = comparison.NativeGraphComparisonTests
        base.setUpClass()
        cls.library, cls.order = base.library, base.order
        prefix, marker, _ = base.program.partition("\nlocal macro_flags = ")
        if not marker:
            raise AssertionError("Expected the prepared graph comparison fixture boundary")
        cls.program = prefix + "\n" + PREFIX_CONTROLS

    def test_shared_string_prefix_does_not_match_a_declared_root(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                fixture = {"platform": platform, "mode": "release", "case": "complete", "order": self.order}
                run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")


if __name__ == "__main__":
    unittest.main()
