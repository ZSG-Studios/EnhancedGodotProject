"""Run the authored profile receipt fragments against isolated Lua fixtures."""

import ctypes
import os
import re
import shutil
import subprocess
import unittest

from test_native_profiles import ROOT, read
from test_native_wayland_helper import lua_literal, run_lua51


BRIDGE = ROOT / "egp-tools/xmake/native_profiles.lua"
FIXTURE = r"""
local writes, directories = {}, 0
local output_path = "/fixture/.egp-data/profile"
local workspace, plat, arch, name, mode = "/fixture", "linux", "x86_64", "native_editor", "debug"
local function get_config(key)
    if key == "egp_profile_output" then return output_path end
    return fixture.config[key]
end
path = {join = function(...) return table.concat({...}, "/") end,
        is_absolute = function(value) return value:sub(1, 1) == "/" end}
os.isdir = function() return false end
os.isfile = function() return false end
os.mkdir = function(p)
    assert(p == output_path, "unexpected fixture output directory")
    directories = directories + 1
end
local function import(module)
    if module == "layout" then
        return {generated_root = function(root) return root .. "/.egp-data" end,
                contained_path = function(candidate) return candidate end}
    end
    assert(module == "core.base.json", "unexpected fixture import")
    return {savefile = function(file, receipt)
        assert(file == output_path .. "/status.json" and directories == 1)
        local snapshot = {}
        for key, value in pairs(receipt) do snapshot[key] = value end
        writes[#writes + 1] = snapshot
    end}
end

local function selected_action()
%s
    if fixture.finish then
        receipt.core_status = fixture.finish.core
        receipt.source_manifest_status = fixture.finish.manifest
%s
    end
end

local ok, failure = pcall(selected_action)
if fixture.rejection then
    assert(not ok and tostring(failure):find(fixture.rejection, 1, true), tostring(failure))
    assert(#writes == 0 and directories == 0, "rejected selection created a receipt")
else
    assert(ok, tostring(failure))
    assert(#writes == (fixture.finish and 2 or 1), "wrong save count")
    assert(writes[1].core_action == fixture.expected, "incorrect initial action")
    assert(writes[1].status == "incomplete" and writes[1].stage == "inputs")
    for _, snapshot in ipairs(writes) do
        assert(snapshot.core_action == fixture.expected, "action identity drift")
        assert(snapshot.enabled == false and snapshot.product_enabled == false)
    end
    if fixture.finish then
        assert(writes[2].status == fixture.finish.status and writes[2].stage == "complete")
    end
end
"""


class NativeActionIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = read(BRIDGE)
        cls.initial = re.search(r'(?ms)^        local comparison = get_config\("egp_engine_target"\).*?'
                                r'^        json.savefile\(status, receipt\)$', source)[0]
        cls.final = re.search(r'(?ms)^        receipt.status, receipt.stage = "generated", "complete".*?'
                              r'^        json.savefile\(status, receipt\)$', source)[0]
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.executable = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.executable:
            raise unittest.SkipTest("Requires a local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def check_receipt(self, options, **expectations):
        program = "local fixture = " + lua_literal({"config": options, **expectations}) + "\n"
        program += FIXTURE % (self.initial, self.final)
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run([self.executable, "-"], input=program, text=True,
                                    encoding="utf-8", capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_initial_receipt_records_only_requested_core_action(self):
        for options, expected in (
            ({}, None),
            ({"egp_engine_target": "modules_only", "egp_core_action": "plan"}, None),
            ({"egp_engine_target": "editor"}, "plan"),
            ({"egp_engine_target": "editor", "egp_core_action": "generate"}, "generate"),
            ({"egp_engine_target": "editor", "egp_core_action": "full"}, "full"),
        ):
            with self.subTest(options=options):
                self.check_receipt(options, **({"expected": expected} if expected else {}))

    def test_full_identity_survives_unavailable_optional_outputs(self):
        for core, manifest in (("partial", "missing_generated"), ("complete", "missing_generated")):
            with self.subTest(core=core, manifest=manifest):
                self.check_receipt({"egp_engine_target": "editor", "egp_core_action": "full"},
                                   expected="full", finish={"core": core, "manifest": manifest, "status": "partial"})

    def test_invalid_selection_does_not_create_receipt(self):
        for options, message in (
            ({"egp_core_action": "full"}, "Core generation requires a matching"),
            ({"egp_engine_target": "modules_only", "egp_core_action": "full"}, "Core generation requires a matching"),
            ({"egp_engine_target": "template_release", "egp_core_action": "full"}, "Mismatched comparison profile"),
            ({"egp_engine_target": "editor", "egp_core_action": "generate-full"}, "Unknown core action"),
        ):
            with self.subTest(options=options):
                self.check_receipt(options, rejection=message)


if __name__ == "__main__":
    unittest.main()
