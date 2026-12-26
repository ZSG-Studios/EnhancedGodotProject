"""Source and in-memory omission controls for the isolated discard driver.

These checks read trusted local C++ source. They never execute the native target.
"""

from pathlib import Path
import re
import unittest


HERE = Path(__file__).resolve()
FIXTURES = HERE.parents[1] / "native_world"
INSPECTOR = HERE.parents[3] / "egp-engine/core/egp_world/inspector.cpp"
GRAPH = HERE.parents[3] / "egp-tools/xmake/native_world_discard.lua"
SUITES = (
    "authoring_discard",
    "authoring_discard_rejection",
    "authoring_discard_panel",
    "authoring_budget",
    "scene_role_history",
    "scene_role_migration",
)

FOREIGN_REFUSAL = "!panel.discard_conflict(external, *foreign_missing)"
PANEL_DISCARD = "panel.discard_conflict(original, *missing)"
STALE_REFUSAL = "!panel.discard_conflict(original, 1 - *missing)"
PANEL_UNDO = "panel.undo(partial->revision)"
BRANCH_DISCARD = "history->discard_conflict(3, unsupported, seed::unsupported_value)"
OLD_REDO_REFUSAL = "!history->redo(4)"
BRANCH_UNDO = "history->undo(4)"
BRANCH_REDO = "history->redo(5)"


def compact(source):
    """Ignore formatting and comments while preserving strings and characters."""
    tokens = re.findall(
        r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s]""", source
    )
    return "".join(token for token in tokens if not token.startswith(("//", "/*")))


def body(source, signature):
    match = re.search(rf"^{signature}\s*\{{(.*?)^\}}", source, re.M | re.S)
    if match is None:
        raise AssertionError(f"missing definition for {signature}")
    return compact(match[1])


class NativeDiscardDriverTests(unittest.TestCase):
    def setUp(self):
        self.driver = (FIXTURES / "authoring_discard.cpp").read_text(encoding="utf-8")
        self.panel = (FIXTURES / "authoring_discard_panel_cases.h").read_text(encoding="utf-8")
        self.branch = (FIXTURES / "authoring_discard_rejection_cases.h").read_text(encoding="utf-8")
        self.inspector = INSPECTOR.read_text(encoding="utf-8")

    def assert_driver_calls(self, source):
        includes = re.findall(r'^\s*#include\s+"([^"]+)"', source, re.M)
        self.assertEqual(includes, [f"{suite}_cases.h" for suite in SUITES])
        main = body(source, r"int main\(\)")
        calls = "".join(
            f'constbool{suite}_passed=run_suite("{suite}",::run_{suite}_cases);'
            for suite in SUITES
        )
        self.assertEqual(main.partition("return")[0], calls, "five independent ordered calls")
        results = "&&".join(f"{suite}_passed" for suite in SUITES)
        self.assertEqual(main.partition("return")[2], f"{results}?EXIT_SUCCESS:EXIT_FAILURE;",
                         "all five results must determine exit status")

    def assert_result_wrapper(self, source):
        wrapper = body(source, r"bool run_suite\(const char \*name, bool \(\*run_cases\)\(\)\)")
        expected = r"""
            try {
                const bool passed = run_cases();
                std::cout << "native_world_authoring_discard: " << name << ": "
                          << (passed ? "PASS" : "FAIL") << '\n';
                return passed;
            } catch (...) {
                std::cout << "native_world_authoring_discard: " << name
                          << ": FAIL (unexpected exception)\n";
                return false;
            }
        """
        self.assertEqual(wrapper, compact(expected), "callback, marker, and exception result must agree")

    def assert_panel_paths(self, source, inspector):
        run = body(source, r"inline bool run\(\)")
        for sequence in (
            "Inspector panel(*owner); Inspector foreign(*other); const auto original = panel.conflict_view();"
            "const auto external = foreign.conflict_view();",
            f"if (!check({FOREIGN_REFUSAL} &&",
            f"if (!check({PANEL_DISCARD} && {STALE_REFUSAL},",
            "owner->current().revision() == 5 && !owner->current().explicit_value(seed::missing) &&"
            "owner->current().explicit_value(seed::unsupported) == seed::unsupported_value &&"
            "!owner->current().activation_snapshot()",
            f"if (!check({PANEL_UNDO} && !panel.discard_conflict(partial, 0),",
            "owner->undo_count() == 0 && owner->redo_count() == 1 && seed::conflict_state(owner->current())",
        ):
            self.assertIn(compact(sequence), run)
        discard = body(inspector, r"bool Inspector::discard_conflict\([^\n]+\)")
        guard = """
            if (!view || view != tree || view->revision != history.revision()
                    || index >= view->conflicts.size()) {
                return false;
            }
        """
        delegate = """
            const Conflict &conflict = view->conflicts[index];
            const auto before = history.current().explicit_value(conflict.target);
            return before && history.discard_conflict(view->revision, conflict, *before);
        """
        self.assertEqual(discard, compact(guard + delegate),
                         "refuse foreign or stale views before invoking History")

    def assert_history_paths(self, positive, branch):
        run = body(positive, r"inline bool run\(\)")
        for sequence in (
            "if (!check(history->discard_conflict(1, missing, seed::missing_value) &&"
            "has_cursor(*history, 2, 1, 0) && only_unsupported(history->current()),",
            "if (!check(history->undo(2) && has_cursor(*history, 3, 0, 1) && seed::conflict_state(history->current())",
            "if (!check(history->discard_conflict(4, unsupported, seed::unsupported_value) &&"
            "history->current().conflicts().empty()",
            "return check(snapshot && history->current().publish(world) && world.snapshot() == *snapshot,",
        ):
            self.assertIn(compact(sequence), run)
        run = body(branch, r"inline bool run\(\)")
        for sequence in (
            "!history->current().explicit_value(seed::missing) && history->undo(2),",
            "history->revision() == 3 && history->undo_count() == 0 && history->redo_count() == 1",
            "conflicts.size() == 1 && conflicts.front().reason == missing.reason",
            "draft.explicit_value(missing.target) == seed::missing_value && !draft.explicit_value(unsupported.target)",
            f"return check({BRANCH_DISCARD} && history->revision() == 4 && alternate() && {OLD_REDO_REFUSAL} &&",
            f"check({BRANCH_UNDO} && history->revision() == 5 && seed::conflict_state(history->current()) &&"
            f"{BRANCH_REDO} && history->revision() == 6 && alternate(),",
        ):
            self.assertIn(compact(sequence), run)

    def mutate(self, source, token, replacement):
        self.assertEqual(source.count(token), 1, f"mutation must pick one occurrence of {token}")
        return source.replace(token, replacement, 1)

    def test_six_suites_once_and_results_propagate(self):
        self.assert_driver_calls(self.driver)
        self.assert_result_wrapper(self.driver)
        for suite in SUITES:
            fixture = (FIXTURES / f"{suite}_cases.h").read_text(encoding="utf-8")
            self.assertRegex(fixture, rf"(?m)^inline bool run_{suite}_cases\(\) \{{")
            with self.subTest(suite=suite):
                header = f'#include "{suite}_cases.h"'
                with self.assertRaises(AssertionError):
                    self.assert_driver_calls(self.mutate(self.driver, header, ""))
                call = f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
                for replacement in ("", call + "\n" + call):
                    changed = self.mutate(self.driver, call, replacement)
                    with self.assertRaisesRegex(AssertionError, "independent ordered calls"):
                        self.assert_driver_calls(changed)
                changed = self.mutate(self.driver, f"{suite}_passed &&" if suite != SUITES[-1]
                                      else f"{suite}_passed ?", "true &&" if suite != SUITES[-1] else "true ?")
                with self.assertRaisesRegex(AssertionError, "determine exit status"):
                    self.assert_driver_calls(changed)

    def test_migration_is_declared_and_its_result_cannot_be_hidden(self):
        graph = GRAPH.read_text(encoding="utf-8")
        history_header = 'path.join(fixtures, "scene_role_history_cases.h")'
        migration_header = 'path.join(fixtures, "scene_role_migration_cases.h")'
        self.assertEqual(graph.count(migration_header), 1)
        self.assertRegex(graph, re.escape(history_header) + r",\s*" + re.escape(migration_header))

        self.assert_driver_calls(self.driver)
        migration = 'run_suite("scene_role_migration", ::run_scene_role_migration_cases)'
        for replacement in (
            f"scene_role_history_passed && {migration}",
            f"({migration}, true)",
        ):
            with self.subTest(replacement=replacement):
                changed = self.mutate(self.driver, migration, replacement)
                with self.assertRaisesRegex(AssertionError, "independent ordered calls"):
                    self.assert_driver_calls(changed)

    def test_wrapper_rejects_lost_failure_and_false_success_marker(self):
        self.assert_result_wrapper(self.driver)
        for token, replacement in (
            ('passed ? "PASS" : "FAIL"', 'passed ? "PASS" : "PASS"'),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            ("run_cases();", "true;"),
        ):
            with self.subTest(token=token):
                changed = self.mutate(self.driver, token, replacement)
                with self.assertRaisesRegex(AssertionError, "callback, marker, and exception result"):
                    self.assert_result_wrapper(changed)

    def test_panel_refuses_foreign_and_stale_views_and_still_discards_and_undoes(self):
        self.assert_panel_paths(self.panel, self.inspector)
        for call in (FOREIGN_REFUSAL, f"if (!check({PANEL_DISCARD}", STALE_REFUSAL, PANEL_UNDO):
            with self.subTest(call=call):
                changed = self.mutate(self.panel, call, "if (!check(true" if call.startswith("if") else "true")
                with self.assertRaises(AssertionError):
                    self.assert_panel_paths(changed, self.inspector)
        for guard in ("view != tree || ", "view->revision != history.revision() || "):
            with self.subTest(guard=guard):
                changed = self.mutate(self.inspector, guard, "")
                with self.assertRaisesRegex(AssertionError, "before invoking History"):
                    self.assert_panel_paths(self.panel, changed)

    def test_direct_discard_and_alternate_branch_have_distinct_undo_checks(self):
        positive = (FIXTURES / "authoring_discard_cases.h").read_text(encoding="utf-8")
        self.assert_history_paths(positive, self.branch)
        for call in ("history->discard_conflict(4, unsupported, seed::unsupported_value)", "history->undo(2)"):
            with self.subTest(call=call):
                changed = self.mutate(positive, call, "true")
                with self.assertRaises(AssertionError):
                    self.assert_history_paths(changed, self.branch)
        for call in (BRANCH_DISCARD, OLD_REDO_REFUSAL, BRANCH_UNDO, BRANCH_REDO):
            with self.subTest(call=call):
                changed = self.mutate(self.branch, call, "true")
                with self.assertRaises(AssertionError):
                    self.assert_history_paths(positive, changed)


if __name__ == "__main__":
    unittest.main()
