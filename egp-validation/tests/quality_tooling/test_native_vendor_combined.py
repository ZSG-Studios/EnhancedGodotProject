"""Check the ETCpak consumer and Zstandard assembly across editor inventories."""

import unittest

import test_native_zstd_object as zstd
from test_native_wayland_helper import lua_literal, run_lua51


CONSUMER = """
local decoder = "modules/etcpak/image_decompress_etcpak.cpp"
table.insert(first, decoder)
table.insert(selection.sources, decoder)
"""

OBSERVATION = """
local macro = "ETCPAK_COMPRESS_ENABLED"
local decoder_flags, decoder_declared
for _, unit in ipairs(plan.platform_plan.units) do
    if unit.relative == decoder then
        assert(not decoder_declared and table.contains(unit.options.defines, macro))
        decoder_declared = true
    end
end
for _, batch in ipairs(product_record.batches) do
    for i, source in ipairs(batch.sourcefiles) do
        if source == join(mirror, decoder) then
            assert(not decoder_flags and batch.sourcekind == "cxx")
            decoder_flags = batch.flags[i]
        end
    end
end
assert(decoder_declared and decoder_flags and table.contains(decoder_flags, "-D" .. macro))
assert(table.contains(plan.vendors.groups.etcpak.exports.defines, macro))
if windows then
    assert(control == "complete" and not fixture.omit_macro)
    assert(#zstd_record.batches == 1 and zstd_record.batches[1].sourcekind == "cc")
    assert(#zstd_record.batches[1].sourcefiles == 26 and #zstd_record.batches[1].objectfiles == 26)
end
if fixture.omit_macro then
    assert(expected == nil and #zstd_record.batches == 2)
    for i = #decoder_flags, 1, -1 do
        if decoder_flags[i] == "-D" .. macro then table.remove(decoder_flags, i) end
    end
    expected = "Missing or overridden compiler define"
end
"""


class NativeVendorCombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = zstd.NativeZstdObjectTests
        base.setUpClass()
        cls.library, cls.modules = base.library, base.modules
        source_hook = 'graph.native_firstparty = function() return table.copy(first) end'
        observation_hook = 'local ok, result = pcall(import("native_object_commands").check, plan, records)'
        if base.program.count(source_hook) != 1 or base.program.count(observation_hook) != 1:
            raise AssertionError("Expected one source hook and one checker hook in the Zstandard fixture")
        cls.program = base.program.replace(source_hook, CONSUMER + source_hook, 1).replace(
            observation_hook, OBSERVATION + observation_hook, 1
        )

    def exercise(self, *, platform="linux", control="complete", omit_macro=False):
        fixture = {
            "platform": platform, "comparison": "editor", "mode": "debug", "case": "complete",
            "control": control, "omit_macro": omit_macro,
        }
        program = f"local modules = {lua_literal(self.modules)}\nlocal fixture = {lua_literal(fixture)}\n"
        run_lua51(self.library, program + self.program)

    def test_checks_editor_decoder_and_assembly_together(self):
        self.exercise()

    def test_windows_editor_keeps_decoder_macro_and_c_only_zstandard(self):
        self.exercise(platform="windows")

    def test_rejects_missing_assembly_with_decoder_macro_present(self):
        self.exercise(control="omission")

    def test_rejects_missing_decoder_macro_with_assembly_present(self):
        self.exercise(omit_macro=True)


if __name__ == "__main__":
    unittest.main()
