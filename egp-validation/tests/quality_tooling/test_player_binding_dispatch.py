"""Source controls for the independent player-binding result in References."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


SUITES = (
    "authoring_reference", "authoring_selection", "authoring_availability",
    "prefab_reselection", "authoring_ancestry", "authoring_publication",
    "resume_publication", "edited_resume", "replacement_sibling", "persistent_transfer",
    "player_travel", "transition_owner", "player_binding",
    "player_return", "player_chain", "player_action",
    "cell_link_authoring", "character_role_edit",
)
LINK_BRANCHES = ("cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle")
TIMED_LEVEL_BRANCHES = ("cell_timer_contrast", "timed_level", "timed_level_rejection")
AUTHORING_BRANCHES = (*LINK_BRANCHES, *TIMED_LEVEL_BRANCHES)
TRIP_BRANCHES = ("character_trip", "character_trip_rejection", "character_trip_history")
ARRIVAL_BRANCHES = (
    "character_arrival", "character_arrival_horizon",
    "character_arrival_marker", "character_arrival_marker_refusal",
)
TRIP_UNITS = (
    "lifecycle", "system_graph", "world_runtime", "standalone", "runtime_restore", "runtime_timers",
    "structural_batch", "character_receiver", "character_publication",
)
TRIP_HEADERS = (
    "behavior_player", "character_publication", "character_receiver", "cooked_scene", "physics_participant",
    "runtime_restore", "runtime_timers", "standalone", "step_timeline", "structural_batch", "tick_schedule",
)
TRIP_FIXTURES = ("character_receiver_cases.h", "character_authored_donor.h",
                 *(f"{name}_cases.h" for name in TRIP_BRANCHES))
ARRIVAL_FIXTURES = ("character_arrival_cases.h", "character_arrival_horizon_setup.h",
                    "character_arrival_horizon_cases.h", "character_arrival_marker_cases.h",
                    "character_arrival_marker_refusal_cases.h")
DRIVER = graph.FIXTURES / "references.cpp"
FIXTURE = graph.FIXTURES / "player_binding_cases.h"
MANIFEST = "egp-tools/xmake/native_world_references.lua"


class PlayerBindingDispatchTest(unittest.TestCase):
    def assert_function(self, source, name, expected):
        body = graph.NativeWorldGraphTests().function(source, name)
        self.assertEqual(contracts.tokens(body), contracts.tokens(expected))

    def assert_driver(self, source):
        source = contracts.without_comments(source)
        self.assertNotRegex(source, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        includes = [
            f"{name}_cases.h"
            for suite in SUITES
            for name in (AUTHORING_BRANCHES if suite == "cell_link_authoring" else (suite,))
        ]
        self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M),
                         [*includes, *(f"{name}_cases.h" for name in (*TRIP_BRANCHES, *ARRIVAL_BRANCHES))])
        main = graph.NativeWorldGraphTests().function(source, "main")
        bindings = re.findall(
            r'const bool (\w+) = run_suite\("(\w+)", ((?:::)?run_\w+)\);', main
        )
        expected = [
            (suite, "run_link_authoring" if suite == "cell_link_authoring" else f"::run_{suite}_cases")
            for suite in SUITES
        ]
        self.assertEqual([(label, wrapper) for _, label, wrapper in bindings], expected)
        grouped_calls = " ".join(
            f"::run_{name}_cases," for name in (*AUTHORING_BRANCHES, *TRIP_BRANCHES, *ARRIVAL_BRANCHES)
        )
        self.assert_function(source, "run_link_authoring", f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {grouped_calls} }};
            for (auto run_case : cases) {{
                try {{
                    if (!run_case()) {{ passed = false; }}
                }} catch (...) {{
                    if (!first_exception) {{ first_exception = std::current_exception(); }}
                }}
            }}
            if (first_exception) {{ std::rethrow_exception(first_exception); }}
            return passed;
        """)
        self.assertEqual(len({local for local, _, _ in bindings}), len(SUITES))
        calls = " ".join(
            f'const bool {local} = run_suite("{label}", {wrapper});'
            for local, label, wrapper in bindings
        )
        outcome = " && ".join(local for local, _, _ in bindings)
        self.assert_function(source, "main", f"{calls} return {outcome} ? EXIT_SUCCESS : EXIT_FAILURE;")
        self.assert_function(source, "run_suite", r"""
            try {
                const bool passed = run_cases();
                std::cout << "native_world_references: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                return passed;
            } catch (...) {
                std::cout << "native_world_references: " << name << ": FAIL (unexpected exception)\n";
                return false;
            }
        """)

    def assert_fixture(self, source):
        source = contracts.without_comments(source)
        includes = re.findall(graph.CPP_INCLUDE, source, re.M)
        self.assertEqual(includes.count("core/egp_world/player_travel.h"), 1)
        self.assertEqual(includes.count("player_travel_cases.h"), 1)
        self.assert_function(source, "run_player_binding_cases",
                             "return egp::native_world_test::player_binding_cases::local_player_handoff();")

    def assert_manifest(self, source):
        target = re.search(r'(?ms)^target\("egp-world-references"\)\n(.*?)^target_end\(\)', source)
        self.assertIsNotNone(target)
        body = target[1]
        units = re.search(r"(?ms)^\s*add_files\((.*?)^\s*add_headerfiles\(", body)
        headers = re.search(r"(?ms)^\s*add_headerfiles\((.*?)^\s*if is_plat", body)
        self.assertIsNotNone(units)
        self.assertIsNotNone(headers)
        files = re.findall(r'path\.join\((\w+), "([^"]+)"\)', units[1])
        declarations = re.findall(r'path\.join\((\w+), "([^"]+)"\)', headers[1])
        self.assertEqual(len(files), 36)
        self.assertEqual(len(set(files)), 36)
        self.assertEqual(files[-8 - len(TRIP_UNITS):], [
            ("world", "persistent_transfer.cpp"), ("world", "player_travel.cpp"),
            ("world", "player_action.cpp"), ("world", "cell_link.cpp"),
            ("world", "timers.cpp"), ("world", "timed_level.cpp"),
            *(("world", f"{name}.cpp") for name in TRIP_UNITS),
            ("world", "character_arrival.cpp"), ("fixtures", "references.cpp"),
        ])
        self.assertEqual(len(declarations), 99)
        self.assertEqual(len(set(declarations)), 99)
        new_headers = [("world", f"{name}.h") for name in (*TRIP_HEADERS, "character_arrival")]
        start = declarations.index(("world", "document_migration.h")) + 1
        self.assertEqual(declarations[start:start + len(new_headers)], new_headers)
        authoring_tail = [
            ("fixtures", "cell_link_inputs.h"),
            *(("fixtures", f"{branch}_cases.h") for branch in AUTHORING_BRANCHES[1:]),
            ("fixtures", "character_authored_source.h"),
            ("fixtures", "character_role_edit_cases.h"),
            *(("fixtures", name) for name in (*TRIP_FIXTURES, *ARRIVAL_FIXTURES)),
        ]
        self.assertEqual(declarations[-len(authoring_tail):], authoring_tail)
        for item, previous in (
            (("world", "player_travel.h"), ("world", "persistent_transfer.h")),
            (("world", "timers.h"), ("world", "fixed_step.h")),
            (("world", "timed_level.h"), ("world", "timers.h")),
            (("fixtures", "player_binding_cases.h"), ("fixtures", "transition_owner_cases.h")),
            (("fixtures", "player_return_cases.h"), ("fixtures", "player_binding_cases.h")),
            (("fixtures", "player_chain_cases.h"), ("fixtures", "player_return_cases.h")),
            (("fixtures", "player_action_cases.h"), ("fixtures", "player_chain_cases.h")),
            (("fixtures", "cell_link_authoring_cases.h"), ("fixtures", "player_action_replacement_cases.h")),
            (("fixtures", "authoring_epoch_cases.h"), ("fixtures", "cell_link_authoring_cases.h")),
        ):
            self.assertEqual(declarations.count(item), 1)
            self.assertEqual(declarations.count(previous), 1)
            self.assertEqual(declarations.index(item), declarations.index(previous) + 1)
        self.assertEqual(re.findall(r'(?m)^\s*add_deps\("([^"]+)"\)', body), ["egp-world"])
        for path in (
            graph.ENGINE / "core/egp_world/player_travel.cpp",
            graph.ENGINE / "core/egp_world/player_travel.h",
            FIXTURE,
        ):
            self.assertTrue((graph.ROOT / path).is_file(), path)
        return files, declarations

    def test_live_eighteen_result_dispatch_and_dependencies(self):
        self.assert_driver(graph.source(DRIVER))
        self.assert_fixture(graph.source(FIXTURE))
        files, declarations = self.assert_manifest(graph.source(MANIFEST))
        checker = graph.NativeWorldGraphTests()
        base = checker.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        archive = [graph.WORLD / name for name in ("world.cpp", "scheduler.cpp")]
        self.assertEqual(checker.entries(base, "add_files", archive), archive)
        sources = [graph.LUA_ROOTS[alias] / name for alias, name in files]
        headers = {graph.LUA_ROOTS[alias] / name for alias, name in declarations}
        self.assert_reachable_headers(checker.headers([*sources, *archive]), headers, archive)

    def assert_reachable_headers(self, reachable, declarations, archive):
        identity = graph.WORLD / "terrain_identity.h"
        self.assertNotIn(identity, declarations)
        implicit = {unit.with_suffix(".h") for unit in archive} | {identity}
        self.assertEqual(reachable, declarations | implicit)
        self.assertEqual(len(reachable), 102)

    def test_rejects_omitting_world_terrain_identity_include(self):
        files, declarations = self.assert_manifest(graph.source(MANIFEST))
        sources = [graph.LUA_ROOTS[alias] / name for alias, name in files]
        headers = {graph.LUA_ROOTS[alias] / name for alias, name in declarations}
        archive = [graph.WORLD / name for name in ("world.cpp", "scheduler.cpp")]
        checker = graph.NativeWorldGraphTests()
        inputs = [*sources, *archive]
        reachable = checker.headers(inputs)
        self.assert_reachable_headers(reachable, headers, archive)

        world = graph.WORLD / "world.h"
        include = '#include "terrain_identity.h"'
        source = graph.cpp
        self.assertEqual(re.findall(graph.CPP_INCLUDE, source(world), re.M).count("terrain_identity.h"), 1)
        self.assertEqual(source(world).count(include), 1)

        def without_identity(path):
            code = source(path)
            return code.replace(include, "", 1) if path == world else code

        with patch.object(graph, "cpp", side_effect=without_identity):
            altered = checker.headers(inputs)
        self.assertEqual(altered, reachable - {graph.WORLD / "terrain_identity.h"})
        with self.assertRaisesRegex(AssertionError, "terrain_identity"):
            self.assert_reachable_headers(altered, headers, archive)

    def test_rejects_omitted_or_misbound_dispatch_and_bad_exit(self):
        driver = graph.source(DRIVER)
        binding = 'const bool player_binding_passed = run_suite("player_binding", ::run_player_binding_cases);'
        previous = 'const bool transition_owner_passed = run_suite("transition_owner", ::run_transition_owner_cases);'
        action = 'const bool player_action_passed = run_suite("player_action", ::run_player_action_cases);'
        cell_link = 'const bool cell_link_authoring_passed = run_suite("cell_link_authoring", run_link_authoring);'
        role = 'const bool character_role_edit_passed = run_suite("character_role_edit", ::run_character_role_edit_cases);'
        for old, replacement in (
            ('#include "player_binding_cases.h"', ""),
            (binding, ""),
            (binding, binding.replace("::run_player_binding_cases", "::run_player_travel_cases")),
            (f"{previous}\n\t{binding}", f"{binding}\n\t{previous}"),
            (" && player_binding_passed", ""),
            (" && player_binding_passed", " && true"),
            (" && player_chain_passed", ""),
            (" && player_action_passed", ""),
            ('#include "cell_link_authoring_cases.h"', ""),
            (cell_link, ""),
            (cell_link, cell_link.replace("run_link_authoring", "::run_cell_link_authoring_cases")),
            (cell_link, cell_link.replace("run_link_authoring", "::run_player_action_cases")),
            ('#include "cell_link_cycle_cases.h"', ""),
            ("::run_cell_link_cycle_cases,", "::run_cell_link_recovery_cases,"),
            (f"{action}\n\t{cell_link}", f"{cell_link}\n\t{action}"),
            (cell_link, cell_link.replace("= run_suite", "= player_action_passed && run_suite")),
            ("\n\t\t\t&& cell_link_authoring_passed", ""),
            ("\n\t\t\t&& cell_link_authoring_passed", "\n\t\t\t&& true"),
            ('#include "character_role_edit_cases.h"', ""),
            (role, ""),
            (role, role.replace("::run_character_role_edit_cases", "::run_timed_level_rejection_cases")),
            (f"{cell_link}\n\t{role}", f"{role}\n\t{cell_link}"),
            (role, role.replace("= run_suite", "= cell_link_authoring_passed && run_suite")),
            (" && character_role_edit_passed", ""),
            (" && character_role_edit_passed", " || character_role_edit_passed"),
            (": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
            ("return passed;\n\t} catch (...)", "return true;\n\t} catch (...)"),
            ("return false;", "return true;"),
        ):
            with self.subTest(mutation=old):
                self.assertEqual(driver.count(old), 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver(driver.replace(old, replacement, 1))

    def test_rejects_miswired_timed_level_children_with_binding_unchanged(self):
        driver = graph.source(DRIVER)
        self.assert_driver(driver)
        previous = LINK_BRANCHES[-1]
        for child in TIMED_LEVEL_BRANCHES:
            include = f'#include "{child}_cases.h"'
            call = f"::run_{child}_cases,"
            prior = f"::run_{previous}_cases,"
            ordered = f"{prior}\n\t\t{call}"
            for before, after in (
                (include, ""),
                (call, ""),
                (call, prior),
                (ordered, f"{call}\n\t\t{prior}"),
            ):
                with self.subTest(child=child, before=before, after=after):
                    self.assertEqual(driver.count(before), 1)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(driver.replace(before, after, 1))
            previous = child

    def test_rejects_missing_or_ignored_trip_and_arrival_children_with_binding_unchanged(self):
        driver = graph.source(DRIVER)
        self.assert_driver(driver)
        previous = TIMED_LEVEL_BRANCHES[-1]
        for child in (*TRIP_BRANCHES, *ARRIVAL_BRANCHES):
            include = f'#include "{child}_cases.h"'
            call = f"::run_{child}_cases,"
            prior = f"::run_{previous}_cases,"
            ordered = f"{prior}\n\t\t{call}"
            for before, after in (
                (include, ""),
                (call, ""),
                (call, prior),
                (ordered, f"{call}\n\t\t{prior}"),
                ("if (!run_case())", f"if (!run_case() && run_case != ::run_{child}_cases)"),
            ):
                with self.subTest(child=child, before=before, after=after):
                    self.assertEqual(driver.count(before), 1)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(driver.replace(before, after, 1))
            previous = child

    def test_rejects_omitted_fixture_helper_or_manifest_dependencies(self):
        fixture = graph.source(FIXTURE)
        helper = "return egp::native_world_test::player_binding_cases::local_player_handoff();"
        self.assertEqual(fixture.count(helper), 1)
        with self.assertRaises(AssertionError):
            self.assert_fixture(fixture.replace(helper, "return true;", 1))
        manifest = graph.source(MANIFEST)
        for declaration in (
            'path.join(world, "player_travel.cpp"),',
            'path.join(world, "player_travel.h"),',
            'path.join(fixtures, "player_binding_cases.h"),',
            'path.join(fixtures, "cell_link_authoring_cases.h"),',
            'path.join(world, "cell_link.cpp"),',
            'path.join(fixtures, "cell_link_barrier_cases.h"),',
            'path.join(world, "timed_level.cpp"),',
            'path.join(world, "timers.h"),',
            'path.join(fixtures, "timed_level_cases.h"),',
            'path.join(fixtures, "character_authored_source.h"),',
            'path.join(fixtures, "character_role_edit_cases.h")',
            *(f'path.join(world, "{name}.cpp"),' for name in TRIP_UNITS),
            *(f'path.join(world, "{name}.h"),' for name in TRIP_HEADERS),
            *(f'path.join(fixtures, "{name}")' for name in TRIP_FIXTURES),
            'path.join(world, "character_arrival.cpp"),',
            'path.join(world, "character_arrival.h"),',
            *(f'path.join(fixtures, "{name}")' for name in ARRIVAL_FIXTURES),
        ):
            self.assertEqual(manifest.count(declaration), 1)
            with self.subTest(omitted=declaration), self.assertRaises(AssertionError):
                self.assert_manifest(manifest.replace(declaration, "", 1))

        ordered = (
            'path.join(fixtures, "player_action_replacement_cases.h"),\n'
            '        path.join(fixtures, "cell_link_authoring_cases.h"),\n'
            '        path.join(fixtures, "authoring_epoch_cases.h"),'
        )
        self.assertEqual(manifest.count(ordered), 1)
        moved = (
            'path.join(fixtures, "player_action_replacement_cases.h"),\n'
            '        path.join(fixtures, "authoring_epoch_cases.h"),\n'
            '        path.join(fixtures, "cell_link_authoring_cases.h"),'
        )
        with self.assertRaises(AssertionError):
            self.assert_manifest(manifest.replace(ordered, moved, 1))

        source = 'path.join(fixtures, "character_authored_source.h")'
        role = 'path.join(fixtures, "character_role_edit_cases.h")'
        ordered = f"{source},\n        {role}"
        self.assertEqual(manifest.count(ordered), 1)
        with self.assertRaises(AssertionError):
            self.assert_manifest(manifest.replace(ordered, f"{role},\n        {source}", 1))

    def test_marker_manifest_suffix_rejects_reordered_and_duplicate_declarations(self):
        manifest = graph.source(MANIFEST)
        marker, refusal = (f'path.join(fixtures, "{name}")' for name in ARRIVAL_FIXTURES[-2:])
        ordered = f"{marker},\n        {refusal}"
        self.assertEqual(manifest.count(ordered), 1)
        for mutated in (f"{refusal},\n        {marker}", f"{marker},\n        {refusal},\n        {refusal}"):
            with self.subTest(suffix=mutated), self.assertRaises(AssertionError):
                self.assert_manifest(manifest.replace(ordered, mutated, 1))


if __name__ == "__main__":
    unittest.main()
