-- Inspection only. The caller supplies one isolated profile and owns all
-- materialization and generation. No target or comparison graph is modified.
local helpers = os.scriptdir()

local function check_profile(plan, selection, arch)
    assert(plan.name == selection.name and plan.mode == selection.mode
        and plan.platform == selection.platform and plan.arch == arch
        and plan.tools == selection.service_profile.tools
        and plan.debug_features == selection.service_profile.debug_features
        and plan.renderer == "forward_plus" and plan.enabled == false
        and plan.product_enabled == false, "Mismatched native product profile")
end

-- native_core_inputs.plan fingerprints these four authored inputs. A
-- generation receipt also needs the caller's independently matched ID.
local function check_core_inputs(layout, options, core)
    local function check(name, file)
        local digest = core.input_sha256 and core.input_sha256[name]
        assert(type(digest) == "string" and #digest == 64 and os.isfile(file)
            and hash.sha256(file):lower() == digest, "Missing or mismatched core fingerprint: " .. name)
    end
    check("COPYRIGHT.txt", path.join(layout.original, "COPYRIGHT.txt"))
    check("LICENSE.txt", path.join(layout.original, "LICENSE.txt"))
    check("README.md", path.join(layout.original, "thirdparty/README.md"))
    check("inventory.json", path.join(layout.workspace, "egp-tools/xmake/dependencies/inventory.json"))
    if core.generation_status or core.configuration_id or options.core_configuration_id
        or core.output_sha256 or core.produced_outputs or core.missing_outputs then
        local id = core.configuration_id
        assert((core.generation_status == "complete" or core.generation_status == "partial")
            and type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$")
            and id == options.core_configuration_id, "Missing or mismatched core configuration identity")
    end
end

local function has_flag(flags, expected)
    for _, flag in ipairs(flags) do
        if flag == expected then return true end
    end
    return false
end

local function match_profile_flags(manifest, platform)
    -- check_profile already binds the platform to selection.service_profile.
    -- Editor debug features also apply in release-mode editor builds.
    local editor = platform.name == "native_editor"
    local debug_features = editor or platform.mode == "debug"
    assert((platform.mode == "debug" or platform.mode == "release")
        and (editor or platform.name == "native_template_" .. platform.mode)
        and platform.tools == editor and platform.debug_features == debug_features,
        "Incompatible native profile and mode")
    -- Schema 1 does not emit these booleans. Explicit false is still a claim.
    for _, key in ipairs({"tools", "debug_features"}) do
        assert(manifest[key] == nil or manifest[key] == platform[key], "Producer profile flag differs: " .. key)
    end
    local defines = platform.compile.defines
    assert(has_flag(defines, "TOOLS_ENABLED") == editor and has_flag(defines, "DEBUG_ENABLED") == debug_features,
        "Native compile defines differ from selected profile")

    if platform.platform == "linux" then
        assert(manifest.entry_symbol == "main" and manifest.shim == nil and manifest.resource == nil
            and manifest.required_entry_flag == nil and manifest.required_shim_flag == nil,
            "Mismatched Linux producer entry metadata")
    else
        assert(platform.platform == "windows" and manifest.entry_symbol == "ShimMainCRTStartup"
            and manifest.shim == platform.shim and manifest.resource == platform.resource
            and manifest.required_entry_flag == "/ENTRY:ShimMainCRTStartup"
            and has_flag(platform.link.ldflags, manifest.required_entry_flag)
            and manifest.required_shim_flag == "/arch:SSE2", "Mismatched Windows producer entry metadata")
    end
end

-- Pure replay of native_source_manifest.collect order. firstparty is the
-- prefix, followed by authored platform units and then generated protocols.
local function match_sources(manifest, platform, core, id)
    assert(type(manifest) == "table" and type(manifest.comparison) == "string"
        and core and id and id == core.configuration_id and manifest.core_configuration_id == id
        and manifest.schema == 1 and manifest.name == platform.name and manifest.mode == platform.mode
        and manifest.platform == platform.platform and "native_" .. manifest.comparison == platform.name
        and manifest.enabled == false and manifest.product_enabled == false and manifest.startup_verified == false
        and manifest.parity == true and manifest.entry == platform.entry,
        "Mismatched producer source identity")
    match_profile_flags(manifest, platform)
    assert((manifest.status == "listed_inputs_present" or manifest.status == "missing_generated")
        and manifest.core_generation_status == core.generation_status
        and manifest.core_produced_count == #core.produced_outputs
        and manifest.core_missing_count == #core.missing_outputs, "Mismatched producer generation status")
    assert(type(manifest.sources) == "table" and type(manifest.firstparty) == "table"
        and type(manifest.generated_sources) == "table", "Missing ordered producer source lists")
    local units, prefix = platform.units, manifest.firstparty
    local last_platform = #prefix + #platform.spec.sources
    assert(#manifest.sources == #units and last_platform + #platform.spec.generated_sources == #units,
        "Mismatched producer source counts")
    local generated = 0
    for i, unit in ipairs(units) do
        local file = manifest.sources[i]:gsub("\\", "/")
        local origin = i <= #prefix and "firstparty" or (i <= last_platform and "platform" or "protocol")
        assert(unit.relative == file and unit.origin == origin, "Producer source or origin differs at " .. i .. ": " .. file)
        if file == platform.shim then
            assert(has_flag(unit.options.cxflags, manifest.required_shim_flag), "Producer CPU shim flag differs")
        end
        if origin == "firstparty" then
            assert(prefix[i]:gsub("\\", "/") == file, "Producer first-party order differs at " .. i .. ": " .. file)
        end
        local expected = origin == "protocol" or (origin == "firstparty" and file:find("%.gen%.") ~= nil)
        assert(unit.generated == expected, "Producer generated origin differs: " .. file)
        if expected then
            generated = generated + 1
            local source = manifest.generated_sources[generated]
            assert(source and source:gsub("\\", "/") == file, "Producer generated order differs: " .. file)
        end
    end
    assert(generated == #manifest.generated_sources, "Mismatched producer generated source count")
end

local function collect(report, layout, selection, options, core)
    -- compose owns the sole spec and already uses native_product_sources.
    local platform = import("native_product_platform", {rootdir = helpers}).compose(layout, selection, options)
    check_profile(platform, selection, options.arch)
    report.platform_plan = platform
    local windows = platform.platform == "windows"
    local owners, required, generated_units = {}, {}, {}
    local function claim(file, owner)
        local key = path.normalize(file):gsub("\\", "/")
        if windows then key = key:lower() end
        local prior = owners[key]
        if prior then
            -- These two recipes deliberately compile independent sample widths.
            assert((prior == "jpeg-12" and owner == "jpeg-8") or (prior == "jpeg-8" and owner == "jpeg-12"),
                "Repeated compilation unit in " .. prior .. " and " .. owner .. ": " .. file)
            owners[key] = "jpeg-8 + jpeg-12"
        else
            owners[key] = owner
        end
    end
    local function require_input(rel)
        if required[rel] then return end
        required[rel] = true
        table.insert(report.required_generated, rel)
        if not os.isfile(path.join(layout.generated, rel)) then
            table.insert(report.missing_generated, rel)
        end
    end

    report.stage = "generated_inputs"
    require_input("modules/modules_enabled.gen.h")
    for _, unit in ipairs(platform.units) do
        claim(unit.file, unit.origin)
        if unit.generated then
            generated_units[unit.relative] = true
            require_input(unit.relative)
            if unit.origin == "protocol" then
                require_input((unit.relative:gsub("%.c$", ".h")))
            end
        end
    end
    if core then
        assert(core.name == selection.name and core.mode == selection.mode and core.platform == selection.platform
            and core.product_enabled == false and #core.modules == #selection.modules, "Mismatched native core plan")
        for i, name in ipairs(selection.modules) do
            assert(core.modules[i] == name, "Mismatched core module order")
        end
        check_core_inputs(layout, options, core)
        report.core_configuration_id = core.configuration_id
        local seen = {}
        for _, rel in ipairs(core.outputs) do
            assert(not seen[rel], "Duplicate core output: " .. rel)
            seen[rel] = true
            if rel:match("%.cpp$") then
                assert(generated_units[rel], "Unowned generated core unit: " .. rel)
            end
            require_input(rel)
        end
        report.core_status = core.generation_status or "planned"
    else
        assert(not options.core_configuration_id, "Missing expected native core receipt")
        report.core_status = "missing_core_plan"
    end

    if options.source_manifest ~= nil then
        report.stage = "source_manifest"
        match_sources(options.source_manifest, platform, core, report.core_configuration_id)
    end

    report.stage = "vendors"
    local vendors = import("native_product_vendors", {rootdir = helpers}).describe(layout, selection, platform)
    check_profile(vendors, selection, platform.arch)
    local groups = {}
    for _, name in ipairs(vendors.objects) do
        local group = vendors.groups[name]
        assert(not groups[name] and group and group.name == name and #group.files > 0,
            "Repeated or unresolved vendor object group: " .. name)
        groups[name] = true
        for _, file in ipairs(group.files) do claim(file, name) end
    end
    for name, group in pairs(vendors.groups) do
        assert(groups[name] or (group.headeronly and #group.files == 0), "Unowned vendor group: " .. name)
    end
    for _, rel in ipairs(vendors.generated_inputs) do require_input(rel) end
    report.vendors = vendors
    report.full_vendor_closure_known = vendors.full_vendor_closure_known == true
    report.unavailable = vendors.unavailable
    report.stage = "inventory"
    report.source_manifest_matched = options.source_manifest ~= nil
    report.status = "described"
end

-- Pass the trusted producer result as options.source_manifest for ordered replay.
-- core is the optional native_core_inputs inventory. Its generation status
-- is advisory. The separate receipt verifier must qualify the physical files.
function describe(layout, selection, options, core)
    local report = {enabled = false, product_enabled = false, startup_verified = false,
        status = "unsupported", stage = "platform_sources", source_manifest_matched = false, full_vendor_closure_known = false,
        required_generated = {}, missing_generated = {}}
    try { function ()
        collect(report, layout, selection, options, core)
    end, catch { function (errors)
        report.reason = tostring(errors)
    end } }
    return report
end
