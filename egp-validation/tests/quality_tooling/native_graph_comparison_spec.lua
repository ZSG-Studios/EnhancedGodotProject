local full_service = assert(import("native_service_profiles").profiles()[name])
local selected = {
    name=name, platform=plat, mode=mode, enabled=false, product_enabled=false,
    module_inputs_ready=true, service_profile=full_service, modules=fixture.order,
}
local registration = import("native_registration_plan").describe(selected, {
    name=name, platform=plat, mode=mode, product_enabled=false, modules=fixture.order,
})
assert(registration.status == "described", registration.reason)
assert(#registration.initialize == 3 and #registration.uninitialize == 3)
assert(declaration.vendor_groups.bcdec.headeronly and #declaration.vendor_groups.bcdec.files == 0)

local roots = {workspace=workspace, original=original, mirror=mirror, generated=mirror, bin=join(mirror, "bin")}
local describe = import("native_graph_comparison").describe
local function receipt(candidate, dispatch, locations)
    local result = describe(candidate, dispatch, locations)
    assert(result.schema == 1 and type(result.canonical) == "string" and #result.canonical > 0)
    for _, key in ipairs({"enabled", "product_enabled", "compile_eligible", "link_eligible", "startup_verified"}) do
        assert(result[key] == false, key)
    end
    return result.canonical
end

local function transformed(value, relocate, reverse)
    if type(value) == "string" then
        if relocate then
            if value == "/fixture" then return relocate end
            return (value:gsub("/fixture/", function() return relocate .. "/" end))
        end
        return value
    end
    if type(value) ~= "table" then return value end
    local result, keys = {}, {}
    for key in pairs(value) do
        if type(key) == "number" then
            result[key] = transformed(value[key], relocate, reverse)
        else
            table.insert(keys, key)
        end
    end
    table.sort(keys, function(a, b)
        if reverse then return a > b end
        return a < b
    end)
    for _, key in ipairs(keys) do result[key] = transformed(value[key], relocate, reverse) end
    return result
end

local macro_flags = {"-DFIXTURE=é", "-UFIXTURE", "-DFIXTURE=é"}
plan.platform_plan.units[1].options.cxflags = macro_flags
local wayland_slots = {wayland_script=1, wayland_manifest=2, wayland_xml=3}
if wayland_slots[fixture.control] or fixture.control == "generator_alias" then
    if not windows then
        local spec = plan.platform_plan.spec
        spec.wayland_generator = join(workspace, "egp-tools/xmake/platforms/wayland.py")
        spec.wayland_manifest = join(workspace, "egp-tools/xmake/platforms/wayland-protocols.json")
        spec.generator_inputs = {spec.wayland_generator, spec.wayland_manifest,
            join(original, "platform/linuxbsd/wayland/protocol/demo.xml")}
    end
end
local baseline = receipt(plan, registration, roots)
assert(not baseline:find("/fixture/", 1, true))
assert(baseline:find("vendor/bcdec.h", 1, true))
assert(baseline:find("FIXTURE_HEADER", 1, true))
if windows then
    assert(baseline:find("godot.pdb", 1, true))
else
    assert(baseline:find("platform/linuxbsd/wayland/protocol/demo.gen.c", 1, true))
end

local control = fixture.control
local candidate, dispatch = copy(plan), copy(registration)
if wayland_slots[control] then
    local spec = candidate.platform_plan.spec
    local index = wayland_slots[control]
    spec.generator_inputs[index] = spec.generator_inputs[index]:gsub("([^/]+)$", "alternate-%1")
    if index == 1 then spec.wayland_generator = spec.generator_inputs[index] end
    if index == 2 then spec.wayland_manifest = spec.generator_inputs[index] end
    assert(#spec.generator_inputs == 3 and #spec.generated_sources == 1)
    capture_canonical(baseline)
    capture_canonical(receipt(candidate, dispatch, roots))
elseif control == "vendor_input" then
    local edges = candidate.vendors.groups.icu4c.exports.generated_headers
    assert(#edges == 1 and edges[1].output == "icudata.gen.h" and edges[1].owner == "egp-engine-generated")
    edges[1].input = join(original, "thirdparty/icu4c/alternate.dat")
    capture_canonical(baseline)
    capture_canonical(receipt(candidate, dispatch, roots))
elseif control == "generator_alias" then
    local edges = candidate.vendors.groups.icu4c.exports.generated_headers
    edges[1].input = edges[1].input:gsub("/", string.char(92))
    if not windows then
        local spec = candidate.platform_plan.spec
        for index, input in ipairs(spec.generator_inputs) do
            spec.generator_inputs[index] = input:gsub("/", string.char(92))
        end
        spec.wayland_generator, spec.wayland_manifest = spec.generator_inputs[1], spec.generator_inputs[2]
    end
    local destination = windows and "Q:/generator_checkout" or "/generator_checkout"
    capture_canonical(baseline)
    capture_canonical(receipt(candidate, dispatch, roots))
    capture_canonical(receipt(transformed(plan, destination, false), dispatch, transformed(roots, destination, false)))
elseif control == "relocation" then
    local destination = windows and "Q:/different_checkout" or "/different_checkout"
    capture_canonical(baseline)
    capture_canonical(receipt(transformed(plan, destination, false), registration, transformed(roots, destination, false)))
    capture_canonical(receipt(transformed(plan, nil, true), transformed(registration, nil, true), roots))
elseif control == "source_order" or control == "flag_order" or control == "registration_order" then
    if control == "source_order" then
        local units = candidate.platform_plan.units
        units[1], units[2] = units[2], units[1]
    elseif control == "flag_order" then
        local flags = candidate.platform_plan.units[1].options.cxflags
        flags[1], flags[2] = flags[2], flags[1]
    else
        local modules = dispatch.initialize[1].modules
        modules[1], modules[2] = modules[2], modules[1]
    end
    capture_canonical(baseline)
    capture_canonical(receipt(candidate, dispatch, roots))
else
    local refusals = {
        external = {"outside its graph roots", function() candidate.platform_plan.units[1].file = "/foreign/source.cpp" end},
        pdb_external = {"outside its graph roots", function()
            candidate.platform_plan.link.msvc_link_flags[2] = "/PDB:Z:/foreign/godot.pdb"
        end},
        pdb_on_linux = {"Unexpected PDB declaration", function()
            table.insert(candidate.platform_plan.link.ldflags, "/PDB:" .. roots.bin .. "/godot.pdb")
        end},
        active = {"Expected a matched inactive product declaration", function() candidate.product_enabled = true end},
        unmatched = {"Expected a matched inactive product declaration", function() candidate.source_manifest_matched = false end},
        arch = {"Unsupported graph comparison platform", function() candidate.platform_plan.arch = "arm64" end},
        registration_identity = {"Expected matching inactive registration", function() dispatch.mode = "debug" end},
        active_registration = {"Expected matching inactive registration", function() dispatch.enabled = true end},
        relative_root = {"Expected absolute graph root", function(locations) locations.original = "relative-root" end},
        relative_source = {"Expected absolute declared path", function()
            candidate.platform_plan.units[1].file = "main/main.cpp"
        end},
        traversal = {"Expected canonical graph path", function()
            candidate.required_generated[1] = "modules/../outside.gen.h"
        end},
        absolute_prerequisite = {"Expected graph-relative path", function()
            candidate.required_generated[1] = "/outside.gen.h"
        end},
        unit_identity = {"Mismatched native source identity", function()
            candidate.platform_plan.units[1].relative = "different.cpp"
        end},
        duplicate_vendor = {"Invalid vendor target order", function()
            table.insert(candidate.vendors.objects, candidate.vendors.objects[1])
        end},
        header_only_target = {"Invalid vendor target order", function()
            table.insert(candidate.vendors.objects, "bcdec")
        end},
        missing_vendor = {"Missing vendor target", function() table.remove(candidate.vendors.objects) end},
    }
    local refusal = assert(refusals[control], control)
    local locations = copy(roots)
    refusal[2](locations)
    local ok, reason = pcall(describe, candidate, dispatch, locations)
    assert(not ok and tostring(reason):find(refusal[1], 1, true), tostring(reason))
end
assert(macro_flags[1] == "-DFIXTURE=é" and macro_flags[2] == "-UFIXTURE" and macro_flags[3] == macro_flags[1])
assert(receipt(plan, registration, roots) == baseline, "projection changed the input declaration")
