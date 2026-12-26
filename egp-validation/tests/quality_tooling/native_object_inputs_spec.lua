-- Pure typed records. Do not inspect a host, generated tree or real target.
local function copy(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, item in pairs(value) do result[key] = copy(item) end
    return result
end

local function equal(actual, expected)
    if type(actual) ~= type(expected) then return false end
    if type(actual) ~= "table" then return actual == expected end
    for key, value in pairs(actual) do if not equal(value, expected[key]) then return false end end
    for key in pairs(expected) do if actual[key] == nil then return false end end
    return true
end

local function load_helper(name)
    local filename = fixture.helpers .. "/" .. name .. ".lua"
    local env = setmetatable({os = {scriptdir = function() return fixture.helpers end}}, {
        __index = {type = type, assert = assert, ipairs = ipairs, pairs = pairs, table = table}
    })
    local chunk
    if setfenv then
        chunk = assert(loadfile(filename))
        setfenv(chunk, env)
    else
        chunk = assert(loadfile(filename, "t", env))
    end
    chunk()
    return env
end

local describe = load_helper("native_object_inputs").describe
local register = load_helper("native_object_plan").register
local id, hash = string.rep("a", 64), string.rep("b", 64)
local source, mirror = "/fixture/engine", "/fixture/mirror"
local main, unit = "main/main.cpp", "modules/register_module_types.gen.cpp"
local header, vendor = "modules/modules_enabled.gen.h", "thirdparty/vendor.cpp"
local export_header = "thirdparty/header.h"
local name, mode, host = "native_editor", "debug", "linux"
local function profile()
    return {name = name, mode = mode, platform = host, arch = "x86_64",
        enabled = false, product_enabled = false, startup_verified = false}
end

local platform = profile()
platform.tools, platform.debug_features, platform.renderer = true, true, "forward_plus"
platform.source, platform.generated, platform.entry = mirror, mirror, main
platform.spec = {input_root = source, compile_root = mirror}
platform.compile = {defines = {"TOOLS_ENABLED", "DEBUG_ENABLED"}}
platform.link = {}
platform.units = {
    {relative = main, file = mirror .. "/" .. main, generated = false, origin = "firstparty", options = {}},
    {relative = unit, file = mirror .. "/" .. unit, generated = true, origin = "firstparty", options = {}},
}

local vendors = profile()
vendors.tools, vendors.debug_features, vendors.renderer, vendors.graphics = true, true, "forward_plus", "vulkan"
vendors.groups = {
    a_headers = {name = "a_headers", headeronly = true, files = {}, headers = {source .. "/" .. export_header}},
    z_vendor = {name = "z_vendor", files = {mirror .. "/" .. vendor}},
}
vendors.objects, vendors.generated_inputs = {"z_vendor"}, {header}
vendors.full_vendor_closure_known = false
vendors.unavailable = {"fixture provider"}

local plan = profile()
plan.status, plan.stage, plan.source_manifest_matched = "described", "inventory", true
plan.core_configuration_id, plan.core_status = id, "complete"
plan.platform_plan, plan.vendors = platform, vendors
plan.required_generated, plan.missing_generated = {unit, header}, {}
plan.full_vendor_closure_known, plan.unavailable = false, {"fixture provider"}

local core = profile()
core.configuration_id, core.generation_status = id, "complete"
core.commit = {git_hash = string.rep("c", 40), git_timestamp = 1}
core.outputs, core.produced_outputs = {unit, header}, {unit, header}
core.missing_outputs, core.deferred_jobs = {}, {}
core.output_sha256 = {[unit] = hash, [header] = hash}

local declaration = profile()
declaration.schema, declaration.status, declaration.entry = 1, "described", main
declaration.core_action, declaration.core_status, declaration.profile_status = "full", "complete", "generated"
declaration.compile_eligible, declaration.link_eligible = false, false
declaration.compile_output, declaration.link_output = false, false
declaration.core_configuration_id, declaration.engine_commit = id, copy(core.commit)
declaration.compile, declaration.link, declaration.units = copy(platform.compile), copy(platform.link), copy(platform.units)
declaration.required_generated, declaration.missing_generated = copy(plan.required_generated), {}
declaration.vendor_groups, declaration.vendor_objects = copy(vendors.groups), copy(vendors.objects)
declaration.required_vendor_groups = {"a_headers", "z_vendor"}
declaration.full_vendor_closure_known, declaration.unavailable = false, {"fixture provider"}

local manifest = profile()
manifest.schema, manifest.status, manifest.parity = 1, "listed_inputs_present", true
manifest.entry, manifest.comparison = main, "editor"
manifest.core_configuration_id, manifest.core_generation_status = id, "complete"
manifest.core_produced_count, manifest.core_missing_count, manifest.core_deferred_jobs = 2, 0, {}
manifest.sources, manifest.firstparty, manifest.generated_sources = {main, unit}, {main, unit}, {unit}
manifest.headers, manifest.missing_authored, manifest.missing_generated = {header, export_header}, {}, {}

local authored = {source = source, output = mirror, authored_files = {main, vendor, export_header},
    sha256 = {[main] = hash, [vendor] = hash, [export_header] = hash}}
local inputs = {plan = plan, core_configuration_id = id, source_manifest = manifest,
    core = core, declaration = declaration, mirror = authored, vendor_groups = {"a_headers", "z_vendor"}}

local case = fixture.case
local reason
if case == "complete_provider_closure" then
    for _, row in ipairs({plan, vendors, declaration}) do
        row.full_vendor_closure_known, row.unavailable = true, {}
    end
elseif case == "partial" then
    core.generation_status, declaration.core_status, plan.core_status = "partial", "partial", "partial"
    manifest.core_generation_status, declaration.profile_status = "partial", "partial"
    reason = "generation_incomplete"
elseif case == "configuration" then
    core.configuration_id = string.rep("d", 64)
    reason = "generation_identity"
elseif case == "foreign_plan" then
    inputs.plan = copy(plan)
    reason = "declaration"
elseif case == "vendor_order" then
    inputs.vendor_groups = {"z_vendor", "a_headers"}
    reason = "vendor_selection"
elseif case == "compile_settings" then
    declaration.compile.defines[1] = "OTHER"
    reason = "platform_settings"
elseif case == "source_order" then
    manifest.sources = {unit, main}
    reason = "unit_identity"
elseif case == "wrong_digest_keys" then
    core.output_sha256[header], core.output_sha256["other.gen.h"] = nil, hash
    reason = "core_output_identity"
elseif case == "wrong_mirror_paths" then
    authored.authored_files[2] = "thirdparty/other.cpp"
    authored.sha256[vendor], authored.sha256[authored.authored_files[2]] = nil, hash
    reason = "vendor_mirror_input"
elseif case == "counts_only" then
    core.outputs, core.produced_outputs, core.output_sha256 = {}, {}, {}
    reason = "core_outputs"
elseif case == "unexpected_profile" then
    for _, row in ipairs({platform, vendors, core, declaration, manifest}) do
        row.name = "native_dedicated"
    end
    manifest.comparison = "dedicated"
    reason = "platform_identity"
end

local plan_before, inputs_before = copy(plan), copy(inputs)
local result = describe(plan, inputs)
assert(equal(plan, plan_before) and equal(inputs, inputs_before), "pure check changed its inputs")
assert(equal(result, describe(plan, inputs)), "diagnostic order changed on identical inputs")
assert(result.status == "blocked" and result.enabled == false and result.product_enabled == false
    and result.startup_verified == false and result.compile_eligible == false and result.link_eligible == false)
if reason then
    assert(result.inventory_consistent == false and result.missing[1] == reason,
        "expected " .. reason .. ", got " .. table.concat(result.missing, ","))
else
    assert(result.inventory_consistent == true)
    local expected = case == "complete_provider_closure" and {"independent_native_verification"}
        or {"provider_closure", "independent_native_verification"}
    assert(equal(result.missing, expected), table.concat(result.missing, ","))
end
assert(result.missing[#result.missing] == "independent_native_verification")

local callbacks = 0
local ok, failure = pcall(register, plan, result, function() callbacks = callbacks + 1 end)
local registration_reason = case == "partial" and "Incomplete native object inventory" or "Missing native object verification"
assert(not ok and tostring(failure):find(registration_reason, 1, true), tostring(failure))
assert(callbacks == 0, "diagnostics must not reach object registration")
