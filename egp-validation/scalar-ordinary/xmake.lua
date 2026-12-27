-- Standalone pure value conformance project, explicitly selected only.
-- No root hook, product dependency, guest worker or external input.
set_project("egp-scalar-ordinary")
set_xmakever("3.0.0")
set_allowedplats("windows", "linux")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local guest = path.join(engine, "core/egp_guest")
local cases = path.join(root, "egp-validation/tests/native_guest")
local output = path.join(root, ".egp-data/build/scalar-ordinary")
local sources = {
    path.join(cases, "scalar_ordinary.cpp"),
    path.join(guest, "scalar_transaction.cpp")
}
local headers = {
    path.join(cases, "scalar_ordinary_cases.h"),
    path.join(guest, "scalar_transaction.h")
}

set_config("builddir", output)
set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

target("egp-scalar-ordinary")
    set_kind("binary")
    set_default(false)
    set_languages("cxx23")
    set_exceptions("cxx")
    set_policy("build.ccache", false)
    add_files(sources[1], sources[2])
    add_headerfiles(headers[1], headers[2])
    add_includedirs(engine, cases)
    if is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Ordinary scalar fixture requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug", "release"), "Ordinary scalar fixture requires debug or release")
        for _, source in ipairs(sources) do
            assert(os.isfile(source), "Missing ordinary scalar source: " .. source)
        end
        for _, header in ipairs(headers) do
            assert(os.isfile(header), "Missing ordinary scalar header: " .. header)
        end
    end)
target_end()
