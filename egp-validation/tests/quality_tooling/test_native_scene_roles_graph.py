"""Portable source checks for the standalone native scene-roles link inputs."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


FRAGMENT = world_graph.graph("scene_roles")
DOCUMENTS = world_graph.WORLD / "documents.cpp"
MIGRATION = world_graph.WORLD / "field_migration.h"
DRIVER = world_graph.FIXTURES / "scene_roles.cpp"
CASES = world_graph.FIXTURES / "scene_role_cases.h"
OBSERVATION = world_graph.FIXTURES / "scene_role_observation.h"
MEMBERSHIP = world_graph.FIXTURES / "scene_role_membership_cases.h"
DIRECT = (DOCUMENTS, DRIVER)
DECLARED = (DOCUMENTS.with_suffix(".h"), MIGRATION, CASES, OBSERVATION, MEMBERSHIP)
ARCHIVE = tuple(world_graph.WORLD / f"{name}.cpp" for name in ("world", "scheduler"))
ARCHIVE_HEADERS = tuple(path.with_suffix(".h") for path in ARCHIVE)
WORLD_HEADER = world_graph.WORLD / "world.h"
TERRAIN_IDENTITY = world_graph.WORLD / "terrain_identity.h"
EXTERNAL_LINK = r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\("


class NativeSceneRolesGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()
        self.body = self.graph.targets("scene_roles", ["egp-world-scene-roles"])["egp-world-scene-roles"]
        self.archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]

    def assert_graph(self, body, archive):
        self.assertEqual(re.findall(r"\badd_deps\s*\(([^)]*)\)", body), ['"egp-world"'])
        self.assertNotRegex(archive, r"\badd_deps\s*\(")
        self.assertNotRegex(body + archive, EXTERNAL_LINK)
        direct = self.graph.entries(body, "add_files", DIRECT)
        declared = self.graph.entries(body, "add_headerfiles", DECLARED)
        inherited = self.graph.entries(archive, "add_files", ARCHIVE)
        self.graph.entries(archive, "add_headerfiles", ())
        self.assertEqual(tuple(direct), DIRECT, "direct source order")
        self.assertEqual(tuple(declared), DECLARED, "declared header order")
        self.assertEqual(tuple(inherited), ARCHIVE, "archive source order")
        self.assertTrue(set(direct).isdisjoint(inherited))

    def test_exact_direct_and_archive_declarations(self):
        self.assertIn('set_kind("binary")', self.body)
        self.assertIn('set_kind("static")', self.archive)
        self.assertNotRegex(world_graph.lua(FRAGMENT), EXTERNAL_LINK)
        archive_setup = world_graph.lua(world_graph.graph("")).split('target("egp-world")', 1)[0]
        self.assertNotRegex(archive_setup, EXTERNAL_LINK)
        self.assertNotRegex(archive_setup, r"\badd_deps\s*\(")
        self.assert_graph(self.body, self.archive)

    def assert_quoted_header_closure(self):
        reached = self.graph.headers(DIRECT + ARCHIVE)
        self.assertEqual(reached, {*DECLARED, *ARCHIVE_HEADERS, TERRAIN_IDENTITY}, "reachable headers")
        self.assertEqual(len(reached), 8)
        terrain_origins = [
            path
            for path in (*DIRECT, *ARCHIVE, *sorted(reached))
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

    def test_migration_header_supplies_value_types_without_a_link_unit(self):
        self.assertIn("field_migration.h", re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(DOCUMENTS), re.M))
        header = world_graph.cpp(MIGRATION)
        for name in ("AuthoredField", "AuthoredFields", "OpaqueField"):
            self.assertRegex(header, rf"\b(?:struct|using) {name}\b")
        self.assertRegex(header, r"\bmigrate_fields\s*\(")
        for path in (*DIRECT, *ARCHIVE, *DECLARED, *ARCHIVE_HEADERS):
            if path != MIGRATION:
                self.assertNotRegex(world_graph.cpp(path), r"\bmigrate_fields\b", path.as_posix())

    def test_archive_and_declaration_mutations_fail(self):
        documents = 'path.join(world, "documents.cpp")'
        driver = 'path.join(fixtures, "scene_roles.cpp")'
        migration = 'path.join(world, "field_migration.h")'
        observation = 'path.join(fixtures, "scene_role_observation.h")'
        membership = 'path.join(fixtures, "scene_role_membership_cases.h")'
        world = 'path.join(world, "world.cpp")'
        scheduler = 'path.join(world, "scheduler.cpp")'
        cases = (
            (self.body.replace(documents + ",", "", 1), self.archive, "documents.cpp"),
            (self.body.replace(migration + ",", "", 1), self.archive, "field_migration.h"),
            (re.sub(rf",\s*{re.escape(membership)}", "", self.body, count=1),
             self.archive, "scene_role_membership_cases.h"),
            (self.body.replace(membership, f"{membership}, {membership}", 1),
             self.archive, "add_headerfiles contains duplicate paths"),
            (self.body.replace(observation, "SWAP", 1).replace(membership, observation, 1)
             .replace("SWAP", membership, 1), self.archive, "declared header order"),
            (self.body.replace(documents, "SWAP", 1).replace(driver, documents, 1).replace("SWAP", driver, 1),
             self.archive, "direct source order"),
            (self.body, self.archive.replace(world, "SWAP", 1).replace(scheduler, world, 1).replace("SWAP", scheduler, 1),
             "archive source order"),
            (self.body.replace(documents, documents + ', path.join(world, "field_migration.cpp")', 1),
             self.archive, "field_migration.cpp"),
            (self.body.replace('add_deps("egp-world")', 'add_deps("egp-world", "gde")', 1),
             self.archive, "gde"),
        )
        for body, archive, error in cases:
            with self.subTest(error=error):
                self.assertNotEqual((body, archive), (self.body, self.archive))
                with self.assertRaisesRegex(AssertionError, re.escape(error)):
                    self.assert_graph(body, archive)

    def test_fragment_stays_inactive_outside_standalone_selector(self):
        self.assertEqual(re.findall(r"\bset_default\s*\(([^)]*)\)", world_graph.lua(FRAGMENT)), ["false"])
        self.assert_registration(world_graph.lua(Path("xmake.lua")))

    def assert_registration(self, root):
        selector = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n(.*?)^[ \t]*return[ \t]*\nend\b',
            root, re.M | re.S,
        )
        self.assertIsNotNone(selector)
        self.assertLess(selector.end(), root.index('"egp-engine/xmake.lua"'))
        fragment = FRAGMENT.as_posix()
        self.assertNotIn(fragment, root[:selector.start()] + root[selector.end():])
        include = f'includes("{fragment}")'
        self.assertEqual(root.count(fragment), 1, "expected exactly one scene-role registration")
        self.assertIn(include, selector[1], "scene-role registration must be in the standalone selector")
        self.assertLess(selector[1].index('includes("egp-tools/xmake/native_world.lua")'),
                        selector[1].index(include), "archive must be registered before the scene-role target")

    def test_omitted_duplicate_or_reordered_registration_is_rejected(self):
        root = world_graph.lua(Path("xmake.lua"))
        include = f'includes("{FRAGMENT.as_posix()}")'
        archive = 'includes("egp-tools/xmake/native_world.lua")'
        for changed, error in (
            (root.replace(include, "", 1), "exactly one scene-role registration"),
            (root.replace(include, f"{include}\n    {include}", 1), "exactly one scene-role registration"),
            (root.replace(include, "", 1).replace(archive, f"{include}\n    {archive}", 1),
             "archive must be registered before"),
        ):
            with self.subTest(error=error):
                self.assertNotEqual(changed, root)
                with self.assertRaisesRegex(AssertionError, error):
                    self.assert_registration(changed)
