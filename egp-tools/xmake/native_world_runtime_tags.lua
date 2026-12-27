-- Loaded only by the standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-runtime-tags")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "type_registry.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "runtime_restore.cpp"),
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "behavior_sequence.cpp"),
        path.join(world, "behavior_sequence_state.cpp"),
        path.join(world, "restored_sequence.cpp"),
        path.join(world, "cell_lifecycle.cpp"),
        path.join(world, "level_transition.cpp"),
        path.join(world, "navigation_request.cpp"),
        path.join(world, "standalone.cpp"),
        path.join(world, "standalone_sequence.cpp"),
        path.join(world, "sequence_capture.cpp"),
        path.join(world, "behavior_player.cpp"),
        path.join(world, "hearing.cpp"),
        path.join(world, "hearing_feed.cpp"),
        path.join(world, "standalone_hearing.cpp"),
        path.join(world, "restored_hearing.cpp"),
        path.join(fixtures, "runtime_tags.cpp"))
    add_headerfiles(
        path.join(world, "type_registry.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "component_store.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "runtime_restore.h"),
        path.join(world, "component_state.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "tick_schedule.h"),
        path.join(world, "documents.h"),
        path.join(world, "document_history.h"),
        path.join(world, "behavior_sequence.h"),
        path.join(world, "behavior_sequence_state.h"),
        path.join(world, "restored_sequence.h"),
        path.join(world, "cell_lifecycle.h"),
        path.join(world, "level_transition.h"),
        path.join(world, "navigation_request.h"),
        path.join(world, "standalone.h"),
        path.join(world, "standalone_sequence.h"),
        path.join(world, "behavior_player.h"),
        path.join(world, "cell_resume.h"),
        path.join(world, "cell_link_values.h"),
        path.join(world, "authoring_reference.h"),
        path.join(world, "cooked_scene.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "scene_operations.h"),
        path.join(world, "sequence_capture.h"),
        path.join(world, "behavior_target.h"),
        path.join(world, "hearing.h"),
        path.join(world, "hearing_feed.h"),
        path.join(world, "restored_hearing.h"),
        path.join(fixtures, "runtime_tag_start_cases.h"),
        path.join(fixtures, "runtime_tag_restore_cases.h"),
        path.join(fixtures, "runtime_tag_capture_cases.h"),
        path.join(fixtures, "runtime_tag_retirement_cases.h"),
        path.join(fixtures, "restored_participant_cases.h"),
        path.join(fixtures, "participant_debt_cases.h"),
        path.join(fixtures, "restored_sequence_cases.h"),
        path.join(fixtures, "navigation_request_cases.h"),
        path.join(fixtures, "sequence_epoch_cases.h"),
        path.join(fixtures, "sequence_sibling_cases.h"),
        path.join(fixtures, "sequence_reservations_cases.h"),
        path.join(fixtures, "sequence_resume_cases.h"),
        path.join(fixtures, "cell_cases.h"),
        path.join(fixtures, "sequence_capture_cases.h"),
        path.join(fixtures, "sequence_capture_refusal_cases.h"),
        path.join(fixtures, "behavior_target_cases.h"),
        path.join(fixtures, "sequence_sharing_cases.h"),
        path.join(fixtures, "standalone_sequence_cases.h"),
        path.join(fixtures, "behavior_sequence_cases.h"),
        path.join(fixtures, "hearing_feed_cases.h"),
        path.join(fixtures, "hearing_feed_owner_cases.h"),
        path.join(fixtures, "restored_hearing_combined_cases.h"),
        path.join(fixtures, "restored_hearing_cases.h"),
        path.join(fixtures, "restored_hearing_order_cases.h"),
        path.join(fixtures, "terrain_sequence_cases.h"),
        path.join(fixtures, "terrain_sibling_cases.h"),
        path.join(fixtures, "terrain_bound_sibling_cases.h"),
        path.join(fixtures, "terrain_restored_cases.h"),
        path.join(fixtures, "terrain_shared_sequence_cases.h"))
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
