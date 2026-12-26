"""Focused source contract for the standalone World roundtrip proof."""

from pathlib import Path
import re
import unittest

import test_native_world_graph as world_graph


SUITES = "authoring_snapshot history_reopen physics_pose registry_identity"
DIRECT_UNITS = (
    "documents document_history field_migration document_migration scene_operations inspector "
    "physics_pose component_store type_registry checkpoint component_snapshot fixed_step read_frame system_graph"
)
SUPPORT_HEADERS = "transform component_state world_runtime lifecycle"
TARGET = "egp-world-roundtrip"


class NativeRoundtripGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def test_driver_and_fixture_order(self):
        driver = world_graph.FIXTURES / "roundtrip.cpp"
        code = world_graph.cpp(driver)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M),
                         [f"{suite}_cases.h" for suite in SUITES.split()])
        self.graph.driver(driver, SUITES)
        main = self.graph.function(code, "main")
        self.assertEqual(main.count("suite.run()"), 1)
        self.assertIn('catch (...)', main)
        self.assertIn('"native_world_roundtrip: "', main)

    def test_declared_sources_headers_and_archive(self):
        fragment = world_graph.graph("roundtrip")
        self.assertTrue((world_graph.ROOT / fragment).is_file(), f"Missing fragment: {fragment}")
        body = self.graph.targets("roundtrip", [TARGET])[TARGET]
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(world_graph.lua(fragment),
                            r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(")

        units = [world_graph.WORLD / f"{name}.cpp"
                 for name in (*DIRECT_UNITS.split(), *world_graph.TAG_CHECKPOINT_UNITS)]
        source_paths = [*units, world_graph.FIXTURES / "roundtrip.cpp"]
        declared = [unit.with_suffix(".h") for unit in units]
        declared.extend(world_graph.WORLD / f"{name}.h" for name in SUPPORT_HEADERS.split())
        declared.extend(world_graph.FIXTURES / f"{name}_cases.h" for name in SUITES.split())
        declared.append(world_graph.FIXTURES / "document_migration_cases.h")
        declared.append(world_graph.WORLD / "runtime_tag_policy.h")
        self.graph.entries(body, "add_files", source_paths)
        self.graph.entries(body, "add_headerfiles", declared)

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / name for name in ("world.cpp", "scheduler.cpp")]
        self.graph.entries(base, "add_files", archive)
        self.assertFalse(set(source_paths).intersection(archive))
        headers = self.graph.headers(source_paths + archive)
        self.assertEqual(headers, set(declared) | {unit.with_suffix(".h") for unit in archive})
        for file in [*source_paths, *archive, *headers]:
            self.assertNotRegex(file.as_posix(), r"(?i)(?:jolt|services?|provider)")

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
