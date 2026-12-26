"""Round-trip driver controls for distinct headers, order, and failure status."""

import unittest

import test_world_driver_contracts as contracts


class RoundtripOrderTests(unittest.TestCase):
    def test_rejects_suite_header_table_and_exit_mutations(self):
        driver = contracts.graph.FIXTURES / "roundtrip.cpp"
        original = contracts.graph.source(driver)
        check = contracts.WorldDriverContractTests().assert_aggregate
        check("roundtrip", original)

        snapshot = '{ "authoring_snapshot", ::run_authoring_snapshot_cases },'
        reopen = '{ "history_reopen", ::run_history_reopen_cases },'
        image = '{ "authoring_image", ::run_authoring_image_cases },'
        conflict = '{ "authoring_image_conflict", ::run_authoring_image_conflict_cases },'
        changes = (
            ('#include "history_reopen_cases.h"', '#include "authoring_snapshot_cases.h"',
             "mandatory suite headers"),
            (f"{snapshot}\n\t{reopen}", f"{reopen}\n\t{snapshot}", "mandatory suite entries"),
            (image, "", "mandatory suite entries"),
            (conflict, "", "mandatory suite entries"),
            (image, f"{image}\n\t{image}", "mandatory suite entries"),
            (f"{image}\n\t{conflict}", f"{conflict}\n\t{image}", "mandatory suite entries"),
            ("return all_passed ? 0 : 1;", "return all_passed ? 0 : 0;", "main control flow"),
        )
        for old, new, expected in changes:
            with self.subTest(original=old, replacement=new):
                self.assertEqual(original.count(old), 1)
                with self.assertRaisesRegex(AssertionError, expected):
                    check("roundtrip", original.replace(old, new, 1))


if __name__ == "__main__":
    unittest.main()
