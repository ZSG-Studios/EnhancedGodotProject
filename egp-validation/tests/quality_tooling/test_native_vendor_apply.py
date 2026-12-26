"""Emit a pure Lua recording-target regression for native_vendor_apply.lua.

Run with CPython and an available Lua CLI: python -B <this file> | lua -
The harness never registers or invokes a real xmake target.
"""

from pathlib import Path


ENGINE_XMAKE = Path(__file__).resolve().parents[3] / "egp-engine/xmake"
MODULES = ("native_vendor_apply", "native_profiles", "graph", "warnings", "paths")


def emit():
    for name in MODULES:
        source = (ENGINE_XMAKE / f"{name}.lua").read_text(encoding="utf-8")
        delimiter = "="
        while f"]{delimiter}]" in source:
            delimiter += "="
        print(f"local {name}_source = [{delimiter}[{source}]{delimiter}]")
    print(FIXTURE)


FIXTURE = r'''
local function join(...)
    local result = {}
    for _, values in ipairs({...}) do
        for _, value in ipairs(values) do result[#result + 1] = value end
    end
    return result
end

local function equal(actual, expected, location)
    assert(type(actual) == type(expected), location .. ": type differs")
    if type(expected) ~= "table" then
        assert(actual == expected, ("%s: expected %s, got %s"):format(location, tostring(expected), tostring(actual)))
        return
    end
    for key, value in pairs(expected) do equal(actual[key], value, location .. "." .. tostring(key)) end
    for key in pairs(actual) do assert(expected[key] ~= nil, location .. ": extra key " .. tostring(key)) end
end

local mode, files
local function normalize(path) return path:gsub("\\", "/") end
local imports = {["core.project.config"] = {get = function(key)
    assert(key == "mode", key)
    return mode
end}}
local shared = {
    table = setmetatable({join = join}, {__index = table}),
    os = {
        scriptdir = function() return "/fixture/engine/xmake" end,
        projectdir = function() return "/fixture" end,
        isfile = function(file) return files[normalize(file):lower()] == true end,
    },
    path = {
        join = function(...) return table.concat({...}, "/") end,
        normalize = normalize,
        relative = function(file, root)
            assert(normalize(file):sub(1, #root + 1) == root .. "/", file)
            return normalize(file):sub(#root + 2)
        end,
    },
    import = function(name) return assert(imports[name], "unexpected fixture import " .. name) end,
}
local function load_module(source, name)
    local env = setmetatable({}, {__index = function(_, key)
        if shared[key] ~= nil then return shared[key] end
        return _G[key]
    end})
    if setfenv then setfenv(assert(loadstring(source, name)), env)()
    else assert(load(source, name, "t", env))() end
    return env
end
imports.native_profiles = load_module(native_profiles_source, "native_profiles.lua")
imports.graph = load_module(graph_source, "graph.lua")
imports.warnings = load_module(warnings_source, "warnings.lua")
imports.paths = load_module(paths_source, "paths.lua")
local apply = load_module(native_vendor_apply_source, "native_vendor_apply.lua").apply

local function fixture(plat, group_name)
    mode = plat == "linux" and "debug" or "release"
    local name = plat == "linux" and "native_editor" or "native_template_release"
    local profile = imports.native_profiles.profiles()[name]
    local arch = plat == "linux" and "x86_64" or "x64"
    local root = "/fixture/mirror"
    local surface = plat == "linux" and "VK_USE_PLATFORM_WAYLAND_KHR" or "VK_USE_PLATFORM_WIN32_KHR"
    local compile = {
        includedirs = {root, root .. "/thirdparty/vulkan/include"},
        defines = {"VULKAN_ENABLED", "RD_ENABLED", "FORWARD_RD_ENABLED", surface},
        optimize = "fast", symbols = "none", runtimes = plat == "windows" and "MT" or nil,
        cxflags = {"FIRST_PARTY_CROSS_FLAG"}, cflags = {"FIRST_PARTY_C_FLAG"},
        cxxflags = {"FIRST_PARTY_CXX_FLAG"},
    }
    local group = {
        name = group_name, files = {root .. "/thirdparty/" .. group_name .. "/a.c",
            root .. "/thirdparty/" .. group_name .. "/b.cpp"},
        includedirs = {root .. "/thirdparty/" .. group_name .. "/include"},
        defines = {"VENDOR_FIXTURE=1"}, cxflags = {"FIXTURE_CX"},
        cflags = {"FIXTURE_C"}, cxxflags = {"FIXTURE_CXX"},
        exports = {defines = {"EXPORTED_FOR_CALLERS_ONLY"}},
    }
    if group_name == "sdl" then group.optimize = "fastest" end
    local platform = {
        name = name, mode = mode, platform = plat, arch = arch, renderer = "forward_plus",
        tools = profile.tools, debug_features = profile.debug_features, enabled = false,
        product_enabled = false, startup_verified = false, source = root, generated = root,
        compile = compile,
    }
    local generated = "thirdparty/icu4c/icudata.gen.h"
    local vendors = {
        name = name, mode = mode, platform = plat, arch = arch, renderer = "forward_plus",
        tools = profile.tools, debug_features = profile.debug_features, enabled = false,
        product_enabled = false, graphics = "vulkan", groups = {[group_name] = group},
        objects = {group_name}, generated_inputs = {generated},
    }
    local plan = {status = "described", stage = "inventory", enabled = false, product_enabled = false,
        startup_verified = false, core_status = "complete", required_generated = {generated},
        missing_generated = {}, core_configuration_id = string.rep("a", 64),
        platform_plan = platform, vendors = vendors}
    local eligibility = {plan = plan, core_configuration_id = plan.core_configuration_id,
        compile_eligible = true, mirror_verified = true, generated_verified = true,
        platform_verified = true, vendor_exports_verified = true, vendor_inputs_verified = true}
    files = {[root .. "/" .. generated] = true}
    for _, file in ipairs(group.files) do files[file] = true end

    local target = {calls = {}, values = {}, actual_platform = plat, actual_arch = arch,
        actual_kind = "object", actual_name = "egp-native-vendor-" .. group_name}
    function target:name() return self.actual_name end
    function target:kind() return self.actual_kind end
    function target:plat() return self.actual_platform end
    function target:arch() return self.actual_arch end
    function target:is_plat(value) return self.actual_platform == value end
    function target:data(key) return self.values[key] end
    function target:get(key) return self.values[key] end
    function target:data_set(key, value)
        self.values[key] = value
        self.calls[#self.calls + 1] = {"data_set", key, value}
    end
    function target:set(...) self.calls[#self.calls + 1] = {"set", ...} end
    function target:add(...) self.calls[#self.calls + 1] = {"add", ...} end
    function target:fileconfig_set(...) self.calls[#self.calls + 1] = {"fileconfig_set", ...} end
    return target, plan, eligibility, group, generated
end

local forced = {force = true}
local function expected_calls(plan, name, group)
    local compile = plan.platform_plan.compile
    local plat = plan.platform_plan.platform
    local calls = {
        {"data_set", "egp.native.vendor.group", name},
        {"set", "policy", "build.ccache", false},
        {"set", "languages", "c17", "cxx17"},
        {"set", "symbols", "none"},
        {"add", "includedirs", compile.includedirs, group.includedirs},
        {"add", "defines", compile.defines, group.defines},
        {"set", "optimize", group.optimize or "fast"},
    }
    local platform_calls
    if plat == "linux" then
        platform_calls = {
            {"set", "languages", name == "astcenc" and "gnuxx20" or "gnuxx17"},
            {"add", "cflags", (name == "sdl" or name == "jpeg-8" or name == "jpeg-12")
                and "-std=gnu23" or "-std=gnu17", forced},
            {"add", "defines", "LINUXBSD_ENABLED", "UNIX_ENABLED", "_FILE_OFFSET_BITS=64"},
            {"add", "cxflags", "-pipe", "-ffp-contract=off", "-msse4.2", "-fPIE", forced},
            {"add", "cxxflags", "-fno-exceptions", forced},
        }
    else
        platform_calls = {{"set", "runtimes", "MT"}}
        if name == "astcenc" then platform_calls[#platform_calls + 1] = {"set", "languages", "c17", "cxx20"} end
        if name == "manifold" then platform_calls[#platform_calls + 1] = {"add", "defines", "MANIFOLD_MSVC"} end
        if name == "sdl" then platform_calls[#platform_calls + 1] = {"set", "languages", "clatest", "cxx17"} end
        platform_calls = join(platform_calls, {
            {"add", "defines", "WINDOWS_ENABLED", "WIN32", "_WIN64", "NOMINMAX", "_HAS_EXCEPTIONS=0"},
            {"add", "cxflags", "/utf-8", "/bigobj", forced},
            {"add", "cxflags", {"/permissive-", "/fp:strict"}, forced},
            {"add", "cxxflags", {"/Zc:__cplusplus"}, forced},
        })
        if name == "vulkan-allocator" then
            platform_calls[#platform_calls + 1] = {"add", "cxflags", "/FIwindows.h", forced}
        end
    end
    calls = join(calls, platform_calls, {
        {"add", "cxflags", {"FIXTURE_CX"}, forced},
        {"add", "cflags", {"FIXTURE_C"}, forced},
        {"add", "cxxflags", {"FIXTURE_CXX"}, forced},
        {"data_set", "egp.warnings.applied", true},
    })
    local warnings = imports.warnings.lists(plat)
    calls[#calls + 1] = {"add", "cxflags", warnings.c_and_cxx, forced}
    if plat == "linux" then
        calls[#calls + 1] = {"add", "cflags", warnings.c, forced}
        calls[#calls + 1] = {"add", "cxxflags", warnings.cxx, forced}
    end
    for _, file in ipairs(group.files) do
        calls[#calls + 1] = {"add", "files", file, {always_added = true}}
        calls[#calls + 1] = {"fileconfig_set", file:sub(#"/fixture/" + 1), {always_added = true}}
    end
    return calls
end

local positive = 0
for _, case in ipairs({{"linux", "sdl"}, {"linux", "astcenc"}, {"linux", "jpeg-8"},
                       {"linux", "jpeg-12"}, {"windows", "sdl"}, {"windows", "astcenc"},
                       {"windows", "manifold"}, {"windows", "vulkan-allocator"}}) do
    local plat, name = case[1], case[2]
    local target, plan, eligibility, group = fixture(plat, name)
    apply(target, plan, eligibility, name)
    equal(target.calls, expected_calls(plan, name, group), plat .. "/" .. name)
    local surface = plat == "linux" and "VK_USE_PLATFORM_WAYLAND_KHR" or "VK_USE_PLATFORM_WIN32_KHR"
    equal(target.calls[6], {"add", "defines", {"VULKAN_ENABLED", "RD_ENABLED", "FORWARD_RD_ENABLED", surface},
        {"VENDOR_FIXTURE=1"}}, plat .. "/" .. name .. " filtered defines")
    positive = positive + 1
end

local negative = 0
local function rejected(name, diagnostic, mutate, plat)
    local target, plan, eligibility, group, generated = fixture(plat or "linux", name)
    mutate(target, plan, eligibility, group, generated)
    local count = #target.calls
    local ok, message = pcall(apply, target, plan, eligibility, name)
    assert(not ok and tostring(message):find(diagnostic, 1, true),
        "expected " .. diagnostic .. ", got " .. tostring(message))
    assert(#target.calls == count, "target mutated before rejection")
    negative = negative + 1
end

local name = "sdl"
rejected(name, "Missing verified native vendor inputs", function(_, plan, proof)
    local copy = {}
    for key, value in pairs(plan) do copy[key] = value end
    proof.plan = copy
end)
rejected(name, "Missing verified native vendor inputs", function(_, _, proof)
    proof.core_configuration_id = string.rep("b", 64)
end)
for _, flag in ipairs({"compile_eligible", "mirror_verified", "generated_verified", "platform_verified",
                      "vendor_exports_verified", "vendor_inputs_verified"}) do
    rejected(name, "Missing verified native vendor inputs", function(_, _, proof) proof[flag] = false end)
end
rejected(name, "Expected a complete disabled native product inventory", function(_, plan) plan.core_status = "partial" end)
rejected(name, "Native vendor identity mismatch: renderer", function(_, plan) plan.vendors.renderer = "mobile" end)
rejected(name, "Native vendor target mismatch", function(target) target.actual_arch = "x64" end)
rejected(name, "Expected a fresh isolated vendor object target", function(target, plan, proof)
    apply(target, plan, proof, name)
end)
rejected(name, "Expected a fresh isolated vendor object target", function(target) target.values.files = {"other.cpp"} end)
rejected(name, "Expected one selected vendor object group", function(_, plan)
    plan.vendors.objects = {name, name}
end)
rejected(name, "Expected one selected vendor object group", function(_, plan) plan.vendors.groups[name] = nil end)
rejected(name, "Expected one selected vendor object group", function(_, _, _, group) group.files = {} end)
rejected("bcdec", "Expected one selected vendor object group", function(_, _, _, group) group.headeronly = true end)
rejected(name, "Missing generated vendor input", function(_, plan, _, _, generated)
    files[plan.platform_plan.generated .. "/" .. generated] = nil
end)
rejected(name, "Missing or repeated vendor source", function(_, _, _, group) files[group.files[2]] = nil end)
rejected(name, "Missing or repeated vendor source", function(_, _, _, group)
    group.files[2] = group.files[1]:upper():gsub("/", "\\")
end, "windows")
print(("native vendor target application: PASS (%d target cases, %d negative cases)"):format(positive, negative))
'''


if __name__ == "__main__":
    emit()
