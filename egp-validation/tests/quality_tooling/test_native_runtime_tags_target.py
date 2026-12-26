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
SUITES = (
    "runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement",
    "restored_participant",
)
RUNTIME_UNITS = (
    "type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
    "system_graph", "tag_snapshot", "sparse_tags", "world_runtime",
)
RESTORE_UNITS = ("checkpoint", "runtime_restore")
DIRECT = tuple(WORLD / f"{unit}.cpp" for unit in RUNTIME_UNITS + RESTORE_UNITS) + (DRIVER,)
ARCHIVE = (WORLD / "world.cpp", WORLD / "scheduler.cpp")
FIXTURE_HEADERS = tuple(FIXTURES / f"{suite}_cases.h" for suite in SUITES)
HEADERS = tuple(WORLD / f"{unit}.h" for unit in (
    *RUNTIME_UNITS, "physics_participant", *RESTORE_UNITS,
    "component_state", "runtime_tag_policy", "tick_schedule",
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
        main = re.search(r"(?ms)^int main\s*\(\s*\)\s*\{(.*?)^\}", driver)
        self.assertIsNotNone(main)
        expected_calls = r"\s*".join(
            re.escape(f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);')
            for suite in SUITES
        )
        self.assertIsNotNone(re.fullmatch(
            rf"\s*{expected_calls}\s*return\s+{success}\s*\?\s*EXIT_SUCCESS\s*:\s*EXIT_FAILURE;\s*",
            main[1],
        ), "main must run all suites independently and return every result")
        self.assertEqual(
            re.findall(r'std::cout\s*<<\s*"([^"]+)"\s*<<\s*name\s*<<\s*": "', driver),
            ["native_world_runtime_tags: "],
        )
        self.assertRegex(driver, r"\bconst bool passed = run_cases\(\);")
        self.assertRegex(driver, r'passed \? "PASS" : "FAIL"[^;]*;\s*return passed;')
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

    def assert_public_participant(self, neutral, restore, fixture):
        self.assertRegex(neutral, r"(?m)^class PhysicsParticipant\s*\{")
        self.assertEqual(re.findall(INCLUDE, restore, re.M).count("physics_participant.h"), 1)
        self.assertNotRegex(restore, r"(?m)^class PhysicsParticipant\s*\{")
        self.assertEqual(re.findall(INCLUDE, fixture, re.M), ["core/egp_world/runtime_restore.h"])
        self.assertRegex(fixture, r"(?m)^class Observer final\s*:\s*public\s+(?:egp::)?PhysicsParticipant\s*\{")

    def test_restored_fixture_derives_from_public_neutral_interface(self):
        self.assert_public_participant(
            read(WORLD / "physics_participant.h"),
            read(WORLD / "runtime_restore.h"),
            read(FIXTURES / "restored_participant_cases.h"),
        )

    def test_rejects_missing_neutral_declaration_or_public_derivation(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        entry = 'path.join(world, "physics_participant.h")'
        self.assertEqual(graph.count(entry), 1)
        for replacement in ("", f",\n{entry},\n{entry}"):
            changed = re.sub(r",\s*" + re.escape(entry), replacement, graph, count=1)
            self.assertNotEqual(changed, graph)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph(changed, archive)

        neutral = read(WORLD / "physics_participant.h")
        restore = read(WORLD / "runtime_restore.h")
        fixture = read(FIXTURES / "restored_participant_cases.h")
        direct = '#include "core/egp_world/runtime_restore.h"'
        public_edge = '#include "physics_participant.h"'
        for defect, sources in (
            ("restore stops including neutral header", (neutral, restore.replace(public_edge, "", 1), fixture)),
            ("restore redefines interface", (neutral, restore + "\nclass PhysicsParticipant {};\n", fixture)),
            ("fixture bypasses restore header",
             (neutral, restore, fixture.replace(direct, '#include "core/egp_world/physics_participant.h"', 1))),
            ("fixture derives privately",
             (neutral, restore, fixture.replace("public PhysicsParticipant", "private PhysicsParticipant", 1))),
            ("neutral definition missing",
             (neutral.replace("class PhysicsParticipant", "class OtherParticipant", 1), restore, fixture)),
        ):
            with self.subTest(defect=defect):
                self.assertNotEqual(sources, (neutral, restore, fixture))
                with self.assertRaises(AssertionError):
                    self.assert_public_participant(*sources)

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

    def test_rejects_missing_duplicate_and_reordered_participant_header(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        retirement = 'path.join(fixtures, "runtime_tag_retirement_cases.h")'
        participant = 'path.join(fixtures, "restored_participant_cases.h")'
        self.assertEqual(graph.count(retirement), 1)
        self.assertEqual(graph.count(participant), 1)
        reordered = graph.replace(retirement, "RETIREMENT_HEADER", 1).replace(participant, retirement, 1)
        for defect, changed in (
            ("missing", re.sub(r",\s*" + re.escape(participant), "", graph, count=1)),
            ("duplicate", graph.replace(participant, f"{participant},\n{participant}", 1)),
            ("reordered", reordered.replace("RETIREMENT_HEADER", participant, 1)),
        ):
            with self.subTest(defect=defect):
                self.assertNotEqual(changed, graph)
                with self.assertRaises(AssertionError):
                    self.assert_graph(changed, archive)

    def test_rejects_missing_misordered_or_ignored_participant_call(self):
        driver = read(DRIVER)
        include = '#include "restored_participant_cases.h"'
        retirement = (
            'const bool runtime_tag_retirement_passed = '
            'run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);'
        )
        call = 'run_suite("restored_participant", ::run_restored_participant_cases)'
        participant = f"const bool restored_participant_passed = {call};"
        reordered = driver.replace(retirement, "RETIREMENT_CALL", 1).replace(participant, retirement, 1)
        self.assertNotEqual(reordered, driver)
        with self.assertRaises(AssertionError):
            self.assert_driver(reordered.replace("RETIREMENT_CALL", participant, 1))
        for before, after in (
            (include, ""),
            (include, f"{include}\n{include}"),
            (participant, ""),
            (participant, f"{participant}\n{participant}"),
            ("::run_restored_participant_cases", "::run_runtime_tag_retirement_cases"),
            ('"restored_participant",', '"runtime_tag_retirement",'),
            (participant, f"if (runtime_tag_retirement_passed) {{\n{participant}\n}}"),
            (call, f"({call}, true)"),
            (" && restored_participant_passed", ""),
            ("return passed;", "return true;"),
        ):
            with self.subTest(before=before, after=after):
                self.assertEqual(driver.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver(driver.replace(before, after, 1))

if __name__ == "__main__":
    unittest.main()
