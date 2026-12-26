-- Continue from the compile fixture setup, invoking only authored applicators.
local import_compile = env.import
local extra_modules = {
    graph = true, native_profiles = true, native_vendor_apply = true, native_product_compile = true,
}
env.import = function(name, opts)
    if extra_modules[name] then
        assert(opts.rootdir == fixture.helpers)
        return load_helper(name)
    end
    return import_compile(name, opts)
end

local first_file = "/fixture/vendor.cpp"
local last_file = "/fixture/last.cpp"
local header = "/fixture/headers/header.h"
present[first_file], present[last_file], present[header] = true, true, true
vendors.objects = {"z_object", "zz_last"}
vendors.groups.zz_last = {name = "zz_last", files = {last_file}, includedirs = {}, defines = {}}
vendors.groups.z_object.includedirs, vendors.groups.z_object.defines = {}, {}
vendors.groups.a_headers.headers = {header}
vendors.generated_inputs = {required_header}
plan.source_manifest_matched = true
platform.entry = windows and "platform/windows/godot_windows.cpp" or "platform/linuxbsd/godot_linuxbsd.cpp"
verified.vendor_inputs_verified = true
verified.vendor_groups = {"a_headers", "z_object", "zz_last"}
local generated_unit = "modules/register_module_types.gen.cpp"

local case = fixture.case
local reason
if case == "missing_last" then
    missing[last_file] = true
    reason = "Missing or repeated vendor source: " .. last_file
elseif case == "duplicate_vendor" then
    table.insert(vendors.groups.zz_last.files, last_file)
    reason = "Missing or repeated vendor source: " .. last_file
elseif case == "duplicate_engine" then
    table.insert(units, copy(units[1]))
    reason = "Duplicate, incomplete or missing product unit"
elseif case == "partial" then
    plan.core_status = "partial"
    reason = "Incomplete native object inventory"
end

local sources, generated_sources = {}, {}
for index, unit in ipairs(units) do
    unit.generated = unit.relative == generated_unit or unit.origin == "protocol"
    sources[index] = unit.relative
    if unit.generated then table.insert(generated_sources, unit.relative) end
end
verified.source_manifest = {
    schema = 1, status = "listed_inputs_present", parity = true,
    enabled = false, product_enabled = false, startup_verified = false,
    name = platform.name, mode = platform.mode, platform = platform.platform,
    comparison = platform.name:sub(#"native_" + 1), entry = platform.entry,
    core_configuration_id = id, core_generation_status = "complete", core_produced_count = 1,
    core_missing_count = 0, core_deferred_jobs = {}, missing_authored = {}, missing_generated = {},
    sources = sources, generated_sources = generated_sources,
}

local registrations, probes = {}, {}
local isfile = env.os.isfile
env.os.isfile = function(file)
    table.insert(probes, file)
    return isfile(file)
end
local register = load_helper("native_object_plan").register
assert(#registrations == 0 and #probes == 0, "module load must not probe or register")
local function registrar(name, configure, configuration)
    assert(configuration == id and type(configure) == "function")
    table.insert(registrations, {name = name, configure = configure})
end

local ok, names = pcall(register, plan, verified, registrar)
if reason then
    assert(not ok and tostring(names):find(reason, 1, true), tostring(names))
    assert(#registrations == 0, "invalid plan reached registration")
    if case == "missing_last" then
        local first_index, last_index
        for i, file in ipairs(probes) do
            if file == first_file then first_index = i end
            if file == last_file then last_index = i end
        end
        assert(first_index and last_index and first_index < last_index, "failure must follow the first group's preview")
    elseif case == "partial" then
        assert(#probes == 0, "partial plan should fail before path validation")
    end
    return
end

assert(ok, tostring(names))
local expected = {"egp-native-vendor-z_object", "egp-native-vendor-zz_last", "egp-native-product-objects"}
assert(#names == #expected and #registrations == #expected)
for i, name in ipairs(expected) do
    assert(names[i] == name and registrations[i].name == name, "unexpected target order")
end

local function recording_target(name, kind)
    local target = setmetatable({calls = {}, tags = {}, files = {}, configs = {}, sets = {}, adds = {}}, {__index = t})
    function target:name() return name end
    function target:kind() return kind end
    function target:get(key)
        assert(key == "files")
        return #self.files > 0 and self.files or nil
    end
    function target:set(key, ...)
        self.sets[key] = {...}
        table.insert(self.calls, "set:" .. key)
    end
    return target
end

if case == "wrong_kind" or case == "wrong_name" then
    local bad_name = case == "wrong_name" and "other" or expected[1]
    local bad_kind = case == "wrong_kind" and "binary" or "object"
    local target = recording_target(bad_name, bad_kind)
    local applied, failure = pcall(registrations[1].configure, target)
    assert(not applied and tostring(failure):find("Mismatched native object target", 1, true), tostring(failure))
    assert(#target.calls == 0 and next(target.tags) == nil, "unsupported target was mutated")
    return
end

local first = recording_target(expected[1], "object")
local last = recording_target(expected[2], "object")
local engine = recording_target(expected[3], "object")
registrations[1].configure(first)
registrations[2].configure(last)
registrations[3].configure(engine)
assert(#first.files == 1 and first.files[1] == first_file and first.tags["egp.native.vendor.group"] == "z_object")
assert(#last.files == 1 and last.files[1] == last_file and last.tags["egp.native.vendor.group"] == "zz_last")
assert(#engine.files == #units and engine.tags["egp.native.compile"] == id)
for i, unit in ipairs(units) do
    assert(engine.files[i] == unit.file and not unit.options.always_added,
        "first-party orders must match and original options remain untouched")
end
local header_export = vendors.groups.a_headers.exports.includedirs
local found
for _, addition in ipairs(engine.adds.includedirs) do
    if addition[1] == header_export then found = true end
end
assert(found, "header-only group must export includes without its own target")
assert(plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false)
