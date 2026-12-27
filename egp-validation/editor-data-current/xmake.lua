-- Isolated typed editor data validation. Select the target explicitly.
set_project("egp-editor-data-current")
set_xmakever("3.0.0")
set_allowedplats("windows", "linux")
set_allowedmodes("debug")

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local glaze = path.join(root, "egp-gde/gde-glaze/glaze/include")
local output = path.join(root, ".egp-data/build/editor-data-current")

set_config("builddir", output)
set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

target("egp-editor-data-current")
    set_kind("binary")
    set_default(false)
    set_policy("build.ccache", false)
    set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
    set_exceptions("cxx")
    add_defines("NDEBUG")
    add_includedirs(engine, glaze)
    add_files(
        path.join(world, "editor_data_owner.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "authoring_json_writer.cpp"),
        path.join(world, "world.cpp"),
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "play_session.cpp"),
        path.join(world, "inspector.cpp"),
        path.join(world, "hierarchy.cpp"),
        path.join(world, "manipulation.cpp"),
        path.join(world, "query.cpp"),
        path.join(world, "change_set.cpp"),
        path.join(world, "transform.cpp"),
        path.join(world, "presentation.cpp"),
        path.join(world, "viewport_selection.cpp"),
        path.join(world, "viewport_controller.cpp"),
        path.join(world, "editor_session.cpp"),
        path.join(root, "egp-validation/tests/native_world/editor_data_consumer.cpp"))
    if is_plat("windows") then
        set_toolchains("msvc")
        set_runtimes("MT")
        add_cxxflags("/permissive-", "/fp:strict", "/Zc:__cplusplus", "/Zc:preprocessor",
                     "/Zc:lambda", "/utf-8", {force = true})
    else
        set_toolchains("gcc")
        add_cxxflags("-fPIE", "-fvisibility=hidden", "-msse4.2", "-ffp-contract=off", {force = true})
        add_ldflags("-pie", {force = true})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Typed editor data validation requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug"), "Typed editor data validation requires debug mode")
    end)
target_end()
