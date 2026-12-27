"""Synthetic normalized output cases for Services D."""

from hashlib import sha256
import unittest

from world_d_output import (
    ATTACHED_PREFIX, EXTENDED, EXTENDED_LINES, HEADLESS, HEADLESS_LINES,
    PARITY, PARITY_PASS, REFERENCE_PREFIX, matches_d_run_output,
    OUTPUT_CONTRACT_VERSION, compare_d_output, _SOURCE_BLOBS,
)


def parity_lines(attached=(22, 22, 22), reference=(11, 22, 22, 33, 44, 55, 55)):
    return [
        ATTACHED_PREFIX + " ".join(map(str, attached)),
        REFERENCE_PREFIX + " ".join(map(str, reference)),
        PARITY_PASS,
    ]


class WorldDOutputTests(unittest.TestCase):
    def test_complete_zero_diagnostic_shapes(self):
        for target, lines in (
            (EXTENDED, EXTENDED_LINES), (HEADLESS, HEADLESS_LINES), (PARITY, parity_lines()),
        ):
            with self.subTest(target=target):
                self.assertTrue(matches_d_run_output(target, lines, [], 0, 0))
                self.assertFalse(matches_d_run_output(target, lines, ["warning"], 0, 0))
                self.assertFalse(matches_d_run_output(target, lines, [], 1, 0))
                self.assertFalse(matches_d_run_output(target, lines, [], 0, 1))
                self.assertFalse(matches_d_run_output(target, lines, [], False, 0))
                self.assertFalse(matches_d_run_output(target, lines, None, 0, 0))

    def test_extended_requires_each_ordered_marker_and_rejects_failure(self):
        for index, line in enumerate(EXTENDED_LINES):
            with self.subTest(index=index):
                for replacement in ([], [line, line], [line.replace("PASS", "FAIL")],
                                    [line.replace("PASS", "FAIL (unexpected exception)")]):
                    observed = EXTENDED_LINES[:index] + replacement + EXTENDED_LINES[index + 1:]
                    self.assertFalse(matches_d_run_output(EXTENDED, observed, [], 0, 0))
        self.assertFalse(matches_d_run_output(EXTENDED, EXTENDED_LINES[::-1], [], 0, 0))

    def test_headless_rejects_missing_duplicate_and_failure_diagnostic(self):
        for lines in ([], HEADLESS_LINES * 2, ["native_world: failed check"]):
            self.assertFalse(matches_d_run_output(HEADLESS, lines, [], 0, 0))
        self.assertFalse(matches_d_run_output(HEADLESS, [], ["native_world: failed check"], 1, 0))

    def test_parity_requires_three_lines_in_exact_order(self):
        lines = parity_lines()
        for index, line in enumerate(lines):
            with self.subTest(index=index):
                self.assertFalse(matches_d_run_output(PARITY, lines[:index] + lines[index + 1:], [], 0, 0))
                self.assertFalse(matches_d_run_output(PARITY, lines[:index] + [line] + lines[index:], [], 0, 0))
        self.assertFalse(matches_d_run_output(PARITY, [lines[1], lines[0], lines[2]], [], 0, 0))

    def test_parity_rejects_missing_extra_malformed_and_overflow_values(self):
        good_attached = (22, 22, 22)
        good_reference = (11, 22, 22, 33, 44, 55, 55)
        for observed in (
            parity_lines(good_attached[:-1]), parity_lines((*good_attached, 22)),
            parity_lines(reference=good_reference[:-1]), parity_lines(reference=(*good_reference, 55)),
            parity_lines((22, "-1", 22)), parity_lines((22, "022", 22)),
            parity_lines(reference=(1 << 64, *good_reference[1:])),
        ):
            with self.subTest(observed=observed):
                self.assertFalse(matches_d_run_output(PARITY, observed, [], 0, 0))

    def test_parity_checks_each_witness_and_both_unchanged_checkpoints(self):
        for slot in range(3):
            attached = [22] * 3
            attached[slot] = 33
            self.assertFalse(matches_d_run_output(PARITY, parity_lines(attached), [], 0, 0))
        for reference in ((11, 22, 99, 33, 44, 55, 55), (11, 22, 22, 33, 44, 55, 99)):
            self.assertFalse(matches_d_run_output(PARITY, parity_lines(reference=reference), [], 0, 0))
        self.assertTrue(matches_d_run_output(PARITY, parity_lines(), [], 0, 0))


D_REVISIONS = {
    "root": "79d6640489a631838209207d4282dd05e1762c83",
    "engine": "aeb09b2f1d0733976c33ac4271b613ea8de03a56",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}


def observation(target, lines):
    return {
        "target": target,
        "profile": "linux-x86_64-debug",
        "revisions": D_REVISIONS.copy(),
        "source_blobs": _SOURCE_BLOBS[target].copy(),
        "stdout_lines": lines,
        "stderr_lines": [],
        "run_exit": 0,
        "diagnostics": 0,
    }


def compare(record):
    return compare_d_output(record, contract_version=OUTPUT_CONTRACT_VERSION)


class WorldDVersionedComparisonTests(unittest.TestCase):
    def test_catalog_matches_independently_reviewed_source_fingerprints(self):
        expected = {
            EXTENDED: (19, "a7f621ff6111def839264a369fcb613bbc4e47464add19a4e7289596adfe052e"),
            HEADLESS: (8, "549ed4bc220576b1f6e26a69530d2e0b8264119b261324909538fe5df545aaa9"),
            PARITY: (12, "643c7d920b02917f58f3e76383e0cc1d26851d6d31ad4a13f26e804b7c1b7a85"),
        }
        self.assertEqual(_SOURCE_BLOBS.keys(), expected.keys())
        for target, (count, digest) in expected.items():
            with self.subTest(target=target):
                sources = _SOURCE_BLOBS[target]
                data = "".join(f"{path}\t100644\t{blob}\n" for path, blob in sorted(sources.items()))
                self.assertEqual(len(sources), count)
                self.assertEqual(sha256(data.encode()).hexdigest(), digest)

    def test_exact_tuple_returns_output_match_only(self):
        for target, lines in ((EXTENDED, EXTENDED_LINES), (HEADLESS, HEADLESS_LINES), (PARITY, parity_lines())):
            with self.subTest(target=target):
                self.assertEqual(compare(observation(target, lines)), {"status": "output_match", "differences": []})

    def test_unknown_version_profile_or_revision_cannot_select_the_catalog(self):
        record = observation(EXTENDED, EXTENDED_LINES)
        for version in (None, True, "1", 2):
            self.assertEqual(
                compare_d_output(record, contract_version=version)["differences"], ["unknown_contract_version"],
            )
        for repo in D_REVISIONS:
            with self.subTest(repo=repo):
                revisions = {**D_REVISIONS, repo: "1" * 40}
                self.assertEqual(compare({**record, "revisions": revisions})["differences"], ["source_pin_unreviewed"])
        self.assertEqual(
            compare({**record, "profile": "linux-x86_64-release"})["differences"], ["target_or_profile_mismatch"],
        )
        self.assertEqual(
            compare({**record, "target": "egp-world-runtime"})["differences"], ["target_or_profile_mismatch"],
        )

    def test_rejects_each_missing_or_substituted_source_identity(self):
        for target, lines in ((EXTENDED, EXTENDED_LINES), (HEADLESS, HEADLESS_LINES), (PARITY, parity_lines())):
            record = observation(target, lines)
            for path in record["source_blobs"]:
                missing = record["source_blobs"].copy()
                del missing[path]
                for sources in (missing, {**record["source_blobs"], path: "1" * 40}):
                    with self.subTest(target=target, path=path):
                        self.assertEqual(
                            compare({**record, "source_blobs": sources})["differences"], ["source_blobs_mismatch"],
                        )
            extra = {**record["source_blobs"], "extra.cpp": "1" * 40}
            self.assertEqual(compare({**record, "source_blobs": extra})["differences"], ["source_blobs_mismatch"])

    def test_four_line_predecessor_and_malformed_parity_are_rejected_at_d(self):
        for target, lines in (
            (EXTENDED, EXTENDED_LINES[:-1]),
            (EXTENDED, [*EXTENDED_LINES, EXTENDED_LINES[-1]]),
            (PARITY, parity_lines((22, 22, 33))),
            (PARITY, parity_lines((22, 22))),
            (PARITY, parity_lines((22, 22, 22, 22))),
        ):
            with self.subTest(target=target, lines=lines):
                self.assertEqual(compare(observation(target, lines))["differences"], ["run_output_mismatch"])


if __name__ == "__main__":
    unittest.main()
