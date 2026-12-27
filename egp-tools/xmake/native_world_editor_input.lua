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
        path.join(world, "standalone.cpp"),
        path.join(world, "behavior_player.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "scheduler.cpp"),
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
        path.join(world, "multi_edit.h"),
        path.join(world, "standalone.h"),
        path.join(world, "behavior_player.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "component_store.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "scheduler.h"),
        path.join(world, "component_state.h"),
        path.join(world, "cooked_scene.h"),
        path.join(world, "scene_cook_cache.h"),
        path.join(world, "editor_cook_selection.h"),
        path.join(world, "scene_export_entry.h"),
        path.join(world, "scene_player_launch.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(root, "egp-validation/tests/native_world/editor_cook_cases.h"),
        path.join(root, "egp-validation/tests/native_world/editor_reversed_cases.h"),
        path.join(root, "egp-validation/tests/native_world/editor_cook_fixture.h"),
        path.join(root, "egp-validation/tests/native_world/cooked_scene_cases.h"),
        path.join(root, "egp-validation/tests/native_world/cook_cache_prefab_setup.h"),
        path.join(root, "egp-validation/tests/native_world/cook_cache_cases.h"),
        path.join(root, "egp-validation/tests/native_world/cook_cache_prefab_cases.h"),
        path.join(root, "egp-validation/tests/native_world/cook_cache_order_cases.h"),
        path.join(root, "egp-validation/tests/native_world/scene_export_entry_cases.h"),
        path.join(root, "egp-validation/tests/native_world/export_launch_cases.h"),
        path.join(root, "egp-validation/tests/native_world/authored_player_cases.h"),
        path.join(root, "egp-validation/tests/native_world/play_restart_cases.h"))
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
