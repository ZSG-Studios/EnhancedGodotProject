-- Standalone, non-qualifying source-model test. Explicit caller include only.
-- No engine, guest runtime, package acquisition, generated sources or root hook.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local control = path.join(root, "egp-validation/tests/native_guest/reference_control")
local output = path.join(root, ".egp-data/build/native-guest-control")

target("egp-guest-control")
    set_kind("binary")
    set_default(false)
    set_group("native/reference-control")
    set_languages("cxx17")
    set_policy("build.ccache", false)
    add_files(path.join(control, "scalar_oracle_test.cpp"))
    add_headerfiles(path.join(control, "scalar_oracle.h"))
    add_includedirs(control)
    set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects"))
    set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies"))
    set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))
    if is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Guest control requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug", "release"), "Guest control requires debug or release mode")
        assert(os.isfile(path.join(control, "scalar_oracle_test.cpp"))
            and os.isfile(path.join(control, "scalar_oracle.h")), "Missing control source")
    end)
target_end()
