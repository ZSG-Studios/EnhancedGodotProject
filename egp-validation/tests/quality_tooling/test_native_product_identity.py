"""Exercise matched product receipt identity without configuring Xmake."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
HELPERS = ROOT / "egp-engine/xmake"
COMMAND = ROOT / "egp-tools/xmake/native_product_plan.lua"
HARNESS = Path(__file__).with_name("native_product_command_spec.lua")
INVOKE = "assert(loadfile(fixture.command))()"

CHECK_IDENTITY = r"""
-- Use the real callback and both real declaration adapters with typed local seams.
local entry = "platform/linuxbsd/godot_linuxbsd.cpp"
local authored = "main/main.cpp"
local protocol = "platform/linuxbsd/wayland/protocol/example.gen.c"
sources.schema, sources.entry, sources.entry_symbol = 1, entry, "main"
sources.sources = {authored, unit, entry, protocol}
sources.firstparty = {authored, unit}
sources.generated_sources = {unit, protocol}
if case == "swapped_source" then
    sources.sources[1] = "main/replacement.cpp"
    sources.firstparty[1] = sources.sources[1]
elseif case == "source_order" then
    sources.sources[1], sources.sources[2] = sources.sources[2], sources.sources[1]
    sources.firstparty[1], sources.firstparty[2] = sources.firstparty[2], sources.firstparty[1]
elseif case == "generated_order" then
    sources.generated_sources[1], sources.generated_sources[2] = sources.generated_sources[2], sources.generated_sources[1]
elseif case == "wrong_entry_symbol" then
    sources.entry_symbol = "ShimMainCRTStartup"
end

-- Schema 1 never emits tools or debug_features. Only these explicit
-- optional-field controls add them to the producer-shaped fixture.
assert(sources.tools == nil and sources.debug_features == nil)
if case == "synthetic_debug_flag" then
    sources.debug_features = false
elseif case == "matching_optional_flags" then
    sources.tools, sources.debug_features = true, true
end

selection.module_inputs_ready = true
selection.service_profile = {name = name, tools = true, debug_features = true,
    enabled = false, product_enabled = false, mono = false, gde = false, engine_tests = false}
local digest = string.rep("c", 64)
core.modules, core.outputs = selection.modules, required
core.input_sha256 = {["COPYRIGHT.txt"] = digest, ["LICENSE.txt"] = digest,
    ["README.md"] = digest, ["inventory.json"] = digest}

local function profile()
    return {name = name, mode = mode, platform = platform, arch = arch, tools = true,
        debug_features = true, graphics = "vulkan", renderer = "forward_plus",
        enabled = false, product_enabled = false}
end

local vendors = profile()
vendors.groups, vendors.objects, vendors.generated_inputs, vendors.unavailable = {}, {}, {}, {}

local function source(relative, origin, generated)
    return {relative = relative, file = mirror .. "/" .. relative, origin = origin, generated = generated}
end
local platform_units = {
    source(authored, "firstparty", false), source(unit, "firstparty", true),
    source(entry, "platform", false), source(protocol, case == "wrong_origin" and "platform" or "protocol", true),
}

local composed, spec_calls, vendor_calls = nil, 0, 0
local modules = {}
local function import_provider(module)
    assert(modules[module], "unexpected composer import: " .. module)
    return modules[module]
end
local table_api = setmetatable({join = function(left, right)
    local result = {}
    for _, values in ipairs({left, right}) do
        for _, value in ipairs(values) do table.insert(result, value) end
    end
    return result
end}, {__index = table})
modules["core.project.config"] = {get = function(key) return options[key] end}
modules.graph = {
    platform = function(value) assert(value == platform); return value end,
    profile = function() return {name = comparison, tools = true, debug_features = true} end,
    graphics = function() return "vulkan" end,
    optimization = function() return "none" end,
    includes = function() return {} end,
    definitions = function() return {"TOOLS_ENABLED", "DEBUG_ENABLED"} end,
}
modules.native_profiles = {profiles = function()
    local editor = profile()
    editor.mode = nil
    return {[name] = editor}
end}
modules.spec = {describe = function(plat, target_arch, source_root, generated_root, opts)
    assert(plat == platform and target_arch == arch and source_root == mirror and generated_root == mirror)
    assert(opts.accesskit == false and opts.accesskit_sdk == nil)
    assert(opts.x11 == true and opts.wayland == true and opts.libdecor == true)
    spec_calls = spec_calls + 1
    return {sources = {mirror .. "/" .. entry}, generated_sources = {mirror .. "/" .. protocol},
        defines = {"VULKAN_ENABLED", "RD_ENABLED", "FORWARD_RD_ENABLED", "X11_ENABLED", "WAYLAND_ENABLED"},
        includedirs = {}, links = {}}
end}
modules.warnings = {lists = function() return {} end}
modules.native_product_sources = {describe = function(_, selected, spec)
    assert(selected == selection and spec.sources[1] == mirror .. "/" .. entry)
    return {units = platform_units}
end}
modules.native_product_vendors = {describe = function(_, selected, result)
    assert(selected == selection and result.units == platform_units)
    vendor_calls = vendor_calls + 1
    composed = result
    return vendors
end}

local function load_adapter(name)
    local env = setmetatable({
        import = import_provider,
        os = {scriptdir = function() return fixture.helpers end, host = function() return platform end,
            isfile = function() return true end},
        path = {join = path.join, is_absolute = path.is_absolute, normalize = function(value) return value end},
        hash = {sha256 = function() return digest end},
        catch = function(block) return block[1] end,
        try = function(block)
            local ok, err = pcall(block[1])
            if not ok then block[2](err) end
        end,
    }, {__index = {assert = assert, type = type, tostring = tostring, ipairs = ipairs, pairs = pairs, table = table_api}})
    local file = fixture.helpers .. "/" .. name .. ".lua"
    local chunk
    if setfenv then
        chunk = assert(loadfile(file))
        setfenv(chunk, env)
    else
        chunk = assert(loadfile(file, "t", env))
    end
    chunk()
    return env
end

modules.native_product_platform = load_adapter("native_product_platform")
local composer = load_adapter("native_product_plan")
local layout = {workspace = workspace, original = engine, source = mirror, generated = mirror, bin = mirror .. "/bin"}
local function direct(accesskit)
    return composer.describe(layout, selection, {
        arch = arch, core_configuration_id = id, source_manifest = sources, accesskit = accesskit,
    }, core)
end

if case == "accesskit_option" then
    local matched = direct(false)
    assert(matched.status == "described" and matched.source_manifest_matched == true, tostring(matched.reason))
    assert(matched.enabled == false and matched.product_enabled == false and matched.startup_verified == false)
    local rejected = direct(true)
    assert(rejected.status == "unsupported" and rejected.source_manifest_matched == false and
        tostring(rejected.reason):find("Profile excludes AccessKit", 1, true), tostring(rejected.reason))
    assert(spec_calls == 1 and vendor_calls == 1)
else
    local report, result
    local prior_import = import
    function import(module, opts)
        if module == "native_product_plan" then
            return {describe = function(paths, selected, arguments, supplied_core)
                calls = calls + 1
                assert(selected == selection and supplied_core == core and arguments.source_manifest == sources)
                result = composer.describe(paths, selected, arguments, supplied_core)
                return result
            end}
        end
        local provider = prior_import(module, opts)
        if module == "core.base.json" then
            provider.savefile = function(file, value)
                assert(file == output and calls == 1 and report == nil)
                report = value
            end
        end
        return provider
    end

    assert(loadfile(fixture.command))()
    assert(type(callback) == "function" and spec_calls == 0 and calls == 0)
    local ok, err = pcall(callback, {plat = function() return platform end, arch = function() return arch end})
    assert(calls == 1 and spec_calls == 1, tostring(err))
    assert(#sources.sources == #platform_units and #sources.generated_sources == 2)
    assert(sources.core_produced_count == #core.produced_outputs)
    assert(table.concat(reads, ",") == "status.json,selection.json,core-generation.json,sources.json")
    if case == "matching" or case == "matching_optional_flags" then
        assert(ok, tostring(err))
        assert(report and report.units == platform_units and report.compile == composed.compile)
        assert(result.source_manifest_matched == true and vendor_calls == 1)
        assert(result.platform_plan.tools == true and result.platform_plan.debug_features == true)
        for _, flag in ipairs({"enabled", "product_enabled", "startup_verified", "compile_eligible",
                "link_eligible", "compile_output", "link_output"}) do
            assert(report[flag] == false)
        end
    else
        local reasons = {
            generated_order = "Producer generated order differs",
            synthetic_debug_flag = "Producer profile flag differs: debug_features",
            wrong_entry_symbol = "Mismatched Linux producer entry metadata",
        }
        local reason = reasons[case] or "Producer source or origin differs"
        assert(not ok and tostring(err):find(reason, 1, true), tostring(err))
        assert(result.status == "unsupported" and result.stage == "source_manifest" and
            result.source_manifest_matched == false and report == nil and vendor_calls == 0)
    end
end
"""


class NativeProductIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case):
        setup, marker, _ = HARNESS.read_text(encoding="utf-8").partition(INVOKE)
        self.assertTrue(marker, "Shared command harness no longer exposes its setup")
        fixture = {
            "command": COMMAND.as_posix(), "helpers": HELPERS.as_posix(),
            "case": case, "platform": "linux", "comparison": "editor", "mode": "debug", "action": "full",
            "commit": {"git_hash": "0" * 40, "git_timestamp": 1},
        }
        program = f"local fixture = {lua_literal(fixture)}\n{setup}\n{CHECK_IDENTITY}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_matching_source_manifest_stays_ineligible(self):
        self.exercise("matching")

    def test_count_equal_source_swap_is_rejected(self):
        self.exercise("swapped_source")

    def test_count_equal_order_changes_are_rejected(self):
        for case in ("source_order", "generated_order"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_actual_entry_symbol_and_derived_origin_are_checked(self):
        for case in ("wrong_entry_symbol", "wrong_origin"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_synthetic_optional_profile_flags_are_checked_separately(self):
        self.exercise("matching_optional_flags")
        self.exercise("synthetic_debug_flag")

    def test_matched_profile_requires_accesskit_false(self):
        self.exercise("accesskit_option")


if __name__ == "__main__":
    unittest.main()
