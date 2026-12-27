"""Portable source controls for the inert utility selection fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "egp-validation/tests/native_world/utility_selection_cases.h"


class UtilitySelectionCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations, path=FIXTURE):
        source = path.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(file=path.name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_metadata_distinguishes_omission_unresolved_duplicate_and_invalid(self):
        def check(source):
            self.assertEqual(body(source, "inline bool exact("), compact("""
                return result.data == data && result.terrain == terrain && result.voice == voice &&
                       result.matches_selected() == matches;
            """))
            self.assertEqual(body(source, "inline bool inspect_names()"), compact("""
                lifecycle_cases::Services services;
                auto rows = services.registrations();
                const UtilitySelection selected{ Presence::Required, Presence::Excluded, Presence::Required };
                rows[0].name = "egp_data_extra";
                rows[1].dependencies = { "egp_data" };
                rows[2].name = "egp_voice";
                if (!exact(check_utilities(selected, rows), Status::Missing, Status::Excluded, Status::Present, false) ||
                        !exact(check_utilities({}, rows), Status::Unresolved, Status::Unresolved, Status::Unresolved, true)) {
                    return false;
                }
                rows[0].name = "egp_data";
                if (!exact(check_utilities(selected, rows), Status::Present, Status::Excluded, Status::Present, true)) {
                    return false;
                }
                rows[1].name = "egp_terrain";
                const UtilitySelection alternate{ Presence::Excluded, Presence::Required, Presence::Excluded };
                if (!exact(check_utilities(selected, rows), Status::Present, Status::Unexpected, Status::Present, false) ||
                        !exact(check_utilities(alternate, rows), Status::Unexpected, Status::Present, Status::Unexpected, false)) {
                    return false;
                }
                rows[1].name = "egp_data";
                if (!exact(check_utilities(selected, rows), Status::Duplicate, Status::Excluded, Status::Present, false)) {
                    return false;
                }
                rows[1].name = "egp_terrain";
                rows[1].initialize = {};
                if (!exact(check_utilities({}, rows), Status::Unresolved, Status::Invalid, Status::Unresolved, false)) {
                    return false;
                }
                rows[2].shutdown = {};
                if (!exact(check_utilities({}, rows), Status::Unresolved, Status::Invalid, Status::Invalid, false)) {
                    return false;
                }
                rows[1].name = "egp_data";
                return exact(check_utilities({}, rows), Status::Duplicate, Status::Unresolved, Status::Invalid, false) &&
                       services.trace.empty() && !services.world && !services.scheduler && !services.snapshot;
            """))

        self.assert_controls(check,
                             ("result.terrain == terrain && ", ""),
                             ("result.matches_selected() == matches", "true"),
                             ('rows[0].name = "egp_data_extra";', 'rows[0].name = "egp_data";'),
                             ('rows[1].dependencies = { "egp_data" };', 'rows[1].dependencies.clear();'),
                             ("Status::Missing, Status::Excluded, Status::Present, false",
                              "Status::Excluded, Status::Excluded, Status::Present, true"),
                             ("Status::Unresolved, Status::Unresolved, Status::Unresolved, true",
                              "Status::Excluded, Status::Excluded, Status::Excluded, true"),
                             ("check_utilities(alternate, rows)", "check_utilities(selected, rows)"),
                             ("Status::Duplicate, Status::Excluded, Status::Present, false",
                              "Status::Invalid, Status::Excluded, Status::Present, false"),
                             ("rows[1].initialize = {};", ""),
                             ("rows[2].shutdown = {};", ""),
                             ("Status::Duplicate, Status::Unresolved, Status::Invalid, false",
                              "Status::Invalid, Status::Unresolved, Status::Invalid, false"),
                             ("services.trace.empty() && !services.world && !services.scheduler && !services.snapshot", "true"),
                             ("auto rows = services.registrations();", "auto rows = services.registrations(); rows[0].initialize();"))

    def test_unchanged_unrelated_rows_run_real_service_graph_and_unwind(self):
        def check(source):
            self.assertEqual(body(source, "inline bool unrelated_graph("), compact("""
                lifecycle_cases::Services services;
                auto rows = services.registrations(fail);
                rows[2].dependencies.push_back("scheduler");
                const UtilitySelection excluded{ Presence::Excluded, Presence::Excluded, Presence::Excluded };
                if (!exact(check_utilities(excluded, rows), Status::Excluded, Status::Excluded, Status::Excluded, true) ||
                        !services.trace.empty()) {
                    return false;
                }
                using State = Lifecycle::State;
                using Trace = lifecycle_cases::Trace;
                const Trace started{ "+world", "+scheduler", "+baseline" };
                const Trace expected = fail ? Trace{ "+world", "+scheduler", "+baseline", "-scheduler", "-world" } :
                                              Trace{ "+world", "+scheduler", "+baseline", "-baseline", "-scheduler", "-world" };
                const auto terminal = fail ? State::Failed : State::Stopped;
                {
                    Lifecycle graph({ std::move(rows[2]), std::move(rows[1]), std::move(rows[0]) });
                    if (graph.start() == fail) { return false; }
                    if (fail) {
                        if (graph.state() != State::Failed || services.trace != expected || !services.released()) {
                            return false;
                        }
                    } else if (graph.state() != State::Running || services.trace != started || !services.world ||
                            !services.snapshot || *services.snapshot != services.world->snapshot() || services.snapshot->size() != 2) {
                        return false;
                    }
                    graph.stop();
                    if (graph.state() != terminal || graph.start() || services.trace != expected || !services.released()) {
                        return false;
                    }
                }
                return services.trace == expected && services.released();
            """))

        self.assert_controls(check,
                             ("auto rows = services.registrations(fail);", 'auto rows = services.registrations(fail); rows[0].name = "egp_data";'),
                             ('rows[2].dependencies.push_back("scheduler");', ""),
                             ("const UtilitySelection excluded{ Presence::Excluded, Presence::Excluded, Presence::Excluded };",
                              "const UtilitySelection excluded{};"),
                             ("check_utilities(excluded, rows)", "check_utilities(excluded, {})"),
                             ("!services.trace.empty()", "false"),
                             ('fail ? Trace{ "+world", "+scheduler", "+baseline", "-scheduler", "-world" }',
                              'fail ? Trace{ "+world", "+scheduler", "+baseline", "-baseline", "-world", "-scheduler" }'),
                             ("Lifecycle graph({ std::move(rows[2]), std::move(rows[1]), std::move(rows[0]) });",
                              "Lifecycle graph({ std::move(rows[2]), std::move(rows[1]) });"),
                             ("if (graph.start() == fail)", "if (false)"),
                             ("*services.snapshot != services.world->snapshot()", "false"),
                             ("graph.stop();", ""),
                             ("graph.state() != terminal || graph.start()", "graph.state() != terminal"),
                             ("return services.trace == expected && services.released();", "return true;"))

    def test_lifecycle_helper_joins_before_world_release_and_skips_failed_shutdown(self):
        def check(source):
            services = body(source, "struct Services")
            require_order(body(services, "registrations("),
                          '{ "world", {}, [this]', 'trace.push_back("-world"); world.reset();',
                          '{ "scheduler", { "world" }, [this]', 'trace.push_back("-scheduler"); scheduler->stop();',
                          "joined_before_world_shutdown = world.has_value() && scheduler->joined() == 1;",
                          '{ "baseline", { "world" }, [this, fail_snapshot]',
                          'if (!world || fail_snapshot) { return false; } snapshot = world->snapshot();',
                          'trace.push_back("-baseline"); snapshot.reset();')
            self.assertEqual(body(services, "bool released() const"),
                             compact("return !world && !scheduler && !snapshot && joined_before_world_shutdown;"))

        self.assert_controls(check,
                             ("world.has_value() && scheduler->joined() == 1", "scheduler->joined() == 1"),
                             ("!world || fail_snapshot", "!world"),
                             ("&& joined_before_world_shutdown;", ";"),
                             path=FIXTURE.with_name("lifecycle_cases.h"))

        def check_unwind(source):
            require_order(body(source, "Lifecycle::unwind("),
                          "while (completed != 0) {",
                          "const std::size_t index = order[--completed];",
                          "services[index].shutdown();")

        self.assert_controls(check_unwind,
                             ("order[--completed]", "order[completed--]"),
                             path=ROOT / "egp-engine/core/egp_world/lifecycle.cpp")

    def test_wrapper_requires_metadata_success_and_rollback_independently(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_utility_selection_cases()"), compact("""
                namespace cases = egp::native_world_test::utility_selection_cases;
                const bool names = cases::inspect_names();
                const bool success = cases::unrelated_graph(false);
                const bool rollback = cases::unrelated_graph(true);
                return names && success && rollback;
            """))

        self.assert_controls(check,
                             ("cases::unrelated_graph(true)", "cases::unrelated_graph(false)"),
                             ("const bool names = cases::inspect_names();", "const bool names = true;"),
                             ("return names && success && rollback;", "return names && success;"))


if __name__ == "__main__":
    unittest.main()
