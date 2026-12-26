"""Source contract for the standalone tags fixture and its World archive."""

import re
import unittest

import test_native_world_graph as world_graph


TARGET = "egp-world-tags"
SUITES = ("tag_snapshot", "tag_lifetime", "tag_checkpoint", "tag_delta")
DIRECT_UNITS = (
    "tag_snapshot", "sparse_tags", "type_registry", "component_store", "component_snapshot",
    "checkpoint", "state_delta", "change_stream", "change_set", "query",
)
SUPPORT_HEADERS = ("component_state", "world_runtime", "runtime_tag_policy", "fixed_step", "lifecycle", "system_graph")
FIXTURE_HEADERS = tuple(world_graph.FIXTURES / f"{suite}_cases.h" for suite in SUITES)
DRIVER = world_graph.FIXTURES / "tags.cpp"
ARCHIVE = tuple(world_graph.WORLD / f"{name}.cpp" for name in ("world", "scheduler"))


class NativeTagsGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()
        self.fragment = world_graph.lua(world_graph.graph("tags"))
        self.body = self.graph.targets("tags", [TARGET])[TARGET]
        self.sources = [world_graph.WORLD / f"{name}.cpp" for name in DIRECT_UNITS] + [DRIVER]
        self.declared_headers = (
            [world_graph.WORLD / f"{name}.h" for name in (*DIRECT_UNITS, *SUPPORT_HEADERS)]
            + list(FIXTURE_HEADERS)
        )

    def assert_standalone(self, code, body):
        self.assertEqual(re.findall(r'\bset_kind\s*\(\s*"([^"]+)"\s*\)', body), ["binary"])
        defaults = r"\bset_default\s*\(\s*([^)]*?)\s*\)"
        self.assertEqual(re.findall(defaults, code), ["false"])
        self.assertEqual(re.findall(defaults, body), ["false"])
        dependency_calls = re.findall(r"\badd_deps\s*\(\s*([^)]*?)\s*\)", body)
        self.assertEqual(dependency_calls, ['"egp-world"'])
        self.assertNotRegex(
            code,
            r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(",
        )

    def test_closed_inputs_and_archive(self):
        sources = self.graph.entries(self.body, "add_files", self.sources)
        headers = self.graph.entries(self.body, "add_headerfiles", self.declared_headers)
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(archive, r'\bset_kind\("static"\)')
        archive_sources = self.graph.entries(archive, "add_files", ARCHIVE)
        self.assertTrue(set(sources).isdisjoint(archive_sources), "duplicated archive unit")
        self.assertEqual(
            self.graph.headers(sources + archive_sources),
            set(headers) | {unit.with_suffix(".h") for unit in ARCHIVE},
        )

    def test_binary_is_inactive_and_has_only_the_world_dependency(self):
        self.assert_standalone(self.fragment, self.body)

    def test_driver_and_four_fixture_bindings(self):
        code = world_graph.cpp(DRIVER)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M), [p.name for p in FIXTURE_HEADERS])
        table = re.search(r"constexpr Suite suites\[\]\s*=\s*\{(.*?)\};", code, re.S)
        self.assertIsNotNone(table, "missing suite table")
        entries = [
            f'{{ "{suite}", ::run_{suite}_cases }},'
            for suite in SUITES
        ]
        self.assertEqual(" ".join(table[1].split()), " ".join(entries))
        for suite, header in zip(SUITES, FIXTURE_HEADERS, strict=True):
            self.graph.function(world_graph.cpp(header), f"run_{suite}_cases")
        main = self.graph.function(code, "main")
        self.assertIn("for (const Suite &suite : suites)", main)
        self.assertEqual(main.count("suite.run()"), 1)
        self.assertIn('"native_world_tags: "', main)
        self.assertIn("return all_passed ? 0 : 1;", main)

    def test_graph_rejects_default_activation_external_link_and_extra_dependency(self):
        for original, replacement in (
            ("set_default(false)", "set_default(true)"),
            ('add_deps("egp-world")', 'add_deps("egp-world", "product")'),
            ('add_deps("egp-world")', 'add_deps("egp-world")\n    add_links("jolt")'),
        ):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_standalone(
                    self.fragment.replace(original, replacement, 1),
                    self.body.replace(original, replacement, 1),
                )

    def test_closed_units_reject_missing_extra_or_recompiled_archive_unit(self):
        for name, edit in (
            ("missing query", self.body.replace('path.join(world, "query.cpp"),', "", 1)),
            ("extra engine unit", self.body.replace('path.join(world, "query.cpp"),',
                              'path.join(world, "query.cpp"), path.join(world, "lifecycle.cpp"),', 1)),
            ("archive recompilation", self.body.replace('path.join(world, "query.cpp"),',
                              'path.join(world, "query.cpp"), path.join(world, "world.cpp"),', 1)),
        ):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                self.graph.entries(edit, "add_files", self.sources)


    def test_closed_headers_reject_missing_or_duplicate_runtime_tag_policy(self):
        entry = 'path.join(world, "runtime_tag_policy.h"),'
        self.assertEqual(self.body.count(entry), 1)
        for defect, replacement in (("missing", ""), ("duplicate", f"{entry}\n{entry}")):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.graph.entries(self.body.replace(entry, replacement, 1), "add_headerfiles", self.declared_headers)

if __name__ == "__main__":
    unittest.main()
