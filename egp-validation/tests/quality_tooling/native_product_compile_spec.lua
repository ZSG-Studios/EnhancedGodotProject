-- Exercise the authored settings applicator, paths and warnings with an inert target.
local project, mirror = "/fixture", "/fixture/mirror"
local windows = fixture.platform == "windows"
local tools = fixture.profile == "editor"
local mode = fixture.mode
local debug_features = tools or mode == "debug"
local arch = windows and "x64" or "x86_64"
local id = string.rep("a", 64)
local missing = {}
local present = {}

local function copy(t)
    local out = {}
    for k, v in pairs(t) do out[k] = v end
    return out
end
table.copy = copy
table.unpack = table.unpack or unpack
table.contains = function(t, value)
    for _, item in ipairs(t) do if item == value then return true end end
    return false
end
table.keys = function(t)
    local keys = {}
    for key in pairs(t) do table.insert(keys, key) end
    return keys
end
table.join = function(t) return copy(t) end

local function join(...) return table.concat({...}, "/") end
local function relative(file, root)
    assert(file:sub(1, #root + 1) == root .. "/", "expected fixture-relative path")
    return file:sub(#root + 2)
end
local function normalize(file) return (file:gsub(string.char(92), "/")) end
local env = setmetatable({
    os = {
        scriptdir = function() return fixture.helpers end,
        projectdir = function() return project end,
        isfile = function(file) return present[file] and not missing[file] end,
    },
    path = {join = join, relative = relative, normalize = normalize},
}, {__index = _G})
local function load_helper(name)
    local filename = join(fixture.helpers, name .. ".lua")
    local scope = setmetatable({}, {__index = env})
    local chunk
    if setfenv then
        chunk = assert(loadfile(filename))
        setfenv(chunk, scope)
    else
        chunk = assert(loadfile(filename, "t", scope))
    end
    chunk()
    return scope
end
env.import = function(name, opts)
    if name == "core.project.config" then
        return {get = function(key)
            assert(key == "mode")
            return fixture.bad == "mode" and "invalid" or mode
        end}
    end
    assert(opts.rootdir == fixture.helpers and (name == "paths" or name == "warnings"), name)
    return load_helper(name)
end

local compile = {
    languages = windows and {"c17", "cxx17"} or {"gnuxx17"},
    defines = {"VULKAN_ENABLED", "RD_ENABLED", "FORWARD_RD_ENABLED"},
    optimize = not windows and debug_features and "faster" or "fastest", symbols = "none",
    includedirs = {mirror},
    cflags = windows and {} or {"-std=gnu17"},
    cxflags = windows and {"/fp:strict"} or
        {"-pipe", "-ffp-contract=off", "-fvisibility=hidden", "-msse4.2", "-fPIE"},
    cxxflags = windows and {"/Zc:__cplusplus"} or {"-fno-exceptions"},
    runtimes = windows and "MT" or nil,
}
if tools then
    table.insert(compile.defines, "TOOLS_ENABLED")
    table.insert(compile.defines, "NO_EDITOR_SPLASH")
end
if debug_features then table.insert(compile.defines, "DEBUG_ENABLED") end
if windows then table.insert(compile.defines, "_HAS_EXCEPTIONS=0") end

local shim = "platform/windows/cpu_feature_validation.c"
local units = {}
local function unit(rel, origin, options)
    local file = join(mirror, rel)
    present[file] = true
    options = options or {}
    if windows then options.cxflags = {rel == shim and "/arch:SSE2" or "/d2archSSE42"} end
    table.insert(units, {file = file, relative = rel, origin = origin, options = options})
end
unit("main/main.cpp", "firstparty")
unit("modules/jolt_physics/register_types.cpp", "firstparty", {defines = {"JPH_PROFILE_ENABLED"}})
unit("modules/register_module_types.gen.cpp", "firstparty")
if windows then
    unit(shim, "firstparty")
    unit("platform/windows/godot_windows.cpp", "platform")
else
    unit("platform/linuxbsd/godot_linuxbsd.cpp", "platform")
    unit("platform/linuxbsd/wayland/protocol/demo.gen.c", "protocol")
end
local required_header = "modules/modules_enabled.gen.h"
present[join(mirror, required_header)] = true

local identity = {
    name = tools and "native_editor" or "native_template_" .. mode, mode = mode,
    platform = fixture.platform, arch = arch, tools = tools, debug_features = debug_features,
    renderer = "forward_plus", enabled = false, product_enabled = false,
}
local platform = copy(identity)
platform.compile, platform.units, platform.shim = compile, units, shim
platform.source, platform.generated, platform.startup_verified = mirror, mirror, false

local vendors = copy(identity)
vendors.graphics = "vulkan"
vendors.objects = {"z_object"}
vendors.groups = {
    z_object = {name = "z_object", files = {"/fixture/vendor.cpp"},
        exports = {includedirs = {"/fixture/vendor"}, defines = {"VENDOR_OBJECT"}}},
    a_headers = {name = "a_headers", headeronly = true, files = {},
        exports = {includedirs = {"/fixture/headers"}, defines = {"VENDOR_HEADER"}}},
}

local plan = {
    status = "described", stage = "inventory", core_status = "complete", core_configuration_id = id,
    enabled = false, product_enabled = false, startup_verified = false,
    missing_generated = {}, required_generated = {required_header}, platform_plan = platform, vendors = vendors,
}
local verified = {
    plan = plan, core_configuration_id = id, compile_eligible = true, mirror_verified = true,
    generated_verified = true, platform_verified = true, vendor_exports_verified = true,
}
local t = {calls = {}, tags = {}, files = {}, configs = {}, sets = {}, adds = {}}
function t:kind() return fixture.bad == "target_kind" and "binary" or "object" end
function t:plat() return fixture.platform end
function t:arch() return arch end
function t:is_plat(p) return self:plat() == p end
function t:get(key) assert(key == "files"); return self.files end
function t:data(key) return self.tags[key] end
function t:data_set(key, value)
    self.tags[key] = value
    table.insert(self.calls, "data:" .. key)
end
function t:set(key, ...)
    assert(self.sets[key] == nil, "repeated setting: " .. key)
    self.sets[key] = {...}
    table.insert(self.calls, "set:" .. key)
end
function t:add(key, value, options)
    assert(key == "files" or key == "defines" or key == "includedirs"
        or key == "cflags" or key == "cxflags" or key == "cxxflags", "unexpected target addition: " .. key)
    if key == "files" then table.insert(self.files, value) end
    self.adds[key] = self.adds[key] or {}
    table.insert(self.adds[key], {value, options})
    table.insert(self.calls, "add:" .. key)
end
function t:fileconfig_set(key, options)
    assert(not self.configs[key], "duplicate fileconfig: " .. key)
    self.configs[key] = options
    table.insert(self.calls, "fileconfig:" .. key)
end

local bad = fixture.bad
local reason
if bad then
    if verified[bad] == true then
        verified[bad] = false
        reason = "Missing independent native compile verification"
    elseif bad == "plan_reference" then
        verified.plan = copy(plan)
        reason = "Missing independent native compile verification"
    elseif bad == "id" or bad == "partial" or bad == "eligible_false" or bad == "activated" then
        if bad == "id" then verified.core_configuration_id = string.rep("b", 64) end
        if bad == "partial" then plan.core_status = "partial" end
        if bad == "eligible_false" then plan.compile_eligible = false end
        if bad == "activated" then plan.product_enabled = true end
        reason = "Incomplete native product plan"
    elseif bad == "target_kind" or bad == "mode" or bad == "used_target" then
        if bad == "used_target" then t.files = {"prior.cpp"} end
        reason = "Expected an unused matching native object target"
    elseif bad == "vendor_mismatch" or bad == "platform_activation" then
        if bad == "vendor_mismatch" then vendors.mode = "invalid" else platform.startup_verified = true end
        reason = "Mismatched native product inputs"
    elseif bad == "defines" then
        table.insert(compile.defines, "GD_MONO_HOT_RELOAD")
        reason = "Inconsistent native product defines"
    elseif bad == "runtime" then
        compile.runtimes = "MD"
        reason = windows and "Expected native MSVC settings" or "Expected native Linux settings"
    elseif bad == "generated" then
        missing[join(mirror, required_header)] = true
        reason = "Missing generated input"
    elseif bad == "unit" or bad == "duplicate" then
        if bad == "unit" then
            missing[units[#units].file] = true
        else
            local repeated = copy(units[1])
            if windows then repeated.file = repeated.file:upper():gsub("/", string.char(92)) end
            table.insert(units, repeated)
        end
        reason = "Duplicate, incomplete or missing product unit"
    elseif bad == "shim_isa" then
        units[4].options.cxflags = {"/d2archSSE42"}
        reason = "Wrong per-file Windows ISA"
    elseif bad == "vendor" then
        vendors.groups.z_object = nil
        reason = "Unresolved native vendor group"
    else
        error("unknown fixture: " .. bad)
    end
end

local apply = load_helper("native_product_compile").apply
local ok, result = pcall(apply, t, plan, verified)
if bad then
    assert(not ok and tostring(result):find(reason, 1, true), tostring(result))
    assert(#t.calls == 0 and next(t.tags) == nil, "invalid preflight mutated target")
    return
end

assert(ok, tostring(result))
assert(t.tags["egp.native.compile"] == id and t.tags["egp.warnings.applied"] == true)
assert(t.sets.policy[1] == "build.ccache" and t.sets.policy[2] == false)
assert(t.sets.symbols[1] == "none" and t.sets.optimize[1] == compile.optimize)
assert(t.sets.runtimes == nil or (windows and t.sets.runtimes[1] == "MT"))
assert((t.sets.runtimes ~= nil) == windows)
assert(#t.sets.languages == #compile.languages)
for index, language in ipairs(compile.languages) do assert(t.sets.languages[index] == language) end
for _, key in ipairs({"includedirs", "defines"}) do
    assert(#t.adds[key] == 3 and t.adds[key][1][1] == vendors.groups.a_headers.exports[key]
        and t.adds[key][2][1] == vendors.groups.z_object.exports[key] and t.adds[key][3][1] == compile[key])
end
for _, key in ipairs({"cflags", "cxflags", "cxxflags"}) do
    if #compile[key] > 0 then
        assert(t.adds[key][1][1] == compile[key] and t.adds[key][1][2].force == true)
    end
end
assert(table.contains(t.adds.cxflags[2][1], windows and "/W4" or "-Wall"))
if not windows then
    assert(table.contains(t.adds.cflags[2][1], "-Wenum-conversion"))
    assert(table.contains(t.adds.cxxflags[2][1], "-Wnon-virtual-dtor"))
end
assert(#t.files == #units)
for index, entry in ipairs(units) do
    assert(t.files[index] == join(mirror, entry.relative))
    local registered = t.adds.files[index][2]
    assert(t.configs[relative(entry.file, project)] == registered)
    assert(registered ~= entry.options and registered.always_added and entry.options.always_added == nil)
    for key, value in pairs(entry.options) do assert(registered[key] == value) end
end
assert(plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false)
local before = #t.calls
local repeated, error_message = pcall(apply, t, plan, verified)
assert(not repeated and tostring(error_message):find("Expected an unused matching native object target", 1, true))
assert(#t.calls == before, "second application mutated target")
