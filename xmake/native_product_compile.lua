-- Settings only. The isolated graph owner supplies a fresh object target and
-- independent verification of this exact in-memory plan and its mirror.
local helpers = os.scriptdir()

local function check_settings(platform)
    local c = platform.compile
    local windows = platform.platform == "windows"
    local tools = platform.name == "native_editor"
    local debug_features = tools or platform.mode == "debug"
    assert((platform.mode == "debug" or platform.mode == "release")
        and (tools or platform.name == "native_template_" .. platform.mode)
        and platform.tools == tools and platform.debug_features == debug_features
        and platform.renderer == "forward_plus", "Invalid native product profile")
    local defines = {}
    for _, flag in ipairs(c.defines) do defines[flag] = true end
    assert(defines.VULKAN_ENABLED and defines.RD_ENABLED and defines.FORWARD_RD_ENABLED
        and not defines.GD_MONO_HOT_RELOAD and not defines.MODULE_MONO_ENABLED and not defines.TESTS_ENABLED
        and (defines.TOOLS_ENABLED == true) == tools and (defines.NO_EDITOR_SPLASH == true) == tools
        and (defines.DEBUG_ENABLED == true) == debug_features, "Inconsistent native product defines")
    assert(c.symbols == "none" and c.optimize == (not windows and debug_features and "faster" or "fastest")
        and #c.includedirs > 0 and type(c.cflags) == "table" and #c.cxflags > 0 and #c.cxxflags > 0,
        "Incomplete native compiler settings")
    if windows then
        assert(platform.arch == "x64" and c.runtimes == "MT" and defines["_HAS_EXCEPTIONS=0"]
            and #c.languages == 2 and c.languages[1] == "c17" and c.languages[2] == "cxx17"
            and table.contains(c.cxflags, "/fp:strict") and table.contains(c.cxxflags, "/Zc:__cplusplus"),
            "Expected native MSVC settings")
    else
        assert(platform.platform == "linux" and platform.arch == "x86_64" and c.runtimes == nil
            and #c.languages == 1 and c.languages[1] == "gnuxx17" and table.contains(c.cflags, "-std=gnu17")
            and table.contains(c.cxxflags, "-fno-exceptions") and table.contains(c.cxflags, "-msse4.2")
            and table.contains(c.cxflags, "-fPIE") and table.contains(c.cxflags, "-ffp-contract=off")
            and table.contains(c.cxflags, "-fvisibility=hidden"), "Expected native Linux settings")
    end
end

local function preflight(target, plan, verified)
    assert(verified and verified.plan == plan and verified.compile_eligible == true
        and verified.mirror_verified == true and verified.generated_verified == true
        and verified.platform_verified == true and verified.vendor_exports_verified == true,
        "Missing independent native compile verification")
    local id = plan.core_configuration_id
    assert(plan.status == "described" and plan.stage == "inventory" and plan.core_status == "complete"
        and plan.compile_eligible ~= false
        and plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false
        and type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$")
        and id == verified.core_configuration_id and #plan.missing_generated == 0
        and #plan.required_generated > 0, "Incomplete native product plan")
    local platform, vendors = plan.platform_plan, plan.vendors
    assert(target:kind() == "object" and target:plat() == platform.platform and target:arch() == platform.arch
        and not target:data("egp.native.compile") and not target:data("egp.warnings.applied")
        and #(target:get("files") or {}) == 0 and import("core.project.config").get("mode") == platform.mode,
        "Expected an unused matching native object target")
    assert(platform.enabled == false and platform.product_enabled == false and platform.startup_verified == false
        and vendors.graphics == "vulkan" and vendors.renderer == platform.renderer
        and platform.source == platform.generated and vendors.enabled == false and vendors.product_enabled == false
        and vendors.name == platform.name and vendors.mode == platform.mode and vendors.platform == platform.platform
        and vendors.arch == platform.arch and vendors.tools == platform.tools
        and vendors.debug_features == platform.debug_features, "Mismatched native product inputs")
    check_settings(platform)
    for _, rel in ipairs(plan.required_generated) do
        assert(os.isfile(path.join(platform.generated, rel)), "Missing generated input: " .. rel)
    end
    local seen = {}
    for _, unit in ipairs(platform.units) do
        local key = path.normalize(unit.file)
        if platform.platform == "windows" then key = key:lower() end
        assert((unit.origin == "firstparty" or unit.origin == "platform" or unit.origin == "protocol")
            and not seen[key] and type(unit.options) == "table" and os.isfile(unit.file),
            "Duplicate, incomplete or missing product unit: " .. unit.file)
        seen[key] = true
        if platform.platform == "windows" then
            local shim = unit.relative == platform.shim
            local flags = unit.options.cxflags
            assert(table.contains(flags, shim and "/arch:SSE2" or "/d2archSSE42")
                and not table.contains(flags, shim and "/d2archSSE42" or "/arch:SSE2"),
                "Wrong per-file Windows ISA: " .. unit.relative)
        end
    end
    assert(#platform.units > 0 and #vendors.objects > 0, "Empty native compilation inventory")
    for _, name in ipairs(vendors.objects) do
        local group = vendors.groups[name]
        assert(group and group.name == name and not group.headeronly and #group.files > 0,
            "Unresolved native vendor group: " .. name)
    end
end

function apply(target, plan, verified)
    preflight(target, plan, verified)
    local paths = import("paths", {rootdir = helpers})
    local warnings = import("warnings", {rootdir = helpers})
    local platform = plan.platform_plan
    local c = platform.compile
    local names = table.keys(plan.vendors.groups)
    table.sort(names)

    target:data_set("egp.native.compile", plan.core_configuration_id)
    target:set("policy", "build.ccache", false)
    target:set("languages", table.unpack(c.languages))
    target:set("optimize", c.optimize)
    target:set("symbols", c.symbols)
    if c.runtimes then target:set("runtimes", c.runtimes) end
    for _, name in ipairs(names) do
        local exports = plan.vendors.groups[name].exports
        if exports then
            if exports.includedirs then target:add("includedirs", exports.includedirs) end
            if exports.defines then target:add("defines", exports.defines) end
        end
    end
    target:add("includedirs", c.includedirs)
    target:add("defines", c.defines)
    for _, key in ipairs({"cflags", "cxflags", "cxxflags"}) do
        if #c[key] > 0 then target:add(key, c[key], {force = true}) end
    end
    warnings.apply(target)
    for _, unit in ipairs(platform.units) do
        paths.add_source(target, unit.file, table.copy(unit.options))
    end
end
