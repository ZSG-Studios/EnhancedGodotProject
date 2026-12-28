-- Data only. No target, source registration, generation or product activation.
local helpers = os.scriptdir()

local function feature(config, options, key)
    local configured = config.get("egp_" .. key)
    local requested = options[key]
    assert(requested == nil or type(requested) == "boolean", "Expected boolean " .. key)
    if configured ~= nil then
        assert(requested == nil or requested == configured, "Mismatched egp_" .. key)
        return configured
    end
    return requested ~= false
end

local function definitions(graph, plat, spec)
    local flags, result = {}, {}
    local function add(flag)
        if not flags[flag] then
            flags[flag] = true
            table.insert(result, flag)
        end
    end
    for _, flag in ipairs(spec.defines) do add(flag) end
    -- graph.definitions assumes both Linux backends. The actual spec owns
    -- the display and decoration switches, including their optional sources.
    local conditional = {
        VK_USE_PLATFORM_XLIB_KHR = "X11_ENABLED",
        VK_USE_PLATFORM_WAYLAND_KHR = "WAYLAND_ENABLED",
        LIBDECOR_ENABLED = "LIBDECOR_ENABLED"
    }
    for _, flag in ipairs(graph.definitions(plat)) do
        local required = conditional[flag]
        if flag ~= "GD_MONO_HOT_RELOAD" and (not required or flags[required]) then add(flag) end
    end
    if plat == "windows" then add("_HAS_EXCEPTIONS=0") end
    assert(flags.VULKAN_ENABLED and flags.RD_ENABLED and flags.FORWARD_RD_ENABLED
        and not flags.MODULE_MONO_ENABLED and not flags.TESTS_ENABLED, "Incompatible native definitions")
    return result
end

-- layout: absolute workspace, original, source, generated and bin paths.
-- selection: disabled native_module_graph.describe result for this host.
-- options: native xmake arch, optional boolean x11/wayland/libdecor/accesskit,
-- and optional accesskit_sdk path. The platform spec owns all SDK checks.
function describe(layout, selection, options)
    local config = import("core.project.config")
    local graph = import("graph", {rootdir = helpers})
    local plat = graph.platform(selection.platform)
    local windows = plat == "windows"
    local arch = windows and "x64" or "x86_64"
    assert(os.host() == plat and options.arch == arch, "Native desktop host and target architecture required")
    assert((not config.get("plat") or config.get("plat") == plat)
        and (not config.get("arch") or config.get("arch") == arch), "Mismatched desktop configuration")
    assert(not config.get("egp_engine_tests") and config.get("egp_precision") ~= "double",
        "Native product excludes engine tests and double precision")
    local profile = import("native_profiles", {rootdir = helpers}).profiles()[selection.name]
    local legacy, service = graph.profile(), selection.service_profile
    assert(profile and profile.graphics == "vulkan" and profile.renderer == "forward_plus"
        and selection.name == "native_" .. legacy.name and profile.tools == legacy.tools
        and profile.debug_features == legacy.debug_features and selection.module_inputs_ready == true
        and selection.enabled == false and selection.product_enabled == false
        and service and service.name == selection.name and service.tools == profile.tools
        and service.debug_features == profile.debug_features and service.mode == profile.mode
        and service.enabled == false and service.product_enabled == false
        and service.mono == false and service.gde == false and service.engine_tests == false,
        "Expected a matching disabled native graphical profile")
    assert((selection.mode == "debug" or selection.mode == "release")
        and selection.mode == (config.get("mode") or "debug")
        and (not profile.mode or profile.mode == selection.mode), "Native profile/mode mismatch")
    for _, key in ipairs({"workspace", "original", "source", "generated", "bin"}) do
        assert(type(layout[key]) == "string" and path.is_absolute(layout[key]), "Expected absolute " .. key)
    end
    assert(path.normalize(layout.source) == path.normalize(layout.generated)
        and path.normalize(layout.source) ~= path.normalize(layout.original), "Expected a separate native mirror")

    local opts = {workspace = layout.workspace, input_root = layout.original, graphics = graph.graphics()}
    if options.core_configuration_id ~= nil or options.source_manifest ~= nil then
        -- native_profiles.describe_platform passes only roots and Vulkan to
        -- platforms/spec.lua. The Wayland action controls generation only.
        assert(options.accesskit == nil or options.accesskit == false, "Profile excludes AccessKit")
        assert(options.accesskit_sdk == nil, "Profile has no AccessKit SDK input")
        opts.accesskit = false
        for _, key in ipairs({"x11", "wayland", "libdecor"}) do
            assert(options[key] == nil or options[key] == (not windows), "Profile display mismatch: " .. key)
            opts[key] = not windows
        end
    else
        opts.accesskit = feature(config, options, "accesskit")
        opts.accesskit_sdk = options.accesskit_sdk
        if not windows then
            opts.x11 = feature(config, options, "x11")
            opts.wayland = feature(config, options, "wayland")
            assert(opts.x11 or opts.wayland, "Graphical Linux requires a display backend")
            assert(options.libdecor == nil or type(options.libdecor) == "boolean", "Expected boolean libdecor")
            assert(opts.wayland or not options.libdecor, "libdecor requires Wayland")
            opts.libdecor = opts.wayland and options.libdecor ~= false
        end
    end
    local platform = import("spec", {rootdir = path.join(layout.workspace, "egp-tools/xmake/platforms")})
    local spec = platform.describe(plat, arch, layout.source, layout.generated, opts)
    local compile = {
        languages = {"c17", "cxx17"}, symbols = "none", optimize = graph.optimization(plat),
        includedirs = table.join(graph.includes(layout.source), spec.includedirs),
        defines = definitions(graph, plat, spec),
        warnings = import("warnings", {rootdir = helpers}).lists(plat)
    }
    local link = {syslinks = spec.links, linkdirs = spec.linkdirs or {}, links = spec.static_links or {}}
    local result = {
        name = selection.name, mode = selection.mode, platform = plat, arch = arch,
        tools = profile.tools, debug_features = profile.debug_features, renderer = profile.renderer,
        source = layout.source, generated = layout.generated, spec = spec, compile = compile, link = link,
        enabled = false, product_enabled = false, startup_verified = false
    }
    if windows then
        local msvc = graph.msvc_flags()
        compile.runtimes = "MT"
        compile.cflags = msvc.cflags
        compile.cxflags = table.join(msvc.cxflags, spec.cxflags or {})
        compile.cxxflags = msvc.cxxflags
        result.entry = "platform/windows/godot_windows.cpp"
        result.shim = "platform/windows/cpu_feature_validation.c"
        result.resource = profile.tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"
        link.ldflags = {"/SUBSYSTEM:WINDOWS", "/ENTRY:ShimMainCRTStartup", "/STACK:8388608"}
        link.msvc_link_flags = {"/DEBUG:FULL", "/PDB:" .. path.join(layout.bin, "godot.pdb"),
            "/INCREMENTAL:NO", "/OPT:REF", profile.debug_features and "/OPT:NOICF" or "/OPT:ICF"}
        -- templates.lua owns this separate program. Never append it to the engine.
        result.console = {entry = "platform/windows/console_wrapper_windows.cpp",
            resource = profile.tools and "platform/windows/godot_res_wrap.rc" or "platform/windows/godot_res_wrap_template.rc"}
    else
        result.entry = "platform/linuxbsd/godot_linuxbsd.cpp"
        compile.languages = {"gnuxx17"}
        compile.cflags = {"-std=gnu17"}
        compile.cxflags = {"-pipe", "-ffp-contract=off", "-fvisibility=hidden", "-msse4.2", "-fPIE"}
        compile.cxxflags = {"-fno-exceptions"}
        link.ldflags = {"-Wl,--gc-sections", "-pie", "-Wl,-z,relro", "-Wl,-z,now"}
    end
    return result
end

-- Keep one source assembler. This explicit composition additionally checks
-- startup and the effective per-file options without touching a target.
function compose(layout, selection, options)
    local result = describe(layout, selection, options)
    local sources = import("native_product_sources", {rootdir = helpers})
    local plan = sources.describe(layout.original, selection, result.spec, layout.generated)
    local units = {}
    for _, unit in ipairs(plan.units) do
        assert(not units[unit.relative], "Duplicate product unit: " .. unit.relative)
        units[unit.relative] = unit
    end
    assert(units[result.entry] and units[result.entry].origin == "platform", "Missing desktop entry")
    if result.platform == "windows" then
        local shim = assert(units[result.shim], "Missing Windows CPU check")
        local flags = shim.options.cxflags
        assert(flags and #flags == 1 and flags[1] == "/arch:SSE2", "Wrong CPU check instruction set")
        local other = result.tools and "platform/windows/godot_res_template.rc" or "platform/windows/godot_res.rc"
        assert(units[result.resource] and not units[other] and not units[result.console.entry]
            and not units[result.console.resource], "Mismatched Windows startup resources")
    end
    result.units = plan.units
    return result
end
