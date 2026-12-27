-- Loaded by the root's standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")

target("egp-world-continuity")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_files(
        path.join(world, "world.cpp"),
        path.join(world, "scheduler.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "query.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "change_set.cpp"),
        path.join(world, "documents.cpp"),
        path.join(world, "transform.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "presentation.cpp"),
        path.join(world, "cell_lifecycle.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "tick_schedule.cpp"),
        path.join(world, "runtime_restore.cpp"),
        path.join(world, "level_transition.cpp"),
        path.join(world, "inspector.cpp"),
        path.join(world, "hierarchy.cpp"),
        path.join(world, "viewport_selection.cpp"),
        path.join(root, "egp-validation/tests/native_world/continuity.cpp"))
    add_headerfiles(
        path.join(world, "world.h"),
        path.join(world, "scheduler.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "query.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "component_store.h"),
        path.join(world, "change_set.h"),
        path.join(world, "documents.h"),
        path.join(world, "transform.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "document_history.h"),
        path.join(world, "presentation.h"),
        path.join(world, "cell_lifecycle.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "tick_schedule.h"),
        path.join(world, "runtime_restore.h"),
        path.join(world, "level_transition.h"),
        path.join(world, "cell_resume.h"),
        path.join(world, "cell_link_values.h"),
        path.join(world, "authoring_reference.h"),
        path.join(world, "inspector.h"),
        path.join(world, "hierarchy.h"),
        path.join(world, "viewport_selection.h"))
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
    end)
target_end()
