"""Source contract for the isolated native World xmake entrypoint."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_native_jolt_selector import BRANCH, START, routes, strip_optional_scalar_choice_prefix


ROOT = Path(__file__).resolve().parents[3]
GRAPHS = Path("egp-tools/xmake")
ENGINE = Path("egp-engine")
WORLD = ENGINE / "core/egp_world"
TERRAIN_IDENTITY = WORLD / "terrain_identity.h"
ARCHIVE_HEADERS = {WORLD / "world.h", WORLD / "scheduler.h", TERRAIN_IDENTITY}
FIXTURES = Path("egp-validation/tests/native_world")
HEADLESS_CHECKS = (
    "check_world_trace",
    "check_world_boundaries",
    "check_negative_cases",
    "check_scheduler",
    "check_restore_boundary_across_workers",
    "check_failed_producer",
    "check_failed_producer",
)
BASE = "world scheduler"
EXTENDED = BASE + " type_registry query lifecycle"
SYSTEMS = EXTENDED + " component_store change_set documents transform fixed_step system_graph"
RUNTIME_START = SYSTEMS + " world_runtime"
RUNTIME_END = " component_snapshot document_history presentation"
RUNTIME = RUNTIME_START + RUNTIME_END
CHANGE_STREAM = "fixed_step query change_set change_stream state_delta checkpoint component_snapshot component_store type_registry"

SESSION_TIMER_UNITS = ("runtime_restore", "timers", "runtime_timers")
SESSION_RECEIVER_UNITS = ("structural_batch", "character_receiver")
SESSION_TIMER_HEADERS = (
    *[WORLD / f"{unit}.h" for unit in SESSION_TIMER_UNITS], WORLD / "step_timeline.h",
    WORLD / "structural_batch.h", WORLD / "cell_lifecycle.h", WORLD / "cell_link_values.h",
    WORLD / "cell_resume.h", WORLD / "level_transition.h", WORLD / "authoring_reference.h",
    WORLD / "authoring_availability.h", WORLD / "authoring_publication.h",
    WORLD / "persistent_transfer.h", WORLD / "player_travel.h", WORLD / "character_receiver.h",
)
SESSION_TIMER_FIXTURES = (
    FIXTURES / "session_timers_cases.h", FIXTURES / "session_timer_cases.h",
    FIXTURES / "session_timer_rejection_cases.h", FIXTURES / "session_timer_lifetime_cases.h",
    FIXTURES / "session_timer_limit_cases.h", FIXTURES / "session_timer_rate_cases.h",
    FIXTURES / "session_timer_live_rate_cases.h", FIXTURES / "session_timer_tick_input_cases.h",
    FIXTURES / "session_timer_rate_limits_cases.h", FIXTURES / "session_timer_terminal_cases.h",
    FIXTURES / "session_timer_history_limit_cases.h", FIXTURES / "session_timer_switch_cases.h",
    FIXTURES / "session_timer_switch_rejection_cases.h", FIXTURES / "session_timer_switch_rate_cases.h",
    FIXTURES / "session_timer_switch_terminal_cases.h", FIXTURES / "character_receiver_cases.h",
    FIXTURES / "character_receiver_rejection_cases.h", FIXTURES / "character_receiver_cycle_cases.h",
)

LINK_GRAPH_HEADERS = {
    "continuity": ("cell_link_values.h", "authoring_reference.h"),
    "component_switches": ("cell_link_values.h", "authoring_reference.h", "document_history.h"),
    "runtime_tags": ("cell_link_values.h", "authoring_reference.h"),
    "transition": ("document_history.h", "authoring_reference.h", "cell_link_values.h"),
    "references": ("cell_link_values.h", "cell_link.h"),
}
CHARACTER_MANIFEST_TAILS = {
    "mutations": (WORLD / "scene_operations.h", FIXTURES / "character_timer_cases.h"),
    "component_switches": (
        WORLD / "component_state.h", FIXTURES / "character_replacement_cases.h",
        FIXTURES / "character_replacement_rejection_cases.h", FIXTURES / "character_replacement_slots_cases.h",
    ),
}
REFERENCE_TRIP_CHILDREN = ("character_trip", "character_trip_rejection", "character_trip_history")
REFERENCE_ARRIVAL_CHILDREN = (
    "character_arrival", "character_arrival_horizon",
    "character_arrival_marker", "character_arrival_marker_refusal",
)
REFERENCE_POST_ROLE_INCLUDES = (*REFERENCE_TRIP_CHILDREN, *REFERENCE_ARRIVAL_CHILDREN)
REFERENCE_ARRIVAL_FIXTURES = (
    FIXTURES / "character_arrival_cases.h", FIXTURES / "character_arrival_horizon_setup.h",
    FIXTURES / "character_arrival_horizon_cases.h",
    FIXTURES / "character_arrival_marker_cases.h",
    FIXTURES / "character_arrival_marker_refusal_cases.h",
)
REFERENCE_ENGINE_HEADERS = (
    "documents document_history scene_operations inspector prefab_edits prefab_inspector authoring_reference "
    "authoring_availability authoring_selection authoring_publication cell_lifecycle level_transition "
    "cell_resume cell_link_values cell_link fixed_step timers timed_level type_registry component_store "
    "component_snapshot sparse_tags tag_snapshot checkpoint persistent_transfer player_travel player_action "
    "field_migration component_state world_runtime runtime_tag_policy lifecycle system_graph "
    "authoring_image authoring_record document_migration behavior_player character_publication character_receiver "
    "cooked_scene physics_participant runtime_restore runtime_timers standalone step_timeline structural_batch tick_schedule "
    "character_arrival"
)
LINKED_DRIVER_GROUPS = {
    "mutations": ("run_timer_group", ("timer", "character_timer")),
    "component_switches": (
        "run_switch_store_group",
        ("switch_store", "character_replacement", "character_replacement_rejection", "character_replacement_slots"),
    ),
    "transition": ("run_dormant_recovery", ("cell_tag_dormant", "cell_resume_continuity")),
    "references": (
        "run_link_authoring",
        ("cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
         "cell_timer_contrast", "timed_level", "timed_level_rejection", *REFERENCE_POST_ROLE_INCLUDES),
    ),
}

# The required targets have already been wired into the standalone root.
# Each row names the graph suffix, driver, engine implementation stems and ordered suites.
TERRAIN_TAG_TAIL = (
    "terrain_sequence", "terrain_sibling", "terrain_bound_sibling", "terrain_restored",
    "terrain_shared_sequence",
)
TERRAIN_TAG_FIXTURES = tuple(f"{name}_cases.h" for name in TERRAIN_TAG_TAIL)

ACTIVE = (
    ("", "main", "", ""),
    ("extended", "extended", EXTENDED, "registry query lifecycle oracle utility_selection"),
    ("systems", "systems", SYSTEMS, "component delta document fixed_step system transform commit storage ordering"),
    ("runtime", "runtime", RUNTIME_START + " checkpoint" + RUNTIME_END,
     "runtime history component_snapshot presentation live_participant terrain_identity terrain_checkpoint terrain_runtime"),
    ("session", "session", RUNTIME + " checkpoint standalone tick_schedule play_session inspector behavior_player "
     "behavior_sequence behavior_sequence_state standalone_sequence " + " ".join((*SESSION_TIMER_UNITS, *SESSION_RECEIVER_UNITS)),
     "standalone tick checkpoint frame play standalone_physics cooked_scene cooked_start "
     "cooked_generic prefab_play_cook signal_start behavior_player standalone_player signal_progress "
     "behavior_sequence sequence_resume standalone_sequence session_timers"),
    ("dedicated", "dedicated_main",
     "standalone documents world_runtime world scheduler fixed_step lifecycle system_graph type_registry component_store",
     ""),
    ("authoring", "authoring", "world documents document_history play_session inspector cell_lifecycle",
     "inspector cell play history document"),
    ("continuity", "continuity",
     RUNTIME + " cell_lifecycle checkpoint tick_schedule runtime_restore level_transition inspector hierarchy viewport_selection",
     "survival level restore_clock hierarchy viewport"),
    ("transition", "transition",
     BASE + " fixed_step system_graph tick_schedule world_runtime lifecycle type_registry component_store documents "
     "cell_lifecycle level_transition checkpoint component_snapshot runtime_restore cell_move authoring_reference",
     "level_handoff clock_handoff shutdown reservation restored_transfer cell_recovery cell_move cell_resume "
     "cell_move_owner cell_save_proposal proposal_lifetime cell_move_successor successor_proposal "
     "cell_pose cell_pose_refusal cell_component cell_component_refusal cell_component_policy cell_component_survivor "
     "cell_tag_resume cell_tag_dormant terrain_transition terrain_resume cell_move_value "
     "save_reconstruct save_reconstruct_negative save_duration"),
)
LATER = (
    ("session_pump", "session_pump_main",
     "session_pump session_host session_host_60 standalone documents world_runtime tag_snapshot sparse_tags "
     "fixed_step lifecycle "
     "system_graph type_registry component_store presentation change_set transform query "
     "runtime_timers timers runtime_restore checkpoint component_snapshot document_history",
     "session_pump session_pump_failure session_host session_host_60 "
     "session_batch session_host_terminal session_host_batch"),
    ("editor_input", "editor_input",
     "world documents document_history field_migration document_migration play_session inspector hierarchy "
     "manipulation query change_set transform "
     "presentation viewport_selection viewport_controller editor_session multi_edit "
     "standalone behavior_player world_runtime lifecycle type_registry component_store tag_snapshot sparse_tags "
     "system_graph fixed_step scheduler",
     "editor_session manipulation viewport_controller frame_delivery multi_edit scene_role_play editor_cook export_entry "
     "export_launch authored_player play_restart"),
    ("mutations", "mutations",
     CHANGE_STREAM + " world documents document_history inspector structural_batch timers scene_operations",
     "structural timer change_stream scene_operation scene_role_deletion"),
    ("observers", "observers",
     CHANGE_STREAM + " read_frame system_graph world_runtime lifecycle",
     "read_frame component_validation change_stream"),
    ("session_observer", "session_observer_main",
     "dedicated_runtime standalone documents world_runtime tag_snapshot sparse_tags fixed_step lifecycle "
     "system_graph type_registry component_store presentation change_set transform query runtime_timers timers "
     "runtime_restore checkpoint component_snapshot",
     "session_multitick session_observer_edge"),
    ("component_features", "component_features",
     "sparse_tags type_registry step_timeline timers fixed_step component_store component_buffer field_migration",
     "sparse_tag timeline component_buffer field_migration"),
    ("component_switches", "component_switches",
     CHANGE_STREAM + " structural_batch lifecycle system_graph world_runtime documents cell_lifecycle level_transition read_frame",
     "switch_publication switch_store switch_frame switch_stream"),
    ("authoring_storage", "authoring_storage",
     "type_registry sparse_tags documents document_history field_migration document_migration",
     "storage_workload document_migration"),
    ("dedicated_lifecycle", "dedicated_lifecycle",
     "dedicated_runtime dedicated_bootstrap standalone documents world_runtime fixed_step lifecycle system_graph "
     "type_registry component_store hearing",
     "dedicated_runtime dedicated_bootstrap dedicated_physics hearing hearing_refusal"),
    ("roundtrip", "roundtrip",
     "documents document_history field_migration document_migration scene_operations inspector physics_pose "
     "component_store type_registry checkpoint component_snapshot fixed_step read_frame system_graph",
     "authoring_snapshot history_reopen physics_pose registry_identity authoring_image authoring_image_conflict"),
    ("tags", "tags", "type_registry component_store component_snapshot checkpoint state_delta change_stream change_set query",
     "tag_snapshot tag_lifetime tag_checkpoint tag_delta"),
    ("prefab", "prefab", "documents document_history inspector prefab_edits",
     "prefab_edit prefab_definition"),
    ("parity", "parity", "lifecycle", "scheduler_parity"),
    ("runtime_tags", "runtime_tags",
     "type_registry lifecycle component_store component_snapshot fixed_step system_graph world_runtime checkpoint runtime_restore "
     "documents document_history behavior_sequence behavior_sequence_state restored_sequence cell_lifecycle level_transition "
     "navigation_request standalone standalone_sequence sequence_capture behavior_player "
     "hearing hearing_feed standalone_hearing restored_hearing",
     "runtime_tag_start runtime_tag_restore runtime_tag_capture runtime_tag_retirement restored_participant "
     "restored_sequence navigation_request sequence_epoch sequence_sibling sequence_reservations "
     "sequence_capture sequence_capture_refusal behavior_target sequence_sharing "
     "hearing_feed hearing_feed_owner restored_hearing_combined " + " ".join(TERRAIN_TAG_TAIL)),
    ("authoring_edits", "authoring_edits", "documents document_history inspector prefab_edits prefab_inspector",
     "history_branch prefab_inspector"),
    ("references", "references",
     "documents document_history scene_operations inspector prefab_edits prefab_inspector authoring_reference "
     "authoring_availability authoring_selection authoring_publication cell_lifecycle level_transition fixed_step type_registry "
     "component_store component_snapshot checkpoint persistent_transfer player_travel player_action cell_link timers timed_level "
     "lifecycle system_graph world_runtime standalone runtime_restore runtime_timers structural_batch character_receiver "
     "character_publication character_arrival",
     "authoring_reference authoring_selection authoring_availability prefab_reselection "
     "authoring_ancestry authoring_publication resume_publication edited_resume replacement_sibling persistent_transfer "
     "player_travel transition_owner player_binding player_return player_chain player_action "
     "cell_link_authoring character_role_edit"),
    ("discard", "authoring_discard", "documents document_history field_migration document_migration inspector",
     "authoring_discard authoring_discard_rejection authoring_discard_panel authoring_budget "
     "scene_role_history scene_role_migration"),
    ("record", "authoring_record",
     "documents document_history field_migration document_migration scene_operations inspector authoring_json_writer lifecycle",
     "authoring_record authoring_json_writer scene_export scene_role_record scene_role_versions scene_role_writer"),
    ("scene_roles", "scene_roles", "documents", "scene_role scene_role_membership"),
)
LATER_ARCHIVE_TARGETS = {
    "session_observer",
    "session_pump",
    "observers", "component_features", "component_switches", "authoring_storage", "dedicated_lifecycle", "roundtrip",
    "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard", "record", "scene_roles",
}
TAG_CHECKPOINT_TARGETS = {
    "session", "continuity", "transition", "mutations", "observers", "component_switches", "roundtrip", "tags",
    "runtime", "dedicated", "dedicated_lifecycle", "runtime_tags", "references",
}
TAG_CHECKPOINT_UNITS = ("tag_snapshot", "sparse_tags")
PARTICIPANT_TARGETS = {
    "component_switches", "continuity", "dedicated", "dedicated_lifecycle",
    "observers", "runtime", "runtime_tags", "session", "transition",
}
SESSION_PUMP_HEADERS = [
    WORLD / f"{stem}.h" for stem in (
        "session_pump", "session_host", "session_host_60", "standalone", "behavior_player", "cooked_scene",
        "document_history",
        "documents", "field_migration", "world_runtime", "physics_participant", "runtime_tag_policy",
        "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle", "system_graph", "type_registry",
        "component_store", "component_state", "presentation", "change_set", "transform", "query",
        "session_batch_timers", "runtime_timers", "timers", "step_timeline", "runtime_restore",
        "tick_schedule", "checkpoint", "component_snapshot", "scene_operations",
    )
] + [FIXTURES / f"{stem}_cases.h" for stem in ("session_pump", "session_pump_failure", "session_host", "session_host_60", "session_batch", "session_host_terminal", "session_host_batch")]

EDITOR_COOK_DIRECT_HEADERS = ("cook_cache_cases.h", "cook_cache_prefab_cases.h", "cook_cache_order_cases.h")
EDITOR_COOK_CACHE_HEADERS = ("cook_cache_prefab_setup.h", *EDITOR_COOK_DIRECT_HEADERS)
EXTRA_HEADERS = {
    "extended": (WORLD / "utility_selection.h", FIXTURES / "utility_selection_cases.h"),
    "session": (
        FIXTURES / "standalone_physics_cases.h",
        WORLD / "cooked_scene.h", WORLD / "authoring_image.h", WORLD / "authoring_record.h",
        WORLD / "document_migration.h", *SESSION_TIMER_HEADERS, FIXTURES / "authoring_image_cases.h",
        FIXTURES / "authoring_snapshot_cases.h", FIXTURES / "cooked_scene_cases.h",
        FIXTURES / "cooked_start_cases.h", FIXTURES / "document_migration_cases.h",
        FIXTURES / "scene_role_record_cases.h", FIXTURES / "cooked_generic_cases.h",
        FIXTURES / "prefab_play_cook_cases.h", FIXTURES / "signal_scene_fixture.h",
        FIXTURES / "signal_start_cases.h", FIXTURES / "behavior_player_cases.h",
        FIXTURES / "behavior_recovery_cases.h", FIXTURES / "standalone_player_cases.h",
        FIXTURES / "standalone_player_failure_cases.h", FIXTURES / "signal_progress_cases.h",
        FIXTURES / "behavior_sequence_cases.h", FIXTURES / "sequence_resume_cases.h",
        FIXTURES / "standalone_sequence_cases.h", *SESSION_TIMER_FIXTURES,
    ),
    "runtime": (
        FIXTURES / "live_participant_cases.h", FIXTURES / "terrain_identity_cases.h",
        FIXTURES / "terrain_checkpoint_cases.h", FIXTURES / "terrain_runtime_cases.h",
    ),
    "editor_input": (
        WORLD / "component_state.h", WORLD / "cooked_scene.h", WORLD / "scene_cook_cache.h",
        WORLD / "editor_cook_selection.h",
        WORLD / "scene_export_entry.h", WORLD / "scene_player_launch.h",
        WORLD / "physics_participant.h", WORLD / "runtime_tag_policy.h",
        FIXTURES / "editor_cook_cases.h", FIXTURES / "editor_reversed_cases.h",
        FIXTURES / "editor_cook_fixture.h", FIXTURES / "cooked_scene_cases.h",
        *(FIXTURES / name for name in EDITOR_COOK_CACHE_HEADERS),
        FIXTURES / "scene_export_entry_cases.h", FIXTURES / "export_launch_cases.h",
        FIXTURES / "authored_player_cases.h", FIXTURES / "play_restart_cases.h",
    ),
    "continuity": (WORLD / "cell_resume.h",),
    "transition": (WORLD / "cell_resume.h", FIXTURES / "restored_transfer_cases.h",
                   FIXTURES / "cell_cases.h", FIXTURES / "cell_recovery_cases.h",
                   FIXTURES / "cell_move_cases.h", FIXTURES / "cell_resume_cases.h",
                   WORLD / "cell_move_owner.h", WORLD / "cell_save_proposal.h", WORLD / "cell_move_value.h",
                   FIXTURES / "cell_move_owner_cases.h", FIXTURES / "cell_save_proposal_cases.h",
                   FIXTURES / "proposal_lifetime_cases.h", FIXTURES / "cell_move_successor_cases.h",
                   FIXTURES / "successor_proposal_cases.h", FIXTURES / "cell_pose_cases.h",
                   FIXTURES / "cell_pose_refusal_cases.h", FIXTURES / "cell_component_cases.h",
                   FIXTURES / "cell_component_refusal_cases.h", FIXTURES / "cell_component_policy_cases.h",
                   FIXTURES / "cell_component_survivor_cases.h", FIXTURES / "cell_tag_resume_cases.h",
                   FIXTURES / "cell_tag_dormant_cases.h", FIXTURES / "cell_tag_empty_cases.h",
                   FIXTURES / "cell_resume_continuity_cases.h", FIXTURES / "cell_link_inputs.h",
                   FIXTURES / "terrain_transition_cases.h", FIXTURES / "terrain_resume_cases.h",
                   FIXTURES / "cell_move_value_cases.h", FIXTURES / "save_reconstruct_cases.h",
                   FIXTURES / "save_reconstruct_negative_cases.h", FIXTURES / "save_duration_cases.h"),
    "dedicated": (WORLD / "cooked_scene.h", WORLD / "document_history.h"),
    "component_features": (WORLD / "documents.h",),
    "mutations": CHARACTER_MANIFEST_TAILS["mutations"][1:],
    "component_switches": (WORLD / "component_state.h", WORLD / "cell_resume.h",
                           *CHARACTER_MANIFEST_TAILS["component_switches"][1:]),
    "authoring_storage": (WORLD / "scene_operations.h", FIXTURES / "storage_workloads.h",
                          FIXTURES / "storage_workload_cases.h", FIXTURES / "document_migration_cases.h"),
    "dedicated_lifecycle": (WORLD / "field_migration.h", WORLD / "component_state.h",
                            WORLD / "cooked_scene.h", WORLD / "document_history.h",
                            FIXTURES / "dedicated_runtime_cases.h", FIXTURES / "dedicated_bootstrap_cases.h",
                            FIXTURES / "dedicated_tag_success_cases.h", FIXTURES / "dedicated_physics_cases.h",
                            FIXTURES / "hearing_cases.h", FIXTURES / "hearing_refusal_cases.h"),
    "roundtrip": (
        WORLD / "transform.h", WORLD / "component_state.h", WORLD / "world_runtime.h", WORLD / "lifecycle.h",
        FIXTURES / "authoring_snapshot_cases.h", FIXTURES / "history_reopen_cases.h",
        WORLD / "authoring_image.h",
        FIXTURES / "physics_pose_cases.h", FIXTURES / "registry_identity_cases.h",
        FIXTURES / "authoring_image_cases.h", FIXTURES / "authoring_image_conflict_cases.h",
        FIXTURES / "document_migration_cases.h",
    ),
    "tags": (
        WORLD / "component_state.h", WORLD / "world_runtime.h", WORLD / "fixed_step.h",
        WORLD / "lifecycle.h", WORLD / "system_graph.h",
        FIXTURES / "tag_snapshot_cases.h", FIXTURES / "tag_lifetime_cases.h",
        FIXTURES / "tag_checkpoint_cases.h", FIXTURES / "tag_delta_cases.h",
    ),
    "prefab": (WORLD / "field_migration.h", WORLD / "scene_operations.h",
               FIXTURES / "prefab_edit_cases.h", FIXTURES / "prefab_definition_cases.h"),
    "parity": (FIXTURES / "scheduler_parity_cases.h", FIXTURES / "oracle_cases.h"),
    "runtime_tags": (
        WORLD / "component_state.h", WORLD / "tick_schedule.h",
        FIXTURES / "runtime_tag_start_cases.h", FIXTURES / "runtime_tag_restore_cases.h",
        FIXTURES / "runtime_tag_capture_cases.h", FIXTURES / "runtime_tag_retirement_cases.h",
        FIXTURES / "restored_participant_cases.h", FIXTURES / "participant_debt_cases.h",
        WORLD / "cell_resume.h", WORLD / "cooked_scene.h", WORLD / "field_migration.h", WORLD / "scene_operations.h",
        WORLD / "behavior_target.h",
        FIXTURES / "restored_sequence_cases.h", FIXTURES / "navigation_request_cases.h",
        FIXTURES / "sequence_epoch_cases.h", FIXTURES / "sequence_sibling_cases.h",
        FIXTURES / "sequence_reservations_cases.h", FIXTURES / "sequence_resume_cases.h",
        FIXTURES / "cell_cases.h", FIXTURES / "sequence_capture_cases.h",
        FIXTURES / "sequence_capture_refusal_cases.h", FIXTURES / "behavior_target_cases.h",
        FIXTURES / "sequence_sharing_cases.h",
        FIXTURES / "standalone_sequence_cases.h", FIXTURES / "behavior_sequence_cases.h",
        FIXTURES / "hearing_feed_cases.h", FIXTURES / "hearing_feed_owner_cases.h",
        FIXTURES / "restored_hearing_combined_cases.h", FIXTURES / "restored_hearing_cases.h",
        FIXTURES / "restored_hearing_order_cases.h", *(FIXTURES / name for name in TERRAIN_TAG_FIXTURES),
    ),
    "authoring_edits": (
        WORLD / "field_migration.h", WORLD / "scene_operations.h",
        FIXTURES / "history_branch_cases.h", FIXTURES / "prefab_inspector_cases.h",
        FIXTURES / "prefab_definition_cases.h",
    ),
    "references": (
        WORLD / "field_migration.h", WORLD / "component_state.h", WORLD / "world_runtime.h",
        WORLD / "lifecycle.h", WORLD / "system_graph.h", WORLD / "cell_resume.h",
        WORLD / "authoring_image.h", WORLD / "authoring_record.h", WORLD / "document_migration.h",
        FIXTURES / "authoring_reference_cases.h", FIXTURES / "authoring_selection_cases.h",
        FIXTURES / "authoring_availability_cases.h", FIXTURES / "cell_cases.h",
        FIXTURES / "prefab_reselection_cases.h", FIXTURES / "authoring_ancestry_cases.h",
        FIXTURES / "authoring_publication_cases.h", FIXTURES / "resume_publication_cases.h",
        FIXTURES / "edited_resume_cases.h", FIXTURES / "replacement_sibling_cases.h",
        FIXTURES / "persistent_transfer_fixture.h", FIXTURES / "persistent_transfer_cases.h",
        FIXTURES / "persistent_link_cases.h", FIXTURES / "transfer_abandon_cases.h",
        FIXTURES / "player_travel_cases.h", FIXTURES / "transition_owner_cases.h",
        FIXTURES / "player_binding_cases.h", FIXTURES / "player_return_cases.h",
        FIXTURES / "player_chain_cases.h", FIXTURES / "player_action_cases.h",
        FIXTURES / "player_action_lifetime_cases.h", FIXTURES / "player_action_schedule_cases.h",
        FIXTURES / "player_action_replacement_cases.h", FIXTURES / "cell_link_authoring_cases.h",
        FIXTURES / "authoring_epoch_cases.h",
        FIXTURES / "prefab_inspector_cases.h", FIXTURES / "prefab_definition_cases.h",
        FIXTURES / "scene_role_record_cases.h", FIXTURES / "authoring_image_cases.h",
        FIXTURES / "authoring_snapshot_cases.h", FIXTURES / "document_migration_cases.h",
        FIXTURES / "cell_link_inputs.h", FIXTURES / "cell_link_value_cases.h",
        FIXTURES / "cell_link_barrier_cases.h", FIXTURES / "cell_link_recovery_cases.h",
        FIXTURES / "cell_link_cycle_cases.h", FIXTURES / "cell_timer_contrast_cases.h",
        FIXTURES / "timed_level_cases.h", FIXTURES / "timed_level_rejection_cases.h",
        FIXTURES / "character_authored_source.h", FIXTURES / "character_role_edit_cases.h",
        FIXTURES / "character_receiver_cases.h", FIXTURES / "character_authored_donor.h",
        *(FIXTURES / f"{name}_cases.h" for name in REFERENCE_TRIP_CHILDREN),
        *REFERENCE_ARRIVAL_FIXTURES,
    ),
    "discard": (
        WORLD / "scene_operations.h", WORLD / "authoring_image.h", WORLD / "authoring_record.h",
        FIXTURES / "authoring_discard_cases.h", FIXTURES / "authoring_discard_rejection_cases.h",
        FIXTURES / "authoring_discard_panel_cases.h", FIXTURES / "authoring_budget_cases.h",
        FIXTURES / "scene_role_history_cases.h", FIXTURES / "scene_role_migration_cases.h",
        FIXTURES / "scene_role_record_cases.h",
        FIXTURES / "authoring_image_cases.h",
        FIXTURES / "authoring_image_conflict_cases.h", FIXTURES / "authoring_snapshot_cases.h",
        FIXTURES / "document_migration_cases.h",
    ),
    "record": (
        WORLD / "authoring_image.h", WORLD / "authoring_record.h", WORLD / "utility_selection.h",
        FIXTURES / "authoring_record_cases.h", FIXTURES / "authoring_json_writer_cases.h",
        FIXTURES / "authoring_image_cases.h", FIXTURES / "authoring_snapshot_cases.h",
        FIXTURES / "document_migration_cases.h", FIXTURES / "scene_export_cases.h",
        FIXTURES / "scene_role_cases.h", FIXTURES / "scene_role_observation.h",
        FIXTURES / "scene_role_record_cases.h", FIXTURES / "scene_role_versions_cases.h",
        FIXTURES / "scene_role_writer_cases.h", FIXTURES / "utility_data_cases.h",
    ),
    "scene_roles": (WORLD / "field_migration.h", FIXTURES / "scene_role_cases.h",
                    FIXTURES / "scene_role_observation.h", FIXTURES / "scene_role_membership_cases.h"),
}
SESSION_OBSERVER_HEADERS = [WORLD / f"{stem}.h" for stem in (
    "dedicated_runtime standalone behavior_player cooked_scene document_history documents field_migration "
    "world_runtime physics_participant runtime_tag_policy tag_snapshot sparse_tags fixed_step lifecycle "
    "system_graph type_registry component_store component_state presentation change_set transform query "
    "runtime_timers timers step_timeline runtime_restore tick_schedule checkpoint component_snapshot"
).split()] + [FIXTURES / f"{name}_cases.h" for name in ("session_multitick", "session_observer_edge")]

TRANSITIVE_HEADERS = {
    "extended": {FIXTURES / "registry_cases.h", FIXTURES / "query_cases.h",
                 FIXTURES / "lifecycle_cases.h", FIXTURES / "oracle_cases.h"},
    "session": {
        WORLD / "component_state.h", WORLD / "field_migration.h", WORLD / "scene_operations.h",
        FIXTURES / "checkpoint_cases.h", FIXTURES / "frame_cases.h", FIXTURES / "play_cases.h",
        FIXTURES / "standalone_cases.h", FIXTURES / "tick_cases.h",
    },
    "editor_input": {
        WORLD / "authoring_image.h", WORLD / "authoring_record.h", WORLD / "scene_operations.h",
        WORLD / "prefab_edits.h", FIXTURES / "prefab_definition_cases.h",
        FIXTURES / "authoring_image_cases.h", FIXTURES / "authoring_image_conflict_cases.h",
        FIXTURES / "authoring_session_discard_cases.h", FIXTURES / "authoring_snapshot_cases.h",
        FIXTURES / "document_migration_cases.h", FIXTURES / "editor_session_cases.h",
        FIXTURES / "frame_delivery_cases.h", FIXTURES / "manipulation_cases.h",
        FIXTURES / "multi_edit_cases.h", FIXTURES / "scene_role_play_cases.h",
        FIXTURES / "scene_role_record_cases.h", FIXTURES / "viewport_controller_cases.h",
    },
    "transition": {
        WORLD / "component_state.h", WORLD / "field_migration.h",
        FIXTURES / "clock_handoff_cases.h", FIXTURES / "level_handoff_cases.h",
        FIXTURES / "reservation_cases.h", FIXTURES / "shutdown_cases.h",
    },
}
LUA_ROOTS = {"world": WORLD, "root": Path(), "fixtures": FIXTURES}
LUA_ENTRY = r'path\.join\((world|root|fixtures),\s*"([^"]+)"\)'
LUA_TARGET = r'^target\("([^"]+)"\)\s*\n(.*?)^target_end\(\)'
CPP_INCLUDE = r'^\s*#\s*include\s*"([^"]+)"'
SUITE_CALL = (
    r'(?:run_suite\(\s*"([^"]+)"\s*,\s*::(run_\w+)\s*\)'
    r'|\{\s*"([^"]+)"\s*,\s*::(run_\w+)\s*\})'
)


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def lua(path):
    return re.sub(r"--[^\n]*", "", source(path))


def graph(suffix):
    return GRAPHS / (f"native_world_{suffix}.lua" if suffix else "native_world.lua")


def target_name(suffix):
    return f"egp-world-{suffix.replace('_', '-')}"


def cpp(path):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", source(path), flags=re.S)


class NativeWorldGraphTests(unittest.TestCase):
    def standalone_graphs(self):
        root = lua(Path("xmake.lua"))
        route = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n'
            r'(.*?)^[ \t]*return[ \t]*\nend\b',
            root,
            re.M | re.S,
        )
        self.assertIsNotNone(route, "standalone selector must return before the product graph")
        includes = r'^\s*includes\("([^"]+)"\)\s*$'
        fragment = route[1]
        included = [Path(path) for path in re.findall(includes, fragment, re.M)]
        self.assertEqual(re.sub(includes, "", fragment, flags=re.M).strip(), "")
        self.assertEqual(len(included), len(set(included)), "duplicate standalone graph")
        self.assertTrue(set(included) <= {graph(row[0]) for row in ACTIVE + LATER})
        outside = root[:route.start()] + root[route.end():]
        for suffix, _, _, _ in ACTIVE + LATER:
            self.assertNotIn(graph(suffix).as_posix(), outside)
        product = root.index('"egp-engine/xmake.lua"')
        self.assertLess(route.end(), product)
        routes(root)
        before_targetdir, after_targetdir = root[:route.start()].split(START, 1)
        _, leading = strip_optional_scalar_choice_prefix(after_targetdir)
        self.assertTrue(leading.startswith(BRANCH), "expected the exclusive leading Jolt selector")
        before_world = before_targetdir + START + "\n" + leading.removeprefix(BRANCH)
        profile_route = (
            'if os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1" then '
            'if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then '
            'raise("Select one isolated graph") end '
            'includes("egp-tools/xmake/native_profiles.lua") return end'
        )
        profile_with_plan = profile_route.replace(
            'includes("egp-tools/xmake/native_profiles.lua")',
            'includes("egp-tools/xmake/native_profiles.lua") includes("egp-tools/xmake/native_product_plan.lua")',
        )
        before_world = " ".join(before_world.split()).replace(profile_with_plan, "", 1).replace(profile_route, "", 1)
        self.assertNotRegex(before_world, r"\bincludes\(")
        if graph("roundtrip") in included:
            self.assertLess(included.index(graph("")), included.index(graph("roundtrip")))
        planned_tail = [graph(name) for name in (
            "roundtrip", "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard",
            "record", "scene_roles",
        )]
        self.assertEqual(included[-len(planned_tail):], planned_tail, "incorrect standalone World tail")
        self.assertEqual(len(included), len(ACTIVE + LATER), "missing standalone World graph")
        pump = included.index(graph("session_pump"))
        self.assertEqual(included[pump - 1:pump + 2],
                         [graph("transition"), graph("session_pump"), graph("editor_input")])
        observer = included.index(graph("session_observer"))
        self.assertEqual(included[observer - 1:observer + 2],
                         [graph("observers"), graph("session_observer"), graph("component_features")])
        self.assertEqual(observer, 13, "incorrect Session Observer root slot")
        return included

    def targets(self, suffix, names):
        path = graph(suffix)
        code = lua(path)
        for alias in (
            'local root = path.absolute(path.join(os.scriptdir(), "../.."))',
            'local engine = path.join(root, "egp-engine")',
            'local world = path.join(engine, "core/egp_world")',
        ):
            self.assertIn(alias, code)
        if re.search(r'path\.join\(fixtures,', code):
            self.assertIn(f'local fixtures = path.join(root, "{FIXTURES.as_posix()}")', code)
        matches = re.findall(LUA_TARGET, code, re.M | re.S)
        self.assertCountEqual([name for name, _ in matches], names, path.as_posix())
        return dict(matches)

    def entries(self, body, command, expected):
        entry = r'path\.join\((?:world|root|fixtures),\s*"[^"]+"\)'
        call = rf"\b{command}\s*\("
        lists = re.findall(rf"{call}\s*({entry}(?:\s*,\s*{entry})*\s*,?)\s*\)", body)
        self.assertEqual(len(lists), len(re.findall(call, body)),
                         f"{command} must use comma-separated literal paths")
        paths = [
            LUA_ROOTS[base] / relative
            for entries in lists
            for base, relative in re.findall(LUA_ENTRY, entries)
        ]
        self.assertEqual(len(paths), len(set(paths)), f"{command} contains duplicate paths")
        self.assertCountEqual(paths, expected, command)
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path.as_posix())
        return paths

    def headers(self, files):
        """Resolve the quoted include tree within the two standalone source directories."""
        seen = set(files)
        pending = list(files)
        while pending:
            origin = pending.pop()
            for name in re.findall(CPP_INCLUDE, cpp(origin), re.M):
                candidates = (origin.parent / name, ENGINE / name)
                header = next((path for path in candidates if (ROOT / path).is_file()), None)
                self.assertIsNotNone(header, f"{origin} cannot resolve {name}")
                self.assertTrue(header.is_relative_to(WORLD) or header.is_relative_to(FIXTURES),
                                f"{origin} pulls in product header {header}")
                self.assertNotIn("..", header.parts)
                if header not in seen:
                    seen.add(header)
                    pending.append(header)
        return seen.difference(files)

    def function(self, code, name):
        match = re.search(rf"^\s*(?:inline\s+)?(?:bool|int) {name}\((?:[^()]|\([^()]*\))*\)\s*\{{"
                          r"(.*?)^\}", code, re.M | re.S)
        self.assertIsNotNone(match, f"missing definition of {name}")
        self.assertRegex(match[1], r"\b(?:return|if|for)\b")
        self.assertNotRegex(match[1], r"^\s*return (?:true|false|0|1);\s*$")
        return match[1]

    def linked_driver_group(self, code, function, children):
        cases = " ".join(f"::run_{child}_cases," for child in children)
        expected = f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {cases} }};
            for (auto run_case : cases) {{
                try {{
                    if (!run_case()) {{
                        passed = false;
                    }}
                }} catch (...) {{
                    if (!first_exception) {{
                        first_exception = std::current_exception();
                    }}
                }}
            }}
            if (first_exception) {{
                std::rethrow_exception(first_exception);
            }}
            return passed;
        """
        self.assertEqual(" ".join(self.function(code, function).split()), " ".join(expected.split()),
                         "incorrect linked driver group")
        for child in children:
            self.function(cpp(FIXTURES / f"{child}_cases.h"), f"run_{child}_cases")

    def driver(self, path, suites):
        code = cpp(path)
        main = self.function(code, "main")
        if path.stem == "main":
            self.assertEqual(tuple(re.findall(r"\b(check_\w+)\(", main)), HEADLESS_CHECKS)
            self.assertIn("return 1;", main)
            for name in dict.fromkeys(HEADLESS_CHECKS):
                definition = cpp(FIXTURES / "negative_cases.h") if name == "check_negative_cases" else code
                self.function(definition, name)
            self.assertIn("negative_cases.h", re.findall(CPP_INCLUDE, code, re.M))
        elif path.stem == "session_observer_main":
            names = suites.split()
            headers = [f"{name}_cases.h" for name in names]
            self.assertEqual(re.findall(CPP_INCLUDE, code, re.M), headers)
            self.assertRegex(
                code, r"(?m)^#if !defined\(__cpp_exceptions\) && !defined\(_CPPUNWIND\)\n#error ",
            )
            self.assertEqual(" ".join(main.split()), (
                "const Result multitick = attempt(run_session_multitick_cases); "
                "const Result edges = attempt(run_session_observer_edge_cases); "
                'report("session_multitick", multitick); report("session_observer_edge", edges); '
                "return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;"
            ))
            attempt = re.search(r"(?ms)^Result attempt\(bool \(\*run\)\(\)\) noexcept \{(.*?)^\}", code)
            self.assertIsNotNone(attempt, "missing observer attempt wrapper")
            self.assertEqual(" ".join(attempt[1].split()),
                             "try { return run() ? Result::Passed : Result::Failed; } "
                             "catch (...) { return Result::Threw; }")
            for name, header in zip(names, headers, strict=True):
                self.function(cpp(FIXTURES / header), f"run_{name}_cases")
        elif path.stem == "parity":
            self.assertEqual(re.findall(CPP_INCLUDE, code, re.M), ["scheduler_parity_cases.h"])
            self.assertEqual(re.findall(r"\b(run_\w+_cases)\(", main), ["run_scheduler_parity_cases"])
            self.assertRegex(main, r"const bool passed = ::run_scheduler_parity_cases\(\);")
            self.assertIn("return passed ? EXIT_SUCCESS : EXIT_FAILURE;", main)
            self.assertRegex(main, r"catch\s*\(\.\.\.\)\s*\{[^}]*return EXIT_FAILURE;")
            self.function(cpp(FIXTURES / "scheduler_parity_cases.h"), "run_scheduler_parity_cases")
        elif path.stem == "dedicated_lifecycle":
            names = suites.split()
            headers = [f"{name}_cases.h" for name in names]
            tag_success = "dedicated_tag_success_cases.h"
            tag_position = names.index("dedicated_bootstrap") + 1
            includes = [*headers[:tag_position], tag_success, *headers[tag_position:]]
            self.assertEqual(re.findall(CPP_INCLUDE, code, re.M), includes)
            self.function(cpp(FIXTURES / tag_success), "run_dedicated_tag_success_cases")
            expected = []
            for name, header in zip(names, headers):
                self.function(cpp(FIXTURES / header), f"run_{name}_cases")
                label = name.removeprefix("dedicated_")
                condition = f"!::run_{name}_cases()"
                if name == "dedicated_bootstrap":
                    condition += " || !::run_dedicated_tag_success_cases()"
                expected.append(rf"""
                    bool {label}_passed = false;
                    try {{
                        if ({condition}) {{
                            std::cerr << "native_world_dedicated_lifecycle: {label}: FAIL\n";
                        }} else {{
                            std::cout << "native_world_dedicated_lifecycle: {label}: PASS\n";
                            {label}_passed = true;
                        }}
                    }} catch (...) {{
                        std::cerr << "native_world_dedicated_lifecycle: {label}: FAIL (unexpected exception)\n";
                    }}
                """)
            outcome = " && ".join(f"{name.removeprefix('dedicated_')}_passed" for name in names)
            expected.append(f"return {outcome} ? EXIT_SUCCESS : EXIT_FAILURE;")
            self.assertEqual(" ".join(main.split()), " ".join(" ".join(expected).split()))
        elif suites:
            suite_call = SUITE_CALL.replace(r"::(run_\w+)", r"((?:::)?run_\w+)")
            found = [(name or item, call or function)
                     for name, call, item, function in re.findall(suite_call, code)]
            labels = suites.split()
            aliases = {"export_entry": "scene_export_entry"} if path.stem == "editor_input" else {}
            fixture_names = [aliases.get(label, label) for label in labels]
            expected = [(label, f"::run_{fixture}_cases")
                        for label, fixture in zip(labels, fixture_names, strict=True)]
            if path.stem == "editor_input":
                self.assertEqual(labels[6], "editor_cook")
                expected[6] = ("editor_cook", "run_editor_cook_group")
                cook_group = self.function(code, "run_editor_cook_group")
                self.assertEqual(" ".join(cook_group.split()), " ".join("""
                    const bool uncached = ::run_editor_cook_cases();
                    const bool setup = ::run_cook_cache_prefab_setup();
                    const bool cache = ::run_cook_cache_cases();
                    const bool prefab = ::run_cook_cache_prefab_cases();
                    const bool order = ::run_cook_cache_order_cases();
                    return uncached && setup && cache && prefab && order;
                """.split()), "incorrect Editor Input cook group")
                setup_header = EDITOR_COOK_CACHE_HEADERS[0]
                prefab_case = cpp(FIXTURES / "cook_cache_prefab_cases.h")
                self.assertEqual(re.findall(CPP_INCLUDE, prefab_case, re.M).count(setup_header), 1)
                self.function(cpp(FIXTURES / setup_header), "run_cook_cache_prefab_setup")
                for header in EDITOR_COOK_DIRECT_HEADERS:
                    self.function(cpp(FIXTURES / header), f"run_{Path(header).stem}")
            group = LINKED_DRIVER_GROUPS.get(path.stem)
            if group:
                function, children = group
                slot = labels.index(children[0])
                if path.stem == "references":
                    self.assertEqual(labels[-2:], [children[0], "character_role_edit"])
                elif path.stem == "transition":
                    self.assertEqual(slot, 20)
                else:
                    expected_slot = 1 if path.stem in CHARACTER_MANIFEST_TAILS else len(labels) - 1
                    self.assertEqual(slot, expected_slot)
                expected[slot] = (children[0], function)
                self.linked_driver_group(code, function, children)
            self.assertEqual(found, expected)
            if "suites[]" in code:
                self.assertRegex(main, r"for\s*\([^)]*:\s*suites\)")
                self.assertIn("suite.run()", main)
                self.assertIn("all_passed = all_passed && passed;", main)
                if path.stem == "transition":
                    self.assertIn('std::cout << "native_world_transition: " << suite.name << ": " << result', main)
                outcome = "all_passed"
            else:
                calls = re.findall(r'const bool (\w+) = run_suite\("([^"]+)"', main)
                expected_calls = [(f"{name}_passed", name) for name in suites.split()]
                if path.stem == "prefab":
                    expected_calls = [("edit_passed", "prefab_edit"), ("definition_passed", "prefab_definition")]
                if path.stem == "references":
                    self.assertEqual([name for _, name in calls], suites.split())
                    self.assertEqual(len({variable for variable, _ in calls}), len(calls))
                else:
                    self.assertEqual(calls, expected_calls)
                self.assertIn("run_cases()", self.function(code, "run_suite"))
                outcome = r"\s*&&\s*".join(variable for variable, _ in calls)
            self.assertRegex(main, rf"return\s+{outcome}\s*[?]\s*(?:0|EXIT_SUCCESS)"
                                   r"\s*:\s*(?:1|EXIT_FAILURE);")
            local = re.findall(CPP_INCLUDE, code, re.M)
            expected_headers = [f"{name}_cases.h" for name in fixture_names]
            if path.stem == "editor_input":
                expected_headers[7:7] = EDITOR_COOK_DIRECT_HEADERS
            if group:
                position = slot + 1 if path.stem in {"mutations", "references", "transition"} else len(expected_headers)
                if path.stem == "references":
                    expected_headers[position:position] = [
                        f"{name}_cases.h" for name in children[1:-len(REFERENCE_POST_ROLE_INCLUDES)]
                    ]
                    expected_headers.extend(f"{name}_cases.h" for name in REFERENCE_POST_ROLE_INCLUDES)
                else:
                    expected_headers[position:position] = [f"{name}_cases.h" for name in children[1:]]
            if path.stem in {"authoring_discard", "authoring_record", "editor_input", "extended",
                             "component_switches", "mutations", "runtime", "runtime_tags", "scene_roles",
                             "session", "session_pump_main", "transition"}:
                self.assertEqual(local, expected_headers, "incorrect ordered driver headers")
            else:
                self.assertCountEqual([name for name in local if name.endswith("_cases.h")], expected_headers)
            if path.stem == "references" and group:
                self.assertEqual(local[slot:], expected_headers[slot:],
                                 "incorrect References linked driver header order")
            for name in fixture_names:
                if not group or name != children[0]:
                    self.function(cpp(FIXTURES / f"{name}_cases.h"), f"run_{name}_cases")
        else:
            self.assertEqual(re.findall(r"\brun\((\d+)\)", main), ["1", "2"])
            self.assertRegex(main, r"if\s*\(\*serial != \*parallel\)")
            self.assertRegex(main, r"if\s*\(!serial \|\| !parallel\)\s*\{\s*return 1;")
            self.assertRegex(main, r"worker-parity[^\n]+\n\s*return 2;")
            self.assertIn("egp_dedicated: PASS workers=1,2 ticks=3 events=5", main)
            for action in ("start", "advance", "stop", "running"):
                self.assertIn(f"simulation.{action}(", code)
            self.assertIn("return 0;", main)

    def binary(self, row, body, inherited=()):
        suffix, driver, units, suites = row
        driver_path = (WORLD if suffix == "dedicated" else FIXTURES) / f"{driver}.cpp"
        stems = units.split()
        if suffix in {"runtime", "session"}:
            after_checkpoint = stems.index("checkpoint") + 1
            stems[after_checkpoint:after_checkpoint] = TAG_CHECKPOINT_UNITS
        elif suffix == "runtime_tags":
            before_runtime = stems.index("world_runtime")
            stems[before_runtime:before_runtime] = TAG_CHECKPOINT_UNITS
        elif suffix == "references":
            before_checkpoint = stems.index("checkpoint")
            stems[before_checkpoint:before_checkpoint] = ["sparse_tags", "tag_snapshot"]
        elif suffix in TAG_CHECKPOINT_TARGETS:
            stems.extend(TAG_CHECKPOINT_UNITS)
        if suffix in TAG_CHECKPOINT_TARGETS or suffix in {
            "editor_input", "prefab", "parity", "authoring_edits", "discard", "record", "scene_roles", "session_pump", "session_observer",
        }:
            self.assertNotRegex(lua(graph(suffix)),
                                r"(?i)jolt|\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(")
        implementations = [WORLD / f"{unit}.cpp" for unit in stems]
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        if suffix in TAG_CHECKPOINT_TARGETS or suffix in LATER_ARCHIVE_TARGETS or suffix == "editor_input":
            self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"],
                             f"{target_name(suffix)} must stay non-default")
        expected_files = [*implementations, driver_path]
        if suffix == "authoring_storage":
            expected_files.append(FIXTURES / "storage_workloads.cpp")
        files = self.entries(body, "add_files", expected_files)
        if suffix == "runtime":
            self.assertEqual(files, expected_files, "incorrect Runtime source order")
        if suffix == "runtime_tags":
            self.assertEqual(files, expected_files, "incorrect Runtime Tags source order")
        declared = [path.with_suffix(".h") for path in implementations]
        if suffix == "transition":
            self.assertEqual(files[-3:], [WORLD / "cell_move.cpp", WORLD / "authoring_reference.cpp", driver_path])
            declared.remove(WORLD / "authoring_reference.h")  # Already listed in the linked header block.
        if suffix == "runtime_tags":
            declared.remove(WORLD / "standalone_hearing.h")
        if suffix == "session":
            declared = [header for header in declared if header not in SESSION_TIMER_HEADERS]
        behavior_metadata_targets = {"dedicated", "dedicated_lifecycle"}
        if suffix in behavior_metadata_targets:
            after_standalone = declared.index(WORLD / "standalone.h") + 1
            declared.insert(after_standalone, WORLD / "behavior_player.h")
        declared.extend(EXTRA_HEADERS.get(suffix, ()))
        link_headers = [WORLD / header for header in LINK_GRAPH_HEADERS.get(suffix, ())]
        if link_headers:
            after_resume = declared.index(WORLD / "cell_resume.h") + 1
            declared[after_resume:after_resume] = link_headers
        if suffix in TAG_CHECKPOINT_TARGETS:
            declared.append(WORLD / "runtime_tag_policy.h")
        if suffix in PARTICIPANT_TARGETS:
            declared.append(WORLD / "physics_participant.h")
        if suffix == "references":
            declared = [WORLD / f"{stem}.h" for stem in REFERENCE_ENGINE_HEADERS.split()] + [
                path for path in EXTRA_HEADERS[suffix] if path.is_relative_to(FIXTURES)
            ]
        if suffix == "session_pump":
            declared = SESSION_PUMP_HEADERS
        if suffix == "session_observer":
            declared = SESSION_OBSERVER_HEADERS
        declared_files = self.entries(body, "add_headerfiles", declared)
        if suffix == "session_observer":
            self.assertEqual(files, expected_files, "incorrect Session Observer source order")
            self.assertEqual(declared_files, declared, "incorrect Session Observer header order")
            self.assertEqual(inherited, tuple(WORLD / f"{unit}.cpp" for unit in BASE.split()))
            for setting, argument in (("set_languages", '"cxx23"'), ("set_exceptions", '"cxx"'),
                                      ("add_includedirs", "engine")):
                self.assertEqual(re.findall(rf"\b{setting}\s*\(([^()]*)\)", body), [argument])
            archive = lua(graph(""))
            settings = self.lua_function(archive, "local function world_target()")
            self.assertIn('set_languages("cxx23")', settings)
            self.assertIn('set_exceptions("cxx")', settings)
            self.assertIn("world_target()", self.targets("", ["egp-world", "egp-world-headless"])["egp-world"])
            self.assertIn('add_cxxflags("-pthread")', body)
            self.assertIn('add_ldflags("-pthread")', body)
            self.assertIn('set_runtimes(is_mode("debug") and "MDd" or "MD")', body)
        if suffix == "session_pump":
            self.assertEqual(files, expected_files, "incorrect Session Pump source order")
            self.assertEqual(declared_files, declared, "incorrect Session Pump header order")
            self.assertEqual(inherited, tuple(WORLD / f"{unit}.cpp" for unit in BASE.split()))
            self.assertEqual(len({path.name for path in [*files, *inherited]}), 26)
        character_tail = CHARACTER_MANIFEST_TAILS.get(suffix)
        if character_tail:
            self.assertEqual(declared_files[-len(character_tail):], list(character_tail),
                             "incorrect Character manifest header order")
        if link_headers:
            after_resume = declared_files.index(WORLD / "cell_resume.h") + 1
            self.assertEqual(declared_files[after_resume:after_resume + len(link_headers)], link_headers,
                             "incorrect linked header order")
        if suffix in behavior_metadata_targets or suffix == "session":
            after_standalone = declared_files.index(WORLD / "standalone.h") + 1
            self.assertEqual(declared_files[after_standalone:after_standalone + 1],
                             [WORLD / "behavior_player.h"])
        if suffix in PARTICIPANT_TARGETS:
            runtime_header = declared_files.index(WORLD / "world_runtime.h")
            self.assertEqual(declared_files[runtime_header + 1:runtime_header + 2], [WORLD / "physics_participant.h"],
                             "expected the neutral participant declaration after world_runtime.h")
        if suffix == "record":
            self.assertEqual(files, expected_files, "incorrect record source order")
            self.assertEqual(declared_files, declared, "incorrect record header order")
            includes = re.findall(r"(?m)^\s*add_includedirs\((.*)\)\s*$", body)
            self.assertEqual(includes, ["engine", 'path.join(root, "egp-gde/gde-glaze/glaze/include")'],
                             "expected a target-private Glaze include")
            self.assertEqual(len(re.findall(r"\badd_includedirs\s*\(", lua(graph(suffix)))), len(includes))
        if suffix == "extended":
            self.assertEqual(files, expected_files, "incorrect Extended source order")
            self.assertEqual(declared_files, declared, "incorrect Extended header order")
        if suffix == "scene_roles":
            self.assertEqual(declared_files, declared, "incorrect scene roles header order")
        if suffix == "editor_input":
            self.assertEqual(files, expected_files, "incorrect Editor Input source order")
            self.assertEqual(declared_files, declared, "incorrect Editor Input header order")
        if suffix == "dedicated_lifecycle":
            self.assertEqual(files[-2:], [WORLD / "hearing.cpp", driver_path])
            self.assertEqual(declared_files[-2:], list(EXTRA_HEADERS[suffix][-2:]))
        if suffix == "session":
            self.assertEqual(files, expected_files, "incorrect Session source order")
            appended = list(EXTRA_HEADERS[suffix])
            self.assertEqual(declared_files[-len(appended):], appended, "incorrect Session fixture header order")
            wrapper, *children = SESSION_TIMER_FIXTURES
            code = cpp(wrapper)
            self.assertEqual(re.findall(CPP_INCLUDE, code, re.M), [child.name for child in children],
                             "incorrect Session timer wrapper includes")
            timer_cases = self.function(code, "run_session_timers_cases")
            calls = re.findall(r"\binvoke\s*\(\s*::run_(\w+)\s*\)", timer_cases)
            self.assertEqual(calls, [child.stem for child in children], "incorrect Session timer wrapper calls")
            results = re.findall(r"const bool (\w+) = invoke\(", timer_cases)
            self.assertEqual(len(set(results)), len(children), "expected independent Session timer results")
            self.assertTrue(" ".join(timer_cases.split()).endswith(f'return {" && ".join(results)};'),
                            "Session timer wrapper must require every result")
        if suffix == "runtime":
            self.assertEqual(declared_files[-4:], list(EXTRA_HEADERS[suffix]), "incorrect Runtime fixture header order")
        if suffix == "transition":
            after_proposal = declared_files.index(WORLD / "cell_save_proposal.h") + 1
            self.assertEqual(declared_files[after_proposal:after_proposal + 1], [WORLD / "cell_move_value.h"],
                             "incorrect Transition move value header order")
            self.assertEqual(declared_files[-17:], list(EXTRA_HEADERS[suffix][-17:]),
                             "incorrect Transition tail header order")
        if suffix in {"editor_input", "scene_roles", "session"}:
            includes = re.findall(r"(?m)^\s*add_includedirs\((.*)\)\s*$", body)
            self.assertEqual(includes, ["engine"], "expected only the engine include root")
            self.assertEqual(len(re.findall(r"\badd_includedirs\s*\(", lua(graph(suffix)))), len(includes))
        if suffix == "runtime_tags":
            hearing_start = declared_files.index(WORLD / "behavior_target.h") + 1
            self.assertEqual(declared_files[hearing_start:hearing_start + 3],
                             [WORLD / "hearing.h", WORLD / "hearing_feed.h", WORLD / "restored_hearing.h"],
                             "incorrect Runtime Tags hearing header order")
            fixture_headers = [path for path in declared if path.is_relative_to(FIXTURES)]
            self.assertEqual([path for path in declared_files if path.is_relative_to(FIXTURES)], fixture_headers,
                             "incorrect Runtime Tags fixture header order")
        if suffix == "references":
            self.assertEqual(files, expected_files, "incorrect References source order")
            self.assertEqual(declared_files, declared, "incorrect References header order")
        dependencies = re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body)
        self.assertEqual(len(dependencies), len(re.findall(r"\badd_deps\s*\(", body)),
                         "expected literal standalone archive dependency")
        self.assertEqual(dependencies, ["egp-world"] if inherited else [])
        self.assertFalse(set(files).intersection(inherited), "archive sources must not be compiled twice")
        headers = self.headers([*files, *inherited])
        self.assertTrue(set(declared) <= headers)
        self.assertNotIn(TERRAIN_IDENTITY, declared, "World identity must remain transitive")
        self.assertIn(TERRAIN_IDENTITY, headers)
        if suffix in TRANSITIVE_HEADERS:
            self.assertEqual(headers - set(declared), TRANSITIVE_HEADERS[suffix] | {TERRAIN_IDENTITY})
        if suffix == "mutations":
            deletion_headers = {FIXTURES / "scene_role_deletion_cases.h", FIXTURES / "scene_role_membership_cases.h"}
            self.assertFalse(deletion_headers - headers, "missing Mutations role-deletion fixture closure")
        if suffix == "runtime":
            self.assertEqual(headers, set(declared) | {
                TERRAIN_IDENTITY, WORLD / "component_state.h", WORLD / "field_migration.h", WORLD / "scene_operations.h",
                FIXTURES / "runtime_cases.h", FIXTURES / "history_cases.h",
                FIXTURES / "component_snapshot_cases.h", FIXTURES / "presentation_cases.h",
            })
        if suffix in {"roundtrip", "tags", "prefab", "parity", "runtime_tags", "authoring_edits",
                      "references", "discard", "record", "scene_roles", "session_pump", "session_observer"}:
            self.assertEqual(headers, set(declared) | ARCHIVE_HEADERS)
        for implementation in [*implementations, *inherited]:
            if implementation == WORLD / "standalone_hearing.cpp":
                self.assertIn("standalone.h", re.findall(CPP_INCLUDE, cpp(implementation), re.M))
                self.assertIn(WORLD / "standalone.h", headers)
            else:
                self.assertIn(implementation.with_suffix(".h"), headers)
        self.driver(driver_path, suites)
        if suffix in {"authoring_storage", "dedicated_lifecycle"}:
            self.assertRegex(cpp(driver_path), r"(?m)^int main\(\)\s*\{")
            self.assertNotRegex(body, r"\b(?:on_run|before_run|after_run|add_runargs|set_runargs)\s*\(")
        if suffix == "authoring_storage":
            workload = cpp(FIXTURES / "storage_workload_cases.h")
            check = self.function(workload, "run_storage_workload_cases")
            self.assertEqual(re.findall(r"\brun_storage_workloads\(([^()]*)\)", check),
                             ["Mode::Check", "Mode::Check"])
            self.assertRegex(workload, r"\bsample\.nanoseconds\s*!=\s*0\b")

    def test_active_standalone_targets_and_closure(self):
        included = self.standalone_graphs()
        self.assertEqual([path for path in included if path in {graph(row[0]) for row in ACTIVE}],
                         [graph(row[0]) for row in ACTIVE])
        base = self.targets("", ["egp-world", "egp-world-headless"])
        self.assertRegex(base["egp-world"], r'\bset_kind\("static"\)')
        inherited = self.entries(base["egp-world"], "add_files",
                                 [WORLD / f"{unit}.cpp" for unit in BASE.split()])
        self.assertEqual(self.headers(inherited), ARCHIVE_HEADERS)
        world_includes = re.findall(CPP_INCLUDE, cpp(WORLD / "world.h"), re.M)
        self.assertEqual(world_includes.count(TERRAIN_IDENTITY.name), 1)
        self.binary(ACTIVE[0], base["egp-world-headless"], inherited)
        for row in ACTIVE[1:]:
            with self.subTest(target=row[0]):
                name = target_name(row[0])
                self.binary(row, self.targets(row[0], [name])[name])

    def test_references_requires_nested_persistent_transfer_results(self):
        transfer = cpp(FIXTURES / "persistent_transfer_cases.h")
        includes = re.findall(CPP_INCLUDE, transfer, re.M)
        case = self.function(transfer, "selected_root_replacement")
        nested = ("persistent_link", "transfer_abandon")
        self.assertEqual(re.findall(r"::run_(\w+)_cases\s*\(", case), list(nested))
        for suite in nested:
            self.assertEqual(includes.count(f"{suite}_cases.h"), 1)
            self.assertEqual(len(re.findall(rf"\brun_{suite}_cases\s*\(", case)), 1)
            self.assertRegex(
                case,
                rf'if\s*\(\s*!\s*check\(\s*::run_{suite}_cases\(\)\s*,\s*"[^"]*"\s*\)\s*\)'
                r"\s*\{\s*return false;\s*\}",
            )
        wrapper = self.function(transfer, "run_persistent_transfer_cases")
        self.assertRegex(
            wrapper,
            r"^\s*return egp::native_world_test::persistent_transfer_cases::selected_root_replacement\(\);\s*$",
        )

    def test_editor_cook_requires_nested_reversed_result(self):
        cook = cpp(FIXTURES / "editor_cook_cases.h")
        self.assertEqual(re.findall(CPP_INCLUDE, cook, re.M).count("editor_reversed_cases.h"), 1)
        saved_edit = self.function(cook, "check_saved_edit")
        self.assertEqual(len(re.findall(r"\beditor_reversed_cases::check\s*\(", saved_edit)), 1)
        self.assertRegex(
            saved_edit,
            r"if\s*\(\s*!\s*editor_reversed_cases::check\([^()]*\)\s*\)\s*\{\s*return false;\s*\}",
        )
        run = self.function(cook, "run")
        self.assertRegex(run, r"!\s*check_saved_edit\(\*exports,\s*fresh,\s*previous\)\)\s*\{\s*return false;")
        wrapper = self.function(cook, "run_editor_cook_cases")
        self.assertRegex(
            wrapper,
            r"if\s*\(\s*!\s*egp::native_world_test::editor_cook_cases::run\(\)\s*\)\s*\{[^{}]*return false;",
        )

    def test_editor_cook_cache_declarations_are_required_and_ordered(self):
        row = next(row for row in LATER if row[0] == "editor_input")
        name = target_name(row[0])
        body = self.targets(row[0], [name])[name]
        cache = 'path.join(world, "scene_cook_cache.h")'
        headers = [cache, *(f'path.join(root, "{(FIXTURES / header).as_posix()}")'
                            for header in EDITOR_COOK_CACHE_HEADERS)]
        self.binary(row, body)
        for header in headers:
            self.assertEqual(body.count(f"{header},"), 1)
            with self.subTest(omitted=header), self.assertRaisesRegex(AssertionError, "add_headerfiles"):
                self.binary(row, body.replace(f"{header},", "", 1))
        pairs = [(cache, 'path.join(world, "editor_cook_selection.h")'), *zip(headers[1:], headers[2:])]
        for first, second in pairs:
            pattern = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
            reordered, count = re.subn(pattern, r"\3\2\1", body)
            self.assertEqual(count, 1)
            with self.subTest(reordered=first):
                with self.assertRaisesRegex(AssertionError, "incorrect Editor Input header order"):
                    self.binary(row, reordered)

    def test_editor_cook_cache_group_requires_every_include_call_and_result(self):
        driver = FIXTURES / "editor_input.cpp"
        code = cpp(driver)
        suites = next(row[-1] for row in LATER if row[0] == "editor_input")
        self.driver(driver, suites)
        calls = (
            "const bool uncached = ::run_editor_cook_cases();",
            "const bool setup = ::run_cook_cache_prefab_setup();",
            "const bool cache = ::run_cook_cache_cases();",
            "const bool prefab = ::run_cook_cache_prefab_cases();",
            "const bool order = ::run_cook_cache_order_cases();",
        )
        conjunction = "return uncached && setup && cache && prefab && order;"
        mutations = [
            *((f'#include "{header}"', "") for header in EDITOR_COOK_DIRECT_HEADERS),
            *((call, "") for call in calls),
            *((conjunction, conjunction.replace(operand, "", 1)) for operand in
              ("uncached && ", "setup && ", "cache && ", "prefab && ", " && order")),
            (calls[1], calls[1] + "\n\t" + calls[1]),
            (f"{calls[1]}\n\t{calls[2]}", f"{calls[2]}\n\t{calls[1]}"),
            (calls[1], calls[1].replace("= ::", "= uncached && ::")),
            (conjunction, conjunction.replace(" && ", " || ", 1)),
            ('run_suite("editor_cook", run_editor_cook_group)',
             'run_suite("editor_cook", ::run_editor_cook_cases)'),
        ]
        for original, replacement in mutations:
            self.assertEqual(code.count(original), 1)
            changed = code.replace(original, replacement, 1)
            with self.subTest(original=original, replacement=replacement):
                with patch(__name__ + ".cpp", side_effect=lambda path, read=cpp: changed if path == driver else read(path)):
                    with self.assertRaises(AssertionError):
                        self.driver(driver, suites)

    def test_references_requires_nested_player_action_results(self):
        action = cpp(FIXTURES / "player_action_cases.h")

        def assert_wrapper(source):
            includes = re.findall(CPP_INCLUDE, source, re.M)
            wrapper = self.function(source, "run_player_action_cases")
            nested = ("lifetime", "schedule", "replacement")
            nested_headers = [f"player_action_{name}_cases.h" for name in nested]
            self.assertEqual([name for name in includes if name in nested_headers], nested_headers)
            expected_calls = [("handoff", "cases::handoff"), ("retired", "cases::retired_target")]
            expected_calls.extend((name, f"::run_player_action_{name}_cases") for name in nested)
            self.assertEqual(re.findall(r"\bconst bool (\w+) = run\(([\w:]+)\);", wrapper), expected_calls)
            expected = " ".join(f"const bool {name} = run({call});" for name, call in expected_calls)
            expected += " return handoff && retired && lifetime && schedule && replacement;"
            self.assertTrue(" ".join(wrapper.split()).endswith(expected))

        assert_wrapper(action)
        for missing in (
            '#include "player_action_replacement_cases.h"',
            "const bool replacement = run(::run_player_action_replacement_cases);",
            " && replacement",
        ):
            with self.subTest(missing=missing):
                self.assertEqual(action.count(missing), 1)
                with self.assertRaises(AssertionError):
                    assert_wrapper(action.replace(missing, "", 1))

    def test_runtime_rejects_checkpoint_source_reordering(self):
        row = next(row for row in ACTIVE if row[0] == "runtime")
        name = target_name(row[0])
        body = self.targets(row[0], [name])[name]
        runtime = 'path.join(world, "world_runtime.cpp"),'
        checkpoint = 'path.join(world, "checkpoint.cpp"),'
        ordered = f"{runtime}\n        {checkpoint}"
        self.assertEqual(body.count(ordered), 1)
        swapped = body.replace(ordered, f"{checkpoint}\n        {runtime}", 1)
        with self.assertRaisesRegex(AssertionError, "incorrect Runtime source order"):
            self.binary(row, swapped)

    def test_session_rejects_sequence_provider_and_fixture_drift(self):
        row = next(row for row in ACTIVE if row[0] == "session")
        body = self.targets("session", ["egp-world-session"])["egp-world-session"]
        for unit in ("behavior_sequence", "behavior_sequence_state", "standalone_sequence",
                     *SESSION_TIMER_UNITS, *SESSION_RECEIVER_UNITS):
            declaration = f'path.join(world, "{unit}.cpp"),'
            self.assertEqual(body.count(declaration), 1)
            for change in ("", f"{declaration}\n        {declaration}"):
                with self.subTest(unit=unit, duplicate=bool(change)):
                    with self.assertRaisesRegex(AssertionError, "add_files"):
                        self.binary(row, body.replace(declaration, change, 1))

        first = f'path.join(root, "{FIXTURES.as_posix()}/behavior_sequence_cases.h"),'
        second = f'path.join(root, "{FIXTURES.as_posix()}/sequence_resume_cases.h"),'
        adjacent = rf"({re.escape(first)})(\s+)({re.escape(second)})"
        reordered, count = re.subn(adjacent, r"\3\2\1", body)
        self.assertEqual(count, 1)
        with self.assertRaisesRegex(AssertionError, "incorrect Session fixture header order"):
            self.binary(row, reordered)

    def test_session_rejects_timer_provider_and_header_order_drift(self):
        row = next(row for row in ACTIVE if row[0] == "session")
        body = self.targets("session", ["egp-world-session"])["egp-world-session"]
        provider_paths = tuple(WORLD / f"{unit}.cpp" for unit in (*SESSION_TIMER_UNITS, *SESSION_RECEIVER_UNITS))
        for paths, order_error in (
            (provider_paths, "incorrect Session source order"),
            (SESSION_TIMER_HEADERS, "incorrect Session fixture header order"),
            (SESSION_TIMER_FIXTURES, "incorrect Session fixture header order"),
        ):
            entries = [
                f'path.join(world, "{path.name}")' if path.is_relative_to(WORLD)
                else f'path.join(root, "{path.as_posix()}")'
                for path in paths
            ]
            if paths != provider_paths:
                for entry in entries:
                    self.assertEqual(body.count(entry), 1)
                    omitted = re.sub(re.escape(entry) + ",?", "", body, count=1)
                    duplicated = body.replace(entry, f"{entry},\n        {entry}", 1)
                    for changed in (omitted, duplicated):
                        with self.subTest(header=entry), self.assertRaisesRegex(AssertionError, "add_headerfiles"):
                            self.binary(row, changed)
            for first, second in zip(entries, entries[1:]):
                pair = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
                moved, count = re.subn(pair, r"\3\2\1", body)
                self.assertEqual(count, 1)
                with self.subTest(order=(second, first)), self.assertRaisesRegex(AssertionError, order_error):
                    self.binary(row, moved)

        terminal = SESSION_TIMER_FIXTURES.index(FIXTURES / "session_timer_terminal_cases.h")
        timer_tail = [f'path.join(root, "{path.as_posix()}")' for path in SESSION_TIMER_FIXTURES[terminal:]]
        for first, second in zip(timer_tail, timer_tail[1:]):
            pair = rf"({re.escape(first)}),(\s*{re.escape(second)})"
            malformed, count = re.subn(pair, r"\1\2", body)
            self.assertEqual(count, 1)
            with self.subTest(missing_separator=(first, second)):
                with self.assertRaisesRegex(AssertionError, "comma-separated literal paths"):
                    self.binary(row, malformed)

    def test_runtime_tags_rejects_missing_duplicate_or_reordered_providers(self):
        row = next(row for row in LATER if row[0] == "runtime_tags")
        body = self.targets("runtime_tags", ["egp-world-runtime-tags"])["egp-world-runtime-tags"]
        archive = tuple(WORLD / f"{unit}.cpp" for unit in BASE.split())
        pairs = (
            ("restored_sequence", "navigation_request"), ("sequence_capture", "behavior_player"),
            ("hearing", "hearing_feed"), ("standalone_hearing", "restored_hearing"),
        )
        for first, second in pairs:
            providers = [f'path.join(world, "{name}.cpp"),' for name in (first, second)]
            for declaration in providers:
                self.assertEqual(body.count(declaration), 1)
                for replacement in ("", f"{declaration}\n        {declaration}"):
                    with self.subTest(provider=declaration, duplicate=bool(replacement)):
                        with self.assertRaisesRegex(AssertionError, "add_files"):
                            self.binary(row, body.replace(declaration, replacement, 1), archive)
            pair = rf"({re.escape(providers[0])})(.*?)({re.escape(providers[1])})"
            reordered, count = re.subn(pair, r"\3\2\1", body, flags=re.S)
            self.assertEqual(count, 1)
            with self.subTest(order=(second, first)), self.assertRaisesRegex(AssertionError, "incorrect Runtime Tags source order"):
                self.binary(row, reordered, archive)

    def test_transition_rejects_duplicate_or_reordered_tail_headers(self):
        row = next(row for row in ACTIVE if row[0] == "transition")
        body = self.targets("transition", ["egp-world-transition"])["egp-world-transition"]
        entries = [f'path.join(root, "{path.as_posix()}")' for path in EXTRA_HEADERS["transition"][-17:]]
        for entry in entries:
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=entry), self.assertRaisesRegex(AssertionError, "add_headerfiles"):
                self.binary(row, body.replace(entry, f"{entry},\n        {entry}", 1))
        for first, second in zip(entries, entries[1:]):
            pair = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
            reordered, count = re.subn(pair, r"\3\2\1", body)
            self.assertEqual(count, 1)
            with self.subTest(first=first, second=second):
                with self.assertRaisesRegex(AssertionError, "incorrect Transition tail header order"):
                    self.binary(row, reordered)

    def test_transition_requires_both_tagged_results(self):
        driver = FIXTURES / "transition.cpp"
        code = cpp(driver)
        suites = next(row[-1] for row in ACTIVE if row[0] == "transition")
        self.driver(driver, suites)
        resume, dormant = (
            next(line for line in code.splitlines() if f'{{ "{name}",' in line)
            for name in ("cell_tag_resume", "cell_tag_dormant")
        )
        for old, new in (
            (resume, ""),
            (dormant, ""),
            (f"{resume}\n{dormant}", f"{dormant}\n{resume}"),
            ('<< suite.name <<', '<< "tagged" <<'),
            ("all_passed = all_passed && passed;", "all_passed = all_passed;"),
        ):
            with self.subTest(original=old):
                self.assertEqual(code.count(old), 1)
                changed = code.replace(old, new, 1)
                with patch(__name__ + ".cpp", side_effect=lambda path, read=cpp: changed if path == driver else read(path)):
                    with self.assertRaises(AssertionError):
                        self.driver(driver, suites)

    def test_dedicated_lifecycle_requires_hearing_wrapper_results(self):
        contracts = (
            ("hearing", """
                namespace cases = egp::native_world_test::hearing_cases;
                return cases::exercise(cases::Route::Boundary) && cases::exercise(cases::Route::Shared) &&
                       cases::exercise(cases::Route::Miss) && cases::exercise(cases::Route::Boundary, true) &&
                       cases::exercise(cases::Route::Failed);
            """, " && cases::exercise(cases::Route::Failed)"),
            ("hearing_refusal", """
                namespace cases = egp::native_world_test::hearing_refusal_cases;
                const bool registration = cases::registration();
                const bool retry = cases::retry_and_retain();
                const bool replaced = cases::replaced_world();
                const bool individual = cases::cutoff(1, 1024);
                const bool shared = cases::cutoff(1024, 1);
                const bool full = cases::cutoff(1024, 1024);
                return registration && retry && replaced && individual && shared && full;
            """, " && full"),
        )
        for name, expected, omitted in contracts:
            with self.subTest(wrapper=name):
                fixture = cpp(FIXTURES / f"{name}_cases.h")
                wanted = " ".join(expected.split())

                def verify(source):
                    wrapper = self.function(source, f"run_{name}_cases")
                    self.assertEqual(" ".join(wrapper.split()), wanted)

                verify(fixture)
                omission = r"\s+".join(re.escape(token) for token in omitted.split())
                changed, count = re.subn(omission, "", fixture)
                self.assertEqual(count, 1)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_updated_graphs_reject_missing_or_extra_fixture_headers(self):
        fixtures = (
            ("extended", "utility_selection_cases.h"),
            ("session", "standalone_physics_cases.h"),
            ("session", "signal_scene_fixture.h"),
            ("session", "signal_start_cases.h"),
            ("session", "behavior_player_cases.h"),
            ("session", "behavior_recovery_cases.h"),
            ("session", "standalone_player_cases.h"),
            ("session", "standalone_player_failure_cases.h"),
            ("session", "signal_progress_cases.h"),
            ("session", "behavior_sequence_cases.h"),
            ("session", "sequence_resume_cases.h"),
            ("session", "standalone_sequence_cases.h"),
            ("session_observer", "session_multitick_cases.h"),
            ("session_observer", "session_observer_edge_cases.h"),
            ("session_pump", "session_pump_cases.h"),
            ("session_pump", "session_pump_failure_cases.h"),
            ("session_pump", "session_host_cases.h"),
            ("session_pump", "session_host_60_cases.h"),
            ("session_pump", "session_batch_cases.h"),
            ("session_pump", "session_host_terminal_cases.h"),
            ("session_pump", "session_host_batch_cases.h"),
            ("editor_input", "editor_cook_cases.h"),
            ("editor_input", "editor_cook_fixture.h"),
            ("editor_input", "editor_reversed_cases.h"),
            ("editor_input", "scene_export_entry_cases.h"),
            ("editor_input", "export_launch_cases.h"),
            ("editor_input", "authored_player_cases.h"),
            ("editor_input", "play_restart_cases.h"),
            ("transition", "cell_resume_cases.h"),
            ("transition", "cell_move_owner_cases.h"),
            ("transition", "cell_save_proposal_cases.h"),
            ("transition", "proposal_lifetime_cases.h"),
            ("transition", "cell_move_successor_cases.h"),
            ("transition", "successor_proposal_cases.h"),
            ("transition", "cell_pose_cases.h"),
            ("transition", "cell_pose_refusal_cases.h"),
            ("transition", "cell_component_cases.h"),
            ("transition", "cell_component_refusal_cases.h"),
            ("transition", "cell_component_policy_cases.h"),
            ("transition", "cell_component_survivor_cases.h"),
            ("transition", "cell_tag_resume_cases.h"),
            ("transition", "cell_tag_dormant_cases.h"),
            ("transition", "cell_tag_empty_cases.h"),
            ("transition", "cell_resume_continuity_cases.h"),
            ("transition", "cell_link_inputs.h"),
            ("transition", "terrain_transition_cases.h"),
            ("transition", "terrain_resume_cases.h"),
            ("transition", "cell_move_value_cases.h"),
            ("transition", "save_reconstruct_cases.h"),
            ("transition", "save_reconstruct_negative_cases.h"),
            ("transition", "save_duration_cases.h"),
            ("runtime", "terrain_identity_cases.h"),
            ("runtime", "terrain_checkpoint_cases.h"),
            ("runtime", "terrain_runtime_cases.h"),
            ("dedicated_lifecycle", "dedicated_physics_cases.h"),
            ("dedicated_lifecycle", "hearing_cases.h"),
            ("dedicated_lifecycle", "hearing_refusal_cases.h"),
            ("runtime_tags", "participant_debt_cases.h"),
            ("runtime_tags", "restored_sequence_cases.h"),
            ("runtime_tags", "navigation_request_cases.h"),
            ("runtime_tags", "sequence_epoch_cases.h"),
            ("runtime_tags", "sequence_sibling_cases.h"),
            ("runtime_tags", "sequence_reservations_cases.h"),
            ("runtime_tags", "sequence_capture_cases.h"),
            ("runtime_tags", "sequence_capture_refusal_cases.h"),
            ("runtime_tags", "behavior_target_cases.h"),
            ("runtime_tags", "sequence_sharing_cases.h"),
            ("runtime_tags", "standalone_sequence_cases.h"),
            ("runtime_tags", "behavior_sequence_cases.h"),
            ("runtime_tags", "hearing_feed_cases.h"),
            ("runtime_tags", "hearing_feed_owner_cases.h"),
            ("runtime_tags", "restored_hearing_combined_cases.h"),
            ("runtime_tags", "restored_hearing_cases.h"),
            ("runtime_tags", "restored_hearing_order_cases.h"),
            *(("runtime_tags", name) for name in TERRAIN_TAG_FIXTURES),
            ("references", "resume_publication_cases.h"),
            ("references", "edited_resume_cases.h"),
            ("references", "replacement_sibling_cases.h"),
            ("references", "persistent_transfer_cases.h"),
            ("references", "persistent_link_cases.h"),
            ("references", "transfer_abandon_cases.h"),
            ("references", "player_travel_cases.h"),
            ("references", "transition_owner_cases.h"),
            ("references", "player_binding_cases.h"),
            ("references", "player_return_cases.h"),
            ("references", "player_chain_cases.h"),
            ("references", "player_action_cases.h"),
            ("references", "player_action_lifetime_cases.h"),
            ("references", "player_action_schedule_cases.h"),
            ("references", "player_action_replacement_cases.h"),
            ("references", "cell_link_authoring_cases.h"),
            ("references", "cell_link_inputs.h"),
            ("references", "cell_link_value_cases.h"),
            ("references", "cell_link_barrier_cases.h"),
            ("references", "cell_link_recovery_cases.h"),
            ("references", "cell_link_cycle_cases.h"),
            ("references", "cell_timer_contrast_cases.h"),
            ("references", "timed_level_cases.h"),
            ("references", "timed_level_rejection_cases.h"),
            ("references", "character_authored_source.h"),
            ("references", "character_role_edit_cases.h"),
            ("references", "character_receiver_cases.h"),
            ("references", "character_authored_donor.h"),
            *(("references", f"{name}_cases.h") for name in REFERENCE_TRIP_CHILDREN),
            *(("references", path.name) for path in REFERENCE_ARRIVAL_FIXTURES),
            ("discard", "scene_role_migration_cases.h"),
            ("record", "scene_role_observation.h"),
            ("mutations", "character_timer_cases.h"),
            ("component_switches", "character_replacement_cases.h"),
            ("component_switches", "character_replacement_rejection_cases.h"),
            ("component_switches", "character_replacement_slots_cases.h"),
        )
        rows = {row[0]: row for row in ACTIVE + LATER}
        for suffix, header in fixtures:
            row = rows[suffix]
            name = target_name(suffix)
            body = self.targets(suffix, [name])[name]
            archive = ()
            if suffix in LATER_ARCHIVE_TARGETS:
                archive = tuple(WORLD / f"{unit}.cpp" for unit in BASE.split())
            declaration = (
                rf',\s*path\.join\((?:root|fixtures), "(?:{FIXTURES.as_posix()}/)?{re.escape(header)}"\)'
            )
            omitted, count = re.subn(declaration, "", body)
            self.assertEqual(count, 1, header)
            extra_header = f',\n        path.join(root, "{FIXTURES.as_posix()}/negative_cases.h")'
            extra = re.sub(declaration, lambda match: match[0] + extra_header, body)
            for mutation, changed in (("omitted", omitted), ("extra", extra)):
                with self.subTest(target=suffix, header=header, mutation=mutation):
                    with self.assertRaisesRegex(AssertionError, "add_headerfiles"):
                        self.binary(row, changed, archive)

    def test_later_targets_have_source_closure(self):
        included = self.standalone_graphs()
        self.assertCountEqual(
            [path.relative_to(ROOT) for path in (ROOT / GRAPHS).glob("native_world*.lua")],
            [graph(row[0]) for row in ACTIVE + LATER],
        )
        for row in LATER:
            name = target_name(row[0])
            with self.subTest(target=name):
                inherited = ()
                if row[0] in LATER_ARCHIVE_TARGETS:
                    inherited = tuple(WORLD / f"{unit}.cpp" for unit in BASE.split())
                self.binary(row, self.targets(row[0], [name])[name], inherited)
                if graph(row[0]) not in included:
                    print(f"{name}: source closure checked, pending standalone root include", flush=True)

    def test_legacy_source_discovery_excludes_world(self):
        product = lua(ENGINE / "xmake/graph.lua")
        legacy = self.lua_function(product, "function firstparty(original, plat)")
        delegated = "local function collect_firstparty(" in product
        tools, driver = ("tools", '"vulkan"') if delegated else ("profile().tools", "driver")
        filters = (
            'not file:find("%.gen%.") and not relative:find("/tests/") and not relative:find("/%.scu/") '
            'and not relative:find("^core/egp_world/") '
            'and not relative:find("^modules/text_server_adv/icu_data/") '
            f'and ({tools} or not relative:find("/editor/")) '
            f'and (not platform_shader or platform_shader == {driver}) '
            f'and (not openxr_graphics or openxr_graphics == {driver})'
        )
        insertion = r"\btable\.insert\s*\(\s*result\s*,\s*relative\s*\)"
        if delegated:
            self.assertEqual(" ".join(legacy.split()), "return collect_firstparty(original, plat, profile().tools)")
            collector = self.lua_function(product, "local function collect_firstparty(original, plat, tools, selection)")
            predicate = self.lua_function(product, "local function authored_source(file, relative, tools)")
            parts = re.fullmatch(r"\s*local platform_shader = relative:match\([^\n]+\)\n"
                                     r"\s*local openxr_graphics = relative:match\([^\n]+\)\n"
                                     r"\s*return\s+(.+)", predicate, re.S)
            self.assertIsNotNone(parts, "authored_source must return the actual filter")
            actual = " ".join(parts[1].split())
            world_clause = 'and not relative:find("^core/egp_world/")'
            # Additional core subtrees may be excluded by adjacent AND clauses.
            # The required World exclusion and all other predicates stay exact.
            extra = r'(?: and not relative:find\("\^core/[a-z][a-z0-9_]*/"\))+'
            actual = re.sub(re.escape(world_clause) + extra, world_clause, actual, count=1)
            self.assertEqual(actual, filters)
            guard = r"authored_source\(file, relative, tools\)"
            declarations = ""
        else:
            collector = legacy
            guard = r"(?P<filters>.*?)"
            declarations = (r"\s*local platform_shader = relative:match\([^\n]+\)\n"
                            r"\s*local openxr_graphics = relative:match\([^\n]+\)\n"
                            r'\s*local driver = "vulkan"\n')
        self.assertEqual(len(re.findall(insertion, collector)), 1, "expected one relative source insertion")
        add = re.search(
            r"(?m)^[ \t]+local function add\(pattern\)\n"
            r"\s*for _, file in ipairs\(os\.files\(path\.join\(original, pattern\)\)\) do\n"
            r'\s*local relative = path\.relative\(file, original\):gsub\("\\\\", "/"\)\n'
            + declarations + r"\s*if "
            + guard + r"\s+then\s+" + insertion + r"\s+end\s+end\s+end\b",
            collector,
            re.S,
        )
        self.assertIsNotNone(add, "relative source discovery must insert only through the authored filter")
        if not delegated:
            self.assertEqual(" ".join(add["filters"].split()), filters)

    def lua_function(self, product, signature):
        body = re.search(rf"^{re.escape(signature)}\n(.*?)^end\b", product, re.M | re.S)
        self.assertIsNotNone(body, f"missing Lua function {signature}")
        return body[1]


if __name__ == "__main__":
    unittest.main()
