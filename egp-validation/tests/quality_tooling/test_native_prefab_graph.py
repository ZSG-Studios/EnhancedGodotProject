"""Source contract for the isolated prefab fixture and its World archive."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-prefab"
WORLD_HEADER = world_graph.WORLD / "world.h"
TERRAIN_IDENTITY = world_graph.WORLD / "terrain_identity.h"
SUITES = "prefab_edit prefab_definition"
DIRECT_UNITS = ("documents", "document_history", "inspector", "prefab_edits")
SUPPORT_HEADERS = ("field_migration.h", "scene_operations.h")
ARCHIVE_UNITS = ("world.cpp", "scheduler.cpp")
DRIVER = world_graph.FIXTURES / "prefab.cpp"


class NativePrefabGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def test_driver_requires_both_prefab_suites(self):
        driver_code = world_graph.cpp(DRIVER)
        self.assertEqual(
            re.findall(world_graph.CPP_INCLUDE, driver_code, re.M),
            [f"{name}_cases.h" for name in SUITES.split()],
        )
        self.graph.driver(DRIVER, SUITES)
        self.assertIn("catch (...)", self.graph.function(driver_code, "run_suite"))

    def test_isolated_sources_and_archive(self):
        fragment = world_graph.graph("prefab")
        body = self.graph.targets("prefab", [TARGET])[TARGET]
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(
            world_graph.lua(fragment),
            r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(",
        )

        units = [world_graph.WORLD / f"{name}.cpp" for name in DIRECT_UNITS]
        sources = [*units, DRIVER]
        declared = [unit.with_suffix(".h") for unit in units]
        declared.extend(world_graph.WORLD / name for name in SUPPORT_HEADERS)
        declared.extend(world_graph.FIXTURES / f"{name}_cases.h" for name in SUITES.split())
        direct = self.graph.entries(body, "add_files", sources)
        declared = self.graph.entries(body, "add_headerfiles", declared)

        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(archive, r'\bset_kind\("static"\)')
        archive_sources = [world_graph.WORLD / name for name in ARCHIVE_UNITS]
        inherited = self.graph.entries(archive, "add_files", archive_sources)
        self.assertTrue(set(direct).isdisjoint(inherited))
        self.assertEqual((len(direct), len(declared), len(inherited)), (5, 8, 2))
        self.assert_terrain_header_closure(direct, declared, inherited)

        original_cpp = world_graph.cpp
        world = original_cpp(WORLD_HEADER)
        edge = '#include "terrain_identity.h"'
        self.assertEqual(world.count(edge), 1)
        for replacement in ("", '#include "component_state.h"', edge + "\n" + edge):
            with self.subTest(terrain_include=replacement):
                mutant = world.replace(edge, replacement, 1)
                with patch.object(world_graph, "cpp", side_effect=lambda path: mutant if path == WORLD_HEADER else original_cpp(path)):
                    if "component_state.h" in replacement:
                        self.assertEqual(len(self.graph.headers(direct + inherited)), 11)
                    with self.assertRaises(AssertionError):
                        self.assert_terrain_header_closure(direct, declared, inherited)

        unexpected = body.replace("add_headerfiles(", 'add_headerfiles(path.join(world, "terrain_identity.h"),', 1)
        self.assertNotEqual(unexpected, body)
        with self.assertRaisesRegex(AssertionError, "terrain_identity.h"):
            self.graph.entries(unexpected, "add_headerfiles", declared)

    def assert_terrain_header_closure(self, direct, declared, inherited):
        archive_headers = {path.with_suffix(".h") for path in inherited} | {TERRAIN_IDENTITY}
        self.assertEqual(self.graph.headers(inherited), archive_headers)
        self.assertNotIn(TERRAIN_IDENTITY, declared)
        reachable = self.graph.headers(direct + inherited)
        self.assertEqual(len(reachable), 11)
        self.assertEqual(reachable, set(declared) | archive_headers)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(WORLD_HEADER), re.M).count(TERRAIN_IDENTITY.name), 1)


if __name__ == "__main__":
    unittest.main()
