"""Source-only contract for deterministic dedicated tag admission controls."""

from pathlib import Path
import re
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "egp-validation/tests/native_world"
ENGINE = ROOT / "egp-engine"
WORLD = ENGINE / "core/egp_world"
GRAPH = ROOT / "egp-tools/xmake/native_world_dedicated_lifecycle.lua"
BASE_GRAPH = GRAPH.with_name("native_world.lua")
PAIR = "dedicated_tag_success_cases.h"
BOOTSTRAP = "dedicated_bootstrap_cases.h"
PHYSICS = "dedicated_physics_cases.h"
HEARING = ("hearing_cases.h", "hearing_refusal_cases.h")
DIRECT = (
    "dedicated_runtime dedicated_bootstrap standalone documents world_runtime tag_snapshot sparse_tags "
    "fixed_step lifecycle system_graph type_registry component_store hearing"
).split()
DECLARED = (
    "dedicated_runtime dedicated_bootstrap standalone behavior_player cooked_scene document_history documents "
    "field_migration world_runtime physics_participant runtime_tag_policy tag_snapshot sparse_tags fixed_step "
    "lifecycle system_graph type_registry component_store component_state hearing"
).split()
SEEDS = "config.tags=RuntimeTags{{{marked},2},{{marked,1},{marked,2}}};"


def read(path):
    return path.read_text(encoding="utf-8")


def compact(source):
    # Preserve quoted tokens when dropping comments from these fixture files.
    tokens = re.sub(
        r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/',
        lambda match: match[0] if match[0].startswith('"') else "",
        source,
    )
    return re.sub(r"\s+", "", tokens)


def function(source, name):
    # These free functions have their closing brace at column zero.
    match = re.search(rf"(?ms)^\w[^\n]*\b{name}\(\)\s*\{{(.*?)^\}}", source)
    if match is None:
        raise AssertionError(f"missing fixture function {name}")
    return compact(match[1])


class DedicatedPairTests(unittest.TestCase):
    def assert_pair(self, source):
        body = function(source, "check_seed_pair")
        self.assertIn("constexprTagIdmarked{41};", body)
        self.assertIn(SEEDS, body)
        calls = re.findall(r"constauto(rejected|accepted)=run_dedicated\(([^;]+)\);", body)
        self.assertEqual(calls, [
            ("rejected", "draft,root,config,stubs(trace),control"),
            ("accepted", "draft,root,config,stubs(trace),control"),
        ])
        self.assertEqual(body.count("run_dedicated("), 2)
        self.assertIn("expected=full_trace();", body)
        self.assertIn("acquired(expected.begin(),expected.begin()+provider_ids.size());", body)
        self.assertIn("++controls;ready_at_control=trace==acquired&&ticks.use_count()>idle_refs;"
                      "returnDedicatedStop{};", body)
        self.assertRegex(body, r"rejected==DedicatedExit::StartupFailed&&trace==expected&&controls==0"
                               r"&&\*ticks==0&&ticks\.use_count\(\)==idle_refs")
        self.assertRegex(body, r"rejected==DedicatedExit::StartupFailed[^;]+returnfalse;\}"
                               r"config\.tags->seeds\.pop_back\(\);trace\.clear\(\);"
                               r"constautoaccepted=run_dedicated\(")
        self.assertIn("accepted==DedicatedExit::Clean&&ready_at_control&&controls==1&&*ticks==0"
                      "&&trace==expected&&ticks.use_count()==idle_refs", body)
        self.assertIn("runtime.request_stop();runtime.stop();"
                      "if(!check(runtime.clean_exit()&&!runtime.running()&&!runtime.world()&&!runtime.outcome()"
                      "&&trace==expected&&ticks.use_count()==idle_refs,", body)
        self.assertIn("returncheck(trace==expected&&*ticks==0&&controls==1&&ticks.use_count()==idle_refs,", body)
        self.assertEqual(function(source, "run_dedicated_tag_success_cases"),
                         "returnegp::native_world_test::dedicated_tag_success_cases::check_seed_pair();")

    def test_pair_changes_only_the_missing_seed_between_attempts(self):
        self.assert_pair(read(FIXTURES / PAIR))

    def test_full_provider_trace_and_original_negative_case(self):
        source = read(FIXTURES / BOOTSTRAP)
        normalized = compact(source)
        self.assertIn('provider_ids{"jolt","navigation","networking","guest_broker","validation",'
                      '"storage","cli","administration","update_supervisor",};', normalized)
        self.assertIn("dependencies.emplace_back(provider_ids[i-1]);", normalized)
        self.assertIn("trace.push_back({i,false});returnfail_start!=i;", normalized)
        self.assertIn("trace.push_back({i,true});", normalized)
        self.assertIn("std::reverse(result.begin(),result.end());", normalized)
        self.assertEqual(function(source, "full_trace"),
                         "Traceresult;for(std::size_ti=0;i<provider_ids.size();++i)"
                         "{result.push_back({i,false});}for(std::size_ti=provider_ids.size();i!=0;--i)"
                         "{result.push_back({i-1,true});}returnresult;")
        failure = function(source, "check_inner_tag_failure")
        self.assertIn(SEEDS, failure)
        self.assertIn("expected=full_trace();", failure)
        self.assertIn("run_dedicated(draft,root,config,stubs(bootstrap),control);", failure)
        self.assertIn("result==DedicatedExit::StartupFailed&&bootstrap==expected&&controls==0&&ticks==0", failure)
        self.assertIn("&&check_inner_tag_failure();", function(source, "run_dedicated_bootstrap_cases"))

    def assert_driver(self, source):
        self.assertEqual(re.findall(r'(?m)^#include "([^"]+)"', source),
                         ["dedicated_runtime_cases.h", BOOTSTRAP, PAIR, PHYSICS, *HEARING])
        outcomes = (
            ("runtime", "!::run_dedicated_runtime_cases()"),
            ("bootstrap", "!::run_dedicated_bootstrap_cases() || !::run_dedicated_tag_success_cases()"),
            ("physics", "!::run_dedicated_physics_cases()"),
            ("hearing", "!::run_hearing_cases()"),
            ("hearing_refusal", "!::run_hearing_refusal_cases()"),
        )
        blocks = []
        streams = []
        for suite, condition in outcomes:
            marker = f"native_world_dedicated_lifecycle: {suite}"
            blocks.append(rf"""
                bool {suite}_passed = false;
                try {{
                    if ({condition}) {{
                        std::cerr << "{marker}: FAIL\n";
                    }} else {{
                        std::cout << "{marker}: PASS\n";
                        {suite}_passed = true;
                    }}
                }} catch (...) {{
                    std::cerr << "{marker}: FAIL (unexpected exception)\n";
                }}
            """)
            streams.extend((
                ("cerr", rf"{marker}: FAIL\n"),
                ("cout", rf"{marker}: PASS\n"),
                ("cerr", rf"{marker}: FAIL (unexpected exception)\n"),
            ))
        results = " && ".join(f"{suite}_passed" for suite, _ in outcomes)
        self.assertEqual(function(source, "main"),
                         compact("".join(blocks) + f"return {results} ? EXIT_SUCCESS : EXIT_FAILURE;"))
        self.assertEqual(re.findall(r'std::(cout|cerr)\s*<<\s*"([^"]+)"', source), streams)

    def test_driver_propagates_all_five_outcomes(self):
        self.assert_driver(read(FIXTURES / "dedicated_lifecycle.cpp"))
        self.assertTrue(function(read(FIXTURES / PHYSICS), "run_dedicated_physics_cases"))
        for header in HEARING:
            self.assertTrue(function(read(FIXTURES / header), f"run_{Path(header).stem}"))

    def assert_graph(self, graph):
        source = re.sub(r"(?m)--[^\n]*", "", graph)
        targets = re.findall(r'(?ms)^target\("([^"]+)"\)(.*?)^target_end\(\)', source)
        self.assertEqual([name for name, _ in targets], ["egp-world-dedicated-lifecycle"])
        body = targets[0][1]
        self.assertEqual(re.findall(r'add_deps\("([^"]+)"\)', body), ["egp-world"])
        self.assertNotRegex(body, r"\b(?:add_packages|add_links|add_syslinks)\(")
        directories = {"world": WORLD, "fixtures": FIXTURES}
        parsed = []
        for command, expected in (
            ("add_files", [*(WORLD / f"{stem}.cpp" for stem in DIRECT), FIXTURES / "dedicated_lifecycle.cpp"]),
            ("add_headerfiles", [*(WORLD / f"{stem}.h" for stem in DECLARED),
                                 *(FIXTURES / header for header in (
                                     "dedicated_runtime_cases.h", PAIR, BOOTSTRAP, PHYSICS, *HEARING,
                                 ))]),
        ):
            entries = re.findall(rf"(?ms)^\s*{command}\((.*?)^\s*(?:add_headerfiles\(|if is_plat)", body)
            self.assertEqual(len(entries), 1, command)
            paths = [directories[alias] / path for alias, path in
                     re.findall(r'path\.join\((world|fixtures),\s*"([^"]+)"\)', entries[0])]
            self.assertEqual(paths, expected)
            parsed.append(paths)
        self.assertIn(f'#include "{BOOTSTRAP}"', read(FIXTURES / PAIR))
        return parsed

    def assert_exact_archive_and_reachable_header_closure(self):
        direct, declared = self.assert_graph(read(GRAPH))
        archive = read(BASE_GRAPH).split('target("egp-world")', 1)[1].split("target_end()", 1)[0]
        self.assertIn('set_kind("static")', archive)
        units = [WORLD / path for path in re.findall(r'path\.join\(world, "([^"]+\.cpp)"\)', archive)]
        self.assertEqual(units, [WORLD / "world.cpp", WORLD / "scheduler.cpp"])
        self.assertEqual((len(direct), len(units), len(declared)), (14, 2, 26))
        self.assertEqual(len(set(direct + units)), 16)
        reached = set()
        pending = direct + units
        while pending:
            source = pending.pop()
            for name in re.findall(r'(?m)^\s*#\s*include "([^"]+)"', read(source)):
                for candidate in (source.parent / name, ENGINE / name):
                    try:
                        read(candidate)
                    except FileNotFoundError:
                        continue
                    break
                else:
                    self.fail(f"{source.name}: unresolved local include {name}")
                if candidate not in reached:
                    reached.add(candidate)
                    pending.append(candidate)
        self.assertEqual(len(reached), 29)
        self.assertEqual(reached, {*declared, WORLD / "world.h", WORLD / "scheduler.h", WORLD / "terrain_identity.h"})
        world_includes = re.findall(r'(?m)^\s*#\s*include "([^"]+)"', read(WORLD / "world.h"))
        self.assertEqual(world_includes.count("terrain_identity.h"), 1)

    def test_exact_archive_and_reachable_header_closure(self):
        self.assert_exact_archive_and_reachable_header_closure()

    def test_rejects_missing_substituted_or_duplicate_terrain_identity_include(self):
        world_header = WORLD / "world.h"
        include = '#include "terrain_identity.h"'
        original_read = read
        self.assertEqual(original_read(world_header).count(include), 1)
        for replacement in ("", '#include "type_registry.h"', f"{include}\n{include}"):
            def read_mutated(path):
                source = original_read(path)
                return source.replace(include, replacement, 1) if path == world_header else source

            with self.subTest(replacement=replacement), patch(__name__ + ".read", side_effect=read_mutated):
                with self.assertRaises(AssertionError):
                    self.assert_exact_archive_and_reachable_header_closure()

    def test_graph_binds_driver_and_pair_header(self):
        graph = read(GRAPH)
        self.assert_graph(graph)
        self.assertIn('includes("egp-tools/xmake/native_world_dedicated_lifecycle.lua")', read(ROOT / "xmake.lua"))
        with self.assertRaises(AssertionError):
            self.assert_graph(graph.replace(f'path.join(fixtures, "{PAIR}"),', ""))

    def test_graph_rejects_missing_duplicate_or_reordered_physics_header(self):
        graph = read(GRAPH)
        self.assert_graph(graph)
        physics = f'path.join(fixtures, "{PHYSICS}")'
        bootstrap = f'path.join(fixtures, "{BOOTSTRAP}")'
        self.assertEqual(graph.count(physics), 1)
        self.assertEqual(graph.count(bootstrap), 1)
        reordered = graph.replace(bootstrap, "BOOTSTRAP_HEADER", 1).replace(physics, bootstrap, 1)
        for changed in (
            re.sub(r",\s*" + re.escape(physics), "", graph, count=1),
            graph.replace(physics, f"{physics},\n{physics}", 1),
            reordered.replace("BOOTSTRAP_HEADER", physics, 1),
        ):
            self.assertNotEqual(changed, graph)
            with self.assertRaises(AssertionError):
                self.assert_graph(changed)

    def test_hearing_paths_cannot_be_omitted_duplicated_or_swapped(self):
        graph = read(GRAPH)
        self.assert_graph(graph)
        for alias, added, prior in (
            ("world", "hearing.cpp", "component_store.cpp"),
            ("world", "hearing.h", "component_state.h"),
            ("fixtures", HEARING[0], PHYSICS),
            ("fixtures", HEARING[1], HEARING[0]),
        ):
            entry = f'path.join({alias}, "{added}")'
            preceding = f'path.join({alias}, "{prior}")'
            self.assertEqual(graph.count(entry), 1)
            self.assertEqual(graph.count(preceding), 1)
            swapped = graph.replace(preceding, "__PRIOR__", 1).replace(entry, preceding, 1)
            for changed in (
                re.sub(r",\s*" + re.escape(entry), "", graph, count=1),
                graph.replace(entry, f"{entry},\n{entry}", 1),
                swapped.replace("__PRIOR__", entry, 1),
            ):
                with self.subTest(added=added):
                    self.assertNotEqual(changed, graph)
                    with self.assertRaises(AssertionError):
                        self.assert_graph(changed)

    def test_hearing_failures_and_exceptions_remain_independent(self):
        driver = read(FIXTURES / "dedicated_lifecycle.cpp")
        self.assert_driver(driver)
        for suite in ("hearing", "hearing_refusal"):
            call = f"!::run_{suite}_cases()"
            for before, after in (
                (call, "false"),
                (call, f"physics_passed && {call}"),
                (f" && {suite}_passed", ""),
                (f"bool {suite}_passed = false;", f"bool {suite}_passed = true;"),
                (f'std::cerr << "native_world_dedicated_lifecycle: {suite}: FAIL',
                 f'std::cout << "native_world_dedicated_lifecycle: {suite}: FAIL'),
            ):
                with self.subTest(suite=suite, replacement=after):
                    self.assertIn(before, driver)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(driver.replace(before, after, 1))

    def test_mutations_reject_missing_attempts_bad_teardown_and_ignored_failures(self):
        pair = read(FIXTURES / PAIR)
        driver = read(FIXTURES / "dedicated_lifecycle.cpp")
        self.assert_pair(pair)
        self.assert_driver(driver)
        for source, old, new, check in (
            (pair, "config.tags->seeds.pop_back();", "", self.assert_pair),
            (pair, "trace == expected && ticks.use_count()", "trace == acquired && ticks.use_count()", self.assert_pair),
            (pair, "stubs(trace), control", "stubs(trace, 2), control", self.assert_pair),
            (driver, " || !::run_dedicated_tag_success_cases()", "", self.assert_driver),
            (driver, " || !::run_dedicated_tag_success_cases()", " && !::run_dedicated_tag_success_cases()", self.assert_driver),
            (driver, f'#include "{PHYSICS}"', "", self.assert_driver),
            (driver, "!::run_dedicated_physics_cases()", "false", self.assert_driver),
            (driver, "::run_dedicated_physics_cases()", "::run_dedicated_runtime_cases()", self.assert_driver),
            (driver, "bool physics_passed = false;", "bool physics_passed = true;", self.assert_driver),
            (driver, "physics_passed = true;", "physics_passed = false;", self.assert_driver),
            (driver, " && physics_passed", "", self.assert_driver),
            (driver, "native_world_dedicated_lifecycle: physics: PASS",
             "native_world_dedicated_lifecycle: bootstrap: PASS", self.assert_driver),
            (driver, "native_world_dedicated_lifecycle: physics: FAIL (unexpected exception)",
             "native_world_dedicated_lifecycle: physics: PASS", self.assert_driver),
        ):
            with self.subTest(mutation=old, replacement=new):
                self.assertIn(old, source)
                with self.assertRaises(AssertionError):
                    check(source.replace(old, new, 1))


if __name__ == "__main__":
    unittest.main()
