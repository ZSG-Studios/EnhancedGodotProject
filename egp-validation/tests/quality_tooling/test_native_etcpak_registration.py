"""Exercise the isolated ETCpak selection and declaration boundary in process."""

import ctypes
import os
import unittest

from test_native_declaration_binding import HELPERS, HERE, MODULES, ROOT
from test_native_wayland_helper import lua_literal, run_lua51


SELECTION_WRITER = """
selection.etcpak_export_templates = fixture.control ~= "default" and true or nil
local saved_selection
local selection_path = join(mirror, "selection.json")
local generated_reply = {
    name=name, mode=mode, platform=plat, enabled=false, product_enabled=false,
    modules=copy(selection.modules), sources=copy(selection.sources),
    files={
        [header]="fixture module header",
        [first[3]]="fixture registration source",
    },
}
cache["core.base.json"] = {
    savefile=function(file, value)
        assert(file == selection_path and not saved_selection)
        saved_selection = copy(value)
    end,
    decode=function(value)
        assert(value == "fixture generator response")
        return copy(generated_reply)
    end,
}
-- Record the adapter's generator boundary without starting a child process.
env.os.iorunv = function(tool, args)
    assert(tool == "fixture-python" and args[3] == "--source" and args[4] == original
        and args[5] == "--selection" and args[6] == selection_path and saved_selection)
    return "fixture generator response"
end
local generated_files = import("registration_writer").generate(original, selection, "fixture-python", selection_path)
assert(generated_files[first[3]] == generated_reply.files[first[3]])
assert(saved_selection ~= selection and saved_selection.etcpak_export_templates == selection.etcpak_export_templates)
local replay_selection = copy(saved_selection)
if fixture.control == "lost_selection" then replay_selection.etcpak_export_templates = nil end
"""

CHECK = """
local macro = "ETCPAK_COMPRESS_ENABLED"
local opted_in = fixture.control ~= "default"
local function unit_defines(units)
    for _, unit in ipairs(units) do
        if unit.relative == etcpak_registration then return unit.options.defines end
    end
    error("ETCpak registration unit missing")
end
assert(table.contains(unit_defines(plan.platform_plan.units), macro) == opted_in)
assert(table.contains(unit_defines(declaration.units), macro) == (opted_in and fixture.control ~= "lost_selection"))
assert(table.contains(declaration.vendor_groups.etcpak.exports.defines, macro)
    == (opted_in and fixture.control ~= "lost_selection"))
assert(not table.contains(declaration.vendor_groups.etcpak.defines, macro))

if fixture.control == "lost_selection" then
    local result = import("native_object_inputs").describe(plan, inputs)
    assert(not result.inventory_consistent and not result.compile_eligible and not result.product_enabled)
    assert(table.contains(result.missing, "unit_inventory") and table.contains(result.missing, "vendor_recipes"))
    return
end

local binding = import("native_object_inputs").describe(plan, inputs)
assert(binding.inventory_consistent and not binding.compile_eligible and not binding.product_enabled)
assert(replayed_plan and replayed_plan.core_configuration_id == id)
plan = replayed_plan
"""

RECORD_CHECK = """
local source = join(mirror, etcpak_registration)
local flags
for _, batch in ipairs(records[#records].batches) do
    for index, file in ipairs(batch.sourcefiles) do
        if file == source then
            assert(not flags and batch.sourcekind == "cxx")
            flags = batch.flags[index]
        end
    end
end
assert(flags and (table.contains(flags, "-D" .. macro) == opted_in))
local expected
if fixture.control == "lost_compile_setting" then
    for index = #flags, 1, -1 do
        if flags[index] == "-D" .. macro then table.remove(flags, index) end
    end
    expected = "Missing or overridden compiler define"
end
local ok, receipt = pcall(import("native_object_commands").check, plan, records)
if expected then
    assert(not ok and tostring(receipt):find(expected, 1, true), tostring(receipt))
else
    assert(ok, receipt)
    assert(receipt.product_enabled == false and receipt.startup_verified == false and receipt.link_verified == false)
end
"""


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise AssertionError(f"Expected one fixture hook for {old!r}")
    return source.replace(old, new, 1)


class NativeEtcpakRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        modules = {name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig")
                   for name in (*MODULES, "native_object_inputs")}
        modules["registration_writer"] = (HELPERS / "native_module_graph.lua").read_text(encoding="utf-8-sig")
        command = (ROOT / "egp-tools/xmake/native_product_plan.lua").read_text(encoding="utf-8-sig")
        flow = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        binding = (HERE / "native_declaration_binding_spec.lua").read_text(encoding="utf-8-sig")
        setup, layout_marker, records = flow.partition("\nlocal layout = ")
        _, verified_marker, records = records.partition("\nlocal verified = ")
        records, check_marker, _ = records.partition("\nlocal expected\n")
        binding, binding_marker, _ = binding.partition("\nlocal function blocked")
        if not all((layout_marker, verified_marker, check_marker, binding_marker)):
            raise AssertionError("Shared object or declaration fixture no longer exposes the required setup")
        setup = replace_once(setup, 'modules={"bcdec", "jpg", "mp3"}', 'modules={"bcdec", "etcpak", "jpg", "mp3"}')
        setup = replace_once(setup, 'local first = {', 'local etcpak_registration = "modules/etcpak/register_types.cpp"\nlocal first = {')
        setup = replace_once(setup, 'graph.native_firstparty =', 'table.insert(first, etcpak_registration)\ngraph.native_firstparty =')
        setup = replace_once(setup, 'local recipes = {}', 'table.insert(names, 4, "etcpak")\nlocal recipes = {}')
        setup = replace_once(setup, 'recipes.bcdec = ', 'recipes.etcpak.exports = {defines={}}\nrecipes.bcdec = ')
        binding = replace_once(binding, 'local options = {', SELECTION_WRITER + '\nlocal options = {')
        binding = replace_once(binding, '["selection.json"] = selection', '["selection.json"] = replay_selection')
        binding = replace_once(binding, 'local declaration, callback, writes', 'local declaration, callback, writes, replayed_plan')
        binding = replace_once(binding, '        return import(module)',
                               '''        return {describe=function(...)
            replayed_plan = import("native_product_plan").describe(...)
            return replayed_plan
        end}''')
        cls.program = (
            f"local modules = {lua_literal(modules)}\nlocal command = {lua_literal(command)}\n"
            + setup + "\n" + binding + "\n" + CHECK + verified_marker + records + "\n" + RECORD_CHECK
        )

    def exercise(self, control):
        for platform in ("linux", "windows"):
            for mode in ("debug", "release"):
                with self.subTest(platform=platform, mode=mode):
                    fixture = {"platform": platform, "mode": mode, "case": "complete", "control": control}
                    run_lua51(self.library, "local fixture = " + lua_literal(fixture) + "\n" + self.program)

    def test_explicit_opt_in_survives_saved_selection_and_replay(self):
        self.exercise("explicit")

    def test_default_selection_omits_compression(self):
        self.exercise("default")

    def test_replay_without_saved_opt_in_fails_inventory_agreement(self):
        self.exercise("lost_selection")

    def test_missing_effective_registration_switch_fails_command_check(self):
        self.exercise("lost_compile_setting")


if __name__ == "__main__":
    unittest.main()
