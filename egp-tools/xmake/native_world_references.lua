-- Loaded only by the standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-references")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "scene_operations.cpp"),
        path.join(world, "inspector.cpp"),
        path.join(world, "prefab_edits.cpp"),
        path.join(world, "prefab_inspector.cpp"),
        path.join(world, "authoring_reference.cpp"),
        path.join(world, "authoring_availability.cpp"),
        path.join(world, "authoring_selection.cpp"),
        path.join(world, "authoring_publication.cpp"),
        path.join(world, "cell_lifecycle.cpp"),
        path.join(world, "level_transition.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "persistent_transfer.cpp"),
        path.join(world, "player_travel.cpp"),
        path.join(world, "player_action.cpp"),
        path.join(world, "cell_link.cpp"),
        path.join(world, "timers.cpp"),
        path.join(world, "timed_level.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(world, "standalone.cpp"),
        path.join(world, "runtime_restore.cpp"),
        path.join(world, "runtime_timers.cpp"),
        path.join(world, "structural_batch.cpp"),
        path.join(world, "character_receiver.cpp"),
        path.join(world, "character_publication.cpp"),
        path.join(fixtures, "references.cpp"))
    add_headerfiles(
        path.join(world, "documents.h"),
        path.join(world, "document_history.h"),
        path.join(world, "scene_operations.h"),
        path.join(world, "inspector.h"),
        path.join(world, "prefab_edits.h"),
        path.join(world, "prefab_inspector.h"),
        path.join(world, "authoring_reference.h"),
        path.join(world, "authoring_availability.h"),
        path.join(world, "authoring_selection.h"),
        path.join(world, "authoring_publication.h"),
        path.join(world, "cell_lifecycle.h"),
        path.join(world, "level_transition.h"),
        path.join(world, "cell_resume.h"),
        path.join(world, "cell_link_values.h"),
        path.join(world, "cell_link.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "timers.h"),
        path.join(world, "timed_level.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "component_store.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "persistent_transfer.h"),
        path.join(world, "player_travel.h"),
        path.join(world, "player_action.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "component_state.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "authoring_image.h"),
        path.join(world, "authoring_record.h"),
        path.join(world, "document_migration.h"),
        path.join(world, "behavior_player.h"),
        path.join(world, "character_publication.h"),
        path.join(world, "character_receiver.h"),
        path.join(world, "cooked_scene.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "runtime_restore.h"),
        path.join(world, "runtime_timers.h"),
        path.join(world, "standalone.h"),
        path.join(world, "step_timeline.h"),
        path.join(world, "structural_batch.h"),
        path.join(world, "tick_schedule.h"),
        path.join(fixtures, "authoring_reference_cases.h"),
        path.join(fixtures, "authoring_selection_cases.h"),
        path.join(fixtures, "authoring_availability_cases.h"),
        path.join(fixtures, "cell_cases.h"),
        path.join(fixtures, "prefab_reselection_cases.h"),
        path.join(fixtures, "authoring_ancestry_cases.h"),
        path.join(fixtures, "authoring_publication_cases.h"),
        path.join(fixtures, "resume_publication_cases.h"),
        path.join(fixtures, "edited_resume_cases.h"),
        path.join(fixtures, "replacement_sibling_cases.h"),
        path.join(fixtures, "persistent_transfer_fixture.h"),
        path.join(fixtures, "persistent_transfer_cases.h"),
        path.join(fixtures, "persistent_link_cases.h"),
        path.join(fixtures, "transfer_abandon_cases.h"),
        path.join(fixtures, "player_travel_cases.h"),
        path.join(fixtures, "transition_owner_cases.h"),
        path.join(fixtures, "player_binding_cases.h"),
        path.join(fixtures, "player_return_cases.h"),
        path.join(fixtures, "player_chain_cases.h"),
        path.join(fixtures, "player_action_cases.h"),
        path.join(fixtures, "player_action_lifetime_cases.h"),
        path.join(fixtures, "player_action_schedule_cases.h"),
        path.join(fixtures, "player_action_replacement_cases.h"),
        path.join(fixtures, "cell_link_authoring_cases.h"),
        path.join(fixtures, "authoring_epoch_cases.h"),
        path.join(fixtures, "prefab_inspector_cases.h"),
        path.join(fixtures, "prefab_definition_cases.h"),
        path.join(fixtures, "scene_role_record_cases.h"),
        path.join(fixtures, "authoring_image_cases.h"),
        path.join(fixtures, "authoring_snapshot_cases.h"),
        path.join(fixtures, "document_migration_cases.h"),
        path.join(fixtures, "cell_link_inputs.h"),
        path.join(fixtures, "cell_link_value_cases.h"),
        path.join(fixtures, "cell_link_barrier_cases.h"),
        path.join(fixtures, "cell_link_recovery_cases.h"),
        path.join(fixtures, "cell_link_cycle_cases.h"),
        path.join(fixtures, "cell_timer_contrast_cases.h"),
        path.join(fixtures, "timed_level_cases.h"),
        path.join(fixtures, "timed_level_rejection_cases.h"),
        path.join(fixtures, "character_authored_source.h"),
        path.join(fixtures, "character_role_edit_cases.h"),
        path.join(fixtures, "character_receiver_cases.h"),
        path.join(fixtures, "character_authored_donor.h"),
        path.join(fixtures, "character_trip_cases.h"),
        path.join(fixtures, "character_trip_rejection_cases.h"),
        path.join(fixtures, "character_trip_history_cases.h"))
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
