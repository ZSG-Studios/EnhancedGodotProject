"""Source contract for the standalone native references executable."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-references"
SUITES = (
    "authoring_reference authoring_selection authoring_availability prefab_reselection "
    "authoring_ancestry authoring_publication"
)
DIRECT_UNITS = (
    "documents document_history scene_operations inspector prefab_edits prefab_inspector "
    "authoring_reference authoring_availability authoring_selection authoring_publication "
    "cell_lifecycle level_transition "
    "fixed_step type_registry component_store component_snapshot sparse_tags tag_snapshot checkpoint"
)
SUPPORT_HEADERS = "field_migration component_state world_runtime runtime_tag_policy lifecycle system_graph cell_resume"
EPOCH_HEADER = "authoring_epoch_cases.h"
HELPER_HEADERS = ("cell_cases.h", EPOCH_HEADER, "prefab_inspector_cases.h", "prefab_definition_cases.h")
PUBLICATION_FIXTURE = world_graph.FIXTURES / "authoring_publication_cases.h"
ARCHIVE_UNITS = ("world.cpp", "scheduler.cpp")
DRIVER = world_graph.FIXTURES / "references.cpp"


class NativeReferencesGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_driver_contract(self, code):
        self.assertEqual(
            re.findall(world_graph.CPP_INCLUDE, code, re.M),
            [f"{name}_cases.h" for name in SUITES.split()],
        )
        read_cpp = world_graph.cpp
        with patch.object(world_graph, "cpp", side_effect=lambda path: code if path == DRIVER else read_cpp(path)):
            self.graph.driver(DRIVER, SUITES)

    def test_driver_requires_six_suites_in_order(self):
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_contract(driver)
        wrapper = self.graph.function(driver, "run_suite")
        self.assertIn("catch (...)", wrapper)
        self.assertIn('"native_world_references: "', wrapper)

    def assert_epoch_dispatch(self, publication_code):
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, publication_code, re.M).count(EPOCH_HEADER), 1)
        wrapper = self.graph.function(publication_code, "run_authoring_publication_cases")
        self.assertEqual(len(re.findall(r"\brun_authoring_epoch_cases\s*\(", wrapper)), 1)
        self.assertRegex(wrapper, r"\bconst bool epoch_passed = ::run_authoring_epoch_cases\(\);")
        self.assertRegex(wrapper, r"\breturn publication_passed && epoch_passed;")
        self.graph.function(world_graph.cpp(world_graph.FIXTURES / EPOCH_HEADER), "run_authoring_epoch_cases")

    def test_epoch_runs_within_publication(self):
        publication = world_graph.cpp(PUBLICATION_FIXTURE)
        self.assert_epoch_dispatch(publication)
        for old, new in (
            (f'#include "{EPOCH_HEADER}"', ""),
            ("run_authoring_epoch_cases", "run_missing_epoch_cases"),
            ("publication_passed && epoch_passed", "publication_passed"),
        ):
            with self.subTest(omitted=old):
                self.assertIn(old, publication)
                with self.assertRaises(AssertionError):
                    self.assert_epoch_dispatch(publication.replace(old, new, 1))

    def assert_fragment_contract(self, body):
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(
            body, r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\("
        )

        units = [world_graph.WORLD / f"{unit}.cpp" for unit in DIRECT_UNITS.split()]
        sources = [*units, DRIVER]
        headers = [unit.with_suffix(".h") for unit in units]
        headers.extend(world_graph.WORLD / f"{name}.h" for name in SUPPORT_HEADERS.split())
        headers.extend(world_graph.FIXTURES / f"{name}_cases.h" for name in SUITES.split())
        headers.extend(world_graph.FIXTURES / name for name in HELPER_HEADERS)
        self.graph.entries(body, "add_files", sources)
        self.graph.entries(body, "add_headerfiles", headers)

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / name for name in ARCHIVE_UNITS]
        self.graph.entries(base, "add_files", archive)
        self.assertTrue(set(sources).isdisjoint(archive))
        self.assertEqual(
            self.graph.headers(sources + archive),
            set(headers) | {unit.with_suffix(".h") for unit in archive},
        )

    def test_isolated_fragment_and_archive(self):
        fragment = world_graph.graph("references")
        self.assertNotRegex(world_graph.lua(fragment), r"\b(?:includes|import)\s*\(")
        body = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(body)

    def test_old_four_suite_driver_and_graph_rejected(self):
        driver = world_graph.cpp(DRIVER)
        body = self.graph.targets("references", [TARGET])[TARGET]
        old_driver = driver
        for suite in ("ancestry", "publication"):
            header = f'#include "authoring_{suite}_cases.h"\n'
            self.assertEqual(old_driver.count(header), 1)
            old_driver = old_driver.replace(header, "", 1)
            old_driver, count = re.subn(
                rf'^\s*const bool {suite}_passed = run_suite\("authoring_{suite}", ::run_authoring_{suite}_cases\);\n',
                "\n",
                old_driver,
                flags=re.M,
            )
            self.assertEqual(count, 1)
        self.assertIn("&& ancestry_passed && publication_passed", old_driver)
        old_driver = old_driver.replace("&& ancestry_passed && publication_passed", "", 1)
        with self.assertRaises(AssertionError):
            self.assert_driver_contract(old_driver)

        old_body = body
        for declaration in (
            'path.join(world, "authoring_publication.cpp"),',
            'path.join(world, "authoring_publication.h"),',
            'path.join(fixtures, "authoring_ancestry_cases.h"),',
            'path.join(fixtures, "authoring_publication_cases.h"),',
        ):
            self.assertEqual(old_body.count(declaration), 1)
            old_body = old_body.replace(declaration, "", 1)
        with self.assertRaises(AssertionError):
            self.assert_fragment_contract(old_body)

    def test_missing_resolver_cross_target_and_duplicate_provider_rejected(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        resolver = 'path.join(world, "authoring_reference.cpp"),'
        provider = 'path.join(world, "authoring_availability.cpp"),'
        dependency = 'add_deps("egp-world")'
        for name, original, replacement in (
            ("omitted resolver", resolver, ""),
            ("omitted publisher", 'path.join(world, "authoring_publication.cpp"),', ""),
            ("omitted epoch header", f'path.join(fixtures, "{EPOCH_HEADER}"),', ""),
            ("cross-target dependency", dependency, dependency + '\n    add_deps("egp-world-authoring-edits")'),
            ("duplicated provider", provider, f"{provider}\n        {provider}"),
            ("direct archive recompile", provider, f'{provider}\n        path.join(world, "world.cpp"),'),
        ):
            with self.subTest(name=name):
                self.assertEqual(body.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
