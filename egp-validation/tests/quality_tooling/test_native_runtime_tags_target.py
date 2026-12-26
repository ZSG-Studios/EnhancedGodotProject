"""Source-only contract for the opt-in runtime-tags World target."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path("egp-engine")
WORLD = ENGINE / "core/egp_world"
FIXTURES = Path("egp-validation/tests/native_world")
GRAPH = Path("egp-tools/xmake/native_world_runtime_tags.lua")
BASE_GRAPH = GRAPH.with_name("native_world.lua")
DRIVER = FIXTURES / "runtime_tags.cpp"
SUITES = ("runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement")
ENGINES = (
    "type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
    "system_graph", "tag_snapshot", "sparse_tags", "world_runtime", "checkpoint", "runtime_restore",
)
DIRECT = tuple(WORLD / f"{unit}.cpp" for unit in ENGINES) + (DRIVER,)
ARCHIVE = (WORLD / "world.cpp", WORLD / "scheduler.cpp")
FIXTURE_HEADERS = tuple(FIXTURES / f"{suite}_cases.h" for suite in SUITES)
HEADERS = tuple(WORLD / f"{unit}.h" for unit in (
    *ENGINES, "component_state", "runtime_tag_policy", "tick_schedule",
)) + FIXTURE_HEADERS
ARCHIVE_HEADERS = tuple(path.with_suffix(".h") for path in ARCHIVE)
ENTRY = r'path\.join\((?:world|root|fixtures),\s*"[^"\r\n]+"\)'
INCLUDE = r'^\s*#\s*include\s*"([^"]+)"'


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class RuntimeTagsTargetTests(unittest.TestCase):
    def target(self, source, name):
        matches = re.findall(rf'(?ms)^target\("{re.escape(name)}"\)\s*\n(.*?)^target_end\(\)', source)
        self.assertEqual(len(matches), 1, name)
        return matches[0]

    def paths(self, body, command):
        lists = re.findall(rf"(?m)^\s*{command}\(\s*({ENTRY}(?:\s*,\s*{ENTRY})*\s*,?)\s*\)", body)
        self.assertEqual(len(lists), 1, command)
        self.assertEqual(len(re.findall(rf"(?m)^\s*{command}\(", body)), 1, command)
        directories = {"world": WORLD, "root": Path(), "fixtures": FIXTURES}
        return tuple(directories[alias] / name for alias, name in
                     re.findall(r'path\.join\((world|root|fixtures),\s*"([^"]+)"\)', lists[0]))

    def assert_graph(self, source, archive_source):
        self.assertEqual(re.findall(r'(?m)^target\("([^"]+)"\)', source), ["egp-world-runtime-tags"])
        for alias, parent, relative in (
            ("engine", "root", "egp-engine"),
            ("world", "engine", "core/egp_world"),
            ("fixtures", "root", "egp-validation/tests/native_world"),
        ):
            self.assertIn(f'local {alias} = path.join({parent}, "{relative}")', source)
        self.assertIn('local root = path.absolute(path.join(os.scriptdir(), "../.."))', source)
        target = self.target(source, "egp-world-runtime-tags")
        self.assertEqual(re.findall(r'(?m)^\s*add_deps\("([^"]+)"\)', target), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", target)), 1)
        self.assertNotRegex(target, r"\b(?:add_packages|add_links|add_syslinks|includes)\(")
        self.assertIn('set_kind("binary")', target)

        archive = self.target(archive_source, "egp-world")
        self.assertIn('set_kind("static")', archive)
        self.assertIn("world_target()", archive)
        self.assertEqual(self.paths(archive, "add_files"), ARCHIVE)
        self.assertEqual(self.paths(target, "add_files"), DIRECT)
        self.assertEqual(self.paths(target, "add_headerfiles"), HEADERS)
        self.assertEqual(len(set(DIRECT + ARCHIVE)), 14)

        for setting in (
            'set_default(false)', 'set_languages("cxx23")', 'set_exceptions("cxx")',
            'add_includedirs(engine)', 'add_cxxflags("-pthread")',
            'set_runtimes(is_mode("debug") and "MDd" or "MD")',
            'add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})',
        ):
            self.assertIn(setting, target)
            self.assertIn(setting, archive_source.split('target("egp-world")', 1)[0])
        self.assertIn('add_ldflags("-pthread")', target)

    def assert_driver(self, driver):
        self.assertEqual(tuple(re.findall(INCLUDE, driver, re.M)), tuple(path.name for path in FIXTURE_HEADERS))
        calls = re.findall(
            r'(?m)^\s*const bool ([a-z_]+) = run_suite\("([a-z_]+)", ::run_([a-z_]+)_cases\);$',
            driver,
        )
        self.assertEqual(calls, [(f"{suite}_passed", suite, suite) for suite in SUITES])
        self.assertEqual(re.findall(r"::run_([a-z_]+)_cases\b", driver), list(SUITES))
        self.assertEqual(len(re.findall(r"\brun_cases\(\)", driver)), 1)
        success = r"\s*&&\s*".join(f"{suite}_passed" for suite in SUITES)
        self.assertRegex(driver, rf"return\s+{success}\s*\?\s*EXIT_SUCCESS\s*:\s*EXIT_FAILURE;")
        self.assertEqual(
            re.findall(r'std::cout\s*<<\s*"([^"]+)"\s*<<\s*name\s*<<\s*": "', driver),
            ["native_world_runtime_tags: "],
        )
        self.assertIn('passed ? "PASS" : "FAIL"', driver)
        self.assertRegex(driver, r'(?s)catch \(\.\.\.\) \{[^}]*: FAIL \(unexpected exception\)\\n";\s*return false;')

    def test_exact_graph_and_archive(self):
        self.assert_graph(read(GRAPH), read(BASE_GRAPH))

    def test_listed_headers_match_actual_local_include_closure(self):
        pending = list(DIRECT + ARCHIVE)
        visited = set()
        while pending:
            source = pending.pop()
            if source in visited:
                continue
            visited.add(source)
            for name in re.findall(INCLUDE, read(source), re.M):
                self.assertNotIn("\\", name)
                self.assertFalse(Path(name).is_absolute())
                self.assertNotIn("..", Path(name).parts)
                header = next((path for path in (source.parent / name, ENGINE / name)
                               if (ROOT / path).is_file()), None)
                self.assertIsNotNone(header, f"{source}: missing include {name}")
                self.assertTrue(header.is_relative_to(WORLD) or header.is_relative_to(FIXTURES))
                pending.append(header)
        self.assertCountEqual(visited.difference(DIRECT + ARCHIVE), HEADERS + ARCHIVE_HEADERS)

    def test_required_wrappers_and_ordered_markers(self):
        self.assert_driver(read(DRIVER))
        for suite, header in zip(SUITES, FIXTURE_HEADERS, strict=True):
            with self.subTest(suite=suite):
                self.assertEqual(
                    re.findall(r"(?m)^inline bool (run_[a-z_]+_cases)\(\)\s*\{", read(header)),
                    [f"run_{suite}_cases"],
                )

    def test_rejects_duplicate_missing_and_archived_direct_units(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        entry = 'path.join(world, "checkpoint.cpp"),'
        self.assertEqual(graph.count(entry), 1)
        for replacement in ("", f"{entry}\n{entry}", 'path.join(world, "world.cpp"),'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph(graph.replace(entry, replacement, 1), archive)
        inherited = 'path.join(world, "scheduler.cpp")'
        self.assertEqual(archive.count(inherited), 1)
        with self.assertRaises(AssertionError):
            self.assert_graph(graph, archive.replace(inherited, 'path.join(world, "world.cpp")', 1))

    def test_rejects_missing_duplicate_and_reordered_retirement_header(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        capture = 'path.join(fixtures, "runtime_tag_capture_cases.h")'
        retirement = 'path.join(fixtures, "runtime_tag_retirement_cases.h")'
        self.assertIn(capture, graph)
        self.assertIn(retirement, graph)
        reordered = graph.replace(capture, "CAPTURE_HEADER", 1).replace(retirement, capture, 1)
        reordered = reordered.replace("CAPTURE_HEADER", retirement, 1)
        for defect, changed in (
            ("missing", re.sub(r',\s*' + re.escape(retirement), "", graph, count=1)),
            ("duplicate", graph.replace(retirement, f"{retirement},\n{retirement}", 1)),
            ("reordered", reordered),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_graph(changed, archive)

    def test_rejects_missing_duplicate_reordered_and_wrong_markers(self):
        driver = read(DRIVER)
        start = 'const bool runtime_tag_start_passed = run_suite("runtime_tag_start", ::run_runtime_tag_start_cases);'
        retirement = (
            'const bool runtime_tag_retirement_passed = '
            'run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);'
        )
        self.assertEqual(driver.count(start), 1)
        self.assertEqual(driver.count(retirement), 1)
        reordered = driver.replace(start, "FIRST_SUITE", 1).replace(retirement, start, 1)
        reordered = reordered.replace("FIRST_SUITE", retirement, 1)
        for defect, changed in (
            ("missing", driver.replace(retirement, "", 1)),
            ("duplicate", driver.replace(retirement, f"{retirement}\n{retirement}", 1)),
            ("reordered", reordered),
            ("marker", driver.replace('"runtime_tag_retirement",', '"runtime_tag_capture",', 1)),
            ("retirement omitted from exit", driver.replace(" && runtime_tag_retirement_passed", "", 1)),
            ("throw treated as pass", driver.replace("return false;", "return true;", 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_driver(changed)


if __name__ == "__main__":
    unittest.main()
