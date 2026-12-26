"""Offline Zstandard recipe and typed object checks using recording targets."""

import ctypes
import json
import os
import unittest

from test_native_object_flow import HELPERS, HERE, MODULES
from test_native_wayland_helper import lua_literal, run_lua51


DEPENDENCIES = HERE.resolve().parents[2] / "egp-tools/xmake/dependencies"


class NativeZstdObjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        cls.modules = {
            name: (HELPERS / (name + ".lua")).read_text(encoding="utf-8-sig") for name in MODULES
        }
        cls.modules["zstd_engine_recipe"] = (DEPENDENCIES / "engine.lua").read_text(encoding="utf-8-sig")
        recipe_groups = json.loads((DEPENDENCIES / "engine-lists.json").read_text(encoding="utf-8"))["groups"]
        recipe_files = {name: {"files": row["files"]} for name, row in recipe_groups.items() if "files" in row}
        common = (HERE / "native_object_flow_spec.lua").read_text(encoding="utf-8-sig")
        companion = (HERE / "native_zstd_object_spec.lua").read_text(encoding="utf-8-sig")
        recipe, separator, checks = companion.partition("\n-- Typed observation controls\n")
        vendor_hook = "cache.vendor = {validate = function() return recipes end}"
        check_hook = "\nlocal expected\n"
        if not separator or common.count(vendor_hook) != 1 or common.count(check_hook) != 1:
            raise AssertionError("Expected one recipe hook and one validation hook in the object flow")
        setup = common.partition(check_hook)[0]
        target_profiles = json.loads((HELPERS / "target_profiles.json").read_text(encoding="utf-8"))
        substitutions = (
            ('local comparison = "template_" .. mode', 'local comparison = fixture.comparison'),
            ('{mode=mode, plat=plat, arch=arch}', '{mode=mode, plat=plat, arch=arch, egp_engine_target=comparison}'),
            (
                "local service = {name=name, tools=false, debug_features=mode==\"debug\", mode=mode,",
                "local graph = import(\"graph\")\n"
                "local native = import(\"native_profiles\").profiles()[name]\n"
                "local profile = graph.profile()\n"
                "assert(native.tools == profile.tools and native.debug_features == profile.debug_features)\n"
                "assert(not native.mode or native.mode == mode)\n"
                "local service = {name=name, tools=native.tools, debug_features=native.debug_features, mode=native.mode,",
            ),
            (
                'local graph = import("graph")\ngraph.profile = function() return '
                '{name=comparison, tools=false, debug_features=mode=="debug", mode=mode} end',
                "",
            ),
            ('local first = {', 'local exporter = "editor/export/register_exporters.gen.cpp"\nlocal first = {'),
            (
                "graph.native_firstparty = function() return table.copy(first) end",
                "local generated_first = {first[3], api}\n"
                "if native.tools then\n"
                "    table.insert(selection.modules, 2, \"etcpak\")\n"
                "    append(first, {exporter, \"platform/windows/export/export.cpp\", "
                "\"platform/linuxbsd/export/export.cpp\"})\n"
                "    table.insert(generated_first, exporter)\n"
                "end\n"
                "graph.native_firstparty = function() return table.copy(first) end",
            ),
            (
                '"platform/windows/godot_res_template.rc"',
                '(native.tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc")',
            ),
            ('local recipes = {}', 'if native.tools then table.insert(names, 4, "etcpak") end\nlocal recipes = {}'),
            (
                'recipes.bcdec = ',
                'if native.tools then recipes.etcpak.exports = {defines={}} end\nrecipes.bcdec = ',
            ),
            ('table.join({first[3], api},generated)', 'table.join(generated_first,generated)'),
        )
        for old, new in substitutions:
            if setup.count(old) != 1:
                raise AssertionError(f"Expected one profile fixture hook for {old!r}")
            setup = setup.replace(old, new, 1)
        # Keep both JSON providers in memory, scoped to their authored inputs.
        setup = setup.replace(
            'env.import = import',
            'env.import = import\n'
            'env.json = {loadfile = function(file)\n'
            '    assert(file == "/helpers/target_profiles.json")\n'
            '    return target_profiles\n'
            'end}\n'
            'cache["core.base.json"] = env.json',
            1,
        )
        setup = setup.replace(vendor_hook, recipe + "\n" + vendor_hook, 1)
        batch_start = checks.index("assert(#zstd_record.batches == 1)")
        control_start = checks.index('    if control == "omission"', batch_start)
        checks = (
            checks[:batch_start]
            + """assert(#zstd_record.batches == (windows and 1 or 2))
local c_batch = zstd_record.batches[1]
assert(c_batch.sourcekind == "cc" and #c_batch.sourcefiles == #cfiles)
for index, source in ipairs(c_batch.sourcefiles) do
    assert(source == zstd.files[index])
    assert(c_batch.objectfiles[index] == zstd_record.name .. "/" .. index .. ".o")
end

local expected
assert(plan.platform_plan.name == name and plan.platform_plan.tools == native.tools)
if not windows then
    local assembly_batch = assert(zstd_record.batches[2])
    assert(assembly_batch.sourcekind == "as" and #assembly_batch.sourcefiles == 1)
    assert(assembly_batch.sourcefiles[1] == assembly)
    assert(assembly_batch.objectfiles[1] == zstd_record.name .. "/" .. #zstd.files .. ".o")
    local flags = assembly_batch.flags[1]
    assert(#flags == 2 and flags[1] == "-c" and flags[2] == "-m64")

"""
            + checks[control_start:]
        )
        cls.program = (
            "local target_profiles = " + lua_literal(target_profiles) + "\n"
            "local recipe_data = " + lua_literal({"groups": recipe_files}) + "\n" + setup + "\n" + checks
        )

    def exercise(self, platform, *controls, editor=False):
        for mode in ("debug", "release"):
            comparison = "editor" if editor else f"template_{mode}"
            for control in controls:
                with self.subTest(platform=platform, comparison=comparison, mode=mode, control=control):
                    fixture = dict(platform=platform, comparison=comparison, mode=mode, case="complete", control=control)
                    code = "local modules = " + lua_literal(self.modules)
                    code += "\nlocal fixture = " + lua_literal(fixture) + "\n" + self.program
                    run_lua51(self.library, code)

    def test_editor_preserves_platform_recipe(self):
        self.exercise("linux", "complete", editor=True)
        self.exercise("windows", "complete", editor=True)
    def test_linux_accepts_one_ordered_assembly_object(self):
        self.exercise("linux", "complete")

    def test_linux_rejects_invalid_assembly_observations(self):
        self.exercise("linux", "omission", "wrong_owner", "duplicate_object", "wrong_family", "wrong_driver", "wrong_settings")

    def test_windows_keeps_the_c_only_recipe(self):
        self.exercise("windows", "complete")


if __name__ == "__main__":
    unittest.main()
