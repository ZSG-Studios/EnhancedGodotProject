"""Portable checks for the isolated historical Runtime Tags row."""

import unittest

from world_receipt_contracts import EXACT_CONTRACT_VERSION
from world_receipts import REVIEWED_CONTRACTS
from world_runtime_tags_catalog_candidate import (
    RUNTIME_TAGS_CANDIDATE,
    RUNTIME_TAGS_CANDIDATE_KEY,
)


class RuntimeTagsCatalogCandidateTest(unittest.TestCase):
    def test_exact_v2_candidate_key_is_outside_active_catalog(self):
        self.assertEqual(EXACT_CONTRACT_VERSION, 2)
        self.assertEqual(RUNTIME_TAGS_CANDIDATE_KEY, (
            "egp-world-runtime-tags",
            "linux-x86_64-debug",
            (
                "dfaf05c223d5b5f05238797f4f8b0e6eb952879d",
                "12fa4e27c7fc4738065c1a926a4392689a0d32ba",
                "e1002b81cb30532a1c82578c95a908f4df1e7415",
            ),
        ))
        self.assertNotIn(RUNTIME_TAGS_CANDIDATE_KEY, REVIEWED_CONTRACTS)

    def test_exact_direct_and_archive_compile_sources(self):
        engine = "egp-engine/core/egp_world/"
        direct = {engine + name + ".cpp" for name in (
            "type_registry", "lifecycle", "component_store", "component_snapshot",
            "fixed_step", "system_graph", "tag_snapshot", "sparse_tags",
            "world_runtime", "checkpoint", "runtime_restore",
        )}
        direct.add("egp-validation/tests/native_world/runtime_tags.cpp")
        inherited = {engine + "world.cpp", engine + "scheduler.cpp"}
        self.assertEqual(len(direct), 12)
        self.assertEqual(RUNTIME_TAGS_CANDIDATE.compile_sources - inherited, direct)
        self.assertEqual(RUNTIME_TAGS_CANDIDATE.compile_sources - direct, inherited)

    def test_exact_reported_stdout_and_imports(self):
        suites = (
            "runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture",
            "runtime_tag_retirement", "restored_participant",
        )
        self.assertEqual(RUNTIME_TAGS_CANDIDATE.stdout_lines, tuple(
            f"native_world_runtime_tags: {suite}: PASS" for suite in suites
        ))
        self.assertEqual(RUNTIME_TAGS_CANDIDATE.imports, {
            "libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6",
        })


if __name__ == "__main__":
    unittest.main()
