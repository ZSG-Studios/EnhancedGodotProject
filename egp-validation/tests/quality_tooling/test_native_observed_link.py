"""Check independent link observations after the portable compiler join."""

import unittest

import test_native_object_observations as compiler_fixture
from test_native_wayland_helper import lua_literal, run_lua51


VENDORS = (
    "brotli", "clipper2", "etcpak", "fsr2", "jpeg-12", "jpeg-8", "jpeg-common",
    "libpng", "misc", "pcre2", "qoa", "re-spirv", "sdl", "spirv-reflect",
    "volk", "vulkan-allocator", "zlib", "zstd",
)

LINK_CHECK = """
-- This link ledger was supplied independently of the compiler rows above.
local observed = fixture.observed
local supplied = {}
for i, row in ipairs(observed.targets) do supplied[row.name] = i end
local left = assert(supplied["egp-native-vendor-jpeg-12"])
local right = assert(supplied["egp-native-vendor-jpeg-8"])
local zstd = assert(supplied["egp-native-vendor-zstd"])
local control = fixture.link_control
local reason
local expected_link = copy(observed)
if control == "header_only_omitted" then
    local bcdec = assert(plan.vendors.groups.bcdec)
    assert(bcdec.headeronly and #bcdec.files == 0 and #bcdec.headers > 0)
    assert(not supplied["egp-native-vendor-bcdec"])
    local objects = observed.targets[left].objectfiles
    local alias = windows and objects[1]:upper() or objects[1]
    objects[1] = alias:gsub("/", string.char(92))
    assert(objects[1] ~= expected_link.targets[left].objectfiles[1])
elseif control == "owners_reordered" then
    observed.targets[left], observed.targets[right] = observed.targets[right], observed.targets[left]
    reason = "Mismatched observed object target"
elseif control == "owner_omitted" then
    table.remove(observed.targets, right)
    reason = "Incomplete observed object target list"
elseif control == "outputs_swapped" then
    local a, b = observed.targets[left].objectfiles, observed.targets[right].objectfiles
    assert(a[1] ~= b[1])
    a[1], b[1] = b[1], a[1]
    reason = "Missing or reordered native object in target " .. left
elseif control == "output_omitted" then
    assert(plat == "linux" and #observed.targets[zstd].objectfiles == 2)
    table.remove(observed.targets[zstd].objectfiles, 2)
    reason = "Mismatched observed object target"
else
    assert(control == "complete")
end

local saved_link, saved_projected = copy(observed), copy(projected)
local linked, result = pcall(import("native_link_plan").describe, plan, projected, observed)
assert(equal(observed, saved_link) and equal(projected, saved_projected))
if reason then
    assert(not linked and tostring(result):find(reason, 1, true), tostring(result))
else
    assert(linked, tostring(result))
    assert(result.status == "described" and #result.targets == #observed.targets)
    local count = 0
    for i, supplied_target in ipairs(expected_link.targets) do
        assert(result.targets[i].name == supplied_target.name)
        assert(result.targets[i].name ~= "egp-native-vendor-bcdec")
        assert(equal(result.targets[i].objectfiles, supplied_target.objectfiles))
        for _, object in ipairs(supplied_target.objectfiles) do
            count = count + 1
            assert(result.objectfiles[count] == object)
        end
    end
    assert(#result.objectfiles == count and count == (windows and 26 or 27))
    assert(result.link_output == false)
    flags_disabled(result)
end
"""


def supplied_link(platform, mode):
    """Build the fixture's separate link ledger from authored target slots."""
    windows = platform == "windows"
    system_links = (
        ["kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"]
        if windows else ["pthread", "dl", "rt", "m"]
    )
    targets = [
        {"name": "egp-native-vendor-" + vendor,
         "objectfiles": [f"egp-native-vendor-{vendor}/1.o"]}
        for vendor in VENDORS
    ]
    if not windows:
        targets[-1]["objectfiles"].append("egp-native-vendor-zstd/2.o")
    targets.append({"name": "egp-native-product-objects",
                    "objectfiles": [f"egp-native-product-objects/{slot}.o" for slot in range(1, 9)]})
    return {
        "name": f"native_template_{mode}", "mode": mode, "platform": platform,
        "arch": "x64" if windows else "x86_64", "core_configuration_id": "a" * 64,
        "links": [], "syslinks": system_links, "linkdirs": [], "targets": targets,
    }


class NativeObservedLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = compiler_fixture.NativeObjectObservationTests
        base.setUpClass()
        cls.library = base.library
        prefix, boundary, _ = base.program.partition("\n-- Recipe order is independent")
        if not boundary:
            raise AssertionError("Expected the independent-link boundary in the compiler fixture")
        cls.program = prefix + "\n" + LINK_CHECK

    def exercise(self, control, platforms=("linux", "windows")):
        for platform in platforms:
            mode = "release"
            with self.subTest(platform=platform):
                observed = supplied_link(platform, mode)
                fixture = {
                    "platform": platform, "mode": mode, "case": "complete", "control": "complete",
                    "system_links": observed["syslinks"], "link_control": control, "observed": observed,
                }
                run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_accepts_independent_link_order_after_compiler_join(self):
        self.exercise("complete")

    def test_accepts_path_alias_with_header_only_provider_omitted(self):
        self.exercise("header_only_omitted")

    def test_rejects_reordered_distinct_owners(self):
        self.exercise("owners_reordered")

    def test_rejects_omitted_distinct_owner(self):
        self.exercise("owner_omitted")

    def test_rejects_outputs_swapped_between_distinct_owners(self):
        self.exercise("outputs_swapped")

    def test_rejects_missing_assembly_output_with_its_owner_present(self):
        self.exercise("output_omitted", platforms=("linux",))


if __name__ == "__main__":
    unittest.main()
