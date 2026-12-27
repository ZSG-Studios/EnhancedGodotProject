local engine = fixture.engine
local helpers = engine .. "/xmake"
local world = "core/egp_world/"
local bootstrap = world .. "dedicated_runtime.cpp"
local diagnostic = world .. "dedicated_main.cpp"
local windows = fixture.platform == "windows"
local host = fixture.platform
local selection = {name = "native_dedicated", mode = "release", platform = fixture.platform}
local options = {arch = windows and "x64" or "x86_64"}
local case = fixture.case
local local_inputs = {
    "standalone", "documents", "world_runtime", "tag_snapshot", "sparse_tags", "world", "scheduler", "fixed_step",
    "lifecycle", "system_graph", "type_registry", "component_store", "dedicated_runtime"
}

local function equal_list(actual, expected)
    assert(#actual == #expected, "unexpected number of entries")
    for index, value in ipairs(expected) do
        assert(actual[index] == value, "unexpected entry at " .. index)
    end
end

local function assert_inactive(report)
    for _, name in ipairs({"enabled", "product_enabled", "eligible", "compiled", "linked",
            "startup_verified", "platform_link_closure_verified", "full_vendor_closure_known"}) do
        assert(report[name] == false, "expected explicit false: " .. name)
    end
end

local sources, headers, expected_inputs = {}, {}, {}
for _, stem in ipairs(local_inputs) do
    table.insert(sources, world .. stem .. ".cpp")
    table.insert(headers, world .. stem .. ".h")
end
table.insert(headers, world .. "component_state.h")
table.insert(headers, world .. "runtime_tag_policy.h")
table.insert(headers, world .. "field_migration.h")
table.insert(headers, world .. "cooked_scene.h")
table.insert(headers, world .. "document_history.h")
table.insert(headers, world .. "physics_participant.h")
table.insert(headers, world .. "behavior_player.h")
table.insert(headers, world .. "terrain_identity.h")
assert(#sources == 13 and #headers == 21)
for _, list in ipairs({sources, headers}) do
    for _, relative in ipairs(list) do
        local file = engine .. "/" .. relative
        assert(not expected_inputs[file], "duplicate expected input: " .. relative)
        expected_inputs[file] = true
    end
end

assert(not expected_inputs[engine .. "/" .. world .. "document_history.cpp"])
assert(not expected_inputs[engine .. "/" .. world .. "behavior_player.cpp"])
assert(not expected_inputs[engine .. "/" .. world .. "terrain_identity.cpp"])

local absent, expected_missing = {}, {}
local function omit(relative)
    assert(expected_inputs[engine .. "/" .. relative], "unknown omitted input")
    absent[engine .. "/" .. relative] = true
    table.insert(expected_missing, relative)
end
if case == "missing_world" then
    omit(bootstrap)
elseif case == "missing_tag_input" then
    omit(world .. fixture.missing)
elseif case == "stale_eleven_units" then
    -- The legacy projection has 11 source/header pairs plus component_state.h.
    for _, file in ipairs({"tag_snapshot.cpp", "tag_snapshot.h", "sparse_tags.cpp", "sparse_tags.h",
            "runtime_tag_policy.h", "field_migration.h", "cooked_scene.h", "document_history.h",
            "physics_participant.h", "behavior_player.h", "terrain_identity.h"}) do
        omit(world .. file)
    end
end

local reason
if case == "desktop_profile" then
    selection.name, reason = "native_editor", "Expected the dedicated release profile"
elseif case == "debug" then
    selection.mode, reason = "debug", "Expected the dedicated release profile"
elseif case == "wrong_host" then
    host, reason = "windows", "Dedicated requires native"
elseif case == "wrong_arch" then
    options.arch, reason = "x64", "Dedicated requires native"
elseif case == "entry_override" then
    selection.entry, reason = diagnostic, "Unexpected dedicated selection field"
elseif case == "desktop_option" then
    options.graphics, reason = "vulkan", "Unexpected dedicated option"
elseif case == "missing_providers" then
    reason = "Dedicated provider declarations require review"
elseif case == "missing_vendor" then
    reason = "Expected an unselected vendor candidate"
elseif case == "wrong_abi" then
    reason = "Dedicated World prerequisites disagree with the platform"
elseif case == "provider_enabled" then
    reason = "Expected an inactive dedicated provider inventory"
end

local modules = {}
local imports = {}
local probes = {}
local function import(name, config)
    assert(config.rootdir == helpers)
    assert(modules[name], "unexpected import (desktop and diagnostic paths are excluded): " .. name)
    table.insert(imports, name)
    return modules[name]
end

local allowed = {assert = assert, type = type, pairs = pairs, ipairs = ipairs,
    tostring = tostring, table = table}
local function load_module(name, extra)
    local env = setmetatable(extra or {}, {__index = allowed})
    local file = helpers .. "/" .. name .. ".lua"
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

modules.native_profiles = load_module("native_profiles")
modules.native_service_profiles = load_module("native_service_profiles")
local real_inventory = load_module("native_dedicated_providers").describe
local inventory_calls = 0
modules.native_dedicated_providers = {describe = function(plat, arch, mode)
    inventory_calls = inventory_calls + 1
    local report = real_inventory(plat, arch, mode)
    if case == "missing_providers" then
        report.providers = {}
    elseif case == "missing_vendor" then
        report.vendor_groups["jolt-physics"] = nil
    elseif case == "wrong_abi" then
        report.prerequisites.runtime = "MDd"
    elseif case == "provider_enabled" then
        report.enabled = true
    end
    return report
end}

local plan = load_module("native_dedicated_plan", {
    import = import,
    os = {
        scriptdir = function() return helpers end,
        host = function() return host end,
        isdir = function(pathname) return pathname == engine end,
        isfile = function(file)
            assert(expected_inputs[file], "unexpected authored file probe: " .. file)
            assert(not probes[file], "duplicate authored file probe: " .. file)
            probes[file] = true
            return not absent[file]
        end
    },
    path = {
        join = function(...) return table.concat({...}, "/") end,
        is_absolute = function(value) return value == engine end
    },
    catch = function(handlers) return handlers[1] end,
    try = function(block)
        local ok, err = pcall(block[1])
        if not ok then block[2](err) end
    end
})
local report = plan.describe({original = engine}, selection, options)
assert_inactive(report)
if reason then
    assert(report.status == "unsupported" and report.reason:find(reason, 1, true), tostring(report.reason))
    assert(report.required_sources == nil and report.providers == nil, "partial declaration escaped rejection")
    if case == "missing_providers" or case == "missing_vendor" or case == "wrong_abi" or case == "provider_enabled" then
        assert(inventory_calls == 1)
    else
        assert(#imports == 0 and inventory_calls == 0 and next(probes) == nil)
    end
else
    assert(report.status == "described", tostring(report.reason))
    assert(report.name == "native_dedicated" and report.mode == "release" and
        report.platform == fixture.platform and report.arch == options.arch)
    assert(report.graphics == "none" and report.renderer == "none")
    for _, name in ipairs({"requires_window", "requires_dotnet_sdk", "requires_clr", "tools",
            "debug_features", "audio", "mono", "gde", "engine_tests"}) do
        assert(report[name] == false, "unexpected dedicated requirement: " .. name)
    end
    assert(report.missing_entry == true and report.entry == nil)
    equal_list(report.required_sources, sources)
    equal_list(report.required_headers, headers)
    for path in pairs(expected_inputs) do assert(probes[path], "missing input probe: " .. path) end
    assert(report.prerequisites.bootstrap == bootstrap and report.prerequisites.excluded_entry == diagnostic)
    assert(not probes[engine .. "/" .. diagnostic])
    equal_list(report.compile.languages, {"cxx23"})
    equal_list(report.compile.includedirs, {engine})
    assert(report.compile.exceptions == "cxx")
    assert(report.compile.runtimes == (windows and "MD" or nil))
    equal_list(report.compile.cxxflags, windows and {"/Zc:preprocessor", "/permissive-", "/utf-8"} or {"-pthread"})
    equal_list(report.link.ldflags, windows and {} or {"-pthread"})
    assert(inventory_calls == 1 and #report.providers > 0 and #report.unavailable == #report.providers)
    for _, provider in ipairs(report.providers) do assert(provider.available == false) end
    for _, group in pairs(report.vendor_groups) do assert(group.selected == false) end
    local blockers = {"missing_entry", "unverified_provider_closure", "unverified_platform_link"}
    if #expected_missing > 0 then table.insert(blockers, "missing_inputs") end
    equal_list(report.blockers, blockers)
    equal_list(report.missing_inputs, expected_missing)
end

-- Reuse the virtual release on each platform. Each missing header alone must
-- block the plan and report only its own path, with the other headers present.
if case == "release" then
    for _, name in ipairs({"cooked_scene.h", "document_history.h", "physics_participant.h",
            "behavior_player.h", "terrain_identity.h"}) do
        probes, absent, expected_missing, inventory_calls = {}, {}, {}, 0
        omit(world .. name)
        local missing = plan.describe({original = engine}, selection, options)
        assert_inactive(missing)
        assert(inventory_calls == 1)
        assert(missing.status == "described" and missing.missing_entry == true and missing.entry == nil)
        equal_list(missing.required_sources, sources)
        equal_list(missing.required_headers, headers)
        for path in pairs(expected_inputs) do assert(probes[path], "missing input probe: " .. path) end
        equal_list(missing.blockers, {"missing_entry", "unverified_provider_closure",
            "unverified_platform_link", "missing_inputs"})
        equal_list(missing.missing_inputs, expected_missing)
    end
end
