-- Add platform-link data to the authored compiler-record fixture.
local p = plan.platform_plan
local entry = windows and "platform/windows/godot_windows.cpp" or "platform/linuxbsd/godot_linuxbsd.cpp"
p.entry = entry
local entry_unit = unit(entry)
entry_unit.origin = "platform"
table.insert(units, entry_unit)
table.insert(engine.sourcefiles, entry_unit.file)
local entry_object = "/objects/" .. entry .. ".obj"
table.insert(engine.objectfiles, entry_object)
table.insert(engine.flags, flags("main"))
local static = {"fixture_a", "fixture_b"}
local directories = {"/fixture/lib/first", "/fixture/lib/second"}
local system = windows and {"kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"}
    or {"pthread", "dl", "rt", "m"}
p.spec = {static_links = static, links = system, linkdirs = directories}
p.link = {links = static, syslinks = system, linkdirs = directories}
if windows then
    p.resource = "platform/windows/godot_res_template.rc"
    units[4].relative, units[4].file = p.resource, "/fixture/" .. p.resource
    product[3].sourcefiles[1] = units[4].file
    product[3].objectfiles[1] = "/objects/" .. p.resource .. ".obj"
    p.console = {entry = "platform/windows/console_wrapper_windows.cpp",
        resource = "platform/windows/godot_res_wrap_template.rc"}
    p.compile.runtimes = "MT"
    p.link.ldflags = {"/SUBSYSTEM:WINDOWS", "/ENTRY:ShimMainCRTStartup", "/STACK:8388608"}
    p.link.msvc_link_flags = {"/DEBUG:FULL", "/PDB:/fixture/godot.pdb", "/INCREMENTAL:NO", "/OPT:REF", "/OPT:ICF"}
else
    p.shim, p.resource = nil, nil
    p.link.ldflags = {"-Wl,--gc-sections", "-pie", "-Wl,-z,relro", "-Wl,-z,now"}
end

local function copy(values)
    local result = {}
    for i, value in ipairs(values) do result[i] = value end
    return result
end
local function equal(actual, expected)
    assert(#actual == #expected, "unexpected inventory count")
    for i, value in ipairs(expected) do assert(actual[i] == value, "inventory order differs at " .. i) end
end

local object_by_source = {}
for _, row in ipairs(records) do
    for _, item in ipairs(row.batches) do
        for i, file in ipairs(item.sourcefiles) do object_by_source[file] = item.objectfiles[i] end
    end
end
local expected_engine = {}
for i, item in ipairs(units) do expected_engine[i] = assert(object_by_source[item.file]) end
local expected_first = records[1].batches[1].objectfiles[1]
local expected_second = records[2].batches[1].objectfiles[1]
local observed = {
    name = p.name, platform = p.platform, arch = p.arch, mode = p.mode, core_configuration_id = id,
    links = copy(static), syslinks = copy(system), linkdirs = copy(directories),
    targets = {
        {name = records[1].name, objectfiles = {expected_first}},
        {name = records[2].name, objectfiles = {expected_second}},
        {name = records[3].name, objectfiles = copy(expected_engine)},
    },
}

local case, reason = fixture.case
if case == "complete" then
    for _, values in ipairs({engine.sourcefiles, engine.objectfiles, engine.flags}) do
        values[1], values[2] = values[2], values[1]
    end
    if windows then
        observed.targets[1].objectfiles[1] = expected_first:upper():gsub("/", "\\")
        observed.linkdirs[1] = directories[1]:upper():gsub("/", "\\")
        observed.syslinks[1] = system[1]:upper()
    end
elseif case == "mixed_profile" then
    observed.name = "native_editor"
    reason = "Mismatched link inventory configuration"
elseif case == "mixed_record" then
    records[2].mode = "debug"
    reason = "Wrong native object owner, configuration or driver"
elseif case == "target_order" then
    observed.targets[1], observed.targets[2] = observed.targets[2], observed.targets[1]
    reason = "Mismatched observed object target"
elseif case == "missing_target" then
    table.remove(observed.targets, 2)
    reason = "Incomplete observed object target list"
elseif case == "unknown_platform" then
    p.platform = "unknown"
    observed.platform = p.platform
    reason = "Unsupported native object ABI"
elseif case == "missing_unit" then
    table.remove(engine.sourcefiles, 2)
    table.remove(engine.objectfiles, 2)
    table.remove(engine.flags, 2)
    reason = "Missing native object sources"
elseif case == "duplicate_output" then
    engine.objectfiles[1] = expected_first
    reason = "Repeated native object output"
elseif case == "reordered_objects" then
    local files = observed.targets[3].objectfiles
    files[1], files[2] = files[2], files[1]
    reason = "Missing or reordered native object"
elseif case == "missing_observation" then
    table.remove(observed.targets[3].objectfiles)
    reason = "Mismatched observed object target"
elseif case == "reordered_libraries" then
    observed.links[1], observed.links[2] = observed.links[2], observed.links[1]
    reason = "Duplicate or mismatched links"
elseif case == "duplicate_library" then
    static[1], observed.links[1] = system[1]:upper(), system[1]:upper()
    reason = "Duplicate or mismatched syslinks"
elseif case == "missing_system_library" then
    table.remove(system, 1)
    table.remove(observed.syslinks, 1)
    reason = "Missing required desktop system library"
elseif case == "activation" then
    plan.product_enabled = true
    reason = "Expected a matched complete native object inventory"
else
    error("unknown link fixture case")
end

local calls = 0
local env = setmetatable({
    os = {scriptdir = function() return fixture.helpers end},
    import = function(module, options)
        assert(module == "native_object_commands" and options.rootdir == fixture.helpers)
        return {check = function(actual, inputs)
            calls = calls + 1
            assert(actual == plan and inputs == records)
            return check(actual, inputs)
        end}
    end,
}, {__index = {assert = assert, type = type, ipairs = ipairs, table = table}})
local filename = fixture.helpers .. "/native_link_plan.lua"
local chunk
if setfenv then
    chunk = assert(loadfile(filename))
    setfenv(chunk, env)
else
    chunk = assert(loadfile(filename, "t", env))
end
chunk()
assert(calls == 0, "link plan import queried object commands")
local ok, result = pcall(env.describe, plan, records, observed)
if reason then
    assert(not ok and tostring(result):find(reason, 1, true), tostring(result))
    assert(calls == (case == "mixed_profile" and 0 or 1))
else
    assert(ok, tostring(result))
    assert(calls == 1 and result.core_configuration_id == id and result.name == p.name and
        result.mode == p.mode and result.platform == p.platform and result.arch == p.arch)
    for _, key in ipairs({"enabled", "product_enabled", "startup_verified",
            "link_eligible", "link_output", "link_verified", "full_vendor_closure_known"}) do
        assert(result[key] == false, key)
    end
    assert(result.status == "described" and #result.targets == 3)
    assert(result.targets[1].name == records[1].name and result.targets[1].vendor == "sdl")
    assert(result.targets[2].name == records[2].name and result.targets[2].vendor == "zlib")
    assert(result.targets[3].name == records[3].name and result.targets[3].vendor == nil)
    equal(result.targets[1].objectfiles, {expected_first})
    equal(result.targets[2].objectfiles, {expected_second})
    equal(result.targets[3].objectfiles, expected_engine)
    local flattened = {expected_first, expected_second}
    for _, file in ipairs(expected_engine) do table.insert(flattened, file) end
    equal(result.objectfiles, flattened)
    equal(result.links, static)
    equal(result.syslinks, system)
    equal(result.linkdirs, directories)
    assert(result.desktop.entry == entry and result.desktop.entry_symbol == (windows and "ShimMainCRTStartup" or "main"))
    if windows then
        assert(result.desktop.console_separate and result.desktop.resource == p.resource and result.desktop.icf)
    else
        assert(result.desktop.gc_sections and result.desktop.pie and result.desktop.relro and result.desktop.bind_now)
    end
end
