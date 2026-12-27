-- Standalone typed scalar fixture. Include only from an explicitly selected
-- isolated test project; never hook this fragment into the default product.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local guest = path.join(engine, "core/egp_guest")
local cases = path.join(root, "egp-validation/tests/native_guest")
local output = path.join(root, ".egp-data/build/native-guest-scalar-choice")
local sources = {
    path.join(cases, "scalar_choice.cpp"),
    path.join(guest, "scalar_transaction.cpp")
}
local headers = {
    path.join(cases, "scalar_choice_cases.h"),
    path.join(guest, "scalar_choice.h"),
    path.join(guest, "scalar_transaction.h")
}

target("egp-guest-scalar-choice")
    set_kind("binary")
    set_default(false)
    set_group("native/scalar-control")
    set_languages("cxx23")
    set_exceptions("cxx")
    set_policy("build.ccache", false)
    add_files(sources[1], sources[2])
    add_headerfiles(headers[1], headers[2], headers[3])
    add_includedirs(engine, cases)
    set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects"))
    set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies"))
    set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))
    if is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Scalar choice fixture requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug", "release"), "Scalar choice fixture requires debug or release")
        for _, source in ipairs(sources) do
            assert(os.isfile(source), "Missing scalar choice source: " .. source)
        end
        for _, header in ipairs(headers) do
            assert(os.isfile(header), "Missing scalar choice header: " .. header)
        end
    end)
target_end()
