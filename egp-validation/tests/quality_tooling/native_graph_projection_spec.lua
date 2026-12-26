-- Keep the fixture's sources and vendor files synthetic while using the
-- authored service, product, registration and comparison helpers.
recipes.bcdec.headers = {join(original, "vendor/bcdec.h")}
present[recipes.bcdec.headers[1]] = true
if case == "partial" then
    core.generation_status = "partial"
    core.produced_outputs, core.missing_outputs = {}, {api}
    manifest.core_generation_status = "partial"
    manifest.core_produced_count, manifest.core_missing_count = 0, 1
    present[join(mirror, api)] = nil
end
if not windows then
    local spec_api = cache.spec
    local desktop_spec = spec_api.describe
    spec_api.describe = function(...)
        local spec = desktop_spec(...)
        spec.wayland_generator = join(layout.workspace, "egp-tools/xmake/platforms/wayland.py")
        spec.wayland_manifest = join(layout.workspace, "egp-tools/xmake/platforms/wayland-protocols.json")
        spec.generator_inputs = {spec.wayland_generator, spec.wayland_manifest,
            join(layout.original, "platform/linuxbsd/wayland/protocol/demo.xml")}
        return spec
    end
end

-- Projection checks
local function copy(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, item in pairs(value) do result[key] = copy(item) end
    return result
end

local function equal(left, right)
    if type(left) ~= "table" or type(right) ~= "table" then return left == right end
    for key, value in pairs(left) do
        if not equal(value, right[key]) then return false end
    end
    for key in pairs(right) do
        if left[key] == nil then return false end
    end
    return true
end

assert(selection.modules ~= core.modules and equal(selection.modules, core.modules))
assert(#selection.modules == (mode == "debug" and 41 or 40))
assert(#plan.vendors.objects == 47 and #table.keys(plan.vendors.groups) == 48)
assert(#plan.platform_plan.units == #manifest.sources)
assert(#plan.missing_generated == (case == "partial" and 2 or 0))

local project = import("native_graph_projection").describe
local control = fixture.control
local baseline_inputs = {selection, core, plan, layout}
local saved = copy(baseline_inputs)
local registration = import("native_registration_plan").describe(selection, core)
assert(registration.status == "described" and #registration.initialize == 3 and #registration.uninitialize == 3)
for _, row in ipairs(registration.initialize) do assert(equal(row.modules, selection.modules)) end
local comparison = import("native_graph_comparison").describe(plan, registration, {
    original=layout.original, mirror=layout.source, generated=layout.generated, bin=layout.bin, workspace=layout.workspace,
})

if control == "complete" then
    local projected = project(selection, core, plan, layout)
    assert(projected.core_configuration_id == id and projected.core_status == core.generation_status)
    assert(equal(projected.registration, registration) and equal(projected.comparison, comparison))
    assert(projected.comparison.canonical == comparison.canonical)
    for _, value in ipairs({projected.registration, projected.comparison}) do
        for _, key in ipairs({"enabled", "product_enabled", "compile_eligible", "link_eligible", "startup_verified"}) do
            assert(value[key] == false, key)
        end
    end
else
    local altered = copy(baseline_inputs)
    local s, c, p, roots = unpack(altered)
    local refusals = {
        unmatched = {"Expected a matched inactive product declaration", function() p.source_manifest_matched = false end},
        selection = {"Mismatched native graph selection", function() s.mode = mode == "debug" and "release" or "debug" end},
        core_id = {"Mismatched native graph generation", function() c.configuration_id = string.rep("b", 64) end},
        core_status = {"Mismatched native graph generation", function() c.generation_status = "partial" end},
        registration_order = {"invalid or mismatched registration order", function()
            c.modules[1], c.modules[2] = c.modules[2], c.modules[1]
        end},
        original = {"Mismatched native graph layout", function() roots.original = "/foreign" end},
        source = {"Mismatched native graph layout", function() roots.source = "/foreign" end},
        generated = {"Mismatched native graph layout", function() roots.generated = "/foreign" end},
        missing_root = {"Missing graph path", function() roots.bin = nil end},
    }
    local refusal = assert(refusals[control], control)
    refusal[2]()
    local saved_altered = copy(altered)
    local ok, reason = pcall(project, unpack(altered))
    assert(not ok and tostring(reason):find(refusal[1], 1, true), tostring(reason))
    assert(equal(altered, saved_altered))
end
assert(equal(baseline_inputs, saved), "Projection mutated inputs")
