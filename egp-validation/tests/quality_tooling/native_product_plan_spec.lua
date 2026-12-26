-- Exercise the authored composer with typed upstream data and no tool dispatch.
local function join(...)
    return table.concat({...}, "/")
end

local function equal_list(actual, expected)
    assert(#actual == #expected, "inventory length differs")
    for index, value in ipairs(expected) do
        assert(actual[index] == value, "inventory entry differs: " .. index)
    end
end

local helpers = assert(fixture.plan:match("^(.*)/[^/]+$"))
local layout = {workspace = "/fixture", original = "/fixture/source",
    source = "/fixture/mirror", generated = "/fixture/mirror", bin = "/fixture/bin"}
local windows = fixture.platform == "windows"
local selection = {name = "native_editor", mode = "debug", platform = fixture.platform,
    modules = {"alpha", "beta"}, service_profile = {tools = true, debug_features = true}}
local options = {arch = windows and "x64" or "x86_64"}
local module_header = "modules/modules_enabled.gen.h"
local module_unit = "modules/register_module_types.gen.cpp"
local protocol = "platform/protocol/demo.c"
local protocol_header = "platform/protocol/demo.h"
local core_header = "core/version.gen.h"
local vendor_header = "vendor/revision.gen.h"
local authored = join(layout.original, "core/example.cpp")
local function profile()
    return {name = selection.name, mode = selection.mode, platform = selection.platform,
        arch = options.arch, tools = true, debug_features = true, renderer = "forward_plus",
        enabled = false, product_enabled = false}
end

local platform = profile()
platform.spec = {sources = {authored}, compile_root = layout.source}
platform.units = {
    {file = authored, relative = "core/example.cpp", origin = "engine", options = {defines = {"FIXTURE"}}},
    {file = join(layout.generated, module_unit), relative = module_unit, origin = "core", generated = true},
}
local required = {module_header, module_unit}
if not windows then
    table.insert(platform.units, {file = join(layout.generated, protocol), relative = protocol,
        origin = "protocol", generated = true})
    table.insert(required, protocol)
    table.insert(required, protocol_header)
end

local fingerprints = {
    {"COPYRIGHT.txt", join(layout.original, "COPYRIGHT.txt"), string.rep("a", 64)},
    {"LICENSE.txt", join(layout.original, "LICENSE.txt"), string.rep("b", 64)},
    {"README.md", join(layout.original, "thirdparty/README.md"), string.rep("c", 64)},
    {"inventory.json", join(layout.workspace, "egp-tools/xmake/dependencies/inventory.json"), string.rep("d", 64)},
}
local authored_digests, core_digests = {}, {}
for _, item in ipairs(fingerprints) do
    authored_digests[item[2]] = item[3]:upper()
    core_digests[item[1]] = item[3]
end
local configuration = string.rep("e", 64)
local core = {name = selection.name, mode = selection.mode, platform = selection.platform,
    product_enabled = false, modules = {"alpha", "beta"}, outputs = {module_unit, core_header},
    input_sha256 = core_digests}
local vendors = profile()
vendors.objects = {"fixture"}
vendors.groups = {
    fixture = {name = "fixture", files = {"/fixture/vendor/unit.cpp"}},
    headers = {name = "headers", headeronly = true, files = {}},
}
vendors.generated_inputs = {vendor_header, module_header}
vendors.full_vendor_closure_known = false
vendors.unavailable = {"fixture-pending"}

local case = fixture.case
local stage, reason
if case == "duplicate_unit" then
    table.insert(platform.units, platform.units[1])
    stage, reason = "generated_inputs", "Repeated compilation unit"
elseif case == "alias" then
    table.insert(platform.units, {file = authored:upper():gsub("/", "\\"), origin = "platform"})
    stage, reason = "generated_inputs", "Repeated compilation unit"
elseif case == "vendor_collision" then
    vendors.groups.fixture.files[1] = authored
    stage, reason = "vendors", "Repeated compilation unit"
elseif case == "duplicate_object" then
    table.insert(vendors.objects, "fixture")
    stage, reason = "vendors", "Repeated or unresolved vendor object"
elseif case == "jpeg_pair" then
    local file = "/fixture/vendor/jpeg.c"
    vendors.objects = {"jpeg-12", "jpeg-8"}
    vendors.groups.fixture = nil
    vendors.groups["jpeg-12"] = {name = "jpeg-12", files = {file}}
    vendors.groups["jpeg-8"] = {name = "jpeg-8", files = {file}}
elseif case == "platform_mismatch" then
    platform.mode = "release"
    stage, reason = "platform_sources", "Mismatched native product profile"
elseif case == "vendor_mismatch" then
    vendors.arch = "invalid"
    stage, reason = "vendors", "Mismatched native product profile"
elseif case == "module_order" then
    core.modules = {"beta", "alpha"}
    stage, reason = "generated_inputs", "Mismatched core module order"
elseif case == "unowned_core" then
    table.insert(core.outputs, "core/unowned.cpp")
    stage, reason = "generated_inputs", "Unowned generated core unit"
elseif case == "missing_recipe" then
    vendors.groups.fixture = nil
    stage, reason = "vendors", "Repeated or unresolved vendor object"
elseif case == "missing_core" then
    core = nil
elseif case == "missing_expected_core" then
    core = nil
    options.core_configuration_id = configuration
    stage, reason = "generated_inputs", "Missing expected native core receipt"
elseif case == "missing_fingerprint" or case == "wrong_fingerprint" then
    assert(core_digests[fixture.key])
    core_digests[fixture.key] = case == "wrong_fingerprint" and string.rep("0", 64) or nil
    stage, reason = "generated_inputs", "Missing or mismatched core fingerprint: " .. fixture.key
elseif case == "missing_fingerprint_file" then
    authored_digests[fingerprints[3][2]] = nil
    stage, reason = "generated_inputs", "Missing or mismatched core fingerprint: README.md"
elseif case == "missing_fingerprint_table" then
    core.input_sha256 = nil
    stage, reason = "generated_inputs", "Missing or mismatched core fingerprint: COPYRIGHT.txt"
elseif case == "generated_core" or case == "invalid_generation_identity" then
    core.generation_status = fixture.status or "partial"
    core.configuration_id = fixture.id or configuration
    options.core_configuration_id = configuration
    if case == "invalid_generation_identity" then
        if fixture.invalid == "missing_expected" then
            options.core_configuration_id = nil
        elseif fixture.invalid == "wrong_expected" then
            options.core_configuration_id = string.rep("f", 64)
        elseif fixture.invalid == "missing_generated" then
            core.configuration_id = nil
        elseif fixture.invalid == "malformed" then
            core.configuration_id = string.rep("g", 64)
            options.core_configuration_id = core.configuration_id
        elseif fixture.invalid == "incomplete" or fixture.invalid == "failed" then
            core.generation_status = fixture.invalid
        else
            error("Unknown invalid fixture identity")
        end
        stage, reason = "generated_inputs", "Missing or mismatched core configuration identity"
    end
end
if core then table.insert(required, core_header) end
table.insert(required, vendor_header)

local present = {}
for _, file in ipairs(required) do present[join(layout.generated, file)] = true end
if case == "missing_outputs" then
    present[join(layout.generated, module_header)] = nil
    present[join(layout.generated, protocol_header)] = nil
    present[join(layout.generated, vendor_header)] = nil
end
local probes, hashed = {}, {}
local platform_calls, vendor_calls = 0, 0
local function import(name, options_for_import)
    assert(options_for_import.rootdir == helpers)
    if name == "native_product_platform" then
        return {compose = function(actual_layout, actual_selection, actual_options)
            assert(actual_layout == layout and actual_selection == selection and actual_options == options)
            platform_calls = platform_calls + 1
            return platform
        end}
    elseif name == "native_product_vendors" then
        return {describe = function(actual_layout, actual_selection, actual_platform)
            assert(actual_layout == layout and actual_selection == selection)
            assert(actual_platform == platform and actual_platform.spec == platform.spec, "spec was recomposed")
            vendor_calls = vendor_calls + 1
            return vendors
        end}
    end
    error("Unexpected product-plan import: " .. name)
end

local env = setmetatable({
    os = {scriptdir = function() return helpers end, isfile = function(file)
        for _, item in ipairs(fingerprints) do
            if file == item[2] then return authored_digests[file] ~= nil end
        end
        assert(file:sub(1, #layout.generated + 1) == layout.generated .. "/")
        table.insert(probes, file:sub(#layout.generated + 2))
        return present[file] == true
    end},
    path = {join = join, normalize = function(file) return file:gsub("\\", "/") end},
    import = import,
    hash = {sha256 = function(file)
        table.insert(hashed, file)
        return assert(authored_digests[file], "Unexpected fingerprint path: " .. file)
    end},
    catch = function(handlers) return handlers[1] end,
    try = function(block)
        local ok, err = pcall(block[1])
        if not ok then block[2](err) end
    end,
}, {__index = function(_, name)
    local allowed = {assert = assert, tostring = tostring, type = type, table = table, pairs = pairs, ipairs = ipairs}
    return allowed[name]
end})
local chunk
if setfenv then
    chunk = assert(loadfile(fixture.plan))
    setfenv(chunk, env)
else
    chunk = assert(loadfile(fixture.plan, "t", env))
end
chunk()

local result = env.describe(layout, selection, options, core)
assert(result.enabled == false and result.product_enabled == false and result.startup_verified == false)
assert(platform_calls == 1, "platform must be composed exactly once")
if stage then
    assert(result.status == "unsupported" and result.stage == stage, tostring(result.reason))
    assert(result.reason:find(reason, 1, true), result.reason)
    assert(vendor_calls == (stage == "vendors" and 1 or 0))
    assert(result.vendors == nil)
    if case == "invalid_generation_identity" then
        equal_list(hashed, {fingerprints[1][2], fingerprints[2][2], fingerprints[3][2], fingerprints[4][2]})
        assert(result.core_configuration_id == nil)
    end
else
    assert(result.status == "described" and result.stage == "inventory", tostring(result.reason))
    assert(vendor_calls == 1 and result.platform_plan == platform and result.vendors == vendors)
    assert(result.platform_plan.units == platform.units and #platform.units == (windows and 2 or 3))
    assert(result.platform_plan.units[1].options.defines[1] == "FIXTURE")
    assert(result.full_vendor_closure_known == false and result.unavailable == vendors.unavailable)
    assert(result.core_status == (core and (core.generation_status or "planned") or "missing_core_plan"))
    assert(result.core_configuration_id == (core and core.configuration_id))
    if core then
        equal_list(hashed, {fingerprints[1][2], fingerprints[2][2], fingerprints[3][2], fingerprints[4][2]})
    else
        equal_list(hashed, {})
    end
    equal_list(result.required_generated, required)
    equal_list(probes, required)
    if case == "missing_outputs" then
        equal_list(result.missing_generated, {module_header, protocol_header, vendor_header})
    else
        equal_list(result.missing_generated, {})
    end
end
