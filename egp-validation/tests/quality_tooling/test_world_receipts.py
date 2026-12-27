"""Offline controls for the standalone Linux World receipt comparison."""

from hashlib import sha256
import json
from pathlib import Path
import re
import unittest

from world_receipts import compare_target


OLD = {"root": "a" * 40, "engine": "b" * 40, "gde": "c" * 40}
NEW = {"root": "d" * 40, "engine": "e" * 40, "gde": "c" * 40}
EXPECTED = {
    "egp-world-headless": (
        ("world.cpp", "scheduler.cpp", "main.cpp"),
        ["native_world: world and scheduler checks passed"],
    ),
    "egp-world-extended": (
        ("world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp", "extended.cpp"),
        [
            "native_world_extended: registry: PASS",
            "native_world_extended: query: PASS",
            "native_world_extended: lifecycle: PASS",
            "native_world_extended: oracle: PASS",
        ],
    ),
    "egp-world-systems": (
        (
            "world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp",
            "component_store.cpp", "change_set.cpp", "documents.cpp", "transform.cpp",
            "fixed_step.cpp", "system_graph.cpp", "systems.cpp",
        ),
        [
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
            "ordering: attached rejected detached reused restored hashes 16180205643963960364 16180205643963960364 14307358645761527389 13057488862120866959 13057488862120866959",
            "native_world_systems: ordering: PASS",
        ],
    ),
    "egp-world-runtime": (
        (
            "world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp",
            "component_store.cpp", "change_set.cpp", "documents.cpp", "transform.cpp",
            "fixed_step.cpp", "system_graph.cpp", "world_runtime.cpp", "component_snapshot.cpp",
            "document_history.cpp", "presentation.cpp", "runtime.cpp",
        ),
        [
            "native_world_runtime: runtime: PASS",
            "native_world_runtime: history: PASS",
            "native_world_runtime: component_snapshot: PASS",
            "native_world_runtime: presentation: PASS",
        ],
    ),
    "egp-world-session": (
        (
            "world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp",
            "component_store.cpp", "change_set.cpp", "documents.cpp", "transform.cpp",
            "fixed_step.cpp", "system_graph.cpp", "world_runtime.cpp", "component_snapshot.cpp",
            "document_history.cpp", "presentation.cpp", "checkpoint.cpp", "standalone.cpp",
            "tick_schedule.cpp", "play_session.cpp", "session.cpp",
        ),
        [
            "native_world_session: standalone: PASS",
            "native_world_session: tick: PASS",
            "native_world_session: checkpoint: PASS",
            "native_world_session: frame: PASS",
            "native_world_session: play: PASS",
        ],
    ),
    "egp-world-dedicated": (
        (
            "dedicated_main.cpp", "standalone.cpp", "documents.cpp", "world_runtime.cpp",
            "world.cpp", "scheduler.cpp", "fixed_step.cpp", "lifecycle.cpp", "system_graph.cpp",
            "type_registry.cpp", "component_store.cpp",
        ),
        [
            "egp_dedicated: PASS workers=1,2 ticks=3 events=5 "
            "attached_hash=16180205643963960364 detached_hash=14307358645761527389"
        ],
    ),
    "egp-world-authoring": (
        (
            "world.cpp", "documents.cpp", "document_history.cpp", "play_session.cpp",
            "inspector.cpp", "cell_lifecycle.cpp", "authoring.cpp",
        ),
        [
            "native_world_authoring: inspector: PASS",
            "native_world_authoring: cell: PASS",
            "native_world_authoring: play: PASS",
            "native_world_authoring: history: PASS",
            "native_world_authoring: document: PASS",
        ],
    ),
    "egp-world-continuity": (
        (
            "world.cpp", "scheduler.cpp", "type_registry.cpp", "query.cpp", "lifecycle.cpp",
            "component_store.cpp", "change_set.cpp", "documents.cpp", "transform.cpp",
            "fixed_step.cpp", "system_graph.cpp", "world_runtime.cpp", "component_snapshot.cpp",
            "document_history.cpp", "presentation.cpp", "cell_lifecycle.cpp", "checkpoint.cpp",
            "tick_schedule.cpp", "runtime_restore.cpp", "level_transition.cpp", "inspector.cpp",
            "hierarchy.cpp", "viewport_selection.cpp", "continuity.cpp",
        ),
        [
            "native_world_continuity: survival: PASS",
            "native_world_continuity: level: PASS",
            "native_world_continuity: restore_clock: PASS",
            "native_world_continuity: hierarchy: PASS",
            "native_world_continuity: viewport: PASS",
        ],
    ),
    "egp-world-transition": (
        (
            "world.cpp", "scheduler.cpp", "fixed_step.cpp", "system_graph.cpp",
            "tick_schedule.cpp", "world_runtime.cpp", "lifecycle.cpp", "type_registry.cpp",
            "component_store.cpp", "documents.cpp", "cell_lifecycle.cpp", "level_transition.cpp",
            "checkpoint.cpp", "component_snapshot.cpp", "runtime_restore.cpp", "transition.cpp",
        ),
        [
            "native_world_transition: level_handoff: PASS",
            "native_world_transition: clock_handoff: PASS",
            "native_world_transition: shutdown: PASS",
            "native_world_transition: reservation: PASS",
        ],
    ),
    "egp-world-scene-roles": (
        ("world.cpp", "scheduler.cpp", "documents.cpp", "scene_roles.cpp"),
        ["native_world_scene_roles: scene_role: PASS"],
    ),
    "egp-world-record": (
        (
            "world.cpp", "scheduler.cpp", "documents.cpp", "document_history.cpp",
            "field_migration.cpp", "document_migration.cpp", "scene_operations.cpp",
            "inspector.cpp", "authoring_json_writer.cpp", "authoring_record.cpp",
        ),
        [
            "native_world_record: authoring_record: PASS",
            "native_world_record: authoring_json_writer: PASS",
        ],
    ),
    "egp-world-editor-input": (
        (
            "world.cpp", "documents.cpp", "document_history.cpp", "field_migration.cpp",
            "document_migration.cpp", "play_session.cpp",
            "inspector.cpp", "hierarchy.cpp", "manipulation.cpp", "query.cpp", "change_set.cpp",
            "transform.cpp", "presentation.cpp", "viewport_selection.cpp",
            "viewport_controller.cpp", "editor_session.cpp", "multi_edit.cpp", "editor_input.cpp",
        ),
        [
            "native_world_editor_input: editor_session: PASS",
            "native_world_editor_input: manipulation: PASS",
            "native_world_editor_input: viewport_controller: PASS",
            "native_world_editor_input: frame_delivery: PASS",
            "native_world_editor_input: multi_edit: PASS",
        ],
    ),
}


LATER_PINS = {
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

RUNTIME_TARGETS = ("egp-world-runtime", "egp-world-session", "egp-world-dedicated")


def fixture(target="egp-world-extended"):
    sources, stdout = EXPECTED[target]
    receipt = {
        "schema": 1,
        "profile": "linux-x86_64-debug",
        "target": target,
        "state": "PASS",
        "native_world_only": "1",
        "exits": {"configure": 0, "discovery": 0, "metadata": 0, "build": 0, "run": 0, "imports": 0},
        "stdout_lines": stdout.copy(),
        "artifact_sha256": "f" * 64,
        "diagnostics": 0,
        "compile_flags": {
            source: ["-std=c++23", "-fexceptions", "-pthread"] for source in sources
        },
        "link_flags": ["-pthread"],
        "imports": ["libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6"],
    }

    if target in RUNTIME_TARGETS or target in LATER_PINS:
        receipt["stderr_lines"] = []
    if target in ("egp-world-dedicated", "egp-world-authoring", "egp-world-transition"):
        receipt["imports"].remove("libm.so.6")
    return receipt


def bind(receipt, revisions=NEW):
    raw = json.dumps(receipt).encode()
    return raw, {
        "profile": "linux-x86_64-debug",
        "revisions": revisions,
        "receipt_sha256": sha256(raw).hexdigest(),
    }


class WorldReceiptsTest(unittest.TestCase):
    def compare(self, receipt, observed=NEW, *, reuse=None):
        return compare_target(receipt["target"], NEW, *bind(receipt, observed), reuse_revisions=reuse)

    def assert_incomplete(self, receipt, reason, observed=NEW, *, reuse=None):
        result = self.compare(receipt, observed, reuse=reuse)
        self.assertEqual("incomplete", result["status"])
        self.assertIn(reason, result["differences"])

    def test_exact_tuple_and_outputs(self):
        for target in EXPECTED.keys() - LATER_PINS.keys():
            with self.subTest(target=target):
                self.assertEqual("fresh", self.compare(fixture(target))["status"])

    def test_historical_reuse_is_explicit_and_target_scoped(self):
        receipt = fixture()
        self.assert_incomplete(receipt, "revision_mismatch", OLD)
        self.assertEqual("historical_reuse", self.compare(receipt, OLD, reuse=OLD)["status"])
        receipt["stdout_lines"].pop()
        self.assert_incomplete(receipt, "stdout_mismatch", OLD, reuse=OLD)
        raw, identity = bind(fixture(), OLD)
        result = compare_target("egp-world-systems", NEW, raw, identity, reuse_revisions=OLD)
        self.assertEqual("incomplete", result["status"])

    def test_plan_only_cannot_count_as_execution(self):
        receipt = fixture()
        receipt["state"] = "PLAN_ONLY"
        del receipt["stdout_lines"], receipt["artifact_sha256"], receipt["exits"]
        self.assertEqual("plan_only", self.compare(receipt)["status"])

    def test_missing_physical_evidence(self):
        for field, reason in (
            ("stdout_lines", "stdout_mismatch"),
            ("artifact_sha256", "artifact_digest_missing_or_invalid"),
            ("exits", "missing_or_failed_stage"),
            ("diagnostics", "missing_or_nonzero_diagnostics"),
        ):
            with self.subTest(field=field):
                receipt = fixture()
                del receipt[field]
                self.assert_incomplete(receipt, reason)

    def test_failed_or_absent_stage_cannot_pass(self):
        for stage in fixture()["exits"]:
            with self.subTest(stage=stage):
                receipt = fixture()
                del receipt["exits"][stage]
                self.assert_incomplete(receipt, "missing_or_failed_stage")
                receipt["exits"][stage] = 1
                self.assert_incomplete(receipt, "missing_or_failed_stage")
                receipt["exits"][stage] = False
                self.assert_incomplete(receipt, "missing_or_failed_stage")

    def test_incomplete_failed_or_reordered_suite_output(self):
        receipt = fixture()
        original = receipt["stdout_lines"]
        for stdout in (original[:-1], original[::-1], [*original[:-1], "native_world_extended: oracle: FAIL"]):
            with self.subTest(stdout=stdout):
                receipt["stdout_lines"] = stdout
                self.assert_incomplete(receipt, "stdout_mismatch")

    def test_each_systems_line_is_required_exactly_once(self):
        receipt = fixture("egp-world-systems")
        full = receipt["stdout_lines"]
        for index, line in enumerate(full):
            with self.subTest(index=index):
                receipt["stdout_lines"] = full[:index] + full[index + 1:]
                self.assert_incomplete(receipt, "stdout_mismatch")
                receipt["stdout_lines"] = full[:index] + [line] + full[index:]
                self.assert_incomplete(receipt, "stdout_mismatch")
                if line.endswith(": PASS"):
                    receipt["stdout_lines"] = full[:index] + [line[:-4] + "FAIL"] + full[index + 1:]
                    self.assert_incomplete(receipt, "stdout_mismatch")

    def test_systems_rejects_top_level_only_and_bad_traces(self):
        receipt = fixture("egp-world-systems")
        full = receipt["stdout_lines"]
        for stdout in (
            [line for line in full if line.startswith("native_world_systems:")],
            [*full, "native_world_storage: extra check: PASS"],
            [line.replace("restored_hash=3988311692989085766", "restored_hash=0") for line in full],
            [line.replace("14307358645761527389", "14307358645761527388") for line in full],
            [*full[:7], full[8], full[7], *full[9:]],
        ):
            with self.subTest(stdout=stdout):
                receipt["stdout_lines"] = stdout
                self.assert_incomplete(receipt, "stdout_mismatch")

    def test_runtime_targets_require_every_marker_and_empty_stderr(self):
        for target in RUNTIME_TARGETS:
            receipt = fixture(target)
            full = receipt["stdout_lines"]
            for index, line in enumerate(full):
                with self.subTest(target=target, index=index):
                    for stdout in (
                        full[:index] + full[index + 1:],
                        full[:index] + [line] + full[index:],
                        full[:index] + [line.replace("PASS", "FAIL")] + full[index + 1:],
                    ):
                        receipt["stdout_lines"] = stdout
                        self.assert_incomplete(receipt, "stdout_mismatch")
            receipt["stdout_lines"] = full
            del receipt["stderr_lines"]
            self.assert_incomplete(receipt, "stderr_missing_or_nonempty")
            receipt["stderr_lines"] = ["fixture subcheck failed"]
            self.assert_incomplete(receipt, "stderr_missing_or_nonempty")

    def test_runtime_targets_keep_identity_and_dedicated_hashes(self):
        for target, other in zip(RUNTIME_TARGETS, (*RUNTIME_TARGETS[1:], RUNTIME_TARGETS[0])):
            with self.subTest(target=target, other=other):
                raw, identity = bind(fixture(other))
                result = compare_target(target, NEW, raw, identity)
                self.assertEqual(["receipt_target_or_profile_mismatch"], result["differences"])
        receipt = fixture("egp-world-dedicated")
        receipt["stdout_lines"][0] = receipt["stdout_lines"][0].replace("14307358645761527389", "0")
        self.assert_incomplete(receipt, "stdout_mismatch")

    def test_dedicated_imports_allow_optional_libm_only(self):
        receipt = fixture("egp-world-dedicated")
        receipt["imports"].append("libm.so.6")
        self.assertEqual("fresh", self.compare(receipt)["status"])
        receipt["imports"].append("libm.so.6")
        self.assert_incomplete(receipt, "imports_mismatch")
        receipt["imports"].pop()
        receipt["imports"].remove("libgcc_s.so.1")
        self.assert_incomplete(receipt, "imports_mismatch")

    def test_later_source_pins_and_editor_contract(self):
        for target, pin in LATER_PINS.items():
            with self.subTest(target=target):
                receipt = fixture(target)
                revisions = pin or NEW
                verdict = compare_target(target, revisions, *bind(receipt, revisions))
                if pin is None:
                    self.assertEqual(["source_pin_unreviewed"], verdict["differences"])
                else:
                    self.assertEqual("fresh", verdict["status"])
                    wrong_child = {**pin, "engine": "1" * 40}
                    verdict = compare_target(target, wrong_child, *bind(receipt, wrong_child))
                    self.assertEqual(["source_pin_unreviewed"], verdict["differences"])
                    verdict = compare_target(target, NEW, *bind(receipt, pin), reuse_revisions=pin)
                    self.assertEqual("historical_reuse", verdict["status"])

    def test_scene_roles_requires_exact_units_without_admitting_a_pin(self):
        receipt = fixture("egp-world-scene-roles")
        self.assertEqual(["source_pin_unreviewed"], self.compare(receipt)["differences"])
        for source in tuple(receipt["compile_flags"]):
            with self.subTest(source=source):
                flags = receipt["compile_flags"].copy()
                del flags[source]
                self.assertEqual(
                    ["source_pin_unreviewed", "compile_sources_mismatch"],
                    self.compare({**receipt, "compile_flags": flags})["differences"],
                )

    def test_record_requires_writer_and_archive_units_without_admitting_a_pin(self):
        receipt = fixture("egp-world-record")
        self.assertEqual(["source_pin_unreviewed"], self.compare(receipt)["differences"])
        for source in ("authoring_json_writer.cpp", "world.cpp", "scheduler.cpp"):
            with self.subTest(source=source):
                compile_flags = receipt["compile_flags"].copy()
                del compile_flags[source]
                incomplete = {**receipt, "compile_flags": compile_flags}
                self.assertEqual(
                    ["source_pin_unreviewed", "compile_sources_mismatch"],
                    self.compare(incomplete)["differences"],
                )

    def test_editor_input_requires_both_migration_units_without_admitting_a_pin(self):
        receipt = fixture("egp-world-editor-input")
        self.assertEqual(["source_pin_unreviewed"], self.compare(receipt)["differences"])
        for source in ("field_migration.cpp", "document_migration.cpp"):
            with self.subTest(source=source):
                compile_flags = receipt["compile_flags"].copy()
                del compile_flags[source]
                incomplete = {**receipt, "compile_flags": compile_flags}
                self.assertEqual(
                    ["source_pin_unreviewed", "compile_sources_mismatch"],
                    self.compare(incomplete)["differences"],
                )

    def test_later_receipts_reject_wrong_signature_partial_results_and_nonzero_exit(self):
        for target, pin in LATER_PINS.items():
            revisions = pin or NEW
            receipt = fixture(target)
            full = receipt["stdout_lines"]
            for index, line in enumerate(full):
                with self.subTest(target=target, index=index):
                    for stdout in (
                        full[:index] + full[index + 1:],
                        full[:index] + [line] + full[index:],
                        full[:index] + [line.replace("PASS", "FAIL")] + full[index + 1:],
                    ):
                        receipt["stdout_lines"] = stdout
                        verdict = compare_target(target, revisions, *bind(receipt, revisions))
                        self.assertIn("stdout_mismatch", verdict["differences"])
            receipt["stdout_lines"] = full
            receipt["exits"]["run"] = 1
            receipt["stderr_lines"] = ["fixture failed"]
            verdict = compare_target(target, revisions, *bind(receipt, revisions))
            self.assertIn("missing_or_failed_stage", verdict["differences"])
            self.assertIn("stderr_missing_or_nonempty", verdict["differences"])

    def test_bad_flags_and_missing_compile_unit(self):
        for flags in (
            ["-std=c++20", "-fexceptions", "-pthread"],
            ["-std=c++23", "-std=c++20", "-fexceptions", "-pthread"],
            ["-std=c++23", "-fexceptions", "-fno-exceptions", "-pthread"],
            ["-std=c++23", "-pthread"],
            ["-std=c++23", "-fexceptions"],
        ):
            with self.subTest(flags=flags):
                receipt = fixture()
                receipt["compile_flags"]["world.cpp"] = flags
                self.assert_incomplete(receipt, "compile_flags_mismatch")
        receipt = fixture()
        del receipt["compile_flags"]["world.cpp"]
        receipt["link_flags"] = []
        receipt["native_world_only"] = "0"
        for reason in ("compile_sources_mismatch", "link_flags_mismatch", "standalone_selector_mismatch"):
            self.assert_incomplete(receipt, reason)

    def test_import_contamination_and_identity_mismatch(self):
        receipt = fixture()
        receipt["imports"].append("libunexpected.so")
        self.assert_incomplete(receipt, "imports_mismatch")
        raw, identity = bind(fixture())
        for observed_raw, observed_identity, reason in (
            (raw, None, "identity_missing_or_invalid"),
            (raw + b" ", identity, "receipt_digest_mismatch"),
            (raw, {**identity, "profile": "linux-x86_64-release"}, "identity_profile_mismatch"),
            (None, identity, "receipt_missing_or_invalid"),
        ):
            with self.subTest(reason=reason):
                result = compare_target(receipt["target"], NEW, observed_raw, observed_identity)
                self.assertIn(reason, result["differences"])



class NewWorldReceiptSourceTest(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[3]
    WORLD = "egp-engine/core/egp_world/"
    FIXTURES = "egp-validation/tests/native_world/"
    # Checkpoint ownership adds two direct units. The World archive stays unchanged.
    TAG_UNITS = ("tag_snapshot", "sparse_tags")
    TAG_CLOSURES = {
        "session": (32, 32),
        "continuity": (26, 26),
        "transition": (20, 20),
        "mutations": (19, 19),
        "observers": (16, 18),
        "component_switches": (20, 22),
        "roundtrip": (17, 19),
    }
    TABLE_DRIVERS = {"continuity", "transition", "roundtrip", "tags"}
    DIRECT_CHARACTER_HEADERS = {
        "mutations": (20, "scene_operations", ("character_timer",)),
        "component_switches": (
            29, "component_state",
            ("character_replacement", "character_replacement_rejection", "character_replacement_slots"),
        ),
    }
    REFERENCES_TRAILING_CASES = (
        "character_trip", "character_trip_rejection", "character_trip_history",
        "character_arrival", "character_arrival_horizon",
        "character_arrival_marker", "character_arrival_marker_refusal",
    )
    LINKED_GROUPS = {
        "mutations": ("timer", "run_timer_group", ("timer", "character_timer")),
        "component_switches": (
            "switch_store", "run_switch_store_group",
            ("switch_store", "character_replacement", "character_replacement_rejection", "character_replacement_slots"),
        ),
        "references": (
            "cell_link_authoring", "run_link_authoring",
            ("cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
             "cell_timer_contrast", "timed_level", "timed_level_rejection",
             *REFERENCES_TRAILING_CASES),
        ),
        "transition": (
            "cell_tag_dormant", "run_dormant_recovery", ("cell_tag_dormant", "cell_resume_continuity"),
        ),
    }
    RUNTIME_POLICY_TARGETS = {"runtime", "dedicated", "dedicated_lifecycle", "runtime_tags"}
    RESTORED_TAG_UNITS = (
        "documents", "document_history", "behavior_sequence", "behavior_sequence_state", "restored_sequence",
        "cell_lifecycle", "level_transition", "navigation_request", "standalone", "standalone_sequence",
        "sequence_capture", "behavior_player", "hearing", "hearing_feed",
        "standalone_hearing", "restored_hearing",
    )
    RUNTIME_TAGS_EXTRA_HEADERS = (
        "physics_participant", "component_state", "runtime_tag_policy", "tick_schedule",
        "behavior_target", "cell_resume", "cooked_scene", "field_migration", "scene_operations",
        "cell_link_values", "authoring_reference",
    )
    RUNTIME_TAGS_HELPERS = (
        "participant_debt", "sequence_resume", "cell", "standalone_sequence", "behavior_sequence",
        "restored_hearing", "restored_hearing_order",
    )
    DEDICATED_LIFECYCLE_FIXTURES = (
        "dedicated_runtime", "dedicated_bootstrap", "dedicated_tag_success", "dedicated_physics",
        "hearing", "hearing_refusal",
    )
    DEDICATED_LIFECYCLE_HEADERS = (
        "dedicated_runtime", "dedicated_bootstrap", "standalone", "behavior_player", "cooked_scene",
        "document_history", "documents", "field_migration", "world_runtime", "physics_participant",
        "runtime_tag_policy", "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle", "system_graph",
        "type_registry", "component_store", "component_state", "hearing",
    )
    ROUNDTRIP_IMAGE_HEADERS = (
        ("world", "authoring_image.h"),
        ("fixtures", "authoring_image_cases.h"),
        ("fixtures", "authoring_image_conflict_cases.h"),
    )
    EDITOR_COOK_UNITS = (
        "standalone", "behavior_player", "world_runtime", "lifecycle", "type_registry", "component_store",
        "tag_snapshot", "sparse_tags", "system_graph", "fixed_step", "scheduler",
    )
    EDITOR_COOK_EXTRA_HEADERS = (
        "component_state", "cooked_scene", "scene_cook_cache", "editor_cook_selection",
        "scene_export_entry", "scene_player_launch",
        "physics_participant", "runtime_tag_policy",
    )
    EDITOR_COOK_FIXTURES = (
        "editor_cook_cases", "editor_reversed_cases", "editor_cook_fixture",
        "cooked_scene_cases", "cook_cache_prefab_setup", "cook_cache_cases",
        "cook_cache_prefab_cases", "cook_cache_order_cases", "scene_export_entry_cases", "export_launch_cases",
        "authored_player_cases", "play_restart_cases",
    )
    COOK_CHILDREN = (
        ("uncached", "editor_cook_cases"),
        ("setup", "cook_cache_prefab_setup"),
        ("cache", "cook_cache_cases"),
        ("prefab", "cook_cache_prefab_cases"),
        ("order", "cook_cache_order_cases"),
    )
    COOK_DIRECT_HEADERS = ("cook_cache_cases.h", "cook_cache_prefab_cases.h", "cook_cache_order_cases.h")
    TRANSITION_HEADERS = (
        *(("world", f"{name}.h") for name in (
            "world", "scheduler", "fixed_step", "system_graph", "tick_schedule", "world_runtime",
            "physics_participant", "lifecycle", "type_registry", "component_store", "documents",
            "cell_lifecycle", "level_transition", "cell_resume", "document_history", "authoring_reference",
            "cell_link_values", "checkpoint", "runtime_tag_policy",
            "tag_snapshot", "sparse_tags", "component_snapshot", "runtime_restore",
        )),
        ("root", "egp-validation/tests/native_world/restored_transfer_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_recovery_cases.h"),
        ("world", "cell_move.h"),
        ("root", "egp-validation/tests/native_world/cell_move_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_resume_cases.h"),
        ("world", "cell_move_owner.h"),
        ("world", "cell_save_proposal.h"),
        ("world", "cell_move_value.h"),
        ("root", "egp-validation/tests/native_world/cell_move_owner_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_save_proposal_cases.h"),
        ("root", "egp-validation/tests/native_world/proposal_lifetime_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_move_successor_cases.h"),
        ("root", "egp-validation/tests/native_world/successor_proposal_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_pose_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_pose_refusal_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_component_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_component_refusal_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_component_policy_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_component_survivor_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_tag_resume_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_tag_dormant_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_tag_empty_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_resume_continuity_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_link_inputs.h"),
        ("root", "egp-validation/tests/native_world/terrain_transition_cases.h"),
        ("root", "egp-validation/tests/native_world/terrain_resume_cases.h"),
        ("root", "egp-validation/tests/native_world/cell_move_value_cases.h"),
        ("root", "egp-validation/tests/native_world/save_reconstruct_cases.h"),
        ("root", "egp-validation/tests/native_world/save_reconstruct_negative_cases.h"),
        ("root", "egp-validation/tests/native_world/save_duration_cases.h"),
    )
    RECORD_HEADERS = (
        *(("world", f"{name}.h") for name in (
            "documents", "document_history", "field_migration", "document_migration", "scene_operations",
            "inspector", "authoring_json_writer", "lifecycle", "authoring_image", "authoring_record",
            "utility_selection",
        )),
        *(("fixtures", f"{name}.h") for name in (
            "authoring_record_cases", "authoring_json_writer_cases", "authoring_image_cases",
            "authoring_snapshot_cases", "document_migration_cases", "scene_export_cases", "scene_role_cases",
            "scene_role_observation", "scene_role_record_cases", "scene_role_versions_cases",
            "scene_role_writer_cases", "utility_data_cases",
        )),
    )
    DISCARD_HEADERS = (
        ("world", "documents.h"),
        ("world", "document_history.h"),
        ("world", "field_migration.h"),
        ("world", "document_migration.h"),
        ("world", "inspector.h"),
        ("world", "scene_operations.h"),
        ("world", "authoring_image.h"),
        ("world", "authoring_record.h"),
        ("fixtures", "authoring_discard_cases.h"),
        ("fixtures", "authoring_discard_rejection_cases.h"),
        ("fixtures", "authoring_discard_panel_cases.h"),
        ("fixtures", "authoring_budget_cases.h"),
        ("fixtures", "scene_role_history_cases.h"),
        ("fixtures", "scene_role_migration_cases.h"),
        ("fixtures", "scene_role_record_cases.h"),
        ("fixtures", "authoring_image_cases.h"),
        ("fixtures", "authoring_image_conflict_cases.h"),
        ("fixtures", "authoring_snapshot_cases.h"),
        ("fixtures", "document_migration_cases.h"),
    )
    SESSION_SEQUENCE_UNITS = ("behavior_sequence", "behavior_sequence_state", "standalone_sequence")
    SESSION_TIMER_UNITS = ("runtime_restore", "timers", "runtime_timers")
    SESSION_TIMER_HEADERS = (*(f"{unit}.h" for unit in SESSION_TIMER_UNITS), "step_timeline.h")
    SESSION_RECEIVER_UNITS = ("structural_batch", "character_receiver")
    SESSION_RECEIVER_HEADERS = (
        "structural_batch.h", "cell_lifecycle.h", "cell_link_values.h", "cell_resume.h", "level_transition.h",
        "authoring_reference.h", "authoring_availability.h", "authoring_publication.h",
        "persistent_transfer.h", "player_travel.h", "character_receiver.h",
    )
    SESSION_RECEIVER_FIXTURES = (
        "character_receiver_cases.h", "character_receiver_rejection_cases.h", "character_receiver_cycle_cases.h",
    )
    SESSION_FIXTURE_TAIL = (
        "signal_scene_fixture.h", "signal_start_cases.h", "behavior_player_cases.h",
        "behavior_recovery_cases.h", "standalone_player_cases.h", "standalone_player_failure_cases.h",
        "signal_progress_cases.h", "behavior_sequence_cases.h", "sequence_resume_cases.h",
        "standalone_sequence_cases.h", "session_timers_cases.h", "session_timer_cases.h",
        "session_timer_rejection_cases.h", "session_timer_lifetime_cases.h", "session_timer_limit_cases.h",
        "session_timer_rate_cases.h", "session_timer_live_rate_cases.h", "session_timer_tick_input_cases.h",
        "session_timer_rate_limits_cases.h", "session_timer_terminal_cases.h", "session_timer_history_limit_cases.h",
        "session_timer_switch_cases.h", "session_timer_switch_rejection_cases.h",
        "session_timer_switch_rate_cases.h", "session_timer_switch_terminal_cases.h",
        *SESSION_RECEIVER_FIXTURES,
    )
    REFERENCES_TRIP_UNITS = (
        "lifecycle", "system_graph", "world_runtime", "standalone", "runtime_restore",
        "runtime_timers", "structural_batch", "character_receiver", "character_publication",
    )
    REFERENCES_HEADERS = (
        *(("world", f"{name}.h") for name in (
            "documents", "document_history", "scene_operations", "inspector", "prefab_edits",
            "prefab_inspector", "authoring_reference", "authoring_availability", "authoring_selection",
            "authoring_publication", "cell_lifecycle", "level_transition", "cell_resume", "cell_link_values",
            "cell_link", "fixed_step", "timers", "timed_level",
            "type_registry", "component_store", "component_snapshot", "sparse_tags", "tag_snapshot",
            "checkpoint", "persistent_transfer", "player_travel", "player_action",
            "field_migration", "component_state", "world_runtime",
            "runtime_tag_policy", "lifecycle", "system_graph", "authoring_image", "authoring_record",
            "document_migration", "behavior_player", "character_publication", "character_receiver",
            "cooked_scene", "physics_participant", "runtime_restore", "runtime_timers", "standalone",
            "step_timeline", "structural_batch", "tick_schedule", "character_arrival",
        )),
        *(("fixtures", f"{name}.h") for name in (
            "authoring_reference_cases", "authoring_selection_cases", "authoring_availability_cases",
            "cell_cases", "prefab_reselection_cases", "authoring_ancestry_cases",
            "authoring_publication_cases", "resume_publication_cases", "edited_resume_cases",
            "replacement_sibling_cases", "persistent_transfer_fixture", "persistent_transfer_cases",
            "persistent_link_cases", "transfer_abandon_cases", "player_travel_cases", "transition_owner_cases",
            "player_binding_cases", "player_return_cases", "player_chain_cases", "player_action_cases",
            "player_action_lifetime_cases", "player_action_schedule_cases", "player_action_replacement_cases",
            "cell_link_authoring_cases",
            "authoring_epoch_cases", "prefab_inspector_cases",
            "prefab_definition_cases", "scene_role_record_cases", "authoring_image_cases",
            "authoring_snapshot_cases", "document_migration_cases",
            "cell_link_inputs", "cell_link_value_cases", "cell_link_barrier_cases",
            "cell_link_recovery_cases", "cell_link_cycle_cases",
            "cell_timer_contrast_cases", "timed_level_cases", "timed_level_rejection_cases",
            "character_authored_source", "character_role_edit_cases", "character_receiver_cases",
            "character_authored_donor", "character_trip_cases", "character_trip_rejection_cases",
            "character_trip_history_cases", "character_arrival_cases",
            "character_arrival_horizon_setup", "character_arrival_horizon_cases",
            "character_arrival_marker_cases", "character_arrival_marker_refusal_cases",
        )),
    )
    CONTRACTS = {
        "runtime": (
            (
                "world", "scheduler", "type_registry", "query", "lifecycle", "component_store",
                "change_set", "documents", "transform", "fixed_step", "system_graph", "world_runtime",
                "checkpoint", "tag_snapshot", "sparse_tags", "component_snapshot", "document_history",
                "presentation",
            ),
            ("runtime", "history", "component_snapshot", "presentation", "live_participant",
             "terrain_identity", "terrain_checkpoint", "terrain_runtime"),
            (),
        ),
        "dedicated": (
            (
                "standalone", "documents", "world_runtime", "tag_snapshot", "sparse_tags", "world",
                "scheduler", "fixed_step", "lifecycle", "system_graph", "type_registry", "component_store",
            ),
            (),  # The single success line contains measured hashes, not suite markers.
            (),
        ),
        "session": (
            tuple(source.removesuffix(".cpp") for source in EXPECTED["egp-world-session"][0]
                  if source != "session.cpp") + ("inspector", "behavior_player")
            + SESSION_SEQUENCE_UNITS + SESSION_TIMER_UNITS + SESSION_RECEIVER_UNITS,
            ("standalone", "tick", "checkpoint", "frame", "play", "standalone_physics",
             "cooked_scene", "cooked_start", "cooked_generic", "prefab_play_cook", "signal_start",
             "behavior_player", "standalone_player", "signal_progress", "behavior_sequence",
             "sequence_resume", "standalone_sequence", "session_timers"),
            (),
        ),
        "continuity": (
            tuple(source.removesuffix(".cpp") for source in EXPECTED["egp-world-continuity"][0]
                  if source != "continuity.cpp"),
            ("survival", "level", "restore_clock", "hierarchy", "viewport"),
            (),
        ),
        "transition": (
            tuple(source.removesuffix(".cpp") for source in EXPECTED["egp-world-transition"][0]
                  if source != "transition.cpp") + ("cell_move", "authoring_reference"),
            ("level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer",
             "cell_recovery", "cell_move", "cell_resume", "cell_move_owner", "cell_save_proposal",
             "proposal_lifetime", "cell_move_successor", "successor_proposal", "cell_pose", "cell_pose_refusal",
             "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
             "cell_tag_resume", "cell_tag_dormant", "terrain_transition", "terrain_resume", "cell_move_value",
             "save_reconstruct", "save_reconstruct_negative", "save_duration"),
            (),
        ),
        "editor_input": (
            tuple(source.removesuffix(".cpp") for source in EXPECTED["egp-world-editor-input"][0]
                  if source != "editor_input.cpp") + EDITOR_COOK_UNITS,
            ("editor_session", "manipulation", "viewport_controller", "frame_delivery", "multi_edit",
             "scene_role_play", "editor_cook", "export_entry", "export_launch", "authored_player", "play_restart"),
            (),
        ),
        "mutations": (
            (
                "world", "fixed_step", "query", "change_set", "documents",
                "document_history", "inspector", "structural_batch", "timers",
                "change_stream", "state_delta", "checkpoint", "component_snapshot",
                "component_store", "type_registry", "scene_operations",
            ),
            ("structural", "timer", "change_stream", "scene_operation", "scene_role_deletion"),
            (),
        ),
        "observers": (
            (
                "read_frame", "component_store", "type_registry", "fixed_step",
                "checkpoint", "component_snapshot", "system_graph", "world_runtime",
                "lifecycle", "change_stream", "state_delta", "change_set", "query",
            ),
            ("read_frame", "component_validation", "change_stream"),
            ("world", "scheduler"),
        ),
        "component_features": (
            (
                "sparse_tags", "type_registry", "step_timeline", "timers", "fixed_step",
                "component_store", "component_buffer", "field_migration",
            ),
            ("sparse_tag", "timeline", "component_buffer", "field_migration"),
            ("world", "scheduler"),
        ),
        "component_switches": (
            (
                "component_store", "type_registry", "component_snapshot", "checkpoint",
                "structural_batch", "fixed_step", "lifecycle", "system_graph", "world_runtime",
                "documents", "cell_lifecycle", "level_transition", "read_frame", "query",
                "change_set", "state_delta", "change_stream",
            ),
            ("switch_publication", "switch_store", "switch_frame", "switch_stream"),
            ("world", "scheduler"),
        ),

        "authoring_storage": (
            (
                "type_registry", "sparse_tags", "documents", "document_history",
                "field_migration", "document_migration",
            ),
            ("storage_workload", "document_migration"),
            ("world", "scheduler"),
        ),
        "dedicated_lifecycle": (
            (
                "dedicated_runtime", "dedicated_bootstrap", "standalone", "documents", "world_runtime",
                "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle", "system_graph", "type_registry", "component_store",
                "hearing",
            ),
            ("runtime", "bootstrap", "physics", "hearing", "hearing_refusal"),
            ("world", "scheduler"),
        ),
        "roundtrip": (
            (
                "documents", "document_history", "field_migration", "document_migration",
                "scene_operations", "inspector", "physics_pose", "component_store",
                "type_registry", "checkpoint", "component_snapshot", "fixed_step",
                "read_frame", "system_graph",
            ),
            (
                "authoring_snapshot", "history_reopen", "physics_pose", "registry_identity",
                "authoring_image", "authoring_image_conflict",
            ),
            ("world", "scheduler"),
        ),

        "tags": (
            (
                "tag_snapshot", "sparse_tags", "type_registry", "component_store",
                "component_snapshot", "checkpoint", "state_delta", "change_stream",
                "change_set", "query",
            ),
            ("tag_snapshot", "tag_lifetime", "tag_checkpoint", "tag_delta"),
            ("world", "scheduler"),
        ),
        "prefab": (
            ("documents", "document_history", "inspector", "prefab_edits"),
            ("prefab_edit", "prefab_definition"),
            ("world", "scheduler"),
        ),

        "parity": (("lifecycle",), ("scheduler_parity",), ("world", "scheduler")),
        "runtime_tags": (
            (
                "type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
                "system_graph", "tag_snapshot", "sparse_tags", "world_runtime", "checkpoint", "runtime_restore",
            ) + RESTORED_TAG_UNITS,
            (
                "runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement",
                "restored_participant", "restored_sequence", "navigation_request", "sequence_epoch",
                "sequence_sibling", "sequence_reservations", "sequence_capture", "sequence_capture_refusal",
                "behavior_target", "sequence_sharing", "hearing_feed", "hearing_feed_owner",
                "restored_hearing_combined", "terrain_sequence",
                "terrain_sibling", "terrain_bound_sibling", "terrain_restored", "terrain_shared_sequence",
            ),
            ("world", "scheduler"),
        ),
        "authoring_edits": (
            ("documents", "document_history", "inspector", "prefab_edits", "prefab_inspector"),
            ("history_branch", "prefab_inspector"),
            ("world", "scheduler"),
        ),
        "references": (
            (
                "documents", "document_history", "scene_operations", "inspector", "prefab_edits",
                "prefab_inspector", "authoring_reference", "authoring_availability", "authoring_selection",
                "authoring_publication", "cell_lifecycle", "level_transition", "fixed_step", "type_registry", "component_store",
                "component_snapshot", "sparse_tags", "tag_snapshot", "checkpoint", "persistent_transfer",
                "player_travel", "player_action", "cell_link", "timers", "timed_level",
                *REFERENCES_TRIP_UNITS, "character_arrival",
            ),
            (
                "authoring_reference", "authoring_selection", "authoring_availability",
                "prefab_reselection", "authoring_ancestry", "authoring_publication",
                "resume_publication", "edited_resume", "replacement_sibling", "persistent_transfer",
                "player_travel", "transition_owner", "player_binding", "player_return", "player_chain", "player_action",
                "cell_link_authoring", "character_role_edit",
            ),
            ("world", "scheduler"),
        ),
        "discard": (
            ("documents", "document_history", "field_migration", "document_migration", "inspector"),
            (
                "authoring_discard", "authoring_discard_rejection", "authoring_discard_panel",
                "authoring_budget", "scene_role_history", "scene_role_migration",
            ),
            ("world", "scheduler"),
        ),
        "record": (
            (
                "documents", "document_history", "field_migration", "document_migration",
                "scene_operations", "inspector", "authoring_json_writer", "lifecycle",
            ),
            (
                "authoring_record", "authoring_json_writer", "scene_export",
                "scene_role_record", "scene_role_versions", "scene_role_writer",
            ),
            ("world", "scheduler"),
        ),
        "scene_roles": (("documents",), ("scene_role", "scene_role_membership"), ("world", "scheduler")),
    }
    ENTRY = r'path\.join\((world|root|fixtures),\s*"([^"\r\n]+\.cpp)"\)'

    def read(self, relative):
        return (self.ROOT / relative).read_text(encoding="utf-8")

    def driver(self, suffix):
        if suffix == "dedicated":
            return f"{self.WORLD}dedicated_main.cpp"
        stem = {"discard": "authoring_discard", "record": "authoring_record"}.get(suffix, suffix)
        return f"{self.FIXTURES}{stem}.cpp"

    def marker_prefix(self, suffix):
        stem = suffix if suffix == "record" else Path(self.driver(suffix)).stem
        return f"native_world_{stem}: "

    def graph(self, suffix):
        return self.read(f"egp-tools/xmake/native_world_{suffix}.lua")


    def graph_target(self, suffix):
        return self.target(self.graph(suffix), f"egp-world-{suffix.replace('_', '-')}")

    def target(self, graph, name):
        bodies = re.findall(
            rf'^target\("{re.escape(name)}"\)\s*\n(.*?)^target_end\(\)',
            graph,
            re.MULTILINE | re.DOTALL,
        )
        self.assertEqual(len(bodies), 1, name)
        return bodies[0]

    def compiled_paths(self, body):
        # Match actual add_files calls. Existence guards can repeat these paths.
        lists = re.findall(
            rf'^\s*add_files\(\s*({self.ENTRY}(?:\s*,\s*{self.ENTRY})*\s*,?)\s*\)',
            body,
            re.MULTILINE,
        )
        self.assertEqual(len(lists), len(re.findall(r"^\s*add_files\(", body, re.MULTILINE)))
        self.assertTrue(lists)
        roots = {"world": self.WORLD, "root": "", "fixtures": self.FIXTURES}
        return [
            roots[base] + relative
            for entries, *_ in lists
            for base, relative in re.findall(self.ENTRY, entries)
        ]

    def assert_sources(self, suffix, body):
        units, _, inherited = self.CONTRACTS[suffix]
        if suffix in {"dedicated_lifecycle", "roundtrip", "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard", "record", "scene_roles"}:
            self.assertIn(
                f'local fixtures = path.join(root, "{self.FIXTURES.rstrip("/")}")',
                self.graph(suffix),
            )
        self.assertEqual(
            re.findall(r'^\s*add_deps\("([^"]+)"\)', body, re.MULTILINE),
            ["egp-world"] if inherited else [],
        )
        sources = self.compiled_paths(body)
        if suffix in self.TAG_CLOSURES:
            direct, effective = self.TAG_CLOSURES[suffix]
            self.assertEqual(len(sources), direct, "tag-aware direct compile count")
            self.assertEqual(len(sources) + len(inherited), effective, "tag-aware effective compile count")
            tag_position = units.index("checkpoint") + 1 if suffix in {"session", "transition"} else len(units)
            units = (*units[:tag_position], *self.TAG_UNITS, *units[tag_position:])
        expected = [f"{self.WORLD}{unit}.cpp" for unit in units]
        expected.append(self.driver(suffix))
        if suffix == "authoring_storage":
            expected.append(f"{self.FIXTURES}storage_workloads.cpp")
        if suffix in {"references", "discard", "scene_roles"}:
            self.assertCountEqual(sources, expected)
        if suffix in self.DIRECT_CHARACTER_HEADERS:
            count, boundary, fixtures = self.DIRECT_CHARACTER_HEADERS[suffix]
            headers = re.search(r"(?ms)^[ \t]*add_headerfiles\((.*?)\)\s*^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            entry = r'path\.join\((world|root),\s*"([^"\r\n]+\.h)"\)'
            self.assertIsNotNone(re.fullmatch(rf"\s*{entry}(?:\s*,\s*{entry})*\s*", headers[1]))
            declared = re.findall(entry, headers[1])
            self.assertEqual(len(declared), count)
            self.assertEqual(len(set(declared)), count)
            expected_tail = [("world", f"{boundary}.h"),
                             *(("root", f"{self.FIXTURES}{name}_cases.h") for name in fixtures)]
            self.assertEqual(declared[-len(expected_tail):], expected_tail)
        if suffix == "record":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared = re.findall(r'path\.join\((world|fixtures), "([^"]+\.h)"\)', headers[1])
            self.assertEqual(declared, list(self.RECORD_HEADERS))
            for group, header in declared:
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix == "discard":
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            self.assertCountEqual(
                re.findall(r'path\.join\((world|fixtures), "([^"]+\.h)"\)', headers[1]),
                self.DISCARD_HEADERS,
            )
            for group, header in self.DISCARD_HEADERS:
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix == "session":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^[ \t]*add_headerfiles\((.*?)\)\s*^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            entry = r'path\.join\((world|root),\s*"([^"\r\n]+\.h)"\)'
            self.assertIsNotNone(re.fullmatch(rf"\s*{entry}(?:\s*,\s*{entry})*\s*", headers[1]),
                                 "Session header entries must be comma-separated")
            declared_headers = re.findall(entry, headers[1])
            self.assertEqual(len(declared_headers), 84)
            self.assertEqual(len(set(declared_headers)), len(declared_headers))
            player_position = declared_headers.index(("world", "behavior_player.h"))
            expected_sequence_headers = [("world", f"{unit}.h") for unit in self.SESSION_SEQUENCE_UNITS]
            self.assertEqual(declared_headers[player_position + 1:player_position + 4], expected_sequence_headers)
            timer_position = declared_headers.index(("world", "document_migration.h")) + 1
            expected_tail = [("world", header) for header in (*self.SESSION_TIMER_HEADERS, *self.SESSION_RECEIVER_HEADERS)]
            self.assertEqual(declared_headers[timer_position:timer_position + len(expected_tail)], expected_tail)
            for _, header in (*expected_sequence_headers, *expected_tail):
                self.assertTrue((self.ROOT / self.WORLD / header).is_file(), header)
            self.assertEqual(declared_headers[-len(self.SESSION_FIXTURE_TAIL):], [
                ("root", self.FIXTURES + header) for header in self.SESSION_FIXTURE_TAIL
            ])
            for header in self.SESSION_FIXTURE_TAIL:
                self.assertTrue((self.ROOT / self.FIXTURES / header).is_file(), header)
        if suffix == "references":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared_headers = re.findall(r'path\.join\((world|fixtures), "([^"]+\.h)"\)', headers[1])
            self.assertEqual(declared_headers, list(self.REFERENCES_HEADERS))
            for group, header in declared_headers:
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix == "roundtrip":
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            for group, header in self.ROUNDTRIP_IMAGE_HEADERS:
                self.assertEqual(headers[1].count(f'path.join({group}, "{header}")'), 1)
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix == "editor_input":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared_headers = re.findall(r'path\.join\((world|root), "([^"]+\.h)"\)', headers[1])
            expected_headers = [
                *(("world", f"{name}.h") for name in (*units, *self.EDITOR_COOK_EXTRA_HEADERS)),
                *(("root", f"{self.FIXTURES}{name}.h") for name in self.EDITOR_COOK_FIXTURES),
            ]
            self.assertEqual(declared_headers, expected_headers)
            for group, header in declared_headers:
                relative = self.WORLD + header if group == "world" else header
                self.assertTrue((self.ROOT / relative).is_file(), relative)
        if suffix == "dedicated_lifecycle":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared = re.findall(r'path\.join\((world|fixtures), "([^"]+\.h)"\)', headers[1])
            runtime, bootstrap, tag_success, *tail = self.DEDICATED_LIFECYCLE_FIXTURES
            expected_headers = [
                *(("world", f"{name}.h") for name in self.DEDICATED_LIFECYCLE_HEADERS),
                *(("fixtures", f"{name}_cases.h") for name in (runtime, tag_success, bootstrap, *tail)),
            ]
            self.assertEqual(declared, expected_headers)
            for group, header in declared:
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix in {"session", "dedicated", "dedicated_lifecycle"}:
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            behavior = 'path.join(world, "behavior_player.h")'
            self.assertEqual(headers[1].count(behavior), 1)
            self.assertRegex(headers[1], r'path\.join\(world, "standalone\.h"\),\s*' + re.escape(behavior))
            self.assertTrue((self.ROOT / self.WORLD / "behavior_player.h").is_file())
        if suffix == "runtime_tags":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared = re.findall(r'path\.join\((world|fixtures), "([^"]+\.h)"\)', headers[1])
            suites = self.CONTRACTS[suffix][1]
            expected_headers = [
                *(("world", f"{name}.h") for name in (*units, *self.RUNTIME_TAGS_EXTRA_HEADERS)
                  if name != "standalone_hearing"),
                *(("fixtures", f"{name}_cases.h") for name in (*suites, *self.RUNTIME_TAGS_HELPERS)),
            ]
            self.assertCountEqual(declared, expected_headers)
            world_headers = [header for group, header in declared if group == "world"]
            linked_position = world_headers.index("cell_resume.h") + 1
            self.assertEqual(world_headers[linked_position:linked_position + 2],
                             ["cell_link_values.h", "authoring_reference.h"])
            self.assertEqual(world_headers[-4:], [
                "behavior_target.h", "hearing.h", "hearing_feed.h", "restored_hearing.h",
            ])
            self.assertEqual(declared[-14:], [
                ("fixtures", f"{name}_cases.h") for name in (
                    "behavior_target", "sequence_sharing", "standalone_sequence", "behavior_sequence",
                    "hearing_feed", "hearing_feed_owner", "restored_hearing_combined",
                    "restored_hearing", "restored_hearing_order", "terrain_sequence",
                    "terrain_sibling", "terrain_bound_sibling", "terrain_restored", "terrain_shared_sequence",
                )
            ])
            for group, header in declared:
                directory = self.WORLD if group == "world" else self.FIXTURES
                self.assertTrue((self.ROOT / directory / header).is_file(), header)
        if suffix == "runtime":
            self.assertEqual(sources, expected)
            manifest = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(manifest)
            declared = re.findall(r'path\.join\((world|root), "([^"]+\.h)"\)', manifest[1])
            engine_headers = []
            for unit in units:
                if unit == "checkpoint":
                    engine_headers.append(("world", "physics_participant.h"))
                engine_headers.append(("world", f"{unit}.h"))
                if unit == "checkpoint":
                    engine_headers.append(("world", "runtime_tag_policy.h"))
            fixture_headers = [("root", f"{self.FIXTURES}{name}_cases.h")
                               for name in self.CONTRACTS[suffix][1][4:]]
            self.assertEqual(declared, [*engine_headers, *fixture_headers])
            for group, header in declared:
                self.assertTrue((self.ROOT / (self.WORLD + header if group == "world" else header)).is_file())
        if suffix == "transition":
            self.assertEqual(sources, expected)
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            declared_headers = re.findall(r'path\.join\((world|root), "([^"]+\.h)"\)', headers[1])
            self.assertEqual(declared_headers, list(self.TRANSITION_HEADERS))
            for group, header in self.TRANSITION_HEADERS:
                relative = self.WORLD + header if group == "world" else header
                self.assertTrue((self.ROOT / relative).is_file(), relative)
        if inherited:
            archive = self.target(self.read("egp-tools/xmake/native_world.lua"), "egp-world")
            archive_sources = self.compiled_paths(archive)
            expected_archive = [f"{self.WORLD}{unit}.cpp" for unit in inherited]
            if suffix in {"runtime_tags", "dedicated_lifecycle", "references", "record", "component_switches"}:
                self.assertEqual(archive_sources, expected_archive)
            sources.extend(archive_sources)
            expected.extend(expected_archive)
        self.assertCountEqual(sources, expected)
        if suffix in self.RUNTIME_POLICY_TARGETS:
            policy = 'path.join(world, "runtime_tag_policy.h")'
            headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
            self.assertIsNotNone(headers)
            self.assertEqual(headers[1].count(policy), 1, "runtime tag policy header")
            self.assertTrue((self.ROOT / self.WORLD / "runtime_tag_policy.h").is_file())
        for source in sources:
            self.assertTrue((self.ROOT / source).is_file(), source)

    def assert_parity_trace_source(self, header):
        outputs = re.findall(r"(?m)^[ \t]*(std::cout[^;]*;)", header)
        self.assertEqual(outputs, [
            r'''std::cout << "scheduler parity: attached hashes " << serial << ' ' << left << ' ' << right << '\n';''',
            'std::cout << "scheduler parity: reference hashes";',
            "std::cout << ' ' << hash;",
            r"std::cout << '\n';",
        ])
        self.assertRegex(header, r"serial != reference\[1\] \|\| left != reference\[1\] \|\| right != reference\[1\]")
        self.assertIn("for (const auto hash : reference)", header)

    def case_callable(self, target, suite):
        if target in self.LINKED_GROUPS:
            label, wrapper, _ = self.LINKED_GROUPS[target]
            if suite == label:
                return wrapper
        if target == "editor_input":
            if suite == "editor_cook":
                return "run_editor_cook_group"
            if suite == "export_entry":
                return "::run_scene_export_entry_cases"
        return f"::run_{suite}_cases"

    def assert_linked_group(self, target, driver):
        _, wrapper, cases = self.LINKED_GROUPS[target]
        bodies = re.findall(rf"(?ms)^bool {wrapper}\(\) \{{(.*?)^\}}", driver)
        declared_cases = " ".join(f"::run_{case}_cases," for case in cases)
        expected = f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {declared_cases} }};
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
        self.assertEqual([" ".join(body.split()) for body in bodies], [" ".join(expected.split())])

    def assert_editor_cook_group(self, driver):
        bodies = re.findall(r"(?ms)^bool run_editor_cook_group\(\) \{(.*?)^\}", driver)
        calls = [f"const bool {result} = ::run_{child}();" for result, child in self.COOK_CHILDREN]
        outcome = " && ".join(result for result, _ in self.COOK_CHILDREN)
        expected = " ".join([*calls, f"return {outcome};"])
        self.assertEqual([" ".join(body.split()) for body in bodies], [expected])

        includes = re.findall(r'^#include "([^"]+)"$', driver, re.M)
        self.assertIn("editor_cook_cases.h", includes)
        start = includes.index("editor_cook_cases.h")
        self.assertEqual(includes[start:start + 5],
                         ["editor_cook_cases.h", *self.COOK_DIRECT_HEADERS, "scene_export_entry_cases.h"])
        for header in self.COOK_DIRECT_HEADERS:
            self.assertEqual(includes.count(header), 1)
        self.assertNotIn("cook_cache_prefab_setup.h", includes)

    def assert_markers(self, suffix, driver):
        if suffix == "editor_input":
            self.assert_editor_cook_group(driver)
        if suffix in self.LINKED_GROUPS:
            self.assert_linked_group(suffix, driver)
        if suffix == "parity":
            calls = re.findall(r"::run_([a-z_]+)_cases\(\)", driver)
            self.assertEqual(calls, ["scheduler_parity"])
            outputs = re.findall(r"(?m)^[ \t]*(std::cout[^;]*;)", driver)
            self.assertEqual(outputs, [
                r'''std::cout << "native_world_parity: scheduler_parity: " << (passed ? "PASS" : "FAIL") << '\n';''',
                r'''std::cout << "native_world_parity: scheduler_parity: FAIL (unexpected exception)\n";''',
            ])
            self.assertIn("return passed ? EXIT_SUCCESS : EXIT_FAILURE;", driver)
            self.assert_parity_trace_source(self.read(f"{self.FIXTURES}scheduler_parity_cases.h"))
            return ["native_world_parity: scheduler_parity: PASS"]

        if suffix == "dedicated":
            outputs = re.findall(r"(?m)^\s*std::cout[^;]*;", driver)
            self.assertEqual(len(outputs), 1)
            self.assertEqual(" ".join(outputs[0].split()),
                             r'''std::cout << "egp_dedicated: PASS workers=1,2 ticks=3 events=5 attached_hash=" << serial->attached_hash << " detached_hash=" << serial->detached_hash << '\n';''')
            self.assertRegex(driver, r"if \(\*serial != \*parallel\)")
            # Exact numeric stdout belongs to the reviewed native observation.
            return []

        if suffix == "dedicated_lifecycle":
            _, suites, _ = self.CONTRACTS[suffix]
            conditions = (
                "!::run_dedicated_runtime_cases()",
                "!::run_dedicated_bootstrap_cases() || !::run_dedicated_tag_success_cases()",
                "!::run_dedicated_physics_cases()",
                "!::run_hearing_cases()",
                "!::run_hearing_refusal_cases()",
            )
            markers = [f"{self.marker_prefix(suffix)}{suite}: PASS" for suite in suites]
            blocks = []
            for suite, condition, marker in zip(suites, conditions, markers, strict=True):
                prefix = self.marker_prefix(suffix) + suite
                blocks.append(rf'''
                    bool {suite}_passed = false;
                    try {{
                        if ({condition}) {{
                            std::cerr << "{prefix}: FAIL\n";
                        }} else {{
                            std::cout << "{marker}\n";
                            {suite}_passed = true;
                        }}
                    }} catch (...) {{
                        std::cerr << "{prefix}: FAIL (unexpected exception)\n";
                    }}
                ''')
            results = " && ".join(f"{suite}_passed" for suite in suites)
            expected = " ".join(blocks) + f" return {results} ? EXIT_SUCCESS : EXIT_FAILURE;"
            main = re.search(r"(?ms)^int main\(\)\s*\{(.*?)^\}\s*$", driver)
            self.assertIsNotNone(main)
            self.assertEqual(" ".join(main[1].split()), " ".join(expected.split()))
            return markers

        if suffix in self.TABLE_DRIVERS:
            _, suites, _ = self.CONTRACTS[suffix]
            table = re.search(r"(?ms)^constexpr Suite suites\[\] = \{\n(.*?)^\};", driver)
            self.assertIsNotNone(table)
            entries = re.findall(r'(?m)^\s*\{ "([a-z_]+)", ((?:::)?run_[a-z_]+) \},\s*$', table[1])
            self.assertEqual(entries, [(suite, self.case_callable(suffix, suite)) for suite in suites])
            calls = re.findall(r"(?<![\w:])::run_([a-z_]+)_cases\b", driver)
            if suffix in self.LINKED_GROUPS:
                label, _, children = self.LINKED_GROUPS[suffix]
                self.assertEqual(calls, [*children, *(suite for suite in suites if suite != label)])
            else:
                self.assertEqual(calls, list(suites))
            self.assertEqual(len(re.findall(r"\bsuite\.run\(\)", driver)), 1)
            self.assertRegex(driver, r"for \(const Suite &suite : suites\)")
            self.assertIn('result = passed ? "PASS" : "FAIL";', driver)
            self.assertIn('result = "FAIL (unexpected exception)";', driver)
            self.assertIn("all_passed = all_passed && passed;", driver)
            self.assertIn("return all_passed ? 0 : 1;", driver)
            outputs = re.findall(
                r'std::cout\s*<<\s*"([^"\n]+)"\s*<<\s*suite\.name\s*<<\s*": "\s*<<\s*result',
                driver,
            )
            self.assertEqual(outputs, [f"native_world_{suffix}: "])
            if suffix == "transition":
                self.assertEqual(len(table[1].splitlines()), len(entries))
                main = re.search(r"(?ms)^int main\(\)\s*\{(.*?)^\}\s*$", driver)
                self.assertIsNotNone(main)
                expected = r"""
                    bool all_passed = true;
                    for (const Suite &suite : suites) {
                        bool passed = false;
                        const char *result;
                        try {
                            passed = suite.run();
                            result = passed ? "PASS" : "FAIL";
                        } catch (...) {
                            result = "FAIL (unexpected exception)";
                        }
                        std::cout << "native_world_transition: " << suite.name << ": " << result << '\n';
                        all_passed = all_passed && passed;
                    }
                    return all_passed ? 0 : 1;
                """
                self.assertEqual(" ".join(main[1].split()), " ".join(expected.split()))
            return [f"{outputs[0]}{label}: PASS" for label, _ in entries]


        _, suites, _ = self.CONTRACTS[suffix]
        split_stream = suffix in {"editor_input", "scene_roles"}
        stream = r"\(passed\s*\?\s*std::cout\s*:\s*std::cerr\)" if split_stream else r"std::cout"
        prefixes = re.findall(rf'{stream}\s*<<\s*"([^"]+)"\s*<<\s*name\s*<<\s*": "', driver)
        self.assertEqual(prefixes, [self.marker_prefix(suffix)])
        if suffix in {"record", "runtime_tags", "references", "session", "mutations", "component_switches"} or split_stream:
            error_stream = "std::cerr" if split_stream else "std::cout"
            self.assertIn(f'{error_stream} << "{self.marker_prefix(suffix)}" << name << ": FAIL (unexpected exception)',
                          driver)
            self.assertRegex(driver, r'catch \(\.\.\.\)\s*\{[^}]+return false;')
        self.assertIn('passed ? "PASS" : "FAIL"', driver)
        if suffix in {"editor_input", "runtime_tags", "references", "session"}:
            self.assertEqual(driver.count("const bool passed = run_cases();"), 1)
            reporter = driver.split("bool run_link_authoring()", 1)[0] if suffix == "references" else driver
            self.assertEqual(reporter.count("return passed;"), 1)
        if suffix == "session":
            self.assertEqual(re.findall(r"(?m)^[ \t]*(std::cout[^;]*;)", driver), [
                r"""std::cout << "native_world_session: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';""",
                r'''std::cout << "native_world_session: " << name << ": FAIL (unexpected exception)\n";''',
            ])
        actual = re.findall(r'\brun_suite\("([^"]+)",\s*((?:::)?run_[a-z_]+)\)', driver)
        self.assertEqual(actual, [(suite, self.case_callable(suffix, suite)) for suite in suites])
        if split_stream or suffix in {"references", "discard", "record", "runtime_tags", "runtime", "session",
                                      "mutations", "component_switches"}:
            bindings = re.findall(r'const bool (\w+) = run_suite\(', driver)
            self.assertEqual(len(set(bindings)), len(suites))
            condition = re.findall(r'return\s+([\w\s&]+)\s*\?\s*EXIT_SUCCESS\s*:\s*EXIT_FAILURE;', driver)
            self.assertEqual([" ".join(value.split()) for value in condition], [" && ".join(bindings)])
        return [f"{prefixes[0]}{label}: PASS" for label, _ in actual]

    def test_new_targets_exact_compile_paths(self):
        for suffix in self.CONTRACTS:
            with self.subTest(target=suffix):
                self.assert_sources(suffix, self.graph_target(suffix))

    def test_new_targets_exact_ordered_pass_markers(self):
        for suffix, (_, suites, _) in self.CONTRACTS.items():
            with self.subTest(target=suffix):
                driver = self.read(self.driver(suffix))
                self.assertEqual(
                    self.assert_markers(suffix, driver),
                    [f"{self.marker_prefix(suffix)}{suite}: PASS" for suite in suites],
                )

    def test_compile_paths_ignore_load_guards(self):
        body = self.target(self.graph("mutations"), "egp-world-mutations")
        guard = 'on_load(function ()\n    assert(os.isfile(path.join(world, "world.cpp")))\nend)\n'
        self.assert_sources("mutations", body + guard)

    def test_new_targets_reject_missing_duplicate_or_relocated_sources(self):
        for suffix, (units, _, _) in self.CONTRACTS.items():
            body = self.graph_target(suffix)
            entry = f'path.join(world, "{units[0]}.cpp"),'
            self.assertEqual(body.count(entry), 1)
            for replacement in ("", f"{entry}\n{entry}", f'path.join(root, "{units[0]}.cpp"),'):
                with self.subTest(target=suffix, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_sources(suffix, body.replace(entry, replacement, 1))

    def test_runtime_requires_checkpoint_and_fifth_live_participant_result(self):
        body = self.graph_target("runtime")
        checkpoint = 'path.join(world, "checkpoint.cpp"),'
        self.assertEqual(body.count(checkpoint), 1)
        with self.assertRaises(AssertionError):
            self.assert_sources("runtime", body.replace(checkpoint, "", 1))

        driver = self.read(self.driver("runtime"))
        call = 'run_suite("live_participant", ::run_live_participant_cases)'
        binding = f"const bool live_participant_passed = {call};"
        operand = " && live_participant_passed"
        self.assertEqual(driver.count(binding), 1)
        self.assertEqual(driver.count(operand), 1)
        for defect, changed in (
            ("missing case", driver.replace(binding, "", 1)),
            ("duplicate case", driver.replace(binding, f"{binding} {call};", 1)),
            ("missing result", driver.replace(operand, "", 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_markers("runtime", changed)

    def test_terrain_registrations_require_headers_providers_and_ordered_results(self):
        tails = {
            "runtime": ("terrain_identity", "terrain_checkpoint", "terrain_runtime"),
            "transition": ("terrain_transition", "terrain_resume", "cell_move_value",
                           "save_reconstruct", "save_reconstruct_negative", "save_duration"),
            "runtime_tags": ("terrain_sequence", "terrain_sibling", "terrain_bound_sibling", "terrain_restored", "terrain_shared_sequence"),
        }
        for suffix, tail in tails.items():
            driver = self.read(self.driver(suffix))
            self.assert_markers(suffix, driver)
            body = self.graph_target(suffix)
            self.assert_sources(suffix, body)
            header_group = "fixtures" if suffix == "runtime_tags" else "root"
            includes = [f'#include "{name}_cases.h"' for name in tail]
            self.assertEqual(re.findall(r'^#include "([^"]+)"$', driver, re.M)[-len(tail):],
                             [f"{name}_cases.h" for name in tail])
            for name, include in zip(tail, includes, strict=True):
                if suffix == "transition":
                    self.assertEqual(driver.count(include), 1)
                header = f"{name}_cases.h" if header_group == "fixtures" else f"{self.FIXTURES}{name}_cases.h"
                entry = f'path.join({header_group}, "{header}")'
                self.assertEqual(body.count(entry), 1)
                with self.subTest(target=suffix, header=name), self.assertRaises(AssertionError):
                    self.assert_sources(suffix, body.replace(entry, "", 1))
                if suffix == "transition":
                    call = f'{{ "{name}", ::run_{name}_cases }},'
                    mutations = (driver.replace(call, "", 1), driver.replace(call, f"{call}\n{call}", 1))
                else:
                    call = f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);'
                    operand = f"&& {name}_passed"
                    self.assertEqual(driver.count(operand), 1)
                    mutations = (driver.replace(call, "", 1), driver.replace(operand, "", 1))
                self.assertEqual(driver.count(call), 1)
                for changed in mutations:
                    with self.subTest(target=suffix, result=name), self.assertRaises(AssertionError):
                        self.assert_markers(suffix, changed)

        transition = self.graph_target("transition")
        provider = 'path.join(world, "authoring_reference.cpp"),'
        preceding = 'path.join(world, "cell_move.cpp"),'
        self.assertEqual(transition.count(provider), 1)
        reordered = transition.replace(preceding, "MOVE_PROVIDER", 1).replace(provider, preceding, 1)
        for changed in (transition.replace(provider, "", 1), reordered.replace("MOVE_PROVIDER", provider, 1)):
            with self.assertRaises(AssertionError):
                self.assert_sources("transition", changed)

    def test_runtime_tags_shared_sequence_requires_recovery_and_checked_startup(self):
        fixture = self.read(f"{self.FIXTURES}terrain_shared_sequence_cases.h")

        def verify(source):
            bodies = re.findall(r"(?ms)^inline bool run_terrain_shared_sequence_cases\(\) \{(.*?)^\}", source)
            expected = (
                "namespace cases = egp::native_world_test::terrain_shared_sequence_cases; "
                "const bool recovery = cases::exercise(); "
                "const bool startup = cases::checked_startup(); return recovery && startup;"
            )
            self.assertEqual([" ".join(body.split()) for body in bodies], [expected])

        verify(fixture)
        for original, replacement in (
            ("const bool recovery = cases::exercise();", "const bool recovery = true;"),
            ("const bool startup = cases::checked_startup();", "const bool startup = true;"),
            ("return recovery && startup;", "return recovery;"),
        ):
            self.assertEqual(fixture.count(original), 1)
            with self.subTest(removed=original), self.assertRaises(AssertionError):
                verify(fixture.replace(original, replacement, 1))

    def assert_restored_participant_debt(self, fixture):
        include = '#include "participant_debt_cases.h"'
        self.assertEqual(fixture.count(include), 1)
        wrapper = re.findall(r"(?ms)^inline bool run_restored_participant_cases\(\)\s*\{(.*?)^\}", fixture)
        self.assertEqual(len(wrapper), 1)
        self.assertRegex(
            " ".join(wrapper[0].split()),
            r"^const bool (?P<original>\w+) = "
            r"egp::native_world_test::restored_participant_cases::run_original_cases\(\); "
            r"const bool (?P<debt>\w+) = ::run_participant_debt_cases\(\); "
            r"return (?P=original) && (?P=debt);$",
        )

    def test_runtime_tags_keeps_debt_under_restored_participant(self):
        body = self.graph_target("runtime_tags")
        self.assertEqual(body.count('path.join(fixtures, "participant_debt_cases.h")'), 1)
        fixture = self.read(f"{self.FIXTURES}restored_participant_cases.h")
        self.assert_restored_participant_debt(fixture)
        call = "::run_participant_debt_cases()"
        for old, replacement in (
            ('#include "participant_debt_cases.h"', ""),
            (call, "true"),
            (call, f"{call}; {call}"),
            (" && debt_passed", ""),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(old=old, replacement=replacement), self.assertRaises(AssertionError):
                self.assert_restored_participant_debt(fixture.replace(old, replacement, 1))

    def test_session_and_record_require_their_new_cases(self):
        for target, suite in (
            ("session", "standalone_physics"),
            ("session", "cooked_scene"),
            ("session", "cooked_start"),
            ("session", "cooked_generic"),
            ("session", "prefab_play_cook"),
            ("session", "signal_start"),
            ("session", "behavior_player"),
            ("session", "standalone_player"),
            ("session", "signal_progress"),
            ("session", "behavior_sequence"),
            ("session", "sequence_resume"),
            ("session", "standalone_sequence"),
            ("session", "session_timers"),
            ("record", "scene_export"),
        ):
            driver = self.read(self.driver(target))
            call = f'run_suite("{suite}", ::run_{suite}_cases)'
            binding = f"const bool {suite}_passed = {call};"
            operands = re.findall(rf"\s+&&\s+{suite}_passed\b", driver)
            self.assertEqual(len(operands), 1)
            operand = operands[0]
            for old, replacement in ((binding, ""), (binding, f"{binding} {call};"), (operand, "")):
                self.assertEqual(driver.count(old), 1)
                with self.subTest(target=target, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_markers(target, driver.replace(old, replacement, 1))

    def test_session_rejects_reordered_and_shorter_driver_results(self):
        driver = self.read(self.driver("session"))
        bindings = re.findall(r'(?m)^\s*const bool (\w+)_passed = run_suite\([^\n]+\);', driver)
        suites = self.CONTRACTS["session"][1]
        self.assertEqual(bindings, list(suites))
        for left, right in zip(suites[11:-1], suites[12:], strict=True):
            first, second = (f'run_suite("{suite}", ::run_{suite}_cases)' for suite in (left, right))
            self.assertEqual(driver.count(first), 1)
            self.assertEqual(driver.count(second), 1)
            swapped = driver.replace(first, "FIRST_SESSION_SUITE", 1).replace(second, first, 1)
            swapped = swapped.replace("FIRST_SESSION_SUITE", second, 1)
            with self.subTest(swapped=(left, right)), self.assertRaises(AssertionError):
                self.assert_markers("session", swapped)

        for count in (5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17):
            truncated = driver
            for suite in suites[count:]:
                truncated = re.sub(
                    rf'(?m)^\s*const bool {suite}_passed = run_suite\([^\n]+\);', "", truncated
                )
                truncated = re.sub(rf"\s+&&\s+{suite}_passed\b", "", truncated)
            with self.subTest(result_count=count), self.assertRaises(AssertionError):
                self.assert_markers("session", truncated)

    def test_session_timer_reports_failure_and_exception(self):
        driver = self.read(self.driver("session"))
        for old, replacement in (
            ('passed ? "PASS" : "FAIL"', 'passed ? "PASS" : "PASS"'),
            (': FAIL (unexpected exception)', ': PASS'),
            (r"""<< '\n';""", r"""<< ' ';"""),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
        ):
            self.assertEqual(driver.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                self.assert_markers("session", driver.replace(old, replacement, 1))

    def test_historical_session_receipt_requires_explicit_reuse(self):
        target = "egp-world-session"
        receipt = fixture(target)
        self.assertEqual(len(receipt["stdout_lines"]), 5)
        raw, identity = bind(receipt, OLD)
        self.assertEqual(compare_target(target, NEW, raw, identity), {
            "status": "incomplete", "differences": ["revision_mismatch"],
        })
        self.assertEqual(compare_target(target, NEW, raw, identity, reuse_revisions=OLD)["status"],
                         "historical_reuse")

    def test_session_requires_signal_and_player_declarations(self):
        body = self.graph_target("session")
        provider = 'path.join(world, "behavior_player.cpp"),'
        self.assertEqual(body.count(provider), 1)
        with self.assertRaises(AssertionError):
            self.assert_sources("session", body.replace(provider, "", 1))
        for header in self.SESSION_FIXTURE_TAIL:
            entry = f'path.join(root, "{self.FIXTURES}{header}")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=header), self.assertRaises(AssertionError):
                self.assert_sources("session", body.replace(entry, "", 1))
        with self.assertRaises(AssertionError):
            self.assert_sources("session", body.replace(
                'path.join(world, "inspector.cpp"),',
                'path.join(world, "inspector.cpp"), path.join(world, "player_travel.cpp"),',
                1,
            ))

    def test_session_rejects_bad_sequence_timer_and_receiver_providers(self):
        body = self.graph_target("session")
        units = (*self.SESSION_SEQUENCE_UNITS, *self.SESSION_TIMER_UNITS, *self.SESSION_RECEIVER_UNITS)
        entries = [f'path.join(world, "{unit}.cpp"),' for unit in units]
        for entry in entries:
            self.assertEqual(body.count(entry), 1)
            for replacement in ("", f"{entry}\n{entry}"):
                with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_sources("session", body.replace(entry, replacement, 1))
        for first, second in zip(entries[:-1], entries[1:], strict=True):
            swapped = body.replace(first, "FIRST_SEQUENCE_SOURCE", 1).replace(second, first, 1)
            with self.subTest(swapped=(first, second)), self.assertRaises(AssertionError):
                self.assert_sources("session", swapped.replace("FIRST_SEQUENCE_SOURCE", second, 1))
        headers = (*(f"{unit}.h" for unit in self.SESSION_SEQUENCE_UNITS),
                   *self.SESSION_TIMER_HEADERS, *self.SESSION_RECEIVER_HEADERS)
        for header in headers:
            entry = f'path.join(world, "{header}"),'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=header), self.assertRaises(AssertionError):
                self.assert_sources("session", body.replace(entry, "", 1))

    def test_session_rejects_bad_timer_header_order_and_missing_separator(self):
        body = self.graph_target("session")
        fixture_names = (
            "session_timer_terminal_cases.h", "session_timer_history_limit_cases.h", "session_timer_switch_cases.h",
            "session_timer_switch_rejection_cases.h", "session_timer_switch_rate_cases.h",
            "session_timer_switch_terminal_cases.h", *self.SESSION_RECEIVER_FIXTURES,
        )
        fixture_tail = tuple(f'path.join(root, "{self.FIXTURES}{name}")' for name in fixture_names)
        provider_tail = tuple(f'path.join(world, "{name}")' for name in (
            "runtime_timers.h", "step_timeline.h", *self.SESSION_RECEIVER_HEADERS,
        ))
        for first, second in (*zip(provider_tail[:-1], provider_tail[1:], strict=True),
                              *zip(fixture_tail[:-1], fixture_tail[1:], strict=True)):
            self.assertEqual(body.count(first), 1)
            self.assertEqual(body.count(second), 1)
            reordered = body.replace(first, "FIRST_HEADER", 1).replace(second, first, 1)
            with self.subTest(reordered=(first, second)), self.assertRaises(AssertionError):
                self.assert_sources("session", reordered.replace("FIRST_HEADER", second, 1))
        for entry in fixture_tail[:-1]:
            self.assertEqual(body.count(entry + ","), 1)
            with self.subTest(missing_separator=entry), self.assertRaisesRegex(AssertionError, "comma-separated"):
                self.assert_sources("session", body.replace(entry + ",", entry, 1))

    def test_standalone_targets_require_behavior_header(self):
        for target in ("session", "editor_input", "dedicated", "dedicated_lifecycle"):
            body = self.graph_target(target)
            declaration = 'path.join(world, "behavior_player.h"),'
            self.assertEqual(body.count(declaration), 1)
            with self.subTest(target=target), self.assertRaises(AssertionError):
                self.assert_sources(target, body.replace(declaration, "", 1))
            if target in {"dedicated", "dedicated_lifecycle"}:
                self.assertNotIn("behavior_player.cpp", body)

    def test_session_requires_inspector_provider(self):
        body = self.graph_target("session")
        provider = 'path.join(world, "inspector.cpp"),'
        self.assertEqual(body.count(provider), 1)
        for replacement in ("", 'path.join(world, "play_session.cpp"),'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_sources("session", body.replace(provider, replacement, 1))

    def assert_session_cooked_wrapper(self, suite, fixture):
        wrappers = re.findall(
            rf"(?ms)^inline bool run_{suite}_cases\(\)\s*\{{(.*?)^\}}",
            fixture,
        )
        self.assertEqual(len(wrappers), 1)
        body = wrappers[0].strip()
        namespace = f"egp::native_world_test::{suite}_cases"
        if suite == "cooked_scene":
            self.assertEqual(body, f"return {namespace}::run();")
            return

        checks = re.findall(r'if \(!([a-z_]+)\(\)\) \{[^{}]*\breturn false;\s*\}', body)
        self.assertEqual(checks, [
            "check_independent_sessions", "check_destroyed_role", "check_failure_visibility",
        ])
        self.assertEqual(re.findall(r"\breturn (true|false);", body), ["false", "false", "false", "true"])
        self.assertTrue(body.startswith(f"using namespace {namespace};"))
        self.assertTrue(body.endswith("return true;"))

    def test_session_cooked_wrappers_reject_omitted_fixture_checks(self):
        for suite, calls in (
            ("cooked_scene", ("return egp::native_world_test::cooked_scene_cases::run();",)),
            ("cooked_start", (
                "!check_independent_sessions()", "!check_destroyed_role()", "!check_failure_visibility()",
            )),
        ):
            fixture = self.read(f"{self.FIXTURES}{suite}_cases.h")
            self.assert_session_cooked_wrapper(suite, fixture)
            for call in calls:
                self.assertEqual(fixture.count(call), 1)
                with self.subTest(suite=suite, omitted=call), self.assertRaises(AssertionError):
                    self.assert_session_cooked_wrapper(suite, fixture.replace(call, "", 1))

    def test_runtime_tags_requires_restored_results_and_rejects_reordering(self):
        driver = self.read(self.driver("runtime_tags"))
        for result in ("return passed;", "return false;"):
            self.assertEqual(driver.count(result), 1)
            with self.subTest(forced_success=result), self.assertRaises(AssertionError):
                self.assert_markers("runtime_tags", driver.replace(result, "return true;", 1))
        previous = None
        for suite in self.CONTRACTS["runtime_tags"][1][4:]:
            call = f'run_suite("{suite}", ::run_{suite}_cases)'
            binding = f"const bool {suite}_passed = {call};"
            self.assertEqual(driver.count(binding), 1)
            ignored, count = re.subn(rf"\s*&&\s*{suite}_passed\b", "", driver)
            self.assertEqual(count, 1)
            mutations = {
                "omitted": driver.replace(binding, "", 1),
                "duplicated": driver.replace(binding, f"{binding}\n{call};", 1),
                "ignored result": ignored,
            }
            if previous is not None:
                swapped = driver.replace(previous, "PREVIOUS_SUITE", 1).replace(binding, previous, 1)
                mutations["swapped"] = swapped.replace("PREVIOUS_SUITE", binding, 1)
            for defect, changed in mutations.items():
                with self.subTest(suite=suite, defect=defect), self.assertRaises(AssertionError):
                    self.assert_markers("runtime_tags", changed)
            previous = binding

    def test_runtime_tags_rejects_previous_live_driver_shapes(self):
        driver = self.read(self.driver("runtime_tags"))
        for count in (21, 18, 17, 14, 13, 10):
            stale = driver
            for suite in self.CONTRACTS["runtime_tags"][1][count:]:
                binding = f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
                operand = rf"\s*&&\s*{suite}_passed\b"
                self.assertEqual(stale.count(binding), 1)
                stale, removed = re.subn(operand, "", stale.replace(binding, "", 1))
                self.assertEqual(removed, 1)
            with self.subTest(outcomes=count), self.assertRaises(AssertionError):
                self.assert_markers("runtime_tags", stale)

    def test_runtime_tags_sharing_requires_ordered_declaration_and_both_checks(self):
        body = self.graph_target("runtime_tags")
        sharing = 'path.join(fixtures, "sequence_sharing_cases.h"),'
        behavior = 'path.join(fixtures, "behavior_target_cases.h"),'
        self.assertEqual(body.count(sharing), 1)
        self.assertEqual(body.count(behavior), 1)
        swapped = body.replace(behavior, "BEHAVIOR_HEADER", 1).replace(sharing, behavior, 1)
        for changed in (swapped.replace("BEHAVIOR_HEADER", sharing, 1),
                        body.replace(sharing, f"{sharing}\n{sharing}", 1)):
            with self.assertRaises(AssertionError):
                self.assert_sources("runtime_tags", changed)

        fixture = self.read(f"{self.FIXTURES}sequence_sharing_cases.h")
        wrapper = re.search(r"(?ms)^inline bool run_sequence_sharing_cases\(\)\s*\{(.*?)^\}", fixture)
        self.assertIsNotNone(wrapper)
        self.assertEqual(" ".join(wrapper[1].split()),
                         "namespace cases = egp::native_world_test::sequence_sharing_cases; "
                         "return cases::fork_lifetime() && cases::direct_images();")

    def test_runtime_tags_rejects_bad_restored_providers_and_helpers(self):
        body = self.graph_target("runtime_tags")
        entries = [f'path.join(world, "{unit}.cpp"),' for unit in self.RESTORED_TAG_UNITS]
        for entry in entries:
            self.assertEqual(body.count(entry), 1)
            for replacement in ("", f"{entry}\n{entry}"):
                with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_sources("runtime_tags", body.replace(entry, replacement, 1))
        for first, second in zip(entries[:-1], entries[1:], strict=True):
            swapped = body.replace(first, "FIRST_PROVIDER", 1).replace(second, first, 1)
            with self.subTest(swapped=(first, second)), self.assertRaises(AssertionError):
                self.assert_sources("runtime_tags", swapped.replace("FIRST_PROVIDER", second, 1))
        for name in ("sequence_capture", "behavior_target", "hearing", "hearing_feed", "restored_hearing",
                     "cell_link_values", "authoring_reference"):
            entry = f'path.join(world, "{name}.h")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(omitted=name), self.assertRaises(AssertionError):
                self.assert_sources("runtime_tags", body.replace(entry, "", 1))
        for suite in (*self.CONTRACTS["runtime_tags"][1][5:], *self.RUNTIME_TAGS_HELPERS):
            entry = f'path.join(fixtures, "{suite}_cases.h")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(omitted=suite), self.assertRaises(AssertionError):
                self.assert_sources("runtime_tags", body.replace(entry, "", 1))

    def test_scene_roles_rejects_archive_omission_and_bad_failure_stream(self):
        body = self.graph_target("scene_roles")
        dependency = 'add_deps("egp-world")'
        self.assertEqual(body.count(dependency), 1)
        with self.assertRaises(AssertionError):
            self.assert_sources("scene_roles", body.replace(dependency, "", 1))

        driver = self.read(self.driver("scene_roles"))
        for original, replacement in (
            ("(passed ? std::cout : std::cerr)", "std::cout"),
            ('std::cerr << "native_world_scene_roles: "', 'std::cout << "native_world_scene_roles: "'),
            ("return false;", "return true;"),
        ):
            self.assertEqual(driver.count(original), 1)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_markers("scene_roles", driver.replace(original, replacement, 1))

    def test_role_suites_reject_missing_duplicate_or_ignored_results(self):
        for target, suites in (
            ("scene_roles", ("scene_role_membership",)),
            ("record", ("scene_role_record", "scene_role_versions", "scene_role_writer")),
        ):
            driver = self.read(self.driver(target))
            for suite in suites:
                call = f'run_suite("{suite}", ::run_{suite}_cases)'
                binding = f"const bool {suite}_passed = {call};"
                operand = re.findall(rf"\s*&&\s*{suite}_passed\b", driver)
                self.assertEqual(len(operand), 1)
                for old, replacement in ((binding, ""), (binding, f"{binding} {call};"), (operand[0], "")):
                    self.assertEqual(driver.count(old), 1)
                    with self.subTest(target=target, suite=suite, replacement=replacement), self.assertRaises(AssertionError):
                        self.assert_markers(target, driver.replace(old, replacement, 1))

    def test_record_rejects_missing_graph_inputs_and_wrong_driver_output(self):
        body = self.graph_target("record")
        self.assert_sources("record", body)
        for entry in (
            'add_deps("egp-world")',
            'path.join(world, "authoring_json_writer.cpp"),',
            'path.join(world, "lifecycle.cpp"),',
            *(f'path.join({group}, "{header}")' for group, header in self.RECORD_HEADERS),
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(entry=entry), self.assertRaises(AssertionError):
                self.assert_sources("record", body.replace(entry, "", 1))

        lambda_flag = '"/Zc:lambda", '
        self.assertEqual(body.count(lambda_flag), 1)
        with self.assertRaises(AssertionError):
            self.assert_compile_settings(body.replace(lambda_flag, "", 1), binary=True, windows_lambda=True)

        driver = self.read(self.driver("record"))
        old_prefix = '"native_world_record: "'
        wrong_prefix = '"native_world_authoring_record: "'
        self.assertEqual(driver.count(old_prefix), 2)
        for changed in (
            driver.replace(old_prefix, wrong_prefix),
            wrong_prefix.join(driver.rsplit(old_prefix, 1)),
            driver.replace(" && authoring_json_writer_passed", "", 1),
            driver.replace("authoring_record_passed && ", "", 1),
            driver.replace("return false;", "return true;", 1),
        ):
            self.assertNotEqual(changed, driver)
            with self.subTest(driver=changed), self.assertRaises(AssertionError):
                self.assert_markers("record", changed)

    def test_record_writer_requires_the_lifecycle_trial_after_the_writer(self):
        fixture = self.read(f"{self.FIXTURES}authoring_json_writer_cases.h")
        trial = self.read(f"{self.FIXTURES}utility_data_cases.h")
        writer = "const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);"
        lifecycle = "const bool lifecycle = invoke(::run_utility_data_cases);"

        def verify(source):
            self.assertEqual(source.count('#include "utility_data_cases.h"'), 1)
            wrapper = re.search(r"(?ms)^inline bool run_authoring_json_writer_cases\(\)\s*\{(.*?)^\}", source)
            self.assertIsNotNone(wrapper)
            expected = f"""
                std::exception_ptr first;
                const auto invoke = [&first](bool (*run)()) {{
                    try {{
                        return run();
                    }} catch (...) {{
                        if (!first) {{
                            first = std::current_exception();
                        }}
                        return false;
                    }}
                }};
                {writer}
                {lifecycle}
                if (first) {{
                    std::rethrow_exception(first);
                }}
                return writer && lifecycle;
            """
            self.assertEqual(" ".join(wrapper[1].split()), " ".join(expected.split()))

        verify(fixture)
        self.assertRegex(trial, r"Lifecycle graph\(std::move\(rows\)\);\s*const bool started = graph.start\(\);")
        adjacent = rf"{re.escape(writer)}\s+{re.escape(lifecycle)}"
        reordered, count = re.subn(adjacent, f"{lifecycle}\n{writer}", fixture)
        self.assertEqual(count, 1)
        with self.assertRaises(AssertionError):
            verify(reordered)
        for old, replacement in (
            ('#include "utility_data_cases.h"', ""),
            (lifecycle, "const bool lifecycle = true;"),
            ("return writer && lifecycle;", "return writer;"),
            ("std::rethrow_exception(first);", ""),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                verify(fixture.replace(old, replacement, 1))

    def test_discard_rejects_omitted_graph_inputs_and_suites(self):
        body = self.graph_target("discard")
        driver = self.read(self.driver("discard"))
        for entry in (
            'add_deps("egp-world")',
            'path.join(world, "inspector.cpp"),',
            *(f'path.join({group}, "{header}")' for group, header in self.DISCARD_HEADERS),
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(entry=entry), self.assertRaises(AssertionError):
                self.assert_sources("discard", body.replace(entry, "", 1))

        for suite in self.CONTRACTS["discard"][1]:
            call = f'run_suite("{suite}", ::run_{suite}_cases)'
            self.assertEqual(driver.count(call), 1)
            with self.subTest(suite=suite), self.assertRaises(AssertionError):
                self.assert_markers("discard", driver.replace(call, "", 1))

    def test_final_role_mutation_and_migration_calls_and_results_are_required(self):
        for target, suite in (("mutations", "scene_role_deletion"), ("discard", "scene_role_migration")):
            driver = self.read(self.driver(target))
            call = f'run_suite("{suite}", ::run_{suite}_cases)'
            binding = f"const bool {suite}_passed = {call};"
            operand = re.findall(rf"\s*&&\s*{suite}_passed\b", driver)
            self.assertEqual(len(operand), 1)
            for original, replacement in (
                (binding, ""),
                (call, f"{call}; {call}"),
                (binding, binding.replace("= run_suite", "= false && run_suite", 1)),
                (operand[0], ""),
            ):
                self.assertEqual(driver.count(original), 1)
                with self.subTest(target=target, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_markers(target, driver.replace(original, replacement, 1))

    def test_discard_requires_role_history_result(self):
        driver = self.read(self.driver("discard"))
        call = 'run_suite("scene_role_history", ::run_scene_role_history_cases)'
        operand = re.findall(r"\s*&&\s*scene_role_history_passed\b", driver)
        self.assertEqual(len(operand), 1)
        self.assertEqual(driver.count(call), 1)
        for original, replacement in ((call, f"{call}; {call}"), (operand[0], "")):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_markers("discard", driver.replace(original, replacement, 1))

    def test_references_requires_authoring_units_and_archive_dependency(self):
        body = self.graph_target("references")
        self.assert_sources("references", body)
        for entry in (
            'path.join(world, "authoring_reference.cpp"),',
            'path.join(world, "authoring_availability.cpp"),',
            'path.join(world, "authoring_selection.cpp"),',
            'path.join(world, "authoring_publication.cpp"),',
            'path.join(world, "persistent_transfer.cpp"),',
            'path.join(world, "player_travel.cpp"),',
            'path.join(world, "player_action.cpp"),',
            'path.join(world, "cell_link.cpp"),',
            'path.join(world, "timers.cpp"),',
            'path.join(world, "timed_level.cpp"),',
            *(f'path.join(world, "{unit}.cpp"),' for unit in self.REFERENCES_TRIP_UNITS),
            'path.join(world, "character_arrival.cpp"),',
            *(f'path.join({group}, "{header}")' for group, header in self.REFERENCES_HEADERS),
            'add_deps("egp-world")',
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(entry=entry), self.assertRaises(AssertionError):
                self.assert_sources("references", body.replace(entry, "", 1))

    def test_references_rejects_stale_drivers_and_partial_success(self):
        driver = self.read(self.driver("references"))
        stale = driver
        for suite, binding in (
            ("character_role_edit", "character_role_edit_passed"),
            ("cell_link_authoring", "cell_link_authoring_passed"),
            ("player_return", "player_return_passed"),
            ("player_chain", "player_chain_passed"),
            ("player_action", "player_action_passed"),
            ("player_binding", "player_binding_passed"),
            ("player_travel", "player_travel_passed"),
            ("transition_owner", "transition_owner_passed"),
            ("replacement_sibling", "replacement_sibling_passed"),
            ("persistent_transfer", "persistent_transfer_passed"),
            ("resume_publication", "resume_publication_passed"),
            ("edited_resume", "edited_resume_passed"),
            ("authoring_ancestry", "ancestry_passed"),
            ("authoring_publication", "publication_passed"),
        ):
            include = f'#include "{suite}_cases.h"\n'
            call = f'\tconst bool {binding} = run_suite("{suite}", {self.case_callable("references", suite)});\n'
            operand = f"&& {binding}"
            for entry in (include, call, operand):
                self.assertEqual(driver.count(entry), 1)
                stale = stale.replace(entry, "", 1)
            for entry in (call, operand):
                with self.subTest(entry=entry), self.assertRaises(AssertionError):
                    self.assert_markers("references", driver.replace(entry, "", 1))
            if suite in {"character_role_edit", "cell_link_authoring", "player_action", "player_binding",
                         "transition_owner", "persistent_transfer", "edited_resume", "authoring_publication"}:
                with self.subTest(removed_through=suite), self.assertRaises(AssertionError):
                    self.assert_markers("references", stale)

    def test_references_cell_link_result_propagates_failure(self):
        fixture = self.read(f"{self.FIXTURES}cell_link_authoring_cases.h")
        self.assertRegex(
            fixture,
            r"(?m)^inline bool run_cell_link_authoring_cases\(\) \{\s*"
            r"return egp::native_world_test::cell_link_authoring_cases::deferred_selection\(\);\s*\}",
        )
        driver = self.read(self.driver("references"))
        self.assertEqual(self.assert_markers("references", driver)[-2:], [
            "native_world_references: cell_link_authoring: PASS",
            "native_world_references: character_role_edit: PASS",
        ])
        for old, replacement in (
            ("return passed;\n\t} catch", "return true;\n\t} catch"),
            ("return false;", "return true;"),
            ("&& cell_link_authoring_passed", ""),
            (": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
        ):
            self.assertEqual(driver.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                self.assert_markers("references", driver.replace(old, replacement, 1))

    def test_references_rejects_stale_arrival_groups_with_unchanged_outer_results(self):
        driver = self.read(self.driver("references"))
        markers = self.assert_markers("references", driver)
        self.assertEqual(len(markers), 18)
        self.assertEqual(markers[-2:], [
            "native_world_references: cell_link_authoring: PASS",
            "native_world_references: character_role_edit: PASS",
        ])
        outcomes = r'run_suite\("([^"]+)",'
        callbacks = r"::run_([a-z_]+)_cases,"
        self.assertEqual(len(re.findall(callbacks, driver)), 15)
        arrival = self.REFERENCES_TRAILING_CASES[-4:]
        for count, omitted in ((14, arrival[-2:-1]), (14, arrival[-1:]),
                               (13, arrival[-2:]), (11, arrival)):
            stale = driver
            for name in omitted:
                callback = f"::run_{name}_cases,"
                self.assertEqual(stale.count(callback), 1)
                stale = stale.replace(callback, "", 1)
            self.assertEqual(re.findall(outcomes, stale), re.findall(outcomes, driver))
            self.assertEqual(len(re.findall(callbacks, stale)), count)
            with self.subTest(nested=count, omitted=omitted), self.assertRaises(AssertionError):
                self.assert_markers("references", stale)

    def test_linked_groups_require_every_child_and_propagate_failure(self):
        for target, (label, wrapper, children) in self.LINKED_GROUPS.items():
            driver = self.read(self.driver(target))
            self.assert_markers(target, driver)
            for child in children:
                entry = f"::run_{child}_cases,"
                self.assertEqual(driver.count(entry), 1)
                for replacement in ("", f"{entry} {entry}"):
                    with self.subTest(target=target, child=child, replacement=replacement), self.assertRaises(AssertionError):
                        self.assert_markers(target, driver.replace(entry, replacement, 1))
            for left, right in zip(children[:-1], children[1:], strict=True):
                first, second = (f"::run_{child}_cases," for child in (left, right))
                swapped = driver.replace(first, "FIRST_CHILD", 1).replace(second, first, 1)
                with self.subTest(target=target, reordered=(left, right)), self.assertRaises(AssertionError):
                    self.assert_markers(target, swapped.replace("FIRST_CHILD", second, 1))
            suffix = " }," if target in self.TABLE_DRIVERS else ")"
            for original, replacement in (
                ("\n\t\t\t\tpassed = false;", "\n\t\t\t\tpassed = true;"),
                ("std::rethrow_exception(first_exception);", ""),
                ("first_exception = std::current_exception();", "throw;"),
                (wrapper + suffix, f"::run_{label}_cases" + suffix),
            ):
                self.assertEqual(driver.count(original), 1)
                with self.subTest(target=target, original=original), self.assertRaises(AssertionError):
                    self.assert_markers(target, driver.replace(original, replacement, 1))

    def test_direct_character_requires_manifest_tail_and_outer_group_result(self):
        for target, (_, boundary, fixtures) in self.DIRECT_CHARACTER_HEADERS.items():
            graph = self.graph_target(target)
            self.assert_sources(target, graph)
            tail = (f'path.join(world, "{boundary}.h")',
                    *(f'path.join(root, "{self.FIXTURES}{name}_cases.h")' for name in fixtures))
            for entry in tail[1:]:
                self.assertEqual(graph.count(entry), 1)
                omitted, omitted_count = re.subn(r",\s*" + re.escape(entry), "", graph)
                self.assertEqual(omitted_count, 1)
                for changed in (omitted, graph.replace(entry, f"{entry},\n{entry}", 1)):
                    with self.subTest(target=target, entry=entry), self.assertRaises(AssertionError):
                        self.assert_sources(target, changed)
            for first, second in zip(tail[:-1], tail[1:], strict=True):
                self.assertEqual(graph.count(first + ","), 1)
                reordered = graph.replace(first, "FIRST_HEADER", 1).replace(second, first, 1)
                for changed in (reordered.replace("FIRST_HEADER", second, 1),
                                graph.replace(first + ",", first, 1)):
                    with self.subTest(target=target, boundary=first), self.assertRaises(AssertionError):
                        self.assert_sources(target, changed)

            label, wrapper, _ = self.LINKED_GROUPS[target]
            driver = self.read(self.driver(target))
            self.assert_markers(target, driver)
            call = f'run_suite("{label}", {wrapper})'
            operand = f" && {label}_passed"
            self.assertEqual(driver.count(call), 1)
            self.assertEqual(driver.count(operand), 1)
            for old, replacement in ((call, ""), (call, f"{call}; {call}"), (operand, "")):
                with self.subTest(target=target, changed=old), self.assertRaises(AssertionError):
                    self.assert_markers(target, driver.replace(old, replacement, 1))

    def assert_references_nested_transfer_results(self, fixture):
        for suite, diagnostic in (
            ("persistent_link", "required link boundary"),
            ("transfer_abandon", "transfer abandonment"),
        ):
            call = f"::run_{suite}_cases()"
            self.assertEqual(fixture.count(f'#include "{suite}_cases.h"'), 1)
            self.assertEqual(fixture.count(call), 1)
            condition = re.escape(f'if (!check({call}, "{diagnostic}")) {{')
            self.assertRegex(fixture, rf'{condition}\s*return false;\s*\}}')
        self.assertRegex(
            fixture,
            r'inline bool run_persistent_transfer_cases\(\) \{\s*return '
            r'egp::native_world_test::persistent_transfer_cases::selected_root_replacement\(\);\s*\}',
        )

    def test_references_requires_nested_link_and_abandonment_results(self):
        fixture = self.read(f"{self.FIXTURES}persistent_transfer_cases.h")
        self.assert_references_nested_transfer_results(fixture)
        for suite in ("persistent_link", "transfer_abandon"):
            header = self.read(f"{self.FIXTURES}{suite}_cases.h")
            self.assertEqual(re.findall(r"(?m)^inline bool (run_[a-z_]+_cases)\(\)\s*\{", header),
                             [f"run_{suite}_cases"])
            for old, replacement in (
                (f'#include "{suite}_cases.h"', ""),
                (f"::run_{suite}_cases()", "true"),
                (f"if (!check(::run_{suite}_cases()", f"if (check(::run_{suite}_cases()"),
            ):
                self.assertEqual(fixture.count(old), 1)
                with self.subTest(removed=old), self.assertRaises(AssertionError):
                    self.assert_references_nested_transfer_results(fixture.replace(old, replacement, 1))
        returned = "return egp::native_world_test::persistent_transfer_cases::selected_root_replacement();"
        self.assertEqual(fixture.count(returned), 1)
        with self.assertRaises(AssertionError):
            self.assert_references_nested_transfer_results(fixture.replace(returned, "return true;", 1))

    def assert_references_player_action_results(self, fixture):
        for name in ("lifetime", "schedule", "replacement"):
            header = f"player_action_{name}_cases.h"
            self.assertEqual(fixture.count(f'#include "{header}"'), 1)
            self.assertEqual(fixture.count(f"::run_player_action_{name}_cases"), 1)
        self.assertRegex(
            fixture,
            r"const bool handoff = run\(cases::handoff\);\s*"
            r"const bool retired = run\(cases::retired_target\);\s*"
            r"const bool lifetime = run\(::run_player_action_lifetime_cases\);\s*"
            r"const bool schedule = run\(::run_player_action_schedule_cases\);\s*"
            r"const bool replacement = run\(::run_player_action_replacement_cases\);\s*"
            r"return handoff && retired && lifetime && schedule && replacement;",
        )

    def test_references_requires_all_nested_player_action_results(self):
        fixture = self.read(f"{self.FIXTURES}player_action_cases.h")
        self.assert_references_player_action_results(fixture)
        for name in ("lifetime", "schedule", "replacement"):
            suite = f"player_action_{name}"
            header = self.read(f"{self.FIXTURES}{suite}_cases.h")
            self.assertEqual(re.findall(r"(?m)^inline bool (run_[a-z_]+_cases)\(\)\s*\{", header),
                             [f"run_{suite}_cases"])
            for old, replacement in (
                (f'#include "{suite}_cases.h"', ""),
                (f"run(::run_{suite}_cases)", "true"),
                (f" && {name}", ""),
            ):
                self.assertEqual(fixture.count(old), 1)
                with self.subTest(removed=old), self.assertRaises(AssertionError):
                    self.assert_references_player_action_results(fixture.replace(old, replacement, 1))

    def test_references_rejects_wrong_replacement_order_or_dispatch(self):
        fixture = self.read(f"{self.FIXTURES}player_action_cases.h")
        schedule = "const bool schedule = run(::run_player_action_schedule_cases);"
        replacement = "const bool replacement = run(::run_player_action_replacement_cases);"
        self.assertEqual(fixture.count(schedule), 1)
        self.assertEqual(fixture.count(replacement), 1)
        swapped = fixture.replace(schedule, "SCHEDULE_CALL", 1).replace(replacement, schedule, 1)
        for defect, changed in (
            ("reordered", swapped.replace("SCHEDULE_CALL", replacement, 1)),
            ("wrong wrapper", fixture.replace(replacement, replacement.replace("_replacement_cases", "_schedule_cases"), 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_references_player_action_results(changed)

        source = self.read(f"{self.FIXTURES}player_action_replacement_cases.h")
        wrapper = re.search(r"(?ms)^inline bool run_player_action_replacement_cases\(\)\s*\{(.*?)^\}", source)
        self.assertIsNotNone(wrapper)
        exercise = "egp::native_world_test::player_action_replacement_cases::exercise"
        self.assertEqual(" ".join(wrapper[1].split()),
                         f"const bool preserved = {exercise}(false); const bool replaced = {exercise}(true); "
                         "return preserved && replaced;")

    def test_tags_and_prefab_reject_unrelated_target_inputs(self):
        for suffix, unrelated in (("tags", "observers"), ("prefab", "authoring_storage")):
            body = self.graph_target(suffix)
            other_body = self.graph_target(unrelated)
            other_driver = self.read(f"{self.FIXTURES}{unrelated}.cpp")
            with self.subTest(target=suffix), self.assertRaises(AssertionError):
                self.assert_sources(suffix, other_body)
            with self.subTest(target=suffix), self.assertRaises(AssertionError):
                self.assert_markers(suffix, other_driver)
            # Equal compile counts still cannot substitute an unrelated unit.
            source = self.CONTRACTS[suffix][0][0]
            replacement = self.CONTRACTS[unrelated][0][0]
            self.assertNotIn(replacement, self.CONTRACTS[suffix][0])
            changed = body.replace(f'"{source}.cpp"', f'"{replacement}.cpp"', 1)
            self.assertNotEqual(body, changed)
            with self.subTest(target=suffix), self.assertRaises(AssertionError):
                self.assert_sources(suffix, changed)


    def test_tag_targets_reject_stale_and_duplicate_compile_inputs(self):
        for suffix in self.TAG_CLOSURES:
            body = self.graph_target(suffix)
            tag, sparse = (f'path.join(world, "{unit}.cpp"),' for unit in self.TAG_UNITS)
            self.assertEqual(body.count(tag), 1)
            self.assertEqual(body.count(sparse), 1)
            stale = body.replace(tag, "", 1).replace(sparse, "", 1)
            variants = {
                "old_count": stale,
                "missing_tag_snapshot": body.replace(tag, "", 1),
                "missing_sparse_tags": body.replace(sparse, "", 1),
                "duplicate_tag_snapshot": body.replace(tag, f"{tag}\n{tag}", 1),
                "duplicate_sparse_tags": body.replace(sparse, f"{sparse}\n{sparse}", 1),
                "same_count_duplicate_instead_of_sparse": body.replace(sparse, tag, 1),
            }
            for defect, changed in variants.items():
                with self.subTest(target=suffix, defect=defect), self.assertRaises(AssertionError):
                    self.assert_sources(suffix, changed)

    def test_new_targets_reject_missing_duplicate_or_reordered_markers(self):
        for suffix, (_, suites, _) in self.CONTRACTS.items():
            driver = self.read(self.driver(suffix))
            if suffix in {"parity", "dedicated"}:
                continue  # Numeric drivers have separate source controls.
            if suffix == "dedicated_lifecycle":
                runtime = r'std::cout << "native_world_dedicated_lifecycle: runtime: PASS\n";'
                bootstrap = r'std::cout << "native_world_dedicated_lifecycle: bootstrap: PASS\n";'
                physics = r'std::cout << "native_world_dedicated_lifecycle: physics: PASS\n";'
                for entry in (
                    runtime, bootstrap, physics, "::run_dedicated_runtime_cases()", "::run_dedicated_bootstrap_cases()",
                    "::run_dedicated_tag_success_cases()", "::run_dedicated_physics_cases()",
                    "::run_hearing_cases()", "::run_hearing_refusal_cases()",
                ):
                    self.assertEqual(driver.count(entry), 1)
                    before, after = driver.split(entry, 1)
                    for replacement in ("", f"{entry};\n\t{entry}"):
                        with self.subTest(target=suffix, entry=entry), self.assertRaises(AssertionError):
                            self.assert_markers(suffix, before + replacement + after)
                old_driver = driver[:driver.index(runtime) + len(runtime)] + "\n\treturn EXIT_SUCCESS;\n}\n"
                reordered = driver.replace(runtime, "RUNTIME_PASS", 1).replace(bootstrap, runtime, 1)
                reordered = reordered.replace("RUNTIME_PASS", bootstrap, 1)
                for label, changed in (
                    ("old_single_suite", old_driver),
                    ("reordered", reordered),
                    ("ignored_physics", driver.replace(" && physics_passed", "", 1)),
                    ("ignored_hearing", driver.replace(" && hearing_passed", "", 1)),
                    ("ignored_hearing_refusal", driver.replace(" && hearing_refusal_passed", "", 1)),
                    ("swapped_hearing_calls", driver.replace("::run_hearing_cases()", "FIRST_HEARING", 1)
                     .replace("::run_hearing_refusal_cases()", "::run_hearing_cases()", 1)
                     .replace("FIRST_HEARING", "::run_hearing_refusal_cases()", 1)),
                    ("pass_to_stderr", driver.replace(
                        'std::cout << "native_world_dedicated_lifecycle: hearing: PASS',
                        'std::cerr << "native_world_dedicated_lifecycle: hearing: PASS', 1)),
                    ("fail_to_stdout", driver.replace(
                        'std::cerr << "native_world_dedicated_lifecycle: hearing_refusal: FAIL',
                        'std::cout << "native_world_dedicated_lifecycle: hearing_refusal: FAIL', 1)),
                    ("exception_to_stdout", driver.replace(
                        'std::cerr << "native_world_dedicated_lifecycle: hearing: FAIL (unexpected exception)',
                        'std::cout << "native_world_dedicated_lifecycle: hearing: FAIL (unexpected exception)', 1)),
                    ("missing_physics_result", driver.replace("physics_passed = true;", "", 1)),
                    ("missing_bootstrap", driver.replace("!::run_dedicated_bootstrap_cases() || ", "", 1)),
                    ("missing_tag_success", driver.replace(" || !::run_dedicated_tag_success_cases()", "", 1)),
                    ("wrong_operator", driver.replace(" || !::run_dedicated_tag_success_cases()",
                                                     " && !::run_dedicated_tag_success_cases()", 1)),
                ):
                    self.assertNotEqual(changed, driver)
                    with self.subTest(target=suffix, defect=label), self.assertRaises(AssertionError):
                        self.assert_markers(suffix, changed)
                continue

            if suffix in self.TABLE_DRIVERS:
                first, second = (f'{{ "{name}", ::run_{name}_cases }},' for name in suites[:2])
            else:
                first, second = (f'run_suite("{name}", {self.case_callable(suffix, name)})'
                                 for name in suites[:2])
            self.assertEqual(driver.count(first), 1)
            self.assertEqual(driver.count(second), 1)
            reordered = driver.replace(first, "FIRST_SUITE", 1).replace(second, first, 1).replace("FIRST_SUITE", second, 1)
            for label, changed in (
                ("missing", driver.replace(first, "", 1)),
                ("duplicate", driver.replace(first, f"{first};\n{first}", 1)),
                ("reordered", reordered),
            ):
                with self.subTest(target=suffix, defect=label), self.assertRaises(AssertionError):
                    self.assert_markers(suffix, changed)


    def test_dedicated_lifecycle_requires_hearing_manifest_entries(self):
        body = self.graph_target("dedicated_lifecycle")
        for entry in (
            'path.join(world, "hearing.cpp")',
            'path.join(world, "hearing.h")',
            'path.join(fixtures, "hearing_cases.h")',
            'path.join(fixtures, "hearing_refusal_cases.h")',
            'add_deps("egp-world")',
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(omitted=entry), self.assertRaises(AssertionError):
                self.assert_sources("dedicated_lifecycle", body.replace(entry, "", 1))

    def test_measured_output_contracts_reject_missing_status_and_moved_values(self):
        for suffix, old, replacement in (
            ("parity", '"native_world_parity: scheduler_parity: "', '"native_world_parity: "'),
            ("dedicated", "serial->attached_hash", "serial->detached_hash"),
        ):
            driver = self.read(self.driver(suffix))
            self.assertEqual(driver.count(old), 1)
            with self.subTest(target=suffix), self.assertRaises(AssertionError):
                self.assert_markers(suffix, driver.replace(old, replacement, 1))
        header = self.read(f"{self.FIXTURES}scheduler_parity_cases.h")
        for old in (
            '"scheduler parity: attached hashes "',
            "<< serial",
            '"scheduler parity: reference hashes"',
            "for (const auto hash : reference)",
            "left != reference[1]",
        ):
            self.assertEqual(header.count(old), 1)
            with self.subTest(trace=old), self.assertRaises(AssertionError):
                self.assert_parity_trace_source(header.replace(old, "", 1))

    def test_runtime_policy_header_is_required_exactly_once(self):
        entry = 'path.join(world, "runtime_tag_policy.h"),'
        for suffix in sorted(self.RUNTIME_POLICY_TARGETS):
            body = self.graph_target(suffix)
            self.assertEqual(body.count(entry), 1)
            for replacement in ("", f"{entry}\n{entry}"):
                with self.subTest(target=suffix, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_sources(suffix, body.replace(entry, replacement, 1))

    def assert_compile_settings(self, body, *, binary, windows_lambda=False):
        windows_flags = '"/Zc:preprocessor", '
        if windows_lambda:
            windows_flags += '"/Zc:lambda", '
        windows_flags += '"/permissive-", "/utf-8", {tools = "cl"}'
        declarations = {
            "set_default": ["false"],
            "set_languages": ['"cxx23"'],
            "set_exceptions": ['"cxx"'],
            "add_cxxflags": [
                '"-pthread"',
                windows_flags,
            ],
            "set_runtimes": ['is_mode("debug") and "MDd" or "MD"'],
            "add_ldflags": ['"-pthread"'] if binary else [],
        }
        for name, expected in declarations.items():
            actual = re.findall(rf"^\s*{name}\(([^\n]*)\)\s*$", body, re.MULTILINE)
            self.assertEqual(actual, expected, name)

    def test_archive_targets_and_archive_compile_settings(self):
        archive_graph = self.read("egp-tools/xmake/native_world.lua")
        archive = self.target(archive_graph, "egp-world")
        self.assertRegex(archive, r"(?m)^\s*world_target\(\)$")
        helper = re.search(r"(?ms)^local function world_target\(\)\n(.*?)^end$", archive_graph)
        self.assertIsNotNone(helper)
        self.assert_compile_settings(helper[1] + archive, binary=False)
        for suffix in ("component_features", "component_switches", "authoring_storage", "dedicated_lifecycle", "roundtrip",
                       "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard", "record", "scene_roles", "runtime", "dedicated"):
            with self.subTest(target=suffix):
                self.assert_compile_settings(self.graph_target(suffix), binary=True, windows_lambda=suffix == "record")

    def test_archive_targets_reject_missing_or_conflicting_flags(self):
        for suffix in ("component_features", "component_switches", "authoring_storage", "dedicated_lifecycle", "roundtrip",
                       "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard", "record", "scene_roles", "runtime", "dedicated"):
            body = self.graph_target(suffix)
            for old, replacement in (
                ('set_languages("cxx23")', 'set_languages("cxx20")'),
                ('set_exceptions("cxx")', ''),
                ('add_cxxflags("-pthread")', 'add_cxxflags("-pthread", "-fno-exceptions")'),
                ('add_ldflags("-pthread")', ''),
                ('set_runtimes(is_mode("debug") and "MDd" or "MD")', 'set_runtimes("MT")'),
            ):
                with self.subTest(target=suffix, setting=old), self.assertRaises(AssertionError):
                    self.assert_compile_settings(
                        body.replace(old, replacement, 1), binary=True, windows_lambda=suffix == "record",
                    )

    def test_archive_drivers_require_all_fixture_wrappers(self):
        for suffix in ("component_features", "component_switches", "authoring_storage", "dedicated_lifecycle", "roundtrip",
                       "tags", "prefab", "parity", "runtime_tags", "authoring_edits", "references", "discard",
                       "record", "scene_roles", "session", "mutations", "editor_input", "transition"):
            _, suites, _ = self.CONTRACTS[suffix]
            if suffix == "dedicated_lifecycle":
                suites = self.DEDICATED_LIFECYCLE_FIXTURES
            driver = self.read(self.driver(suffix))
            headers = re.findall(r'(?m)^#include "([a-z_]+_cases\.h)"$', driver)
            fixture_names = {"export_entry": "scene_export_entry"} if suffix == "editor_input" else {}
            if suffix in self.LINKED_GROUPS:
                label, _, children = self.LINKED_GROUPS[suffix]
                position = len(suites) if suffix == "component_switches" else suites.index(label) + 1
                nested = children[1:]
                trailing = ()
                if suffix == "references":
                    # The Trip and Arrival callbacks join the group, but their headers follow the role edit.
                    nested = nested[:-len(self.REFERENCES_TRAILING_CASES)]
                    trailing = self.REFERENCES_TRAILING_CASES
                suites = (*suites[:position], *nested, *suites[position:], *trailing)
            if suffix == "editor_input":
                position = suites.index("editor_cook") + 1
                cache_suites = tuple(header.removesuffix("_cases.h") for header in self.COOK_DIRECT_HEADERS)
                suites = (*suites[:position], *cache_suites, *suites[position:])
            expected_headers = [f"{fixture_names.get(suite, suite)}_cases.h" for suite in suites]
            self.assertEqual(headers, expected_headers)
            for suite, header in zip(suites, headers, strict=True):
                with self.subTest(target=suffix, fixture=header):
                    path = self.ROOT / self.FIXTURES / header
                    self.assertTrue(path.is_file(), f"missing fixture: {header}")
                    fixture = path.read_text(encoding="utf-8")
                    wrappers = re.findall(r"(?m)^inline bool (run_[a-z_]+_cases)\(\)\s*\{", fixture)
                    expected_wrappers = [f"run_{fixture_names.get(suite, suite)}_cases"]
                    if suite == "restored_participant":
                        expected_wrappers.insert(0, "run_original_cases")
                    self.assertEqual(wrappers, expected_wrappers)


    def test_roundtrip_requires_both_image_suites_and_headers(self):
        driver = self.read(self.driver("roundtrip"))
        rows = (
            '{ "authoring_image", ::run_authoring_image_cases },',
            '{ "authoring_image_conflict", ::run_authoring_image_conflict_cases },',
        )
        stale_driver = driver
        for row in rows:
            self.assertEqual(driver.count(row), 1)
            stale_driver = stale_driver.replace(row, "", 1)
            label = row.split('"')[1]
            for replacement in ("", row.replace(f'"{label}"', '"unreviewed_label"')):
                with self.subTest(label=label, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_markers("roundtrip", driver.replace(row, replacement, 1))
        with self.assertRaises(AssertionError):
            self.assert_markers("roundtrip", stale_driver)
        reordered = driver.replace(rows[0], "FIRST_IMAGE_SUITE", 1).replace(rows[1], rows[0], 1)
        with self.assertRaises(AssertionError):
            self.assert_markers("roundtrip", reordered.replace("FIRST_IMAGE_SUITE", rows[1], 1))

        body = self.graph_target("roundtrip")
        for group, header in self.ROUNDTRIP_IMAGE_HEADERS:
            entry = f'path.join({group}, "{header}")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=header), self.assertRaises(AssertionError):
                self.assert_sources("roundtrip", body.replace(entry, "", 1))

    def test_transition_rejects_missing_duplicate_or_moved_final_marker(self):
        driver = self.read(self.driver("transition"))
        reservation = '{ "reservation", ::run_reservation_cases },'
        restored = '{ "restored_transfer", ::run_restored_transfer_cases },'
        self.assertEqual(driver.count(reservation), 1)
        self.assertEqual(driver.count(restored), 1)
        moved = driver.replace(reservation, "RESERVATION_SUITE", 1).replace(restored, reservation, 1)
        for defect, changed in (
            ("omitted", driver.replace(restored, "", 1)),
            ("duplicated", driver.replace(restored, f"{restored}\n{restored}", 1)),
            ("moved", moved.replace("RESERVATION_SUITE", restored, 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_markers("transition", changed)

    def test_transition_move_value_requires_result_and_unique_headers(self):
        driver = self.read(self.driver("transition"))
        self.assert_markers("transition", driver)
        resume = '{ "terrain_resume", ::run_terrain_resume_cases },'
        move_value = '{ "cell_move_value", ::run_cell_move_value_cases },'
        include = '#include "cell_move_value_cases.h"'
        self.assertEqual(driver.count(resume), 1)
        self.assertEqual(driver.count(move_value), 1)
        moved = driver.replace(resume, "RESUME_SUITE", 1).replace(move_value, resume, 1)
        for defect, changed in (
            ("omitted result", driver.replace(move_value, "", 1)),
            ("duplicate result", driver.replace(move_value, f"{move_value}\n{move_value}", 1)),
            ("reordered result", moved.replace("RESUME_SUITE", move_value, 1)),
            ("wrong callable", driver.replace(move_value, move_value.replace(
                "::run_cell_move_value_cases", "::run_terrain_resume_cases"), 1)),
        ):
            self.assertNotEqual(driver, changed)
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_markers("transition", changed)

        includes = re.findall(r'^#include "([^"]+)"$', driver, re.M)
        start = includes.index("terrain_resume_cases.h")
        self.assertEqual(includes[start:start + 2], ["terrain_resume_cases.h", "cell_move_value_cases.h"])
        self.assertEqual(driver.count(include), 1)
        body = self.graph_target("transition")
        self.assert_sources("transition", body)
        for entry in (
            'path.join(world, "cell_move_value.h")',
            f'path.join(root, "{self.FIXTURES}cell_move_value_cases.h")',
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(entry=entry), self.assertRaises(AssertionError):
                self.assert_sources("transition", body.replace(entry, f"{entry}, {entry}", 1))

    def assert_transition_reconstruction_includes(self, driver):
        tail = ["cell_move_value_cases.h", "save_reconstruct_cases.h",
                "save_reconstruct_negative_cases.h", "save_duration_cases.h"]
        includes = re.findall(r'^#include "([^"]+)"$', driver, re.M)
        self.assertEqual(includes[-len(tail):], tail)
        for header in tail:
            self.assertEqual(includes.count(header), 1)

    def test_transition_reconstruction_requires_each_ordered_include_and_result(self):
        driver = self.read(self.driver("transition"))
        body = self.graph_target("transition")
        self.assert_markers("transition", driver)
        self.assert_sources("transition", body)
        self.assert_transition_reconstruction_includes(driver)
        previous = "cell_move_value"
        for suite in ("save_reconstruct", "save_reconstruct_negative", "save_duration"):
            header = f"{suite}_cases.h"
            include = f'#include "{header}"'
            declaration = f'path.join(root, "{self.FIXTURES}{header}")'
            entry = f'{{ "{suite}", ::run_{suite}_cases }},'
            prior = f'{{ "{previous}", ::run_{previous}_cases }},'
            for code, anchor, check in (
                (driver, include, self.assert_transition_reconstruction_includes),
                (body, declaration, lambda source: self.assert_sources("transition", source)),
                (driver, entry, lambda source: self.assert_markers("transition", source)),
            ):
                self.assertEqual(code.count(anchor), 1)
                for changed in (code.replace(anchor, "", 1), code.replace(anchor, f"{anchor}\n{anchor}", 1)):
                    with self.subTest(suite=suite, anchor=anchor), self.assertRaises(AssertionError):
                        check(changed)

            self.assertEqual(driver.count(prior), 1)
            moved = driver.replace(prior, "PRIOR_SUITE", 1).replace(entry, prior, 1)
            with self.subTest(suite=suite, defect="order"), self.assertRaises(AssertionError):
                self.assert_markers("transition", moved.replace("PRIOR_SUITE", entry, 1))
            previous = suite

    def test_transition_rejects_missing_or_substituted_move_providers(self):
        body = self.graph_target("transition")
        provider = 'path.join(world, "cell_move.cpp"),'
        self.assertEqual(body.count(provider), 1)
        for changed in (
            body.replace(provider, "", 1),
            body.replace(provider, 'path.join(world, "level_transition.cpp"),', 1),
            body + '\n    add_deps("egp-world")\n',
        ):
            with self.assertRaises(AssertionError):
                self.assert_sources("transition", changed)
        for group, header in self.TRANSITION_HEADERS:
            entry = f'path.join({group}, "{header}")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=header), self.assertRaises(AssertionError):
                self.assert_sources("transition", body.replace(entry, "", 1))

    def test_play_and_transition_reject_missing_duplicate_or_ignored_results(self):
        for target, entry, required_result in (
            ("editor_input",
             'run_suite("scene_role_play", ::run_scene_role_play_cases)',
             " && scene_role_play_passed"),
            ("editor_input",
             'run_suite("editor_cook", run_editor_cook_group)',
             " && editor_cook_passed"),
            ("editor_input",
             'run_suite("export_entry", ::run_scene_export_entry_cases)',
             " && export_entry_passed"),
            ("editor_input",
             'run_suite("export_launch", ::run_export_launch_cases)',
             " && export_launch_passed"),
            ("editor_input",
             'run_suite("authored_player", ::run_authored_player_cases)',
             " && authored_player_passed"),
            ("editor_input",
             'run_suite("play_restart", ::run_play_restart_cases)',
             " && play_restart_passed"),
            ("transition",
             '{ "cell_recovery", ::run_cell_recovery_cases },',
             " && passed"),
            ("transition",
             '{ "cell_move", ::run_cell_move_cases },',
             " && passed"),
            ("transition",
             '{ "cell_resume", ::run_cell_resume_cases },',
             " && passed"),
            ("transition",
             '{ "cell_move_owner", ::run_cell_move_owner_cases },',
             " && passed"),
            ("transition",
             '{ "cell_save_proposal", ::run_cell_save_proposal_cases },',
             " && passed"),
            ("transition",
             '{ "proposal_lifetime", ::run_proposal_lifetime_cases },',
             " && passed"),
            ("transition",
             '{ "cell_move_successor", ::run_cell_move_successor_cases },',
             " && passed"),
            ("transition",
             '{ "successor_proposal", ::run_successor_proposal_cases },',
             " && passed"),
            ("transition",
             '{ "cell_pose", ::run_cell_pose_cases },',
             " && passed"),
            ("transition",
             '{ "cell_pose_refusal", ::run_cell_pose_refusal_cases },',
             " && passed"),
            ("transition",
             '{ "cell_component", ::run_cell_component_cases },',
             " && passed"),
            ("transition",
             '{ "cell_component_refusal", ::run_cell_component_refusal_cases },',
             " && passed"),
            ("transition",
             '{ "cell_component_policy", ::run_cell_component_policy_cases },',
             " && passed"),
            ("transition",
             '{ "cell_component_survivor", ::run_cell_component_survivor_cases },',
             " && passed"),
            ("transition",
             '{ "cell_tag_resume", ::run_cell_tag_resume_cases },',
             " && passed"),
            ("transition",
             '{ "cell_tag_dormant", run_dormant_recovery },',
             " && passed"),
        ):
            driver = self.read(self.driver(target))
            self.assertEqual(driver.count(entry), 1)
            operand = re.escape(required_result.strip()).replace(r"\ ", r"\s+")
            ignored, count = re.subn(rf"\s*{operand}\b", "", driver)
            self.assertEqual(count, 1, required_result)
            for defect, changed in (
                ("missing", driver.replace(entry, "", 1)),
                ("duplicate", driver.replace(entry, f"{entry}\n{entry}", 1)),
                ("ignored", ignored),
            ):
                with self.subTest(target=target, defect=defect), self.assertRaises(AssertionError):
                    self.assert_markers(target, changed)

    def test_transition_rejects_false_success_and_missing_failure_markers(self):
        driver = self.read(self.driver("transition"))
        for old, replacement in (
            ("passed = suite.run();", "passed = true; suite.run();"),
            ('result = passed ? "PASS" : "FAIL";', 'result = passed ? "PASS" : "PASS";'),
            ('result = "FAIL (unexpected exception)";', 'result = "PASS";'),
            ("return all_passed ? 0 : 1;", "return all_passed ? 0 : 0;"),
        ):
            self.assertEqual(driver.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                self.assert_markers("transition", driver.replace(old, replacement, 1))

    def test_transition_pose_wrappers_propagate_fixture_results(self):
        pose = self.read(f"{self.FIXTURES}cell_pose_cases.h")
        self.assertRegex(
            pose,
            r"(?m)^inline bool run_cell_pose_cases\(\) \{\s*"
            r"return egp::native_world_test::cell_pose_cases::run\(\);\s*\}$",
        )
        refusal = self.read(f"{self.FIXTURES}cell_pose_refusal_cases.h")
        wrapper = re.search(r"(?ms)^inline bool run_cell_pose_refusal_cases\(\) \{(.*?)^\}", refusal)
        self.assertIsNotNone(wrapper)
        result_checks = (
            "const bool hierarchy = cases::hierarchy(types, *clock); "
            "const bool payload = cases::root_payload(types, *clock); "
            "const bool pending = cases::pending_work(types, *clock); "
            "const bool barrier = cases::open_tick(types, *clock); "
            "return hierarchy && payload && pending && barrier;"
        )
        result = " ".join(wrapper[1].split())
        self.assertTrue(result.endswith(result_checks))

    def assert_transition_survivor_results(self, fixture):
        wrapper = re.search(r"(?ms)^inline bool run_cell_component_survivor_cases\(\)\s*\{(.*?)^\}", fixture)
        self.assertIsNotNone(wrapper)
        exercise = "egp::native_world_test::cell_component_survivor_cases::exercise"
        self.assertEqual(" ".join(wrapper[1].split()),
                         f"const bool refusal = {exercise}(true); const bool success = {exercise}(false); "
                         "return refusal && success;")

    def test_transition_survivor_requires_independent_refusal_and_success(self):
        fixture = self.read(f"{self.FIXTURES}cell_component_survivor_cases.h")
        self.assert_transition_survivor_results(fixture)
        exercise = "egp::native_world_test::cell_component_survivor_cases::exercise"
        for old, replacement in (
            (f"{exercise}(true)", "true"),
            (f"{exercise}(false)", "true"),
            ("return refusal && success;", "return refusal || success;"),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                self.assert_transition_survivor_results(fixture.replace(old, replacement, 1))

    def test_transition_tag_resume_requires_nested_empty_result(self):
        fixture = self.read(f"{self.FIXTURES}cell_tag_resume_cases.h")
        include = '#include "cell_tag_empty_cases.h"'
        call = "::run_cell_tag_empty_cases()"
        result = "return tags_only && with_scalar && empty;"

        def verify(source):
            self.assertEqual(source.count(include), 1)
            wrapper = re.search(r"(?ms)^inline bool run_cell_tag_resume_cases\(\)\s*\{(.*?)^\}", source)
            self.assertIsNotNone(wrapper)
            self.assertEqual(" ".join(wrapper[1].split()),
                             "namespace cases = egp::native_world_test::cell_tag_resume_cases; "
                             "const bool tags_only = cases::round_trip(false); "
                             "const bool with_scalar = cases::round_trip(true); "
                             f"const bool empty = {call}; {result}")

        verify(fixture)
        for old, replacement in (
            (include, ""),
            (call, "true"),
            (result, "return tags_only && with_scalar;"),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                verify(fixture.replace(old, replacement, 1))

    def test_editor_cook_rejects_missing_providers_or_fixture(self):
        body = self.graph_target("editor_input")
        for entry in (
            *(f'path.join(world, "{unit}.cpp")' for unit in self.EDITOR_COOK_UNITS),
            'path.join(world, "scene_cook_cache.h")',
            'path.join(world, "scene_export_entry.h")',
            'path.join(world, "scene_player_launch.h")',
            *(f'path.join(root, "{self.FIXTURES}{name}.h")' for name in self.EDITOR_COOK_FIXTURES),
        ):
            self.assertEqual(body.count(entry), 1)
            with self.subTest(entry=entry), self.assertRaises(AssertionError):
                self.assert_sources("editor_input", body.replace(entry, "", 1))

    def test_editor_cook_rejects_wrong_callable_order_or_forced_success(self):
        driver = self.read(self.driver("editor_input"))
        play = 'run_suite("scene_role_play", ::run_scene_role_play_cases)'
        cook = 'run_suite("editor_cook", run_editor_cook_group)'
        self.assertEqual(driver.count(play), 1)
        self.assertEqual(driver.count(cook), 1)
        swapped = driver.replace(play, "PLAY_SUITE", 1).replace(cook, play, 1)
        for defect, changed in (
            ("reordered", swapped.replace("PLAY_SUITE", cook, 1)),
            ("wrong callable", driver.replace(cook, 'run_suite("editor_cook", ::run_scene_role_play_cases)', 1)),
            ("uncached only", driver.replace(cook, 'run_suite("editor_cook", ::run_editor_cook_cases)', 1)),
            ("forced success", driver.replace("return passed;", "return true;", 1)),
        ):
            self.assertNotEqual(driver, changed)
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_markers("editor_input", changed)

    def test_editor_cook_group_requires_each_ordered_child_and_result(self):
        driver = self.read(self.driver("editor_input"))
        for result, child in self.COOK_CHILDREN:
            call = f"const bool {result} = ::run_{child}();"
            self.assertEqual(driver.count(call), 1)
            for replacement in ("", f"const bool {result} = true;"):
                with self.subTest(child=child, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_markers("editor_input", driver.replace(call, replacement, 1))
        for header in self.COOK_DIRECT_HEADERS:
            include = f'#include "{header}"'
            self.assertEqual(driver.count(include), 1)
            with self.subTest(header=header), self.assertRaises(AssertionError):
                self.assert_markers("editor_input", driver.replace(include, "", 1))

        first, second = (f"const bool {result} = ::run_{child}();" for result, child in self.COOK_CHILDREN[:2])
        original = f"{first}\n\t{second}"
        for old, new in (
            (original, f"{second}\n\t{first}"),
            ("&& cache && prefab", "&& prefab"),
            ("&& prefab && order;", "&& prefab || order;"),
        ):
            self.assertEqual(driver.count(old), 1)
            with self.subTest(changed=old), self.assertRaises(AssertionError):
                self.assert_markers("editor_input", driver.replace(old, new, 1))

    def test_editor_export_rejects_reordered_prefix_and_wrong_wrapper(self):
        driver = self.read(self.driver("editor_input"))
        prefix = 'run_suite("editor_cook", run_editor_cook_group)'
        export = 'run_suite("export_entry", ::run_scene_export_entry_cases)'
        self.assertEqual(driver.count(prefix), 1)
        self.assertEqual(driver.count(export), 1)
        swapped = driver.replace(prefix, "EDITOR_COOK_SUITE", 1).replace(export, prefix, 1)
        for defect, changed in (
            ("reordered", swapped.replace("EDITOR_COOK_SUITE", export, 1)),
            ("wrong wrapper", driver.replace(export, 'run_suite("export_entry", ::run_editor_cook_cases)', 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_markers("editor_input", changed)

    def test_editor_input_rejects_swapping_or_dropping_final_cases(self):
        driver = self.read(self.driver("editor_input"))
        authored = 'run_suite("authored_player", ::run_authored_player_cases)'
        restart = 'run_suite("play_restart", ::run_play_restart_cases)'
        self.assertEqual(driver.count(authored), 1)
        self.assertEqual(driver.count(restart), 1)
        swapped = driver.replace(authored, "AUTHORED_SUITE", 1).replace(restart, authored, 1)
        with self.assertRaises(AssertionError):
            self.assert_markers("editor_input", swapped.replace("AUTHORED_SUITE", restart, 1))
        shortened = driver
        for suite in ("play_restart", "authored_player", "export_launch"):
            binding = f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
            operand = f" && {suite}_passed"
            for old in (binding, operand):
                self.assertEqual(shortened.count(old), 1)
                shortened = shortened.replace(old, "", 1)
            with self.subTest(removed_through=suite), self.assertRaises(AssertionError):
                self.assert_markers("editor_input", shortened)

    def test_editor_cook_and_export_require_nested_checks(self):
        for name, includes, pattern, call in (
            (
                "editor_cook_cases", ("editor_reversed_cases.h",),
                r'if \(!editor_reversed_cases::check\([^;{}]+\)\) \{\s*return false;\s*\}',
                "editor_reversed_cases::check(",
            ),
            (
                "scene_export_entry_cases", ("editor_cook_fixture.h", "core/egp_world/scene_export_entry.h"),
                r'\|\| !check_variants\(editor->history\(\), \*b\)\) \{\s*return \{\};\s*\}',
                "!check_variants(editor->history(), *b)",
            ),
        ):
            fixture = self.read(f"{self.FIXTURES}{name}.h")
            with self.subTest(fixture=name):
                for include in includes:
                    self.assertEqual(fixture.count(f'#include "{include}"'), 1)
                self.assertEqual(fixture.count(call), 1)
                self.assertRegex(fixture, pattern)
                self.assertNotRegex(fixture.replace(call, "", 1), pattern)

    def test_ownership_and_publication_reject_reordered_or_mismatched_calls(self):
        for target, suites in (
            ("transition", ("cell_move_owner", "cell_save_proposal")),
            ("transition", ("proposal_lifetime", "cell_move_successor")),
            ("transition", ("cell_move_successor", "successor_proposal")),
            ("transition", ("successor_proposal", "cell_pose")),
            ("transition", ("cell_pose", "cell_pose_refusal")),
            ("transition", ("cell_pose_refusal", "cell_component")),
            ("transition", ("cell_component", "cell_component_refusal")),
            ("transition", ("cell_component_refusal", "cell_component_policy")),
            ("transition", ("cell_component_policy", "cell_component_survivor")),
            ("transition", ("cell_component_survivor", "cell_tag_resume")),
            ("transition", ("cell_tag_resume", "cell_tag_dormant")),
            ("references", ("resume_publication", "edited_resume")),
            ("references", ("replacement_sibling", "persistent_transfer")),
            ("references", ("player_travel", "transition_owner")),
            ("references", ("transition_owner", "player_binding")),
            ("references", ("player_binding", "player_return")),
            ("references", ("player_chain", "player_action")),
            ("references", ("player_action", "cell_link_authoring")),
            ("references", ("cell_link_authoring", "character_role_edit")),
        ):
            driver = self.read(self.driver(target))
            if target in self.TABLE_DRIVERS:
                calls = [f'{{ "{suite}", {self.case_callable(target, suite)} }},' for suite in suites]
            else:
                calls = [f'run_suite("{suite}", {self.case_callable(target, suite)})' for suite in suites]
            first, second = calls
            self.assertEqual(driver.count(first), 1)
            self.assertEqual(driver.count(second), 1)
            swapped = driver.replace(first, "FIRST_NEW_SUITE", 1).replace(second, first, 1)
            mismatched = second.replace(self.case_callable(target, suites[1]), self.case_callable(target, suites[0]))
            for defect, changed in (
                ("reordered", swapped.replace("FIRST_NEW_SUITE", second, 1)),
                ("mismatched", driver.replace(second, mismatched, 1)),
            ):
                with self.subTest(target=target, defect=defect), self.assertRaises(AssertionError):
                    self.assert_markers(target, changed)

    def test_roundtrip_rejects_duplicate_dispatch_or_success_on_failure(self):
        driver = self.read(f"{self.FIXTURES}roundtrip.cpp")
        for old, changed in (
            ("passed = suite.run();", "passed = suite.run(); suite.run();"),
            ("return all_passed ? 0 : 1;", "return 0;"),
            ('result = "FAIL (unexpected exception)";', 'result = "PASS";'),
        ):
            self.assertEqual(driver.count(old), 1)
            with self.subTest(change=changed), self.assertRaises(AssertionError):
                self.assert_markers("roundtrip", driver.replace(old, changed, 1))



if __name__ == "__main__":
    unittest.main()
