-- Data-only engine graph. Source discovery is from authored files, never SCsub.
local profile_dir=os.scriptdir()
local profile_cache
function profile()
    local config=import("core.project.config")
    local name=config.get("egp_engine_target") or "editor"
    if not profile_cache then
        local json=import("core.base.json")
        profile_cache=json.loadfile(path.join(profile_dir,"target_profiles.json"))
    end
    assert(profile_cache[name],"Unsupported engine target profile: "..name)
    return profile_cache[name]
end

function layout(target)
    local config = import("core.project.config")
    local workspace = config.get("egp_workspace") or os.projectdir()
    if not config.get("egp_workspace") and not os.isdir(path.join(workspace, "egp-tools/xmake/platforms")) then
        workspace = path.directory(workspace)
    end
    workspace = path.absolute(workspace)
    local original = config.get("egp_engine_source") or path.join(workspace, "egp-engine")
    original = path.absolute(original)
    local buildroot = config.get("builddir") or path.join(workspace, ".egp-data/build/xmake")
    local variant=config.get("egp_engine_tests") and "engine-tests" or profile().directory
    if config.get("egp_selected_desktop") then
        assert(profile().name == "editor" and profile().tools and not config.get("egp_engine_tests"),
            "Selected desktop requires the editor profile without internal tests")
        variant = "engine-selected-desktop"
    end
    local base = path.join(path.absolute(buildroot), target:plat(), target:arch(), config.get("mode") or "debug", variant)
    return {workspace = workspace, original = original, source = path.join(base, "source"), generated = path.join(base, "source"), bin = path.join(base, "bin"), base = base}
end

function architecture(target)
    return target:arch() == "x64" and "x86_64" or target:arch()
end

function modules(original)
    local names = {}
    for _, file in ipairs(os.files(path.join(original, "modules/*/register_types.h"))) do
        local name = path.basename(path.directory(file))
        if os.isfile(path.join(original, "modules", name, "config.py")) and not table.contains(profile().excluded_modules,name) then table.insert(names, name) end
    end
    table.sort(names)
    return names
end

function graphics()
    local selected=import("core.project.config").get("egp_graphics") or "auto"
    assert(selected=="auto" or selected=="vulkan", "Only Vulkan graphics is supported; dummy remains available for headless runs")
    return "vulkan"
end

function platform(plat)
    assert(plat == "linux" or plat == "windows", "Unsupported Vulkan desktop platform: " .. tostring(plat))
    return plat
end

local function legacy_modules(original, plat, result, add)
    for _, name in ipairs(modules(original)) do
        if name == "camera" then
            for _, rel in ipairs(plat == "linux" and {"register_types.cpp", "camera_linux.cpp", "camera_feed_linux.cpp", "buffer_decoder.cpp"} or {"register_types.cpp", "camera_win.cpp"}) do
                table.insert(result, "modules/camera/" .. rel)
            end
        else
            add("modules/" .. name .. "/**.cpp")
        end
    end
end

local function authored_source(file, relative, tools)
    local platform_shader = relative:match("shader_baker_export_plugin_platform_(%w+)%.cpp$")
    local openxr_graphics = relative:match("^modules/openxr/extensions/platform/openxr_(%w+)_extension%.cpp$")
    return not file:find("%.gen%.") and not relative:find("/tests/") and not relative:find("/%.scu/")
        and not relative:find("^core/egp_world/")
        and not relative:find("^core/egp_guest/")
        and not relative:find("^modules/text_server_adv/icu_data/")
        and (tools or not relative:find("/editor/"))
        and (not platform_shader or platform_shader == "vulkan")
        and (not openxr_graphics or openxr_graphics == "vulkan")
end

local function collect_firstparty(original, plat, tools, selection)
    platform(plat)
    graphics()
    local result = {}
    local function add(pattern)
        for _, file in ipairs(os.files(path.join(original, pattern))) do
            local relative = path.relative(file, original):gsub("\\", "/")
            if authored_source(file, relative, tools) then
                table.insert(result, relative)
            end
        end
    end
    table.insert(result, "modules/mbedtls/mbedtls_cpp_compat.c")
    for _, component in ipairs(tools and {"core", "main", "scene", "servers", "editor"} or {"core", "main", "scene", "servers"}) do add(component .. "/**.cpp") end
    if selection then
        -- The adapter owns module and platform selection. Never rediscover or
        -- silently filter its list after registration has been generated.
        local selected, seen = {}, {}
        for _, name in ipairs(selection.modules) do selected[name] = true end
        for _, rel in ipairs(selection.sources) do
            local module = rel:match("^modules/([^/]+)/.+%.cpp$")
            assert(selected[module] and authored_source(rel, rel, tools),
                "Unexpected native module source: " .. rel)
            assert(not seen[rel], "Duplicate native module source: " .. rel)
            seen[rel] = true
            table.insert(result, rel)
        end
    else
        legacy_modules(original, plat, result, add)
    end
    -- drivers/accesskit compiles to nothing without ACCESSKIT_ENABLED (egp_accesskit=false).
    local drivers = plat == "linux" and {"unix", "alsa", "alsamidi", "pulseaudio", "vulkan", "sdl", "png", "accesskit"} or {"windows", "wasapi", "winmidi", "vulkan", "sdl", "png", "accesskit"}
    add("drivers/*.cpp")
    for _, driver in ipairs(drivers) do
        add("drivers/" .. driver .. "/**.cpp")
    end
    if plat == "linux" then
        add("drivers/alsa/*-so_wrap.c")
        add("drivers/pulseaudio/*-so_wrap.c")
        for _, name in ipairs({"fontconfig", "speechd", "dbus"}) do table.insert(result, "platform/linuxbsd/" .. name .. "-so_wrap.c") end
        table.insert(result, "platform/linuxbsd/tts_linux.cpp")
    elseif plat == "windows" then
        table.insert(result, "platform/windows/cpu_feature_validation.c")
        table.insert(result, tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc")
    end
    if tools then
    -- Desktop export contracts remain available in the editor on either host.
    for _, file in ipairs(os.files(path.join(original, "platform/*/export/export.cpp"))) do
        add(path.relative(path.directory(file), original) .. "/*.cpp")
    end
    end
    for _, file in ipairs(os.files(path.join(original, "platform/*/api/api.cpp"))) do
        add(path.relative(path.directory(file), original) .. "/*.cpp")
    end
    for _, rel in ipairs({"core/version_hash.gen.cpp", "core/script_encryption_key.gen.cpp", "core/input/default_controller_mappings.gen.cpp", "modules/register_module_types.gen.cpp", "platform/register_platform_apis.gen.cpp", "editor/export/register_exporters.gen.cpp", "editor/translations/editor_translations.gen.cpp", "editor/translations/property_translations.gen.cpp", "editor/translations/doc_translations.gen.cpp", "editor/translations/extractable_translations.gen.cpp"}) do table.insert(result, rel) end
    if not tools then
        local runtime={}
        for _,rel in ipairs(result) do if not rel:find("^editor/") then table.insert(runtime,rel) end end
        result=runtime
    end
    table.sort(result)
    return result
end

function firstparty(original, plat)
    return collect_firstparty(original, plat, profile().tools)
end

-- Inspection only. Pass the platform-specific native_module_graph.describe
-- result already matched by the caller to the generator's selection.
function native_firstparty(original, plat, selection)
    local candidate = selection and selection.service_profile
    assert(candidate and selection.module_inputs_ready and selection.platform == plat
        and selection.enabled == false and selection.product_enabled == false
        and candidate.enabled == false and candidate.product_enabled == false
        and candidate.mono == false and candidate.gde == false and candidate.engine_tests == false
        and candidate.name == selection.name and #selection.sources > 0,
        "Expected a disabled native graphical candidate with reviewed module inputs")
    assert((selection.mode == "debug" or selection.mode == "release")
        and ((selection.name == "native_editor" and candidate.tools == true)
            or (selection.name == "native_template_" .. selection.mode and candidate.tools == false)),
        "Native profile and mode mismatch")
    return collect_firstparty(original, plat, candidate.tools, selection)
end

-- Upstream SConstruct: editor and template_debug build at speed_trace (GCC -O2, MSVC /O2), template_release at
-- speed (GCC -O3, MSVC /O2). xmake's names: "faster" is -O2 for GCC but /Ox for MSVC, "fastest" is -O3 and /O2.
-- ("fast" is -O1 for GCC and no flag at all for MSVC.)
function optimization(plat)
    if plat == "linux" and profile().debug_features then return "faster" end
    return "fastest"
end

function definitions(plat)
    platform(plat)
    local result = {"TOOLS_ENABLED", "DEBUG_ENABLED", "NDEBUG", "NO_EDITOR_SPLASH", "RD_ENABLED", "FORWARD_RD_ENABLED", "THREADS_ENABLED", "MINIZIP_ENABLED", "BROTLI_ENABLED", "OVERRIDE_ENABLED", "OVERRIDE_PATH_ENABLED", "GODOT_MODULE", "GD_MONO_HOT_RELOAD", "CLIPPER2_ENABLED", "ZSTD_STATIC_LINKING_ONLY"}
    if plat == "linux" then
        for _, define in ipairs({"TOUCH_ENABLED", "FONTCONFIG_ENABLED", "ALSA_ENABLED", "ALSAMIDI_ENABLED", "PULSEAUDIO_ENABLED", "_REENTRANT", "DBUS_ENABLED", "SPEECHD_ENABLED", "UDEV_ENABLED", "SDL_ENABLED", "LIBDECOR_ENABLED", "USE_VOLK", "VK_USE_PLATFORM_XLIB_KHR", "VK_USE_PLATFORM_WAYLAND_KHR", "VMA_EXTERNAL_MEMORY_WIN32=0"}) do table.insert(result, define) end
    elseif plat == "windows" then
        -- Upstream platform/windows/detect.py: sdl=yes and prefer_high_performance_gpu=yes are the defaults.
        for _, define in ipairs({"SDL_ENABLED", "ENABLE_PREFER_HIGH_PERFORMANCE_GPU"}) do table.insert(result, define) end
    end
    if not profile().tools then
        local runtime={}
        for _,define in ipairs(result) do
            if define~="TOOLS_ENABLED" and define~="GD_MONO_HOT_RELOAD" and define~="NO_EDITOR_SPLASH"
                and (profile().debug_features or define~="DEBUG_ENABLED") then table.insert(runtime,define) end
        end
        result=runtime
    end
    local config=import("core.project.config")
    if config.get("egp_engine_tests") then
        assert(profile().tools,"Internal tests require the editor profile")
        table.insert(result,"TESTS_ENABLED")
    end
    return result
end

function includes(source)
    local dirs = {"", "thirdparty/brotli/include", "thirdparty/clipper2/include", "thirdparty/freetype/include", "thirdparty/libpng", "thirdparty/zlib", "thirdparty/zstd", "thirdparty/vulkan", "thirdparty/vulkan/include", "thirdparty/volk", "thirdparty/spirv-headers/include"}
    local result = {}
    for _, dir in ipairs(dirs) do table.insert(result, path.join(source, dir)) end
    return result
end

-- Jolt's ABI defines, set by the owner's decision PLAN-C D1 (upstream's SCsub sets none of them:
-- cross-platform determinism, and Jolt's SSE4.1/SSE4.2 paths on both platforms). modules/jolt_physics and the
-- jolt-physics vendor group (egp-tools engine-modules.json, compile and export defines both checked in
-- vendor.lua) must use the same list: Jolt aborts at start-up when its feature bits differ, and the SSE
-- paths must match on both platforms (MSVC never defines __SSE4_2__) for deterministic results.
-- SSE4.2 is already the engine's x86-64 minimum: platform/windows/cpu_feature_validation.c and
-- platform/linuxbsd/godot_linuxbsd.cpp refuse to start without it. The defines select Jolt's intrinsics
-- paths; the compiler flags differ by target. On Linux the engine target and the vendor groups build with
-- -msse4.2 (vendor groups also -mpopcnt, egp-tools engine.lua). On Windows only the vendor groups get
-- /d2archSSE42; the engine target, where modules/jolt_physics compiles, needs no flag, as MSVC accepts
-- SSE4 intrinsics without one. What the determinism define does and does not guarantee is in
-- thirdparty/README.md (jolt_physics).
function jolt_defines()
    local result = {"JPH_CROSS_PLATFORM_DETERMINISTIC", "JPH_USE_SSE4_1", "JPH_USE_SSE4_2"}
    if profile().tools then table.insert(result, "JPH_DEBUG_RENDERER") end
    return result
end

-- Module caller ABI settings are separate from vendor compilation settings.
function file_options(relative, source, plat)
    platform(plat)
    local config = {includedirs = {}, defines = {}}
    local function inc(...)
        for _, dir in ipairs({...}) do table.insert(config.includedirs, path.join(source, "thirdparty", dir)) end
    end
    local function define(...)
        for _, value in ipairs({...}) do table.insert(config.defines, value) end
    end
    if relative == "core/string/regex.cpp" then
        -- Includes <pcre2.h> and links the static library the pcre2 vendor group builds.
        inc("pcre2/src"); define("PCRE2_STATIC")
    elseif relative:find("^core/crypto/") or relative:find("^modules/mbedtls/") then
        inc("mbedtls/godot", "mbedtls/include", "mbedtls/tf-psa-crypto/include", "mbedtls/tf-psa-crypto/drivers/builtin/include")
        define('TF_PSA_CRYPTO_CONFIG_FILE="godot_psa_config.h"', 'MBEDTLS_CONFIG_FILE="godot_mbedtls_config.h"')
    elseif relative:find("^modules/glslang/") then inc("glslang"); define("ENABLE_OPT=0")
    elseif relative:find("^modules/astcenc/") then inc("astcenc")
    elseif relative:find("^modules/basis_universal/") then inc("basis_universal")
    elseif relative:find("^modules/bcdec/") then inc("misc")
    elseif relative:find("^modules/csg/") then inc("manifold/include"); define("MANIFOLD_PAR=-1")
    elseif relative:find("^modules/cvtt/") then inc("cvtt")
    elseif relative:find("^modules/etcpak/") then inc("etcpak"); define("ETCPAK_COMPRESS_ENABLED")
    elseif relative:find("^modules/fbx/") then inc("ufbx")
    elseif relative:find("^modules/jpg/") then inc("libjpeg-turbo/src")
    elseif relative:find("^modules/ktx/") then inc("libktx/include")
    elseif relative:find("^modules/meshoptimizer/") then inc("meshoptimizer")
    elseif relative:find("^modules/mp3/") then define("DR_MP3_ONLY_MP3")
    elseif relative:find("^modules/msdfgen/") then inc("msdfgen", "nanosvg"); define("MSDFGEN_PUBLIC=")
    elseif relative:find("^modules/noise/") then inc("noise")
    elseif relative:find("^modules/openxr/") then
        inc("openxr/include", "openxr/src/common")
        if plat == "linux" then
            define("XR_OS_LINUX", "XR_USE_GRAPHICS_API_VULKAN", "XR_USE_PLATFORM_XLIB")
        elseif plat == "windows" then
            define("XR_OS_WINDOWS", "NOMINMAX", "XR_USE_PLATFORM_WIN32", "XR_USE_GRAPHICS_API_VULKAN")
        end
    elseif relative:find("^modules/raycast/") then inc("embree/include"); define("EMBREE_TARGET_SSE2", "EMBREE_LOWEST_ISA", "TASKING_INTERNAL")
    elseif relative:find("^modules/svg/") then inc("thorvg/inc"); define("TVG_STATIC", "THORVG_FILE_IO_SUPPORT", "THORVG_WEBP_LOADER_SUPPORT", "THORVG_JPG_LOADER_SUPPORT")
    elseif relative:find("^modules/text_server_adv/") then
        inc("harfbuzz/src", "icu4c/common", "icu4c/i18n", "icu4c", "graphite/include", "msdfgen")
        define("U_STATIC_IMPLEMENTATION", "U_HAVE_LIB_SUFFIX=1", "U_LIB_SUFFIX_C_NAME=_godot", "ICU_STATIC_DATA", "MSDFGEN_PUBLIC=", "FT_CONFIG_OPTION_USE_BROTLI")
    elseif relative:find("^modules/jolt_physics/") then inc("jolt_physics"); for _, value in ipairs(jolt_defines()) do define(value) end
    elseif relative:find("^modules/vhacd/") then inc("vhacd/inc")
    elseif relative:find("^modules/webp/") then inc("libwebp/src")
    elseif relative:find("^drivers/sdl/") then inc("sdl/include")
    elseif relative:find("^servers/rendering/renderer_rd/effects/") then inc("amd-fsr2"); define("FFX_GCC")
    end
    -- Upstream builds every source but the processor check itself with /d2archSSE42.
    if plat == "windows" and relative ~= "platform/windows/cpu_feature_validation.c" then
        config.cxflags = table.join(config.cxflags or {}, {"/d2archSSE42"})
    end
    config.always_added = true
    return config
end

-- Original MSVC contract: common conformance; C++-only language reporting.
-- Never force .c units through /TP or send C++ reporting switches to C.
-- /fp:strict as upstream platform/windows/detect.py: no fused or reordered floating point, which Jolt's
-- JPH_CROSS_PLATFORM_DETERMINISTIC and the Jolt 2D server's JoltMath2D need (GCC gets -ffp-contract=off; PLAN-C D1).
function msvc_flags()
    return {cxflags={"/permissive-", "/fp:strict"},cxxflags={"/Zc:__cplusplus"},cflags={}}
end
