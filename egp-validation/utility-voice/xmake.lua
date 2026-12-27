-- Explicit standalone numeric codec/lifecycle validation, never a root hook.
set_project("egp-utility-voice")
set_xmakever("3.0.0")
set_allowedplats("windows", "linux")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local root = path.normalize(path.absolute(path.join(os.scriptdir(), "../..")))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local cases = path.join(root, "egp-validation/tests/native_world")
local vendor = path.join(root, "egp-tools/xmake/dependencies")
local opus = path.join(root, "egp-gde/gde-opus/opus")
local output = path.join(root, ".egp-data/build/utility-voice")
local sources = {
    path.join(cases, "utility_voice.cpp"),
    path.join(world, "utility_voice.cpp"),
    path.join(world, "lifecycle.cpp")
}
local headers = {
    path.join(cases, "utility_voice_cases.h"),
    path.join(world, "utility_voice.h"),
    path.join(world, "lifecycle.h")
}
local opus_headers = {"opus.h", "opus_defines.h", "opus_types.h"}

option("egp_generated_root")
    set_default(path.join(output, "vendor-data"))
    set_description("Isolated voice vendor data root; never a live product prefix")
option_end()
option("egp_python")
    set_showmenu(true)
    set_description("Explicit qualified Python for the retained vendor adapter")
option_end()
set_config("builddir", output)
set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

local function guard(target)
    local plat, arch = target:plat(), target:arch()
    assert(os.host() == plat and ((plat == "windows" and arch == "x64")
        or (plat == "linux" and arch == "x86_64")),
        "Voice trial requires native Windows x64 or Linux x86_64")
    assert(is_mode("debug", "release"), "Voice trial requires debug or release")
end

-- Shared immutable-by-convention options for BOTH adapter consumers. Exact
-- effective native tool identities still require a separately admitted receipt.
local shared_options
local function vendor_options(target, adapter)
    guard(target)
    if not shared_options then
        import("core.project.config")
        target:data_set("egp.workspace.root", root)
        local opt = adapter.options(target)
        opt.root = root
        opt.xmake = os.programfile()
        opt.warnings = adapter.warning_flags(opt.plat)
        for _, key in ipairs({"cc", "cxx", "cflags", "cxxflags", "cmake"}) do
            opt[key] = config.get(key)
        end
        if opt.plat == "windows" then opt.runtime = is_mode("debug") and "MultiThreadedDebugDLL" or "MultiThreadedDLL" end
        shared_options = opt
    end
    assert(shared_options.root == root and shared_options.plat == target:plat()
        and shared_options.arch == target:arch()
        and shared_options.mode == (is_mode("debug") and "debug" or "release"),
        "Voice vendor producer/consumer identity mismatch")
    return shared_options
end

target("egp-utility-voice-opus")
    set_kind("phony")
    set_default(false)
    set_policy("build.fence", true)
    on_load(function (target) guard(target) end)
    on_build(function (target)
        local adapter = import("adapter", {rootdir = vendor})
        local prefix = adapter.build("opus", vendor_options(target, adapter))
        -- Fresh installation is checked AFTER producer, not at initial discovery.
        for _, header in ipairs(opus_headers) do
            assert(os.isfile(path.join(prefix, "include/opus", header)),
                "Missing produced Opus header: " .. header)
        end
        -- Library generation/provenance belongs to the unchanged vendor runner;
        -- actual resolved static artifact/link/CRT must be retained by native job.
        assert(os.isdir(path.join(prefix, "lib")), "Missing produced Opus library directory")
        target:data_set("egp.voice.opus.prefix", prefix)
    end)
target_end()

target("egp-utility-voice")
    set_kind("binary")
    set_default(false)
    set_languages("cxx23")
    set_exceptions("cxx")
    set_policy("build.ccache", false)
    add_deps("egp-utility-voice-opus")
    add_files(sources[1], sources[2], sources[3])
    add_headerfiles(headers[1], headers[2], headers[3])
    add_includedirs(engine, cases)
    if is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    elseif is_plat("linux") then
        add_syslinks("pthread") -- existing standalone Opus fixture system closure
    end
    on_load(function (target)
        guard(target)
        for _, source in ipairs(sources) do assert(os.isfile(source), "Missing voice source: " .. source) end
        for _, header in ipairs(headers) do assert(os.isfile(header), "Missing voice header: " .. header) end
        for _, header in ipairs(opus_headers) do
            assert(os.isfile(path.join(opus, "include", header)), "Missing pinned Opus source header: " .. header)
        end
        local adapter = import("adapter", {rootdir = vendor})
        local layout = adapter.attach(target, "opus", vendor_options(target, adapter))
        target:add("includedirs", path.join(layout.prefix, "include/opus"))
    end)
target_end()
