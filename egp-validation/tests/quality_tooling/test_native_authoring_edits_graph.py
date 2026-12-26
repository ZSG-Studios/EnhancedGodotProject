"""Focused source contract for the isolated authoring-edits proof."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-authoring-edits"
SUITES = "history_branch prefab_inspector"
DRIVER = world_graph.FIXTURES / "authoring_edits.cpp"
DIRECT_UNITS = ("documents", "document_history", "inspector", "prefab_edits", "prefab_inspector")
SUPPORT_HEADERS = ("field_migration.h", "scene_operations.h")
ARCHIVE_UNITS = ("world.cpp", "scheduler.cpp")


class NativeAuthoringEditsGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_driver_contract(self, code):
        expected_headers = [f"{suite}_cases.h" for suite in SUITES.split()]
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M), expected_headers)
        read_cpp = world_graph.cpp
        with patch.object(world_graph, "cpp", side_effect=lambda path: code if path == DRIVER else read_cpp(path)):
            self.graph.driver(DRIVER, SUITES)

    def test_driver_binds_both_fixtures_once(self):
        code = world_graph.cpp(DRIVER)
        self.assert_driver_contract(code)
        wrapper = self.graph.function(code, "run_suite")
        self.assertIn("catch (...)", wrapper)
        self.assertIn('"native_world_authoring_edits: "', wrapper)

    def test_missing_or_repeated_fixture_is_rejected(self):
        code = world_graph.cpp(DRIVER)
        calls = re.findall(r'^[ \t]*const bool \w+ = run_suite\("[^"]+", ::run_\w+_cases\);$', code, re.M)
        self.assertEqual(len(calls), 2)
        for call in calls:
            for change, replacement in (("removed", ""), ("repeated", f"{call}\n{call}")):
                with self.subTest(call=call.strip(), change=change), self.assertRaises(AssertionError):
                    self.assert_driver_contract(code.replace(call, replacement, 1))
        for suite in SUITES.split():
            header = f'#include "{suite}_cases.h"'
            for change, replacement in (("removed", ""), ("repeated", f"{header}\n{header}")):
                with self.subTest(header=header, change=change), self.assertRaises(AssertionError):
                    self.assert_driver_contract(code.replace(header, replacement, 1))

    def test_source_paths_archive_and_inactive_default(self):
        fragment = world_graph.graph("authoring_edits")
        body = self.graph.targets("authoring_edits", [TARGET])[TARGET]
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_includedirs\s*\(\s*(\w+)\s*\)', body), ["engine"])
        self.assertEqual(len(re.findall(r"\badd_includedirs\s*\(", body)), 1)
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(
            world_graph.lua(fragment),
            r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(",
        )

        units = [world_graph.WORLD / f"{unit}.cpp" for unit in DIRECT_UNITS]
        sources = [*units, DRIVER]
        headers = [unit.with_suffix(".h") for unit in units]
        headers.extend(world_graph.WORLD / name for name in SUPPORT_HEADERS)
        headers.extend(world_graph.FIXTURES / f"{suite}_cases.h" for suite in SUITES.split())
        headers.append(world_graph.FIXTURES / "prefab_definition_cases.h")
        self.graph.entries(body, "add_files", sources)
        self.graph.entries(body, "add_headerfiles", headers)

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / unit for unit in ARCHIVE_UNITS]
        self.graph.entries(base, "add_files", archive)
        self.assertTrue(set(sources).isdisjoint(archive))
        self.assertEqual(
            self.graph.headers(sources + archive),
            set(headers) | {unit.with_suffix(".h") for unit in archive},
        )


if __name__ == "__main__":
    unittest.main()
