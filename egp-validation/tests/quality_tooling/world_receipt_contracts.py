"""Reviewed execution contracts for trusted standalone World receipts."""

from types import MappingProxyType
from typing import NamedTuple


class WorldReceiptContract(NamedTuple):
    compile_sources: frozenset[str]
    stdout_lines: tuple[str, ...]
    imports: frozenset[str]


EXACT_CONTRACT_VERSION = 2


_TAGS_PREFAB_PIN = (
    "e16156d2394337f2711afdc584e6c0d8485bd969",
    "606b12812930d93092acff346654cc23a8ff79f1",
    "e1002b81cb30532a1c82578c95a908f4df1e7415",
)
_TAGS_PREFAB_IMPORTS = frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"})

_PAIRED_ORACLE_PIN = (
    "057c321e6221e20d7b5c0dc2ab1304995eb1543f",
    "e20b5e4aa7502d26fb12b62228346c1a8720287a",
    "e1002b81cb30532a1c82578c95a908f4df1e7415",
)

_IMAGE_PIN = (
    "eec8231e0f6192bb121bbb44d51a5e570a39a2c5",
    "e6efa294f14841bb1c16868e32d9b55987feed56",
    "e1002b81cb30532a1c82578c95a908f4df1e7415",
)

_SESSION_DISCARD_PIN = (
    "8dc7ba9183da12f2c2e4b2e16a0d847f87afc8ed",
    "5f0e9ce325174daa85ce0b60cd190cf490e4cabc",
    "e1002b81cb30532a1c82578c95a908f4df1e7415",
)

# Keyed by (target, profile, (root, engine, gde)). Roundtrip-root.md and
# Roundtrip-receipts.md define the source contract. Linux-roundtrip-run.md
# attests the corresponding exact native debug run and archive closure.
REVIEWED_CONTRACTS = MappingProxyType({
    (
        "egp-world-roundtrip",
        "linux-x86_64-debug",
        (
            "3feff39eac7853115a6e4f9e6bd3c7c8dc7d8b63",
            "1db9aa55e2e7a44fa911509a612196d87a6b7cbe",
            "e1002b81cb30532a1c82578c95a908f4df1e7415",
        ),
    ): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/scene_operations.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/physics_pose.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/read_frame.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-validation/tests/native_world/roundtrip.cpp",
        }),
        stdout_lines=(
            "native_world_roundtrip: authoring_snapshot: PASS",
            "native_world_roundtrip: history_reopen: PASS",
            "native_world_roundtrip: physics_pose: PASS",
            "native_world_roundtrip: registry_identity: PASS",
        ),
        imports=frozenset({"libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6"}),
    ),
    # Linux-tags-prefab.md attests these three exact runs and the shared archive.
    ("egp-world-tags", "linux-x86_64-debug", _TAGS_PREFAB_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-engine/core/egp_world/state_delta.cpp",
            "egp-engine/core/egp_world/change_stream.cpp",
            "egp-engine/core/egp_world/change_set.cpp",
            "egp-engine/core/egp_world/query.cpp",
            "egp-validation/tests/native_world/tags.cpp",
        }),
        stdout_lines=(
            "native_world_tags: tag_snapshot: PASS",
            "native_world_tags: tag_lifetime: PASS",
            "native_world_tags: tag_checkpoint: PASS",
            "native_world_tags: tag_delta: PASS",
        ),
        imports=_TAGS_PREFAB_IMPORTS,
    ),
    ("egp-world-prefab", "linux-x86_64-debug", _TAGS_PREFAB_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/prefab_edits.cpp",
            "egp-validation/tests/native_world/prefab.cpp",
        }),
        stdout_lines=(
            "native_world_prefab: prefab_edit: PASS",
            "native_world_prefab: prefab_definition: PASS",
        ),
        imports=_TAGS_PREFAB_IMPORTS,
    ),
    ("egp-world-roundtrip", "linux-x86_64-debug", _TAGS_PREFAB_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/scene_operations.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/physics_pose.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/read_frame.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-validation/tests/native_world/roundtrip.cpp",
        }),
        stdout_lines=(
            "native_world_roundtrip: authoring_snapshot: PASS",
            "native_world_roundtrip: history_reopen: PASS",
            "native_world_roundtrip: physics_pose: PASS",
            "native_world_roundtrip: registry_identity: PASS",
        ),
        imports=_TAGS_PREFAB_IMPORTS,
    ),
    # Linux-references.md attests the six-suite run and its exact archive closure.
    (
        "egp-world-references",
        "linux-x86_64-debug",
        (
            "a036e0784d0922eb9a281c0919a6baf2685e8de3",
            "e20b5e4aa7502d26fb12b62228346c1a8720287a",
            "e1002b81cb30532a1c82578c95a908f4df1e7415",
        ),
    ): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/scene_operations.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/prefab_edits.cpp",
            "egp-engine/core/egp_world/prefab_inspector.cpp",
            "egp-engine/core/egp_world/authoring_reference.cpp",
            "egp-engine/core/egp_world/authoring_availability.cpp",
            "egp-engine/core/egp_world/authoring_selection.cpp",
            "egp-engine/core/egp_world/authoring_publication.cpp",
            "egp-engine/core/egp_world/cell_lifecycle.cpp",
            "egp-engine/core/egp_world/level_transition.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-validation/tests/native_world/references.cpp",
        }),
        stdout_lines=(
            "native_world_references: authoring_reference: PASS",
            "native_world_references: authoring_selection: PASS",
            "native_world_references: authoring_availability: PASS",
            "native_world_references: prefab_reselection: PASS",
            "native_world_references: authoring_ancestry: PASS",
            "native_world_references: authoring_publication: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    # Linux-references.md separately attests the paired inert lifecycle run.
    (
        "egp-world-dedicated-lifecycle",
        "linux-x86_64-debug",
        (
            "a036e0784d0922eb9a281c0919a6baf2685e8de3",
            "e20b5e4aa7502d26fb12b62228346c1a8720287a",
            "e1002b81cb30532a1c82578c95a908f4df1e7415",
        ),
    ): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/dedicated_runtime.cpp",
            "egp-engine/core/egp_world/dedicated_bootstrap.cpp",
            "egp-engine/core/egp_world/standalone.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/world_runtime.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/lifecycle.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-validation/tests/native_world/dedicated_lifecycle.cpp",
        }),
        stdout_lines=(
            "native_world_dedicated_lifecycle: runtime: PASS",
            "native_world_dedicated_lifecycle: bootstrap: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    # Linux-oracle-paired.md records the four extended markers and the measured parity trace.
    ("egp-world-extended", "linux-x86_64-debug", _PAIRED_ORACLE_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/query.cpp",
            "egp-engine/core/egp_world/lifecycle.cpp",
            "egp-validation/tests/native_world/extended.cpp",
        }),
        stdout_lines=(
            "native_world_extended: registry: PASS",
            "native_world_extended: query: PASS",
            "native_world_extended: lifecycle: PASS",
            "native_world_extended: oracle: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    ("egp-world-parity", "linux-x86_64-debug", _PAIRED_ORACLE_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/lifecycle.cpp",
            "egp-validation/tests/native_world/parity.cpp",
        }),
        stdout_lines=(
            "scheduler parity: attached hashes 16180205643963960364 16180205643963960364 16180205643963960364",
            "scheduler parity: reference hashes 15017110087645922692 16180205643963960364 16180205643963960364 "
            "14307358645761527389 11590924823486792927 13603448142472331998 13603448142472331998",
            "native_world_parity: scheduler_parity: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    # Linux-image.md attests both image-pin runs, including the full Systems auxiliary stream.
    ("egp-world-roundtrip", "linux-x86_64-debug", _IMAGE_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/scene_operations.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/physics_pose.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/read_frame.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-validation/tests/native_world/roundtrip.cpp",
        }),
        stdout_lines=(
            "native_world_roundtrip: authoring_snapshot: PASS",
            "native_world_roundtrip: history_reopen: PASS",
            "native_world_roundtrip: physics_pose: PASS",
            "native_world_roundtrip: registry_identity: PASS",
            "native_world_roundtrip: authoring_image: PASS",
            "native_world_roundtrip: authoring_image_conflict: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    ("egp-world-systems", "linux-x86_64-debug", _IMAGE_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/query.cpp",
            "egp-engine/core/egp_world/lifecycle.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/change_set.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/transform.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-validation/tests/native_world/systems.cpp",
        }),
        stdout_lines=(
            "native_world_systems: component: PASS",
            "native_world_systems: delta: PASS",
            "native_world_systems: document: PASS",
            "native_world_systems: fixed_step: PASS",
            "native_world_systems: system: PASS",
            "native_world_systems: transform: PASS",
            "native_world_systems: commit: PASS",
            "native_world_storage: seed the receiving World before restore: PASS",
            "native_world_storage: out-of-order records with smaller child IDs create a complete hierarchy: PASS",
            "native_world_storage: creation events are parent-first and both hierarchy links compose: PASS",
            "native_world_storage: detach a branch with a live descendant: PASS",
            "native_world_storage: detachment preserves both world poses and changes the branch local pose: PASS",
            "native_world_storage: delete the former parent and the descendant: PASS",
            "native_world_storage: deletion and slot reuse leave the saved detached records intact: PASS",
            "native_world_storage: restore the detached snapshot after destroying its source World: PASS",
            "native_world_storage: detached source_hash=3988311692989085766 restored_hash=3988311692989085766",
            "native_world_storage: fresh storage resolves exact stable IDs, links, poses, journal and logical hash: PASS",
            "native_world_storage: neither source handles nor overwritten receiver handles resolve in the restored World: PASS",
            "native_world_storage: seed the deletion and retirement scenario: PASS",
            "native_world_storage: refusing to delete a live parent leaves the whole branch and journal unchanged: PASS",
            "native_world_storage: delete a leaf with a live parent: PASS",
            "native_world_storage: successful deletion removes the parent link and reports the former parent once: PASS",
            "native_world_storage: retired stable ID cannot be reissued in the same epoch: PASS",
            "native_world_storage: restore the same live records into a new epoch: PASS",
            "native_world_storage: equal logical state after restore excludes the old epoch and retired-ID history: PASS",
            "native_world_storage: a new epoch can issue the retired ID without reviving its stale handle: PASS",
            "native_world_systems: storage: PASS",
            "ordering: attached rejected detached reused restored hashes "
            "16180205643963960364 16180205643963960364 14307358645761527389 13057488862120866959 13057488862120866959",
            "native_world_systems: ordering: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    # Linux-session-discard.md attests two distinct runs at the combined session pin.
    ("egp-world-discard", "linux-x86_64-debug", _SESSION_DISCARD_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-validation/tests/native_world/authoring_discard.cpp",
        }),
        stdout_lines=(
            "native_world_authoring_discard: authoring_discard: PASS",
            "native_world_authoring_discard: authoring_discard_rejection: PASS",
            "native_world_authoring_discard: authoring_discard_panel: PASS",
            "native_world_authoring_discard: authoring_budget: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
    ("egp-world-editor-input", "linux-x86_64-debug", _SESSION_DISCARD_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/play_session.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/hierarchy.cpp",
            "egp-engine/core/egp_world/manipulation.cpp",
            "egp-engine/core/egp_world/query.cpp",
            "egp-engine/core/egp_world/change_set.cpp",
            "egp-engine/core/egp_world/transform.cpp",
            "egp-engine/core/egp_world/presentation.cpp",
            "egp-engine/core/egp_world/viewport_selection.cpp",
            "egp-engine/core/egp_world/viewport_controller.cpp",
            "egp-engine/core/egp_world/editor_session.cpp",
            "egp-engine/core/egp_world/multi_edit.cpp",
            "egp-validation/tests/native_world/editor_input.cpp",
        }),
        stdout_lines=(
            "native_world_editor_input: editor_session: PASS",
            "native_world_editor_input: manipulation: PASS",
            "native_world_editor_input: viewport_controller: PASS",
            "native_world_editor_input: frame_delivery: PASS",
            "native_world_editor_input: multi_edit: PASS",
        ),
        imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
    ),
})
