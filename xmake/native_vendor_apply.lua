-- One predeclared, private object target per selected group. The caller
-- owns verification, target registration, dependencies and output paths.
local helpers = os.scriptdir()
local applied = "egp.native.vendor.group"

local function verify(plan, eligibility)
    assert(plan.status == "described" and plan.stage == "inventory" and plan.enabled == false
        and plan.product_enabled == false and plan.startup_verified == false
        and plan.compile_eligible ~= false and plan.core_status == "complete" and #plan.required_generated > 0 and #plan.missing_generated == 0,
        "Expected a complete disabled native product inventory")
    local id = plan.core_configuration_id
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$")
        and eligibility and eligibility.plan == plan and eligibility.core_configuration_id == id
        and eligibility.compile_eligible == true and eligibility.mirror_verified == true
        and eligibility.generated_verified == true and eligibility.platform_verified == true
        and eligibility.vendor_exports_verified == true and eligibility.vendor_inputs_verified == true,
        "Missing verified native vendor inputs for this product plan")

    local platform, vendors = plan.platform_plan, plan.vendors
    local profile = import("native_profiles", {rootdir = helpers}).profiles()[platform.name]
    assert(profile and profile.graphics == "vulkan" and platform.renderer == profile.renderer
        and platform.tools == profile.tools and platform.debug_features == profile.debug_features
        and (platform.mode == "debug" or platform.mode == "release")
        and (not profile.mode or platform.mode == profile.mode)
        and platform.enabled == false and platform.product_enabled == false and platform.startup_verified == false
        and vendors.enabled == false and vendors.product_enabled == false and vendors.graphics == profile.graphics,
        "Expected disabled native graphical vendor plan")
    for _, key in ipairs({"name", "mode", "platform", "arch", "tools", "debug_features", "renderer"}) do
        assert(vendors[key] == platform[key], "Native vendor identity mismatch: " .. key)
    end
    return platform, vendors
end

-- Keep these vendor-only dialect overrides aligned with vendors.lua.
local c23 = {sdl = true, ["jpeg-common"] = true, ["jpeg-8"] = true, ["jpeg-12"] = true, libtheora = true}

function apply(target, plan, eligibility, name)
    local platform, vendors = verify(plan, eligibility)
    local plat, arch = platform.platform, platform.arch
    assert(((plat == "linux" and arch == "x86_64") or (plat == "windows" and arch == "x64"))
        and target:plat() == plat and target:arch() == arch
        and import("core.project.config").get("mode") == platform.mode, "Native vendor target mismatch")
    assert(target:kind() == "object" and target:name() == "egp-native-vendor-" .. name
        and not target:data(applied) and not target:data("egp.native.compile")
        and not target:data("egp.warnings.applied") and not target:get("files"), "Expected a fresh isolated vendor object target")
    local group = vendors.groups[name]
    local count = 0
    for _, object in ipairs(vendors.objects) do
        if object == name then count = count + 1 end
    end
    assert(count == 1 and group and group.name == name and not group.headeronly and #group.files > 0,
        "Expected one selected vendor object group: " .. name)

    local compile = platform.compile
    assert(platform.source and platform.source == platform.generated and #compile.includedirs > 0
        and compile.optimize and compile.symbols == "none" and (plat ~= "windows" or compile.runtimes == "MT"),
        "Incomplete native vendor compile settings")
    for _, rel in ipairs(vendors.generated_inputs) do
        assert(os.isfile(path.join(platform.generated, rel)), "Missing generated vendor input: " .. rel)
    end
    local seen = {}
    for _, file in ipairs(group.files) do
        local key = path.normalize(file)
        if plat == "windows" then key = key:lower() end
        assert(not seen[key] and os.isfile(file), "Missing or repeated vendor source: " .. file)
        seen[key] = true
    end
    target:data_set(applied, name)
    target:set("policy", "build.ccache", false)
    target:set("languages", "c17", "cxx17")
    target:set("symbols", "none")
    target:add("includedirs", compile.includedirs, group.includedirs)
    target:add("defines", compile.defines, group.defines)
    target:set("optimize", group.optimize or compile.optimize)

    -- Vendor targets do not inherit the first-party visibility or per-file flags.
    if plat == "linux" then
        target:set("languages", name == "astcenc" and "gnuxx20" or "gnuxx17")
        target:add("cflags", c23[name] and "-std=gnu23" or "-std=gnu17", {force = true})
        target:add("defines", "LINUXBSD_ENABLED", "UNIX_ENABLED", "_FILE_OFFSET_BITS=64")
        target:add("cxflags", "-pipe", "-ffp-contract=off", "-msse4.2", "-fPIE", {force = true})
        target:add("cxxflags", "-fno-exceptions", {force = true})
    else
        target:set("runtimes", "MT")
        if name == "astcenc" then target:set("languages", "c17", "cxx20") end
        if name == "manifold" then target:add("defines", "MANIFOLD_MSVC") end
        if c23[name] then target:set("languages", "clatest", "cxx17") end
        target:add("defines", "WINDOWS_ENABLED", "WIN32", "_WIN64", "NOMINMAX", "_HAS_EXCEPTIONS=0")
        target:add("cxflags", "/utf-8", "/bigobj", {force = true})
        local msvc = import("graph", {rootdir = helpers}).msvc_flags()
        target:add("cxflags", msvc.cxflags, {force = true})
        target:add("cxxflags", msvc.cxxflags, {force = true})
        if name == "vulkan-allocator" then target:add("cxflags", "/FIwindows.h", {force = true}) end
    end
    for _, key in ipairs({"cxflags", "cflags", "cxxflags"}) do
        if group[key] and #group[key] > 0 then target:add(key, group[key], {force = true}) end
    end
    import("warnings", {rootdir = helpers}).apply(target)
    local paths = import("paths", {rootdir = helpers})
    for _, file in ipairs(group.files) do paths.add_source(target, file) end
end
