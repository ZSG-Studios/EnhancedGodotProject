"""Offline N0 comparison regressions using schema-1 quality registry records."""

from copy import deepcopy
import hashlib
import json
import unittest

import n0_comparison


SELECTED = ["libraries-inventory", "build-adapter-flag-argv",
            "build-vendor-patches", "n0-registry-inputs"]


class N0ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.expected = {
            "revisions": {"root": "1" * 40, "engine": "2" * 40, "gde": "3" * 40},
            "profile": "legacy-comparison-x64",
            "mode": "execute",
            "platforms": {
                "linux": {"registry_sha256": "4" * 64, "selected": SELECTED.copy()},
                "windows": {"registry_sha256": "5" * 64, "selected": SELECTED.copy()},
            },
        }
        self.records = {
            platform: {
                "schema": 1, "platform": platform, "state": "PASS",
                "registry_sha256": details["registry_sha256"],
                "selected": details["selected"].copy(), "executed": len(SELECTED), "failed": 0,
                "results": [
                    {"id": case, "state": "PASS", "process_started": True,
                     "exit": 0, "log_sha256": "6" * 64}
                    for case in details["selected"]
                ],
            }
            for platform, details in self.expected["platforms"].items()
        }

    def inputs(self):
        receipts = {platform: json.dumps(row).encode() for platform, row in self.records.items()}
        identities = {
            platform: {
                "revisions": deepcopy(self.expected["revisions"]),
                "profile": self.expected["profile"],
                "receipt_sha256": hashlib.sha256(raw).hexdigest(),
            }
            for platform, raw in receipts.items()
        }
        return receipts, identities

    def assert_windows_incomplete(self, reasons, inputs=None):
        if inputs is None:
            inputs = self.inputs()
        report = n0_comparison.compare(self.expected, *inputs)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["platforms"]["linux"]["status"], "match")
        windows = report["platforms"]["windows"]
        self.assertEqual(windows["status"], "incomplete")
        self.assertCountEqual(windows["differences"], reasons)
        return windows

    def test_both_platforms_match(self):
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["status"], "match")
        self.assertTrue(report["execution_proven"])
        for platform, result in report["platforms"].items():
            with self.subTest(platform=platform):
                self.assertEqual(result["status"], "match")
                self.assertEqual(result["expected_selected"], 4)
                self.assertEqual(result["observed_selected"], 4)
                self.assertEqual(result["observed_executed"], 4)
                self.assertEqual(result["observed_failed"], 0)
                self.assertEqual(result["observed_passing_rows"], 4)
                self.assertEqual(result["differences"], [])

    def test_missing_windows_platform(self):
        del self.records["windows"]
        result = self.assert_windows_incomplete(
            ["identity_missing_or_invalid", "receipt_missing_or_invalid"])
        self.assertIsNone(result["observed_selected"])
        self.assertIsNone(result["observed_executed"])

    def test_platform_mismatch(self):
        self.records["windows"]["platform"] = "linux"
        self.assert_windows_incomplete(["platform_mismatch"])

    def test_registry_mismatch(self):
        self.records["windows"]["registry_sha256"] = "7" * 64
        self.assert_windows_incomplete(["registry_digest_mismatch"])

    def test_identity_digest_mismatch(self):
        receipts, identities = self.inputs()
        identities["windows"]["receipt_sha256"] = "8" * 64
        self.assert_windows_incomplete(["receipt_digest_mismatch"], (receipts, identities))

    def test_wrong_profile(self):
        receipts, identities = self.inputs()
        identities["windows"]["profile"] = "other-profile"
        self.assert_windows_incomplete(["profile_mismatch"], (receipts, identities))

    def test_wrong_revision_for_each_repository(self):
        for repository in self.expected["revisions"]:
            with self.subTest(repository=repository):
                receipts, identities = self.inputs()
                identities["windows"]["revisions"][repository] = "9" * 40
                self.assert_windows_incomplete(["revision_mismatch"], (receipts, identities))

    def test_skipped_case_with_passing_status_and_totals(self):
        case = self.records["windows"]["results"][0]
        case["skipped"] = ["synthetic skipped check"]
        self.assert_windows_incomplete([f"execution_row_mismatch:{SELECTED[0]}"])

    def test_duplicate_case_with_correct_totals(self):
        rows = self.records["windows"]["results"]
        rows.append(rows[0].copy())
        self.assert_windows_incomplete([f"duplicate_row:{SELECTED[0]}"])

    def test_selected_id_mismatch_with_same_count(self):
        self.records["windows"]["selected"][-1] = "different-case"
        result = self.assert_windows_incomplete(["selected_ids_mismatch"])
        self.assertEqual(result["observed_selected"], 4)

    def test_executed_and_failed_totals_mismatch(self):
        self.records["windows"].update(executed=3, failed=1)
        result = self.assert_windows_incomplete(["executed_total_mismatch", "failed_total_mismatch"])
        self.assertEqual(result["observed_executed"], 3)
        self.assertEqual(result["observed_failed"], 1)

    def test_first_linux_execution_with_three_passes_is_incomplete(self):
        self.expected["profile"] = "debug"
        digest = "12bbad48fd1fbe4c5776de967f70e1cb4afc024018d1795ef9ce606505bbaac5"
        self.expected["platforms"]["linux"]["registry_sha256"] = digest
        self.expected["revisions"] = {
            "root": "13b763eea0f7375e96178e5e55d22ebef8dcb117",
            "engine": "ecf906306ff94958aaf7e70481b09f51c37fbf46",
            "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
        }
        # The reviewed row fields are retained. The original receipt bytes and
        # its run identity are not available in this fixture.
        self.records = {"linux": {
            "schema": 1, "platform": "linux", "registry_sha256": digest,
            "executor_sha256": "f60d465fdc594c50052597679fe2bd518dc6ba7e594d1c39b8e7d0055c168fe2",
            "state": "FAIL", "selected": SELECTED.copy(), "executed": 4, "failed": 1,
            "results": [
                {
                    "id": case, "state": "FAIL" if exit_code else "PASS",
                    "process_started": True, "exit": exit_code, "log_sha256": log_digest,
                }
                for case, exit_code, log_digest in (
                    ("libraries-inventory", 1, "ca640ac9c54505e6a999f92ae0c9861fdd32ffe1a71ee498dd582215fb68c968"),
                    ("build-adapter-flag-argv", 0, "d03745dbf027a82eb021ea4d7470c8f98bf705c252a438180a05ad4673111941"),
                    ("build-vendor-patches", 0, "005aec1fa6fc7f00932f8000f2c7afb884b497b37c1af4d29b9c57a2a92c2342"),
                    ("n0-registry-inputs", 0, "22c517930357c38bd5888054e11529cff45429447dd0515d7b7a0dd0cd595f0b"),
                )
            ],
        }}
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["execution_proven"])
        linux = report["platforms"]["linux"]
        self.assertEqual(linux["observed_executed"], 4)
        self.assertEqual(linux["observed_failed"], 1)
        self.assertEqual(linux["observed_passing_rows"], 3)
        self.assertCountEqual(linux["differences"], [
            "receipt_state_mismatch", "failed_total_mismatch", "execution_row_mismatch:libraries-inventory",
        ])
        self.assertCountEqual(report["platforms"]["windows"]["differences"], [
            "identity_missing_or_invalid", "receipt_missing_or_invalid",
        ])

        self.records["linux"].update(state="PASS", failed=0)
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["platforms"]["linux"]["status"], "incomplete")
        self.assertEqual(report["platforms"]["linux"]["differences"], ["execution_row_mismatch:libraries-inventory"])

    def test_first_linux_plan_has_zero_execution(self):
        self.expected.update(profile="debug", mode="plan")
        linux_ids = SELECTED + [f"source-check-{i:02d}" for i in range(42)]
        self.expected["platforms"]["linux"]["selected"] = linux_ids
        self.expected["platforms"]["windows"]["selected"] = linux_ids[:-1]
        self.records = {"linux": {
            "schema": 1, "platform": "linux",
            "registry_sha256": self.expected["platforms"]["linux"]["registry_sha256"],
            "state": "PLAN_ONLY", "selected": linux_ids, "executed": 0, "failed": 0,
            "results": [
                {"id": case, "state": "PLANNED", "process_started": False} for case in linux_ids
            ],
        }}
        report = n0_comparison.compare(self.expected, *self.inputs())
        linux = report["platforms"]["linux"]
        self.assertEqual(linux["status"], "match")
        self.assertEqual(linux["observed_selected"], 46)
        self.assertEqual(linux["observed_executed"], 0)
        self.assertEqual(linux["observed_passing_rows"], 0)
        self.assertEqual(report["platforms"]["windows"]["expected_selected"], 45)
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["execution_proven"])

        windows_ids = self.expected["platforms"]["windows"]["selected"]
        self.records["windows"] = {
            **self.records["linux"],
            "platform": "windows",
            "registry_sha256": self.expected["platforms"]["windows"]["registry_sha256"],
            "selected": windows_ids,
            "results": self.records["linux"]["results"][:-1],
        }
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["status"], "match")
        self.assertFalse(report["execution_proven"])
        windows = report["platforms"]["windows"]
        self.assertEqual(windows["observed_selected"], 45)
        self.assertEqual(windows["observed_executed"], 0)
        self.assertEqual(windows["observed_passing_rows"], 0)

        self.records["windows"]["results"][0] = {
            "id": windows_ids[0], "state": "PLANNED", "process_started": True,
        }
        self.assert_windows_incomplete([f"plan_row_mismatch:{windows_ids[0]}"])

    def test_plan_distinct_from_execution(self):
        self.expected["mode"] = "plan"
        for record in self.records.values():
            record.update(state="PLAN_ONLY", executed=0, results=[
                {"id": case, "state": "PLANNED", "process_started": False}
                for case in SELECTED
            ])
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["status"], "match")
        self.assertFalse(report["execution_proven"])
        self.records["windows"]["results"][0]["log_sha256"] = "6" * 64
        self.assert_windows_incomplete(["plan_row_mismatch:libraries-inventory"])
        del self.records["windows"]["results"][0]["log_sha256"]
        self.expected["mode"] = "execute"
        report = n0_comparison.compare(self.expected, *self.inputs())
        self.assertEqual(report["status"], "incomplete")
        for result in report["platforms"].values():
            self.assertIn("receipt_state_mismatch", result["differences"])


if __name__ == "__main__":
    unittest.main()
