"""Source contract for the isolated prefab fixture and its World archive."""

import re
import unittest

import test_native_world_graph as world_graph


TARGET = "egp-world-prefab"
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
        self.graph.entries(body, "add_files", sources)
        self.graph.entries(body, "add_headerfiles", declared)

        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(archive, r'\bset_kind\("static"\)')
        archive_sources = [world_graph.WORLD / name for name in ARCHIVE_UNITS]
        self.graph.entries(archive, "add_files", archive_sources)
        self.assertTrue(set(sources).isdisjoint(archive_sources))
        self.assertEqual(
            self.graph.headers(sources + archive_sources),
            set(declared) | {unit.with_suffix(".h") for unit in archive_sources},
        )


if __name__ == "__main__":
    unittest.main()
