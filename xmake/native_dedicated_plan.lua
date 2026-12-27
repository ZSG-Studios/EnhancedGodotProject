-- Inspection only. No target, generator, service or process is started here.
local helpers = os.scriptdir()

-- Common implementation pairs from native_world_dedicated.lua, in link order.
-- The diagnostic main is deliberately absent. DedicatedRuntime is a lifecycle
-- provider, not an executable entry.
local world_units = {
    "standalone", "documents", "world_runtime", "tag_snapshot", "sparse_tags",
    "world", "scheduler",
    "fixed_step", "lifecycle", "system_graph", "type_registry", "component_store",
    "dedicated_runtime"
}

local function disabled()
    return {enabled = false, product_enabled = false, eligible = false,
        compiled = false, linked = false, startup_verified = false,
        platform_link_closure_verified = false, full_vendor_closure_known = false}
end

local function collect_world(report, engine)
    report.required_sources, report.required_headers, report.missing_inputs = {}, {}, {}
    local function require_file(list, name)
        local relative = "core/egp_world/" .. name
        table.insert(list, relative)
        if not os.isfile(path.join(engine, relative)) then
            table.insert(report.missing_inputs, relative)
        end
    end
    for _, stem in ipairs(world_units) do
        require_file(report.required_sources, stem .. ".cpp")
        require_file(report.required_headers, stem .. ".h")
    end
    require_file(report.required_headers, "component_state.h")
    require_file(report.required_headers, "runtime_tag_policy.h")
    require_file(report.required_headers, "field_migration.h")
    require_file(report.required_headers, "cooked_scene.h")
    require_file(report.required_headers, "document_history.h")
    require_file(report.required_headers, "physics_participant.h")
    require_file(report.required_headers, "behavior_player.h")
    require_file(report.required_headers, "terrain_identity.h")
end

local function collect(layout, selection, options)
    for key in pairs(selection) do
        assert(key == "name" or key == "mode" or key == "platform", "Unexpected dedicated selection field")
    end
    for key in pairs(options) do
        assert(key == "arch", "Unexpected dedicated option")
    end
    local plat, arch = selection.platform, options.arch
    assert(selection.name == "native_dedicated" and selection.mode == "release",
        "Expected the dedicated release profile")
    assert(os.host() == plat and ((plat == "windows" and arch == "x64")
        or (plat == "linux" and arch == "x86_64")), "Dedicated requires native Windows x64 or Linux x86_64")
    local engine = layout.original
    assert(type(engine) == "string" and path.is_absolute(engine) and os.isdir(engine),
        "Expected the absolute authored engine root")

    local profiles = import("native_profiles", {rootdir = helpers})
    local base = profiles.profiles().native_dedicated
    local services = import("native_service_profiles", {rootdir = helpers}).profiles().native_dedicated
    local candidate, reason = profiles.service_candidate(base, services)
    assert(candidate, reason)
    assert(base.name == selection.name and base.mode == selection.mode and base.tools == false
        and base.debug_features == false and base.graphics == "none" and base.renderer == "none"
        and base.audio == false and base.mono == false and base.gde == false and base.engine_tests == false
        and #base.modules == 0 and #candidate.modules == 0 and candidate.constraints.dedicated_scene_wrappers_excluded,
        "Dedicated profile changed; review the headless dependency boundary")

    local report = disabled()
    report.name, report.mode, report.platform, report.arch = base.name, base.mode, plat, arch
    report.directory = base.directory
    report.graphics, report.renderer, report.audio = base.graphics, base.renderer, base.audio
    report.tools, report.debug_features = base.tools, base.debug_features
    report.mono, report.gde, report.engine_tests = base.mono, base.gde, base.engine_tests
    report.requires_window, report.requires_dotnet_sdk, report.requires_clr = false, false, false
    collect_world(report, engine)

    -- Match the release ABI from native_world_dedicated.lua.
    report.compile = {languages = {"cxx23"}, exceptions = "cxx", includedirs = {engine}}
    report.link = {ldflags = {}}
    if plat == "windows" then
        report.compile.runtimes = "MD"
        report.compile.cxxflags = {"/Zc:preprocessor", "/permissive-", "/utf-8"}
        report.compile.cxxflags_tools = "cl"
    else
        report.compile.cxxflags = {"-pthread"}
        report.link.ldflags = {"-pthread"}
    end

    local inventory = import("native_dedicated_providers", {rootdir = helpers}).describe(plat, arch, base.mode)
    assert(inventory.status == "described" and inventory.eligible == false and inventory.enabled == false
        and inventory.product_enabled == false and inventory.full_vendor_closure_known == false,
        inventory.reason or "Expected an inactive dedicated provider inventory")
    assert(inventory.name == base.name and inventory.platform == plat and inventory.arch == arch
        and inventory.mode == base.mode and inventory.platform_link_closure_verified == false
        and inventory.startup_verified == false, "Mismatched dedicated inventory")
    local inputs = inventory.prerequisites
    assert(inputs.bootstrap == "core/egp_world/dedicated_runtime.cpp"
        and inputs.excluded_entry == "core/egp_world/dedicated_main.cpp"
        and inputs.language == report.compile.languages[1] and inputs.exceptions == report.compile.exceptions
        and inputs.runtime == report.compile.runtimes
        and table.concat(inputs.compile_flags, " ") == table.concat(report.compile.cxxflags, " ")
        and table.concat(inputs.link_flags, " ") == table.concat(report.link.ldflags, " "),
        "Dedicated World prerequisites disagree with the platform")
    assert(#inventory.providers > 0 and #inventory.required_vendor_groups == 0,
        "Dedicated provider declarations require review")
    report.providers, report.unavailable = inventory.providers, inventory.unavailable
    report.vendor_groups, report.prerequisites = inventory.vendor_groups, inventory.prerequisites
    local ids = {}
    for _, provider in ipairs(report.providers) do
        assert(type(provider.id) == "string" and provider.id ~= "" and not ids[provider.id]
            and type(provider.available) == "boolean", "Invalid or repeated dedicated provider")
        ids[provider.id] = true
        for _, group in ipairs(provider.vendor_groups) do
            local recipe = report.vendor_groups[group]
            assert(recipe and recipe.selected == false, "Expected an unselected vendor candidate: " .. group)
        end
    end

    -- No product entry is declared. Neither source presence nor a caller
    -- flag can qualify the diagnostic as a server executable.
    report.missing_entry = true
    report.blockers = {"missing_entry", "unverified_provider_closure", "unverified_platform_link"}
    if #report.missing_inputs > 0 then table.insert(report.blockers, "missing_inputs") end
    report.status = "described"
    return report
end

-- layout.original is the absolute engine root. No caller-supplied entry,
-- dependency list, or graphical options are accepted.
function describe(layout, selection, options)
    local report = disabled()
    report.status = "unsupported"
    try { function ()
        report = collect(layout, selection, options)
    end, catch { function (errors)
        report.reason = tostring(errors)
    end } }
    return report
end
