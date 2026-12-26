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
})
