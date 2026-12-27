-- Standalone editor data acquisition-refusal trial. Select the observer explicitly.
set_project("egp-editor-data-refusal")
set_xmakever("3.0.0")
set_allowedplats("windows", "linux")
set_allowedmodes("debug")

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local glaze = path.join(root, "egp-gde/gde-glaze/glaze/include")
local output = path.join(root, ".egp-data/build/editor-data-refusal")

set_config("builddir", output)
set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

rule("egp.editor-data-refusal-native")
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Editor data refusal trial requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug"), "Editor data refusal trial requires debug mode")
    end)
rule_end()

local function common_abi()
    set_default(false)
    set_policy("build.ccache", false)
    add_rules("egp.editor-data-refusal-native")
    add_defines("NDEBUG")
    if is_plat("windows") then
        set_toolchains("msvc")
        set_runtimes("MT")
        add_defines("_HAS_EXCEPTIONS=0")
        add_cxxflags("/EHs-c-", "/permissive-", "/fp:strict", "/Zc:__cplusplus", {force = true})
    else
        set_toolchains("gcc")
        add_cxxflags("-fno-exceptions", "-fPIE", "-fvisibility=hidden", "-msse4.2",
                     "-ffp-contract=off", {force = true})
    end
end

target("egp-editor-data-refusal-object")
    set_kind("object")
    common_abi()
    set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
    add_includedirs(engine, glaze)
    add_files(path.join(world, "editor_data_owner.cpp"),
              {defines = {"EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"}})
    add_files(path.join(world, "lifecycle.cpp"), path.join(world, "authoring_json_writer.cpp"))
    if is_plat("windows") then
        add_cxxflags("/Zc:preprocessor", "/Zc:lambda", "/utf-8", {force = true})
    end
target_end()

target("egp-editor-data-refusal-observer")
    set_kind("binary")
    common_abi()
    set_languages(is_plat("windows") and "cxx17" or "gnuxx17")
    add_includedirs(world)
    add_files(path.join(os.scriptdir(), "observer.cpp"))
    add_deps("egp-editor-data-refusal-object")
    if is_plat("linux") then
        add_ldflags("-pie", {force = true})
    end
target_end()
