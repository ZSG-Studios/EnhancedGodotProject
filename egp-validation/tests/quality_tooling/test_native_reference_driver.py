"""Source-only dispatch and no-op regressions for egp-world-references."""

import re
import unittest

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


CASES = {
    "authoring_reference": ("loaded_identity_and_generation", "retired_and_reconciled", "reused_authoring_key"),
    "authoring_selection": ("loaded_selection",),
    "authoring_availability": ("check_loaded_and_unloaded", "check_explicit_retirement"),
    "prefab_reselection": ("check_branch",),
    "authoring_ancestry": ("exact_sibling_ancestry",),
    "authoring_publication": ("publication_provenance",),
    "resume_publication": ("resumed_epoch_provenance",),
    "edited_resume": ("edited_dormant_generation",),
    "replacement_sibling": ("same_id_sibling_replacement",),
    "persistent_transfer": ("selected_root_replacement",),
    "player_travel": ("player_role_follows_explicit_mapping",),
    "transition_owner": ("exclusive_completion",),
    "player_binding": ("local_player_handoff",),
    "player_return": ("round_trip",),
    "player_chain": ("retained_publisher_chain",),
    "player_action": ("handoff", "retired_target"),
    "cell_link_authoring": ("deferred_selection",),
    "character_role_edit": ("run",),
}


LINK_SUITE = "cell_link_authoring"
LINK_PREFIX = (
    "cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
    "cell_timer_contrast", "timed_level", "timed_level_rejection",
)
TRIP_BRANCHES = ("character_trip", "character_trip_rejection", "character_trip_history")
ARRIVAL_BRANCHES = ("character_arrival", "character_arrival_horizon")
MARKER_BRANCHES = ("character_arrival_marker", "character_arrival_marker_refusal")
LINK_BRANCHES = (*LINK_PREFIX, *TRIP_BRANCHES, *ARRIVAL_BRANCHES, *MARKER_BRANCHES)


def callback(suite):
    return "run_link_authoring" if suite == LINK_SUITE else f"::run_{suite}_cases"


class NativeReferenceDriverTests(unittest.TestCase):
    def assert_driver(self, source):
        source = contracts.without_comments(source)
        self.assertNotRegex(source, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        outer_headers = [
            fixture
            for suite in CASES
            for fixture in (LINK_PREFIX if suite == LINK_SUITE else (suite,))
        ]
        self.assertEqual(
            re.findall(graph.CPP_INCLUDE, source, re.M),
            [f"{fixture}_cases.h" for fixture in (*outer_headers, *TRIP_BRANCHES, *ARRIVAL_BRANCHES, *MARKER_BRANCHES)],
        )
        self.assertEqual(
            re.findall(r"::run_(\w+)_cases\b", source),
            [*LINK_BRANCHES, *(suite for suite in CASES if suite != LINK_SUITE)],
        )
        bindings = re.findall(
            r'const bool (\w+) = run_suite\("(\w+)", ((?:::)?\w+)\);', source
        )
        expected = [(name, callback(name)) for name in CASES]
        self.assertEqual([(label, wrapper) for _, label, wrapper in bindings], expected)
        self.assertEqual(len({local for local, _, _ in bindings}), len(CASES))
        calls = " ".join(
            f'const bool {local} = run_suite("{label}", {wrapper});'
            for local, label, wrapper in bindings
        )
        outcome = " && ".join(local for local, _, _ in bindings)
        self.assert_body(source, "main", f"{calls} return {outcome} ? EXIT_SUCCESS : EXIT_FAILURE;")
        branches = "".join(f"::run_{name}_cases," for name in LINK_BRANCHES)
        self.assert_body(source, "run_link_authoring", f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {branches} }};
            for (auto run_case : cases) {{
                try {{
                    if (!run_case()) {{
                        passed = false;
                    }}
                }} catch (...) {{
                    if (!first_exception) {{
                        first_exception = std::current_exception();
                    }}
                }}
            }}
            if (first_exception) {{
                std::rethrow_exception(first_exception);
            }}
            return passed;
        """)
        self.assert_body(source, "run_suite", r"""
            try {
                const bool passed = run_cases();
                std::cout << "native_world_references: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                return passed;
            } catch (...) {
                std::cout << "native_world_references: " << name << ": FAIL (unexpected exception)\n";
                return false;
            }
        """)

    def assert_body(self, source, function, expected):
        actual = graph.NativeWorldGraphTests().function(source, function)
        self.assertEqual(contracts.tokens(actual), contracts.tokens(expected))

    def assert_case_header(self, suite, source):
        source = contracts.without_comments(source)
        wrapper = f"run_{suite}_cases"
        namespace = f"egp::native_world_test::{suite}_cases"
        self.assertEqual(re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", source), [wrapper])
        self.assertRegex(source, rf"(?m)^namespace {namespace}\s*\{{")
        if suite == "authoring_publication":
            self.assert_body(source, wrapper, contracts.REFERENCE_PUBLICATION_WRAPPER)
            self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M).count("authoring_epoch_cases.h"), 1)
        elif suite in {
            "resume_publication", "edited_resume", "replacement_sibling", "persistent_transfer", "transition_owner",
            "player_binding", LINK_SUITE, "character_role_edit",
        }:
            self.assert_body(source, wrapper, f"return {namespace}::{CASES[suite][0]}();")
        elif suite in {"player_travel", "player_return", "player_chain"}:
            body = graph.NativeWorldGraphTests().function(source, wrapper)
            self.assertRegex(
                body,
                rf'^\s*if\s*\(\s*!{namespace}::{CASES[suite][0]}\(\)\s*\)\s*\{{\s*'
                r'std::cerr\s*<<\s*"[^"]*"\s*;\s*return false;\s*\}\s*return true;\s*$',
            )
        elif suite == "player_action":
            includes = re.findall(graph.CPP_INCLUDE, source, re.M)
            helpers = ["player_action_lifetime_cases.h", "player_action_schedule_cases.h",
                       "player_action_replacement_cases.h"]
            self.assertEqual([header for header in includes if header in helpers], helpers)
            self.assert_body(source, wrapper, f"""
                namespace cases = {namespace};
                const auto run = [](bool (*check)()) {{
                    try {{
                        return check();
                    }} catch (...) {{
                        return false;
                    }}
                }};
                const bool handoff = run(cases::handoff);
                const bool retired = run(cases::retired_target);
                const bool lifetime = run(::run_player_action_lifetime_cases);
                const bool schedule = run(::run_player_action_schedule_cases);
                const bool replacement = run(::run_player_action_replacement_cases);
                return handoff && retired && lifetime && schedule && replacement;
            """)
        else:
            body = graph.NativeWorldGraphTests().function(source, wrapper)
            names = re.findall(r"\b(\w+)\(\)", body)
            self.assertEqual(names, list(CASES[suite]), "wrapper must dispatch each real fixture case once")
        for case in CASES[suite]:
            case_body = graph.NativeWorldGraphTests().function(source, case)
            if suite == "player_travel":
                self.assertIn("!transfer.publish(ticket)", case_body)
                self.assertIn("!live_actor(*arrival, true)", case_body)
                self.assertIn("return false;", case_body)
            elif suite == "player_binding":
                body = " ".join(contracts.tokens(case_body))
                for proof in (
                    "!peer->cancel(ticket) && !peer->publish(ticket) && !peer->resolve(ticket)",
                    "travel->publish(ticket) && actor_matches(ticket, true)",
                    "!peer->resolve(ticket) && !peer->resolve(donor->ticket)",
                ):
                    self.assertIn(" ".join(contracts.tokens(proof)), body)
            elif suite in {"player_return", "player_chain", "player_action"}:
                evidence = {
                    "round_trip": ("!outbound->publish(b)", "!back->publish(c)", "retired(interim)"),
                    "retained_publisher_chain": ("!peer->publish(tc)", "!last->publish(td)", "!last->resolve(td)"),
                    "handoff": ("actions.run(player, *receipt, clock, scheduler, jobs) != Result::Changed",
                                "!back->publish(c)", "actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed"),
                    "retired_target": ("actions.run(player, *receipt, clock, scheduler, remove) == Result::Rejected",
                                       "actions.run(player, *receipt, clock, scheduler, remove) == Result::Stale"),
                }
                tokens = " ".join(contracts.tokens(case_body))
                for proof in evidence[case]:
                    self.assertIn(" ".join(contracts.tokens(proof)), tokens)
            elif suite == "cell_link_authoring":
                body = " ".join(contracts.tokens(case_body))
                for proof in (
                    "!levels.deactivate_for_resume_with_scalar(f::east, marker)",
                    "!cells.cancel(cancelled) || !deferred()",
                    "levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker) || !deferred()",
                    "levels.activate_for_resume_with_scalar(issued, f::east, retry, opaque) || !deferred()",
                    "!levels.activate_for_resume_with_scalar(issued, f::east, retry, marker)",
                    "current == original",
                    "!select_read_only(panel, publisher, host, levels, issued, sibling_key, prior, Decision::Unavailable)",
                    "!select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Resolved)",
                    "return fresh && fresh != prior && fresh->row.id == target->id",
                ):
                    self.assertIn(" ".join(contracts.tokens(proof)), body)
            elif suite == "character_role_edit":
                tokens = " ".join(contracts.tokens(case_body))
                for proof in (
                    "stage_behavior_replacement(history, 1, 20, old_actor, node, roles, 39)",
                    "!history.commit_bound_scene(1, *candidate)",
                    "history.commit_bound_scene(5, *stale)",
                    "History::reopen_authoring(*undone)",
                ):
                    self.assertIn(" ".join(contracts.tokens(proof)), tokens)
            else:
                self.assertRegex(case_body, r"\bcheck\s*\(", "fixture case must retain an assertion")

    def test_driver_requires_all_eighteen_results_in_order(self):
        self.assert_driver(graph.source(graph.FIXTURES / "references.cpp"))

    def test_driver_rejects_stale_order_and_exception_success(self):
        source = graph.source(graph.FIXTURES / "references.cpp")
        for before, after in (
            ("return false;", "return true;"),
            (': FAIL (unexpected exception)', ': PASS'),
            (" && availability_passed", ""),
            ("::run_authoring_availability_cases", "::run_authoring_selection_cases"),
        ):
            with self.subTest(altered=before):
                self.assertIn(before, source)
                with self.assertRaises(AssertionError):
                    self.assert_driver(source.replace(before, after, 1))

        calls = re.compile(r"(?m)^(\s*const bool reference_passed[^\n]*\n)(\s*const bool selection_passed[^\n]*\n)")
        swapped, count = calls.subn(r"\2\1", source)
        self.assertEqual(count, 1)
        with self.assertRaises(AssertionError):
            self.assert_driver(swapped)

    def test_driver_rejects_stale_or_reordered_reselection(self):
        source = graph.source(graph.FIXTURES / "references.cpp")
        dispatch = re.search(
            r'(?m)^[ \t]*const bool (\w+) = run_suite\("prefab_reselection", ::run_prefab_reselection_cases\);$',
            source,
        )
        self.assertIsNotNone(dispatch, "missing independent prefab reselection dispatch")
        binding = dispatch[0]
        outcome = f" && {dispatch[1]}"
        previous = next(line for line in source.splitlines() if "const bool availability_passed" in line)
        swapped = source.replace(binding, previous, 1).replace(previous, binding, 1)
        for before, after in (
            (binding, ""),
            (binding, f"// {binding}"),
            (binding, f"{binding}\n{binding}"),
            (outcome, ""),
            ("return passed;", "return true;"),
        ):
            with self.subTest(altered=before, replacement=after):
                self.assertIn(before, source)
                with self.assertRaises(AssertionError):
                    self.assert_driver(source.replace(before, after, 1))
        self.assertNotEqual(swapped, source)
        with self.assertRaises(AssertionError):
            self.assert_driver(swapped)

    def test_appended_dispatches_and_results_are_required_in_order(self):
        source = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_driver(source)
        for previous, suite in (
            ("authoring_publication", "resume_publication"),
            ("resume_publication", "edited_resume"),
            ("edited_resume", "replacement_sibling"),
            ("replacement_sibling", "persistent_transfer"),
            ("persistent_transfer", "player_travel"),
            ("player_travel", "transition_owner"),
            ("transition_owner", "player_binding"),
            ("player_binding", "player_return"),
            ("player_return", "player_chain"),
            ("player_chain", "player_action"),
            ("player_action", LINK_SUITE),
            (LINK_SUITE, "character_role_edit"),
        ):
            pointer = callback(suite)
            calls = re.compile(
                rf'(?m)^(?P<previous_call>[ \t]*const bool (?P<previous_result>\w+) = '
                rf'run_suite\("{previous}", {re.escape(callback(previous))}\);\n)'
                rf'(?P<suite_call>[ \t]*const bool (?P<suite_result>\w+) = '
                rf'run_suite\("{suite}", {re.escape(pointer)}\);\n)'
            )
            match = calls.search(source)
            self.assertIsNotNone(match, f"{suite} must follow {previous}")
            binding = match["suite_call"]
            outcome = re.escape(match["suite_result"])
            omitted_result, count = re.subn(rf"\s*&&\s*{outcome}\b", "", source)
            short_circuited = binding.replace("= run_suite(", f"= {match['previous_result']} && run_suite(", 1)
            self.assertEqual(count, 1)
            for defect, changed in (
                ("omitted include", source.replace(f'#include "{suite}_cases.h"', "", 1)),
                ("omitted dispatch", source.replace(binding, "", 1)),
                ("commented dispatch", source.replace(binding, f"// {binding}", 1)),
                ("duplicate dispatch", source.replace(binding, binding + binding, 1)),
                ("reordered dispatch", calls.sub(r"\g<suite_call>\g<previous_call>", source, count=1)),
                ("short-circuited dispatch", source.replace(binding, short_circuited, 1)),
                ("ignored result", omitted_result),
            ):
                with self.subTest(suite=suite, defect=defect):
                    self.assertNotEqual(changed, source)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(changed)

    def test_link_group_requires_all_branches_even_after_failure(self):
        source = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_driver(source)
        edits = []
        for name in LINK_BRANCHES:
            wrapper = f"::run_{name}_cases"
            pointer = f"{wrapper},"
            header = f'#include "{name}_cases.h"'
            edits.extend((
                (pointer, ""),
                (pointer, pointer + pointer),
                (header, ""),
                (header, f"// {header}"),
                ("if (!run_case())", f"if (run_case != {wrapper} && !run_case())"),
                ("if (!run_case())", f"if (!run_case() && run_case != {wrapper})"),
            ))
        for first, second in zip(LINK_BRANCHES, LINK_BRANCHES[1:]):
            a, b = (f"::run_{name}_cases," for name in (first, second))
            edits.append((f"{a}\n\t\t{b}", f"{b}\n\t\t{a}"))
        marker_headers = [f'#include "{name}_cases.h"' for name in MARKER_BRANCHES]
        for header in marker_headers:
            edits.append((header, f"{header}\n{header}"))
        marker_boundary = [f'#include "{ARRIVAL_BRANCHES[-1]}_cases.h"', *marker_headers]
        for first, second in zip(marker_boundary, marker_boundary[1:]):
            edits.append((f"{first}\n{second}", f"{second}\n{first}"))
        edits.extend((
            ("for (auto run_case : cases) {",
             "for (auto run_case : cases) {\n"
             "\t\tif (run_case == ::run_character_arrival_marker_refusal_cases && first_exception) {\n"
             "\t\t\tstd::rethrow_exception(first_exception);\n\t\t}"),
            ("if (!run_case())", "if (passed && !run_case())"),
            ("passed = false;", "passed = true;"),
            ("first_exception = std::current_exception();", "return false;"),
            ("std::rethrow_exception(first_exception);", "return passed;"),
            ('run_suite("cell_link_authoring", run_link_authoring)',
             'run_suite("cell_link_authoring", ::run_cell_link_authoring_cases)'),
            ("if (!first_exception)", "if (true)"),
            ("&& cell_link_authoring_passed", ""),
            ("::run_character_arrival_horizon_cases,", "::run_character_arrival_horizon_setup,"),
            ('#include "character_arrival_horizon_cases.h"',
             '#include "character_arrival_horizon_setup.h"\n#include "character_arrival_horizon_cases.h"'),
            ("&& character_role_edit_passed", "|| character_role_edit_passed"),
            ("::run_timed_level_rejection_cases,", "::run_character_role_edit_cases,"),
            ("::run_character_trip_history_cases,",
             "::run_character_trip_history_cases, ::run_character_authored_donor_cases,"),
            ('#include "character_trip_history_cases.h"',
             '#include "character_trip_history_cases.h"\n#include "character_authored_donor.h"'),
        ))
        for before, after in edits:
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver(source.replace(before, after, 1))

    def test_cell_link_rejects_missing_refusal_completion_or_reselection(self):
        suite = "cell_link_authoring"
        source = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
        self.assert_case_header(suite, source)
        for before, after in (
            ("levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker)", "false"),
            ("levels.activate_for_resume_with_scalar(issued, f::east, retry, opaque)", "false"),
            ("!levels.activate_for_resume_with_scalar(issued, f::east, retry, marker)", "false"),
            ("current == original", "false"),
            ("*target, prior, Decision::Resolved", "*target, prior, Decision::Unavailable"),
            ("fresh && fresh != prior", "fresh"),
        ):
            with self.subTest(altered=before):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_case_header(suite, source.replace(before, after, 1))

    def test_player_action_wrapper_evaluates_and_requires_all_five_cases(self):
        source = graph.cpp(graph.FIXTURES / "player_action_cases.h")
        self.assert_case_header("player_action", source)
        outcome = "return handoff && retired && lifetime && schedule && replacement;"
        operands = ("handoff", "retired", "lifetime", "schedule", "replacement")
        schedule = "const bool schedule = run(::run_player_action_schedule_cases);"
        replacement = "const bool replacement = run(::run_player_action_replacement_cases);"
        header = '#include "player_action_replacement_cases.h"'
        mutations = [
            (outcome, "return " + " && ".join(name for name in operands if name != omitted) + ";")
            for omitted in operands
        ]
        mutations.extend((
            ("const bool retired = run(cases::retired_target);",
             "const bool retired = handoff && run(cases::retired_target);"),
            ("const bool lifetime = run(::run_player_action_lifetime_cases);", ""),
            (schedule, ""),
            (replacement, ""),
            (replacement, f"{replacement}\n\t{replacement}"),
            (replacement, replacement.replace("= run", "= schedule && run", 1)),
            (f"{schedule}\n\t{replacement}", f"{replacement}\n\t{schedule}"),
            ("catch (...) {\n\t\t\treturn false;", "catch (...) {\n\t\t\treturn true;"),
            ('#include "player_action_lifetime_cases.h"', ""),
            ('#include "player_action_schedule_cases.h"', ""),
            (header, ""),
            (header, f"{header}\n{header}"),
        ))
        for before, after in mutations:
            with self.subTest(altered=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_case_header("player_action", source.replace(before, after, 1))

    def test_resume_publication_wrapper_returns_the_real_case_result(self):
        source = graph.cpp(graph.FIXTURES / "resume_publication_cases.h")
        suite = "resume_publication"
        self.assert_case_header(suite, source)
        call = "egp::native_world_test::resume_publication_cases::resumed_epoch_provenance();"
        before = f"return {call}"
        self.assertEqual(source.count(before), 1)
        for after in (f"{call} return true;", f"{call} return {call}"):
            with self.subTest(replacement=after), self.assertRaises(AssertionError):
                self.assert_case_header(suite, source.replace(before, after, 1))

    def test_selection_keeps_production_adapter_and_read_only_assertions(self):
        source = graph.cpp(graph.FIXTURES / "authoring_selection_cases.h")
        functions = graph.NativeWorldGraphTests()
        read_only = " ".join(functions.function(source, "select_read_only").split())
        for expression in (
            "selection.select_loaded(publisher, levels, ticket, reference, expected_prior, absence)",
            "result == expected && (resolved ? current && current != prior : current == prior)",
            "before.matches(*world)",
            "levels.capture() == checkpoint",
            "world->retired_ids() == retired",
            "cells->active(fixture::west) == west_active && cells->active(fixture::east) == east_active",
            "history.current().activation_snapshot() == records && history.current().revision() == draft_revision",
            "history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo",
        ):
            self.assertIn(expression, read_only)
        selection = " ".join(functions.function(source, "loaded_selection").split())
        for expression in (
            "selected->row.id == reference->id",
            "!(selected->target.key < key) && !(key < selected->target.key)",
            'selected->row.pin.revision == 2 && selected->row.label == "Selected child"',
            "selected->row.membership.cell == reference->cell",
            "publisher.publish(ticket)",
            "select_read_only(selection, publisher, host, levels, 0, *reference, selected, Decision::Unavailable)",
            "select_read_only(selection, publisher, host, levels, ticket, *reference, reselected, Decision::Unavailable)",
            "PrefabSelectionError::BindingMismatch",
            "Decision::Unavailable, &unloaded",
            "Decision::Unloaded, &unloaded",
            "levels.cells()->activate(cell_ticket)",
            "Decision::Unavailable, &stale_deletion",
            "Decision::Deleted, &deletion",
            "selection.clear(); return check(!selection.current()",
        ):
            self.assertIn(expression, selection)

    def test_ancestry_and_publication_headers_are_mandatory(self):
        driver = graph.source(graph.FIXTURES / "references.cpp")
        self.assert_driver(driver)
        for suite in ("authoring_ancestry", "authoring_publication"):
            include = f'#include "{suite}_cases.h"'
            with self.subTest(suite=suite):
                self.assertIn(include, driver)
                with self.assertRaises(AssertionError):
                    self.assert_driver(driver.replace(include, "", 1))

    def assert_ancestry_and_publication_cases(self, ancestry, publication):
        graph_check = graph.NativeWorldGraphTests()
        body = " ".join(graph_check.function(ancestry, "exact_sibling_ancestry").split())
        for observation in (
            "world.reparent(live_leaf, right_parent, Preserve::Local)",
            "world.reparent(left_parent, right_parent, Preserve::Local)",
            "publisher.publish(ticket)",
            "publisher.resolve(host, levels, ticket)",
            "selection.select_loaded(publisher, levels, ticket, *leaf, expected_prior)",
            "issued && !observe_authoring_availability(*issued, *leaf)",
            "select_issued(prior) == AuthoringSelectionResult{ Decision::Unavailable }",
            "select_issued(prior) == AuthoringSelectionResult{ Decision::Resolved }",
            "selection.current() == prior && exact_row(prior) && before.matches(world)",
            "world.reparent(left_parent, r, Preserve::Local)",
            "selection.current() != prior && exact_row(selection.current())",
        ):
            self.assertIn(observation, body)

        body = " ".join(graph_check.function(publication, "publication_provenance").split())
        for observation in (
            "first_publisher.publish(first_ticket)",
            "!first_publisher.resolve(first, foreign_levels, first_ticket)",
            "!second_publisher.publish(blocked) && levels.world() && before_failure.matches(*levels.world())",
            "!second_publisher.publish(stale) && !second_publisher.resolve(second, levels, stale)",
            "second_publisher.publish(second_ticket)",
            "second_selection.select_loaded(second_publisher, levels, second_ticket, *second_ref, second_view)",
            "second_selection.current() != second_view",
            "first_publisher.publish(again)",
            "!second_publisher.resolve(second, levels, second_ticket)",
        ):
            self.assertIn(observation, body)

        helper = " ".join(graph_check.function(publication, "resolves").split())
        for observation in (
            "publisher.resolve(host, levels, ticket)",
            "&receipt->host != &host || receipt->revision != host.revision()",
            "&receipt->levels != &levels || receipt->ticket != ticket",
            "observe_authoring_availability(*receipt, reference)",
            "resolve_authoring_reference(host, reference, *observation) == ReferenceDecision::Resolved",
        ):
            self.assertIn(observation, helper)

    def test_ancestry_and_publication_require_real_operations(self):
        ancestry = graph.cpp(graph.FIXTURES / "authoring_ancestry_cases.h")
        publication = graph.cpp(graph.FIXTURES / "authoring_publication_cases.h")
        self.assert_ancestry_and_publication_cases(ancestry, publication)
        for before in (
            "world.reparent(live_leaf, right_parent, Preserve::Local)",
            "world.reparent(left_parent, right_parent, Preserve::Local)",
        ):
            with self.subTest(stale=before), self.assertRaises(AssertionError):
                self.assert_ancestry_and_publication_cases(ancestry.replace(before, "true", 1), publication)
        for before in ("second_publisher.publish(second_ticket)", "publisher.resolve(host, levels, ticket)"):
            with self.subTest(stale=before), self.assertRaises(AssertionError):
                self.assert_ancestry_and_publication_cases(ancestry, publication.replace(before, "true", 1))

    def assert_epoch_case(self, source):
        declarations = re.findall(r"(?m)^inline bool (run_\w+_cases)\(\)\s*\{", source)
        self.assertEqual(declarations, ["run_authoring_epoch_cases"])
        self.assertNotIn("native_world_references:", source)
        body = " ".join(graph.NativeWorldGraphTests().function(source, "run_authoring_epoch_cases").split())
        for observation in (
            "publisher.publish(issued)",
            "world.restore(records) && world.snapshot() == records && world.epoch() != issued",
            "!world.alive(child) && world.alive(world.find(target->id)) && host.revision() == revision",
            "!levels.cells()->valid() && !observe_authoring_availability(*receipt, *target)",
            "!publisher.resolve(host, levels, issued) && !publisher.resolve(host, levels, restored_epoch)",
            "fresh != issued && fresh != restored_epoch && publisher.publish(fresh)",
            "levels.world()->epoch() == fresh && host.revision() == revision",
            "receipt->ticket == fresh && receipt->revision == revision && resolves(*receipt)",
        ):
            self.assertIn(observation, body)

    def test_publication_epoch_uses_real_restore_and_republication(self):
        epoch = graph.cpp(graph.FIXTURES / "authoring_epoch_cases.h")
        self.assert_epoch_case(epoch)
        for before in (
            "world.restore(records)", "!observe_authoring_availability(*receipt, *target)", "publisher.publish(fresh)"
        ):
            with self.subTest(stale=before):
                self.assertIn(before, epoch)
                with self.assertRaises(AssertionError):
                    self.assert_epoch_case(epoch.replace(before, "true", 1))

    def test_real_wrappers_reject_stale_no_op_cases(self):
        for suite, cases in CASES.items():
            with self.subTest(suite=suite):
                source = contracts.without_comments(
                    graph.source(graph.FIXTURES / f"{suite}_cases.h")
                )
                self.assert_case_header(suite, source)
                for function in (f"run_{suite}_cases", *cases):
                    with self.subTest(no_op=function):
                        body = graph.NativeWorldGraphTests().function(source, function)
                        with self.assertRaises(AssertionError):
                            self.assert_case_header(suite, source.replace(body, "\n\treturn true;\n", 1))


if __name__ == "__main__":
    unittest.main()
