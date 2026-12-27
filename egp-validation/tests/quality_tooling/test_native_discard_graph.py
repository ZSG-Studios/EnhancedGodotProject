"""Portable source contract for the standalone native discard graph."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-discard"
FRAGMENT = world_graph.graph("discard")
DRIVER = world_graph.FIXTURES / "authoring_discard.cpp"
SUITES = (
    "authoring_discard",
    "authoring_discard_rejection",
    "authoring_discard_panel",
    "authoring_budget",
    "scene_role_history",
    "scene_role_migration",
)
FIXTURE_HEADERS = tuple(f"{suite}_cases.h" for suite in SUITES)
SOURCES = [
    world_graph.WORLD / f"{name}.cpp"
    for name in ("documents", "document_history", "field_migration", "document_migration", "inspector")
] + [DRIVER]
HEADERS = [unit.with_suffix(".h") for unit in SOURCES[:-1]] + [
    world_graph.WORLD / name for name in ("scene_operations.h", "authoring_image.h", "authoring_record.h")
] + [
    world_graph.FIXTURES / name
    for name in (*FIXTURE_HEADERS, "scene_role_record_cases.h", "authoring_image_cases.h",
                 "authoring_image_conflict_cases.h",
                 "authoring_snapshot_cases.h", "document_migration_cases.h")
]
ARCHIVE = [world_graph.WORLD / name for name in ("world.cpp", "scheduler.cpp")]
REGISTRATION = r"native_world_discard|egp-world-discard|authoring_discard\.cpp"
INCLUDE = f'includes("{FRAGMENT.as_posix()}")'


class NativeDiscardGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_terrain_identity_edge(self, world, identity):
        includes = r'(?m)^\s*#\s*include\s*([<"][^>"\n]+[>"])'
        world_paths = re.findall(includes, world)
        self.assertEqual([path for path in world_paths if "terrain" in path.lower()], ['"terrain_identity.h"'])
        self.assertFalse(any(re.search(r"fastnoise|fastsimd|vendor", path, re.I) for path in world_paths))
        self.assertEqual(re.findall(includes, identity), ["<array>", "<cstdint>"])

    def assert_fragment_contract(self, body):
        self.assertEqual(re.findall(r'\bset_kind\("([^"]+)"\)', body), ["binary"])
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(body, r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires)\s*\(")
        direct = self.graph.entries(body, "add_files", SOURCES)
        declared = self.graph.entries(body, "add_headerfiles", HEADERS)
        self.assertEqual(declared, HEADERS, "discard header declaration order")
        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = self.graph.entries(base, "add_files", ARCHIVE)
        self.assertTrue(set(direct).isdisjoint(archive))
        identity = world_graph.WORLD / "terrain_identity.h"
        self.assert_terrain_identity_edge(world_graph.cpp(world_graph.WORLD / "world.h"), world_graph.cpp(identity))
        reachable = self.graph.headers(direct + archive)
        self.assertEqual(reachable, set(HEADERS) | {unit.with_suffix(".h") for unit in archive} | {identity})
        self.assertEqual((len(direct), len(archive), len(declared), len(reachable)), (6, 2, 19, 22))

    def assert_driver_contract(self, code):
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M), list(FIXTURE_HEADERS))
        read_cpp = world_graph.cpp
        with patch.object(world_graph, "cpp", side_effect=lambda path: code if path == DRIVER else read_cpp(path)):
            self.graph.driver(DRIVER, " ".join(SUITES))

    def assert_root_contract(self, root):
        selector = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n'
            r'(.*?)^[ \t]*return[ \t]*\nend\b',
            root, re.M | re.S,
        )
        self.assertIsNotNone(selector)
        self.assertLess(selector.end(), root.index('add_rules("egp.pathmap")'))
        self.assertNotRegex(root[:selector.start()] + root[selector.end():], REGISTRATION)
        world = selector[1]
        if re.search(REGISTRATION, world):
            self.assertEqual(len(re.findall(REGISTRATION, world)), 1)
            include_line = r'^\s*(includes\("[^"]+"\))\s*$'
            includes = re.findall(include_line, world, re.M)
            self.assertEqual(re.sub(include_line, "", world, flags=re.M).strip(), "")
            self.assertIn(INCLUDE, includes)
            self.assertLess(includes.index('includes("egp-tools/xmake/native_world.lua")'), includes.index(INCLUDE))

    def test_standalone_graph_and_archive_closure(self):
        self.assertNotRegex(world_graph.lua(FRAGMENT), r"\b(?:includes|import)\s*\(")
        body = self.graph.targets("discard", [TARGET])[TARGET]
        self.assert_fragment_contract(body)
        provider = 'path.join(world, "inspector.cpp"),'
        for replacement in ("", provider + '\n        path.join(world, "world.cpp"),'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_fragment_contract(body.replace(provider, replacement, 1))

    def test_terrain_identity_is_only_reached_through_world(self):
        world = world_graph.cpp(world_graph.WORLD / "world.h")
        identity = world_graph.cpp(world_graph.WORLD / "terrain_identity.h")
        edge = '#include "terrain_identity.h"'
        self.assertEqual(world.count(edge), 1)
        self.assert_terrain_identity_edge(world, identity)
        graph = self.graph.targets("discard", [TARGET])[TARGET]
        explicit = graph.replace('add_headerfiles(', 'add_headerfiles(path.join(world, "terrain_identity.h"), ', 1)
        self.assertNotEqual(graph, explicit)
        with self.assertRaisesRegex(AssertionError, "add_headerfiles"):
            self.assert_fragment_contract(explicit)
        for replacement in ("", '#include "other/terrain_identity.h"',
                            "#include <FastNoise/FastNoise.h>\n" + edge):
            changed = world.replace(edge, replacement, 1)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_terrain_identity_edge(changed, identity)
        for replacement in ("#include <FastNoise/FastNoise.h>", '#include "terrain_sampler.h"'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_terrain_identity_edge(world, identity.replace("#include <array>", replacement, 1))

    def test_role_headers_are_required_in_order(self):
        body = self.graph.targets("discard", [TARGET])[TARGET]
        role_headers = ("authoring_record.h", "scene_role_history_cases.h", "scene_role_migration_cases.h",
                        "scene_role_record_cases.h", "authoring_image_cases.h")
        for name in role_headers:
            base = "world" if name == "authoring_record.h" else "fixtures"
            entry = f'path.join({base}, "{name}")'
            self.assertEqual(body.count(entry), 1)
            with self.subTest(header=name), self.assertRaisesRegex(AssertionError, "add_headerfiles"):
                self.assert_fragment_contract(body.replace(f"        {entry},\n", "", 1))

        first = '"scene_role_history_cases.h"'
        second = '"scene_role_migration_cases.h"'
        swapped = body.replace(first, '"swap.h"', 1).replace(second, first, 1).replace('"swap.h"', second, 1)
        with self.assertRaisesRegex(AssertionError, "header declaration order"):
            self.assert_fragment_contract(swapped)

    def test_driver_has_six_ordered_suites(self):
        code = world_graph.cpp(DRIVER)
        self.assert_driver_contract(code)
        lines = [line for line in code.splitlines(keepends=True) if "= run_suite(" in line]
        self.assertEqual(len(lines), len(SUITES))
        final_pair = "".join(lines[-2:])
        for replacement in (lines[-2], lines[-1], "".join(reversed(lines[-2:]))):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(final_pair, replacement, 1))

    def test_registration_is_world_only(self):
        root = world_graph.lua(Path("xmake.lua"))
        self.assert_root_contract(root)
        self.graph.test_legacy_source_discovery_excludes_world()
        for file in (world_graph.ROOT / world_graph.GRAPHS).glob("native_*.lua"):
            if file.name != FRAGMENT.name:
                self.assertNotRegex(world_graph.lua(file.relative_to(world_graph.ROOT)), REGISTRATION)
        base_include = 'includes("egp-tools/xmake/native_world.lua")'
        if INCLUDE not in root:
            self.assertEqual(root.count(base_include), 1)
            self.assert_root_contract(root.replace(base_include, f"{base_include}\n    {INCLUDE}", 1))

        marker = 'add_rules("egp.pathmap")'
        with self.assertRaises(AssertionError):
            self.assert_root_contract(root.replace(marker, f"{INCLUDE}\n{marker}", 1))


if __name__ == "__main__":
    unittest.main()
