"""Offline control-flow checks for the native World fixture drivers."""

import re
import unittest

import test_native_world_graph as graph


SUITES = {
    driver: tuple(suites.split())
    for _, driver, _, suites in graph.ACTIVE + graph.LATER
    if suites and driver not in {"dedicated_lifecycle", "parity"}
}
# Check the driver even before the continuity target is activated in the root graph.
SUITES.setdefault("continuity", ("survival", "level", "restore_clock", "hierarchy", "viewport"))
SESSION_PUMP_SUITES = ("session_pump", "session_pump_failure", "session_host", "session_host_60", "session_batch", "session_host_terminal", "session_host_batch")
SUITES.setdefault("session_pump_main", SESSION_PUMP_SUITES)
SESSION_OBSERVER_SUITES = ("session_multitick", "session_observer_edge")
SUITES.setdefault("session_observer_main", SESSION_OBSERVER_SUITES)
# Require the editor-input additions while the xmake inventory is updated independently.
SUITES["editor_input"] = (
    "editor_session", "manipulation", "viewport_controller", "frame_delivery", "multi_edit", "scene_role_play",
    "editor_cook", "export_entry", "export_launch", "authored_player", "play_restart",
)
EDITOR_COOK_HEADERS = ("cook_cache_cases.h", "cook_cache_prefab_cases.h", "cook_cache_order_cases.h")
EDITOR_COOK_CALLS = (
    ("uncached", "::run_editor_cook_cases()"),
    ("setup", "::run_cook_cache_prefab_setup()"),
    ("cache", "::run_cook_cache_cases()"),
    ("prefab", "::run_cook_cache_prefab_cases()"),
    ("order", "::run_cook_cache_order_cases()"),
)
CASE_STEMS = {"export_entry": "scene_export_entry"}
CHARACTER_TRIP_CHILDREN = ("character_trip", "character_trip_rejection", "character_trip_history")
REFERENCES_TAIL_CHILDREN = (*CHARACTER_TRIP_CHILDREN, "character_arrival", "character_arrival_horizon", "character_arrival_marker", "character_arrival_marker_refusal")
LINKED_GROUPS = {
    ("references", "cell_link_authoring"): ("run_link_authoring", (
        "cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
        "cell_timer_contrast", "timed_level", "timed_level_rejection", *REFERENCES_TAIL_CHILDREN,
    )),
    ("transition", "cell_tag_dormant"): ("run_dormant_recovery", (
        "cell_tag_dormant", "cell_resume_continuity",
    )),
    ("mutations", "timer"): ("run_timer_group", ("timer", "character_timer")),
    ("component_switches", "switch_store"): ("run_switch_store_group", (
        "switch_store", "character_replacement", "character_replacement_rejection", "character_replacement_slots",
    )),
}
SUITE_CALL = graph.SUITE_CALL.replace("::(run_", "((?:::)?run_")


def suite_runner(driver, suite):
    if (driver, suite) == ("editor_input", "editor_cook"):
        return "run_editor_cook_group"
    group = LINKED_GROUPS.get((driver, suite))
    return group[0] if group else f"::run_{CASE_STEMS.get(suite, suite)}_cases"


def suite_headers(driver):
    headers = [f"{CASE_STEMS.get(suite, suite)}_cases.h" for suite in SUITES[driver]]
    for (owner, label), (_, children) in LINKED_GROUPS.items():
        if owner == driver:
            position = (headers.index(f"{label}_cases.h") + 1
                        if driver in {"mutations", "references", "transition"} else len(headers))
            headers[position:position] = [f"{child}_cases.h" for child in children[1:]
                                          if child not in REFERENCES_TAIL_CHILDREN]
    if driver == "editor_input":
        position = headers.index("editor_cook_cases.h") + 1
        headers[position:position] = EDITOR_COOK_HEADERS
    if driver == "references":
        headers.extend(f"{child}_cases.h" for child in REFERENCES_TAIL_CHILDREN)
    return headers
SCALAR_COMPONENT_SUITES = (
    "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
)
TAGGED_TRANSITION_SUITES = ("cell_tag_resume", "cell_tag_dormant")
TRANSITION_SUITES = (
    "level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer", "cell_recovery",
    "cell_move", "cell_resume", "cell_move_owner", "cell_save_proposal",
    "proposal_lifetime", "cell_move_successor", "successor_proposal", "cell_pose", "cell_pose_refusal",
    *SCALAR_COMPONENT_SUITES, *TAGGED_TRANSITION_SUITES, "terrain_transition", "terrain_resume", "cell_move_value",
    "save_reconstruct", "save_reconstruct_negative", "save_duration",
)
SUITES["transition"] = TRANSITION_SUITES
SESSION_SUITES = (
    "standalone", "tick", "checkpoint", "frame", "play", "standalone_physics", "cooked_scene", "cooked_start",
    "cooked_generic", "prefab_play_cook",
    "signal_start", "behavior_player", "standalone_player",
    "signal_progress", "behavior_sequence", "sequence_resume", "standalone_sequence",
    "session_timers",
)
SUITES["session"] = SESSION_SUITES
# Verify both new drivers before their graphs are integrated.
SUITES["mutations"] = ("structural", "timer", "change_stream", "scene_operation", "scene_role_deletion")
SUITES["observers"] = ("read_frame", "component_validation", "change_stream")
SUITES["authoring_storage"] = ("storage_workload", "document_migration")
SUITES["tags"] = ("tag_snapshot", "tag_lifetime", "tag_checkpoint", "tag_delta")
SUITES["prefab"] = ("prefab_edit", "prefab_definition")
SUITES["runtime"] = (
    "runtime", "history", "component_snapshot", "presentation", "live_participant",
    "terrain_identity", "terrain_checkpoint", "terrain_runtime",
)
RUNTIME_TAGS_HEARING_SUITES = ("hearing_feed", "hearing_feed_owner", "restored_hearing_combined")
SUITES["runtime_tags"] = (
    "runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement",
    "restored_participant", "restored_sequence", "navigation_request", "sequence_epoch",
    "sequence_sibling", "sequence_reservations", "sequence_capture", "sequence_capture_refusal", "behavior_target",
    "sequence_sharing", *RUNTIME_TAGS_HEARING_SUITES, "terrain_sequence",
    "terrain_sibling", "terrain_bound_sibling", "terrain_restored", "terrain_shared_sequence",
)
SUITES["authoring_edits"] = ("history_branch", "prefab_inspector")
SUITES["authoring_discard"] = (
    "authoring_discard", "authoring_discard_rejection", "authoring_discard_panel", "authoring_budget",
    "scene_role_history", "scene_role_migration",
)
SUITES["references"] = (
    "authoring_reference", "authoring_selection", "authoring_availability",
    "prefab_reselection", "authoring_ancestry", "authoring_publication",
    "resume_publication", "edited_resume",
    "replacement_sibling", "persistent_transfer", "player_travel", "transition_owner",
    "player_binding", "player_return", "player_chain", "player_action",
    "cell_link_authoring", "character_role_edit",
)
RECORD_SUITES = (
    "authoring_record", "authoring_json_writer", "scene_export",
    "scene_role_record", "scene_role_versions", "scene_role_writer",
)
SCENE_ROLE_SUITES = ("scene_role", "scene_role_membership")
SUITES["authoring_record"] = RECORD_SUITES
SUITES["scene_roles"] = SCENE_ROLE_SUITES
REFERENCE_LOCALS = (
    "reference", "selection", "availability", "reselection", "ancestry", "publication",
    "resume_publication", "edited_resume",
    "replacement_sibling", "persistent_transfer", "player_travel", "transition_owner",
    "player_binding", "player_return", "player_chain", "player_action",
    "cell_link_authoring", "character_role_edit",
)
REFERENCE_PUBLICATION_WRAPPER = """
    const bool publication_passed = egp::native_world_test::authoring_publication_cases::publication_provenance();
    const bool epoch_passed = ::run_authoring_epoch_cases();
    return publication_passed && epoch_passed;
"""
TABLE_DRIVERS = {"systems", "authoring", "continuity", "transition", "roundtrip", "tags"}


def without_comments(code):
    """Remove C++ comments without removing quoted diagnostics."""
    pattern = r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|//[^\n]*|/\*.*?\*/"""
    return re.sub(pattern, lambda match: match[1] or " ", code, flags=re.S)


def tokens(code):
    """Preserve literal contents and token boundaries while ignoring layout."""
    return re.findall(r""" "(?:\\.|[^"\\])*" | '(?:\\.|[^'\\])*' | :: | && | \|\| | \w+ | [^\w\s] """, code, re.X)


class WorldDriverContractTests(unittest.TestCase):
    def assert_body(self, code, name, expected):
        actual = graph.NativeWorldGraphTests().function(code, name)
        self.assertEqual(tokens(actual), tokens(expected), f"{name} control flow")

    def assert_aggregate(self, driver, code):
        code = without_comments(code)
        if driver == "session_observer_main":
            self.assert_session_observer(code)
            return
        suites = SUITES[driver]
        bindings = [(name, suite_runner(driver, name)) for name in suites]
        self.assertNotRegex(code, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        found = [
            (name or item, call or function)
            for name, call, item, function in re.findall(SUITE_CALL, code)
        ]
        self.assertEqual(found, bindings, "mandatory suite entries")
        includes = re.findall(graph.CPP_INCLUDE, code, re.M)
        self.assertCountEqual(
            [path for path in includes if path.endswith("_cases.h")],
            suite_headers(driver),
            "mandatory suite headers",
        )
        if driver == "editor_input":
            self.assertEqual(includes, suite_headers(driver), "ordered Editor Input headers")
            initializers = "\n".join(f"const bool {local} = {call};" for local, call in EDITOR_COOK_CALLS)
            outcome = " && ".join(local for local, _ in EDITOR_COOK_CALLS)
            self.assert_body(code, "run_editor_cook_group", f"{initializers}\nreturn {outcome};")
        if driver in {"runtime", "transition", "runtime_tags", "session_pump_main"}:
            self.assertEqual(includes, suite_headers(driver), f"ordered {driver} headers")
        marker_stem = {"authoring_record": "record", "session_pump_main": "session_pump"}.get(driver, driver)
        prefix = f'"native_world_{marker_stem}: "'
        if driver in TABLE_DRIVERS:
            table = re.search(r"constexpr Suite suites\[\]\s*=\s*\{(.*?)\};", code, re.S)
            self.assertIsNotNone(table, "mandatory suite table")
            self.assertEqual(
                tokens(table[1]),
                tokens("".join(f'{{ "{name}", {runner} }},' for name, runner in bindings)),
                "literal suite table",
            )
            self.assert_body(code, "main", f"""
                bool all_passed = true;
                for (const Suite &suite : suites) {{
                    bool passed = false;
                    const char *result;
                    try {{
                        passed = suite.run();
                        result = passed ? "PASS" : "FAIL";
                    }} catch (...) {{
                        result = "FAIL (unexpected exception)";
                    }}
                    std::cout << {prefix} << suite.name << ": " << result << '\\n';
                    all_passed = all_passed && passed;
                }}
                return all_passed ? 0 : 1;
            """)
        else:
            if driver == "references":
                locals_ = REFERENCE_LOCALS
            elif driver == "prefab":
                locals_ = tuple(name.removeprefix("prefab_") for name in suites)
            else:
                locals_ = suites
            calls = "".join(
                f'const bool {local}_passed = run_suite("{name}", {runner});'
                for (name, runner), local in zip(bindings, locals_, strict=True)
            )
            outcome = " && ".join(f"{local}_passed" for local in locals_)
            success, failure = ("0", "1") if driver == "extended" else ("EXIT_SUCCESS", "EXIT_FAILURE")
            self.assert_body(code, "main", f"{calls} return {outcome} ? {success} : {failure};")
            result_stream, exception_stream = (
                ("(passed ? std::cout : std::cerr)", "std::cerr")
                if driver in {"editor_input", "scene_roles", "session_pump_main"}
                else ("std::cout", "std::cout")
            )
            self.assert_body(code, "run_suite", f"""
                try {{
                    const bool passed = run_cases();
                    {result_stream} << {prefix} << name << ": " << (passed ? "PASS" : "FAIL") << '\\n';
                    return passed;
                }} catch (...) {{
                    {exception_stream} << {prefix} << name << ": FAIL (unexpected exception)\\n";
                    return false;
                }}
            """)

    def assert_session_observer(self, code):
        self.assertEqual(SUITES["session_observer_main"], SESSION_OBSERVER_SUITES)
        expected = r"""
            #if !defined(__cpp_exceptions) && !defined(_CPPUNWIND)
            #error "Session observer checks require C++ exceptions"
            #endif
            #include "session_multitick_cases.h"
            #include "session_observer_edge_cases.h"
            #include <cstdlib>
            #include <iostream>
            namespace {
            enum class Result { Passed, Failed, Threw };
            Result attempt(bool (*run)()) noexcept {
                try { return run() ? Result::Passed : Result::Failed; }
                catch (...) { return Result::Threw; }
            }
            void report(const char *name, Result result) {
                const bool passed = result == Result::Passed;
                (passed ? std::cout : std::cerr) << "native_world_session_observer: " << name << ": "
                    << (passed ? "PASS" : result == Result::Threw ? "FAIL (unexpected exception)" : "FAIL") << '\n';
            }
            }
            int main() {
                const Result multitick = attempt(run_session_multitick_cases);
                const Result edges = attempt(run_session_observer_edge_cases);
                report("session_multitick", multitick);
                report("session_observer_edge", edges);
                return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;
            }
        """
        directives = r"(?m)^[ \t]*(#[^\n]+)$"
        self.assertEqual([tokens(line) for line in re.findall(directives, code)],
                         [tokens(line) for line in re.findall(directives, expected)])
        self.assertEqual(tokens(code), tokens(expected), "session observer driver control flow")

    def test_session_observer_attempts_both_routes_and_requires_both_results(self):
        driver = "session_observer_main"
        code = graph.source(graph.FIXTURES / f"{driver}.cpp")
        self.assert_aggregate(driver, code)
        for label in SESSION_OBSERVER_SUITES:
            fixture = graph.cpp(graph.FIXTURES / f"{label}_cases.h")
            self.assertEqual(len(re.findall(rf"(?m)^inline bool run_{label}_cases\(\)\s*\{{", fixture)), 1)
        self.assertTrue(set(SESSION_OBSERVER_SUITES).isdisjoint(SUITES["session_pump_main"]))
        first = "const Result multitick = attempt(run_session_multitick_cases);"
        second = "const Result edges = attempt(run_session_observer_edge_cases);"
        pair = f"{first}\n\t{second}"
        exit_gate = "return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;"
        for before, after in (
            ("#if !defined(__cpp_exceptions) && !defined(_CPPUNWIND)",
             "#if !defined(__cpp_exceptions) || !defined(_CPPUNWIND)"),
            ('#error "Session observer checks require C++ exceptions"', ""),
            ('#include "session_observer_edge_cases.h"', ""),
            (first, ""),
            (second, ""),
            (pair, f"{second}\n\t{first}"),
            (second, f"{second}\n\t{second}"),
            (second, second.replace("run_session_observer_edge_cases", "run_session_multitick_cases")),
            (second, f"if (multitick != Result::Passed) {{ return EXIT_FAILURE; }}\n\t{second}"),
            (second, "const Result edges = multitick == Result::Threw ? Result::Failed : attempt(run_session_observer_edge_cases);"),
            ("return run() ? Result::Passed : Result::Failed;", "return run() ? Result::Passed : Result::Passed;"),
            ("catch (...) {", "catch (int) {"),
            ("return Result::Threw;", "throw;"),
            ('"FAIL (unexpected exception)"', '"FAIL"'),
            ("passed ? std::cout : std::cerr", "std::cout"),
            ('report("session_observer_edge", edges);', 'report("session_observer_edge", multitick);'),
            ('"native_world_session_observer: "', '"native_world_session_pump: "'),
            (exit_gate, exit_gate.replace("&&", "||")),
            (exit_gate, exit_gate.replace("multitick == Result::Passed && ", "")),
            (exit_gate, "return EXIT_SUCCESS;"),
        ):
            with self.subTest(changed=before):
                self.assertEqual(code.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_aggregate(driver, code.replace(before, after, 1))

    def test_aggregate_drivers_require_every_result(self):
        for driver in SUITES:
            with self.subTest(driver=driver):
                self.assert_aggregate(driver, graph.source(graph.FIXTURES / f"{driver}.cpp"))

    def test_session_pump_attempts_all_seven_suites_and_requires_all_results(self):
        driver = "session_pump_main"
        self.assertEqual(SUITES[driver], SESSION_PUMP_SUITES)
        code = graph.source(graph.FIXTURES / f"{driver}.cpp")
        self.assert_aggregate(driver, code)
        attempts = [
            f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);'
            for name in SESSION_PUMP_SUITES
        ]
        results = " && ".join(f"{name}_passed" for name in SESSION_PUMP_SUITES)
        exit_gate = f"return {results} ? EXIT_SUCCESS : EXIT_FAILURE;"
        mutations = []
        for index, (name, attempt) in enumerate(zip(SESSION_PUMP_SUITES, attempts, strict=True)):
            header = f'#include "{name}_cases.h"'
            fixture = graph.cpp(graph.FIXTURES / f"{name}_cases.h")
            fixture_tokens = tokens(fixture)
            wrapper = f"run_{name}_cases"
            self.assertEqual(fixture_tokens.count(wrapper), 1)
            offset = fixture_tokens.index(wrapper) - 2
            declaration = tokens(f"inline bool {wrapper}() {{")
            self.assertEqual(fixture_tokens[offset:offset + len(declaration)], declaration)
            replacement = SESSION_PUMP_SUITES[(index + 1) % len(SESSION_PUMP_SUITES)]
            required = " && ".join(f"{suite}_passed" for suite in SESSION_PUMP_SUITES if suite != name)
            mutations.extend((
                (header, ""),
                (header, f"{header}\n{header}"),
                (attempt, ""),
                (attempt, f"{attempt}\n{attempt}"),
                (attempt, attempt.replace(f"::run_{name}_cases", f"::run_{replacement}_cases")),
                (attempt, attempt.replace(f'"{name}"', f'"{replacement}"')),
                (exit_gate, exit_gate.replace(results, required)),
            ))
            if index:
                previous = SESSION_PUMP_SUITES[index - 1]
                mutations.extend((
                    (attempt, attempt.replace("= run_suite", f"= {previous}_passed && run_suite")),
                    (attempt, f"if (!{previous}_passed) {{ return EXIT_FAILURE; }}\n{attempt}"),
                ))
                adjacent = f"{attempts[index - 1]}\n\t{attempt}"
                mutations.append((adjacent, f"{attempt}\n\t{attempts[index - 1]}"))
        mutations.extend((
            ('"native_world_session_pump: "', '"native_world_session_pump_main: "'),
            ("(passed ? std::cout : std::cerr)", "std::cout"),
            ("std::cerr <<", "std::cout <<"),
            ('(passed ? "PASS" : "FAIL")', '"PASS"'),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            ("return false;", "throw;"),
            ("catch (...) {", "catch (int) {"),
            (r'": FAIL (unexpected exception)\n"', r'": PASS\n"'),
            (exit_gate, "return EXIT_SUCCESS;"),
            (exit_gate, exit_gate.replace(" && ", " || ")),
        ))
        for before, after in mutations:
            with self.subTest(changed=before, replacement=after):
                self.assertGreaterEqual(code.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_aggregate(driver, code.replace(before, after, 1))

    def test_scene_roles_requires_both_cases_after_record(self):
        targets = tuple(SUITES)
        self.assertIn("authoring_record", targets)
        record = targets.index("authoring_record")
        self.assertEqual(targets[record:record + 2], ("authoring_record", "scene_roles"))
        driver = graph.source(graph.FIXTURES / "scene_roles.cpp")
        self.assert_aggregate("scene_roles", driver)
        fixture = graph.source(graph.FIXTURES / "scene_role_cases.h")
        self.assertEqual(tokens(fixture).count("run_scene_role_cases"), 1)
        self.assert_body(fixture, "run_scene_role_cases", """
            return egp::native_world_test::scene_role_cases::run();
        """)
        for before, after in (
            ('"native_world_scene_roles: "', '"native_world_scene_role: "'),
            (r'": FAIL (unexpected exception)\n"', r'": PASS\n"'),
            ("(passed ? std::cout : std::cerr)", "std::cout"),
            ("std::cerr <<", "std::cout <<"),
            ("return false;", "return true;"),
            (": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
        ):
            with self.subTest(altered=before, replacement=after):
                self.assertIn(before, driver)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate("scene_roles", driver.replace(before, after, 1))

    def test_role_additions_require_real_wrappers_and_independent_results(self):
        for driver, suites, first_added in (
            ("scene_roles", SCENE_ROLE_SUITES, 1),
            ("authoring_record", RECORD_SUITES, 3),
        ):
            code = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assert_aggregate(driver, code)
            self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), [f"{name}_cases.h" for name in suites])
            for previous, suite in zip(suites[first_added - 1:-1], suites[first_added:], strict=True):
                with self.subTest(driver=driver, suite=suite):
                    header = f"{suite}_cases.h"
                    wrapper = f"run_{suite}_cases"
                    fixture = graph.cpp(graph.FIXTURES / header)
                    declaration = rf"(?m)^inline bool {wrapper}\(\)\s*\{{"
                    self.assertEqual(len(re.findall(declaration, fixture)), 1)
                    delegate = f"egp::native_world_test::{suite}_cases::run()"
                    expected = f"return {delegate};"
                    if suite == "scene_role_record":
                        expected = rf"""
                            if (!{delegate}) {{
                                std::cerr << "native_world scene role record: persisted membership or links differ\n";
                                return false;
                            }}
                            return true;
                        """
                    self.assert_body(fixture, wrapper, expected)

                    entry = f'const bool {suite}_passed = run_suite("{suite}", ::{wrapper});'
                    preceding = f'const bool {previous}_passed = run_suite("{previous}", ::run_{previous}_cases);'
                    self.assertIn(entry, code)
                    self.assertIn(preceding, code)
                    reordered = code.replace(preceding, "PRECEDING_ROLE_SUITE", 1).replace(entry, preceding, 1)
                    reordered = reordered.replace("PRECEDING_ROLE_SUITE", entry, 1)
                    for altered in (reordered, code.replace(entry, "", 1),
                                    code.replace(entry, f"{entry}\n{entry}", 1)):
                        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                            self.assert_aggregate(driver, altered)
                    skipped = code.replace(entry, f"if (false) {{ {entry} }}", 1)
                    with self.assertRaisesRegex(AssertionError, "main control flow"):
                        self.assert_aggregate(driver, skipped)

                    ignored, count = re.subn(rf"&&\s*{suite}_passed\b", "", code)
                    self.assertEqual(count, 1)
                    with self.assertRaisesRegex(AssertionError, "main control flow"):
                        self.assert_aggregate(driver, ignored)

                    include = f'#include "{header}"'
                    with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                        self.assert_aggregate(driver, code.replace(include, f"// {include}", 1))

    def test_editor_input_requires_discard_inside_the_existing_session_result(self):
        driver = graph.source(graph.FIXTURES / "editor_input.cpp")
        self.assert_aggregate("editor_input", driver)
        session = graph.cpp(graph.FIXTURES / "editor_session_cases.h")
        self.assertEqual(
            re.findall(graph.CPP_INCLUDE, session, re.M).count("authoring_session_discard_cases.h"), 1
        )
        self.assert_body(session, "run_editor_session_cases", """
            const bool session_passed = egp::native_world_test::editor_session_cases::exercise_session();
            const bool discard_passed = ::run_authoring_session_discard_cases();
            return session_passed && discard_passed;
        """)

        discard = graph.cpp(graph.FIXTURES / "authoring_session_discard_cases.h")
        self.assertEqual(
            re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", discard),
            ["run_authoring_session_discard_cases"],
        )
        expected = "return egp::native_world_test::authoring_session_discard_cases::run();"
        self.assert_body(discard, "run_authoring_session_discard_cases", expected)
        with self.assertRaises(AssertionError):
            self.assert_body(
                discard.replace(expected, "return true;", 1), "run_authoring_session_discard_cases", expected
            )

        extra = 'const bool discard_passed = run_suite("authoring_session_discard", ::run_authoring_session_discard_cases);'
        extended = driver.replace("int main() {", f"int main() {{\n\t{extra}", 1)
        self.assertNotEqual(extended, driver)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("editor_input", extended)

    def test_authoring_record_rejects_reordered_calls_and_wrong_markers(self):
        driver = graph.source(graph.FIXTURES / "authoring_record.cpp")
        self.assert_aggregate("authoring_record", driver)
        suites = RECORD_SUITES
        self.assertEqual(SUITES["authoring_record"], suites)
        self.assertEqual(
            re.findall(graph.CPP_INCLUDE, driver, re.M),
            [f"{suite}_cases.h" for suite in suites],
        )
        normal = '"native_world_record: "'
        exception = '"native_world_record: " << name << ": FAIL (unexpected exception)'
        outcome = "authoring_record_passed && authoring_json_writer_passed"
        first, second = (f'run_suite("{suite}", ::run_{suite}_cases)' for suite in suites[:2])
        self.assertLess(driver.index(first), driver.index(second))
        reordered = driver.replace(first, "FIRST_RECORD_CALL", 1).replace(second, first, 1)
        reordered = reordered.replace("FIRST_RECORD_CALL", second, 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("authoring_record", reordered)

        for before, after in (
            (normal, '"native_world_authoring_record: "'),
            (exception, exception.replace("native_world_record", "native_world_authoring_record")),
            (outcome, "authoring_record_passed"),
            (outcome, "authoring_json_writer_passed"),
            (outcome, "authoring_record_passed || authoring_json_writer_passed"),
            (" && scene_export_passed", ""),
            ("return false;", "return true;"),
        ):
            self.assertIn(before, driver)
            with self.subTest(altered=before, replacement=after):
                limit = -1 if before == normal else 1
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate("authoring_record", driver.replace(before, after, limit))

    def test_session_physics_and_record_scene_export_are_required_in_order(self):
        for driver, suites, required in (
            ("session", SESSION_SUITES, "standalone_physics"),
            ("authoring_record", RECORD_SUITES, "scene_export"),
        ):
            with self.subTest(driver=driver):
                self.assertEqual(SUITES[driver], suites)
                code = graph.source(graph.FIXTURES / f"{driver}.cpp")
                self.assert_aggregate(driver, code)
                self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), [f"{suite}_cases.h" for suite in suites])
                header = f"{required}_cases.h"
                wrapper = f"run_{required}_cases"
                fixture = graph.cpp(graph.FIXTURES / header)
                self.assertEqual(re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", fixture), [wrapper])
                graph.NativeWorldGraphTests().function(fixture, wrapper)
                include = f'#include "{header}"'
                after = code.replace(include, "", 1)
                self.assertNotEqual(code, after)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate(driver, after)

    def test_session_requires_the_cooked_cases_after_standalone_physics(self):
        code = graph.source(graph.FIXTURES / "session.cpp")
        self.assert_aggregate("session", code)
        self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), [f"{suite}_cases.h" for suite in SESSION_SUITES])
        for previous, suite in zip(SESSION_SUITES[5:-1], SESSION_SUITES[6:], strict=True):
            with self.subTest(suite=suite):
                header = f"{suite}_cases.h"
                fixture = graph.cpp(graph.FIXTURES / header)
                wrapper = f"run_{suite}_cases"
                declaration = rf"(?m)^inline bool {wrapper}\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                include = f'#include "{header}"'
                self.assertEqual(code.count(include), 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate("session", code.replace(include, "", 1))

                first = f'run_suite("{previous}", ::run_{previous}_cases)'
                second = f'run_suite("{suite}", ::{wrapper})'
                self.assertEqual(code.count(first), 1)
                self.assertEqual(code.count(second), 1)
                swapped = code.replace(first, "PREVIOUS_SUITE", 1).replace(second, first, 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("session", swapped.replace("PREVIOUS_SUITE", second, 1))

                short_circuited = code.replace(second, f"{previous}_passed && {second}", 1)
                with self.assertRaisesRegex(AssertionError, "main control flow"):
                    self.assert_aggregate("session", short_circuited)

                ignored, count = re.subn(rf"&&\s+{suite}_passed\b", "", code)
                self.assertEqual(count, 1)
                with self.assertRaisesRegex(AssertionError, "main control flow"):
                    self.assert_aggregate("session", ignored)

    def test_session_timers_attempts_all_children_before_reporting_failure(self):
        fixture = graph.cpp(graph.FIXTURES / "session_timers_cases.h")
        wrapper = "run_session_timers_cases"
        children = (
            ("normal", "session_timer"),
            ("rejection", "session_timer_rejection"),
            ("lifetime", "session_timer_lifetime"),
            ("limit", "session_timer_limit"),
            ("rate", "session_timer_rate"),
            ("live_rate", "session_timer_live_rate"),
            ("tick_input", "session_timer_tick_input"),
            ("rate_limits", "session_timer_rate_limits"),
            ("terminal", "session_timer_terminal"),
            ("history_limit", "session_timer_history_limit"),
            ("switch_normal", "session_timer_switch"),
            ("switch_rejection", "session_timer_switch_rejection"),
            ("switch_rate", "session_timer_switch_rate"),
            ("switch_terminal", "session_timer_switch_terminal"),
            ("character_receiver", "character_receiver"),
            ("character_rejection", "character_receiver_rejection"),
            ("character_cycle", "character_receiver_cycle"),
        )
        headers = [f"{child}_cases.h" for _, child in children]
        self.assertEqual(re.findall(graph.CPP_INCLUDE, fixture, re.M), headers)
        terminal_header = '#include "session_timer_terminal_cases.h"'
        history_header = '#include "session_timer_history_limit_cases.h"'
        header_pair = f"{terminal_header}\n{history_header}"
        self.assertEqual(fixture.count(header_pair), 1)
        swapped_headers = fixture.replace(header_pair, f"{history_header}\n{terminal_header}", 1)
        with self.assertRaises(AssertionError):
            self.assertEqual(re.findall(graph.CPP_INCLUDE, swapped_headers, re.M), headers)
        calls = [f"const bool {result} = invoke(::run_{child}_cases);" for result, child in children]
        outcome = "return " + " && ".join(result for result, _ in children) + ";"
        rethrow = "if (first) { std::rethrow_exception(first); }"
        expected = """
            std::exception_ptr first;
            const auto invoke = [&first](bool (*run)()) {
                try {
                    return run();
                } catch (...) {
                    if (!first) {
                        first = std::current_exception();
                    }
                    return false;
                }
            };
        """ + " ".join([*calls, rethrow, outcome])
        self.assert_body(fixture, wrapper, expected)
        outcome_match = re.search(r"\s+".join(map(re.escape, outcome.split())), fixture)
        self.assertIsNotNone(outcome_match, "mandatory timer conjunction")
        actual_outcome = outcome_match[0]
        for (result, _), call in zip(children, calls, strict=True):
            ignored = "return " + " && ".join(name for name, _ in children if name != result) + ";"
            for before, after in (
                (call, f"const bool {result} = true;"),
                (actual_outcome, ignored),
            ):
                self.assertEqual(fixture.count(before), 1)
                with self.subTest(replacement=after), self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_body(fixture.replace(before, after, 1), wrapper, expected)
        terminal_index = children.index(("terminal", "session_timer_terminal"))
        terminal, history = calls[terminal_index:terminal_index + 2]
        switch_terminal, receiver, refusal, cycle = calls[-4:]
        for child in headers[-3:]:
            include = f'#include "{child}"'
            self.assertEqual(fixture.count(include), 1)
            with self.subTest(omitted_header=child), self.assertRaises(AssertionError):
                self.assertEqual(re.findall(graph.CPP_INCLUDE, fixture.replace(include, "", 1), re.M), headers)
        for before, after in (
            (f"{terminal}\n\t{history}", f"{history}\n\t{terminal}"),
            *((f"{prior}\n\t{later}", f"{later}\n\t{prior}") for prior, later in (
                (switch_terminal, receiver), (receiver, refusal), (refusal, cycle),
            )),
            (switch_terminal, switch_terminal.replace("= invoke", "= lifetime && invoke")),
            (receiver, f"{rethrow} {receiver}"),
            (cycle, f"first = {{}}; {cycle}"),
            (history, history.replace("= invoke", "= lifetime && invoke")),
            (calls[-1], calls[-1].replace("= invoke", "= lifetime && invoke")),
            ("if (!first)", "if (true)"),
            ("std::rethrow_exception(first);", "return false;"),
        ):
            self.assertEqual(fixture.count(before), 1)
            with self.subTest(replacement=after), self.assertRaisesRegex(AssertionError, "control flow"):
                self.assert_body(fixture.replace(before, after, 1), wrapper, expected)

    def test_session_timer_terminal_and_history_entries_propagate_fixture_results(self):
        terminal = graph.cpp(graph.FIXTURES / "session_timer_terminal_cases.h")
        self.assert_body(terminal, "run_session_timer_terminal_cases",
                         "return egp::native_world_test::session_timer_terminal_cases::run();")
        history = graph.cpp(graph.FIXTURES / "session_timer_history_limit_cases.h")
        self.assert_body(history, "run_session_timer_history_limit_cases", """
            namespace cases = egp::native_world_test::session_timer_history_limit_cases;
            const bool zero = cases::exercise(0);
            const bool one = cases::exercise(1);
            const bool two = cases::exercise(2);
            const bool three = cases::exercise(3);
            const bool ordinary = cases::exercise(std::nullopt);
            return zero && one && two && three && ordinary;
        """)

    def test_session_cooked_generic_and_prefab_wrappers_propagate_failure(self):
        generic = graph.cpp(graph.FIXTURES / "cooked_generic_cases.h")
        expected = """
            const bool plain = egp::native_world_test::cooked_generic_cases::exercise(false);
            const bool physics = egp::native_world_test::cooked_generic_cases::exercise(true);
            return plain && physics;
        """
        self.assert_body(generic, "run_cooked_generic_cases", expected)
        for before, after in (
            ("physics = egp::", "physics = plain && egp::"),
            ("return plain && physics;", "return plain;"),
            ("return plain && physics;", "return physics;"),
        ):
            self.assertEqual(generic.count(before), 1)
            with self.subTest(altered=before, replacement=after):
                with self.assertRaisesRegex(AssertionError, "run_cooked_generic_cases control flow"):
                    self.assert_body(generic.replace(before, after, 1), "run_cooked_generic_cases", expected)

        prefab = graph.cpp(graph.FIXTURES / "prefab_play_cook_cases.h")
        delegate = "return egp::native_world_test::prefab_play_cook_cases::run();"
        self.assert_body(prefab, "run_prefab_play_cook_cases", delegate)
        self.assertEqual(prefab.count(delegate), 1)
        with self.assertRaises(AssertionError):
            self.assert_body(
                prefab.replace(delegate, "return true;", 1), "run_prefab_play_cook_cases", delegate,
            )

    def test_session_signal_start_wrapper_propagates_its_fixture_failure(self):
        fixture = graph.cpp(graph.FIXTURES / "signal_start_cases.h")
        wrapper = "run_signal_start_cases"
        expected = r"""
            if (!egp::native_world_test::signal_start_cases::run()) {
                std::cerr << "native_world signal start: authored product or live startup state differs\n";
                return false;
            }
            return true;
        """
        self.assert_body(fixture, wrapper, expected)
        predicate = "!egp::native_world_test::signal_start_cases::run()"
        self.assertEqual(fixture.count(predicate), 1)
        with self.assertRaisesRegex(AssertionError, "run_signal_start_cases control flow"):
            self.assert_body(fixture.replace(predicate, "false", 1), wrapper, expected)

    def test_session_players_require_recovery_and_failure_wrappers(self):
        wrappers = (
            ("behavior_player", "behavior_recovery", """
                const bool actors = egp::native_world_test::behavior_player_cases::independent_empty_sequences();
                const bool recovery = ::run_behavior_recovery_cases();
                return actors && recovery;
            """, (
                ("recovery = ::run_behavior_recovery_cases();", "recovery = actors && ::run_behavior_recovery_cases();"),
                ("recovery = ::run_behavior_recovery_cases();", "recovery = true;"),
                ("return actors && recovery;", "return actors;"),
            ), """
                namespace cases = egp::native_world_test::behavior_recovery_cases;
                const bool missed = cases::missed_completion();
                const bool recovery = cases::refusal_and_fresh_session();
                return missed && recovery;
            """, (
                ("recovery = cases::refusal_and_fresh_session();", "recovery = missed && cases::refusal_and_fresh_session();"),
                ("return missed && recovery;", "return recovery;"),
            )),
            ("standalone_player", "standalone_player_failure", """
                namespace cases = egp::native_world_test::standalone_player_cases;
                egp::Snapshot serial, parallel;
                const bool one = cases::trace(1, serial);
                const bool two = cases::trace(2, parallel);
                const bool modes = cases::startup_modes();
                const bool failures = ::run_standalone_player_failure_cases();
                return one && two && modes && failures && serial == parallel;
            """, (
                ("failures = ::run_standalone_player_failure_cases();", "failures = modes && ::run_standalone_player_failure_cases();"),
                ("failures = ::run_standalone_player_failure_cases();", "failures = true;"),
                ("modes && failures && serial == parallel", "modes && serial == parallel"),
            ), """
                namespace cases = egp::native_world_test::standalone_player_failure_cases;
                const bool partial = cases::unsupported_second_player();
                const bool graph = cases::graph_failure_after_tick();
                return partial && graph;
            """, (
                ("graph = cases::graph_failure_after_tick();", "graph = partial && cases::graph_failure_after_tick();"),
                ("return partial && graph;", "return partial;"),
            )),
        )
        for suite, nested, expected, mutations, nested_expected, nested_mutations in wrappers:
            with self.subTest(suite=suite):
                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                include = f"{nested}_cases.h"
                self.assertEqual(re.findall(graph.CPP_INCLUDE, fixture, re.M).count(include), 1)
                for name, code, expected_body, alterations in (
                    (suite, fixture, expected, mutations),
                    (nested, graph.cpp(graph.FIXTURES / include), nested_expected, nested_mutations),
                ):
                    wrapper = f"run_{name}_cases"
                    self.assertEqual(len(re.findall(rf"(?m)^inline bool {wrapper}\(\)\s*\{{", code)), 1)
                    self.assert_body(code, wrapper, expected_body)
                    for old, new in alterations:
                        with self.subTest(wrapper=wrapper, altered=old):
                            self.assertEqual(code.count(old), 1)
                            with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                                self.assert_body(code.replace(old, new, 1), wrapper, expected_body)

    def test_session_sequence_wrappers_propagate_terminal_results(self):
        cases = (
            ("signal_progress", """
                using egp::native_world_test::signal_progress_cases::trace;
                return trace(1, false) && trace(1, true) && trace(2, false) && trace(2, true);
            """, "&& trace(2, true)", "trace",
             "return !session.running() && !session.world() && !session.cooked_scene() && "
             "!session.outcome() && !session.advance(10) && phases.size() == 4;",
             "&& phases.size() == 4"),
            ("behavior_sequence", """
                const bool traversal = egp::native_world_test::behavior_sequence_cases::ordered();
                const bool retirement = egp::native_world_test::behavior_sequence_cases::cancellation();
                return traversal && retirement;
            """, "&& retirement;", "ordered",
             "slow->tick() == Status::Succeeded && clock.complete_tick(5) && !clock.outstanding() && "
             "!slow->cancel() && matches(*slow, Status::Succeeded, 5, y) && matches(*fast, Status::Succeeded, 3, x);",
             "&& matches(*fast, Status::Succeeded, 3, x)"),
            ("sequence_resume", """
                return egp::native_world_test::sequence_resume_cases::fork_and_resume();
            """, "return egp::native_world_test::sequence_resume_cases::fork_and_resume();", "fork_and_resume",
             'resumed->trace().back() == SequenceTrace{ 3, Event::Succeeded, "start", 0 } && '
             '!BehaviorSequenceState::capture(*resumed) && original.snapshot() == restored.snapshot() && '
             'restored.alive(target) && !clock.outstanding() && !resumed_clock->outstanding();',
             "!BehaviorSequenceState::capture(*resumed) &&"),
            ("standalone_sequence", """
                namespace cases = egp::native_world_test::standalone_sequence_cases;
                egp::Snapshot serial, parallel;
                const bool one = cases::traversal(1, serial);
                const bool two = cases::traversal(2, parallel);
                const bool lost = cases::replacement(true);
                const bool survivor = cases::replacement(false);
                const bool cancelled = cases::interruption(cases::Route::Normal);
                bool failed = cases::interruption(cases::Route::Fail);
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                failed = cases::interruption(cases::Route::Throw) && failed;
                #endif
                const bool modes = cases::policies();
                return one && two && serial == parallel && lost && survivor && cancelled && failed && modes;
            """, "&& failed && modes;", "traversal",
             "terminal && terminal->actor == b && terminal->trace == slow;",
             "&& terminal->trace == slow"),
        )
        for name, expected, ignored, terminal, evidence, missing in cases:
            with self.subTest(suite=name):
                source = graph.cpp(graph.FIXTURES / f"{name}_cases.h")
                wrapper = f"run_{name}_cases"
                self.assert_body(source, wrapper, expected)
                self.assertEqual(source.count(ignored), 1)
                replacement = {
                    "behavior_sequence": ";",
                    "sequence_resume": ignored.replace("return egp::", "return !egp::", 1),
                    "standalone_sequence": "&& modes;",
                }.get(name, "")
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_body(source.replace(ignored, replacement, 1), wrapper, expected)

                def require_terminal(code):
                    actual = graph.NativeWorldGraphTests().function(code, terminal)
                    self.assertIn(" ".join(tokens(evidence)), " ".join(tokens(actual)))

                require_terminal(source)
                self.assertEqual(source.count(missing), 1)
                with self.assertRaises(AssertionError):
                    require_terminal(source.replace(missing, "", 1))

    def test_runtime_participant_suites_keep_their_positions_and_are_required(self):
        for driver, previous, participant, count in (
            ("runtime_tags", "runtime_tag_retirement", "restored_participant", 22),
            ("runtime", "presentation", "live_participant", 8),
        ):
            with self.subTest(driver=driver):
                code = graph.source(graph.FIXTURES / f"{driver}.cpp")
                self.assert_aggregate(driver, code)
                suites = SUITES[driver]
                self.assertEqual(len(suites), count)
                self.assertEqual(suites[3:5], (previous, participant))
                self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), [f"{suite}_cases.h" for suite in suites])

                fixture = graph.cpp(graph.FIXTURES / f"{participant}_cases.h")
                wrapper = f"run_{participant}_cases"
                self.assertEqual(re.findall(rf"(?m)^inline bool ({wrapper})\(\)\s*\{{", fixture), [wrapper])
                if participant == "restored_participant":
                    expected = """
                        const bool original_passed = egp::native_world_test::restored_participant_cases::run_original_cases();
                        const bool debt_passed = ::run_participant_debt_cases();
                        return original_passed && debt_passed;
                    """
                    self.assert_body(fixture, wrapper, expected)
                    self.assertEqual(re.findall(graph.CPP_INCLUDE, fixture, re.M).count("participant_debt_cases.h"), 1)
                    for old, replacement in (
                        ("debt_passed = ::run_participant_debt_cases();", "debt_passed = true;"),
                        ("return original_passed && debt_passed;", "return original_passed;"),
                    ):
                        self.assertEqual(fixture.count(old), 1)
                        with self.assertRaisesRegex(AssertionError, "control flow"):
                            self.assert_body(fixture.replace(old, replacement, 1), wrapper, expected)
                    extra = 'const bool debt_passed = run_suite("participant_debt", ::run_participant_debt_cases);'
                    with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate(driver, code.replace("int main() {", f"int main() {{\n\t{extra}", 1))
                else:
                    graph.NativeWorldGraphTests().function(fixture, wrapper)

                include = f'#include "{participant}_cases.h"'
                previous_call, call = (
                    f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
                    for suite in (previous, participant)
                )
                swapped = code.replace(previous_call, "PREVIOUS_SUITE", 1).replace(call, previous_call, 1)
                swapped = swapped.replace("PREVIOUS_SUITE", call, 1)
                ignored_result = re.sub(rf"\s+&&\s+{participant}_passed\b", "", code, count=1)
                for control, changed in (
                    ("missing header", code.replace(include, "", 1)),
                    ("omitted call", code.replace(call, "", 1)),
                    ("commented call", code.replace(call, f"// {call}", 1)),
                    ("duplicate call", code.replace(call, f"{call}\n{call}", 1)),
                    ("skipped after earlier failure", code.replace(
                        call, call.replace("= run_suite", f"= {previous}_passed && run_suite"), 1
                    )),
                    ("swapped participant cases", swapped),
                    ("ignored failure", ignored_result),
                ):
                    with self.subTest(control=control):
                        self.assertNotEqual(changed, code)
                        with self.assertRaises(AssertionError):
                            self.assert_aggregate(driver, changed)

    def test_terrain_results_are_independent_ordered_and_mandatory(self):
        for driver, previous, tail, count in (
            ("runtime", "live_participant", ("terrain_identity", "terrain_checkpoint", "terrain_runtime"), 8),
            ("transition", "cell_tag_dormant", (
                "terrain_transition", "terrain_resume", "cell_move_value",
                "save_reconstruct", "save_reconstruct_negative", "save_duration",
            ), 27),
            ("runtime_tags", "restored_hearing_combined", (
                "terrain_sequence", "terrain_sibling", "terrain_bound_sibling", "terrain_restored",
                "terrain_shared_sequence",
            ), 22),
        ):
            code = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assert_aggregate(driver, code)
            self.assertEqual(len(SUITES[driver]), count)
            self.assertEqual(SUITES[driver][-len(tail) - 1:], (previous, *tail))
            for prior, suite in zip((previous, *tail[:-1]), tail, strict=True):
                runner = suite_runner(driver, suite)
                prior_runner = suite_runner(driver, prior)
                if driver in TABLE_DRIVERS:
                    before = f'{{ "{prior}", {prior_runner} }},'
                    call = f'{{ "{suite}", {runner} }},'
                    result = "all_passed = all_passed && passed;"
                    masked = f"all_passed = all_passed && (suite.run == {runner} || passed);"
                    dispatch = "passed = suite.run();"
                    skipped = f"passed = (suite.run != {runner} || all_passed) && suite.run();"
                else:
                    before = f'const bool {prior}_passed = run_suite("{prior}", {prior_runner});'
                    call = f'const bool {suite}_passed = run_suite("{suite}", {runner});'
                    result = f"&& {suite}_passed"
                    masked = ""
                    dispatch = call
                    skipped = call.replace("= run_suite", f"= {prior}_passed && run_suite", 1)

                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                declaration = rf"(?m)^inline bool run_{suite}_cases\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                include = f'#include "{suite}_cases.h"'
                adjacent = f"{before}\n\t{call}"
                for needle, replacement, error in (
                    (include, "", "mandatory suite headers"),
                    (call, "", "mandatory suite entries"),
                    (call, call + "\n\t" + call, "mandatory suite entries"),
                    (call, call.replace(runner, prior_runner), "mandatory suite entries"),
                    (call, call.replace(f'"{suite}"', '"wrong_terrain_result"'), "mandatory suite entries"),
                    (adjacent, f"{call}\n\t{before}", "mandatory suite entries"),
                    (dispatch, skipped, "main control flow"),
                    (result, masked, "main control flow"),
                ):
                    with self.subTest(driver=driver, suite=suite, replacement=replacement):
                        self.assertEqual(code.count(needle), 1)
                        with self.assertRaisesRegex(AssertionError, error):
                            self.assert_aggregate(driver, code.replace(needle, replacement, 1))

    def test_runtime_tags_reports_exceptions_and_attempts_later_checked_results(self):
        code = graph.source(graph.FIXTURES / "runtime_tags.cpp")
        self.assert_aggregate("runtime_tags", code)
        diagnostic = r'": FAIL (unexpected exception)\n"'
        handler = f'std::cout << "native_world_runtime_tags: " << name << {diagnostic};'
        for before, after in (
            (diagnostic, r'": PASS\n"'),
            (handler, handler + ' throw;'),
            (handler + "\n\t\treturn false;", handler + "\n\t\treturn true;"),
            ("(passed ? \"PASS\" : \"FAIL\")", '"PASS"'),
            ('= run_suite("terrain_bound_sibling", ::run_terrain_bound_sibling_cases);',
             '= terrain_sibling_passed && run_suite("terrain_bound_sibling", ::run_terrain_bound_sibling_cases);'),
        ):
            with self.subTest(replacement=after):
                self.assertEqual(code.count(before), 1)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate("runtime_tags", code.replace(before, after, 1))

    def test_shared_terrain_result_requires_checked_startup_and_recovery(self):
        fixture = graph.cpp(graph.FIXTURES / "terrain_shared_sequence_cases.h")
        wrapper = "run_terrain_shared_sequence_cases"
        expected = """
            namespace cases = egp::native_world_test::terrain_shared_sequence_cases;
            const bool recovery = cases::exercise();
            const bool startup = cases::checked_startup();
            return recovery && startup;
        """
        self.assert_body(fixture, wrapper, expected)
        startup = graph.NativeWorldGraphTests().function(fixture, "checked_startup")
        self.assertIn("failed.start_cooked_with_sequences_bound(*binding, *product, rejected.config(), { { 70, 2 }, { 20, 0 } })",
                      startup)
        self.assertIn("return closed() && !failed.advance(10) && closed();", startup)
        for before, after in (
            ("const bool recovery = cases::exercise();", "const bool recovery = true;"),
            ("const bool startup = cases::checked_startup();", "const bool startup = true;"),
            ("const bool startup = cases::checked_startup();", "const bool startup = recovery && cases::checked_startup();"),
            ("return recovery && startup;", "return recovery;"),
            ("return recovery && startup;", "return startup;"),
        ):
            with self.subTest(replacement=after):
                self.assertEqual(fixture.count(before), 1)
                with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                    self.assert_body(fixture.replace(before, after, 1), wrapper, expected)

    def test_runtime_tags_restored_tail_calls_are_independent_and_required(self):
        driver = "runtime_tags"
        code = graph.source(graph.FIXTURES / "runtime_tags.cpp")
        self.assert_aggregate(driver, code)
        suites = SUITES[driver]
        for previous, suite in zip(suites[4:-1], suites[5:], strict=True):
            with self.subTest(suite=suite):
                prior, call = (
                    f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);'
                    for name in (previous, suite)
                )
                include = f'#include "{suite}_cases.h"'
                for anchor in (prior, call, include):
                    self.assertEqual(code.count(anchor), 1)
                swapped = code.replace(prior, "PREVIOUS_SUITE", 1).replace(call, prior, 1)
                swapped = swapped.replace("PREVIOUS_SUITE", call, 1)
                ignored, count = re.subn(rf"&&\s+{suite}_passed\b", "", code)
                self.assertEqual(count, 1)
                for changed, message in (
                    (code.replace(include, "", 1), "mandatory suite headers"),
                    (code.replace(call, "", 1), "mandatory suite entries"),
                    (code.replace(call, f"{call}\n{call}", 1), "mandatory suite entries"),
                    (swapped, "mandatory suite entries"),
                    (code.replace(call, call.replace("= run_suite", f"= {previous}_passed && run_suite"), 1),
                     "main control flow"),
                    (ignored, "main control flow"),
                ):
                    self.assertNotEqual(changed, code)
                    with self.assertRaisesRegex(AssertionError, message):
                        self.assert_aggregate(driver, changed)

    def test_runtime_tags_hearing_dispatch_binds_real_wrappers(self):
        code = graph.source(graph.FIXTURES / "runtime_tags.cpp")
        self.assert_aggregate("runtime_tags", code)
        for suite in RUNTIME_TAGS_HEARING_SUITES:
            with self.subTest(suite=suite):
                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                declaration = rf"(?m)^inline bool run_{suite}_cases\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                call = f'run_suite("{suite}", ::run_{suite}_cases)'
                self.assertEqual(code.count(call), 1)
                redirected = call.replace(f"::run_{suite}_cases", "::run_sequence_sharing_cases")
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("runtime_tags", code.replace(call, redirected, 1))

    def test_runtime_tags_capture_tail_wrappers_preserve_required_results(self):
        for suite, expected, mutations in (
            ("sequence_capture", """
                namespace cases = egp::native_world_test::sequence_capture_cases;
                const bool normal = cases::fork(cases::Route::Normal);
                const bool loss = cases::fork(cases::Route::Replace);
                return normal && loss;
            """, (
                ("loss = cases::fork(cases::Route::Replace);", "loss = normal && cases::fork(cases::Route::Replace);"),
                ("return normal && loss;", "return normal;"),
                ("return normal && loss;", "return loss;"),
            )),
            ("sequence_capture_refusal", """
                namespace cases = egp::native_world_test::sequence_capture_refusal_cases;
                const bool timing = cases::time_and_shutdown();
                const bool debt = cases::capped_batch(0);
                const bool combined = cases::capped_batch(5);
                const bool receiver = cases::incomplete_or_wrong_target();
                return timing && debt && combined && receiver;
            """, (
                ("receiver = cases::incomplete_or_wrong_target();", "receiver = combined && cases::incomplete_or_wrong_target();"),
                ("return timing && debt && combined && receiver;", "return debt && combined && receiver;"),
                ("return timing && debt && combined && receiver;", "return timing && combined && receiver;"),
                ("return timing && debt && combined && receiver;", "return timing && debt && receiver;"),
                ("return timing && debt && combined && receiver;", "return timing && debt && combined;"),
            )),
            ("behavior_target", """
                namespace cases = egp::native_world_test::behavior_target_cases;
                return cases::exercise(cases::Route::Original) && cases::exercise(cases::Route::Swapped) &&
                    cases::exercise(cases::Route::Disengaged);
            """, (
                ("cases::exercise(cases::Route::Original) &&", ""),
                ("&& cases::exercise(cases::Route::Swapped)", ""),
                ("&&\n\t\t\tcases::exercise(cases::Route::Disengaged)", ""),
            )),
        ):
            with self.subTest(suite=suite):
                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                wrapper = f"run_{suite}_cases"
                self.assert_body(fixture, wrapper, expected)
                for old, new in mutations:
                    with self.subTest(altered=old, replacement=new):
                        self.assertEqual(fixture.count(old), 1)
                        with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                            self.assert_body(fixture.replace(old, new, 1), wrapper, expected)

    def test_runtime_tags_sharing_requires_both_paths_and_receiver_refusals(self):
        fixture = graph.cpp(graph.FIXTURES / "sequence_sharing_cases.h")
        wrapper = "run_sequence_sharing_cases"
        expected = """
            namespace cases = egp::native_world_test::sequence_sharing_cases;
            return cases::fork_lifetime() && cases::direct_images();
        """
        self.assert_body(fixture, wrapper, expected)
        self.assertEqual(
            re.findall(graph.CPP_INCLUDE, fixture, re.M),
            ["core/egp_world/sequence_capture.h", "standalone_sequence_cases.h"],
        )
        for old, new in (
            ("cases::fork_lifetime() && ", ""),
            (" && cases::direct_images()", ""),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(altered=old), self.assertRaisesRegex(AssertionError, "control flow"):
                self.assert_body(fixture.replace(old, new, 1), wrapper, expected)

        functions = graph.NativeWorldGraphTests()
        guard = "if (!reservation_receivers(registry, *product, *base, *sibling, *second)) { return false; }"
        comparisons = """
            return join(registry, product, base, old_slow, old_fast, true) &&
                join(registry, product, *changed, old_slow, old_fast, false) &&
                join(registry, product, *changed, *current_slow, *current_fast, true) &&
                join(registry, product, *changed, *current_slow, old_fast, false);
        """
        closure = "return !view && !runtime->running() && !runtime->world() && !runtime->capture();"
        fresh_receiver = "auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {});"

        def require_receivers(source):
            direct = functions.function(source, "direct_images")
            self.assertIn(" ".join(tokens(guard)), " ".join(tokens(direct)))
            reservations = functions.function(source, "reservation_receivers")
            self.assertEqual(tokens(reservations)[-len(tokens(comparisons)):], tokens(comparisons))
            join = functions.function(source, "join")
            self.assertTrue(tokens(join)[:len(tokens(fresh_receiver))] == tokens(fresh_receiver))
            self.assertIn(" ".join(tokens(closure)), " ".join(tokens(join)))

        require_receivers(fixture)
        for old, new in (
            ("!reservation_receivers(registry, *product, *base, *sibling, *second)", "false"),
            ("join(registry, product, *changed, old_slow, old_fast, false)", "true"),
            ("join(registry, product, *changed, *current_slow, *current_fast, true)", "true"),
            ("join(registry, product, *changed, *current_slow, old_fast, false)",
             "join(registry, product, *changed, old_slow, old_fast, false)"),
            (fresh_receiver, "static " + fresh_receiver),
            (closure, "return !view;"),
        ):
            self.assertEqual(fixture.count(old), 1)
            with self.subTest(altered=old), self.assertRaises(AssertionError):
                require_receivers(fixture.replace(old, new, 1))

    def test_next_aggregate_drivers_bind_real_wrappers(self):
        for driver in ("runtime_tags", "authoring_edits"):
            for suite in SUITES[driver]:
                with self.subTest(driver=driver, suite=suite):
                    header = without_comments(graph.source(graph.FIXTURES / f"{suite}_cases.h"))
                    wrappers = re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", header)
                    expected = [f"run_{suite}_cases"]
                    if suite == "restored_participant":
                        expected.insert(0, "run_original_cases")
                    self.assertEqual(wrappers, expected)

    def test_next_aggregate_drivers_reject_swapped_and_wrong_invocations(self):
        for driver in ("runtime_tags", "authoring_edits"):
            first, second = SUITES[driver][:2]
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            first_entry, second_entry = (
                f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
                for suite in (first, second)
            )
            self.assertIn(first_entry, original)
            self.assertIn(second_entry, original)
            swapped = original.replace(first_entry, "FIRST_SUITE", 1)
            swapped = swapped.replace(second_entry, first_entry, 1).replace("FIRST_SUITE", second_entry, 1)
            wrong_call = original.replace(f"::run_{first}_cases", f"::run_{second}_cases", 1)
            for control, changed in (("swapped", swapped), ("wrong invocation", wrong_call)):
                with self.subTest(driver=driver, control=control):
                    self.assertNotEqual(changed, original)
                    with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate(driver, changed)

    def assert_scheduler_parity(self, driver, fixture, oracle):
        driver, fixture, oracle = map(without_comments, (driver, fixture, oracle))
        self.assertNotRegex(driver, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        self.assertEqual(re.findall(graph.CPP_INCLUDE, driver, re.M), ["scheduler_parity_cases.h"])
        self.assertEqual(len(re.findall(r"\brun_scheduler_parity_cases\s*\(", driver)), 1)
        status_prefix = "native_world_parity: scheduler_parity: "
        hash_prefix = "scheduler parity: attached hashes "
        self.assertEqual(driver.count(f'"{status_prefix}"'), 1)
        self.assertNotIn(status_prefix, fixture)
        self.assertIn("oracle_cases.h", re.findall(graph.CPP_INCLUDE, fixture, re.M))
        for prefix in (hash_prefix, "scheduler parity: reference hashes"):
            self.assertNotIn(prefix, driver)
            self.assertEqual(fixture.count(prefix), 1)
        self.assert_body(driver, "main", rf"""
            try {{
                const bool passed = ::run_scheduler_parity_cases();
                std::cout << "{status_prefix}" << (passed ? "PASS" : "FAIL") << '\n';
                return passed ? EXIT_SUCCESS : EXIT_FAILURE;
            }} catch (...) {{
                std::cout << "{status_prefix}FAIL (unexpected exception)\n";
                return EXIT_FAILURE;
            }}
        """)
        self.assert_body(fixture, "run_scheduler_parity_cases", rf"""
            using egp::scheduler_parity_cases::exercise;
            std::uint64_t serial{{}}, left{{}}, right{{}};
            if (!exercise(1, 0, serial) || !exercise(2, 0, left) || !exercise(2, 1, right)) {{
                std::cerr << "native_world: attached probe return order, outputs, hash or lifetime mismatch\n";
                return false;
            }}
            egp::oracle_test_detail::CheckpointHashes reference{{}};
            if (!egp::oracle_test_detail::run_trace(1, false, reference)) {{
                return false;
            }}
            if (serial != reference[1] || left != reference[1] || right != reference[1]) {{
                std::cerr << "native_world: attached probe hash differs from oracle checkpoint\n";
                return false;
            }}
            std::cout << "{hash_prefix}" << serial << ' ' << left << ' ' << right << '\n';
            std::cout << "scheduler parity: reference hashes";
            for (const auto hash : reference) {{
                std::cout << ' ' << hash;
            }}
            std::cout << '\n';
            return true;
        """)
        exercise = graph.NativeWorldGraphTests().function(fixture, "exercise")
        self.assertEqual(len(re.findall(r"\bhash\s*=\s*world->state_hash\(\)\s*;", exercise)), 1)
        self.assertRegex(exercise, r"\bworld->state_hash\(\)\s*==\s*hash\b")
        self.assertRegex(oracle, r"\busing CheckpointHashes\s*=\s*std::array<std::uint64_t,\s*7>\s*;")
        trace = graph.NativeWorldGraphTests().function(oracle, "run_trace")
        self.assertEqual(
            re.findall(r"\bhashes\[(\d+)\]\s*=\s*world\.state_hash\(\)\s*;", trace),
            [str(index) for index in range(7)],
            "ordered reference checkpoint measurements",
        )

    def test_scheduler_parity_requires_hash_evidence_and_driver_status(self):
        driver = graph.source(graph.FIXTURES / "parity.cpp")
        fixture = graph.source(graph.FIXTURES / "scheduler_parity_cases.h")
        oracle = graph.source(graph.FIXTURES / "oracle_cases.h")
        self.assert_scheduler_parity(driver, fixture, oracle)

        status = next(line for line in driver.splitlines() if '(passed ? "PASS" : "FAIL")' in line)
        attached = next(line for line in fixture.splitlines() if "scheduler parity: attached hashes " in line)
        reference = next(line for line in fixture.splitlines() if "scheduler parity: reference hashes" in line)
        output_start = fixture.index(attached)
        reference_start = fixture.index(reference, output_start)
        output_end = fixture.index("\n\treturn true;", reference_start)
        output = fixture[output_start:output_end]
        reversed_output = fixture[reference_start:output_end] + "\n" + fixture[output_start:reference_start]
        for source, before, after in (
            ("driver", status, ""),
            ("driver", status, status + "\n" + status),
            ("driver", "::run_scheduler_parity_cases()", "::run_ordering_cases()"),
            ("driver", "return EXIT_FAILURE;", "return EXIT_SUCCESS;"),
            ("fixture", attached, ""),
            ("fixture", reference, ""),
            ("fixture", output, reversed_output),
            ("fixture", "run_trace(1, false, reference)", "run_trace(2, true, reference)"),
            ("fixture", "for (const auto hash : reference)", "for (const auto hash : { reference[0] })"),
            ("fixture", '#include "oracle_cases.h"', ""),
            ("oracle", "hashes[6] = world.state_hash();", ""),
            ("oracle", "hashes[6] = world.state_hash();", "hashes[5] = world.state_hash();"),
            ("fixture", "<< serial << ' ' << left", "<< left << ' ' << serial"),
            ("fixture", "exercise(2, 1, right)", "exercise(2, 0, right)"),
            ("fixture", " || right != reference[1]", ""),
            ("fixture", "hash = world->state_hash();", "hash = 1;"),
        ):
            with self.subTest(source=source, altered=before):
                actual = {"driver": driver, "fixture": fixture, "oracle": oracle}[source]
                self.assertIn(before, actual)
                changed = actual.replace(before, after, 1)
                with self.assertRaises(AssertionError):
                    self.assert_scheduler_parity(
                        changed if source == "driver" else driver,
                        changed if source == "fixture" else fixture,
                        changed if source == "oracle" else oracle,
                    )

    def test_tags_and_prefab_match_their_graph_entries_and_wrappers(self):
        graph_check = graph.NativeWorldGraphTests()
        for driver in ("tags", "prefab"):
            with self.subTest(driver=driver):
                graph_path = graph.graph(driver)
                target = f"egp-world-{driver}"
                target_body = graph_check.targets(driver, [target])[target]
                expected_headers = [f"{suite}_cases.h" for suite in SUITES[driver]]
                fixture_paths = re.findall(r'path\.join\(fixtures,\s*"([^"]+)"\)', target_body)
                self.assertEqual(fixture_paths, [f"{driver}.cpp", *expected_headers], graph_path.as_posix())
                for suite, header in zip(SUITES[driver], expected_headers, strict=True):
                    path = graph.FIXTURES / header
                    code = graph.cpp(path)
                    wrappers = re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", code)
                    self.assertEqual(wrappers, [f"run_{suite}_cases"], path.as_posix())
                    graph_check.function(code, f"run_{suite}_cases")

    def test_component_feature_and_switch_headers_match_the_driver(self):
        feature_drivers = {
            "component_features": ("sparse_tag", "timeline", "component_buffer", "field_migration"),
            "component_switches": ("switch_publication", "switch_store", "switch_frame", "switch_stream"),
        }
        graph_check = graph.NativeWorldGraphTests()
        for driver, suites in feature_drivers.items():
            with self.subTest(driver=driver):
                self.assertEqual(SUITES[driver], suites, "required suite order")
                source = graph.source(graph.FIXTURES / f"{driver}.cpp")
                if driver == "component_features":
                    graph_check.driver(graph.FIXTURES / f"{driver}.cpp", " ".join(suites))
                self.assert_aggregate(driver, source)
                headers = suite_headers(driver)
                self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M), headers)
                for header in headers:
                    path = graph.FIXTURES / header
                    entries = re.findall(
                        rf"(?m)^inline bool run_{path.stem}\(\)\s*\{{",
                        graph.cpp(path),
                    )
                    self.assertEqual(len(entries), 1, f"unique no-argument bool entry in {path}")
                include = f'#include "{suites[-1]}_cases.h"'
                self.assertIn(include, source)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate(driver, source.replace(include, f"// {include}", 1))

    def assert_roundtrip_header(self, suite, source):
        code = without_comments(source)
        wrappers = {
            "authoring_snapshot": """
                using namespace egp::native_world_test::authoring_snapshot_cases;
                const bool retained = retained_roundtrip();
                const bool unresolved = unresolved_roundtrip();
                return retained && unresolved;
            """,
            "history_reopen": """
                using namespace egp::native_world_test::history_reopen_cases;
                return check_allocation_reopen() && check_override_reopen();
            """,
            "physics_pose": "return egp::native_world_test::physics_pose_cases::check_publication();",
            "registry_identity": "return egp::native_world_test::registry_identity_cases::exercise();",
            "authoring_image": "return egp::native_world_test::authoring_image_cases::run();",
            "authoring_image_conflict": (
                "return egp::native_world_test::authoring_image_conflict_cases::roundtrip_conflicts();"
            ),
        }
        required = {
            "authoring_snapshot": (
                "!History::reopen_authoring(*saved, 0)",
                "apply_document_migration(*fresh, 1, 7, partial, schemas).status == Status::UnsupportedGroup",
                "retained_state(*again, 1, 3, 0, 0, {})",
            ),
            "history_reopen": (
                "reopened->current().high_water() == 205",
                "!reopened->commit_bound_scene(1, *foreign)",
                "reopened->commit_bound_scene(1, *next)",
            ),
            "physics_pose": (
                "replace_physics_frame(world, 2, reversed,",
                "!replace_physics_frame(world, 3, bindings, frame) && unchanged()",
                "world.parent(grandchild) == child",
            ),
            "registry_identity": (
                "!run_read_stage(scene, *candidate, clock, scheduler, Phase::Prepare, { reader })",
                "dispatched == 0 && unchanged()",
                "run_read_stage(scene, registry, clock, scheduler, Phase::Prepare, { reader })",
                "dispatched == 1 && observed",
            ),
            "authoring_image": (
                "const auto reopened = decode_authoring(*image)",
                "const auto encoded_again = encode_authoring(*reopened)",
            ),
            "authoring_image_conflict": (
                "conflict_state(reopened->current())",
                "conflict_state(second->current()) && conflict_state(reopened->current())",
            ),
        }
        wrapper = f"run_{suite}_cases"
        self.assertEqual(
            re.findall(rf"(?m)^inline bool ({wrapper})\(\)\s*\{{", code),
            [wrapper],
            f"{suite}: one exact wrapper declaration",
        )
        self.assert_body(code, wrapper, wrappers[suite])
        normalized = " " + " ".join(tokens(code)) + " "
        for statement in required[suite]:
            self.assertIn(" " + " ".join(tokens(statement)) + " ", normalized, f"{suite}: required assertion")

    def test_roundtrip_uses_the_actual_fixture_wrappers(self):
        suites = (
            "authoring_snapshot", "history_reopen", "physics_pose", "registry_identity",
            "authoring_image", "authoring_image_conflict",
        )
        self.assertEqual(SUITES["roundtrip"], suites, "roundtrip suite order")
        graph.NativeWorldGraphTests().driver(graph.FIXTURES / "roundtrip.cpp", " ".join(suites))
        for suite in suites:
            with self.subTest(suite=suite):
                header = graph.FIXTURES / f"{suite}_cases.h"
                self.assert_roundtrip_header(suite, graph.source(header))

    def test_roundtrip_rejects_missing_fixture_assertions(self):
        for suite, statement in (
            ("authoring_snapshot", "!History::reopen_authoring(*saved, 0)"),
            ("history_reopen", "!reopened->commit_bound_scene(1, *foreign)"),
            ("physics_pose", "!replace_physics_frame(world, 3, bindings, frame) && unchanged()"),
            ("registry_identity", "dispatched == 0 && unchanged()"),
            ("authoring_image", "encode_authoring(*reopened)"),
            ("authoring_image_conflict", "conflict_state(second->current())"),
        ):
            original = graph.source(graph.FIXTURES / f"{suite}_cases.h")
            self.assertIn(statement, original)
            with self.subTest(suite=suite):
                with self.assertRaisesRegex(AssertionError, "required assertion"):
                    self.assert_roundtrip_header(suite, original.replace(statement, "true", 1))

    def test_roundtrip_image_headers_and_order_are_mandatory(self):
        driver = graph.source(graph.FIXTURES / "roundtrip.cpp")
        self.assert_aggregate("roundtrip", driver)
        image_suites = ("authoring_image", "authoring_image_conflict")
        for suite in image_suites:
            include = f'#include "{suite}_cases.h"'
            self.assertEqual(driver.count(include), 1)
            header = graph.source(graph.FIXTURES / f"{suite}_cases.h")
            signature = f"run_{suite}_cases()"
            with self.subTest(suite=suite):
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate("roundtrip", driver.replace(include, "", 1))
                for replacement in ("inline int", "static bool"):
                    with self.assertRaisesRegex(AssertionError, "one exact wrapper declaration"):
                        self.assert_roundtrip_header(
                            suite, header.replace(f"inline bool {signature}", f"{replacement} {signature}", 1)
                        )

        first, second = (f'{{ "{suite}", ::run_{suite}_cases }},' for suite in image_suites)
        self.assertLess(driver.index(first), driver.index(second))
        reordered = driver.replace(first, "FIRST_SUITE", 1).replace(second, first, 1)
        reordered = reordered.replace("FIRST_SUITE", second, 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("roundtrip", reordered)

    def test_authoring_discard_checks_actual_fixture_wrappers(self):
        suites = SUITES["authoring_discard"]
        driver = graph.cpp(graph.FIXTURES / "authoring_discard.cpp")
        self.assertEqual(re.findall(graph.CPP_INCLUDE, driver, re.M), [f"{suite}_cases.h" for suite in suites])
        for suite, entry in zip(suites[:-2], ("run", "run", "run", "cumulative_budget"), strict=True):
            with self.subTest(suite=suite):
                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                wrapper = f"run_{suite}_cases"
                self.assertEqual(re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", fixture), [wrapper])
                self.assert_body(fixture, wrapper, f"return egp::native_world_test::{suite}_cases::{entry}();")

        for suite, diagnostic in (
            ("scene_role_history", "scene role history: v2 edit, rejection or branch mismatch"),
            ("scene_role_migration", "scene role migration: mixed reparent rejection or publication mismatch"),
        ):
            with self.subTest(suite=suite):
                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                wrapper = f"run_{suite}_cases"
                self.assertEqual(re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", fixture), [wrapper])
                self.assert_body(fixture, wrapper, rf"""
                    if (!egp::native_world_test::{suite}_cases::run()) {{
                        std::cerr << "native_world {diagnostic}\n";
                        return false;
                    }}
                    return true;
                """)

        refusal = graph.cpp(graph.FIXTURES / "authoring_discard_rejection_cases.h")
        body = " ".join(tokens(graph.NativeWorldGraphTests().function(refusal, "run")))
        for proof in (
            "!history->commit(history->revision(), { Property{ local, fixture::migrated, Vec3{ 0, 8, 0 } } }) && pending()",
            'wrong.key.path.back() = Placement{ 31 }; if (!mismatch(wrong, "wrong inner placement with the same instance and outer placement"))',
        ):
            self.assertIn(" ".join(tokens(proof)), body)

    def test_authoring_discard_rejects_missing_duplicate_and_reordered_calls(self):
        driver = graph.source(graph.FIXTURES / "authoring_discard.cpp")
        self.assert_aggregate("authoring_discard", driver)
        suites = SUITES["authoring_discard"]
        for suite in suites:
            entry = f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
            self.assertEqual(driver.count(entry), 1)
            for change in ("", entry + "\n" + entry):
                with self.subTest(suite=suite, replacement=change):
                    with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate("authoring_discard", driver.replace(entry, change, 1))

            operand = f"{suite}_passed"
            if suite == suites[0]:
                altered = driver.replace(f"return {operand} && ", "return ", 1)
            else:
                altered = re.sub(rf"\s+&&\s+{operand}\b", "", driver, count=1)
            with self.subTest(suite=suite, missed="result"):
                self.assertNotEqual(altered, driver)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate("authoring_discard", altered)

        for left, right in zip(suites[:-1], suites[1:], strict=True):
            first, second = (f'run_suite("{suite}", ::run_{suite}_cases)' for suite in (left, right))
            reordered = driver.replace(first, "FIRST_DISCARD_CALL", 1).replace(second, first, 1)
            reordered = reordered.replace("FIRST_DISCARD_CALL", second, 1)
            with self.subTest(swapped=(left, right)):
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("authoring_discard", reordered)

        fifth = 'run_suite("scene_role_history", ::run_scene_role_history_cases)'
        sixth = 'run_suite("scene_role_migration", ::run_scene_role_migration_cases)'
        for before, after in (
            (fifth, f"authoring_budget_passed && {fifth}"),
            (sixth, f"scene_role_history_passed && {sixth}"),
            (": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
        ):
            self.assertIn(before, driver)
            with self.subTest(altered=before):
                with self.assertRaisesRegex(AssertionError, "main control flow"):
                    self.assert_aggregate("authoring_discard", driver.replace(before, after, 1))

        include = '#include "scene_role_migration_cases.h"'
        self.assertEqual(driver.count(include), 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
            self.assert_aggregate("authoring_discard", driver.replace(include, "", 1))

    def test_references_publication_requires_both_nested_results(self):
        self.assert_aggregate("references", graph.source(graph.FIXTURES / "references.cpp"))
        publication = graph.cpp(graph.FIXTURES / "authoring_publication_cases.h")
        self.assertEqual(re.findall(graph.CPP_INCLUDE, publication, re.M).count("authoring_epoch_cases.h"), 1)
        wrapper = "run_authoring_publication_cases"
        self.assert_body(publication, wrapper, REFERENCE_PUBLICATION_WRAPPER)
        for before, after in (
            ("::run_authoring_epoch_cases()", "true"),
            ("publication_passed && epoch_passed", "publication_passed"),
            ("publication_passed && epoch_passed", "epoch_passed"),
            ("publication_passed && epoch_passed", "publication_passed || epoch_passed"),
        ):
            with self.subTest(altered=before, replacement=after):
                self.assertIn(before, publication)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_body(publication.replace(before, after, 1), wrapper, REFERENCE_PUBLICATION_WRAPPER)

    def test_references_rejects_any_missing_call_or_result(self):
        driver = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_aggregate("references", driver)
        for suite, local in zip(SUITES["references"], REFERENCE_LOCALS, strict=True):
            entry = f'const bool {local}_passed = run_suite("{suite}", {suite_runner("references", suite)});'
            with self.subTest(suite=suite, missing="call"):
                self.assertIn(entry, driver)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("references", driver.replace(entry, "", 1))
            with self.subTest(suite=suite, missing="result"):
                if local == "reference":
                    result = driver.replace("return reference_passed && ", "return ", 1)
                else:
                    result = re.sub(rf"\s+&&\s+{local}_passed\b", "", driver, count=1)
                self.assertNotEqual(driver, result)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate("references", result)

    def test_references_tail_calls_follow_publication_independently(self):
        code = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_aggregate("references", code)
        self.assertEqual(
            re.findall(graph.CPP_INCLUDE, code, re.M), suite_headers("references")
        )
        suites = SUITES["references"]
        for previous, suite in zip(suites[5:-1], suites[6:], strict=True):
            with self.subTest(suite=suite):
                first, second = (f'run_suite("{name}", {suite_runner("references", name)})' for name in (previous, suite))
                self.assertEqual(code.count(first), 1)
                self.assertEqual(code.count(second), 1)
                swapped = code.replace(first, "PREVIOUS_SUITE", 1).replace(second, first, 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("references", swapped.replace("PREVIOUS_SUITE", second, 1))

                previous_result = "publication" if previous == "authoring_publication" else previous
                skipped = code.replace(second, f"{previous_result}_passed && {second}", 1)
                with self.assertRaisesRegex(AssertionError, "main control flow"):
                    self.assert_aggregate("references", skipped)

                include = f'#include "{suite}_cases.h"'
                self.assertEqual(code.count(include), 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate("references", code.replace(include, "", 1))

    def test_references_cell_link_authoring_requires_the_deferred_selection_result(self):
        code = graph.source(graph.FIXTURES / "references.cpp")
        call = 'run_suite("cell_link_authoring", run_link_authoring)'
        self.assertEqual(code.count(call), 1)
        for changed in (
            call.replace("run_link_authoring", "::run_cell_link_authoring_cases"),
            call.replace("run_link_authoring", "::run_player_action_cases"),
            f"{call}; {call}",
        ):
            with self.subTest(call=changed), self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                self.assert_aggregate("references", code.replace(call, changed, 1))

        fixture = graph.cpp(graph.FIXTURES / "cell_link_authoring_cases.h")
        wrapper = "run_cell_link_authoring_cases"
        expected = "return egp::native_world_test::cell_link_authoring_cases::deferred_selection();"
        self.assert_body(fixture, wrapper, expected)
        self.assertEqual(fixture.count(expected), 1)
        with self.assertRaisesRegex(AssertionError, "Regex matched.*return true"):
            self.assert_body(fixture.replace(expected, "return true;", 1), wrapper, expected)

    def test_references_role_edit_uses_its_own_fixture_result(self):
        code = graph.source(graph.FIXTURES / "references.cpp")
        call = 'run_suite("character_role_edit", ::run_character_role_edit_cases)'
        self.assertEqual(code.count(call), 1)
        for changed in (
            call.replace("::run_character_role_edit_cases", "run_link_authoring"),
            f"{call}; {call}",
        ):
            with self.subTest(call=changed), self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                self.assert_aggregate("references", code.replace(call, changed, 1))

        fixture = graph.cpp(graph.FIXTURES / "character_role_edit_cases.h")
        wrapper = "run_character_role_edit_cases"
        expected = "return egp::native_world_test::character_role_edit_cases::run();"
        self.assert_body(fixture, wrapper, expected)
        self.assertEqual(fixture.count(expected), 1)
        with self.assertRaisesRegex(AssertionError, "Regex matched.*return true"):
            self.assert_body(fixture.replace(expected, "return true;", 1), wrapper, expected)

    def test_linked_groups_attempt_all_children_and_propagate_failure(self):
        for (driver, _), (group, children) in LINKED_GROUPS.items():
            code = graph.source(graph.FIXTURES / f"{driver}.cpp")
            calls = [f"::run_{child}_cases," for child in children]
            expected = """
                bool passed = true;
                std::exception_ptr first_exception;
                bool (*const cases[])() = {
            """ + " ".join(calls) + """
                };
                for (auto run_case : cases) {
                    try {
                        if (!run_case()) {
                            passed = false;
                        }
                    } catch (...) {
                        if (!first_exception) {
                            first_exception = std::current_exception();
                        }
                    }
                }
                if (first_exception) {
                    std::rethrow_exception(first_exception);
                }
                return passed;
            """
            self.assert_body(code, group, expected)
            for child in children:
                include = f'#include "{child}_cases.h"'
                self.assertEqual(code.count(include), 1)
                with self.subTest(group=group, omitted_header=child):
                    with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                        self.assert_aggregate(driver, code.replace(include, "", 1))
            for before, after in (
                *((call, "") for call in calls),
                (calls[0], calls[0] + calls[0]),
                *((call, replacement) for child, call in zip(children[1:], calls[1:], strict=True)
                  if driver in {"mutations", "component_switches"} or child in REFERENCES_TAIL_CHILDREN
                  for replacement in (call + call, calls[0])),
                *((f"{first}\n\t\t{second}", f"{second}\n\t\t{first}")
                  for first, second in zip(calls[:-1], calls[1:], strict=True)),
                ("if (!run_case())", "if (passed && !run_case())"),
                *((("if (!run_case()) {\n\t\t\t\tpassed = false;\n\t\t\t}", "run_case();"),)
                  if driver == "references" else ()),
                ("if (!run_case()) {\n\t\t\t\tpassed = false;", "if (!run_case()) {\n\t\t\t\tpassed = true;"),
                ("if (!first_exception)", "if (true)"),
                ("first_exception = std::current_exception();",
                 "first_exception = std::current_exception(); return false;"),
                ("std::rethrow_exception(first_exception);", "return passed;"),
            ):
                with self.subTest(group=group, altered=before, replacement=after):
                    self.assertEqual(code.count(before), 1)
                    with self.assertRaisesRegex(AssertionError, f"{group} control flow"):
                        self.assert_body(code.replace(before, after, 1), group, expected)

    def test_references_trip_and_arrival_headers_follow_role_without_separate_dispatch(self):
        code = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_aggregate("references", code)
        headers = suite_headers("references")
        self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), headers)
        role = '#include "character_role_edit_cases.h"'
        first_trip = '#include "character_trip_cases.h"'
        pair = f"{role}\n{first_trip}"
        self.assertEqual(code.count(pair), 1)
        swapped = code.replace(pair, f"{first_trip}\n{role}", 1)
        with self.assertRaises(AssertionError):
            self.assertEqual(re.findall(graph.CPP_INCLUDE, swapped, re.M), headers)

        role_call = 'run_suite("character_role_edit", ::run_character_role_edit_cases);'
        self.assertEqual(code.count(role_call), 1)
        for child in REFERENCES_TAIL_CHILDREN:
            with self.subTest(child=child):
                fixture = graph.cpp(graph.FIXTURES / f"{child}_cases.h")
                declaration = rf"(?m)^inline bool run_{child}_cases\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                extra = f'run_suite("{child}", ::run_{child}_cases);'
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("references", code.replace(role_call, extra + role_call, 1))

    def test_direct_character_groups_require_outer_dispatch_and_ordered_headers(self):
        for driver, label, other_group in (
            ("mutations", "timer", "run_switch_store_group"),
            ("component_switches", "switch_store", "run_timer_group"),
        ):
            with self.subTest(driver=driver):
                code = graph.source(graph.FIXTURES / f"{driver}.cpp")
                group, children = LINKED_GROUPS[driver, label]
                self.assert_aggregate(driver, code)
                headers = suite_headers(driver)
                includes = re.findall(graph.CPP_INCLUDE, code, re.M)
                self.assertEqual(includes, headers)
                call = f'run_suite("{label}", {group})'
                self.assertEqual(code.count(call), 1)
                for runner in (f"::run_{children[0]}_cases", other_group):
                    with self.subTest(runner=runner), self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate(driver, code.replace(call, call.replace(group, runner), 1))
                ignored = f" && {label}_passed"
                self.assertEqual(code.count(ignored), 1)
                with self.assertRaisesRegex(AssertionError, "main control flow"):
                    self.assert_aggregate(driver, code.replace(ignored, "", 1))

                for child in children[1:]:
                    header = f"{child}_cases.h"
                    include = f'#include "{header}"'
                    self.assertEqual(code.count(include), 1)
                    with self.subTest(child=child), self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                        self.assert_aggregate(driver, code.replace(include, f"{include}\n{include}", 1))
                    index = headers.index(header)
                    previous = f'#include "{headers[index - 1]}"'
                    ordered_pair = f"{previous}\n{include}"
                    self.assertEqual(code.count(ordered_pair), 1)
                    swapped = code.replace(ordered_pair, f"{include}\n{previous}", 1)
                    with self.subTest(child=child), self.assertRaises(AssertionError):
                        self.assertEqual(re.findall(graph.CPP_INCLUDE, swapped, re.M), headers)
                    fixture = graph.cpp(graph.FIXTURES / header)
                    declaration = rf"(?m)^inline bool run_{child}_cases\(\)\s*\{{"
                    self.assertEqual(len(re.findall(declaration, fixture)), 1)

    def test_references_persistent_transfer_requires_nested_link_and_abandon_outcomes(self):
        transfer = graph.cpp(graph.FIXTURES / "persistent_transfer_cases.h")
        self.assert_body(
            transfer, "run_persistent_transfer_cases",
            "return egp::native_world_test::persistent_transfer_cases::selected_root_replacement();",
        )
        nested = (
            ("persistent_link", "required link boundary", "required_link_boundary"),
            ("transfer_abandon", "transfer abandonment", "abandon_pending_transfer"),
        )
        guards = [
            f'\tif (!check(::run_{name}_cases(), "{label}")) {{\n\t\treturn false;\n\t}}'
            for name, label, _ in nested
        ]
        guard_tokens = tokens("\n".join(guards))

        def require_nested_guards(source):
            body = graph.NativeWorldGraphTests().function(source, "selected_root_replacement")
            before_setup = body.split("TypeRegistry types;", 1)[0]
            for name, _, _ in nested:
                self.assertEqual(tokens(body).count(f"run_{name}_cases"), 1)
            self.assertEqual(tokens(before_setup)[-len(guard_tokens):], guard_tokens)

        require_nested_guards(transfer)
        driver = graph.source(graph.FIXTURES / "references.cpp")
        for (name, label, case), guard in zip(nested, guards, strict=True):
            with self.subTest(helper=name):
                header = f"{name}_cases.h"
                self.assertEqual(re.findall(graph.CPP_INCLUDE, transfer, re.M).count(header), 1)
                fixture = graph.cpp(graph.FIXTURES / header)
                self.assert_body(fixture, f"run_{name}_cases", f"return egp::native_world_test::{name}_cases::{case}();")
                self.assertEqual(transfer.count(guard), 1)
                for broken_guard in (
                    "",
                    f'check(::run_{name}_cases(), "{label}");',
                    guard.replace("return false;", "return true;"),
                ):
                    with self.assertRaises(AssertionError):
                        require_nested_guards(transfer.replace(guard, broken_guard, 1))

                extra = f'const bool nested_passed = run_suite("{name}", ::run_{name}_cases);'
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("references", driver.replace("int main() {", f"int main() {{\n\t{extra}", 1))

    def test_references_travel_and_owner_wrappers_propagate_failure(self):
        for name, expected in (
            ("player_travel", r"""
                if (!egp::native_world_test::player_travel_cases::player_role_follows_explicit_mapping()) {
                    std::cerr << "native_world player travel: explicit sibling transfer or arrival role mismatch\n";
                    return false;
                }
                return true;
            """),
            ("transition_owner", "return egp::native_world_test::transition_owner_cases::exclusive_completion();"),
            ("player_binding", "return egp::native_world_test::player_binding_cases::local_player_handoff();"),
            ("player_return", r"""
                if (!egp::native_world_test::player_return_cases::round_trip()) {
                    std::cerr << "native_world player return: barrier, actor or carried state mismatch\n";
                    return false;
                }
                return true;
            """),
            ("player_chain", r"""
                if (!egp::native_world_test::player_chain_cases::retained_publisher_chain()) {
                    std::cerr << "native_world player chain: retained publisher or barrier mismatch\n";
                    return false;
                }
                return true;
            """),
        ):
            with self.subTest(suite=name):
                fixture = graph.cpp(graph.FIXTURES / f"{name}_cases.h")
                wrapper = f"run_{name}_cases"
                self.assert_body(fixture, wrapper, expected)
                signature = f"inline bool {wrapper}()"
                self.assertEqual(fixture.count(signature), 1)
                prefix = fixture.split(signature, 1)[0]
                with self.assertRaises(AssertionError):
                    self.assert_body(prefix + signature + " { return true; }", wrapper, expected)

    def test_references_action_requires_all_five_results_with_local_failure_isolation(self):
        fixture = graph.cpp(graph.FIXTURES / "player_action_cases.h")
        wrapper = "run_player_action_cases"
        expected = """
            namespace cases = egp::native_world_test::player_action_cases;
            const auto run = [](bool (*check)()) {
                try {
                    return check();
                } catch (...) {
                    return false;
                }
            };
            const bool handoff = run(cases::handoff);
            const bool retired = run(cases::retired_target);
            const bool lifetime = run(::run_player_action_lifetime_cases);
            const bool schedule = run(::run_player_action_schedule_cases);
            const bool replacement = run(::run_player_action_replacement_cases);
            return handoff && retired && lifetime && schedule && replacement;
        """

        def require_action(source):
            includes = re.findall(graph.CPP_INCLUDE, source, re.M)
            nested = [f"player_action_{name}_cases.h" for name in ("lifetime", "schedule", "replacement")]
            self.assertEqual([include for include in includes if include in nested], nested)
            self.assert_body(source, wrapper, expected)

        require_action(fixture)
        replacement_include = '#include "player_action_replacement_cases.h"'
        replacement_call = "const bool replacement = run(::run_player_action_replacement_cases);"
        schedule_call = "const bool schedule = run(::run_player_action_schedule_cases);"
        outcome = "return handoff && retired && lifetime && schedule && replacement;"
        for old, new in (
            ('#include "player_action_lifetime_cases.h"', ""),
            ('#include "player_action_schedule_cases.h"', ""),
            (replacement_include, ""),
            (replacement_include, f"{replacement_include}\n{replacement_include}"),
            ("return check();", "return true;"),
            ("} catch (...) {\n\t\t\treturn false;", "} catch (...) {\n\t\t\treturn true;"),
            ("lifetime = run(::run_player_action_lifetime_cases);", "lifetime = retired && run(::run_player_action_lifetime_cases);"),
            (schedule_call, "const bool schedule = lifetime && run(::run_player_action_schedule_cases);"),
            (replacement_call, ""),
            (replacement_call, "const bool replacement = schedule && run(::run_player_action_replacement_cases);"),
            (f"{schedule_call}\n\t{replacement_call}", f"{replacement_call}\n\t{schedule_call}"),
            *((outcome, outcome.replace(f" && {name}", "", 1)) for name in ("retired", "lifetime", "schedule", "replacement")),
            (outcome, outcome.replace("handoff && ", "", 1)),
        ):
            with self.subTest(altered=old, replacement=new):
                self.assertEqual(fixture.count(old), 1)
                with self.assertRaises(AssertionError):
                    require_action(fixture.replace(old, new, 1))

        for nested, expected_body, original, ignored in (
            ("lifetime", """
                namespace cases = egp::native_world_test::player_action_lifetime_cases;
                const bool copied = cases::exercise(cases::Scenario::CopiedSuccessor);
                const bool released = cases::exercise(cases::Scenario::ReleasedPredecessor);
                const bool elapsed = cases::exercise(cases::Scenario::ElapsedDue);
                return copied && released && elapsed;
            """, "return copied && released && elapsed;", "return copied && released;"),
            ("schedule", """
                using egp::native_world_test::player_action_schedule_cases::schedule;
                const bool retry_one = schedule(1, false);
                const bool retry_two = schedule(2, false);
                const bool duplicate_one = schedule(1, true);
                const bool duplicate_two = schedule(2, true);
                return retry_one && retry_two && duplicate_one && duplicate_two;
            """, "return retry_one && retry_two && duplicate_one && duplicate_two;",
             "return retry_one && retry_two && duplicate_one;"),
        ):
            with self.subTest(nested=nested):
                name = f"player_action_{nested}_cases"
                code = graph.cpp(graph.FIXTURES / f"{name}.h")
                self.assert_body(code, f"run_{name}", expected_body)
                self.assertEqual(code.count(original), 1)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_body(code.replace(original, ignored, 1), f"run_{name}", expected_body)

    def test_references_action_replacement_requires_both_branches(self):
        fixture = graph.cpp(graph.FIXTURES / "player_action_replacement_cases.h")
        wrapper = "run_player_action_replacement_cases"
        expected = """
            const bool preserved = egp::native_world_test::player_action_replacement_cases::exercise(false);
            const bool replaced = egp::native_world_test::player_action_replacement_cases::exercise(true);
            return preserved && replaced;
        """
        self.assert_body(fixture, wrapper, expected)
        for old, new in (
            ("return preserved && replaced;", "return preserved;"),
            ("return preserved && replaced;", "return replaced;"),
            ("const bool replaced = egp::", "const bool replaced = preserved && egp::"),
            ("::exercise(true);", "::exercise(false);"),
        ):
            with self.subTest(altered=old, replacement=new):
                self.assertEqual(fixture.count(old), 1)
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_body(fixture.replace(old, new, 1), wrapper, expected)

    def test_player_binding_checks_peer_refusal_before_owner_publication(self):
        fixture = graph.cpp(graph.FIXTURES / "player_binding_cases.h")
        required = (
            "!peer->cancel(ticket) && !peer->publish(ticket) && !peer->resolve(ticket) && peer_on_donor() && hidden(ticket)",
            "travel->publish(ticket) && actor_matches(ticket, true)",
            "!peer->resolve(ticket) && !peer->resolve(donor->ticket)",
        )

        def require_owner_checks(source):
            body = graph.NativeWorldGraphTests().function(source, "local_player_handoff")
            normalized = " ".join(tokens(body))
            positions = []
            for proof in required:
                expected = " ".join(tokens(proof))
                self.assertIn(expected, normalized)
                positions.append(normalized.index(expected))
            self.assertEqual(positions, sorted(positions))

        require_owner_checks(fixture)
        for proof in ("!peer->cancel(ticket)", "!peer->publish(ticket)", required[1]):
            self.assertEqual(fixture.count(proof), 1)
            with self.subTest(muted=proof), self.assertRaises(AssertionError):
                require_owner_checks(fixture.replace(proof, "true", 1))

    def assert_dedicated_lifecycle(self, code):
        code = without_comments(code)
        self.assertNotRegex(code, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        guards = (
            ("runtime", "!::run_dedicated_runtime_cases()"),
            ("bootstrap", "!::run_dedicated_bootstrap_cases() || !::run_dedicated_tag_success_cases()"),
            ("physics", "!::run_dedicated_physics_cases()"),
            ("hearing", "!::run_hearing_cases()"),
            ("hearing_refusal", "!::run_hearing_refusal_cases()"),
        )
        self.assertEqual(
            [name for name in re.findall(graph.CPP_INCLUDE, code, re.M) if name.endswith("_cases.h")],
            [
                "dedicated_runtime_cases.h", "dedicated_bootstrap_cases.h",
                "dedicated_tag_success_cases.h", "dedicated_physics_cases.h",
                "hearing_cases.h", "hearing_refusal_cases.h",
            ],
            "dedicated lifecycle suite headers",
        )
        blocks = "".join(f"""
            bool {suite}_passed = false;
            try {{
                if ({guard}) {{
                    std::cerr << "native_world_dedicated_lifecycle: {suite}: FAIL\\n";
                }} else {{
                    std::cout << "native_world_dedicated_lifecycle: {suite}: PASS\\n";
                    {suite}_passed = true;
                }}
            }} catch (...) {{
                std::cerr << "native_world_dedicated_lifecycle: {suite}: FAIL (unexpected exception)\\n";
            }}
        """ for suite, guard in guards)
        outcome = " && ".join(f"{suite}_passed" for suite, _ in guards)
        self.assert_body(code, "main", f"{blocks} return {outcome} ? EXIT_SUCCESS : EXIT_FAILURE;")

    def test_bounded_storage_and_dedicated_lifecycle_fixtures(self):
        graph_check = graph.NativeWorldGraphTests()
        graph_check.driver(
            graph.FIXTURES / "authoring_storage.cpp",
            "storage_workload document_migration",
        )
        storage = graph_check.function(
            graph.cpp(graph.FIXTURES / "storage_workload_cases.h"), "run_storage_workload_cases"
        )
        self.assertEqual(
            re.findall(r"\brun_storage_workloads\(([^()]*)\)", storage),
            ["Mode::Check", "Mode::Check"],
            "two correctness-only storage replays",
        )
        dedicated = graph.source(graph.FIXTURES / "dedicated_lifecycle.cpp")
        self.assert_dedicated_lifecycle(dedicated)
        header = graph.cpp(graph.FIXTURES / "dedicated_runtime_cases.h")
        graph_check.function(header, "run_dedicated_runtime_cases")
        bootstrap_header = graph.FIXTURES / "dedicated_bootstrap_cases.h"
        self.assertTrue((graph.ROOT / bootstrap_header).is_file(), f"missing fixture: {bootstrap_header}")
        bootstrap = graph.cpp(bootstrap_header)
        self.assert_body(bootstrap, "run_dedicated_bootstrap_cases", """
            using namespace egp::native_world_test::dedicated_bootstrap_cases;
            return check_failed_admission() && check_session({}) && check_session(4) && check_inner_tag_failure();
        """)
        inner_failure = graph_check.function(bootstrap, "check_inner_tag_failure")
        self.assertRegex(inner_failure, r"\brun_dedicated\(")
        self.assertIn("DedicatedExit::StartupFailed", inner_failure)
        positive = graph.cpp(graph.FIXTURES / "dedicated_tag_success_cases.h")
        self.assert_body(positive, "run_dedicated_tag_success_cases", """
            return egp::native_world_test::dedicated_tag_success_cases::check_seed_pair();
        """)
        pair = graph_check.function(positive, "check_seed_pair")
        self.assertRegex(
            pair,
            r"(?s)\brejected = run_dedicated\([^;]+\);.*?rejected == DedicatedExit::StartupFailed"
            r".*?config\.tags->seeds\.pop_back\(\);.*?\baccepted = run_dedicated\([^;]+\);"
            r".*?accepted == DedicatedExit::Clean",
        )
        physics = graph.cpp(graph.FIXTURES / "dedicated_physics_cases.h")
        self.assertEqual(
            re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", physics),
            ["run_dedicated_physics_cases"],
        )
        graph_check.function(physics, "run_dedicated_physics_cases")
        stepped = graph_check.function(header, "check_stepped_session")
        self.assertEqual(
            re.findall(r"\bruntime\.advance\(([^()]*)\)", stepped),
            ["35", "0", "5", "10", "10"],
            "finite elapsed-input trace including post-stop refusals",
        )
        self.assertRegex(stepped, r"\bconfig\.max_ticks_per_batch\s*=\s*2\s*;")

    def test_dedicated_lifecycle_rejects_missing_calls_and_false_success(self):
        original = graph.source(graph.FIXTURES / "dedicated_lifecycle.cpp")
        call = "::run_dedicated_runtime_cases()"
        bootstrap = "::run_dedicated_bootstrap_cases()"
        tag_success = "::run_dedicated_tag_success_cases()"
        physics = "::run_dedicated_physics_cases()"
        final_exit = (
            "return runtime_passed && bootstrap_passed && physics_passed && hearing_passed && hearing_refusal_passed"
            "\n\t\t\t? EXIT_SUCCESS\n\t\t\t: EXIT_FAILURE;"
        )
        bootstrap_guard = f"if (!{bootstrap} || !{tag_success})"
        bootstrap_failure = r'std::cerr << "native_world_dedicated_lifecycle: bootstrap: FAIL\n";'
        runtime_pass = r'std::cout << "native_world_dedicated_lifecycle: runtime: PASS\n";'
        for before, after in (
            (call, "true"),
            (call, f"{call} && {call}"),
            (call, f"/* {call} */ true"),
            (final_exit, final_exit.replace("EXIT_FAILURE", "EXIT_SUCCESS")),
            (final_exit, "(void)0;"),
            (final_exit, final_exit.replace(" && physics_passed", "")),
            ("bool physics_passed = false;", "bool physics_passed = true;"),
            (physics, "true"),
            (physics, f"/* {physics} */ true"),
            ('runtime: FAIL (unexpected exception)', 'runtime: PASS'),
            (bootstrap, "true"),
            (bootstrap, f"{bootstrap} && {bootstrap}"),
            (bootstrap, f"/* {bootstrap} */ true"),
            (f"!{bootstrap} || ", ""),
            (f" || !{tag_success}", ""),
            (tag_success, "true"),
            (bootstrap_guard, f"if ({bootstrap} || !{tag_success})"),
            (bootstrap_guard, f"if (!{bootstrap} && !{tag_success})"),
            (runtime_pass, runtime_pass + " return EXIT_SUCCESS;"),
            (bootstrap_failure, bootstrap_failure.replace("std::cerr", "std::cout")),
            ('bootstrap: FAIL (unexpected exception)', 'bootstrap: PASS'),
        ):
            self.assertIn(before, original)
            with self.subTest(altered=before, replacement=after):
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_dedicated_lifecycle(original.replace(before, after, 1))

        suites = ("runtime", "bootstrap", "physics", "hearing", "hearing_refusal")
        positions = [original.index(f"bool {suite}_passed") for suite in suites] + [original.index(final_exit)]
        for start, middle, end in zip(positions[:-2], positions[1:-1], positions[2:], strict=True):
            reordered = original[:start] + original[middle:end] + original[start:middle] + original[end:]
            with self.assertRaisesRegex(AssertionError, "control flow"):
                self.assert_dedicated_lifecycle(reordered)

        for suite in ("hearing", "hearing_refusal"):
            with self.subTest(suite=suite):
                include = f'#include "{suite}_cases.h"'
                self.assertEqual(original.count(include), 1)
                for replacement in ("", f"{include}\n{include}"):
                    with self.assertRaisesRegex(AssertionError, "suite headers"):
                        self.assert_dedicated_lifecycle(original.replace(include, replacement, 1))

                call = f"::run_{suite}_cases()"
                marker = f"native_world_dedicated_lifecycle: {suite}: "
                success = f'std::cout << "{marker}PASS\\n";'
                failure = f'std::cerr << "{marker}FAIL\\n";'
                exception = f'std::cerr << "{marker}FAIL (unexpected exception)\\n";'
                for before, after in (
                    (call, "true"),
                    (call, f"{call} && {call}"),
                    (f"if (!{call})", f"if (physics_passed && !{call})"),
                    (f"bool {suite}_passed = false;", f"bool {suite}_passed = true;"),
                    (f" && {suite}_passed", ""),
                    (success, success.replace("std::cout", "std::cerr")),
                    (failure, failure.replace("std::cerr", "std::cout")),
                    (exception, exception.replace("std::cerr", "std::cout")),
                ):
                    with self.subTest(altered=before, replacement=after):
                        self.assertEqual(original.count(before), 1)
                        with self.assertRaisesRegex(AssertionError, "control flow"):
                            self.assert_dedicated_lifecycle(original.replace(before, after, 1))

    def test_dedicated_hearing_wrappers_propagate_fixture_failures(self):
        for suite, expected, old, ignored in (
            ("hearing", """
                namespace cases = egp::native_world_test::hearing_cases;
                return cases::exercise(cases::Route::Boundary) && cases::exercise(cases::Route::Shared) &&
                    cases::exercise(cases::Route::Miss) && cases::exercise(cases::Route::Boundary, true) &&
                    cases::exercise(cases::Route::Failed);
            """, "cases::exercise(cases::Route::Failed);", "true;"),
            ("hearing_refusal", """
                namespace cases = egp::native_world_test::hearing_refusal_cases;
                const bool registration = cases::registration();
                const bool retry = cases::retry_and_retain();
                const bool replaced = cases::replaced_world();
                const bool individual = cases::cutoff(1, 1024);
                const bool shared = cases::cutoff(1024, 1);
                const bool full = cases::cutoff(1024, 1024);
                return registration && retry && replaced && individual && shared && full;
            """, "&& shared && full;", "&& shared;"),
        ):
            with self.subTest(suite=suite):
                evidence = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                wrapper = f"run_{suite}_cases"
                self.assert_body(evidence, wrapper, expected)
                self.assertEqual(evidence.count(old), 1)
                with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                    self.assert_body(evidence.replace(old, ignored, 1), wrapper, expected)

    def test_headless_driver_returns_failure_for_any_check(self):
        checks = [
            f"!{name}()" for name in graph.HEADLESS_CHECKS
        ]
        negative = graph.HEADLESS_CHECKS.index("check_negative_cases")
        checks[negative] = "!egp::native_world_test::check_negative_cases(check)"
        first_failure = graph.HEADLESS_CHECKS.index("check_failed_producer")
        checks[first_failure:first_failure + 2] = ["!check_failed_producer(1)", "!check_failed_producer(2)"]
        condition = " || ".join(checks)
        self.assert_body(graph.cpp(graph.FIXTURES / "main.cpp"), "main", f"""
            if ({condition}) {{
                return 1;
            }}
            std::cout << "native_world: world and scheduler checks passed\\n";
            return 0;
        """)

    def test_transition_requires_restored_transfer_after_reservation(self):
        suites = TRANSITION_SUITES
        driver = graph.source(graph.FIXTURES / "transition.cpp")
        self.assert_aggregate("transition", driver)
        self.assertEqual(re.findall(graph.CPP_INCLUDE, driver, re.M), suite_headers("transition"))

        fixture = graph.cpp(graph.FIXTURES / "restored_transfer_cases.h")
        self.assertEqual(
            re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", fixture),
            ["run_restored_transfer_cases"],
        )
        self.assert_body(fixture, "run_restored_transfer_cases", """
            using egp::native_world_test::restored_transfer_cases::exercise;
            const auto serial = exercise(1);
            const auto parallel = exercise(2);
            return serial && parallel && *serial == *parallel;
        """)

        include = '#include "restored_transfer_cases.h"'
        with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
            self.assert_aggregate("transition", driver.replace(include, "", 1))

        reservation, restored = (f'{{ "{suite}", ::run_{suite}_cases }},' for suite in ("reservation", "restored_transfer"))
        swapped = driver.replace(reservation, "RESERVATION_SLOT", 1).replace(restored, reservation, 1)
        swapped = swapped.replace("RESERVATION_SLOT", restored, 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("transition", swapped)

        outcome = "all_passed = all_passed && passed;"
        ignored = driver.replace(
            outcome, "all_passed = all_passed && (suite.run == ::run_restored_transfer_cases || passed);", 1
        )
        with self.assertRaisesRegex(AssertionError, "control flow"):
            self.assert_aggregate("transition", ignored)

    def test_editor_input_and_cell_recovery_require_their_ordered_tail_suites(self):
        for driver, previous, added in (
            ("editor_input", "multi_edit", "scene_role_play"),
            ("editor_input", "scene_role_play", "editor_cook"),
            ("editor_input", "editor_cook", "export_entry"),
            ("editor_input", "export_entry", "export_launch"),
            ("editor_input", "export_launch", "authored_player"),
            ("editor_input", "authored_player", "play_restart"),
            ("transition", "restored_transfer", "cell_recovery"),
        ):
            with self.subTest(driver=driver):
                code = graph.source(graph.FIXTURES / f"{driver}.cpp")
                self.assert_aggregate(driver, code)
                headers = re.findall(graph.CPP_INCLUDE, code, re.M)
                self.assertEqual(headers, suite_headers(driver))
                stem = CASE_STEMS.get(added, added)
                header = f"{stem}_cases.h"
                fixture = graph.cpp(graph.FIXTURES / header)
                declaration = rf"(?m)^inline bool run_{stem}_cases\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate(driver, code.replace(f'#include "{header}"', "", 1))

                if driver == "transition":
                    first, second = (f'{{ "{suite}", ::run_{suite}_cases }},' for suite in (previous, added))
                else:
                    first = f'run_suite("{previous}", {suite_runner(driver, previous)})'
                    second = f'run_suite("{added}", {suite_runner(driver, added)})'
                self.assertEqual(code.count(first), 1)
                self.assertEqual(code.count(second), 1)
                swapped = code.replace(first, "PREVIOUS_SUITE", 1).replace(second, first, 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate(driver, swapped.replace("PREVIOUS_SUITE", second, 1))

                if driver == "editor_input":
                    masked, count = re.subn(rf"&&\s+{added}_passed\b", "", code)
                    self.assertEqual(count, 1)
                    with self.assertRaisesRegex(AssertionError, "main control flow"):
                        self.assert_aggregate(driver, masked)
                    skipped = code.replace(second, f"{previous}_passed && {second}", 1)
                    with self.assertRaisesRegex(AssertionError, "main control flow"):
                        self.assert_aggregate(driver, skipped)

    def test_editor_cook_group_requires_every_independent_child(self):
        code = graph.source(graph.FIXTURES / "editor_input.cpp")
        self.assert_aggregate("editor_input", code)
        statements = [f"const bool {local} = {call};" for local, call in EDITOR_COOK_CALLS]
        outcome = " && ".join(local for local, _ in EDITOR_COOK_CALLS)
        edits = [(f'#include "{header}"', "") for header in EDITOR_COOK_HEADERS]
        for statement, (local, call) in zip(statements, EDITOR_COOK_CALLS, strict=True):
            edits.extend((
                (statement, ""),
                (statement, f"{statement} {statement}"),
                (statement, statement.replace(call, f"false && {call}")),
                (outcome, " && ".join(other for other, _ in EDITOR_COOK_CALLS if other != local)),
            ))
        first, second = statements[:2]
        edits.extend((
            (f"{first}\n\t{second}", f"{second}\n\t{first}"),
            (outcome, outcome.replace("&&", "||", 1)),
            ('run_suite("editor_cook", run_editor_cook_group)',
             'run_suite("editor_cook", ::run_editor_cook_cases)'),
        ))
        for before, after in edits:
            with self.subTest(before=before, after=after):
                self.assertEqual(code.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_aggregate("editor_input", code.replace(before, after, 1))

    def test_editor_cook_wrapper_propagates_its_fixture_failure(self):
        fixture = graph.cpp(graph.FIXTURES / "editor_cook_cases.h")
        expected = r"""
            if (!egp::native_world_test::editor_cook_cases::run()) {
                std::cerr << "native_world editor cook: frame selection or independent launch mismatch\n";
                return false;
            }
            return true;
        """
        wrapper = "run_editor_cook_cases"
        self.assert_body(fixture, wrapper, expected)
        signature = f"inline bool {wrapper}()"
        prefix, body = fixture.split(signature, 1)
        for before, after in (
            ("!egp::native_world_test::editor_cook_cases::run()", "false"),
            ("return false;", "return true;"),
        ):
            self.assertEqual(body.count(before), 1)
            altered = prefix + signature + body.replace(before, after, 1)
            with self.subTest(altered=before), self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                self.assert_body(altered, wrapper, expected)

    def test_editor_export_wrapper_propagates_its_fixture_failure(self):
        fixture = graph.cpp(graph.FIXTURES / "scene_export_entry_cases.h")
        self.assert_body(fixture, "run_scene_export_entry_cases", r"""
            if (!egp::native_world_test::scene_export_entry_cases::run()) {
                std::cerr << "native_world export entry: selected product or authored row mismatch\n";
                return false;
            }
            return true;
        """)

    def test_editor_launch_player_and_restart_wrappers_propagate_failure(self):
        for name, expected in (
            ("export_launch", r"""
                if (!egp::native_world_test::export_launch_cases::run()) {
                    std::cerr << "native_world export launch: reopened Play or retained entry mismatch\n";
                    return false;
                }
                return true;
            """),
            ("authored_player", r"""
                if (!egp::native_world_test::authored_player_cases::run()) {
                    std::cerr << "native_world authored player: issued pick or independent session mismatch\n";
                    return false;
                }
                return true;
            """),
            ("play_restart", "return egp::native_world_test::play_restart_cases::stale_cancel_preserves_edited_restart();"),
        ):
            with self.subTest(suite=name):
                fixture = graph.cpp(graph.FIXTURES / f"{name}_cases.h")
                wrapper = f"run_{name}_cases"
                self.assert_body(fixture, wrapper, expected)
                functions = graph.NativeWorldGraphTests()
                actual = functions.function(fixture, wrapper)
                if name == "play_restart":
                    altered = actual.replace("return egp::", "return !egp::", 1)
                else:
                    self.assertEqual(actual.count("return false;"), 1)
                    altered = actual.replace("return false;", "return true;", 1)
                self.assertEqual(fixture.count(actual), 1)
                with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                    self.assert_body(fixture.replace(actual, altered, 1), wrapper, expected)

    def test_editor_cook_requires_reversed_order_refusal_inside_its_result(self):
        fixture = graph.cpp(graph.FIXTURES / "editor_cook_cases.h")
        call = (
            "editor_reversed_cases::check(exports.saved, exports.field_limit, draft, rows, fresh, "
            "at_tick_zero, matches_reopened)"
        )
        guard = f"if (!{call}) {{ return false; }}"

        def require_refusal(source):
            self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M).count("editor_reversed_cases.h"), 1)
            functions = graph.NativeWorldGraphTests()
            saved = " ".join(tokens(functions.function(source, "check_saved_edit")))
            self.assertEqual(saved.count("editor_reversed_cases :: check"), 1)
            self.assertIn(" ".join(tokens(guard)), saved)
            run = " ".join(tokens(functions.function(source, "run")))
            self.assertIn(" ".join(tokens("!check_saved_edit(*exports, fresh, previous)) { return false; }")), run)

        require_refusal(fixture)
        physical_guard = re.compile(
            r"if \(!editor_reversed_cases::check\(exports\.saved, exports\.field_limit, draft, rows, fresh,"
            r"\s*at_tick_zero, matches_reopened\)\) \{\s*return false;\s*\}"
        )
        for replacement in ("", f"{call};", guard.replace("return false;", "return true;")):
            mutated, count = physical_guard.subn(replacement, fixture)
            self.assertEqual(count, 1)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                require_refusal(mutated)
        with self.assertRaises(AssertionError):
            require_refusal(fixture.replace("!check_saved_edit(*exports, fresh, previous)", "false", 1))

        driver = graph.source(graph.FIXTURES / "editor_input.cpp")
        extra = 'const bool reversed_passed = run_suite("editor_reversed", ::run_editor_reversed_cases);'
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("editor_input", driver.replace("int main() {", f"int main() {{\n\t{extra}", 1))

    def test_transition_requires_the_ordered_tail_and_every_result(self):
        code = graph.source(graph.FIXTURES / "transition.cpp")
        self.assert_aggregate("transition", code)
        self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), suite_headers("transition"))
        for previous, suite in zip(TRANSITION_SUITES[5:-1], TRANSITION_SUITES[6:], strict=True):
            with self.subTest(suite=suite):
                header = f"{suite}_cases.h"
                fixture = graph.cpp(graph.FIXTURES / header)
                declaration = rf"(?m)^inline bool run_{suite}_cases\(\)\s*\{{"
                self.assertEqual(len(re.findall(declaration, fixture)), 1)
                include = f'#include "{header}"'
                self.assertEqual(code.count(include), 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate("transition", code.replace(include, "", 1))

                first, second = (f'{{ "{name}", {suite_runner("transition", name)} }},' for name in (previous, suite))
                self.assertEqual(code.count(first), 1)
                self.assertEqual(code.count(second), 1)
                swapped = code.replace(first, "PREVIOUS_SUITE", 1).replace(second, first, 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("transition", swapped.replace("PREVIOUS_SUITE", second, 1))

        outcome = "all_passed = all_passed && passed;"
        self.assertEqual(code.count(outcome), 1)
        for suite in TRANSITION_SUITES:
            ignored = f'all_passed = all_passed && (suite.run == {suite_runner("transition", suite)} || passed);'
            with self.subTest(ignored=suite), self.assertRaisesRegex(AssertionError, "main control flow"):
                self.assert_aggregate("transition", code.replace(outcome, ignored, 1))

    def test_transition_component_and_tag_suites_run_after_failure_and_reject_exceptions(self):
        code = graph.source(graph.FIXTURES / "transition.cpp")
        self.assert_aggregate("transition", code)
        for suite in (*SCALAR_COMPONENT_SUITES, *TAGGED_TRANSITION_SUITES):
            wrapper = suite_runner("transition", suite)
            edits = (
                ("passed = suite.run();",
                 f"passed = (suite.run != {wrapper} || all_passed) && suite.run();"),
                ('result = "FAIL (unexpected exception)";',
                 f'passed = suite.run == {wrapper}; result = passed ? "PASS" : "FAIL (unexpected exception)";'),
            )
            for before, after in edits:
                with self.subTest(suite=suite, mutation=after):
                    self.assertEqual(code.count(before), 1)
                    with self.assertRaisesRegex(AssertionError, "main control flow"):
                        self.assert_aggregate("transition", code.replace(before, after, 1))

    def test_transition_pose_refusal_wrapper_requires_each_independently_evaluated_result(self):
        driver = graph.source(graph.FIXTURES / "transition.cpp")
        entry = '{ "cell_pose_refusal", ::run_cell_pose_refusal_cases },'
        self.assertEqual(driver.count(entry), 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("transition", driver.replace(entry, '{ "cell_pose_refusal", ::run_cell_pose_cases },', 1))

        fixture = graph.cpp(graph.FIXTURES / "cell_pose_refusal_cases.h")
        wrapper = "run_cell_pose_refusal_cases"
        expected = """
            namespace cases = egp::native_world_test::cell_pose_refusal_cases;
            egp::TypeRegistry types;
            auto clock = egp::FixedStep::from_completed(10, 2, 7);
            if (!clock || types.register_type(cases::base::marker) != egp::RegistrationResult::Added || !types.freeze()) {
                return false;
            }
            const bool hierarchy = cases::hierarchy(types, *clock);
            const bool payload = cases::root_payload(types, *clock);
            const bool pending = cases::pending_work(types, *clock);
            const bool barrier = cases::open_tick(types, *clock);
            return hierarchy && payload && pending && barrier;
        """
        self.assert_body(fixture, wrapper, expected)
        outcome = "return hierarchy && payload && pending && barrier;"
        for old, new in (
            ("barrier = cases::open_tick(types, *clock);", "barrier = pending && cases::open_tick(types, *clock);"),
            ("barrier = cases::open_tick(types, *clock);", "barrier = true;"),
            (outcome, outcome.replace("hierarchy && ", "", 1)),
            *((outcome, outcome.replace(f" && {case}", "", 1)) for case in ("payload", "pending", "barrier")),
        ):
            with self.subTest(altered=old, replacement=new):
                self.assertEqual(fixture.count(old), 1)
                with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                    self.assert_body(fixture.replace(old, new, 1), wrapper, expected)

    def test_transition_followup_wrappers_require_their_own_fixture_results(self):
        code = graph.source(graph.FIXTURES / "transition.cpp")
        for suite, previous, case in (
            ("proposal_lifetime", "cell_save_proposal", "detached_proposal_lifetime"),
            ("cell_move_successor", "proposal_lifetime", "run"),
            ("successor_proposal", "cell_move_successor", "run"),
            ("cell_pose", "successor_proposal", "run"),
            ("cell_component", "cell_pose_refusal", "run"),
            ("cell_component_refusal", "cell_component", "run"),
            ("cell_component_policy", "cell_component_refusal", "run"),
        ):
            with self.subTest(suite=suite):
                wrapper = f"run_{suite}_cases"
                entry = f'{{ "{suite}", ::{wrapper} }},'
                redirected = f'{{ "{suite}", ::run_{previous}_cases }},'
                self.assertEqual(code.count(entry), 1)
                with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                    self.assert_aggregate("transition", code.replace(entry, redirected, 1))

                fixture = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                delegate = f"return egp::native_world_test::{suite}_cases::{case}();"
                self.assert_body(fixture, wrapper, delegate)
                self.assertEqual(fixture.count(delegate), 1)
                with self.assertRaises(AssertionError):
                    self.assert_body(fixture.replace(delegate, "return true;", 1), wrapper, delegate)

    def test_transition_survivor_requires_independent_refusal_and_success(self):
        driver = graph.source(graph.FIXTURES / "transition.cpp")
        entry = '{ "cell_component_survivor", ::run_cell_component_survivor_cases },'
        self.assertEqual(driver.count(entry), 1)
        with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
            self.assert_aggregate("transition", driver.replace(entry, entry.replace(
                "::run_cell_component_survivor_cases", "::run_cell_component_policy_cases",
            ), 1))

        fixture = graph.cpp(graph.FIXTURES / "cell_component_survivor_cases.h")
        wrapper = "run_cell_component_survivor_cases"
        namespace = "egp::native_world_test::cell_component_survivor_cases"
        refusal = f"const bool refusal = {namespace}::exercise(true);"
        success = f"const bool success = {namespace}::exercise(false);"
        outcome = "return refusal && success;"
        expected = refusal + success + outcome
        self.assert_body(fixture, wrapper, expected)
        for old, new in (
            (refusal, "const bool refusal = true;"),
            (success, "const bool success = true;"),
            (success, success.replace("= ", "= refusal && ", 1)),
            (refusal + "\n\t" + success, success + "\n\t" + refusal),
            (outcome, "return refusal;"),
            (outcome, "return success;"),
        ):
            with self.subTest(altered=old, replacement=new):
                self.assertEqual(fixture.count(old), 1)
                with self.assertRaisesRegex(AssertionError, f"{wrapper} control flow"):
                    self.assert_body(fixture.replace(old, new, 1), wrapper, expected)

    def test_transition_tagged_wrappers_require_empty_and_dormant_results(self):
        driver = graph.source(graph.FIXTURES / "transition.cpp")
        for suite, wrong in zip(TAGGED_TRANSITION_SUITES, reversed(TAGGED_TRANSITION_SUITES), strict=True):
            runner = suite_runner("transition", suite)
            entry = f'{{ "{suite}", {runner} }},'
            self.assertEqual(driver.count(entry), 1)
            with self.subTest(suite=suite), self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                self.assert_aggregate("transition", driver.replace(entry, entry.replace(
                    runner, suite_runner("transition", wrong),
                ), 1))

        resume = graph.cpp(graph.FIXTURES / "cell_tag_resume_cases.h")
        wrapper = "run_cell_tag_resume_cases"
        expected = """
            namespace cases = egp::native_world_test::cell_tag_resume_cases;
            const bool tags_only = cases::round_trip(false);
            const bool with_scalar = cases::round_trip(true);
            const bool empty = ::run_cell_tag_empty_cases();
            return tags_only && with_scalar && empty;
        """
        self.assert_body(resume, wrapper, expected)
        self.assertEqual(re.findall(graph.CPP_INCLUDE, resume, re.M).count("cell_tag_empty_cases.h"), 1)
        for before, after in (
            ("::run_cell_tag_empty_cases()", "true"),
            ("::run_cell_tag_empty_cases()", "with_scalar && ::run_cell_tag_empty_cases()"),
            ("return tags_only && with_scalar && empty;", "return tags_only && with_scalar;"),
        ):
            self.assertEqual(resume.count(before), 1)
            with self.subTest(replacement=after), self.assertRaisesRegex(AssertionError, "control flow"):
                self.assert_body(resume.replace(before, after, 1), wrapper, expected)

        empty = graph.cpp(graph.FIXTURES / "cell_tag_empty_cases.h")
        self.assert_body(empty, "run_cell_tag_empty_cases",
                         "return egp::native_world_test::cell_tag_empty_cases::recover();")
        dormant = graph.cpp(graph.FIXTURES / "cell_tag_dormant_cases.h")
        expected = """
            namespace cases = egp::native_world_test::cell_tag_dormant_cases;
            const auto saved = cases::save();
            return saved && cases::restart(*saved);
        """
        self.assert_body(dormant, "run_cell_tag_dormant_cases", expected)
        restart = "return saved && cases::restart(*saved);"
        self.assertEqual(dormant.count(restart), 1)
        with self.assertRaisesRegex(AssertionError, "control flow"):
            self.assert_body(dormant.replace(restart, "return saved.has_value();", 1),
                             "run_cell_tag_dormant_cases", expected)

    def test_missing_and_duplicate_suites_fail(self):
        for driver, entry in (
            ("runtime", 'const bool history_passed = run_suite("history", ::run_history_cases);'),
            ("systems", '{ "ordering", ::run_ordering_cases },'),
            ("editor_input", 'const bool frame_delivery_passed = run_suite("frame_delivery", ::run_frame_delivery_cases);'),
            ("editor_input", 'const bool multi_edit_passed = run_suite("multi_edit", ::run_multi_edit_cases);'),
            ("editor_input", 'const bool scene_role_play_passed = run_suite("scene_role_play", ::run_scene_role_play_cases);'),
            ("editor_input", 'const bool editor_cook_passed = run_suite("editor_cook", run_editor_cook_group);'),
            ("editor_input", 'const bool export_entry_passed = run_suite("export_entry", ::run_scene_export_entry_cases);'),
            ("editor_input", 'const bool export_launch_passed = run_suite("export_launch", ::run_export_launch_cases);'),
            ("editor_input", 'const bool authored_player_passed = run_suite("authored_player", ::run_authored_player_cases);'),
            ("editor_input", 'const bool play_restart_passed = run_suite("play_restart", ::run_play_restart_cases);'),
            ("transition", '{ "reservation", ::run_reservation_cases },'),
            ("transition", '{ "restored_transfer", ::run_restored_transfer_cases },'),
            ("transition", '{ "cell_recovery", ::run_cell_recovery_cases },'),
            ("transition", '{ "cell_move", ::run_cell_move_cases },'),
            ("transition", '{ "cell_resume", ::run_cell_resume_cases },'),
            ("transition", '{ "cell_move_owner", ::run_cell_move_owner_cases },'),
            ("transition", '{ "cell_save_proposal", ::run_cell_save_proposal_cases },'),
            ("transition", '{ "proposal_lifetime", ::run_proposal_lifetime_cases },'),
            ("transition", '{ "cell_move_successor", ::run_cell_move_successor_cases },'),
            ("transition", '{ "successor_proposal", ::run_successor_proposal_cases },'),
            ("transition", '{ "cell_pose", ::run_cell_pose_cases },'),
            ("transition", '{ "cell_pose_refusal", ::run_cell_pose_refusal_cases },'),
            *(("transition", f'{{ "{suite}", {suite_runner("transition", suite)} }},')
              for suite in (*SCALAR_COMPONENT_SUITES, *TAGGED_TRANSITION_SUITES)),
            ("references", 'const bool resume_publication_passed = run_suite("resume_publication", ::run_resume_publication_cases);'),
            ("references", 'const bool edited_resume_passed = run_suite("edited_resume", ::run_edited_resume_cases);'),
            ("references", 'const bool replacement_sibling_passed = run_suite("replacement_sibling", ::run_replacement_sibling_cases);'),
            ("references", 'const bool persistent_transfer_passed = run_suite("persistent_transfer", ::run_persistent_transfer_cases);'),
            ("references", 'const bool player_travel_passed = run_suite("player_travel", ::run_player_travel_cases);'),
            ("references", 'const bool transition_owner_passed = run_suite("transition_owner", ::run_transition_owner_cases);'),
            ("references", 'const bool player_binding_passed = run_suite("player_binding", ::run_player_binding_cases);'),
            ("references", 'const bool player_return_passed = run_suite("player_return", ::run_player_return_cases);'),
            ("references", 'const bool player_chain_passed = run_suite("player_chain", ::run_player_chain_cases);'),
            ("references", 'const bool player_action_passed = run_suite("player_action", ::run_player_action_cases);'),
            ("mutations", 'const bool structural_passed = run_suite("structural", ::run_structural_cases);'),
            ("mutations", 'const bool timer_passed = run_suite("timer", run_timer_group);'),
            ("mutations", 'const bool scene_role_deletion_passed = run_suite("scene_role_deletion", ::run_scene_role_deletion_cases);'),
            ("observers", 'const bool read_frame_passed = run_suite("read_frame", ::run_read_frame_cases);'),
            ("component_features", 'const bool timeline_passed = run_suite("timeline", ::run_timeline_cases);'),
            ("component_switches", 'const bool switch_store_passed = run_suite("switch_store", run_switch_store_group);'),
            ("authoring_storage", 'const bool storage_workload_passed = run_suite("storage_workload", ::run_storage_workload_cases);'),
            ("roundtrip", '{ "registry_identity", ::run_registry_identity_cases },'),
            ("roundtrip", '{ "authoring_image", ::run_authoring_image_cases },'),
            ("roundtrip", '{ "authoring_image_conflict", ::run_authoring_image_conflict_cases },'),
            ("tags", '{ "tag_delta", ::run_tag_delta_cases },'),
            ("runtime_tags", 'const bool runtime_tag_retirement_passed = run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);'),
            ("runtime_tags", 'const bool sequence_sharing_passed = run_suite("sequence_sharing", ::run_sequence_sharing_cases);'),
            *(("runtime_tags", f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);')
              for suite in RUNTIME_TAGS_HEARING_SUITES),
            ("authoring_edits", 'const bool prefab_inspector_passed = run_suite("prefab_inspector", ::run_prefab_inspector_cases);'),
            ("authoring_record", 'const bool authoring_record_passed = run_suite("authoring_record", ::run_authoring_record_cases);'),
            ("authoring_record", 'const bool authoring_json_writer_passed = run_suite("authoring_json_writer", ::run_authoring_json_writer_cases);'),
            ("authoring_record", 'const bool scene_export_passed = run_suite("scene_export", ::run_scene_export_cases);'),
            ("session", 'const bool standalone_physics_passed = run_suite("standalone_physics", ::run_standalone_physics_cases);'),
            ("session", 'const bool cooked_scene_passed = run_suite("cooked_scene", ::run_cooked_scene_cases);'),
            ("session", 'const bool cooked_start_passed = run_suite("cooked_start", ::run_cooked_start_cases);'),
            ("session", 'const bool cooked_generic_passed = run_suite("cooked_generic", ::run_cooked_generic_cases);'),
            ("session", 'const bool prefab_play_cook_passed = run_suite("prefab_play_cook", ::run_prefab_play_cook_cases);'),
            ("session", 'const bool signal_start_passed = run_suite("signal_start", ::run_signal_start_cases);'),
            ("session", 'const bool signal_progress_passed = run_suite("signal_progress", ::run_signal_progress_cases);'),
            ("session", 'const bool behavior_sequence_passed = run_suite("behavior_sequence", ::run_behavior_sequence_cases);'),
            ("session", 'const bool sequence_resume_passed = run_suite("sequence_resume", ::run_sequence_resume_cases);'),
            ("session", 'const bool standalone_sequence_passed = run_suite("standalone_sequence", ::run_standalone_sequence_cases);'),
            ("session", 'const bool session_timers_passed = run_suite("session_timers", ::run_session_timers_cases);'),
            ("session", 'const bool behavior_player_passed = run_suite("behavior_player", ::run_behavior_player_cases);'),
            ("session", 'const bool standalone_player_passed = run_suite("standalone_player", ::run_standalone_player_cases);'),
            ("prefab", 'const bool definition_passed = run_suite("prefab_definition", ::run_prefab_definition_cases);'),
        ):
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assertIn(entry, original)
            changes = {
                "omitted": "",
                "duplicate": entry + "\n" + entry,
                "line_comment": "// " + entry,
                "block_comment": "/* " + entry + " */",
            }
            for control, change in changes.items():
                with self.subTest(driver=driver, entry=entry, control=control):
                    with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate(driver, original.replace(entry, change, 1))

    def test_mutations_and_observers_require_suite_headers(self):
        for driver, header in (
            ("mutations", "character_timer_cases.h"),
            ("mutations", "scene_operation_cases.h"),
            ("mutations", "scene_role_deletion_cases.h"),
            ("observers", "component_validation_cases.h"),
        ):
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            include = f'#include "{header}"'
            self.assertIn(include, original)
            with self.subTest(driver=driver):
                with self.assertRaisesRegex(AssertionError, "mandatory suite headers"):
                    self.assert_aggregate(driver, original.replace(include, f"// {include}", 1))

    def test_false_exception_and_skip_controls_fail(self):
        for driver, before, after in (
            ("session", "return false;", "return true;"),
            ("session", " && standalone_physics_passed", ""),
            ("authoring_discard", "return false;", "return true;"),
            ("systems", "bool passed = false;", "bool passed = true;"),
            ("systems", "passed = suite.run();", "if (!all_passed) continue; passed = suite.run();"),
            ("runtime", ": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
            ("transition", "passed = suite.run();", "if (!all_passed) continue; passed = suite.run();"),
            ("transition", "all_passed = all_passed && passed;", "all_passed = passed;"),
            ("transition", "passed = suite.run();", "passed = all_passed && suite.run();"),
            ("transition", "passed = suite.run();", "if (!all_passed) return 1; passed = suite.run();"),
            ("transition", "return all_passed ? 0 : 1;", "return 0;"),
            (
                "transition", "all_passed = all_passed && passed;",
                "all_passed = all_passed && (suite.run == ::run_cell_recovery_cases || passed);",
            ),
            ("editor_input", "frame_delivery_passed && multi_edit_passed", "frame_delivery_passed"),
            ("editor_input", " && scene_role_play_passed", ""),
            ("editor_input", " && editor_cook_passed", ""),
            ("editor_input", "export_entry_passed && export_launch_passed", "export_launch_passed"),
            (
                "editor_input", '= run_suite("export_entry", ::run_scene_export_entry_cases);',
                '= editor_cook_passed && run_suite("export_entry", ::run_scene_export_entry_cases);',
            ),
            (
                "editor_input", '= run_suite("scene_role_play", ::run_scene_role_play_cases);',
                '= multi_edit_passed && run_suite("scene_role_play", ::run_scene_role_play_cases);',
            ),
            (
                "editor_input", '= run_suite("editor_cook", run_editor_cook_group);',
                '= scene_role_play_passed && run_suite("editor_cook", run_editor_cook_group);',
            ),
            ("editor_input", ": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
            ("editor_input", "std::cerr <<", "std::cout <<"),
            ("mutations", "change_stream_passed && scene_operation_passed", "scene_operation_passed"),
            ("mutations", " && scene_role_deletion_passed", ""),
            (
                "mutations",
                '= run_suite("scene_role_deletion", ::run_scene_role_deletion_cases);',
                '= scene_operation_passed && run_suite("scene_role_deletion", ::run_scene_role_deletion_cases);',
            ),
            ("mutations", "native_world_mutations: ", "native_world_scene_roles: "),
            ("observers", "return false;", "return true;"),
            ("observers", "native_world_observers: ", "native_world_mutations: "),
            ("component_features", "component_buffer_passed && field_migration_passed", "component_buffer_passed"),
            ("component_switches", "return false;", "return true;"),
            ("component_switches", "native_world_component_switches: ", "native_world_component_features: "),
            ("authoring_storage", "storage_workload_passed && document_migration_passed", "document_migration_passed"),
            ("authoring_storage", "return false;", "return true;"),
            ("roundtrip", "all_passed = all_passed && passed;", "all_passed = passed;"),
            ("roundtrip", "passed = suite.run();", "passed = all_passed && suite.run();"),
            ("roundtrip", 'result = "FAIL (unexpected exception)";', 'result = "PASS";'),
            ("tags", "all_passed = all_passed && passed;", "all_passed = passed;"),
            ("tags", 'result = "FAIL (unexpected exception)";', 'result = "PASS";'),
            ("runtime_tags", "runtime_tag_capture_passed && runtime_tag_retirement_passed", "runtime_tag_capture_passed"),
            ("authoring_edits", "history_branch_passed && prefab_inspector_passed", "history_branch_passed"),
            ("prefab", "edit_passed && definition_passed", "definition_passed"),
            ("prefab", "native_world_prefab: ", "native_world_tags: "),
        ):
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assertIn(before, original)
            with self.subTest(driver=driver, altered=before):
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate(driver, original.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
