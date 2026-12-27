"""Focused source contract for the standalone World roundtrip proof."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


SUITES = (
    "authoring_snapshot history_reopen physics_pose registry_identity "
    "authoring_image authoring_image_conflict"
)
IMAGE_WRAPPERS = {"authoring_image": "run", "authoring_image_conflict": "roundtrip_conflicts"}
DIRECT_UNITS = (
    "documents document_history field_migration document_migration scene_operations inspector "
    "physics_pose component_store type_registry checkpoint tag_snapshot sparse_tags component_snapshot fixed_step read_frame system_graph"
)
DECLARED_WORLD_HEADERS = (
    "documents document_history field_migration document_migration scene_operations inspector "
    "physics_pose transform component_store type_registry checkpoint runtime_tag_policy tag_snapshot sparse_tags "
    "component_snapshot component_state fixed_step read_frame system_graph world_runtime lifecycle authoring_image"
)
DECLARED_FIXTURES = (
    "authoring_snapshot_cases.h", "history_reopen_cases.h", "document_migration_cases.h", "physics_pose_cases.h",
    "registry_identity_cases.h", "authoring_image_cases.h", "authoring_image_conflict_cases.h",
)
TARGET = "egp-world-roundtrip"


class NativeRoundtripGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_driver_and_fixture_order(self):
        driver = world_graph.FIXTURES / "roundtrip.cpp"
        code = world_graph.cpp(driver)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M),
                         [f"{suite}_cases.h" for suite in SUITES.split()])
        self.graph.driver(driver, SUITES)
        main = self.graph.function(code, "main")
        self.assertEqual(main.count("suite.run()"), 1)
        self.assertIn('catch (...)', main)
        self.assertIn('"native_world_roundtrip: "', main)
        self.assertRegex(main, r'catch\s*\(\.\.\.\)\s*\{\s*result = "FAIL \(unexpected exception\)";')
        for suite, helper in IMAGE_WRAPPERS.items():
            fixture = world_graph.cpp(world_graph.FIXTURES / f"{suite}_cases.h")
            wrapper = self.graph.function(fixture, f"run_{suite}_cases")
            self.assertEqual(
                wrapper.strip(),
                f"return egp::native_world_test::{suite}_cases::{helper}();",
            )
            self.graph.function(fixture, helper)

    def test_driver_and_fixture_order(self):
        self.assert_driver_and_fixture_order()

    def assert_rejects_fixture_mutation(self, path, original, replacement):
        read = world_graph.cpp
        self.assertEqual(read(path).count(original), 1)

        def mutated(candidate):
            source = read(candidate)
            return source.replace(original, replacement, 1) if candidate == path else source

        with patch.object(world_graph, "cpp", side_effect=mutated):
            with self.assertRaises(AssertionError):
                self.assert_driver_and_fixture_order()

    def test_rejects_removed_duplicate_or_reordered_image_dispatch_and_ignored_failure(self):
        driver = world_graph.FIXTURES / "roundtrip.cpp"
        image = '{ "authoring_image", ::run_authoring_image_cases },'
        conflict = '{ "authoring_image_conflict", ::run_authoring_image_conflict_cases },'
        ordered = f"{image}\n\t{conflict}"
        for original, replacement in (
            (image, ""),
            (conflict, ""),
            (image, f"{image}\n\t{image}"),
            (ordered, f"{conflict}\n\t{image}"),
            ("all_passed = all_passed && passed;", "all_passed = true;"),
        ):
            with self.subTest(original=original, replacement=replacement):
                self.assert_rejects_fixture_mutation(driver, original, replacement)

    def test_rejects_bypassed_image_fixture_wrappers(self):
        for suite, helper in IMAGE_WRAPPERS.items():
            path = world_graph.FIXTURES / f"{suite}_cases.h"
            with self.subTest(suite=suite, bypass="wrapper"):
                self.assert_rejects_fixture_mutation(
                    path, f"return egp::native_world_test::{suite}_cases::{helper}();", "return true;",
                )
            with self.subTest(suite=suite, bypass="case"):
                body = self.graph.function(world_graph.cpp(path), helper)
                self.assert_rejects_fixture_mutation(path, body, "\n\treturn true;\n")

    def assert_declared_sources_headers_and_archive(self, body):
        fragment = world_graph.graph("roundtrip")
        self.assertTrue((world_graph.ROOT / fragment).is_file(), f"Missing fragment: {fragment}")
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(world_graph.lua(fragment),
                            r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(")

        source_paths = [world_graph.WORLD / f"{name}.cpp" for name in DIRECT_UNITS.split()]
        source_paths.append(world_graph.FIXTURES / "roundtrip.cpp")
        declared = [world_graph.WORLD / f"{name}.h" for name in DECLARED_WORLD_HEADERS.split()]
        declared.extend(world_graph.FIXTURES / name for name in DECLARED_FIXTURES)
        direct_paths = self.graph.entries(body, "add_files", source_paths)
        declared_paths = self.graph.entries(body, "add_headerfiles", declared)
        self.assertEqual(direct_paths, source_paths)
        self.assertEqual(declared_paths, declared)

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / name for name in ("world.cpp", "scheduler.cpp")]
        archive_paths = self.graph.entries(base, "add_files", archive)
        self.assertEqual(archive_paths, archive)
        archive_headers = {unit.with_suffix(".h") for unit in archive}
        archive_headers.add(world_graph.WORLD / "terrain_identity.h")
        self.assertEqual(self.graph.headers(archive_paths), archive_headers)
        world_includes = re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(world_graph.WORLD / "world.h"), re.M)
        self.assertEqual(world_includes.count("terrain_identity.h"), 1)
        self.assertFalse(set(direct_paths).intersection(archive_paths))
        self.assertFalse(set(declared_paths).intersection(archive_headers))
        self.assertEqual(len(direct_paths), 17)
        self.assertEqual(len(declared_paths), 29)
        units = direct_paths + archive_paths
        self.assertEqual(len(units), 19)
        headers = self.graph.headers(units)
        self.assertEqual(len(headers), 32)
        self.assertEqual(headers, set(declared_paths) | archive_headers)
        for file in [*units, *headers]:
            self.assertNotRegex(file.as_posix(), r"(?i)(?:jolt|services?|provider)")

    def test_declared_sources_headers_and_archive(self):
        self.assert_declared_sources_headers_and_archive(self.graph.targets("roundtrip", [TARGET])[TARGET])

    def test_rejects_dropped_image_header_declarations(self):
        body = self.graph.targets("roundtrip", [TARGET])[TARGET]
        for group, header in (
            ("world", "authoring_image.h"),
            ("fixtures", "authoring_image_cases.h"),
            ("fixtures", "authoring_image_conflict_cases.h"),
        ):
            with self.subTest(header=header):
                entry = f'path.join({group}, "{header}")'
                mutated, count = re.subn(rf",\s*{re.escape(entry)}", "", body)
                self.assertEqual(count, 1)
                with self.assertRaisesRegex(AssertionError, re.escape(header)):
                    self.assert_declared_sources_headers_and_archive(mutated)

    def test_archive_rejects_missing_substituted_or_vendor_terrain_identity(self):
        body = self.graph.targets("roundtrip", [TARGET])[TARGET]
        world = world_graph.WORLD / "world.h"
        include = '#include "terrain_identity.h"'
        read = world_graph.source
        self.assertEqual(read(world).count(include), 1)
        for replacement in ("", '#include "type_registry.h"', '#include "thirdparty/zstd/zstd.h"',
                            f"{include}\n{include}"):
            def altered(path):
                source = read(path)
                return source.replace(include, replacement, 1) if path == world else source

            with self.subTest(replacement=replacement), patch.object(world_graph, "source", side_effect=altered):
                with self.assertRaises(AssertionError):
                    self.assert_declared_sources_headers_and_archive(body)

    def test_root_include_follows_archive_when_activated(self):
        root = world_graph.lua(Path("xmake.lua"))
        fragment = f'includes("{world_graph.graph("roundtrip").as_posix()}")'
        selector = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n(.*?)^[ \t]*return[ \t]*\nend\b',
            root, re.M | re.S,
        )
        self.assertIsNotNone(selector)
        if world_graph.graph("roundtrip").as_posix() not in root:
            print(f"{TARGET}: source fragment present, pending standalone root include", flush=True)
            return
        self.assertEqual(root.count(world_graph.graph("roundtrip").as_posix()), 1)
        base = 'includes("egp-tools/xmake/native_world.lua")'
        self.assertIn(base, selector[1])
        self.assertIn(fragment, selector[1])
        self.assertLess(selector[1].index(base), selector[1].index(fragment))


if __name__ == "__main__":
    unittest.main()
