"""Compare normalized, trusted Linux standalone World receipts in memory.

See the native World README for source-defined stdout. The run owner normalizes
observed metadata and binds the exact normalized bytes to a trusted identity.
"""

from hashlib import sha256
from types import MappingProxyType

from n0_comparison import REPOSITORIES, json_object, valid_digest
from world_receipt_contracts import EXACT_CONTRACT_VERSION, WorldReceiptContract
from world_receipt_contracts import REVIEWED_CONTRACTS as PRIOR_REVIEWED_CONTRACTS


PROFILE = "linux-x86_64-debug"
STAGES = ("configure", "discovery", "metadata", "build", "run", "imports")
IMPORTS = {"libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6"}
COMPILE_FLAGS = {"-std=c++23", "-fexceptions", "-pthread"}

_COMPACT_WORLD_PIN = (
    "5630242f38d7153ce6eceb4f0e9994ac9d975a66",
    "047cee6f67fe80593cbcee40d75b192a3ecc3c26",
    "e1002b81cb30532a1c82578c95a908f4df1e7415",
)
_COMPACT_WORLD_IMPORTS = frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"})

# W289 supplies three source and output expectations. T294 separately supplies
# transition after W289 stopped before configure; it is not a W289 result.
# Catalog membership alone cannot verify a receipt. The caller must supply trusted
# normalized bytes and an identity matching the expected tuple and byte digest.
REVIEWED_CONTRACTS = MappingProxyType({
    **PRIOR_REVIEWED_CONTRACTS,
    ("egp-world-record", PROFILE, _COMPACT_WORLD_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/document_history.cpp",
            "egp-engine/core/egp_world/field_migration.cpp",
            "egp-engine/core/egp_world/document_migration.cpp",
            "egp-engine/core/egp_world/scene_operations.cpp",
            "egp-engine/core/egp_world/inspector.cpp",
            "egp-engine/core/egp_world/authoring_json_writer.cpp",
            "egp-validation/tests/native_world/authoring_record.cpp",
        }),
        stdout_lines=(
            "native_world_record: authoring_record: PASS",
            "native_world_record: authoring_json_writer: PASS",
        ),
        imports=_COMPACT_WORLD_IMPORTS,
    ),
    ("egp-world-editor-input", PROFILE, _COMPACT_WORLD_PIN): WorldReceiptContract(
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
        imports=_COMPACT_WORLD_IMPORTS,
    ),
    ("egp-world-transition", PROFILE, _COMPACT_WORLD_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/fixed_step.cpp",
            "egp-engine/core/egp_world/system_graph.cpp",
            "egp-engine/core/egp_world/tick_schedule.cpp",
            "egp-engine/core/egp_world/world_runtime.cpp",
            "egp-engine/core/egp_world/lifecycle.cpp",
            "egp-engine/core/egp_world/type_registry.cpp",
            "egp-engine/core/egp_world/component_store.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-engine/core/egp_world/cell_lifecycle.cpp",
            "egp-engine/core/egp_world/level_transition.cpp",
            "egp-engine/core/egp_world/checkpoint.cpp",
            "egp-engine/core/egp_world/tag_snapshot.cpp",
            "egp-engine/core/egp_world/sparse_tags.cpp",
            "egp-engine/core/egp_world/component_snapshot.cpp",
            "egp-engine/core/egp_world/runtime_restore.cpp",
            "egp-validation/tests/native_world/transition.cpp",
        }),
        stdout_lines=(
            "native_world_transition: level_handoff: PASS",
            "native_world_transition: clock_handoff: PASS",
            "native_world_transition: shutdown: PASS",
            "native_world_transition: reservation: PASS",
            "native_world_transition: restored_transfer: PASS",
        ),
        imports=_COMPACT_WORLD_IMPORTS,
    ),
    ("egp-world-scene-roles", PROFILE, _COMPACT_WORLD_PIN): WorldReceiptContract(
        compile_sources=frozenset({
            "egp-engine/core/egp_world/world.cpp",
            "egp-engine/core/egp_world/scheduler.cpp",
            "egp-engine/core/egp_world/documents.cpp",
            "egp-validation/tests/native_world/scene_roles.cpp",
        }),
        stdout_lines=("native_world_scene_roles: scene_role: PASS",),
        imports=_COMPACT_WORLD_IMPORTS,
    ),
})

BASE = ("world.cpp", "scheduler.cpp")
EXTENDED = (*BASE, "type_registry.cpp", "query.cpp", "lifecycle.cpp")
SYSTEMS = (
    *EXTENDED, "component_store.cpp", "change_set.cpp", "documents.cpp",
    "transform.cpp", "fixed_step.cpp", "system_graph.cpp",
)
RUNTIME = (*SYSTEMS, "world_runtime.cpp", "component_snapshot.cpp", "document_history.cpp", "presentation.cpp")
SESSION = (*RUNTIME, "checkpoint.cpp", "standalone.cpp", "tick_schedule.cpp", "play_session.cpp")
# Source-reviewed pins for the later fixture contracts. None keeps the
# legacy inventory available for source checks while the tuple is unreviewed.
SOURCE_PINS = {
    "egp-world-authoring": {
        "root": "71e01eb69eb07941f4f6bbb7fc9e8b85220bdd33",
        "engine": "52d03e83946dfc58449e3bf01a14d7f501929a00",
        "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
    },
    "egp-world-continuity": {
        "root": "2c63babab41577f8d778607ec9882d8429a6ddab",
        "engine": "fe41c69b4007757050d219d0985c63bebe0f8180",
        "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
    },
    "egp-world-transition": {
        "root": "41f249120147ee128ea779375ef95e18465293e9",
        "engine": "fe41c69b4007757050d219d0985c63bebe0f8180",
        "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
    },
    "egp-world-editor-input": None,
    "egp-world-record": None,
    "egp-world-scene-roles": None,
}
EXPLICIT_STDERR = {"egp-world-runtime", "egp-world-session", "egp-world-dedicated", *SOURCE_PINS}
OPTIONAL_LIBM = {"egp-world-dedicated", "egp-world-authoring", "egp-world-transition"}
SOURCES = {
    "egp-world-headless": (*BASE, "main.cpp"),
    "egp-world-extended": (*EXTENDED, "extended.cpp"),
    "egp-world-systems": (*SYSTEMS, "systems.cpp"),
    "egp-world-runtime": (*RUNTIME, "runtime.cpp"),
    "egp-world-session": (*SESSION, "session.cpp"),
    "egp-world-dedicated": (
        "dedicated_main.cpp", "standalone.cpp", "documents.cpp", "world_runtime.cpp",
        *BASE, "fixed_step.cpp", "lifecycle.cpp", "system_graph.cpp", "type_registry.cpp", "component_store.cpp",
    ),
    "egp-world-authoring": (
        "world.cpp", "documents.cpp", "document_history.cpp", "play_session.cpp", "inspector.cpp",
        "cell_lifecycle.cpp", "authoring.cpp",
    ),
    "egp-world-continuity": (
        "world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp",
        "component_store.cpp", "change_set.cpp", "documents.cpp", "transform.cpp",
        "fixed_step.cpp", "system_graph.cpp", "world_runtime.cpp", "component_snapshot.cpp",
        "document_history.cpp", "presentation.cpp", "cell_lifecycle.cpp", "checkpoint.cpp",
        "tick_schedule.cpp", "runtime_restore.cpp", "level_transition.cpp", "inspector.cpp",
        "hierarchy.cpp", "viewport_selection.cpp", "continuity.cpp",
    ),
    "egp-world-transition": (
        "world.cpp", "scheduler.cpp", "fixed_step.cpp", "system_graph.cpp", "tick_schedule.cpp",
        "world_runtime.cpp", "lifecycle.cpp", "type_registry.cpp", "component_store.cpp",
        "documents.cpp", "cell_lifecycle.cpp", "level_transition.cpp", "checkpoint.cpp",
        "component_snapshot.cpp", "runtime_restore.cpp", "transition.cpp",
    ),
    "egp-world-scene-roles": (*BASE, "documents.cpp", "scene_roles.cpp"),
    "egp-world-record": (
        *BASE, "documents.cpp", "document_history.cpp", "field_migration.cpp",
        "document_migration.cpp", "scene_operations.cpp", "inspector.cpp",
        "authoring_json_writer.cpp", "authoring_record.cpp",
    ),
    "egp-world-editor-input": (
        "world.cpp", "documents.cpp", "document_history.cpp", "field_migration.cpp", "document_migration.cpp",
        "play_session.cpp", "inspector.cpp",
        "hierarchy.cpp", "manipulation.cpp", "query.cpp", "change_set.cpp", "transform.cpp",
        "presentation.cpp", "viewport_selection.cpp", "viewport_controller.cpp",
        "editor_session.cpp", "multi_edit.cpp", "editor_input.cpp",
    ),
}
# Systems fixture at 2ce5d91. The detached trace follows storage check eight.
SYSTEMS_STORAGE_CHECKS = (
    "seed the receiving World before restore",
    "out-of-order records with smaller child IDs create a complete hierarchy",
    "creation events are parent-first and both hierarchy links compose",
    "detach a branch with a live descendant",
    "detachment preserves both world poses and changes the branch local pose",
    "delete the former parent and the descendant",
    "deletion and slot reuse leave the saved detached records intact",
    "restore the detached snapshot after destroying its source World",
    "fresh storage resolves exact stable IDs, links, poses, journal and logical hash",
    "neither source handles nor overwritten receiver handles resolve in the restored World",
    "seed the deletion and retirement scenario",
    "refusing to delete a live parent leaves the whole branch and journal unchanged",
    "delete a leaf with a live parent",
    "successful deletion removes the parent link and reports the former parent once",
    "retired stable ID cannot be reissued in the same epoch",
    "restore the same live records into a new epoch",
    "equal logical state after restore excludes the old epoch and retired-ID history",
    "a new epoch can issue the retired ID without reviving its stale handle",
)
SYSTEMS_STORAGE_LINES = [
    f"native_world_storage: {check}: PASS" for check in SYSTEMS_STORAGE_CHECKS
]

OUTPUT = {
    "egp-world-headless": ["native_world: world and scheduler checks passed"],
    "egp-world-extended": [
        f"native_world_extended: {suite}: PASS"
        for suite in ("registry", "query", "lifecycle", "oracle")
    ],
    "egp-world-systems": [
        *(
            f"native_world_systems: {suite}: PASS"
            for suite in ("component", "delta", "document", "fixed_step", "system", "transform", "commit")
        ),
        *SYSTEMS_STORAGE_LINES[:8],
        "native_world_storage: detached source_hash=3988311692989085766 restored_hash=3988311692989085766",
        *SYSTEMS_STORAGE_LINES[8:],
        "native_world_systems: storage: PASS",
        "ordering: attached rejected detached reused restored hashes "
        "16180205643963960364 16180205643963960364 14307358645761527389 "
        "13057488862120866959 13057488862120866959",
        "native_world_systems: ordering: PASS",
    ],
    "egp-world-runtime": [
        f"native_world_runtime: {suite}: PASS"
        for suite in ("runtime", "history", "component_snapshot", "presentation")
    ],
    "egp-world-session": [
        f"native_world_session: {suite}: PASS"
        for suite in ("standalone", "tick", "checkpoint", "frame", "play")
    ],
    "egp-world-dedicated": [
        "egp_dedicated: PASS workers=1,2 ticks=3 events=5 "
        "attached_hash=16180205643963960364 detached_hash=14307358645761527389"
    ],
    "egp-world-authoring": [
        f"native_world_authoring: {suite}: PASS"
        for suite in ('inspector', 'cell', 'play', 'history', 'document')
    ],
    "egp-world-continuity": [
        f"native_world_continuity: {suite}: PASS"
        for suite in ('survival', 'level', 'restore_clock', 'hierarchy', 'viewport')
    ],
    "egp-world-transition": [
        f"native_world_transition: {suite}: PASS"
        for suite in ('level_handoff', 'clock_handoff', 'shutdown', 'reservation')
    ],
    "egp-world-scene-roles": ["native_world_scene_roles: scene_role: PASS"],
    "egp-world-record": [
        "native_world_record: authoring_record: PASS",
        "native_world_record: authoring_json_writer: PASS",
    ],
    "egp-world-editor-input": [
        f"native_world_editor_input: {suite}: PASS"
        for suite in ('editor_session', 'manipulation', 'viewport_controller', 'frame_delivery', 'multi_edit')
    ],
}


def valid_revisions(revisions):
    return (
        isinstance(revisions, dict)
        and revisions.keys() == REPOSITORIES
        and all(valid_digest(value, 40) for value in revisions.values())
    )


def contains_flags(value, required):
    return (
        isinstance(value, list)
        and all(isinstance(flag, str) for flag in value)
        and required <= set(value)
    )


def zero(value):
    return type(value) is int and value == 0


def failure(reason):
    return {"status": "incomplete", "differences": [reason]}


def compare_target(target, revisions, receipt_bytes, identity, *,
                   reuse_revisions=None, contract_version=None):
    """Check one target. A historical tuple requires prior closure review.

    Call for each required target and require fresh for each exact-tuple proof.
    Reuse approval applies only to this target and this profile in the legacy route.
    An explicit version selects reviewed expectations for the exact source tuple.
    It reports a verified receipt only after the supplied identity and evidence checks pass.
    """
    if not isinstance(target, str) or not valid_revisions(revisions):
        return failure("invalid_expectation")
    contract = None
    if contract_version is None:
        if target not in SOURCES:
            return failure("invalid_expectation")
    else:
        if type(contract_version) is not int or contract_version != EXACT_CONTRACT_VERSION:
            return failure("unknown_contract_version")
        if reuse_revisions is not None:
            return failure("historical_reuse_unsupported")
        commit_tuple = (revisions["root"], revisions["engine"], revisions["gde"])
        contract = REVIEWED_CONTRACTS.get((target, PROFILE, commit_tuple))
        if contract is None:
            return failure("source_pin_unreviewed")
    if not isinstance(receipt_bytes, bytes):
        return failure("receipt_missing_or_invalid")
    if not isinstance(identity, dict) or not valid_revisions(identity.get("revisions")):
        return failure("identity_missing_or_invalid")
    if identity.get("profile") != PROFILE:
        return failure("identity_profile_mismatch")
    if identity.get("receipt_sha256") != sha256(receipt_bytes).hexdigest():
        return failure("receipt_digest_mismatch")

    observed_revisions = identity["revisions"]
    fresh = observed_revisions == revisions
    if not fresh and observed_revisions != reuse_revisions:
        return failure("revision_mismatch")

    receipt = json_object(receipt_bytes)
    if receipt is None or type(receipt.get("schema")) is not int or receipt["schema"] != 1:
        return failure("receipt_missing_or_invalid")
    if receipt.get("target") != target or receipt.get("profile") != PROFILE:
        return failure("receipt_target_or_profile_mismatch")
    if receipt.get("state") == "PLAN_ONLY":
        return {"status": "plan_only", "differences": []}
    if receipt.get("state") != "PASS":
        return failure("execution_state_mismatch")

    differences = []
    if contract is None and target in SOURCE_PINS and observed_revisions != SOURCE_PINS[target]:
        differences.append("source_pin_unreviewed")
    if receipt.get("native_world_only") != "1":
        differences.append("standalone_selector_mismatch")
    exits = receipt.get("exits")
    if not isinstance(exits, dict) or any(not zero(exits.get(stage)) for stage in STAGES):
        differences.append("missing_or_failed_stage")
    expected_stdout = OUTPUT[target] if contract is None else list(contract.stdout_lines)
    if receipt.get("stdout_lines") != expected_stdout:
        differences.append("stdout_mismatch")
    if (contract is not None or target in EXPLICIT_STDERR) and receipt.get("stderr_lines") != []:
        differences.append("stderr_missing_or_nonempty")
    expected_sources = set(SOURCES[target]) if contract is None else contract.compile_sources
    allowed_imports = IMPORTS if contract is None else contract.imports
    required_imports = (IMPORTS - {"libm.so.6"}
                        if contract is None and target in OPTIONAL_LIBM else allowed_imports)
    differences.extend(_run_metadata_differences(receipt, expected_sources, allowed_imports, required_imports))
    if differences:
        return {"status": "incomplete", "differences": differences}
    return {"status": "fresh" if fresh else "historical_reuse", "differences": []}


def _run_metadata_differences(receipt, expected_sources, allowed_imports, required_imports):
    differences = []
    if not valid_digest(receipt.get("artifact_sha256"), 64):
        differences.append("artifact_digest_missing_or_invalid")
    if not zero(receipt.get("diagnostics")):
        differences.append("missing_or_nonzero_diagnostics")

    compiles = receipt.get("compile_flags")
    if not isinstance(compiles, dict) or compiles.keys() != expected_sources:
        differences.append("compile_sources_mismatch")
    elif any(
        not contains_flags(flags, COMPILE_FLAGS) or "-fno-exceptions" in flags
        or any(flag.startswith("-std=") and flag != "-std=c++23" for flag in flags)
        for flags in compiles.values()
    ):
        differences.append("compile_flags_mismatch")
    if not contains_flags(receipt.get("link_flags"), {"-pthread"}):
        differences.append("link_flags_mismatch")

    imports = receipt.get("imports")
    if (
        not contains_flags(imports, required_imports)
        or not set(imports) <= allowed_imports
        or len(imports) != len(set(imports))
    ):
        differences.append("imports_mismatch")
    return differences


def compare_d_target(target, revisions, receipt_bytes, identity, *,
                     output_contract_version, reuse_revisions=None):
    """Check trusted exact D output and ordinary metadata without admitting a receipt."""
    from world_d_output import (
        ATTACHED_PREFIX, OUTPUT_CONTRACT_VERSION, PARITY, REFERENCE_PREFIX, compare_d_output,
    )

    if type(output_contract_version) is not int or output_contract_version != OUTPUT_CONTRACT_VERSION:
        return failure("unknown_contract_version")
    if reuse_revisions is not None:
        return failure("historical_reuse_unsupported")
    if type(target) is not str or not valid_revisions(revisions):
        return failure("invalid_expectation")
    if not isinstance(receipt_bytes, bytes):
        return failure("receipt_missing_or_invalid")
    if not isinstance(identity, dict) or not valid_revisions(identity.get("revisions")):
        return failure("identity_missing_or_invalid")
    if identity.get("profile") != PROFILE:
        return failure("identity_profile_mismatch")
    if identity.get("receipt_sha256") != sha256(receipt_bytes).hexdigest():
        return failure("receipt_digest_mismatch")
    if identity["revisions"] != revisions:
        return failure("revision_mismatch")

    receipt = json_object(receipt_bytes)
    if receipt is None or type(receipt.get("schema")) is not int or receipt["schema"] != 1:
        return failure("receipt_missing_or_invalid")
    if receipt.get("target") != target or receipt.get("profile") != PROFILE:
        return failure("receipt_target_or_profile_mismatch")
    if "parity_hashes" in receipt or ("revisions" in receipt and receipt["revisions"] != revisions):
        return failure("conflicting_observation")
    if receipt.get("state") != "PASS":
        return failure("execution_state_mismatch")

    exits = receipt.get("exits")
    verdict = compare_d_output(
        {
            "target": target,
            "profile": receipt["profile"],
            "revisions": identity["revisions"],
            "source_blobs": receipt.get("source_blobs"),
            "stdout_lines": receipt.get("stdout_lines"),
            "stderr_lines": receipt.get("stderr_lines"),
            "run_exit": exits.get("run") if isinstance(exits, dict) else None,
            "diagnostics": receipt.get("diagnostics"),
        },
        contract_version=output_contract_version,
    )
    if verdict["status"] != "output_match":
        return verdict

    differences = []
    if receipt.get("native_world_only") != "1":
        differences.append("standalone_selector_mismatch")
    if not isinstance(exits, dict) or any(not zero(exits.get(stage)) for stage in STAGES):
        differences.append("missing_or_failed_stage")
    expected_sources = {path.rsplit("/", 1)[-1] for path in receipt["source_blobs"] if path.endswith(".cpp")}
    differences.extend(_run_metadata_differences(receipt, expected_sources, IMPORTS, IMPORTS - {"libm.so.6"}))
    if differences:
        return {"status": "incomplete", "differences": differences}

    if target == PARITY:
        attached_line, reference_line, _ = receipt["stdout_lines"]
        verdict["parity_hashes"] = {
            "attached": [int(value) for value in attached_line.removeprefix(ATTACHED_PREFIX).split(" ")],
            "reference": [int(value) for value in reference_line.removeprefix(REFERENCE_PREFIX).split(" ")],
        }
    return verdict
