-- Isolated World proof. The standalone graph provides the egp-world archive.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-session-pump")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "session_pump.cpp"),
        path.join(world, "session_host.cpp"),
        path.join(world, "session_host_60.cpp"),
        path.join(world, "standalone.cpp"),
        path.join(world, "documents.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "presentation.cpp"),
        path.join(world, "change_set.cpp"),
        path.join(world, "transform.cpp"),
        path.join(world, "query.cpp"),
        path.join(world, "runtime_timers.cpp"),
        path.join(world, "timers.cpp"),
        path.join(world, "runtime_restore.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(fixtures, "session_pump_main.cpp"))
    add_headerfiles(
        path.join(world, "session_pump.h"),
        path.join(world, "session_host.h"),
        path.join(world, "session_host_60.h"),
        path.join(world, "standalone.h"),
        path.join(world, "behavior_player.h"),
        path.join(world, "cooked_scene.h"),
        path.join(world, "document_history.h"),
        path.join(world, "documents.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "component_store.h"),
        path.join(world, "component_state.h"),
        path.join(world, "presentation.h"),
        path.join(world, "change_set.h"),
        path.join(world, "transform.h"),
        path.join(world, "query.h"),
        path.join(world, "session_batch_timers.h"),
        path.join(world, "runtime_timers.h"),
        path.join(world, "timers.h"),
        path.join(world, "step_timeline.h"),
        path.join(world, "runtime_restore.h"),
        path.join(world, "tick_schedule.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "scene_operations.h"),
        path.join(fixtures, "session_pump_cases.h"),
        path.join(fixtures, "session_pump_failure_cases.h"),
        path.join(fixtures, "session_host_cases.h"),
        path.join(fixtures, "session_host_60_cases.h"),
        path.join(fixtures, "session_batch_cases.h"),
        path.join(fixtures, "session_host_terminal_cases.h"),
        path.join(fixtures, "session_host_batch_cases.h"))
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
