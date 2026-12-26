"""Portable source checks for the opt-in CPU shadow write executable."""

import re
import unittest

from test_shadow_scene import ROOT
from test_world_driver_contracts import tokens, without_comments


FIXTURES = ROOT / "egp-validation/tests/rendering"
GRAPH = ROOT / "egp-tools/xmake/forward_shadow_writes.lua"
METADATA = GRAPH.with_name("forward_shadow_metadata.lua")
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

    def assert_metadata_graph(self, source):
        # Only this closed, CPU-only sibling may share the fixture directory.
        # Compare the full declaration so new hooks or dependencies cannot hide
        # outside the per-target blocks. Never evaluate the Lua.
        common = """
            set_project("egp-shadow-metadata-cpu")
            set_xmakever("3.0.0")
            set_allowedplats("linux", "windows")
            set_allowedmodes("debug", "release")
            add_rules("mode.debug", "mode.release")
            local root = path.absolute(path.join(os.scriptdir(), "../.."))
            local fixtures = path.join(root, "egp-validation/tests/rendering")
            local engine = path.join(root, "egp-engine")
            local headers = path.join(engine, "servers/rendering/renderer_rd/forward_clustered")
            set_config("builddir", path.join(root, ".egp-data/build/forward-shadow-metadata"))
            set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")
            set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")
            set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")
            local function metadata_caller()
                set_kind("binary")
                set_default(false)
                set_languages("cxx20")
                set_exceptions("cxx")
                add_defines("TESTS_ENABLED", "EGP_VALIDATE_FORWARD_SHADOW_LABELS")
                add_includedirs(engine)
                add_headerfiles(path.join(fixtures, "forward_shadow_material_cases.h"),
                                path.join(headers, "egp_shadow_validation.h"),
                                path.join(headers, "egp_shadow_material_inventory.h"))
                if is_plat("windows") then
                    add_includedirs(path.join(engine, "platform/windows"))
                    set_runtimes(is_mode("debug") and "MDd" or "MD")
                    add_cxxflags("/Zc:preprocessor", "/Zc:__cplusplus", "/permissive-", "/utf-8", {tools = "cl"})
                elseif is_plat("linux") then
                    add_includedirs(path.join(engine, "platform/linuxbsd"))
                end
                on_load(function (target)
                    local plat, arch = target:plat(), target:arch()
                    assert(os.host() == plat and ((plat == "linux" and arch == "x86_64")
                        or (plat == "windows" and arch == "x64")),
                        "Shadow metadata fixtures require native Linux x86_64 or Windows x64")
                end)
            end
        """
        callers = """
            target("egp-forward-shadow-context")
                metadata_caller()
                add_files(path.join(fixtures, "forward_shadow_context_caller.cpp"))
                add_headerfiles(path.join(fixtures, "forward_shadow_context_cases.h"))
            target_end()
            target("egp-forward-shadow-owner-metadata")
                metadata_caller()
                add_defines("TOOLS_ENABLED")
                add_files(path.join(fixtures, "forward_shadow_owner_metadata.cpp"))
                add_headerfiles(path.join(headers, "egp_shadow_private_proof.h"))
            target_end()
        """
        self.assertEqual(tokens(source), tokens(common + callers))

    def test_metadata_guards_match_the_cpu_callers(self):
        self.assert_metadata_graph(lua_source(METADATA))
        headers = ROOT / "egp-engine/servers/rendering/renderer_rd/forward_clustered"
        dual = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
        triple = dual + " && defined(TOOLS_ENABLED)"
        for path, guard in (
            (FIXTURES / "forward_shadow_context_caller.cpp", dual),
            (FIXTURES / "forward_shadow_context_cases.h", dual),
            (FIXTURES / "forward_shadow_material_cases.h", dual),
            (headers / "egp_shadow_validation.h", dual),
            (headers / "egp_shadow_material_inventory.h", dual),
            (FIXTURES / "forward_shadow_owner_metadata.cpp", triple),
            (headers / "egp_shadow_private_proof.h", triple),
        ):
            with self.subTest(path=path.name):
                source = without_comments(path.read_text(encoding="utf-8"))
                self.assertEqual(re.findall(r"(?m)^#if defined.*$", source), [guard])
                self.assertNotRegex(source, r'#\s*include\s*[<"][^>"]*(?:rendering_device|shader_rd|\.gen\.h)')
                if guard == dual:
                    self.assertNotIn("TOOLS_ENABLED", source)

    def test_metadata_rejects_shared_tools_or_extra_inputs(self):
        source = lua_source(METADATA)
        for old, new in (
            ("set_default(false)", "set_default(true)"),
            ('add_defines("TOOLS_ENABLED")', ""),
            ('add_includedirs(engine)', 'add_includedirs(engine) add_defines("TOOLS_ENABLED")'),
            ("forward_shadow_context_caller.cpp", "forward_shadow_owner_metadata.cpp"),
            ("egp_shadow_private_proof.h", "scene_forward_clustered.glsl.gen.h"),
            ("set_exceptions(\"cxx\")", 'add_deps("renderer")'),
            ("add_includedirs(engine)", 'add_includedirs(engine) before_build(generate)'),
            ("add_includedirs(engine)", 'add_files("rendering_device.cpp")'),
        ):
            with self.subTest(change=new):
                self.assertEqual(source.count(old), 1)
                with self.assertRaises(AssertionError):
                    self.assert_metadata_graph(source.replace(old, new))

    def test_graph_is_explicit_and_absent_from_other_build_graphs(self):
        self.assert_graph(lua_source(GRAPH))
        graphs = [ROOT / name for name in ("xmake.lua", "egp-engine/xmake.lua", "egp-tools/xmake.lua")]
        for folder in ("egp-engine/xmake", "egp-tools/xmake"):
            graphs.extend(sorted((ROOT / folder).rglob("*.lua")))
        for path in graphs:
            if path == GRAPH or not path.is_file():
                continue
            with self.subTest(graph=path.relative_to(ROOT)):
                source = lua_source(path)
                if path == METADATA:
                    self.assert_metadata_graph(source)
                else:
                    self.assertNotRegex(source, r"forward[-_]shadow[-_](?:writes|metadata|context|owner)|"
                                                r"egp-shadow-metadata-cpu|egp-validation/tests/rendering")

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
