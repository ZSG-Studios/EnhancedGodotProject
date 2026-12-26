-- In-memory inventory only. No linker, target registration or authorization.
local helpers = os.scriptdir()

local function identity(value, windows)
    assert(type(value) == "string" and value ~= "", "Missing native link input")
    local normalized = value:gsub("\\", "/")
    return windows and normalized:lower() or normalized
end

local function ordered(actual, expected, label)
    assert(type(actual) == "table" and #actual == #expected, "Incomplete " .. label)
    for i, value in ipairs(expected) do
        assert(actual[i] == value, "Mismatched " .. label .. " at " .. i)
    end
end

local function libraries(platform, observed, result)
    local windows = platform.platform == "windows"
    local spec, link = platform.spec, platform.link
    local names = {}
    local function collect(field, expected, seen)
        local declared, actual = link[field], observed[field]
        ordered(declared, expected, field)
        assert(type(actual) == "table" and #actual == #declared, "Incomplete observed " .. field)
        local values = {}
        for i, value in ipairs(declared) do
            local key = identity(value, windows)
            assert(not seen[key] and key == identity(actual[i], windows), "Duplicate or mismatched " .. field)
            seen[key] = true
            values[i] = value
        end
        return values
    end
    result.linkdirs = collect("linkdirs", spec.linkdirs or {}, {})
    result.links = collect("links", spec.static_links or {}, names)
    result.syslinks = collect("syslinks", spec.links, names)
    local system = {}
    for _, name in ipairs(result.syslinks) do system[identity(name, windows)] = true end
    local required = windows and {"kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"}
        or {"pthread", "dl", "rt", "m"}
    for _, name in ipairs(required) do assert(system[name], "Missing required desktop system library") end
end

local function desktop(platform)
    local link, entry = platform.link, platform.entry
    local units = {}
    for _, unit in ipairs(platform.units) do units[unit.relative] = unit end
    assert(units[entry] and units[entry].origin == "platform", "Missing native platform entry")
    if platform.platform == "linux" then
        assert(entry == "platform/linuxbsd/godot_linuxbsd.cpp" and not platform.shim
            and not platform.resource and not platform.console and not link.msvc_link_flags,
            "Inconsistent Linux entry")
        ordered(link.ldflags, {"-Wl,--gc-sections", "-pie", "-Wl,-z,relro", "-Wl,-z,now"}, "Linux link settings")
        return {entry = entry, entry_symbol = "main", gc_sections = true, pie = true, relro = true, bind_now = true}
    end

    local win = "platform/windows/"
    local shim = win .. "cpu_feature_validation.c"
    local suffix = platform.tools and ".rc" or "_template.rc"
    local resource = win .. "godot_res" .. suffix
    local console = win .. "console_wrapper_windows.cpp"
    local wrapper = win .. "godot_res_wrap" .. suffix
    assert(entry == win .. "godot_windows.cpp" and platform.shim == shim and units[shim]
        and platform.resource == resource and units[resource] and platform.compile.runtimes == "MT"
        and platform.console and platform.console.entry == console and platform.console.resource == wrapper
        and not units[console] and not units[wrapper], "Inconsistent Windows startup inputs")
    ordered(link.ldflags, {"/SUBSYSTEM:WINDOWS", "/ENTRY:ShimMainCRTStartup", "/STACK:8388608"},
        "Windows link settings")
    local msvc = link.msvc_link_flags
    assert(msvc and type(msvc[2]) == "string" and msvc[2]:match("^/PDB:.+"), "Missing Windows PDB setting")
    local icf = not platform.debug_features
    ordered(msvc, {"/DEBUG:FULL", msvc[2], "/INCREMENTAL:NO", "/OPT:REF", icf and "/OPT:ICF" or "/OPT:NOICF"},
        "MSVC link settings")
    return {entry = entry, entry_symbol = "ShimMainCRTStartup", subsystem = "windows", stack_bytes = 8388608,
        shim = shim, resource = resource, console_separate = true, debug_full = true, pdb_required = true,
        incremental = false, opt_ref = true, icf = icf}
end

-- Records follow native_object_commands.check. Observations are separate,
-- ordered object identities, never command strings or a discovery callback.
function describe(plan, records, observed)
    local platform, vendors = plan.platform_plan, plan.vendors
    local windows = platform.platform == "windows"
    assert(observed.core_configuration_id == plan.core_configuration_id and observed.name == platform.name
        and observed.mode == platform.mode and observed.platform == platform.platform and observed.arch == platform.arch,
        "Mismatched link inventory configuration")
    local checked = import("native_object_commands", {rootdir = helpers}).check(plan, records)
    assert(#observed.targets == checked.targets, "Incomplete observed object target list")
    local result = {
        status = "described", enabled = false, product_enabled = false, startup_verified = false,
        link_eligible = false, link_output = false, link_verified = false,
        name = platform.name, mode = platform.mode, platform = platform.platform, arch = platform.arch,
        core_configuration_id = checked.core_configuration_id, desktop = desktop(platform),
        full_vendor_closure_known = plan.full_vendor_closure_known == true and vendors.full_vendor_closure_known == true,
        targets = {}, objectfiles = {}
    }
    libraries(platform, observed, result)
    -- Rule batches may be interleaved. Resolve each source inside its own
    -- target so JPEG component widths retain distinct object identities.
    for index, record in ipairs(records) do
        local target = observed.targets[index]
        local group = vendors.objects[index]
        local inputs = group and vendors.groups[group].files or platform.units
        assert(target.name == record.name and #target.objectfiles == #inputs, "Mismatched observed object target")
        local by_source = {}
        for _, batch in ipairs(record.batches) do
            for i, source in ipairs(batch.sourcefiles) do
                by_source[identity(source, windows)] = batch.objectfiles[i]
            end
        end
        local row = {name = record.name, vendor = group, objectfiles = {}}
        for i, item in ipairs(inputs) do
            local source = group and item or item.file
            local object = by_source[identity(source, windows)]
            assert(identity(target.objectfiles[i], windows) == identity(object, windows),
                "Missing or reordered native object in target " .. index)
            row.objectfiles[i] = object
            table.insert(result.objectfiles, object)
        end
        result.targets[index] = row
    end
    assert(#result.objectfiles == checked.compiled + checked.resources, "Incomplete native object inventory")
    return result
end
