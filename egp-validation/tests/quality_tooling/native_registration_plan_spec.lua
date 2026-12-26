-- Only the two authored data helpers and inert declaration records are loaded.
local function copy(values)
    local result = {}
    for i, value in ipairs(values) do result[i] = value end
    return result
end

local function position(names, target)
    for i, name in ipairs(names) do
        if target == name then return i end
    end
end

local service = assert(profiles()[fixture.name])
local selection = {
    name = fixture.name, platform = fixture.platform, mode = fixture.mode,
    enabled = false, product_enabled = false, module_inputs_ready = true,
    service_profile = service, modules = copy(fixture.order),
}
local core = {
    name = selection.name, platform = selection.platform, mode = selection.mode,
    product_enabled = false, modules = copy(fixture.order),
}

local function replace_module(old, new)
    local index = assert(position(selection.modules, old))
    selection.modules[index], core.modules[index] = new, new
    service.modules[assert(position(service.modules, old))] = new
    table.sort(service.modules)
end

local negatives = {
    missing_provider = function()
        -- Retain cardinality so the dependency check sees the missing provider.
        replace_module("tinyexr", "fixture_alternate")
        return "basis_universal requires earlier tinyexr"
    end,
    late_provider = function()
        local provider = assert(position(selection.modules, "tinyexr"))
        local consumer = assert(position(selection.modules, "basis_universal"))
        assert(provider < consumer)
        for _, modules in ipairs({selection.modules, core.modules}) do
            modules[provider], modules[consumer] = modules[consumer], modules[provider]
        end
        return "basis_universal requires earlier tinyexr"
    end,
    dedicated = function()
        selection.name = "native_dedicated"
        return "dedicated excludes legacy module dispatch"
    end,
    editor_module = function()
        replace_module("astcenc", "betsy")
        return "editor-only module mismatch"
    end,
    debug_module = function()
        replace_module("astcenc", "objectdb_profiler")
        return "debug module mismatch"
    end,
    core_identity = function()
        core.platform = "windows"
        return "mismatched native core or profile inventory"
    end,
    core_order = function()
        core.modules[1], core.modules[2] = core.modules[2], core.modules[1]
        return "invalid or mismatched registration order"
    end,
    service_membership = function()
        service.modules[#service.modules] = "unselected"
        return "service membership differs from module graph"
    end,
    active_selection = function()
        selection.product_enabled = true
        return "expected inactive graphical service declarations"
    end,
}

local function inactive(report)
    for _, flag in ipairs({
        "enabled", "product_enabled", "eligible", "compile_eligible", "link_eligible", "compiled", "linked",
        "startup_verified", "unwind_verified", "platform_link_closure_verified", "full_vendor_closure_known",
        "registration_integrated",
    }) do
        assert(report[flag] == false, "activation flag: " .. flag)
    end
end

local mutate = negatives[fixture.case]
local diagnostic = mutate and mutate()
local report = describe(selection, core)
inactive(report)
if diagnostic then
    assert(report.status == "unsupported" and report.reason == diagnostic, tostring(report.reason))
    assert(report.initialize == nil and report.uninitialize == nil)
    return
end
assert(fixture.case == "complete" or fixture.case == "independent")
assert(report.status == "described" and not report.reason, tostring(report.reason))
assert(report.name == selection.name and report.platform == selection.platform and report.mode == selection.mode)

local tools = fixture.name == "native_editor"
local debug = tools or fixture.mode == "debug"
local levels = tools and {"core", "servers", "scene", "editor"} or {"core", "servers", "scene"}
local count = tools and 45 or debug and 41 or 40
assert(#report.initialize == #levels and #report.uninitialize == #levels)
for index, level in ipairs(levels) do
    local entry, exit = report.initialize[index], report.uninitialize[index]
    assert(entry.level == level and exit.level == levels[#levels + 1 - index])
    assert(#entry.modules == count and #exit.modules == count)
    for i = 1, count do
        assert(entry.modules[i] == fixture.order[i] and exit.modules[i] == fixture.order[count + 1 - i],
            "wrong module order at " .. level .. " index " .. i)
    end
end

local ordered = report.initialize[1].modules
for _, module in ipairs({"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}) do
    assert((position(ordered, module) ~= nil) == tools)
end
assert((position(ordered, "objectdb_profiler") ~= nil) == debug)
assert(not position(ordered, "mono"))

local function exact(values, ...)
    local expected = {...}
    assert(#values == #expected)
    for i, value in ipairs(expected) do assert(values[i] == value) end
end

local reserved = report.reserved
exact(reserved.camera.initialize, "scene")
exact(reserved.camera.uninitialize)
exact(reserved.mbedtls.initialize, "core")
exact(reserved.mbedtls.uninitialize, "core")
if tools then
    exact(reserved.openxr.initialize, "core", "servers", "scene", "editor")
    exact(reserved.tilemap.initialize, "scene", "editor")
else
    exact(reserved.openxr.initialize, "core", "servers", "scene")
    exact(reserved.tilemap.initialize, "scene")
end
exact(reserved.openxr.uninitialize, "scene")
exact(reserved.tilemap.uninitialize)
exact(reserved.zip.initialize, "scene")
exact(reserved.zip.uninitialize)
exact(report.unavailable, unpack(service.unavailable))

if fixture.case == "independent" then
    local repeat_report = describe(selection, core)
    ordered[1] = "changed"
    report.uninitialize[1].modules[1] = "changed"
    report.unavailable[1] = "changed"
    reserved.openxr.initialize[1] = "changed"
    assert(selection.modules[1] == fixture.order[1] and core.modules[1] == fixture.order[1])
    assert(report.initialize[2].modules[1] == fixture.order[1])
    assert(report.uninitialize[2].modules[1] == fixture.order[count])
    assert(repeat_report.initialize[1].modules[1] == fixture.order[1])
    assert(repeat_report.uninitialize[1].modules[1] == fixture.order[count])
    assert(service.unavailable[1] ~= "changed" and repeat_report.unavailable[1] == service.unavailable[1])
    assert(repeat_report.reserved.openxr.initialize[1] == "core")
end
