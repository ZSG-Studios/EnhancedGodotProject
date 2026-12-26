-- Pure inspection of an existing platform selection and its core declaration.
-- No imports, discovery, generator, callbacks or target registration.
local function inactive(reason)
    return {
        status = "unsupported", reason = reason, enabled = false, product_enabled = false,
        eligible = false, compile_eligible = false, link_eligible = false,
        compiled = false, linked = false, startup_verified = false, unwind_verified = false,
        platform_link_closure_verified = false, full_vendor_closure_known = false,
        registration_integrated = false
    }
end

-- Cross-check the ordered inputs, never repair them by sorting or adding modules.
-- These are the hard edges from native_module_graph.lua. Conditional features
-- such as OpenXR's glTF support are not additional registration edges.
local function edges()
    return {
        basis_universal = {"tinyexr"}, ktx = {"basis_universal"}, msdfgen = {"freetype"},
        vorbis = {"ogg"}, theora = {"ogg", "vorbis"}, fbx = {"gltf"},
        svg = {"jpg", "webp"}, gltf = {"csg", "gridmap"},
        text_server_adv = {"freetype", "msdfgen", "svg"}
    }
end

local function copy(names, reverse)
    local result = {}
    for i = 1, #names do result[i] = names[reverse and (#names + 1 - i) or i] end
    return result
end

-- Effective handlers are narrower than generated dispatch. Empty cleanup
-- lists denote empty module hooks, not removal of generated calls.
local function policies(tools)
    local xr = {"core", "servers", "scene"}
    local tiles = {"scene"}
    if tools then
        table.insert(xr, "editor")
        table.insert(tiles, "editor")
    end
    return {
        camera = {id = "camera", level = "scene", initialize = {"scene"}, uninitialize = {}},
        mbedtls = {id = "crypto_tls", level = "core", initialize = {"core"}, uninitialize = {"core"}},
        openxr = {id = "xr", level = "multi-level", initialize = xr, uninitialize = {"scene"}},
        tilemap = {id = "tiles", level = "scene", initialize = tiles, uninitialize = {}},
        zip = {id = "zip_wrappers", level = "scene", initialize = {"scene"}, uninitialize = {}}
    }
end

function describe(selection, core)
    if type(selection) ~= "table" then return inactive("missing platform selection") end
    local name, mode, plat = selection.name, selection.mode, selection.platform
    if name == "native_dedicated" then return inactive("dedicated excludes legacy module dispatch") end
    local tools = name == "native_editor"
    if (mode ~= "debug" and mode ~= "release") or (not tools and name ~= "native_template_" .. mode)
        or (plat ~= "linux" and plat ~= "windows") then
        return inactive("unsupported native profile, mode or platform")
    end
    local service, modules = selection.service_profile, selection.modules
    local debug = tools or mode == "debug"
    if selection.enabled ~= false or selection.product_enabled ~= false or selection.module_inputs_ready ~= true
        or type(service) ~= "table" or service.name ~= name or service.tools ~= tools
        or service.debug_features ~= debug or (tools and service.mode ~= nil) or (not tools and service.mode ~= mode)
        or service.enabled ~= false or service.product_enabled ~= false or service.startup_verified ~= false
        or service.full_vendor_closure_known ~= false or service.platform_link_closure_verified ~= false
        or service.mono ~= false or service.gde ~= false or service.engine_tests ~= false then
        return inactive("expected inactive graphical service declarations")
    end
    if type(core) ~= "table" or core.name ~= name or core.mode ~= mode or core.platform ~= plat
        or core.product_enabled ~= false or type(core.modules) ~= "table" or type(modules) ~= "table"
        or type(service.modules) ~= "table" or #core.modules ~= #modules or #service.modules ~= #modules
        or #modules ~= (tools and 45 or debug and 41 or 40) then
        return inactive("mismatched native core or profile inventory")
    end

    local dependencies, seen = edges(), {}
    for i, module in ipairs(modules) do
        if type(module) ~= "string" or module == "mono" or seen[module] or core.modules[i] ~= module then
            return inactive("invalid or mismatched registration order")
        end
        for _, provider in ipairs(dependencies[module] or {}) do
            if not seen[provider] then return inactive(module .. " requires earlier " .. provider) end
        end
        seen[module] = true
    end
    for module in pairs(dependencies) do
        if not seen[module] then return inactive("missing registration consumer: " .. module) end
    end
    for i, module in ipairs(service.modules) do
        if not seen[module] or (i > 1 and service.modules[i - 1] >= module) then
            return inactive("service membership differs from module graph")
        end
    end
    for _, module in ipairs({"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}) do
        if (seen[module] == true) ~= tools then return inactive("editor-only module mismatch") end
    end
    if (seen.objectdb_profiler == true) ~= debug then return inactive("debug module mismatch") end

    local constraints = service.constraints
    if type(constraints) ~= "table" or constraints.require_2d_enabled ~= true
        or constraints.require_xr_enabled ~= true or constraints.minizip_required ~= true
        or constraints.xr_registration_does_not_request_activation ~= true
        or constraints.camera_registration_does_not_grant_capture ~= true
        or constraints.retain_deprecated_tilemap_when_enabled ~= true
        or constraints.dedicated_scene_wrappers_excluded ~= false then
        return inactive("unresolved reserved module constraints")
    end
    local reserved = policies(tools)
    if type(service.reserved_modules) ~= "table" or #service.reserved_modules ~= 5
        or type(service.services) ~= "table" or #service.services ~= 5
        or type(service.unavailable) ~= "table" or #service.unavailable == 0 then
        return inactive("incomplete reserved declarations")
    end
    for i, module in ipairs({"camera", "mbedtls", "openxr", "tilemap", "zip"}) do
        local declared, policy = service.services[i], reserved[module]
        if service.reserved_modules[i] ~= module or not seen[module] or type(declared) ~= "table"
            or type(declared.provider) ~= "string" or declared.provider == ""
            or declared.id ~= policy.id or declared.level ~= policy.level or declared.unchanged ~= true then
            return inactive("reserved service mismatch: " .. module)
        end
        policy.provider = declared.provider
    end

    local report = inactive()
    report.status, report.name, report.mode, report.platform = "described", name, mode, plat
    report.dependencies, report.reserved = dependencies, reserved
    report.unavailable = copy(service.unavailable)
    report.initialize, report.uninitialize = {}, {}
    local levels = {"core", "servers", "scene"}
    if tools then table.insert(levels, "editor") end
    for i, level in ipairs(levels) do
        report.initialize[i] = {level = level, modules = copy(modules)}
        report.uninitialize[#levels + 1 - i] = {level = level, modules = copy(modules, true)}
    end
    return report
end
