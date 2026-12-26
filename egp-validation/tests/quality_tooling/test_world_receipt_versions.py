"""Trusted, in-memory controls for versioned World receipt comparison."""

import unittest

from test_world_receipts import NEW, OLD, bind, fixture
from world_receipts import compare_target


TARGET = "egp-world-roundtrip"
REVISIONS = {
    "root": "3feff39eac7853115a6e4f9e6bd3c7c8dc7d8b63",
    "engine": "1db9aa55e2e7a44fa911509a612196d87a6b7cbe",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
WORLD = "egp-engine/core/egp_world/"
COMPILE_UNITS = tuple(WORLD + unit for unit in (
    "documents.cpp", "document_history.cpp", "field_migration.cpp", "document_migration.cpp",
    "scene_operations.cpp", "inspector.cpp", "physics_pose.cpp", "component_store.cpp",
    "type_registry.cpp", "checkpoint.cpp", "component_snapshot.cpp", "fixed_step.cpp",
    "read_frame.cpp", "system_graph.cpp", "world.cpp", "scheduler.cpp",
)) + ("egp-validation/tests/native_world/roundtrip.cpp",)


def roundtrip_fixture():
    return {
        "schema": 1,
        "target": TARGET,
        "profile": "linux-x86_64-debug",
        "state": "PASS",
        "native_world_only": "1",
        "exits": dict.fromkeys(("configure", "discovery", "metadata", "build", "run", "imports"), 0),
        "stdout_lines": [
            "native_world_roundtrip: authoring_snapshot: PASS",
            "native_world_roundtrip: history_reopen: PASS",
            "native_world_roundtrip: physics_pose: PASS",
            "native_world_roundtrip: registry_identity: PASS",
        ],
        "stderr_lines": [],
        "artifact_sha256": "f" * 64,
        "diagnostics": 0,
        "compile_flags": {unit: ["-std=c++23", "-fexceptions", "-pthread"] for unit in COMPILE_UNITS},
        "link_flags": ["-pthread"],
        "imports": ["libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6"],
    }


class WorldReceiptVersionTests(unittest.TestCase):
    def compare(self, receipt, *, target=TARGET, expected=REVISIONS, observed=REVISIONS,
                version=2, identity_profile=None, reuse=None):
        raw, identity = bind(receipt, observed)
        if identity_profile is not None:
            identity["profile"] = identity_profile
        return compare_target(target, expected, raw, identity,
                              contract_version=version, reuse_revisions=reuse)

    def assert_incomplete(self, result, reason=None):
        self.assertEqual(result["status"], "incomplete")
        if reason is not None:
            self.assertIn(reason, result["differences"])

    def test_legacy_default_and_explicit_none_preserve_reuse(self):
        receipt = fixture()
        for observed, reuse, status in (
            (NEW, None, "fresh"), (OLD, OLD, "historical_reuse"), (OLD, None, "incomplete"),
        ):
            with self.subTest(status=status):
                raw, identity = bind(receipt, observed)
                default = compare_target(receipt["target"], NEW, raw, identity, reuse_revisions=reuse)
                self.assertEqual(default["status"], status)
                self.assertEqual(default, compare_target(
                    receipt["target"], NEW, raw, identity, reuse_revisions=reuse, contract_version=None,
                ))

    def test_exact_reviewed_roundtrip_and_plan_only(self):
        receipt = roundtrip_fixture()
        self.assertEqual(len(receipt["compile_flags"]), 17)
        self.assertEqual(self.compare(receipt)["status"], "fresh")
        receipt["state"] = "PLAN_ONLY"
        del receipt["exits"], receipt["stdout_lines"], receipt["artifact_sha256"]
        self.assertEqual(self.compare(receipt)["status"], "plan_only")
        self.assert_incomplete(self.compare(receipt, expected=NEW, observed=NEW), "source_pin_unreviewed")

    def test_unknown_version_target_and_agreeing_unreviewed_tuple(self):
        self.assert_incomplete(self.compare(roundtrip_fixture(), version=999), "unknown_contract_version")
        self.assert_incomplete(self.compare(roundtrip_fixture(), target="egp-world-unreviewed"),
                               "source_pin_unreviewed")
        self.assert_incomplete(self.compare(roundtrip_fixture(), expected=NEW, observed=NEW),
                               "source_pin_unreviewed")

    def test_mismatched_identity_revisions_and_no_inherited_reuse(self):
        for field in REVISIONS:
            with self.subTest(field=field):
                observed = {**REVISIONS, field: "0" * 40}
                self.assert_incomplete(self.compare(roundtrip_fixture(), observed=observed), "revision_mismatch")
        self.assert_incomplete(self.compare(roundtrip_fixture(), reuse=OLD), "historical_reuse_unsupported")

    def test_wrong_identity_or_receipt_profile(self):
        self.assert_incomplete(self.compare(roundtrip_fixture(), identity_profile="linux-x86_64-release"))
        receipt = roundtrip_fixture()
        receipt["profile"] = "linux-x86_64-release"
        self.assert_incomplete(self.compare(receipt))

    def test_missing_stage_failed_stage_and_diagnostics(self):
        for mode in ("missing", "failed", "bool", "diagnostics"):
            with self.subTest(mode=mode):
                receipt = roundtrip_fixture()
                if mode == "missing":
                    del receipt["exits"]["metadata"]
                elif mode == "diagnostics":
                    receipt["diagnostics"] = 1
                else:
                    receipt["exits"]["run"] = False if mode == "bool" else 1
                self.assert_incomplete(self.compare(receipt))

    def test_wrong_emission_and_missing_explicit_stderr(self):
        for mode in ("reorder", "duplicate", "failure", "absent_stderr"):
            with self.subTest(mode=mode):
                receipt = roundtrip_fixture()
                if mode == "reorder":
                    receipt["stdout_lines"].reverse()
                elif mode == "duplicate":
                    receipt["stdout_lines"].append(receipt["stdout_lines"][0])
                elif mode == "failure":
                    receipt["stdout_lines"][0] = receipt["stdout_lines"][0].replace("PASS", "FAIL")
                else:
                    del receipt["stderr_lines"]
                self.assert_incomplete(self.compare(receipt))

    def test_stale_units_and_inherited_archive_compile_paths(self):
        for mode in ("stale_15", "wrong_inherited_same_count", "extra", "legacy_basename", "inherited_flags"):
            with self.subTest(mode=mode):
                receipt = roundtrip_fixture()
                flags = receipt["compile_flags"]
                if mode == "stale_15":
                    del flags[WORLD + "world.cpp"], flags[WORLD + "scheduler.cpp"]
                elif mode == "wrong_inherited_same_count":
                    flags[WORLD + "tag_snapshot.cpp"] = flags.pop(WORLD + "scheduler.cpp")
                elif mode == "extra":
                    flags[WORLD + "extra.cpp"] = flags[WORLD + "world.cpp"].copy()
                elif mode == "legacy_basename":
                    flags["world.cpp"] = flags.pop(WORLD + "world.cpp")
                else:
                    flags[WORLD + "world.cpp"].remove("-fexceptions")
                self.assert_incomplete(self.compare(receipt))

    def test_link_flags_imports_and_bound_identity(self):
        receipt = roundtrip_fixture()
        receipt["link_flags"] = []
        self.assert_incomplete(self.compare(receipt))
        receipt = roundtrip_fixture()
        receipt["imports"].remove("libm.so.6")
        self.assert_incomplete(self.compare(receipt))
        raw, identity = bind(roundtrip_fixture(), REVISIONS)
        self.assert_incomplete(compare_target(TARGET, REVISIONS, raw + b" ", identity, contract_version=2))
