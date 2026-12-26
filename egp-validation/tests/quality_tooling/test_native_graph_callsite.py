"""Check the authored graph call site with an inert receipt transport."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
CALLER = HERE.parents[2] / "egp-tools/xmake/native_product_plan.lua"
TRANSPORT = HERE / "native_product_command_spec.lua"

CONTROLS = """
local function copy(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, item in pairs(value) do result[key] = copy(item) end
    return result
end

local function equal(left, right)
    if type(left) ~= "table" or type(right) ~= "table" then return left == right end
    for key, item in pairs(left) do
        if not equal(item, right[key]) then return false end
    end
    for key in pairs(right) do
        if left[key] == nil then return false end
    end
    return true
end

local base_import, paths_seen, paths_snapshot = import, nil, nil
local projection_calls, projection_imports = 0, 0
local projected = {
    registration={status="described", enabled=false, compile_eligible=false},
    comparison={schema=1, canonical='{"fixture":"unchanged"}', enabled=false, link_eligible=false},
    core_configuration_id=id, core_status=core_state,
}
local failure = "fixture projection rejected live declaration"
local reason = mutate[case] and mutate[case]()
local inputs = {selection, core, plan, sources}
local snapshot = copy(inputs)
plan.stage = "inventory"
snapshot[3].stage = "inventory"
local expected_result = copy(projected)

function import(module, opts)
    if module == "native_graph_projection" then
        projection_imports = projection_imports + 1
        assert(opts.rootdir == engine .. "/xmake" and calls == 1 and #reads == 4 and writes == 0)
        return {describe=function(selected, received_core, received_plan, paths)
            projection_calls = projection_calls + 1
            assert(projection_calls == 1 and rawequal(selected, selection) and rawequal(received_core, core)
                and rawequal(received_plan, plan) and rawequal(paths, paths_seen), "projection input identity changed")
            assert(plan.status == "described" and plan.stage == "inventory" and plan.source_manifest_matched
                and plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false
                and plan.core_configuration_id == id and plan.core_status == core.generation_status)
            assert(equal(inputs, snapshot) and equal(paths, paths_snapshot))
            if fixture.projection_error then error(failure) end
            return projected
        end}
    end
    local api = base_import(module, opts)
    if module == "native_product_plan" then
        return {describe=function(paths, ...)
            paths_seen, paths_snapshot = paths, copy(paths)
            return api.describe(paths, ...)
        end}
    end
    if module == "core.base.json" then
        -- Intercept the handoff. No serializer or real file write runs.
        api.savefile = function(file, report)
            assert(file == output and projection_calls == 1 and projection_imports == 1 and writes == 0)
            assert(report.schema == 1 and report.core_configuration_id == id and report.core_status == core_state)
            assert(report.graph_projection == nil and report.registration == nil and report.comparison == nil)
            writes = writes + 1
        end
    end
    return api
end

assert(loadstring(authored_caller, "authored declaration callback"))()
assert(target_seen and kind_seen and default_seen and calls == 0 and #reads == 0)
assert(projection_calls == 0 and projection_imports == 0)
local ok, result = pcall(callback, {plat=function() return platform end, arch=function() return arch end})
if reason then
    assert(not ok and tostring(result):find(reason, 1, true), tostring(result))
    assert(projection_calls == 0 and projection_imports == 0)
elseif fixture.projection_error then
    assert(not ok and tostring(result):find(failure, 1, true), tostring(result))
    assert(projection_calls == 1 and projection_imports == 1)
else
    assert(ok, tostring(result))
    assert(projection_calls == 1 and projection_imports == 1)
    assert(rawequal(result, projected) and rawequal(result.registration, projected.registration)
        and rawequal(result.comparison, projected.comparison) and equal(result, expected_result))
    assert(result.core_configuration_id == id and result.core_status == core.generation_status)
end
local successful_handoff = not reason and not fixture.projection_error
assert(writes == (successful_handoff and 1 or 0) and printed == (successful_handoff and 1 or 0))
assert(equal(inputs, snapshot))
assert(not paths_seen or equal(paths_seen, paths_snapshot))
"""


class NativeGraphCallsiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        provider = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not provider:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(provider)
        cls.command = CALLER.read_text(encoding="utf-8-sig")
        if 'import("native_graph_projection"' not in cls.command:
            raise AssertionError("Expected the authored graph projection call site")
        transport = TRANSPORT.read_text(encoding="utf-8-sig")
        setup, marker, _ = transport.partition("\nassert(loadfile(fixture.command))()")
        if not marker:
            raise AssertionError("Expected the existing inert transport setup boundary")
        cls.setup = setup

    def exercise(self, platform, comparison, mode, case, *, projection_error=False, mutated_command=None):
        fixture = {
            "platform": platform, "comparison": comparison, "mode": mode, "case": case,
            "action": "generate" if mode == "debug" else "full", "projection_error": projection_error,
            "commit": {"git_hash": "b" * 40, "git_timestamp": 1},
        }
        command = self.command if mutated_command is None else mutated_command
        program = f"local fixture = {lua_literal(fixture)}\nlocal authored_caller = {lua_literal(command)}\n"
        run_lua51(self.library, program + self.setup + "\n" + CONTROLS)

    def test_forwards_complete_and_partial_live_declarations_by_reference(self):
        for platform in ("linux", "windows"):
            for comparison, mode in (("editor", "debug"), ("editor", "release"),
                                     ("template_debug", "debug"), ("template_release", "release")):
                for case in ("complete", "partial"):
                    with self.subTest(platform=platform, comparison=comparison, mode=mode, case=case):
                        self.exercise(platform, comparison, mode, case)

    def test_refuses_stale_receipts_and_unmatched_plans_before_projection(self):
        for platform in ("linux", "windows"):
            for case in ("wrong_identity", "coherent_stale_id", "bad_counts", "stale_same_count_manifest",
                         "unsupported_plan", "unmatched_plan", "missing_match_flag", "active_plan", "wrong_plan_id"):
                with self.subTest(platform=platform, case=case):
                    self.exercise(platform, "template_release", "release", case)

    def test_propagates_projection_failure_without_handoff(self):
        for platform in ("linux", "windows"):
            for case in ("complete", "partial"):
                with self.subTest(platform=platform, case=case):
                    self.exercise(platform, "template_debug", "debug", case, projection_error=True)

    def test_rejects_copied_layout_at_call_boundary(self):
        call = ".describe(selection, core, plan, paths)"
        self.assertEqual(self.command.count(call), 1)
        mutated = self.command.replace(call, ".describe(selection, core, plan, table.copy(paths))", 1)
        with self.assertRaisesRegex(AssertionError, "projection input identity changed"):
            self.exercise("linux", "template_release", "release", "complete", mutated_command=mutated)


if __name__ == "__main__":
    unittest.main()
