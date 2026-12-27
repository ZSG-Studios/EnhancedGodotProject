"""Source contract for the standalone scheduler parity target."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-parity"
WORLD_HEADER = world_graph.WORLD / "world.h"
TERRAIN_IDENTITY = world_graph.WORLD / "terrain_identity.h"
DRIVER = world_graph.FIXTURES / "parity.cpp"
FIXTURE = world_graph.FIXTURES / "scheduler_parity_cases.h"
ORACLE = world_graph.FIXTURES / "oracle_cases.h"
LIFECYCLE = world_graph.WORLD / "lifecycle.cpp"
ARCHIVE = tuple(world_graph.WORLD / f"{name}.cpp" for name in ("world", "scheduler"))
SOURCES = (LIFECYCLE, DRIVER)
HEADERS = (LIFECYCLE.with_suffix(".h"), FIXTURE, ORACLE)


class NativeParityGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()
        self.fragment = world_graph.graph("parity")
        self.body = self.graph.targets("parity", [TARGET])[TARGET]

    def test_closed_sources_headers_and_archive(self):
        direct = self.graph.entries(self.body, "add_files", SOURCES)
        declared = self.graph.entries(self.body, "add_headerfiles", HEADERS)
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(archive, r'\bset_kind\("static"\)')
        inherited = self.graph.entries(archive, "add_files", ARCHIVE)
        self.assertTrue(set(direct).isdisjoint(inherited))
        self.assertEqual((len(direct), len(declared), len(inherited)), (2, 3, 2))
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
                        self.assertEqual(len(self.graph.headers(direct + inherited)), 6)
                    with self.assertRaises(AssertionError):
                        self.assert_terrain_header_closure(direct, declared, inherited)

        unexpected = self.body.replace("add_headerfiles(", 'add_headerfiles(path.join(world, "terrain_identity.h"),', 1)
        self.assertNotEqual(unexpected, self.body)
        with self.assertRaisesRegex(AssertionError, "terrain_identity.h"):
            self.graph.entries(unexpected, "add_headerfiles", HEADERS)

    def assert_terrain_header_closure(self, direct, declared, inherited):
        archive_headers = {path.with_suffix(".h") for path in inherited} | {TERRAIN_IDENTITY}
        self.assertEqual(self.graph.headers(inherited), archive_headers)
        self.assertNotIn(TERRAIN_IDENTITY, declared)
        reachable = self.graph.headers(direct + inherited)
        self.assertEqual(len(reachable), 6)
        self.assertEqual(reachable, set(declared) | archive_headers)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(WORLD_HEADER), re.M).count(TERRAIN_IDENTITY.name), 1)

    def test_lifecycle_unit_is_required(self):
        without_lifecycle, count = re.subn(r'\s*path\.join\(world, "lifecycle\.cpp"\),', "", self.body)
        self.assertEqual(count, 1)
        with self.assertRaisesRegex(AssertionError, "lifecycle.cpp"):
            self.graph.entries(without_lifecycle, "add_files", SOURCES)

    def test_oracle_header_is_required(self):
        without_oracle, count = re.subn(
            r',\s*path\.join\(fixtures, "oracle_cases\.h"\)', "", self.body,
        )
        self.assertEqual(count, 1)
        with self.assertRaisesRegex(AssertionError, "oracle_cases.h"):
            self.graph.entries(without_oracle, "add_headerfiles", HEADERS)

    def test_platform_flags_and_inactive_standalone_route(self):
        fragment = world_graph.lua(self.fragment)
        self.assertIn('set_kind("binary")', self.body)
        self.assertEqual(re.findall(r"\bset_default\s*\(([^)]*)\)", fragment), ["false"])
        self.assertEqual(re.findall(r"\badd_deps\s*\(([^)]*)\)", fragment), ['"egp-world"'])
        self.assertNotRegex(fragment, r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\(")
        self.assertIn('set_languages("cxx23")', self.body)
        self.assertIn('set_exceptions("cxx")', self.body)
        self.assertIn("add_includedirs(engine)", self.body)
        self.assertRegex(self.body, r'if is_plat\("linux"\) then\s+add_cxxflags\("-pthread"\)\s+'
                                   r'add_ldflags\("-pthread"\)\s+elseif is_plat\("windows"\) then')
        self.assertIn('set_runtimes(is_mode("debug") and "MDd" or "MD")', self.body)
        self.assertIn('add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})', self.body)
        self.assertIn('assert(os.host() == plat and ((plat == "windows" and arch == "x64")', self.body)
        self.assertIn('or (plat == "linux" and arch == "x86_64"))', self.body)

        archive = world_graph.lua(world_graph.graph(""))
        archive_body = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertIn("world_target()", archive_body)
        self.assertRegex(archive, r'if is_plat\("linux"\) then\s+add_cxxflags\("-pthread"\)')
        for setting in ('set_languages("cxx23")', 'set_exceptions("cxx")',
                        'set_runtimes(is_mode("debug") and "MDd" or "MD")'):
            self.assertIn(setting, archive)

        root = world_graph.lua(Path("xmake.lua"))
        selector = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n(.*?)^[ \t]*return[ \t]*\nend\b',
            root, re.M | re.S,
        )
        self.assertIsNotNone(selector)
        self.assertLess(selector.end(), root.index('"egp-engine/xmake.lua"'))
        name = self.fragment.as_posix()
        outside = root[:selector.start()] + root[selector.end():]
        self.assertNotIn(name, outside)
        if name in root:
            include = f'includes("{name}")'
            self.assertEqual(root.count(name), 1)
            self.assertIn(include, selector[1])
            self.assertLess(selector[1].index('includes("egp-tools/xmake/native_world.lua")'),
                            selector[1].index(include))

    def test_driver_calls_once_and_fails_closed(self):
        code = world_graph.cpp(DRIVER)
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, code, re.M), [FIXTURE.name])
        main = self.graph.function(code, "main")
        self.assertEqual(code.count("run_scheduler_parity_cases("), 1)
        self.assertIn("const bool passed = ::run_scheduler_parity_cases();", main)
        self.assertRegex(
            main, r'try\s*\{\s*const bool passed = ::run_scheduler_parity_cases\(\);\s*'
            r'''std::cout << "native_world_parity: scheduler_parity: " << \(passed \? "PASS" : "FAIL"\) << '\\n';\s*'''
            r'return passed \? EXIT_SUCCESS : EXIT_FAILURE;\s*\}\s*catch\s*\(\.\.\.\)\s*\{\s*'
            r'std::cout << "native_world_parity: scheduler_parity: FAIL \(unexpected exception\)\\n";\s*'
            r'return EXIT_FAILURE;',
        )
        self.assertNotIn("attached hashes", code)
        self.assertNotIn("reference hashes", code)

    def assert_ordered_fixture_output(self, code):
        wrapper = " ".join(self.graph.function(code, "run_scheduler_parity_cases").split())
        self.assertRegex(
            wrapper,
            r'if \(!exercise\(1, 0, serial\) \|\| !exercise\(2, 0, left\) \|\| '
            r'!exercise\(2, 1, right\)\) \{ std::cerr .*?; return false; \} '
            r'egp::oracle_test_detail::CheckpointHashes reference\{\}; '
            r'if \(!egp::oracle_test_detail::run_trace\(1, false, reference\)\) \{ return false; \} '
            r'if \(serial != reference\[1\] \|\| left != reference\[1\] \|\| right != reference\[1\]\) '
            r'\{ std::cerr .*?; return false; \} '
            r"""std::cout << "scheduler parity: attached hashes " << serial << ' ' << left << ' ' << right << '\\n'; """
            r'std::cout << "scheduler parity: reference hashes"; '
            r"""for \(const auto hash : reference\) \{ std::cout << ' ' << hash; \} std::cout << '\\n'; """
            r'return true;',
        )
        for label in ("attached", "reference"):
            self.assertEqual(code.count(f"scheduler parity: {label} hashes"), 1)

    def test_fixture_reports_both_hash_lines_only_after_oracle_comparison(self):
        code = world_graph.cpp(FIXTURE)
        self.assertIn(ORACLE.name, re.findall(world_graph.CPP_INCLUDE, code, re.M))
        exercise = self.graph.function(code, "exercise")
        self.assertIn("hash = world->state_hash();", exercise)
        self.assertIn("world->state_hash() == hash", exercise)
        oracle = world_graph.cpp(ORACLE)
        self.assertRegex(oracle, r'using CheckpointHashes\s*=\s*std::array<std::uint64_t,\s*7>;')
        trace = self.graph.function(oracle, "run_trace")
        self.assertEqual(re.findall(r'hashes\[(\d+)\] = world\.state_hash\(\);', trace),
                         [str(index) for index in range(7)])
        self.assert_ordered_fixture_output(code)

    def test_fixture_rejects_omitted_or_reordered_hash_labels(self):
        code = world_graph.cpp(FIXTURE)
        for mutation in (
            code.replace('std::cout << "scheduler parity: reference hashes";', "", 1),
            code.replace("attached hashes", "temporary")
                .replace("reference hashes", "attached hashes")
                .replace("temporary", "reference hashes"),
        ):
            self.assertNotEqual(mutation, code)
            with self.assertRaises(AssertionError):
                self.assert_ordered_fixture_output(mutation)


if __name__ == "__main__":
    unittest.main()
