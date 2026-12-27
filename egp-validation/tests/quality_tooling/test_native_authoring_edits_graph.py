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
WORLD_HEADER = world_graph.WORLD / "world.h"
TERRAIN_IDENTITY = world_graph.WORLD / "terrain_identity.h"
UNITS = tuple(world_graph.WORLD / f"{unit}.cpp" for unit in DIRECT_UNITS)
SOURCES = (*UNITS, DRIVER)
DECLARED = (
    *(unit.with_suffix(".h") for unit in UNITS),
    *(world_graph.WORLD / name for name in SUPPORT_HEADERS),
    *(world_graph.FIXTURES / f"{suite}_cases.h" for suite in SUITES.split()),
    world_graph.FIXTURES / "prefab_definition_cases.h",
)
ARCHIVE = tuple(world_graph.WORLD / unit for unit in ("world.cpp", "scheduler.cpp"))
ARCHIVE_HEADERS = tuple(unit.with_suffix(".h") for unit in ARCHIVE)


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

        self.assertEqual(tuple(self.graph.entries(body, "add_files", SOURCES)), SOURCES, "direct source order")
        self.assertEqual(tuple(self.graph.entries(body, "add_headerfiles", DECLARED)), DECLARED, "declared header order")

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        self.assertEqual(tuple(self.graph.entries(base, "add_files", ARCHIVE)), ARCHIVE, "archive source order")
        self.graph.entries(base, "add_headerfiles", ())
        self.assertTrue(set(SOURCES).isdisjoint(ARCHIVE))

    def assert_quoted_header_closure(self):
        reached = self.graph.headers(SOURCES + ARCHIVE)
        self.assertEqual(reached, {*DECLARED, *ARCHIVE_HEADERS, TERRAIN_IDENTITY}, "reachable headers")
        self.assertEqual(len(reached), 13)
        terrain_origins = [
            path
            for path in (*SOURCES, *ARCHIVE, *sorted(reached))
            for name in re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(path), re.M)
            if name == TERRAIN_IDENTITY.name
        ]
        self.assertEqual(terrain_origins, [WORLD_HEADER], "expected one terrain identity include from world.h")

    def test_exact_quoted_header_closure(self):
        self.assert_quoted_header_closure()

    def test_missing_wrong_or_duplicate_terrain_identity_include_is_rejected(self):
        read_cpp = world_graph.cpp
        code = read_cpp(WORLD_HEADER)
        include = f'#include "{TERRAIN_IDENTITY.name}"'
        self.assertEqual(code.count(include), 1)
        for label, replacement, error in (
            ("omitted", "", "reachable headers"),
            ("wrong", '#include "scheduler.h"', "reachable headers"),
            ("duplicate", f"{include}\n{include}", "one terrain identity include"),
        ):
            changed = code.replace(include, replacement, 1)
            with self.subTest(change=label), patch.object(
                world_graph, "cpp", side_effect=lambda path: changed if path == WORLD_HEADER else read_cpp(path)
            ):
                with self.assertRaisesRegex(AssertionError, error):
                    self.assert_quoted_header_closure()


if __name__ == "__main__":
    unittest.main()
