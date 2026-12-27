"""Historical Runtime Tags v2 row candidate, kept outside the active catalog."""

from world_receipt_contracts import WorldReceiptContract


RUNTIME_TAGS_CANDIDATE_KEY = (
    "egp-world-runtime-tags",
    "linux-x86_64-debug",
    (
        "dfaf05c223d5b5f05238797f4f8b0e6eb952879d",
        "12fa4e27c7fc4738065c1a926a4392689a0d32ba",
        "e1002b81cb30532a1c82578c95a908f4df1e7415",
    ),
)

# Tags-catalog-map.md pins the source declaration. Linux-world-341.md reports
# the matching run's compile closure, ordered stdout and imports.
RUNTIME_TAGS_CANDIDATE = WorldReceiptContract(
    compile_sources=frozenset({
        "egp-engine/core/egp_world/type_registry.cpp",
        "egp-engine/core/egp_world/lifecycle.cpp",
        "egp-engine/core/egp_world/component_store.cpp",
        "egp-engine/core/egp_world/component_snapshot.cpp",
        "egp-engine/core/egp_world/fixed_step.cpp",
        "egp-engine/core/egp_world/system_graph.cpp",
        "egp-engine/core/egp_world/tag_snapshot.cpp",
        "egp-engine/core/egp_world/sparse_tags.cpp",
        "egp-engine/core/egp_world/world_runtime.cpp",
        "egp-engine/core/egp_world/checkpoint.cpp",
        "egp-engine/core/egp_world/runtime_restore.cpp",
        "egp-validation/tests/native_world/runtime_tags.cpp",
        "egp-engine/core/egp_world/world.cpp",
        "egp-engine/core/egp_world/scheduler.cpp",
    }),
    stdout_lines=(
        "native_world_runtime_tags: runtime_tag_start: PASS",
        "native_world_runtime_tags: runtime_tag_restore: PASS",
        "native_world_runtime_tags: runtime_tag_capture: PASS",
        "native_world_runtime_tags: runtime_tag_retirement: PASS",
        "native_world_runtime_tags: restored_participant: PASS",
    ),
    imports=frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"}),
)
