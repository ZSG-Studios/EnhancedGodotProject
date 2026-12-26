-- Loaded by the root's standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")

target("egp-world-editor-input")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_files(
        path.join(world, "world.cpp"),
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "field_migration.cpp"),
        path.join(world, "document_migration.cpp"),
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
        path.join(world, "multi_edit.cpp"),
        path.join(root, "egp-validation/tests/native_world/editor_input.cpp"))
    add_headerfiles(
        path.join(world, "world.h"),
        path.join(world, "documents.h"),
        path.join(world, "document_history.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "document_migration.h"),
        path.join(world, "play_session.h"),
        path.join(world, "inspector.h"),
        path.join(world, "hierarchy.h"),
        path.join(world, "manipulation.h"),
        path.join(world, "query.h"),
        path.join(world, "change_set.h"),
        path.join(world, "transform.h"),
        path.join(world, "presentation.h"),
        path.join(world, "viewport_selection.h"),
        path.join(world, "viewport_controller.h"),
        path.join(world, "editor_session.h"),
        path.join(world, "multi_edit.h"))
    if is_plat("linux") then
        add_cxxflags("-pthread")
        add_ldflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World proof requires native Windows x64 or Linux x86_64")
        for _, relative in ipairs({
            "egp-engine/core/egp_world/multi_edit.cpp",
            "egp-engine/core/egp_world/multi_edit.h",
            "egp-validation/tests/native_world/frame_delivery_cases.h",
            "egp-validation/tests/native_world/multi_edit_cases.h",
        }) do
            assert(os.isfile(path.join(root, relative)), "egp-world-editor-input requires " .. relative)
        end
    end)
target_end()
