"""Portable source checks for the opt-in CPU shadow write executable."""

import re
import unittest

from test_shadow_scene import ROOT
from test_world_driver_contracts import tokens, without_comments


FIXTURES = ROOT / "egp-validation/tests/rendering"
GRAPH = ROOT / "egp-tools/xmake/forward_shadow_writes.lua"
ENTRY = "forward_shadow_writes.cpp"
SUITES = ("writes", "labels", "transfer", "frame", "coverage", "sample_sites", "prepass", "covered_frame")
CASE_HEADERS = tuple(f"forward_shadow_{suite}_cases.h" for suite in SUITES)
TRACE_HEADERS = tuple(f"forward_shadow_{suite}.h" for suite in SUITES)
HEADERS = tuple(header for pair in zip(CASE_HEADERS, TRACE_HEADERS) for header in pair)
CASE_HELPER_INCLUDES = {
    "prepass": ["forward_shadow_coverage_cases.h"],
    "covered_frame": ["forward_shadow_coverage_cases.h"],
}
TRACE_INCLUDES = {
    "writes": [],
    "labels": ["forward_shadow_writes.h"],
    "transfer": ["forward_shadow_writes.h"],
    "frame": ["forward_shadow_labels.h", "forward_shadow_transfer.h"],
    "coverage": ["forward_shadow_labels.h"],
    "sample_sites": [],
    "prepass": ["forward_shadow_coverage.h"],
    "covered_frame": [
        "forward_shadow_coverage.h", "forward_shadow_sample_sites.h", "forward_shadow_transfer.h",
    ],
}
TARGET = "egp-forward-shadow-writes"


def lua_source(path):
    return re.sub(r"(?m)^\s*--[^\n]*", "", path.read_text(encoding="utf-8"))


class ForwardShadowWritesDriverTests(unittest.TestCase):
    def assert_driver(self, source):
        includes = "\n".join(f'#include "{header}"' for header in CASE_HEADERS)
        helper = r"""
            #include <cstdlib>
            #include <iostream>

            namespace {
            bool run_suite(const char *marker, bool (*run_cases)()) {
                try {
                    if (!run_cases()) {
                        std::cerr << marker << ": FAIL\n";
                        return false;
                    }
                } catch (...) {
                    std::cerr << marker << ": FAIL (unexpected exception)\n";
                    return false;
                }

                std::cout << marker << ": PASS\n";
                return true;
            }
            }
        """
        calls = "\n".join(
            f'const bool {suite}_passed = run_suite("forward_shadow_{suite}_cpu", '
            f'::run_forward_shadow_{suite}_cases);'
            for suite in SUITES
        )
        results = " && ".join(f"{suite}_passed" for suite in SUITES)
        main = f"int main() {{ {calls} return {results} ? EXIT_SUCCESS : EXIT_FAILURE; }}"
        self.assertEqual(tokens(without_comments(source)), tokens(includes + "\n" + helper + main))

    def assert_graph(self, source):
        self.assertIn('local root = path.absolute(path.join(os.scriptdir(), "../.."))', source)
        self.assertIn('local fixtures = path.join(root, "egp-validation/tests/rendering")', source)
        self.assertEqual(re.findall(r'(?m)^\s*target\("([^"]+)"\)', source), [TARGET])
        self.assertRegex(source, r'(?m)^\s*set_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\(([^)]+)\)", source), ["false"])
        self.assertIn('set_languages("cxx20")', source)
        self.assertIn('set_exceptions("cxx")', source)
        self.assertEqual(re.findall(r"\badd_files\s*\(", source), ["add_files("])
        self.assertIn(f'add_files(path.join(fixtures, "{ENTRY}"))', source)
        self.assertEqual(len(re.findall(r"\badd_headerfiles\s*\(", source)), 1)
        expected_headers = r"\s*,\s*".join(
            rf'path\.join\(fixtures,\s*"{re.escape(header)}"\)' for header in HEADERS
        )
        self.assertRegex(source, rf"add_headerfiles\(\s*{expected_headers}\s*\)")
        self.assertNotRegex(source, r"\b(?:includes|add_deps|add_links|add_packages|add_requires)\s*\(")

    def test_entry_and_local_include_chain(self):
        self.assert_driver((FIXTURES / ENTRY).read_text(encoding="utf-8"))
        for suite, case, trace in zip(SUITES, CASE_HEADERS, TRACE_HEADERS):
            with self.subTest(suite=suite):
                case_source = without_comments((FIXTURES / case).read_text(encoding="utf-8"))
                trace_source = without_comments((FIXTURES / trace).read_text(encoding="utf-8"))
                quoted_include = r'(?m)^\s*#\s*include\s*"([^"]+)"'
                expected_case = [*CASE_HELPER_INCLUDES.get(suite, ()), trace]
                self.assertEqual(re.findall(quoted_include, case_source), expected_case)
                self.assertEqual(re.findall(quoted_include, trace_source), TRACE_INCLUDES[suite])
                self.assertEqual(len(re.findall(
                    rf"(?m)^inline bool run_forward_shadow_{suite}_cases\(\)\s*\{{",
                    case_source,
                )), 1)

    def test_graph_is_explicit_and_absent_from_other_build_graphs(self):
        self.assert_graph(lua_source(GRAPH))
        graphs = [ROOT / name for name in ("xmake.lua", "egp-engine/xmake.lua", "egp-tools/xmake.lua")]
        for folder in ("egp-engine/xmake", "egp-tools/xmake"):
            graphs.extend(sorted((ROOT / folder).rglob("*.lua")))
        for path in graphs:
            if path == GRAPH or not path.is_file():
                continue
            with self.subTest(graph=path.relative_to(ROOT)):
                self.assertNotRegex(lua_source(path), r"forward[-_]shadow[-_]writes|egp-validation/tests/rendering")

    def test_driver_rejects_wrong_dispatch_marker_and_exit(self):
        source = (FIXTURES / ENTRY).read_text(encoding="utf-8")
        for before, after in (
            ("::run_forward_shadow_writes_cases", "::run_other_cases"),
            ("::run_forward_shadow_transfer_cases", "::run_forward_shadow_labels_cases"),
            ("forward_shadow_labels_cpu", "forward_shadow_writes_cpu"),
            ('std::cerr << marker << ": FAIL', 'std::cout << marker << ": FAIL'),
            ('std::cerr << marker << ": FAIL (unexpected exception)', 'std::cout << marker << ": FAIL (unexpected exception)'),
            ("return false;", "return true;"),
            ('std::cout << marker << ": PASS', 'std::cerr << marker << ": PASS'),
            ("writes_passed && labels_passed && transfer_passed", "writes_passed && labels_passed"),
            (" && frame_passed", ""),
            ("::run_forward_shadow_frame_cases", "::run_forward_shadow_transfer_cases"),
            ("forward_shadow_frame_cpu", "forward_shadow_transfer_cpu"),
            ('run_suite("forward_shadow_frame_cpu"', 'transfer_passed && run_suite("forward_shadow_frame_cpu"'),
            ("? EXIT_SUCCESS : EXIT_FAILURE", "? EXIT_SUCCESS : EXIT_SUCCESS"),
            ("run_suite(\"forward_shadow_labels_cpu\"", "writes_passed && run_suite(\"forward_shadow_labels_cpu\""),
        ):
            with self.subTest(before=before):
                self.assertIn(before, source)
                with self.assertRaises(AssertionError):
                    self.assert_driver(source.replace(before, after, 1))

    def test_new_suites_require_independent_calls_and_results(self):
        source = (FIXTURES / ENTRY).read_text(encoding="utf-8")
        for previous, suite in zip(SUITES[3:], SUITES[4:]):
            marker = f"forward_shadow_{suite}_cpu"
            wrapper = f"::run_forward_shadow_{suite}_cases"
            call = f'run_suite("{marker}", {wrapper})'
            for before, after in (
                (marker, f"forward_shadow_{previous}_cpu"),
                (wrapper, f"::run_forward_shadow_{previous}_cases"),
                (call, f"{previous}_passed && {call}"),
                (call, f"({call}, true)"),
                (call, f"{call}; {call}"),
                (f"{suite}_passed && " if suite != SUITES[-1] else f" && {suite}_passed", ""),
            ):
                with self.subTest(suite=suite, mutation=(before, after)):
                    self.assertEqual(source.count(before), 1)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(source.replace(before, after, 1))

    def test_driver_rejects_omitted_or_reordered_suites(self):
        source = (FIXTURES / ENTRY).read_text(encoding="utf-8")
        calls = source.splitlines(keepends=True)
        positions = [
            next(i for i, line in enumerate(calls) if f"const bool {suite}_passed" in line)
            for suite in SUITES
        ]
        for omitted in positions:
            with self.subTest(omitted=calls[omitted].strip()):
                with self.assertRaises(AssertionError):
                    self.assert_driver("".join(calls[:omitted] + calls[omitted + 1:]))
        for first, second in zip(positions, positions[1:]):
            with self.subTest(swapped=(calls[first].strip(), calls[second].strip())):
                reordered = calls.copy()
                reordered[first], reordered[second] = reordered[second], reordered[first]
                with self.assertRaises(AssertionError):
                    self.assert_driver("".join(reordered))

    def test_graph_requires_new_header_pairs_in_order(self):
        source = lua_source(GRAPH)
        for header in HEADERS[8:]:
            with self.subTest(header=header):
                self.assertEqual(source.count(header), 1)
                with self.assertRaises(AssertionError):
                    self.assert_graph(source.replace(header, "forward_shadow_absent.h"))
        for start in (8, 12):
            with self.subTest(swapped_pairs=HEADERS[start:start + 4]):
                swapped = source
                for left, right in zip(HEADERS[start:start + 2], HEADERS[start + 2:start + 4]):
                    swapped = swapped.replace(left, "@swap@").replace(right, left).replace("@swap@", right)
                self.assertNotEqual(swapped, source)
                with self.assertRaises(AssertionError):
                    self.assert_graph(swapped)

    def test_graph_rejects_default_build_and_new_dependency(self):
        source = lua_source(GRAPH)
        for before, after in (
            ("set_default(false)", "set_default(true)"),
            (f'"{ENTRY}"', '"*.cpp"'),
            ('set_kind("binary")', 'set_kind("binary")\n    add_deps("egp-engine")'),
            (f'"{CASE_HEADERS[2]}"', f'"{CASE_HEADERS[0]}"'),
            (f'"{CASE_HEADERS[3]}"', f'"{CASE_HEADERS[0]}"'),
            (f'path.join(fixtures, "{CASE_HEADERS[3]}"),', ""),
        ):
            with self.subTest(before=before):
                self.assertIn(before, source)
                with self.assertRaises(AssertionError):
                    self.assert_graph(source.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
