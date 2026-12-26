"""References and dedicated lifecycle v2 checks using inert in-memory fixtures."""

import unittest

import test_native_dedicated_pair as dedicated_pair
from test_world_extended_contracts import PROFILE, WORLD, expected_contract, normalized_fixture
from test_world_receipts import bind
from world_receipt_contracts import EXACT_CONTRACT_VERSION
import world_receipts


TARGET = "egp-world-references"
REVISIONS = {
    "root": "a036e0784d0922eb9a281c0919a6baf2685e8de3",
    "engine": "e20b5e4aa7502d26fb12b62228346c1a8720287a",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
KEY = (TARGET, PROFILE, (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"]))
CONTRACT = expected_contract(
    "references",
    ("documents", "document_history", "scene_operations", "inspector", "prefab_edits",
     "prefab_inspector", "authoring_reference", "authoring_availability", "authoring_selection",
     "authoring_publication", "cell_lifecycle", "level_transition", "fixed_step", "type_registry",
     "component_store", "component_snapshot", "sparse_tags", "tag_snapshot", "checkpoint"),
    ("authoring_reference", "authoring_selection", "authoring_availability", "prefab_reselection",
     "authoring_ancestry", "authoring_publication"),
)
DEDICATED_TARGET = "egp-world-dedicated-lifecycle"
DEDICATED_KEY = (DEDICATED_TARGET, PROFILE, KEY[2])
DEDICATED_CONTRACT = expected_contract(
    "dedicated_lifecycle",
    ("dedicated_runtime", "dedicated_bootstrap", "standalone", "documents", "world_runtime",
     "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle", "system_graph", "type_registry",
     "component_store"),
    ("runtime", "bootstrap"),
)
CURRENT_ROOT = "6b9c57bccea0ef8077e3cef3d1084683392cf5a8"
ROUNDTRIP_SUITES = (
    "authoring_snapshot", "history_reopen", "physics_pose", "registry_identity",
    "authoring_image", "authoring_image_conflict",
)
FRESH = {"status": "fresh", "differences": []}


def compare(receipt, *, target=TARGET, requested=REVISIONS, observed=REVISIONS):
    raw, identity = bind(receipt, observed)
    return world_receipts.compare_target(
        target, requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
    )


def incomplete(reason):
    return {"status": "incomplete", "differences": [reason]}


class WorldReferenceContractTests(unittest.TestCase):
    def test_exact_source_set_and_order_are_accepted(self):
        self.assertEqual(world_receipts.REVIEWED_CONTRACTS[KEY], CONTRACT)
        self.assertEqual(len(CONTRACT.compile_sources), 22)
        self.assertEqual(compare(normalized_fixture(TARGET, CONTRACT)), FRESH)

    def test_publication_marker_is_required_once_at_the_end(self):
        *earlier, ancestry, publication = CONTRACT.stdout_lines
        for lines in (
            [*earlier, ancestry],
            [*earlier, publication, ancestry],
            [*earlier, ancestry, publication, publication],
            [*earlier, ancestry, publication, "native_world_references: authoring_epoch: PASS"],
        ):
            with self.subTest(lines=lines):
                receipt = normalized_fixture(TARGET, CONTRACT)
                receipt["stdout_lines"] = lines
                self.assertEqual(compare(receipt), incomplete("stdout_mismatch"))

    def test_roundtrip_markers_cannot_substitute_for_references(self):
        for suites in (ROUNDTRIP_SUITES[:4], ROUNDTRIP_SUITES):
            with self.subTest(suites=suites):
                receipt = normalized_fixture(TARGET, CONTRACT)
                receipt["stdout_lines"] = [f"native_world_roundtrip: {suite}: PASS" for suite in suites]
                self.assertEqual(compare(receipt), incomplete("stdout_mismatch"))

    def test_requires_both_exact_archive_paths(self):
        for unit in ("world.cpp", "scheduler.cpp"):
            for replacement in (None, unit):
                with self.subTest(unit=unit, replacement=replacement):
                    receipt = normalized_fixture(TARGET, CONTRACT)
                    flags = receipt["compile_flags"]
                    removed_flags = flags.pop(f"{WORLD}{unit}")
                    if replacement is not None:
                        flags[replacement] = removed_flags
                    self.assertEqual(compare(receipt), incomplete("compile_sources_mismatch"))

    def test_rejects_wrong_expected_or_observed_commit(self):
        receipt = normalized_fixture(TARGET, CONTRACT)
        for field in REVISIONS:
            with self.subTest(field=field):
                wrong = {**REVISIONS, field: "0" * 40}
                self.assertEqual(compare(receipt, observed=wrong), incomplete("revision_mismatch"))
                self.assertEqual(
                    compare(receipt, requested=wrong, observed=wrong), incomplete("source_pin_unreviewed"),
                )


class DedicatedLifecycleReceiptTests(unittest.TestCase):
    def test_exact_dedicated_receipt_is_accepted(self):
        self.assertEqual(world_receipts.REVIEWED_CONTRACTS[DEDICATED_KEY], DEDICATED_CONTRACT)
        self.assertEqual(len(DEDICATED_CONTRACT.compile_sources), 15)
        receipt = normalized_fixture(DEDICATED_TARGET, DEDICATED_CONTRACT)
        self.assertEqual(compare(receipt, target=DEDICATED_TARGET), FRESH)

    def test_dedicated_markers_require_runtime_then_bootstrap(self):
        runtime, bootstrap = DEDICATED_CONTRACT.stdout_lines
        for lines in ([bootstrap, runtime], [runtime], [runtime, bootstrap, bootstrap]):
            with self.subTest(lines=lines):
                receipt = normalized_fixture(DEDICATED_TARGET, DEDICATED_CONTRACT)
                receipt["stdout_lines"] = lines
                self.assertEqual(compare(receipt, target=DEDICATED_TARGET), incomplete("stdout_mismatch"))

    def test_dedicated_receipt_cannot_be_reused_at_current_root(self):
        receipt = normalized_fixture(DEDICATED_TARGET, DEDICATED_CONTRACT)
        wrong = {**REVISIONS, "root": CURRENT_ROOT}
        self.assertEqual(
            compare(receipt, target=DEDICATED_TARGET, requested=wrong, observed=wrong),
            incomplete("source_pin_unreviewed"),
        )
        self.assertEqual(
            compare(receipt, target=DEDICATED_TARGET, observed=wrong), incomplete("revision_mismatch"),
        )

    def test_dedicated_requires_the_bootstrap_compile_unit(self):
        for replacement in (None, "egp-validation/tests/native_world/dedicated_tag_success_cases.h"):
            with self.subTest(replacement=replacement):
                receipt = normalized_fixture(DEDICATED_TARGET, DEDICATED_CONTRACT)
                flags = receipt["compile_flags"]
                removed = flags.pop(f"{WORLD}dedicated_bootstrap.cpp")
                if replacement is not None:
                    flags[replacement] = removed
                self.assertEqual(compare(receipt, target=DEDICATED_TARGET), incomplete("compile_sources_mismatch"))

    def test_inert_seed_fixture_rejects_wrong_or_missing_input(self):
        # The receipt carries the source pin and bootstrap marker, not seed values.
        checker = dedicated_pair.DedicatedPairTests()
        source = dedicated_pair.read(dedicated_pair.FIXTURES / dedicated_pair.PAIR)
        checker.assert_pair(source)
        for original, replacement in (
            ("{ marked, 2 }", "{ marked, 1 }"),
            (", { marked, 2 }", ""),
            ("config.tags->seeds.pop_back();", ""),
        ):
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                with self.assertRaises(AssertionError):
                    checker.assert_pair(source.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
