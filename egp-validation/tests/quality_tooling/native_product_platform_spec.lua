-- Run the real data adapters with an allowlisted import and no producer APIs.
local helpers = fixture.root .. "/egp-engine/xmake"
local platforms = fixture.root .. "/egp-tools/xmake/platforms"
local host, config, source_fault, described_spec
local modules = {}

local function join(...)
    local result = {}
    for _, part in ipairs({...}) do
        if part ~= "" then table.insert(result, part) end
    end
    return table.concat(result, "/")
end

local function contains(values, value)
    for _, entry in ipairs(values) do
        if entry == value then return true end
    end
    return false
end

local table_api = setmetatable({join = function(...)
    local result = {}
    for _, values in ipairs({...}) do
        for _, value in ipairs(values) do table.insert(result, value) end
    end
    return result
end}, {__index = table})
local manifest = platforms .. "/wayland-protocols.json"
local function import_module(name, options)
    if name == "core.project.config" then
        return {get = function(key) return config[key] end}
    elseif name == "core.base.json" then
        return {
            loadfile = function(filename)
                assert(filename == helpers .. "/target_profiles.json")
                return fixture.profiles
            end,
            decode = function(value)
                assert(value == manifest)
                return fixture.protocols
            end
        }
    elseif name == "native_product_sources" then
        assert(options.rootdir == helpers)
        return {describe = function(original, selection, spec, generated)
            assert(original == spec.input_root and generated == spec.compile_root)
            described_spec = spec
            local windows = selection.platform == "windows"
            local entry = windows and "platform/windows/godot_windows.cpp" or "platform/linuxbsd/godot_linuxbsd.cpp"
            local units = {{relative = entry, origin = "platform", options = {}}}
            if windows then
                local shim = "platform/windows/cpu_feature_validation.c"
                local resource = selection.service_profile.tools and "platform/windows/godot_res.rc"
                    or "platform/windows/godot_res_template.rc"
                table.insert(units, {relative = shim, origin = "platform",
                    options = {cxflags = {source_fault == "cpu" and "/arch:AVX2" or "/arch:SSE2"}}})
                table.insert(units, {relative = resource, origin = "platform", options = {}})
                if source_fault == "wrapper" then
                    table.insert(units, {relative = "platform/windows/console_wrapper_windows.cpp"})
                end
            end
            if source_fault == "entry" then table.remove(units, 1) end
            if source_fault == "duplicate" then table.insert(units, units[1]) end
            return {units = units}
        end}
    end
    local directory = name == "spec" and platforms or helpers
    assert(options.rootdir == directory and
        (name == "spec" or name == "graph" or name == "native_profiles" or name == "warnings"),
        "unexpected import: " .. name)
    return assert(modules[name], "unloaded import: " .. name)
end

local function load_module(name, directory)
    local env = setmetatable({
        import = import_module, table = table_api,
        os = {scriptdir = function() return directory end, host = function() return host end,
            getenv = function() return nil end},
        io = {readfile = function(filename) assert(filename == manifest); return filename end},
        path = {join = join, normalize = function(value) return value end,
            is_absolute = function(value) return value:match("^/") or value:match("^%a:/") end},
    }, {__index = {assert = assert, error = error, ipairs = ipairs, pairs = pairs,
        tostring = tostring, type = type, string = string}})
    local run
    if setfenv then
        run = assert(loadfile(directory .. "/" .. name .. ".lua"))
        setfenv(run, env)
    else
        run = assert(loadfile(directory .. "/" .. name .. ".lua", "t", env))
    end
    run()
    modules[name] = env
    return env
end

for _, name in ipairs({"graph", "native_profiles", "warnings"}) do load_module(name, helpers) end
load_module("spec", platforms)
local adapter = load_module("native_product_platform", helpers)
local layout = {workspace = fixture.root, original = fixture.root .. "/egp-engine",
    source = "/fixture/mirror", generated = "/fixture/mirror", bin = "/fixture/bin"}

local function setup(plat, target, mode)
    local arch = plat == "windows" and "x64" or "x86_64"
    host, config = plat, {plat = plat, arch = arch, mode = mode, egp_engine_target = target}
    local name = "native_" .. target
    local profile = assert(modules.native_profiles.profiles()[name])
    local service = {name = name, mode = profile.mode, tools = profile.tools,
        debug_features = profile.debug_features, enabled = false, product_enabled = false,
        mono = false, gde = false, engine_tests = false}
    return {name = name, platform = plat, mode = mode, enabled = false, product_enabled = false,
        module_inputs_ready = true, service_profile = service}, {arch = arch, accesskit = false}
end

local profiles = {{"editor", "debug", true, true}, {"editor", "release", true, true},
    {"template_debug", "debug", false, true}, {"template_release", "release", false, false}}
local function common(result, row)
    local flags = result.compile.defines
    assert(result.tools == row[3] and result.debug_features == row[4])
    assert(contains(flags, "TOOLS_ENABLED") == row[3] and contains(flags, "NO_EDITOR_SPLASH") == row[3])
    assert(contains(flags, "DEBUG_ENABLED") == row[4])
    for _, flag in ipairs({"VULKAN_ENABLED", "RD_ENABLED", "FORWARD_RD_ENABLED"}) do
        assert(contains(flags, flag), flag)
    end
    assert(not contains(flags, "GD_MONO_HOT_RELOAD") and not contains(flags, "MODULE_MONO_ENABLED")
        and not contains(flags, "TESTS_ENABLED"))
    assert(result.renderer == "forward_plus" and result.spec.graphics == "vulkan")
    assert(not result.enabled and not result.product_enabled and not result.startup_verified)
end

local function reject(message, fn)
    local ok, result = pcall(fn)
    assert(not ok and tostring(result):find(message, 1, true), tostring(result))
end

if fixture.case == "linux" then
    for _, row in ipairs(profiles) do
        local selection, opts = setup("linux", row[1], row[2])
        local result = adapter.describe(layout, selection, opts)
        common(result, row)
        assert(result.entry == "platform/linuxbsd/godot_linuxbsd.cpp" and not result.shim and not result.resource)
        assert(result.spec.arch == "x86_64" and not result.compile.runtimes)
        assert(result.compile.optimize == (row[4] and "faster" or "fastest"))
        assert(table.concat(result.compile.languages, " ") == "gnuxx17")
        assert(table.concat(result.compile.cflags, " ") == "-std=gnu17")
        assert(table.concat(result.compile.cxflags, " ") == "-pipe -ffp-contract=off -fvisibility=hidden -msse4.2 -fPIE")
        assert(table.concat(result.compile.cxxflags, " ") == "-fno-exceptions")
        assert(table.concat(result.link.ldflags, " ") == "-Wl,--gc-sections -pie -Wl,-z,relro -Wl,-z,now")
        assert(table.concat(result.link.syslinks, " ") == "pthread dl rt m")
        assert(contains(result.compile.defines, "LIBDECOR_ENABLED"))
    end
    local selection, opts = setup("linux", "editor", "debug")
    opts.wayland = false
    local x11 = adapter.describe(layout, selection, opts)
    assert(contains(x11.compile.defines, "VK_USE_PLATFORM_XLIB_KHR"))
    assert(not contains(x11.compile.defines, "VK_USE_PLATFORM_WAYLAND_KHR")
        and not contains(x11.compile.defines, "LIBDECOR_ENABLED"))
    assert(#x11.spec.generated_sources == 0)
    opts.x11, opts.wayland, opts.libdecor = false, true, false
    local wayland = adapter.describe(layout, selection, opts)
    assert(not contains(wayland.compile.defines, "VK_USE_PLATFORM_XLIB_KHR"))
    assert(contains(wayland.compile.defines, "VK_USE_PLATFORM_WAYLAND_KHR"))
    assert(not contains(wayland.compile.defines, "LIBDECOR_ENABLED"))
    assert(#wayland.spec.generated_sources == #fixture.protocols and #fixture.protocols > 0)
elseif fixture.case == "windows" then
    for _, row in ipairs(profiles) do
        local selection, opts = setup("windows", row[1], row[2])
        local result = adapter.describe(layout, selection, opts)
        common(result, row)
        assert(result.arch == "x64" and result.spec.arch == "x86_64")
        assert(result.entry == "platform/windows/godot_windows.cpp")
        assert(result.shim == "platform/windows/cpu_feature_validation.c")
        assert(result.resource == (row[3] and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"))
        assert(result.console.entry == "platform/windows/console_wrapper_windows.cpp")
        assert(result.console.resource == (row[3] and "platform/windows/godot_res_wrap.rc"
            or "platform/windows/godot_res_wrap_template.rc"))
        assert(result.compile.runtimes == "MT" and result.compile.optimize == "fastest")
        assert(table.concat(result.compile.languages, " ") == "c17 cxx17")
        assert(table.concat(result.compile.cxflags, " ") == "/permissive- /fp:strict /utf-8 /bigobj")
        assert(contains(result.compile.cxxflags, "/Zc:__cplusplus"))
        assert(contains(result.compile.defines, "_HAS_EXCEPTIONS=0")
            and contains(result.compile.defines, "VK_USE_PLATFORM_WIN32_KHR"))
        assert(table.concat(result.link.ldflags, " ") == "/SUBSYSTEM:WINDOWS /ENTRY:ShimMainCRTStartup /STACK:8388608")
        assert(contains(result.link.msvc_link_flags, row[4] and "/OPT:NOICF" or "/OPT:ICF"))
        assert(contains(result.link.syslinks, "user32") and not contains(result.link.syslinks, "pthread"))
    end
elseif fixture.case == "compose" then
    for _, plat in ipairs({"linux", "windows"}) do
        for _, row in ipairs(profiles) do
            local selection, opts = setup(plat, row[1], row[2])
            local result = adapter.compose(layout, selection, opts)
            assert(result.spec == described_spec and result.units[1].relative == result.entry)
            if plat == "windows" then
                assert(result.units[2].relative == result.shim and result.units[2].options.cxflags[1] == "/arch:SSE2")
                assert(result.units[3].relative == result.resource)
            end
        end
    end
    local selection, opts = setup("windows", "editor", "debug")
    for _, row in ipairs({{"entry", "Missing desktop entry"}, {"cpu", "Wrong CPU check instruction set"},
            {"wrapper", "Mismatched Windows startup resources"}, {"duplicate", "Duplicate product unit"}}) do
        source_fault = row[1]
        reject(row[2], function() adapter.compose(layout, selection, opts) end)
    end
elseif fixture.case == "rejections" then
    local function check(message, change)
        local selection, opts = setup("linux", "template_debug", "debug")
        change(selection, opts)
        reject(message, function() adapter.describe(layout, selection, opts) end)
    end
    check("Native desktop host and target architecture required", function(_, opts) opts.arch = "arm64" end)
    check("Mismatched desktop configuration", function() config.plat = "windows" end)
    check("Mismatched desktop configuration", function() config.arch = "x64" end)
    check("Native profile/mode mismatch", function(s) s.mode = "release" end)
    check("Expected a matching disabled native graphical profile", function(s) s.name = "native_template_release" end)
    check("Native product excludes engine tests and double precision", function() config.egp_precision = "double" end)
    check("Native product excludes engine tests and double precision", function() config.egp_engine_tests = true end)
    check("Expected boolean x11", function(_, opts) opts.x11 = "false" end)
    check("Mismatched egp_wayland", function(_, opts) config.egp_wayland, opts.wayland = true, false end)
    check("Graphical Linux requires a display backend", function(_, opts) opts.x11, opts.wayland = false, false end)
    check("libdecor requires Wayland", function(_, opts) opts.wayland, opts.libdecor = false, true end)
    check("Expected boolean libdecor", function(_, opts) opts.libdecor = "off" end)
    check("Only Vulkan graphics is supported", function() config.egp_graphics = "opengl" end)
    check("The AccessKit driver is on", function(_, opts) opts.accesskit = nil end)
else
    error("unknown fixture case")
end
