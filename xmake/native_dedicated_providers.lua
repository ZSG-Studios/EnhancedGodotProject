-- Inventory only. No discovery, imports, registration, callbacks or targets.
-- Recipe references identify existing inputs, never a second source list.

---@class DedicatedProvider
---@field id string
---@field name string
---@field kind "world"|"simulation"|"unavailable"
---@field available boolean
---@field vendor_groups string[]
---@field reason string

local function provider(id, name, kind, groups, reason)
    return {id = id, name = name, kind = kind, available = false,
        vendor_groups = groups or {}, reason = reason or "No dedicated provider declared"}
end

-- Preserve the order and labels of the Technical Specification §1 server row.
-- Only local simulation candidates have vendor edges. An inventory row is
-- never a successful Lifecycle::Service acquisition.
local function required_providers()
    return {
        provider("world", "Headless world", "world", {},
            "World bootstrap requires a dedicated entry and verified lifecycle"),
        provider("jolt", "Jolt", "simulation", {"jolt-physics"},
            "Dedicated physics binding and matching library and caller ABI unverified"),
        provider("navigation", "navigation", "simulation", {"rvo2-2d", "recast", "rvo2-3d"},
            "Dedicated navigation bindings unverified"),
        provider("networking", "networking", "unavailable"),
        provider("guest_broker", "guest broker", "unavailable"),
        provider("validation", "validation", "unavailable"),
        provider("storage", "storage", "unavailable"),
        provider("cli", "CLI", "unavailable"),
        provider("administration", "administration", "unavailable"),
        provider("update_supervisor", "update supervisor", "unavailable")
    }
end

-- Paths are relative to egp-tools/xmake/dependencies. Module manifests
-- already carry engine-relative paths. RVO2 lists use recipe-relative names.
local function candidate(name, module, directory)
    local extra = directory ~= nil
    return {
        name = name, module = module, selected = false,
        recipe = extra and "engine_extra.lua" or "engine_modules.lua",
        manifest = extra and "engine-lists.json" or "engine-modules.json",
        source_base = directory or "."
    }
end

local function simulation_groups()
    return {
        ["jolt-physics"] = candidate("jolt-physics", "jolt_physics"),
        ["rvo2-2d"] = candidate("rvo2-2d", "navigation_2d", "thirdparty/rvo2/rvo2_2d"),
        recast = candidate("recast", "navigation_3d"),
        ["rvo2-3d"] = candidate("rvo2-3d", "navigation_3d", "thirdparty/rvo2/rvo2_3d")
    }
end

-- Only the source-level release prerequisites of the local World slice.
-- The platform descriptor owns actual compiler and linker configuration.
local function local_inputs(plat)
    local windows = plat == "windows"
    return {
        language = "cxx23", exceptions = "cxx",
        world_inventory = "egp-tools/xmake/native_world_dedicated.lua",
        bootstrap = "core/egp_world/dedicated_runtime.cpp",
        excluded_entry = "core/egp_world/dedicated_main.cpp",
        compile_flags = windows and {"/Zc:preprocessor", "/permissive-", "/utf-8"} or {"-pthread"},
        link_flags = windows and {} or {"-pthread"},
        runtime = windows and "MD" or nil,
        vendor_arch = "x86_64", vendor_baseline = "baseline_x86_64." .. plat,
        vendor_recipe = "egp-tools/xmake/dependencies/engine.lua",
        jolt = {editor = false, match_exported_defines = true, debug_renderer = false}
    }
end

function describe(plat, arch, mode)
    local result = {
        name = "native_dedicated", platform = plat, arch = arch, mode = mode,
        enabled = false, eligible = false, product_enabled = false, startup_verified = false,
        full_vendor_closure_known = false, platform_link_closure_verified = false,
        providers = {}, unavailable = {}, vendor_groups = {}, required_vendor_groups = {},
        prerequisites = {}
    }
    if mode ~= "release" or not ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")) then
        result.status = "unsupported"
        result.reason = "Dedicated inventory requires Windows x64 or Linux x86_64 release"
        return result
    end
    result.status = "described"
    result.providers = required_providers()
    result.vendor_groups = simulation_groups()
    result.prerequisites = local_inputs(plat)
    for _, item in ipairs(result.providers) do
        table.insert(result.unavailable, item.name)
    end
    return result
end
