-- Data only. Never depend on the comparison object targets: those pull in
-- egp-engine-generated and use a different mirror. Treat recipe views as const.
local helpers = os.scriptdir()

local function architecture(plat, arch)
    assert((plat == "windows" and arch == "x64") or (plat == "linux" and arch == "x86_64"),
        "Native vendor plans require Windows x64 or Linux x86_64")
    return "x86_64"
end

-- Dedicated has no graphical module selection. An empty list is not a
-- qualified production closure and must never trigger graphical defaults.
function dedicated(plat, arch, mode)
    architecture(plat, arch)
    local profile = import("native_service_profiles", {rootdir = helpers}).profiles().native_dedicated
    assert(mode == profile.mode and not profile.tools and not profile.mono and not profile.gde
        and #profile.modules == 0 and #profile.required_vendor_groups == 0,
        "Dedicated vendor requirements changed; review the dedicated service graph")
    return {name = profile.name, platform = plat, arch = arch, mode = mode, groups = {}, objects = {},
        enabled = false, product_enabled = false, full_vendor_closure_known = false,
        unavailable = profile.unavailable}
end

-- Only the ownership edges live here. The shared recipes own every file,
-- feature define, ABI variant, include directory, optimization and export.
local providers = {
    astcenc = {"astcenc"}, basis_universal = {"basis-universal"}, bcdec = {"bcdec"},
    csg = {"manifold"}, cvtt = {"cvtt"}, etcpak = {"etcpak"}, fbx = {"ufbx"},
    freetype = {"freetype"}, glslang = {"glslang"}, jolt_physics = {"jolt-physics"},
    jpg = {"jpeg-common", "jpeg-8", "jpeg-12"}, ktx = {"libktx"},
    meshoptimizer = {"meshoptimizer"}, msdfgen = {"msdfgen"},
    navigation_2d = {"rvo2-2d"}, navigation_3d = {"recast", "rvo2-3d"},
    ogg = {"libogg"}, raycast = {"embree-sse2"}, svg = {"thorvg"},
    text_server_adv = {"graphite", "harfbuzz", "icu4c"}, theora = {"libtheora"},
    tinyexr = {"tinyexr"}, vhacd = {"vhacd"}, vorbis = {"libvorbis"},
    webp = {"libwebp"}, xatlas_unwrap = {"xatlas"}
}

function describe(layout, selection, platform)
    local plat, mode = selection.platform, selection.mode
    local arch = platform.arch
    local abi = architecture(plat, arch)
    assert(platform.platform == plat and platform.name == selection.name and platform.mode == mode
        and platform.renderer == "forward_plus" and platform.enabled == false and platform.product_enabled == false
        and platform.source == layout.source and platform.generated == layout.generated,
        "Mismatched native platform and vendor inputs")
    assert(path.is_absolute(layout.workspace) and path.is_absolute(layout.original)
        and path.is_absolute(layout.source) and path.normalize(layout.source) == path.normalize(layout.generated)
        and path.normalize(layout.source) ~= path.normalize(layout.original), "Expected isolated native vendor mirror")
    local config = import("core.project.config")
    local graph = import("graph", {rootdir = helpers})
    local profile = graph.profile()
    local service = selection.service_profile
    assert(selection.enabled == false and selection.product_enabled == false and selection.module_inputs_ready
        and service and service.name == selection.name and service.enabled == false and service.product_enabled == false
        and service.mono == false and service.gde == false and service.engine_tests == false
        and selection.name == "native_" .. profile.name and service.tools == profile.tools
        and service.debug_features == profile.debug_features and graph.graphics() == "vulkan"
        and (config.get("mode") or "debug") == mode and not config.get("egp_engine_tests"),
        "Expected matching disabled native graphical profile and vendor ABI")
    local adapter = import("native_module_graph", {rootdir = helpers})
    local expected = adapter.describe(layout.original, selection.name, mode, plat)
    assert(expected.module_inputs_ready and expected.service_profile and expected.product_enabled == false,
        expected.reason or "Incomplete native vendor inputs")
    assert(#selection.modules == #expected.modules, "Native vendor module count mismatch")
    local required = {}
    local function require_groups(names)
        for _, name in ipairs(names) do required[name] = true end
    end
    require_groups({"misc", "brotli", "pcre2", "clipper2", "zlib", "zstd", "libpng", "sdl", "qoa",
        "spirv-reflect", "fsr2", "volk", "vulkan-allocator", "re-spirv"})
    require_groups(expected.service_profile.required_vendor_groups)
    for i, name in ipairs(expected.modules) do
        assert(selection.modules[i] == name, "Native vendor module mismatch at " .. i)
        require_groups(providers[name] or {})
    end

    local vendor = import("vendor", {rootdir = helpers})
    local recipes = vendor.validate(layout, plat, abi, mode)
    local groups, objects, owners = {}, {}, {}
    local names = table.keys(required)
    table.sort(names)
    for _, name in ipairs(names) do
        local group = recipes[name]
        assert(group and group.name == name, "Missing native vendor recipe: " .. name)
        if name == "etcpak" then
            -- The shared recipe already provides all encoder and decoder units.
            -- Template opt-in affects only the caller export. Never edit the cache.
            local sources = import("native_product_sources", {rootdir = helpers})
            group = table.copy(group)
            group.exports = table.copy(group.exports)
            group.exports.defines = sources.etcpak_defines(selection, group.exports.defines)
        end
        -- The shared Linux recipes default to both surfaces. Match the
        -- actual platform selection without changing the cached group.
        if plat == "linux" and (name == "volk" or name == "vulkan-allocator") then
            local flags = {}
            for _, flag in ipairs(group.defines) do
                if (flag ~= "VK_USE_PLATFORM_XLIB_KHR" and flag ~= "VK_USE_PLATFORM_WAYLAND_KHR")
                    or table.contains(platform.compile.defines, flag) then
                    table.insert(flags, flag)
                end
            end
            group = table.copy(group)
            group.defines = flags
        end
        if name == "bcdec" then
            assert(group.headeronly and #group.files == 0 and #group.headers > 0, "Expected header-only bcdec")
            for _, header in ipairs(group.headers) do assert(os.isfile(header), "Missing bcdec header: " .. header) end
        else
            assert(#group.files > 0, "Empty native vendor recipe: " .. name)
            table.insert(objects, name)
        end
        for _, file in ipairs(group.files) do
            local prior = owners[file]
            -- jpeg-12 and jpeg-8 deliberately compile the same sources with
            -- distinct BITS_IN_JSAMPLE definitions in separate object groups.
            assert(not prior or (prior == "jpeg-12" and name == "jpeg-8"),
                "Duplicate native vendor source in " .. name .. ": " .. file)
            owners[file] = name
        end
        groups[name] = group
    end
    return {name = selection.name, platform = plat, arch = arch, mode = mode,
        tools = profile.tools, debug_features = profile.debug_features, graphics = "vulkan",
        renderer = "forward_plus", groups = groups, objects = objects, enabled = false,
        generated_inputs = {"thirdparty/icu4c/icudata.gen.h"},
        product_enabled = false, full_vendor_closure_known = false,
        unavailable = expected.service_profile.unavailable}
end
