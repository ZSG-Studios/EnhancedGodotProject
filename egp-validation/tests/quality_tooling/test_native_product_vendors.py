"""Emit a standalone Lua regression for the native product vendor adapter.

Run from the integration root: python -B <this file> | lua -
All xmake imports and file observations are local fixture data.
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
ENGINE_XMAKE = ROOT / "egp-engine/xmake"


def lua_literal(value):
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "{" + ", ".join(map(lua_literal, value)) + "}"
    if isinstance(value, dict):
        return "{" + ", ".join(f"[{lua_literal(k)}] = {lua_literal(v)}" for k, v in value.items()) + "}"
    raise TypeError(type(value).__name__)


def emit():
    for name in ("graph", "native_service_profiles", "vendor", "native_product_sources", "native_product_vendors"):
        source = (ENGINE_XMAKE / f"{name}.lua").read_text(encoding="utf-8")
        print(f"local {name}_source = {lua_literal(source)}")
    profiles = json.loads((ENGINE_XMAKE / "target_profiles.json").read_text(encoding="utf-8"))
    recipes = json.loads((ROOT / "egp-tools/xmake/dependencies/engine-modules.json").read_text(encoding="utf-8"))
    jolt = next(group for group in recipes["groups"] if group["name"] == "jolt-physics")
    print(f"local profiles = {lua_literal(profiles)}")
    print(f"local jolt_input = {lua_literal({k: jolt[k] for k in ('defines', 'exports')})}")
    etcpak = next(group for group in recipes["groups"] if group["name"] == "etcpak")
    print(f"local etcpak_input = {lua_literal(etcpak)}")
    print(FIXTURE)


FIXTURE = r'''
local function copy(values)
    local out = {}
    for key, value in pairs(values) do out[key] = value end
    return out
end

local function has(values, expected)
    for _, value in ipairs(values) do if value == expected then return true end end
    return false
end

local function keys(values)
    local result = {}
    for key in pairs(values) do result[#result + 1] = key end
    return result
end

local function same_flags(a, b)
    local lhs, rhs = copy(a), copy(b)
    table.sort(lhs)
    table.sort(rhs)
    return table.concat(lhs, "|") == table.concat(rhs, "|")
end

local function string_path(...)
    return table.concat({...}, "/")
end

local shared = {
    table = setmetatable({copy=copy, contains=has, keys=keys}, {__index=table}),
    os = {
        scriptdir = function() return "/fixture/engine/xmake" end,
        isfile = function(file)
            assert(file == "/fixture/work/egp-tools/xmake/dependencies/engine.lua"
                or file == "/fixture/engine/thirdparty/bcdec/bcdec.h", file)
            return true
        end,
    },
    path = {join=string_path, is_absolute=function(p) return p:sub(1, 1) == "/" end,
        normalize=function(p) return p end},
}
local imports = {}
shared.import = function(name)
    assert(imports[name], "unexpected fixture import: " .. name)
    return imports[name]
end

local function load_module(source, name)
    local env = setmetatable({}, {__index=function(_, key)
        if shared[key] ~= nil then return shared[key] end
        return _G[key]
    end})
    if setfenv then
        setfenv(assert(loadstring(source, name)), env)()
    else
        assert(load(source, name, "t", env))()
    end
    return env
end

local state, current
imports["core.project.config"] = {get=function(key) return state[key] end}
imports["core.base.json"] = {loadfile=function(path)
    if path:match("target_profiles%.json$") then return profiles end
    assert(path:match("engine%-lists%.json$"), path)
    return {groups={harfbuzz={windows_link_sources={}}, icu4c={windows_link_sources={}}}}
end}
imports.paths = {remap=function(file, from, to)
    assert(file:sub(1, #from + 1) == from .. "/", file)
    return to .. file:sub(#from + 1)
end}
imports.native_product_sources = load_module(native_product_sources_source, "native_product_sources.lua")
imports.graph = load_module(graph_source, "graph.lua")
imports.native_service_profiles = load_module(native_service_profiles_source, "native_service_profiles.lua")
imports.native_module_graph = {describe=function(original, name, mode, plat)
    assert(original == current.layout.original and name == current.selection.name)
    assert(mode == state.mode and plat == current.selection.platform)
    return current.expected
end}

local base = {
    "misc", "brotli", "pcre2", "clipper2", "zlib", "zstd", "libpng", "sdl", "qoa",
    "spirv-reflect", "fsr2", "volk", "vulkan-allocator", "re-spirv", "openxr",
    "glslang", "jolt-physics", "jpeg-common", "jpeg-8", "jpeg-12", "bcdec", "etcpak",
}
local function rooted(root, files)
    local result = {}
    for i, file in ipairs(files) do result[i] = string_path(root, file) end
    return result
end

local function ordered(actual, expected)
    assert(#actual == #expected, "unexpected list length: " .. table.concat(actual, ", "))
    for i, value in ipairs(expected) do assert(actual[i] == value, "expected " .. value .. " at " .. i) end
end

local compression = "ETCPAK_COMPRESS_ENABLED"
local last_recipes, cases = {}, 0
imports.engine = {source_groups=function(source, plat, arch, mode, opt)
    assert(source == current.layout.original and plat == current.selection.platform)
    assert(arch == "x86_64" and mode == state.mode)
    assert(opt.vulkan == true and opt.editor == profiles[state.egp_engine_target].tools)
    local all, names = {}, copy(base)
    if opt.editor then names[#names + 1] = "cvtt" end
    last_recipes = {}
    for _, name in ipairs(names) do
        local group = {name=name, files={source .. "/vendor/" .. name .. ".cpp"},
            includedirs={source .. "/vendor"}, defines={}, exports={defines={}}}
        if name == "bcdec" then
            group.files = {}
            group.headeronly = true
            group.headers = {source .. "/thirdparty/bcdec/bcdec.h"}
        elseif name == "volk" or name == "vulkan-allocator" then
            group.defines = plat == "linux"
                and {"VK_NO_PROTOTYPES", "VK_USE_PLATFORM_XLIB_KHR", "VK_USE_PLATFORM_WAYLAND_KHR"}
                or {"VK_NO_PROTOTYPES", "VK_USE_PLATFORM_WIN32_KHR"}
        elseif name == "etcpak" then
            -- vendor.groups caches the editor/default recipe before the native override.
            local exports = etcpak_input.exports
            group.files = rooted(source, etcpak_input.files)
            group.includedirs = rooted(source, etcpak_input.includedirs)
            group.defines = copy(etcpak_input.defines)
            group.exports.includedirs = rooted(source, exports.includedirs)
            group.exports.defines = copy(exports.defines)
            if opt.editor then
                for _, flag in ipairs(exports.defines_editor) do table.insert(group.exports.defines, flag) end
            end
        elseif name == "jolt-physics" then
            group.defines = copy(jolt_input.defines)
            group.exports.defines = copy(jolt_input.exports.defines)
            if opt.editor then
                group.defines[#group.defines + 1] = "JPH_DEBUG_RENDERER"
                group.exports.defines[#group.exports.defines + 1] = "JPH_DEBUG_RENDERER"
            end
        elseif name == "jpeg-8" or name == "jpeg-12" then
            group.files = {source .. "/vendor/jpeg.cpp"}
            group.defines = {"BITS_IN_JSAMPLE=" .. name:sub(6)}
        end
        all[#all + 1] = group
        last_recipes[name] = group
    end
    if current.mutate then current.mutate(all, last_recipes) end
    return all
end}
local vendor = load_module(vendor_source, "vendor.lua")
-- Use real recipe normalization, duplicate group detection and Jolt ABI checks.
-- The file-inventory validator belongs to a different, non-fixture execution.
imports.vendor = {validate=vendor.groups}
local adapter = load_module(native_product_vendors_source, "native_product_vendors.lua")

local function fixture(profile_name, mode, plat, mutate)
    cases = cases + 1
    state = {egp_engine_target=profile_name, mode=mode, egp_graphics="vulkan"}
    local name = "native_" .. profile_name
    local profile = profiles[profile_name]
    local layout = {workspace="/fixture/work", original="/fixture/engine", source="/fixture/mirror/" .. cases}
    layout.generated = layout.source
    local service = {name=name, enabled=false, product_enabled=false, mono=false, gde=false, engine_tests=false,
        tools=profile.tools, debug_features=profile.debug_features, required_vendor_groups={"openxr", "zlib", "zlib"}}
    local modules = {"bcdec", "etcpak", "glslang", "jolt_physics", "jpg"}
    if profile.tools then modules[#modules + 1] = "cvtt" end
    local selection = {name=name, platform=plat, mode=mode, enabled=false, product_enabled=false,
        module_inputs_ready=true, modules=copy(modules), service_profile=service}
    local platform = {name=name, platform=plat, arch=plat == "windows" and "x64" or "x86_64",
        mode=mode, renderer="forward_plus", enabled=false, product_enabled=false,
        source=layout.source, generated=layout.generated, compile={defines={"VK_USE_PLATFORM_XLIB_KHR"}}}
    current = {layout=layout, selection=selection, platform=platform, mutate=mutate,
        expected={module_inputs_ready=true, product_enabled=false, modules=modules, service_profile=service}}
    return current
end

local function describe(f)
    return adapter.describe(f.layout, f.selection, f.platform)
end

for _, item in ipairs({{"editor", "debug", "linux"}, {"template_debug", "debug", "linux"},
                       {"template_release", "release", "windows"}}) do
    local f = fixture(item[1], item[2], item[3])
    local result = describe(f)
    assert(result.graphics == "vulkan" and result.renderer == "forward_plus")
    assert(result.product_enabled == false and result.enabled == false and result.full_vendor_closure_known == false)
    assert(#result.objects == (result.tools and #base or #base - 1))
    for i, name in ipairs(result.objects) do
        assert(i == 1 or result.objects[i - 1] < name)
    end
    assert(result.groups.bcdec.headeronly and not has(result.objects, "bcdec"))
    for _, name in ipairs({"glslang", "volk", "vulkan-allocator", "spirv-reflect", "re-spirv", "fsr2"}) do
        assert(result.groups[name] and has(result.objects, name), name)
    end
    assert((result.groups.cvtt ~= nil) == result.tools)
    local jolt = result.groups["jolt-physics"]
    assert(same_flags(jolt.defines, imports.graph.jolt_defines()))
    assert(same_flags(jolt.exports.defines, imports.graph.jolt_defines()))
    assert(has(jolt.defines, "JPH_DEBUG_RENDERER") == result.tools)
    assert(result.groups["jpeg-8"].files[1] == result.groups["jpeg-12"].files[1])
    assert(result.groups["jpeg-8"].defines[1] ~= result.groups["jpeg-12"].defines[1])
    if result.platform == "linux" then
        for _, name in ipairs({"volk", "vulkan-allocator"}) do
            assert(not has(result.groups[name].defines, "VK_USE_PLATFORM_WAYLAND_KHR"))
            assert(has(last_recipes[name].defines, "VK_USE_PLATFORM_WAYLAND_KHR"))
        end
        f.platform.compile.defines = {"VK_USE_PLATFORM_WAYLAND_KHR"}
        local wayland = describe(f)
        for _, name in ipairs({"volk", "vulkan-allocator"}) do
            assert(has(wayland.groups[name].defines, "VK_USE_PLATFORM_WAYLAND_KHR"))
            assert(not has(wayland.groups[name].defines, "VK_USE_PLATFORM_XLIB_KHR"))
            assert(has(result.groups[name].defines, "VK_USE_PLATFORM_XLIB_KHR"))
        end
    else
        assert(has(result.groups.volk.defines, "VK_USE_PLATFORM_WIN32_KHR"))
    end
end
local function check_etcpak(profile, mode, plat, dirty)
    local f = fixture(profile, mode, plat, function(_, recipes)
        if dirty then
            recipes.etcpak.exports.defines = {"KEEP_Z", compression .. "=0", "KEEP_A", compression, compression}
        end
    end)
    local editor = profile == "editor"
    local cached = vendor.groups(f.layout, plat, "x86_64", mode).etcpak
    local original = dirty and {"KEEP_Z", compression .. "=0", "KEEP_A", compression, compression}
        or (editor and {compression} or {})
    local function check(opt, enabled)
        local selection = copy(f.selection)
        selection.etcpak_export_templates = opt
        local result = adapter.describe(f.layout, selection, f.platform)
        local group = result.groups.etcpak
        assert(has(result.objects, "etcpak") and #group.files == 5)
        ordered(group.files, rooted(f.layout.source, etcpak_input.files))
        ordered(group.includedirs, rooted(f.layout.source, etcpak_input.includedirs))
        ordered(group.exports.includedirs, rooted(f.layout.source, etcpak_input.exports.includedirs))
        ordered(group.defines, {})
        local expected = dirty and {"KEEP_Z", "KEEP_A"} or {}
        if enabled then table.insert(expected, compression) end
        ordered(group.exports.defines, expected)
        assert(group ~= cached and group.exports ~= cached.exports and group.exports.defines ~= cached.exports.defines)
        ordered(cached.exports.defines, original)
    end
    check(nil, editor)
    check(true, true)
    check(false, editor)
    check(nil, editor)
end

for _, plat in ipairs({"linux", "windows"}) do
    for _, dirty in ipairs({false, true}) do
        check_etcpak("editor", "debug", plat, dirty)
        check_etcpak("editor", "release", plat, dirty)
        check_etcpak("template_debug", "debug", plat, dirty)
        check_etcpak("template_release", "release", plat, dirty)
    end
end

local dedicated = adapter.dedicated("linux", "x86_64", "release")
assert(dedicated.product_enabled == false and dedicated.full_vendor_closure_known == false)
assert(#dedicated.objects == 0 and next(dedicated.groups) == nil and #dedicated.unavailable > 0)

local negatives = 0
local function reject(action, diagnostic)
    local ok, error = pcall(action)
    assert(not ok and tostring(error):find(diagnostic, 1, true),
        "expected " .. diagnostic .. ", got " .. tostring(error))
    negatives = negatives + 1
end

reject(function()
    describe(fixture("editor", "debug", "linux", function(all, recipes)
        all[#all + 1] = copy(recipes.volk)
    end))
end, "Duplicate engine vendor group: volk")
reject(function()
    describe(fixture("editor", "debug", "linux", function(all, recipes)
        recipes.volk.files[1] = recipes["vulkan-allocator"].files[1]
    end))
end, "Duplicate native vendor source in vulkan-allocator")
reject(function()
    describe(fixture("editor", "debug", "linux", function(all)
        for i, group in ipairs(all) do
            if group.name == "volk" then table.remove(all, i); return end
        end
    end))
end, "Missing native vendor recipe: volk")
reject(function()
    local f = fixture("editor", "debug", "linux")
    f.platform.arch = "x64"
    describe(f)
end, "Native vendor plans require Windows x64 or Linux x86_64")
reject(function()
    local f = fixture("editor", "debug", "linux")
    f.platform.mode = "release"
    describe(f)
end, "Mismatched native platform and vendor inputs")
reject(function()
    local f = fixture("editor", "debug", "linux")
    state.egp_engine_target = "template_debug"
    describe(f)
end, "Expected matching disabled native graphical profile and vendor ABI")
reject(function()
    local f = fixture("editor", "debug", "linux")
    f.platform.renderer = "mobile"
    describe(f)
end, "Mismatched native platform and vendor inputs")
reject(function()
    describe(fixture("editor", "debug", "linux", function(_, recipes)
        recipes["jolt-physics"].exports.defines = {}
    end))
end, "jolt-physics exports")
reject(function()
    describe(fixture("template_release", "release", "linux", function(_, recipes)
        table.insert(recipes["jolt-physics"].defines, "JPH_DEBUG_RENDERER")
    end))
end, "jolt-physics compiles with")
reject(function()
    local f = fixture("template_debug", "debug", "linux")
    f.selection.etcpak_export_templates = "true"
    describe(f)
end, "etcpak_export_templates must be boolean")
reject(function() adapter.dedicated("linux", "x86_64", "debug") end,
    "Dedicated vendor requirements changed")
print("native product vendor adapter: PASS (3 graphical profiles, 1 dedicated case, " .. negatives .. " negative cases)")
'''


if __name__ == "__main__":
    emit()
